"""File readiness checks and safe moves (never overwrite)."""
from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

IGNORED_SUFFIXES = (".tmp", ".part", ".crdownload", ".partial", ".lock")


def is_candidate(name: str, done_marker_ext: str = "") -> bool:
    low = name.lower()
    if low.startswith((".", "~$", "~")):
        return False
    if low.endswith(IGNORED_SUFFIXES):
        return False
    if low.endswith(".reason.txt"):
        return False
    if done_marker_ext and low.endswith(done_marker_ext.lower()):
        return False
    return True


@dataclass
class _Obs:
    size: int
    mtime: float
    since: float


class ReadinessChecker:
    """A file is ready when:
       * the optional done-marker exists (if configured), and
       * size + mtime have not changed for `stable_seconds`, and
       * it can be opened for reading *and* for exclusive-ish write access
         (on Windows a file still being written by another process fails here).
    """

    def __init__(self, stable_seconds: float = 3.0, done_marker_ext: str = "", clock=time.monotonic):
        self.stable_seconds = stable_seconds
        self.done_marker_ext = done_marker_ext
        self.clock = clock
        self._obs: dict[str, _Obs] = {}

    def check(self, path: str) -> tuple[bool, str]:
        try:
            st = os.stat(path)
        except FileNotFoundError:
            self._obs.pop(path, None)
            return False, "ไม่พบไฟล์"
        if self.done_marker_ext and not os.path.exists(path + self.done_marker_ext):
            return False, f"รอสัญญาณไฟล์ {self.done_marker_ext} จากต้นทาง"
        now = self.clock()
        o = self._obs.get(path)
        if o is None or o.size != st.st_size or o.mtime != st.st_mtime:
            self._obs[path] = _Obs(st.st_size, st.st_mtime, now)
            if self.stable_seconds > 0:
                return False, "ไฟล์กำลังถูกเขียน (ขนาด/เวลาเปลี่ยน)"
            o = self._obs[path]
        if now - o.since < self.stable_seconds:
            return False, f"รอไฟล์นิ่ง {self.stable_seconds - (now - o.since):.0f} วินาที"
        if st.st_size == 0:
            return False, "ไฟล์ขนาด 0 ไบต์"
        try:
            with open(path, "rb") as f:
                f.read(1)
            # append-mode open fails on Windows while the writer holds the file without share-write
            with open(path, "ab"):
                pass
        except OSError as e:
            return False, f"ไฟล์ยังถูกใช้งานอยู่ ({e.strerror})"
        return True, ""

    def forget(self, path: str) -> None:
        self._obs.pop(path, None)


def unique_path(folder: str | Path, filename: str) -> Path:
    folder = Path(folder)
    target = folder / filename
    if not target.exists():
        return target
    stem, ext = os.path.splitext(filename)
    i = 2
    while True:
        cand = folder / f"{stem}_{i}{ext}"
        if not cand.exists():
            return cand
        i += 1


def safe_move(src: str | Path, folder: str | Path, retries: int = 5) -> Path:
    Path(folder).mkdir(parents=True, exist_ok=True)
    last: Exception | None = None
    for _ in range(retries):
        target = unique_path(folder, Path(src).name)
        try:
            shutil.move(str(src), str(target))
            # also carry a done-marker sidecar if present
            return target
        except OSError as e:          # file briefly locked by AV/indexer
            last = e
            time.sleep(0.5)
    raise last  # type: ignore[misc]


def write_reason(moved_file: Path, lines: list[str]) -> Path:
    reason = moved_file.with_name(moved_file.name + ".reason.txt")
    reason.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return reason
