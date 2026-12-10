"""Folder monitoring, queue and measurement worker.

Threads:
  * watcher thread - polls the watch folder (works on local and network/SMB folders)
  * worker thread  - runs one job at a time through the Inspector adapter
The UI thread only reads state and calls the public methods; Inspector work never blocks it.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import history as H
from .config import AppConfig
from .fileops import ReadinessChecker, is_candidate, safe_move, unique_path, write_reason
from .history import History, Job
from .inspector import InspectorAdapter, StepError
from .matching import match_file, startup_order_key

# step-based progress (Inspector does not stream progress from inside an MSL command)
PROGRESS = {
    H.CP_NONE: 0, H.CP_PROJECT_OPEN: 33, H.CP_PIECE_CREATED: 44, H.CP_SCAN_IMPORTED: 55,
    H.CP_MEASURED: 67, H.CP_SAVED: 83, H.CP_PDF_OK: 100, H.CP_FILE_MOVED: 100,
}


class Cancelled(Exception):
    pass


class Engine:
    def __init__(self, cfg: AppConfig, history: History, adapter: InspectorAdapter,
                 on_change: Callable[[str, Job | None], None] | None = None):
        self.cfg = cfg
        self.h = history
        self.adapter = adapter
        self.on_change = on_change or (lambda kind, job: None)
        self.ready = ReadinessChecker(cfg.stable_seconds, cfg.done_marker_ext)
        self._lock = threading.RLock()
        self._intake_lock = threading.RLock()
        self._monitoring = threading.Event()
        self._shutdown = threading.Event()
        self._wake = threading.Event()
        self.current: Job | None = None
        self.pending_serial: tuple[str, str] | None = None   # (serial, kind) for next job
        self._rejects: dict[str, str] = {}                   # path -> reason, waiting to be moved to Issues
        self._watcher: threading.Thread | None = None
        self._worker: threading.Thread | None = None
        self._recovered = False
        self.last_status = ""

    # ------------------------------------------------------------------ lifecycle
    @property
    def monitoring(self) -> bool:
        return self._monitoring.is_set()

    def start_threads(self):
        if self._worker is None:
            self._worker = threading.Thread(target=self._worker_loop, name="pwt-worker", daemon=True)
            self._worker.start()
        if self._watcher is None:
            self._watcher = threading.Thread(target=self._watch_loop, name="pwt-watcher", daemon=True)
            self._watcher.start()

    def start_monitoring(self) -> list[str]:
        problems = self.cfg.validate()
        check = getattr(self.adapter, "check_ready", None)
        if check:
            problems += check()
        if problems:
            return problems
        if not self._recovered:
            self.recover()
        self.start_threads()
        self._monitoring.set()
        self._emit("monitoring", None)
        self._wake.set()
        return []

    def stop_monitoring(self):
        """Stop watching + stop starting new jobs immediately. The running piece finishes."""
        with self._intake_lock:          # no file is taken in after this returns
            self._monitoring.clear()
        self._emit("monitoring", None)

    def stop_current(self):
        """Stop monitoring and ask the running job to cancel at the next safe point."""
        self.stop_monitoring()
        with self._lock:
            job = self.current
            if job and job.state == H.RUNNING:
                self.h.update(job, state=H.CANCELLING)
                self.h.log(job.id, "ผู้ใช้กด Stop งานปัจจุบัน: ส่งคำขอยกเลิกแล้ว รอ Inspector ยืนยัน")
                self.adapter.request_cancel()
                self._emit("job", job)

    def shutdown(self):
        self._monitoring.clear()
        self._shutdown.set()
        self._wake.set()
        for t in (self._worker, self._watcher):
            if t:
                t.join(timeout=5)

    def _emit(self, kind: str, job: Job | None):
        try:
            self.on_change(kind, job)
        except Exception:
            pass

    # ------------------------------------------------------------------ recovery
    def recover(self):
        """Re-check unfinished jobs from the last run before measuring anything again."""
        self._recovered = True
        for job in self.h.jobs((H.RUNNING, H.CANCELLING)):
            cp = job.checkpoint
            if cp >= H.CP_SAVED:
                self.h.update(job, state=H.QUEUED, error="")
                self.h.log(job.id, f"เปิดโปรแกรมใหม่: Piece บันทึกแล้ว จะทำต่อเฉพาะ PDF/ย้ายไฟล์ (ไม่สร้าง New Piece ซ้ำ)")
            elif cp < H.CP_PIECE_CREATED:
                self.h.update(job, state=H.QUEUED, checkpoint=H.CP_NONE, progress=0)
                self.h.log(job.id, "เปิดโปรแกรมใหม่: งานยังไม่ได้สร้าง Piece จึงกลับเข้าคิวตามลำดับเดิม")
            else:
                saved = self.adapter.piece_saved_in_inspector(job)
                if saved is False:
                    self._renew_piece(job)
                    self.h.update(job, state=H.QUEUED, checkpoint=H.CP_NONE, progress=0)
                    self.h.log(job.id, "เปิดโปรแกรมใหม่: Piece เดิมยังไม่ถูกบันทึก จึงวัดใหม่ด้วยชื่อ Piece ใหม่")
                else:
                    self.h.update(job, state=H.RECOVERY,
                                  error=f"ค้างที่ขั้น '{H.CP_LABEL[cp]}' ระบบยืนยันไม่ได้ว่า Piece ถูกบันทึกหรือไม่")
                    self.h.log(job.id, "เปิดโปรแกรมใหม่: รอผู้ใช้ตรวจใน Inspector ก่อนสั่งวัดซ้ำ")
        for job in self.h.jobs((H.QUEUED, H.WAITING_FILE)):
            if not os.path.exists(job.source_path):
                self.h.update(job, state=H.ISSUE, error="ไม่พบไฟล์สแกนหลังเปิดโปรแกรมใหม่",
                              failed_step="ตรวจงานค้าง", finished_at=H.now_iso())
        # files that were already waiting before the program started
        self._scan_folder(initial=True)
        self._emit("queue", None)

    # ------------------------------------------------------------------ watcher
    def _watch_loop(self):
        while not self._shutdown.is_set():
            if self._monitoring.is_set():
                try:
                    with self._intake_lock:
                        if self._monitoring.is_set():
                            self._scan_folder()
                    self._process_rejects()
                except Exception as e:     # folder temporarily unavailable etc.
                    self.last_status = f"อ่านโฟลเดอร์เฝ้าดูไม่ได้: {e}"
                    self._emit("status", None)
            self._shutdown.wait(self.cfg.poll_interval_s)

    def _scan_folder(self, initial: bool = False):
        wd = self.cfg.watch_dir
        if not wd or not os.path.isdir(wd):
            return
        known = self.h.active_source_paths() | set(self._rejects)
        new = []
        with os.scandir(wd) as it:
            for e in it:
                if e.is_file() and is_candidate(e.name, self.cfg.done_marker_ext):
                    p = os.path.abspath(e.path)
                    if p not in known:
                        new.append(p)
        if not new:
            return
        # initial: files waiting before start -> mtime old->new, then (n), then name.
        # live: files found in the same poll get the same deterministic order.
        new = [p for p in new if os.path.exists(p)]
        new.sort(key=startup_order_key)
        for p in new:
            self._intake(p, initial)
        self._emit("queue", None)
        self._wake.set()

    def _intake(self, path: str, initial: bool):
        name = os.path.basename(path)
        m = match_file(name, self.cfg.projects)
        queued_at = datetime.now()
        if initial:
            try:
                queued_at = datetime.fromtimestamp(os.stat(path).st_mtime)
            except OSError:
                pass
        job = Job(id=0, source_path=path, original_name=name, model=m.model_from_file,
                  queued_at=queued_at.isoformat(timespec="milliseconds"),
                  simulated=self.adapter.simulated, engine_info=self.adapter.describe())
        if m.project:
            job.project_name = m.project.project_name
            job.project_ref = m.project.project_ref
            job.piece_template = m.project.piece_template
            job.model = m.project.model_name
        if not m.ok:
            # rejected before any project is opened or piece created
            job.state = H.ISSUE
            job.error = m.reason
            job.failed_step = "จับคู่ไฟล์กับ Project"
            self.h.add_job(job)
            self.h.log(job.id, f"ไม่รับเข้าคิว: {m.reason}")
            self._rejects[path] = m.reason
            self.ready.forget(path)
            return
        job.piece_name = self._new_piece_name(job.model, queued_at)
        if self.pending_serial:
            job.serial, job.serial_kind = self.pending_serial
            self.pending_serial = None
        self.h.add_job(job)
        self.h.log(job.id, f"รับเข้าคิว ({'ไฟล์ค้างก่อนเริ่มโปรแกรม' if initial else 'Monitoring'})")

    def _process_rejects(self):
        for path, reason in list(self._rejects.items()):
            if not os.path.exists(path):
                self._rejects.pop(path)
                continue
            ok, _ = self.ready.check(path)
            if not ok:
                continue
            jobs = [j for j in self.h.jobs((H.ISSUE,), limit=100000) if j.source_path == path and not j.final_path]
            moved = safe_move(path, self.cfg.issues_dir)
            write_reason(moved, [f"ไฟล์: {os.path.basename(path)}", f"เหตุผล: {reason}",
                                 f"เวลา: {H.now_iso()}", "ขั้นตอน: จับคู่ไฟล์กับ Project (ยังไม่ได้เปิด Project)"])
            for j in jobs:
                self.h.update(j, final_path=str(moved), finished_at=H.now_iso())
                self._emit("job", j)
            self._rejects.pop(path)

    def _new_piece_name(self, model: str, when: datetime) -> str:
        base = f"{model}_{when:%Y%m%d_%H%M%S}"
        name, i = base, 2
        while self.h.piece_name_taken(name):
            name = f"{base}_{i}"
            i += 1
        return name

    def _renew_piece(self, job: Job):
        self.h.update(job, piece_name=self._new_piece_name(job.model, datetime.now()))

    # ------------------------------------------------------------------ serial / reference
    def generate_reference(self) -> str:
        day = datetime.now().strftime("%Y%m%d")
        n = sum(1 for j in self.h.jobs(limit=100000) if j.serial.startswith(f"PWT-{day}-")) + 1
        while True:
            ref = f"PWT-{day}-{n:04d}"
            if not any(j.serial == ref for j in self.h.jobs(limit=100000)):
                return ref
            n += 1

    def set_serial(self, job_id: int | None, serial: str, kind: str) -> str:
        serial = serial.strip()
        if job_id is None:
            self.pending_serial = (serial, kind) if serial else None
            return "ผูกรหัสกับไฟล์สแกนถัดไปที่เข้าคิว"
        job = self.h.get(job_id)
        if not job:
            return "ไม่พบงาน"
        note = ""
        if job.checkpoint >= H.CP_PIECE_CREATED:
            note = " (เพิ่มหลังสร้าง Piece: ไม่อยู่ใน Piece ของ Inspector แต่ผูกในประวัติและชื่อ PDF ถ้ายังไม่ออกรายงาน)"
        self.h.update(job, serial=serial, serial_kind=kind)
        self.h.log(job.id, f"ผูกรหัสชิ้นงาน {serial} ({kind}){note}")
        self._emit("job", job)
        return "บันทึกแล้ว" + note

    # ------------------------------------------------------------------ operator actions
    def retry_pdf(self, job_id: int) -> str:
        job = self.h.get(job_id)
        if not job or job.checkpoint < H.CP_SAVED or job.state not in (H.ISSUE, H.STOPPED, H.RECOVERY):
            return "ลองใหม่เฉพาะ PDF ได้เมื่อ Piece บันทึกแล้วเท่านั้น"
        src = job.final_path if job.final_path and os.path.exists(job.final_path) else job.source_path
        self.h.update(job, state=H.QUEUED, error="", failed_step="", source_path=src, final_path="")
        self.h.log(job.id, "ผู้ใช้สั่งลองใหม่เฉพาะส่วนรายงาน PDF")
        self._wake.set()
        self._emit("queue", job)
        return "เข้าคิวเพื่อส่งออก PDF ใหม่ (ไม่สร้าง New Piece ซ้ำ)"

    def requeue(self, job_id: int) -> str:
        job = self.h.get(job_id)
        if not job or job.state not in (H.STOPPED, H.RECOVERY):
            return "ส่งกลับเข้าคิวได้เฉพาะงานที่หยุดหรือรอตรวจ"
        if job.checkpoint >= H.CP_SAVED:
            return self.retry_pdf(job_id)
        if job.checkpoint >= H.CP_PIECE_CREATED:
            self._renew_piece(job)
        self.h.update(job, state=H.QUEUED, checkpoint=H.CP_NONE, progress=0, error="", failed_step="")
        self.h.log(job.id, "ผู้ใช้ส่งงานกลับเข้าคิว")
        self._wake.set()
        self._emit("queue", job)
        return "กลับเข้าคิวแล้ว"

    def send_to_issues(self, job_id: int, reason: str = "ผู้ใช้ส่งไป Issues") -> str:
        job = self.h.get(job_id)
        if not job or job.state not in (H.STOPPED, H.RECOVERY, H.QUEUED, H.WAITING_FILE):
            return "ทำไม่ได้ในสถานะนี้"
        self._to_issues(job, reason, job.failed_step or H.CP_LABEL[job.checkpoint])
        return "ย้ายไป Issues แล้ว"

    # ------------------------------------------------------------------ worker
    def queue(self) -> list[Job]:
        return self.h.jobs((H.QUEUED, H.WAITING_FILE))

    def _worker_loop(self):
        while not self._shutdown.is_set():
            self._wake.wait(0.5)
            self._wake.clear()
            if not self._monitoring.is_set() or self.current is not None:
                continue
            q = self.queue()
            if not q:
                continue
            head = q[0]
            if head.checkpoint < H.CP_SAVED or os.path.dirname(head.source_path) == os.path.abspath(self.cfg.watch_dir):
                ok, why = self.ready.check(head.source_path)
            else:
                ok, why = os.path.exists(head.source_path), "ไม่พบไฟล์"
            if not ok:
                if not os.path.exists(head.source_path):
                    self._to_issues(head, "ไฟล์สแกนหายไปจากโฟลเดอร์ก่อนเริ่มวัด", "ตรวจไฟล์ก่อนนำเข้า", move=False)
                    continue
                if head.state != H.WAITING_FILE or self.last_status != why:
                    self.h.update(head, state=H.WAITING_FILE)
                    self.last_status = why
                    head.status_text = why
                    self._emit("job", head)
                self._wake.set()
                time.sleep(0.2)
                continue
            self.ready.forget(head.source_path)
            self._run_job(head)

    def _safe_point(self, job: Job):
        if self.adapter.cancel_requested:
            raise Cancelled()

    def _step(self, job: Job, label: str, fn, cp_after: int):
        self.last_status = label
        job.status_text = label
        self.h.log(job.id, f"เริ่ม: {label}")
        self._emit("job", job)
        try:
            fn()
        finally:
            notes = getattr(self.adapter, "notes", None)
            while notes:
                self.h.log(job.id, "คำเตือน: " + notes.pop(0))
        self.h.update(job, checkpoint=cp_after, progress=PROGRESS[cp_after])
        self.h.log(job.id, f"เสร็จ: {label}")
        self._emit("job", job)

    def _run_job(self, job: Job):
        with self._lock:
            self.adapter.clear_cancel()
            self.current = job
            self.h.update(job, state=H.RUNNING, started_at=job.started_at or H.now_iso(),
                          simulated=self.adapter.simulated, engine_info=self.adapter.describe())
        self._emit("job", job)
        step_name = ""
        try:
            resume_pdf = job.checkpoint >= H.CP_SAVED
            step_name = H.CP_LABEL[H.CP_PROJECT_OPEN]
            self._step(job, step_name, lambda: self.adapter.open_project(job), max(job.checkpoint, H.CP_PROJECT_OPEN)
                       if resume_pdf else H.CP_PROJECT_OPEN)
            if not resume_pdf:
                self._safe_point(job)
                step_name = H.CP_LABEL[H.CP_PIECE_CREATED]
                self._step(job, step_name, lambda: self.adapter.create_piece(job), H.CP_PIECE_CREATED)
                self._safe_point(job)
                step_name = H.CP_LABEL[H.CP_SCAN_IMPORTED]
                self._step(job, step_name, lambda: self.adapter.import_scan(job, job.source_path), H.CP_SCAN_IMPORTED)
                self._safe_point(job)
                step_name = H.CP_LABEL[H.CP_MEASURED]
                self._step(job, step_name, lambda: self.adapter.measure(job), H.CP_MEASURED)
                self._safe_point(job)
                step_name = H.CP_LABEL[H.CP_SAVED]
                holder = {}
                self._step(job, step_name, lambda: holder.setdefault("m", self.adapter.save_piece(job)), H.CP_SAVED)
                meas = holder["m"]
                result = "NG" if any(m.status == "NG" for m in meas) else "OK"
                self.h.save_measurements(job, meas)
                self.h.update(job, result=result)
                self.h.log(job.id, f"ผลวัด {result} ({len(meas)} Control)")
                self._emit("spc", job)      # SPC shifts only once results are saved
            self._safe_point(job)
            step_name = H.CP_LABEL[H.CP_PDF_OK]
            pdf_name = job.piece_name + (f"_{_safe(job.serial)}" if job.serial else "") + ".pdf"
            pdf = unique_path(self.cfg.pdf_dir, pdf_name)

            def do_pdf():
                self.adapter.export_pdf(job, str(pdf))
                for _ in range(30 if not self.adapter.simulated else 0):   # Inspector may finish writing a bit later
                    if pdf.exists() and pdf.stat().st_size > 0:
                        break
                    time.sleep(1)
                if not pdf.exists() or pdf.stat().st_size == 0:
                    raise StepError("Inspector แจ้งว่าส่งออกแล้ว แต่ไม่พบไฟล์ PDF หรือไฟล์ว่าง")
                self.h.update(job, pdf_path=str(pdf))
            self._step(job, step_name, do_pdf, H.CP_PDF_OK)
            step_name = H.CP_LABEL[H.CP_FILE_MOVED]
            moved = safe_move(job.source_path, self.cfg.success_dir)
            self.h.update(job, checkpoint=H.CP_FILE_MOVED, final_path=str(moved), state=H.DONE,
                          finished_at=H.now_iso(), progress=100, error="", failed_step="")
            self.h.log(job.id, f"สำเร็จ: ย้ายไฟล์ไป Success ({moved.name})")
        except Cancelled:
            self.h.update(job, state=H.STOPPED, finished_at=H.now_iso(),
                          error=f"หยุดโดยผู้ใช้ หลังขั้น '{H.CP_LABEL[job.checkpoint]}'")
            self.h.log(job.id, f"Inspector ยืนยันการหยุดที่จุดปลอดภัย: ค้างหลังขั้น '{H.CP_LABEL[job.checkpoint]}'")
        except Exception as e:      # StepError or unexpected
            self._to_issues(job, str(e), step_name)
        finally:
            with self._lock:
                self.current = None
                self.adapter.clear_cancel()
            self._emit("job", job)
            self._emit("queue", None)
            self._wake.set()

    def _to_issues(self, job: Job, reason: str, step: str, move: bool = True):
        moved = ""
        if move and os.path.exists(job.source_path):
            try:
                m = safe_move(job.source_path, self.cfg.issues_dir)
                write_reason(m, [f"ไฟล์: {job.original_name}", f"Project: {job.project_name}",
                                 f"Piece: {job.piece_name}", f"ขั้นที่ล้มเหลว: {step}",
                                 f"สาเหตุ: {reason}", f"ขั้นที่ทำสำเร็จล่าสุด: {H.CP_LABEL[job.checkpoint]}",
                                 f"เวลา: {H.now_iso()}", "", "บันทึกงาน:"]
                             + [f"  {at}  {text}" for at, text in self.h.events(job.id)[-40:]])
                moved = str(m)
            except OSError as e:
                reason += f" | ย้ายไฟล์ไป Issues ไม่ได้: {e}"
        self.h.update(job, state=H.ISSUE, error=reason, failed_step=step, finished_at=H.now_iso(),
                      final_path=moved)
        self.h.log(job.id, f"ส่งไป Issues: ขั้น '{step}' - {reason}")
        self._emit("job", job)


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)[:40]
