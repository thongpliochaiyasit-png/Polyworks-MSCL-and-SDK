"""Connection to PolyWorks|Inspector.

Two implementations share one interface:

* SimulatedInspector  - no Inspector needed. Every result it produces is stored with simulated=1
                        and shown in orange as "จำลอง" in the UI.
* ComInspector        - drives a real PolyWorks|Inspector through the PolyWorks SDK COM API
                        (IIMWorkspaceManager2 -> IIMInspect -> IIMCommandCenter) and runs the MSCL
                        scripts in ./msl. Every command used is taken from the Command Reference
                        shipped by the user (msl/iminspect_CmdDesc.htm); see docs/INSPECTOR_COM_TH.md.
"""
from __future__ import annotations

import hashlib
import os
import random
import threading
import time
from pathlib import Path

from .history import Job, Measurement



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
        self.notes: list[str] = []          # warnings the engine writes to the job log after each step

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

    def list_controls(self, job, control_view: str) -> tuple[list[str], list[str]]:
        """Controls of the control view; when it returns none (seen on 2026 IR6 with the project in
        piece-template edit mode), fall back to every feature's controls."""
        ctrls: list[str] = []
        objs: list[str] = []
        if control_view:
            cc = self._run("list_controls", job, {"CONTROL_VIEW": msl_str(control_view)})
            ctrls, objs = cc.var_strs("pwt_ctrls"), cc.var_strs("pwt_objs")
        if ctrls:
            return ctrls, objs
        cc = self._run("list_features", job)
        for obj in cc.var_strs("pwt_objs"):
            c2 = self._run("list_object_controls", job, {"OBJECT": msl_str(obj)})
            for c in c2.var_strs("pwt_ctrls"):
                ctrls.append(c)
                objs.append(obj)
        self.used_fallback = True
        return ctrls, objs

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


# ------------------------------------------------------------------ real Inspector via COM + MSCL
STEP_MACROS = {
    "prepare": "01_prepare.pwmacro",
    "check_piece": "02a_check_piece.pwmacro",
    "create_piece": "02_new_piece.pwmacro",
    "set_serial": "02b_set_serial.pwmacro",
    "import_scan": "03_import_scan.pwmacro",
    "list_data": "03a_list_data.pwmacro",
    "data_info": "03b_data_info.pwmacro",
    "move_into_target": "03c_move_into_target.pwmacro",
    "play_extraction": "03d_play_extraction.pwmacro",
    "list_alignment_groups": "04c_list_alignment_groups.pwmacro",
    "active_alignment": "04d_active_alignment.pwmacro",
    "measure": "04_measure.pwmacro",
    "list_sequences": "04p_list_sequences.pwmacro",
    "create_sequence": "04q_create_sequence.pwmacro",
    "activate_sequence": "04r_activate_sequence.pwmacro",
    "step_type": "04s_step_type.pwmacro",
    "play_inspection": "04t_play_inspection.pwmacro",
    "list_reports": "06a_list_reports.pwmacro",
    "discover": "00_discover.pwmacro",
    "list_measure_objects": "04b_list_measure_objects.pwmacro",
    "save_piece": "05_save.pwmacro",
    "list_controls": "05b_list_controls.pwmacro",
    "read_control": "05c_read_control.pwmacro",
    "list_features": "05d_list_features.pwmacro",
    "list_object_controls": "05e_list_object_controls.pwmacro",
    "export_pdf": "06_export_pdf.pwmacro",
    "find_piece": "07_find_piece.pwmacro",
}

# formats accepted by FILE IMPORT_DATA POLYGONAL_MODEL (Command Reference)
POLYGONAL_FORMATS = {"cnrc", "jt", "plmxml", "nas", "obj", "ply", "pol", "pqk", "stl", "stla", "stlb", "wrl"}

# MEASURE CONTROL TEST TOLERANCE_ZONE_RESULT GET - possible values (Command Reference)
_FAIL_RESULTS = {"beyond upper tolerance limit", "beyond lower tolerance limit"}
_PASS_RESULTS = {"within upper warning zone", "within positive safe zone", "within negative safe zone",
                 "within lower warning zone"}


def _default_macro_dir() -> Path:
    import sys
    if getattr(sys, "frozen", False):                      # PyInstaller build
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "msl"
    return Path(__file__).resolve().parents[2] / "msl"


def _int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _strs(cc, var: str) -> list[str]:
    try:
        return cc.var_strs(var)
    except Exception:
        return []


def _no_error(cc, var: str) -> bool:
    status = _first(cc, var)
    return not status or status.strip().lower() == "no error"


def msl_str(value: str) -> str:
    """Quote a value as an MSCL string literal. The reference documents no escape for '"',
    so such values are refused instead of guessed."""
    value = str(value)
    if '"' in value or "\n" in value or "\r" in value:
        raise StepError(f"ค่า {value!r} มีอักขระที่ใส่ในคำสั่ง MSL ไม่ได้ (\" หรือขึ้นบรรทัดใหม่)")
    return f'"{value}"'


def render_macro(template: str, values: dict[str, str]) -> str:
    out = "\n".join(ln for ln in template.splitlines() if ln.strip() and not ln.lstrip().startswith("#"))
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    if "{{" in out:
        raise StepError(f"ยังมีตัวแปรที่ไม่ได้แทนค่าในสคริปต์: {out[out.index('{{'):][:40]}")
    return "\n".join(ln for ln in out.splitlines() if ln.strip()) + "\n"


def _first(cc, var: str):
    try:
        vals = cc.var_strs(var)
    except Exception:
        return None
    return vals[0] if vals else None


class ComInspector(InspectorAdapter):
    """Real PolyWorks|Inspector through the SDK COM API.

    `session_factory(job)` returns a CommandCenter for the job's project; the default one uses
    IIMWorkspaceManager2 (see polyworks_com.py). Tests inject a fake.
    Cancel: an MSCL script that is running cannot be interrupted from COM (the COM API has no
    cancel method), so cancel is honoured between scripts - at the engine's safe points.
    """
    simulated = False

    def __init__(self, app_cfg, session_factory=None):
        super().__init__()
        self.app_cfg = app_cfg
        self.cfg = app_cfg.inspector
        self.macro_dir = Path(self.cfg.macro_dir or _default_macro_dir())
        self._factory = session_factory or self._com_session
        self._wm = None
        self._cc = None
        self._cc_key = None
        self.scripts: list[tuple[str, str]] = []        # (step, script) - kept for the job log / tests

    def describe(self) -> str:
        return f"PolyWorks|Inspector ({self.cfg.polyworks_version or 'ไม่ระบุเวอร์ชัน'}) ผ่าน COM SDK"

    def check_ready(self) -> list[str]:
        from . import polyworks_com as pc
        problems = []
        for fname in STEP_MACROS.values():
            if not (self.macro_dir / fname).exists():
                problems.append(f"ไม่พบไฟล์ MSL {self.macro_dir / fname}")
        if self._factory == self._com_session and not pc.AVAILABLE:
            problems.append(f"เชื่อม COM ไม่ได้: {pc._IMPORT_ERROR}")
        return problems

    # ---------- plumbing
    def _project(self, job: Job):
        for p in self.app_cfg.projects:
            if p.project_name == job.project_name and p.model_name.lower() == (job.model or p.model_name).lower():
                return p
        for p in self.app_cfg.projects:
            if p.project_name == job.project_name:
                return p
        raise StepError(f"ไม่พบการตั้งค่า Project '{job.project_name}'")

    def _abort_wait_if_cancelled(self):
        if self.cancel_requested:
            from .polyworks_com import ComError
            raise ComError("ผู้ใช้สั่ง Stop ระหว่างรอ PolyWorks เปิด")

    def _com_session(self, job: Job):
        from . import polyworks_com as pc
        try:
            if self._wm is None:
                self.notes.append("เชื่อม PolyWorks Workspace Manager")
                launch = (job.project_ref or "") if self.cfg.start_module_if_needed else None
                self._wm = pc.connect_workspace_manager(self.cfg.workspace_manager_class, launch,
                                                        self.cfg.polyworks_exe, self.cfg.launch_timeout_s,
                                                        on_wait=self._abort_wait_if_cancelled)
            return pc.inspector_command_center(self._wm, job.project_ref, job.project_name,
                                               self.cfg.start_module_if_needed, self.cfg.launch_timeout_s,
                                               on_wait=self._abort_wait_if_cancelled, log=self.notes.append,
                                               package=self.cfg.inspector_package)
        except pc.ComError as e:
            raise StepError(str(e)) from e

    def _session(self, job: Job):
        key = (job.project_ref, job.project_name)
        if self._cc is None or self._cc_key != key:
            self._cc = self._factory(job)
            self._cc_key = key
        return self._cc

    def _run(self, step: str, job: Job, values: dict[str, str] | None = None):
        tpl = (self.macro_dir / STEP_MACROS[step]).read_text(encoding="utf-8")
        script = render_macro(tpl, values or {})
        self.scripts.append((step, script))
        cc = self._session(job)
        try:
            cc.run_script(script, STEP_MACROS[step])
        except StepError:
            raise
        except Exception as e:
            raise StepError(f"{STEP_MACROS[step]}: {e}") from e
        return cc

    # ---------- steps
    def open_project(self, job):
        self._cc = None                     # re-acquire for this job (project may have changed)
        self._run("prepare", job)

    def create_piece(self, job):
        p = self._project(job)
        tpl = (p.piece_template or "").strip()
        cc = self._run("check_piece", job, {"PIECE_TEMPLATE": msl_str(tpl)})
        templates = _strs(cc, "pwt_tpls") if _no_error(cc, "pwt_e1") else []
        if templates and tpl not in templates:
            raise StepError(f"ไม่พบ Piece Template '{tpl}' ใน Project '{job.project_name}' "
                            f"(ที่มีอยู่: {', '.join(templates)}) แก้ช่อง Piece Template ในตั้งค่า")
        props = _strs(cc, "pwt_props") if _no_error(cc, "pwt_e2") and _first(cc, "pwt_e2") else None
        cc = self._run("create_piece", job, {"PIECE_NAME": msl_str(job.piece_name), "PIECE_TEMPLATE": msl_str(tpl)})
        if not _no_error(cc, "pwt_e1"):
            raise StepError(f"PIECE NEW ( '{job.piece_name}', '{tpl}' ) ไม่สำเร็จ: {_first(cc, 'pwt_m1') or 'Error'}")
        prop = self.cfg.serial_property
        if job.serial and prop:
            if props is not None and prop not in props:
                self.notes.append(f"ไม่ได้ใส่ Serial ใน Inspector: Piece Template '{tpl}' ไม่มี Property '{prop}' "
                                  f"(มี: {', '.join(props) or '-'}) รหัสชิ้นงานยังบันทึกในโปรแกรม")
                return
            cc = self._run("set_serial", job, {"PIECE_NAME": msl_str(job.piece_name), "SERIAL_PROPERTY": msl_str(prop),
                                               "SERIAL": msl_str(job.serial)})
            if not _no_error(cc, "pwt_e1"):
                self.notes.append(f"ใส่ Serial ใน Property '{prop}' ไม่สำเร็จ: {_first(cc, 'pwt_m1') or 'Error'}")

    def import_scan(self, job, scan_path):
        p = self._project(job)
        fmt = (p.import_format or Path(scan_path).suffix.lstrip(".")).lower()
        if fmt not in POLYGONAL_FORMATS:
            raise StepError(f"รูปแบบ '{fmt}' ไม่อยู่ในรายการที่ FILE IMPORT_DATA POLYGONAL_MODEL รองรับ")
        before = self._run("list_data", job).var_strs("pwt_data")
        target = p.data_object.strip() if p.data_object else ""
        if not target:
            if not before:
                raise StepError("Piece ไม่มี Data Object เดิมให้ replace (ตั้งชื่อ Data Object ในตาราง Project)")
            target = before[0]                         # same as TREEVIEW DATA SELECT ( 1, "On" ) in the history
        elif target not in before:
            raise StepError(f"ไม่พบ Data Object '{target}' ใน Piece (มี: {', '.join(before) or '-'}) จึงไม่นำเข้าเพื่อไม่ให้เกิดข้อมูลซ้ำ")
        self._run("import_scan", job, {"SCAN_FILE": msl_str(os.path.abspath(scan_path)),  # single string, as recorded
                                       "IMPORT_FORMAT": msl_str(fmt), "DATA_OBJECT": msl_str(target)})
        after = self._run("list_data", job).var_strs("pwt_data")
        added = [n for n in after if n not in before]
        if added:
            # IR6 run 1: the scan came in as "IMPart.stl (2)". Move its points into the existing object.
            if len(added) != 1:
                raise StepError(f"นำเข้าแล้วได้ Data Object ใหม่หลายตัว ({', '.join(added)}) จึงหยุดงานนี้ไว้")
            self.notes.append(f"FILE IMPORT_DATA เพิ่ม '{added[0]}' แทนการ replace จึงย้ายข้อมูลเข้า '{target}' "
                              f"ด้วย DATA REPLACE FROM_SELECTED_ELEMENTS แล้วลบ '{added[0]}'")
            self._run("move_into_target", job, {"NEW_OBJECT": msl_str(added[0]), "TARGET": msl_str(target)})
            final = self._run("list_data", job).var_strs("pwt_data")
            if [n for n in final if n not in before]:
                raise StepError(f"ย้ายข้อมูลเข้า '{target}' แล้ว แต่ยังมี Data Object เกิน: {', '.join(final)}")
            info = self._run("data_info", job, {"OBJECT": msl_str(target)})
            if _int(_first(info, "pwt_pts")) == 0:
                raise StepError(f"Data Object '{target}' ไม่มีจุดข้อมูลหลังย้าย")
            return
        info = self._run("data_info", job, {"OBJECT": msl_str(target)})
        src = (_first(info, "pwt_src") or "").strip()
        if src and os.path.normcase(os.path.abspath(src)) != os.path.normcase(os.path.abspath(scan_path)):
            raise StepError(f"Data Object '{target}' ยังเป็นข้อมูลจากไฟล์ '{src}' ไม่ใช่สแกนใหม่ "
                            f"'{scan_path}' (Inspector ไม่ได้ replace)")
        self.notes.append(f"replace '{target}' แล้ว: ไฟล์ {src or '?'}, {_first(info, 'pwt_pts') or '?'} จุด")

    def _play_extraction(self, job):
        """User requirement: always PIECE PLAY_EXTRACTION after the scan data was replaced."""
        self._run("play_extraction", job)
        self.notes.append("PIECE PLAY_EXTRACTION หลัง align แล้ว")

    def _alignment(self, job) -> tuple[str, str]:
        """Configured alignment, else the active alignment of the first data alignment group."""
        p = self._project(job)
        if p.alignment_group and p.alignment_name:
            return p.alignment_group, p.alignment_name
        groups = _strs(self._run("list_alignment_groups", job), "pwt_agroups")
        group = p.alignment_group or (groups[0] if groups else "")
        if not group:
            return "", ""
        name = (_first(self._run("active_alignment", job, {"GROUP": msl_str(group)}), "pwt_align") or "").strip()
        if name:
            self.notes.append(f"ใช้ Alignment ที่ active อยู่: '{group}' / '{name}'")
        return (group, name) if name else ("", "")

    def measure(self, job):
        """replace (done) -> align -> extract -> PIECE PLAY_EXTRACTION, like the user's Command History."""
        p = self._project(job)
        if p.measure_method == "play_inspection":
            self.play_inspection(job)          # the sequence contains its own alignment step
        else:
            group, name = self._alignment(job)
            align = (f'ALIGN DATA_ALIGNMENT ACTIVE ( {msl_str(group)}, {msl_str(name)}, "Off" )'
                     if group and name else "")
            if not align:
                self.notes.append("ไม่พบ Alignment ให้สั่ง align ก่อนวัด")
            objects = [o for o in p.measure_objects if o.strip()]
            if not objects:
                cc = self._run("list_measure_objects", job)
                objects = cc.var_strs("pwt_feats") + cc.var_strs("pwt_cpts")
            if not objects:
                raise StepError("ไม่พบ Feature หรือ Comparison Point ที่จะวัดใน Project")
            self._run("measure", job, {"ALIGN_LINE": align,
                                       "OBJECTS": "{ " + ", ".join(msl_str(o) for o in objects) + " }"})
        self._play_extraction(job)

    DEFAULT_SEQUENCE = "PWT Auto Sequence"

    def play_inspection(self, job):
        """Play Inspection without the data-import file dialog: use a custom copy of the autogenerated
        sequence, mark its Data Object steps as ignored (scan already replaced), then play it."""
        p = self._project(job)
        seq = (p.sequence_name or "").strip() or self.DEFAULT_SEQUENCE
        if seq not in self._run("list_sequences", job).var_strs("pwt_seqs"):
            if p.sequence_name:
                raise StepError(f"ไม่พบ Sequence '{seq}' ใน Project")
            self._run("create_sequence", job, {"SEQUENCE": msl_str(seq)})
            self.notes.append(f"สร้าง Sequence '{seq}' จาก Autogenerated Sequence (ครั้งแรกของ Project นี้)")
        cc = self._run("activate_sequence", job, {"SEQUENCE": msl_str(seq)})
        try:
            n = int(float(_first(cc, "pwt_n") or 0))
        except ValueError:
            n = 0
        if n <= 0:
            raise StepError(f"Sequence '{seq}' ไม่มีขั้นตอนให้ Play Inspection")
        data_steps = []
        for i in range(1, n + 1):
            t = _first(self._run("step_type", job, {"SEQUENCE": msl_str(seq), "INDEX": str(i)}), "pwt_t") or ""
            if t.strip().lower() == "data object":
                data_steps.append(i)
        ignore = (f"SEQUENCE STEP IGNORE ( {msl_str(seq)}, {{ {', '.join(map(str, data_steps))} }} )"
                  if data_steps else "")
        self._run("play_inspection", job, {"IGNORE_LINE": ignore})

    def _wm_for_settings(self, pwk: str | None = None):
        from . import polyworks_com as pc
        return pc.connect_workspace_manager(self.cfg.workspace_manager_class, pwk, self.cfg.polyworks_exe,
                                            self.cfg.launch_timeout_s)

    def discover(self, pwk: str, project: str, open_if_needed: bool = False) -> dict[str, list[str]]:
        """Read-only listing of a project (Settings helper). Uses its own COM session."""
        from . import polyworks_com as pc
        wm = self._wm_for_settings(pwk if open_if_needed else None)
        cc = pc.inspector_command_center(wm, pwk, project, open_if_needed, self.cfg.launch_timeout_s,
                                         package=self.cfg.inspector_package)
        tpl = (self.macro_dir / STEP_MACROS["discover"]).read_text(encoding="utf-8")
        cc.run_script(render_macro(tpl, {}), STEP_MACROS["discover"])
        return {k: _strs(cc, v) for k, v in [("templates", "pwt_tpls"), ("reports", "pwt_reports"),
                                              ("data", "pwt_data"), ("control_views", "pwt_views"),
                                              ("alignment_groups", "pwt_agroups"), ("sequences", "pwt_seqs")]}

    def running_projects(self) -> list[tuple[str, str]]:
        from . import polyworks_com as pc
        return pc.running_inspector_projects(self._wm_for_settings())

    def workspace_projects(self, pwk: str) -> list[str]:
        """Inspector projects inside a .pwk (opens PolyWorks / the workspace when needed)."""
        from . import polyworks_com as pc
        return pc.workspace_projects(self._wm_for_settings(pwk), pwk)

    def save_piece(self, job):
        p = self._project(job)
        self._run("save_piece", job)
        ctrls, objs = self.list_controls(job, p.control_view)
        if not ctrls:
            raise StepError(f"ไม่พบ Control ทั้งใน Control View '{p.control_view}' และใน Feature ของ Project")
        out, missing = [], []
        for ctrl, obj in zip(ctrls, objs):
            r = self.read_control(job, obj, ctrl)
            if r["meas"] is None:
                missing.append(f"{obj} / {ctrl}: {r['errors'].get('meas')}")
                continue
            if r["nom"] is None:
                # Seen on 2026 IR6: Surface Distance controls report "The control does not have a
                # nominal value." Derive it from measured - deviation (0 for surface distance).
                r["nom"] = r["meas"] - r["dev"] if r.get("dev") is not None else 0.0
            ltl = r["ltl"] if r["ltl"] is not None else float("-inf")
            utl = r["utl"] if r["utl"] is not None else float("inf")
            test = (r["test"] or "").strip().lower()
            status = "NG" if test in _FAIL_RESULTS else ("OK" if test in _PASS_RESULTS else "")
            out.append(Measurement(f"{obj} / {ctrl}", r["meas"], r["nom"], ltl, utl, status))
        self.last_missing = missing
        if not out:
            raise StepError("อ่านค่า Control ไม่ได้เลย: " + "; ".join(missing[:5]))
        return out

    def read_control(self, job, obj: str, ctrl: str) -> dict:
        """Run 05c and return values (None when Inspector reported an error for that GET)."""
        cc = self._run("read_control", job, {"CONTROL": msl_str(ctrl), "OBJECT": msl_str(obj)})
        res: dict = {"errors": {}}
        for key, var, err, msg in [("meas", "pwt_meas", "pwt_e1", "pwt_m1"), ("nom", "pwt_nom", "pwt_e2", "pwt_m2"),
                                   ("dev", "pwt_dev", "pwt_e3", "pwt_m3"), ("utl", "pwt_utl", "pwt_e4", "pwt_m4"),
                                   ("ltl", "pwt_ltl", "pwt_e4", "pwt_m4"), ("test", "pwt_test", "pwt_e5", "pwt_m5")]:
            status = _first(cc, err)
            if status and status.strip().lower() != "no error":
                res[key] = None
                res["errors"][key] = _first(cc, msg) or status
                continue
            raw = _first(cc, var)
            if key == "test":
                res[key] = raw
            else:
                try:
                    res[key] = float(raw) if raw not in (None, "") else None
                except ValueError:
                    res[key] = None
                    res["errors"][key] = f"ค่าไม่ใช่ตัวเลข: {raw!r}"
        return res

    def list_controls(self, job, control_view: str) -> tuple[list[str], list[str]]:
        """Controls of the control view; when it returns none (seen on 2026 IR6 with the project in
        piece-template edit mode), fall back to every feature's controls."""
        ctrls: list[str] = []
        objs: list[str] = []
        if control_view:
            cc = self._run("list_controls", job, {"CONTROL_VIEW": msl_str(control_view)})
            ctrls, objs = cc.var_strs("pwt_ctrls"), cc.var_strs("pwt_objs")
        if ctrls:
            return ctrls, objs
        cc = self._run("list_features", job)
        for obj in cc.var_strs("pwt_objs"):
            c2 = self._run("list_object_controls", job, {"OBJECT": msl_str(obj)})
            for c in c2.var_strs("pwt_ctrls"):
                ctrls.append(c)
                objs.append(obj)
        self.used_fallback = True
        return ctrls, objs

    def export_pdf(self, job, pdf_path):
        p = self._project(job)
        report = (p.report_name or "").strip()
        reports = self._run("list_reports", job).var_strs("pwt_reports")
        if not reports:
            raise StepError("Project ไม่มี Formatted Report ให้ส่งออก PDF")
        if not report:
            report = reports[0]
        if report not in reports:
            raise StepError(f"ไม่พบ Formatted Report '{report}' (มี: {', '.join(reports)}) แก้ช่อง Formatted Report ในตั้งค่า")
        os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)
        self._run("export_pdf", job, {"PDF_PATH": msl_str(os.path.abspath(pdf_path)),
                                      "REPORT_INDEX": str(reports.index(report) + 1),
                                      "REPORT_NAME": msl_str(report)})
        self.notes.append(f"ส่งออก PDF จาก '{report}': {pdf_path}")

    def piece_saved_in_inspector(self, job):
        # The piece may exist but not be saved; PIECE NAME ALL GET cannot tell that apart -> None
        return None
