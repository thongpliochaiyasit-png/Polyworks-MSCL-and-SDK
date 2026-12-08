"""Match a scan file name to a configured project, and order pending files."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .config import ProjectConfig, normalize_ext

# Only the "copy number" pattern that file sources append: "Name (1)", "Name (12)"
_DUP_RE = re.compile(r"^(?P<base>.*?)\s*\((?P<n>\d+)\)$")


@dataclass
class MatchResult:
    project: ProjectConfig | None
    model_from_file: str
    dup_index: int              # 0 when the file name has no "(n)" suffix
    ext: str
    reason: str = ""            # Thai text when project is None or extension rejected

    @property
    def ok(self) -> bool:
        return self.project is not None and not self.reason


def split_name(filename: str) -> tuple[str, int, str]:
    """'PumpCover (2).STL' -> ('PumpCover (2)', 2, '.stl')  (stem kept whole; index parsed)."""
    p = Path(filename)
    stem, ext = p.stem, normalize_ext(p.suffix)
    m = _DUP_RE.match(stem)
    return stem, (int(m.group("n")) if m else 0), ext


def strip_dup(stem: str) -> str | None:
    m = _DUP_RE.match(stem)
    return m.group("base").strip() if m else None


def match_file(filename: str, projects: list[ProjectConfig]) -> MatchResult:
    stem, dup, ext = split_name(filename)
    active = [p for p in projects if p.enabled]

    def lookup(name: str) -> list[ProjectConfig]:
        return [p for p in active if p.model_name.lower() == name.lower()]

    # 1) full name first (a model may legitimately be called "Bracket (2)")
    hits = lookup(stem)
    model = stem
    used_dup = 0
    if not hits:
        base = strip_dup(stem)
        if base:
            hits = lookup(base)
            model = base
            used_dup = dup
    if not hits:
        return MatchResult(None, stem, dup, ext, f"ไม่พบ Project ที่ตรงกับชื่อ Model '{stem}'")
    if len(hits) > 1:
        names = ", ".join(h.project_name for h in hits)
        return MatchResult(None, model, used_dup, ext, f"ชื่อ Model '{model}' กำกวม ตรงกับหลาย Project: {names}")
    proj = hits[0]
    if not ext:
        return MatchResult(proj, model, used_dup, ext, "ไฟล์ไม่มีนามสกุล")
    if not proj.accepts(ext):
        return MatchResult(
            proj, model, used_dup, ext,
            f"นามสกุล {ext} ไม่ตรงกับ Piece Template '{proj.piece_template}' "
            f"ของ Project '{proj.project_name}' (รองรับ: {', '.join(proj.extensions)})",
        )
    return MatchResult(proj, model, used_dup, ext)


def startup_order_key(path: str) -> tuple:
    """Order for files already waiting at start: mtime old->new, then (n), then name."""
    st = os.stat(path)
    _, dup, _ = split_name(os.path.basename(path))
    return (round(st.st_mtime, 3), dup, os.path.basename(path).lower())
