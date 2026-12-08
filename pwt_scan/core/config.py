"""Application and per-project settings, persisted as JSON."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

MODE_SIMULATION = "simulation"
MODE_INSPECTOR = "inspector"


def normalize_ext(ext: str) -> str:
    """'.STL', 'stl', ' .Stl ' -> '.stl'"""
    ext = (ext or "").strip().lower()
    if not ext:
        return ""
    return ext if ext.startswith(".") else "." + ext


@dataclass
class ProjectConfig:
    model_name: str                 # name used in scan file names, e.g. "PumpCover"
    project_ref: str = ""           # workspace file (.pwk) that holds the project; empty = current workspace
    project_name: str = ""          # project name inside the workspace (defaults to model_name)
    piece_template: str = ""        # Piece Template used for New Piece
    extensions: list[str] = field(default_factory=lambda: [".stl"])
    enabled: bool = True
    note: str = ""
    # how the scan is imported (FILE IMPORT_DATA POLYGONAL_MODEL format, e.g. "stl"); empty = from extension
    import_format: str = ""
    # existing data object in the piece template to replace with the scan; empty = add a new data object
    data_object: str = ""
    # formatted report exported to PDF (FILE EXPORT_FORMATTED_REPORT PDF object name)
    report_name: str = ""
    # control view that lists the controls tracked for SPC / pass-fail
    control_view: str = "SPC"
    # step 04 (from Command History): ALIGN DATA_ALIGNMENT ACTIVE ( group, alignment, "Off" ) - empty = skip
    alignment_group: str = ""
    alignment_name: str = ""
    # MEASURE EXTRACT MEASURED ( objects ) - empty = all features + comparison points
    measure_objects: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.model_name = self.model_name.strip()
        if not self.project_name:
            self.project_name = self.model_name
        self.extensions = sorted({normalize_ext(e) for e in self.extensions if normalize_ext(e)})

    def accepts(self, ext: str) -> bool:
        return normalize_ext(ext) in self.extensions


@dataclass
class InspectorConfig:
    # COM class of the PolyWorks Workspace Manager (ProgID or "{CLSID}"). The SDK docs give the
    # interface IDs but not this class ID: find it with tools/inspector_probe.py on the PolyWorks PC.
    # from tools/inspector_probe.py on the user's PC (PolyWorks 2025 and 2026 both installed):
    #   InnovMetric.PolyWorks.WorkspaceManager.26 = {217032AC-9F14-4091-98A9-3E2F0B5602E7}  <- 2026
    #   InnovMetric.PolyWorks.WorkspaceManager.25 = {741BB2BC-AD45-4AD1-B58E-6DC2F6887A96}  <- 2025, do not use
    workspace_manager_class: str = "InnovMetric.PolyWorks.WorkspaceManager.26"
    macro_dir: str = ""             # folder with step macros (defaults to ./msl)
    serial_property: str = ""       # customizable piece property that receives the serial (empty = skip)
    start_module_if_needed: bool = True   # IIMWorkspaceManager2::ModuleStart when the project is not open
    polyworks_version: str = "PolyWorks 2026 IR6"   # version in use (confirmed by user) - recorded with every real result


@dataclass
class SimulationConfig:
    step_seconds: float = 2.0
    ng_rate: float = 0.15           # probability that a simulated piece is NG
    fail_pdf_tokens: list[str] = field(default_factory=lambda: ["__simfailpdf"])
    ng_tokens: list[str] = field(default_factory=lambda: ["__simng"])
    seed: int | None = None


@dataclass
class AppConfig:
    watch_dir: str = ""
    success_dir: str = ""
    issues_dir: str = ""
    pdf_dir: str = ""
    mode: str = MODE_SIMULATION
    max_parallel_jobs: int = 1      # >1 is locked until confirmed with Inspector/MSL/licence
    stable_seconds: float = 3.0     # file must stay unchanged this long before import
    done_marker_ext: str = ""       # optional: e.g. ".done" sidecar written by the scanner when finished
    poll_interval_s: float = 1.0
    spc_n: int = 10
    projects: list[ProjectConfig] = field(default_factory=list)
    inspector: InspectorConfig = field(default_factory=InspectorConfig)
    simulation: SimulationConfig = field(default_factory=SimulationConfig)

    # ---------- persistence ----------
    @classmethod
    def from_dict(cls, d: dict) -> "AppConfig":
        d = dict(d)
        projects = [ProjectConfig(**{k: v for k, v in p.items() if k in ProjectConfig.__dataclass_fields__})
                    for p in d.pop("projects", [])]
        insp_d = {k: v for k, v in d.pop("inspector", {}).items() if k in InspectorConfig.__dataclass_fields__}
        insp = InspectorConfig(**insp_d)
        sim = SimulationConfig(**d.pop("simulation", {}))
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(projects=projects, inspector=insp, simulation=sim, **known)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def load(cls, path: str | Path) -> "AppConfig":
        p = Path(path)
        if not p.exists():
            return cls()
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8-sig")))

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)

    # ---------- validation ----------
    def validate(self) -> list[str]:
        """Return list of problems (Thai). Empty list == ready to Start Monitoring."""
        problems: list[str] = []
        folders = {
            "โฟลเดอร์เฝ้าดู": self.watch_dir,
            "โฟลเดอร์ Success": self.success_dir,
            "โฟลเดอร์ Issues": self.issues_dir,
            "โฟลเดอร์ PDF Reports": self.pdf_dir,
        }
        for label, folder in folders.items():
            if not folder:
                problems.append(f"ยังไม่ได้เลือก{label}")
                continue
            problems.extend(check_folder_access(label, folder))
        norm = [os.path.normcase(os.path.abspath(f)) for f in folders.values() if f]
        if len(norm) != len(set(norm)):
            problems.append("โฟลเดอร์เฝ้าดู / Success / Issues / PDF ต้องไม่ซ้ำกัน")
        if self.watch_dir:
            w = os.path.normcase(os.path.abspath(self.watch_dir))
            for label, f in list(folders.items())[1:]:
                if f and os.path.normcase(os.path.abspath(f)).startswith(w + os.sep):
                    problems.append(f"{label} อยู่ภายในโฟลเดอร์เฝ้าดู ซึ่งจะทำให้ไฟล์ถูกรับซ้ำ")
        active = [p for p in self.projects if p.enabled]
        if not active:
            problems.append("ยังไม่มี Project ที่เปิดใช้งาน")
        seen: dict[str, str] = {}
        for p in active:
            key = p.model_name.lower()
            if not p.model_name:
                problems.append("มี Project ที่ยังไม่ได้ระบุชื่อ Model")
            if key in seen:
                problems.append(f"ชื่อ Model '{p.model_name}' ซ้ำกัน (ตัวพิมพ์เล็ก/ใหญ่ถือว่าเหมือนกัน)")
            seen[key] = p.model_name
            if not p.piece_template:
                problems.append(f"Project '{p.model_name}': ยังไม่ได้ระบุ Piece Template")
            if not p.extensions:
                problems.append(f"Project '{p.model_name}': ยังไม่ได้ระบุนามสกุลไฟล์")
            if self.mode == MODE_INSPECTOR and not p.report_name:
                problems.append(f"Project '{p.model_name}': ยังไม่ได้ระบุชื่อ Formatted Report ที่จะส่งออก PDF")
        if self.mode == MODE_INSPECTOR:
            if not self.inspector.workspace_manager_class:
                problems.append("โหมด Inspector: ยังไม่ได้ระบุ COM class ของ Workspace Manager (หาได้ด้วย tools/inspector_probe.py)")
            if not self.inspector.polyworks_version:
                problems.append("โหมด Inspector: ระบุเวอร์ชัน PolyWorks/IR เพื่อบันทึกกับผลทดสอบ")
        if self.max_parallel_jobs != 1:
            problems.append("การวัดพร้อมกันหลายงานยังไม่เปิดใช้ ต้องยืนยันกับ Inspector, MSL และไลเซนส์ก่อน")
        if self.spc_n < 2:
            problems.append("จำนวนชิ้นของ SPC ต้องอย่างน้อย 2")
        return problems


def check_folder_access(label: str, folder: str) -> list[str]:
    p = Path(folder)
    if not p.exists():
        return [f"{label} ไม่พบ: {folder}"]
    if not p.is_dir():
        return [f"{label} ไม่ใช่โฟลเดอร์: {folder}"]
    try:
        fd, tmp = tempfile.mkstemp(dir=p, prefix=".pwt_access_", suffix=".tmp")
        os.close(fd)
        os.remove(tmp)
    except OSError as e:
        return [f"{label} เขียน/ลบไฟล์ไม่ได้ ({e.strerror}): {folder}"]
    try:
        os.listdir(p)
    except OSError as e:
        return [f"{label} อ่านรายการไฟล์ไม่ได้ ({e.strerror}): {folder}"]
    return []
