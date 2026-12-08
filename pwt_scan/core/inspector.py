"""Connection to PolyWorks|Inspector.

Two implementations share one interface:

* SimulatedInspector  - no Inspector needed. Every result it produces is stored with simulated=1
                        and shown in orange as "จำลอง" in the UI.
* MacroInspector      - runs one MSL macro file per step through a configurable launcher command.
                        The macro bodies live in ./msl and still contain placeholders that must be
                        filled from the user's Command History (see docs/MSL_NEEDED_TH.md). The adapter
                        refuses to run a macro that still contains the TODO marker, so nothing is ever
                        sent to Inspector that was not taken from a verified source.
"""
from __future__ import annotations

import csv
import hashlib
import os
import random
import shlex
import subprocess
import threading
import time
from pathlib import Path

from .history import Job, Measurement

TODO_MARKER = "TODO_FROM_COMMAND_HISTORY"


class StepError(Exception):
    """A step failed in Inspector (or simulation)."""


class InspectorAdapter:
    simulated = True
    # Can a running step be interrupted, or only stopped at the next safe point between steps?
    supports_midstep_cancel = False
    # Does Inspector report progress inside a step? If not, the UI shows step-based progress.
    supports_live_progress = False

    def __init__(self):
        self._cancel = threading.Event()

    def describe(self) -> str:
        raise NotImplementedError

    def request_cancel(self) -> None:
        self._cancel.set()

    def clear_cancel(self) -> None:
        self._cancel.clear()

    @property
    def cancel_requested(self) -> bool:
        return self._cancel.is_set()

    # steps
    def open_project(self, job: Job) -> None: ...
    def create_piece(self, job: Job) -> None: ...
    def import_scan(self, job: Job, scan_path: str) -> None: ...
    def measure(self, job: Job) -> None: ...
    def save_piece(self, job: Job) -> list[Measurement]: ...
    def export_pdf(self, job: Job, pdf_path: str) -> None: ...

    def piece_saved_in_inspector(self, job: Job) -> bool | None:
        """Used after a crash. None = cannot tell (operator must decide)."""
        return None


# ------------------------------------------------------------------ simulation
class SimulatedInspector(InspectorAdapter):
    simulated = True

    def __init__(self, sim_cfg):
        super().__init__()
        self.cfg = sim_cfg
        self._rng = random.Random(sim_cfg.seed)
        self._saved: set[str] = set()
        self._ng_forced: set[int] = set()
        self.calls: list[tuple[str, str]] = []

    def describe(self) -> str:
        return "SIMULATION (ไม่ได้เชื่อมต่อ PolyWorks|Inspector)"

    def _wait(self, label: str, job: Job):
        # A simulated MSL step cannot be interrupted midway (same as a running MSL command):
        # cancel is honoured by the engine at the next safe point.
        self.calls.append((label, job.piece_name or job.original_name))
        time.sleep(self.cfg.step_seconds)

    def _has_token(self, job: Job, tokens) -> bool:
        low = job.original_name.lower()
        return any(t and t.lower() in low for t in tokens)

    def open_project(self, job):
        self._wait("open_project", job)

    def create_piece(self, job):
        self._wait("create_piece", job)

    def import_scan(self, job, scan_path):
        self._wait("import_scan", job)
        if not os.path.exists(scan_path):
            raise StepError("ไม่พบไฟล์สแกนตอนนำเข้า")

    def measure(self, job):
        self._wait("measure", job)

    def save_piece(self, job):
        self._wait("save_piece", job)
        self._saved.add(job.piece_name)
        return self._results(job)

    def export_pdf(self, job, pdf_path):
        self._wait("export_pdf", job)
        if self._has_token(job, self.cfg.fail_pdf_tokens):
            raise StepError("จำลอง: Inspector ส่งออก PDF ไม่สำเร็จ")
        Path(pdf_path).write_bytes(_tiny_pdf(f"SIMULATED REPORT {job.piece_name} {job.serial}"))

    def piece_saved_in_inspector(self, job):
        return job.piece_name in self._saved

    def _results(self, job: Job) -> list[Measurement]:
        # stable control set per project
        seed = int(hashlib.md5(job.project_name.encode()).hexdigest()[:8], 16)
        prng = random.Random(seed)
        force_ng = self._has_token(job, self.cfg.ng_tokens) or self._rng.random() < self.cfg.ng_rate
        controls = []
        names = ["Diameter_A", "Flatness_Top", "Position_H1", "Profile_Surface", "Distance_L1"]
        for i, name in enumerate(names):
            nominal = round(prng.uniform(5, 120), 3)
            tol = round(prng.choice([0.05, 0.1, 0.2]), 3)
            value = nominal + self._rng.gauss(0, tol / 3.5)
            if force_ng and i == 0:
                value = nominal + tol * self._rng.choice([1.3, -1.4])
            controls.append(Measurement(name, round(value, 4), nominal, -tol, tol))
        return controls


def _tiny_pdf(text: str) -> bytes:
    text = text.replace("(", "[").replace(")", "]")
    stream = f"BT /F1 14 Tf 50 750 Td ({text}) Tj ET".encode("latin-1", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# ------------------------------------------------------------------ real Inspector via MSL macros
STEP_MACROS = {
    "open_project": "01_open_project.pwmacro",
    "create_piece": "02_new_piece.pwmacro",
    "import_scan": "03_import_scan.pwmacro",
    "measure": "04_measure.pwmacro",
    "save_piece": "05_save_and_export_results.pwmacro",
    "export_pdf": "06_export_pdf.pwmacro",
}


def _default_macro_dir() -> Path:
    import sys
    if getattr(sys, "frozen", False):                      # PyInstaller build
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "msl"
    return Path(__file__).resolve().parents[2] / "msl"


class MacroInspector(InspectorAdapter):
    """Runs ./msl/<step>.pwmacro through `runner_command`.

    Contract with each macro (to be implemented with real MSL commands):
      * placeholders {{NAME}} are replaced by this program before the macro is run
      * the macro writes {{STATUS_FILE}} containing 'OK' or 'ERROR: <text>' as its last action
      * 05_save_and_export_results writes {{RESULTS_CSV}}:
            control,value,nominal,tol_low,tol_high   (tol_low negative, deviation based)
    """
    simulated = False

    def __init__(self, insp_cfg, work_dir: str | Path):
        super().__init__()
        self.cfg = insp_cfg
        self.macro_dir = Path(insp_cfg.macro_dir or _default_macro_dir())
        self.work_dir = Path(work_dir)
        self._proc: subprocess.Popen | None = None

    def describe(self) -> str:
        return f"PolyWorks|Inspector ({self.cfg.polyworks_version or 'ไม่ระบุเวอร์ชัน'}) ผ่าน MSL"

    def check_ready(self) -> list[str]:
        problems = []
        for step, fname in STEP_MACROS.items():
            p = self.macro_dir / fname
            if not p.exists():
                problems.append(f"ไม่พบไฟล์ MSL {p}")
            elif TODO_MARKER in p.read_text(encoding="utf-8", errors="replace"):
                problems.append(f"{fname}: ยังไม่มีคำสั่ง MSL จริงจาก Command History")
        if not self.cfg.runner_command:
            problems.append("ยังไม่ได้ตั้งคำสั่งเรียกรัน MSL")
        return problems

    def _run(self, step: str, job: Job, extra: dict | None = None) -> Path:
        tpl_path = self.macro_dir / STEP_MACROS[step]
        tpl = tpl_path.read_text(encoding="utf-8")
        if TODO_MARKER in tpl:
            raise StepError(f"{tpl_path.name} ยังไม่มีคำสั่ง MSL จริง (ต้องใช้ Command History)")
        jdir = self.work_dir / f"job_{job.id}"
        jdir.mkdir(parents=True, exist_ok=True)
        status = jdir / f"{step}.status"
        status.unlink(missing_ok=True)
        vals = {
            "PROJECT_REF": job.project_ref, "PROJECT_NAME": job.project_name,
            "PIECE_TEMPLATE": job.piece_template, "PIECE_NAME": job.piece_name,
            "SERIAL": job.serial, "STATUS_FILE": str(status),
            "RESULTS_CSV": str(jdir / "results.csv"),
        }
        vals.update(extra or {})
        for k, v in vals.items():
            tpl = tpl.replace("{{" + k + "}}", str(v).replace("\\", "/"))
        macro = jdir / STEP_MACROS[step]
        macro.write_text(tpl, encoding="utf-8")
        cmd = self.cfg.runner_command.replace("{macro}", str(macro))
        self._proc = subprocess.Popen(shlex.split(cmd, posix=(os.name != "nt")))
        t0 = time.monotonic()
        # Never kill Inspector mid-command: wait for the macro; cancel is honoured between steps.
        while self._proc.poll() is None:
            if time.monotonic() - t0 > self.cfg.step_timeout_s:
                raise StepError(f"{step}: เกินเวลา {self.cfg.step_timeout_s} วินาที")
            time.sleep(0.25)
        # status file may be written slightly after the launcher returns
        for _ in range(40):
            if status.exists():
                break
            time.sleep(0.25)
        if not status.exists():
            raise StepError(f"{step}: MSL ไม่ได้เขียนไฟล์สถานะ (exit {self._proc.returncode})")
        text = status.read_text(encoding="utf-8", errors="replace").strip()
        if not text.upper().startswith("OK"):
            raise StepError(f"{step}: {text}")
        return jdir

    def open_project(self, job): self._run("open_project", job)
    def create_piece(self, job): self._run("create_piece", job)
    def import_scan(self, job, scan_path): self._run("import_scan", job, {"SCAN_FILE": scan_path})
    def measure(self, job): self._run("measure", job)

    def save_piece(self, job):
        jdir = self._run("save_piece", job)
        res = jdir / "results.csv"
        if not res.exists():
            raise StepError("บันทึกแล้วแต่ไม่พบไฟล์ผลวัด results.csv")
        out = []
        with res.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                out.append(Measurement(row["control"], float(row["value"]), float(row["nominal"]),
                                       float(row["tol_low"]), float(row["tol_high"])))
        return out

    def export_pdf(self, job, pdf_path):
        self._run("export_pdf", job, {"PDF_PATH": pdf_path})
