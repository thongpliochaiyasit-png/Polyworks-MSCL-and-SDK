"""Job history + checkpoints + measurement results, in SQLite (survives restart/crash)."""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# ---- job states ----
QUEUED = "queued"
WAITING_FILE = "waiting_file"
RUNNING = "running"
CANCELLING = "cancelling"
DONE = "done"
ISSUE = "issue"
STOPPED = "stopped"
RECOVERY = "recovery_review"
ACTIVE_STATES = (QUEUED, WAITING_FILE, RUNNING, CANCELLING, STOPPED, RECOVERY)

# ---- checkpoints (ordered) ----
CP_NONE = 0
CP_PROJECT_OPEN = 1
CP_PIECE_CREATED = 2
CP_SCAN_IMPORTED = 3
CP_MEASURED = 4
CP_SAVED = 5
CP_PDF_OK = 6
CP_FILE_MOVED = 7
CP_LABEL = {
    CP_NONE: "ยังไม่เริ่ม",
    CP_PROJECT_OPEN: "เปิด Project และเลือก Piece Template",
    CP_PIECE_CREATED: "สร้าง New Piece",
    CP_SCAN_IMPORTED: "นำเข้าไฟล์สแกน",
    CP_MEASURED: "วัดชิ้นงาน",
    CP_SAVED: "บันทึกผล Piece",
    CP_PDF_OK: "ส่งออก PDF และตรวจไฟล์",
    CP_FILE_MOVED: "ย้ายไฟล์สแกน",
}

STATE_LABEL = {
    QUEUED: "รอในคิว",
    WAITING_FILE: "รอไฟล์เขียนเสร็จ",
    RUNNING: "กำลังวัด",
    CANCELLING: "กำลังรอการยกเลิก",
    DONE: "สำเร็จ",
    ISSUE: "ส่งไป Issues",
    STOPPED: "หยุดโดยผู้ใช้",
    RECOVERY: "รอตรวจหลังเปิดโปรแกรมใหม่",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_path TEXT NOT NULL,
  original_name TEXT NOT NULL,
  model TEXT, project_name TEXT, project_ref TEXT, piece_template TEXT,
  piece_name TEXT,
  serial TEXT, serial_kind TEXT DEFAULT 'none',
  queued_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
  state TEXT NOT NULL, checkpoint INTEGER NOT NULL DEFAULT 0,
  progress INTEGER NOT NULL DEFAULT 0,
  result TEXT, pdf_path TEXT, final_path TEXT,
  error TEXT, failed_step TEXT,
  simulated INTEGER NOT NULL DEFAULT 1,
  engine_info TEXT,
  seq INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS measurements (
  job_id INTEGER NOT NULL REFERENCES jobs(id),
  project_name TEXT NOT NULL,
  control TEXT NOT NULL,
  value REAL, nominal REAL, tol_low REAL, tol_high REAL,
  status TEXT,
  saved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER, at TEXT NOT NULL, text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_meas ON measurements(project_name, control, saved_at);
"""


def now_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


@dataclass
class Job:
    id: int
    source_path: str
    original_name: str
    model: str = ""
    project_name: str = ""
    project_ref: str = ""
    piece_template: str = ""
    piece_name: str = ""
    serial: str = ""
    serial_kind: str = "none"       # scanned | manual | generated | none
    queued_at: str = ""
    started_at: str = ""
    finished_at: str = ""
    state: str = QUEUED
    checkpoint: int = CP_NONE
    progress: int = 0
    result: str = ""                # OK | NG
    pdf_path: str = ""
    final_path: str = ""
    error: str = ""
    failed_step: str = ""
    simulated: bool = True
    engine_info: str = ""
    seq: int = 0
    status_text: str = field(default="", compare=False)   # transient, not stored

    @property
    def has_part_reference(self) -> bool:
        return bool(self.serial)


@dataclass
class Measurement:
    control: str
    value: float
    nominal: float
    tol_low: float
    tol_high: float
    inspector_status: str = ""      # "OK"/"NG" as reported by Inspector (wins over the local check)

    @property
    def status(self) -> str:
        if self.inspector_status in ("OK", "NG"):
            return self.inspector_status
        dev = self.value - self.nominal
        return "OK" if self.tol_low <= dev <= self.tol_high else "NG"


_COLS = [f for f in Job.__dataclass_fields__ if f not in ("id", "status_text")]


class History:
    def __init__(self, db_path: str | Path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def close(self):
        with self._lock:
            self._db.close()

    # ---------- jobs ----------
    def add_job(self, job: Job) -> Job:
        with self._lock:
            if not job.seq:
                job.seq = (self._db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM jobs").fetchone()[0])
            vals = [getattr(job, c) for c in _COLS]
            cur = self._db.execute(
                f"INSERT INTO jobs ({','.join(_COLS)}) VALUES ({','.join('?' * len(_COLS))})", vals)
            job.id = cur.lastrowid
            return job

    def update(self, job: Job, **changes) -> Job:
        for k, v in changes.items():
            setattr(job, k, v)
        keys = list(changes) or _COLS
        with self._lock:
            self._db.execute(
                f"UPDATE jobs SET {','.join(k + '=?' for k in keys)} WHERE id=?",
                [getattr(job, k) for k in keys] + [job.id])
        return job

    def _row_to_job(self, r) -> Job:
        d = dict(r)
        d["simulated"] = bool(d["simulated"])
        return Job(**d)

    def get(self, job_id: int) -> Job | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._row_to_job(r) if r else None

    def jobs(self, states: tuple[str, ...] | None = None, limit: int = 1000) -> list[Job]:
        with self._lock:
            if states:
                q = f"SELECT * FROM jobs WHERE state IN ({','.join('?' * len(states))}) ORDER BY seq LIMIT ?"
                rows = self._db.execute(q, (*states, limit)).fetchall()
            else:
                rows = self._db.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [self._row_to_job(r) for r in rows]

    def active_source_paths(self) -> set[str]:
        return {j.source_path for j in self.jobs(ACTIVE_STATES)}

    def piece_name_taken(self, name: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM jobs WHERE piece_name=?", (name,)).fetchone() is not None

    # ---------- events ----------
    def log(self, job_id: int | None, text: str) -> None:
        with self._lock:
            self._db.execute("INSERT INTO events (job_id, at, text) VALUES (?,?,?)", (job_id, now_iso(), text))

    def events(self, job_id: int) -> list[tuple[str, str]]:
        with self._lock:
            return [(r["at"], r["text"]) for r in
                    self._db.execute("SELECT at, text FROM events WHERE job_id=? ORDER BY id", (job_id,))]

    # ---------- measurements / SPC ----------
    def save_measurements(self, job: Job, meas: list[Measurement]) -> None:
        at = now_iso()
        with self._lock:
            self._db.execute("DELETE FROM measurements WHERE job_id=?", (job.id,))
            self._db.executemany(
                "INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?,?)",
                [(job.id, job.project_name, m.control, m.value, m.nominal, m.tol_low, m.tol_high, m.status, at)
                 for m in meas])

    def measurements(self, job_id: int) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM measurements WHERE job_id=?", (job_id,))]

    def controls(self, project_name: str) -> list[str]:
        with self._lock:
            return [r[0] for r in self._db.execute(
                "SELECT DISTINCT control FROM measurements WHERE project_name=? ORDER BY control", (project_name,))]

    def spc_projects(self) -> list[str]:
        with self._lock:
            return [r[0] for r in self._db.execute(
                "SELECT DISTINCT project_name FROM measurements ORDER BY project_name")]

    def spc_series(self, project_name: str, control: str, n: int, simulated: bool | None = None) -> list[dict]:
        """Last n *saved* pieces (OK and NG) for project/control, oldest first.
        A piece enters only after its results were saved (checkpoint >= CP_SAVED)."""
        q = ("SELECT j.id, j.piece_name, j.serial, j.result, j.simulated, m.value, m.nominal, m.tol_low,"
             " m.tol_high, m.status, m.saved_at FROM measurements m JOIN jobs j ON j.id=m.job_id"
             " WHERE m.project_name=? AND m.control=? AND j.checkpoint>=?")
        args: list = [project_name, control, CP_SAVED]
        if simulated is not None:
            q += " AND j.simulated=?"
            args.append(int(simulated))
        q += " ORDER BY m.saved_at DESC, j.id DESC LIMIT ?"
        args.append(n)
        with self._lock:
            rows = [dict(r) for r in self._db.execute(q, args)]
        return list(reversed(rows))
