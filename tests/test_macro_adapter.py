"""MacroInspector contract test with a fake runner (no PolyWorks). Not an Inspector test."""
import sys
from pathlib import Path

import pytest

from pwt_scan.core.config import InspectorConfig
from pwt_scan.core.history import Job
from pwt_scan.core.inspector import STEP_MACROS, MacroInspector, StepError

HERE = Path(__file__).parent


def make(tmp_path, body="# STATUS {{STATUS_FILE}}\n# CSV {{RESULTS_CSV}}\n# PDF {{PDF_PATH}}\n"):
    md = tmp_path / "msl"
    md.mkdir()
    for f in STEP_MACROS.values():
        (md / f).write_text(body, encoding="utf-8")
    cfg = InspectorConfig(runner_command=f'"{sys.executable}" "{HERE / "fake_runner.py"}" "{{macro}}"',
                          macro_dir=str(md), step_timeout_s=30, polyworks_version="TEST")
    return MacroInspector(cfg, tmp_path / "work"), md


def job():
    return Job(7, "C:/x/PumpCover.stl", "PumpCover.stl", project_name="PumpCover",
               piece_template="PT", piece_name="PumpCover_20261208_120000")


def test_contract_roundtrip(tmp_path):
    a, _ = make(tmp_path)
    assert a.check_ready() == []
    j = job()
    a.open_project(j); a.create_piece(j); a.import_scan(j, "C:/x/PumpCover.stl"); a.measure(j)
    m = a.save_piece(j)
    assert [x.control for x in m] == ["Dia", "Len"] and m[1].status == "NG"
    pdf = tmp_path / "out.pdf"
    a.export_pdf(j, str(pdf))
    assert pdf.exists()
    rendered = (tmp_path / "work" / "job_7" / STEP_MACROS["export_pdf"]).read_text()
    assert "{{" not in rendered


def test_macro_error_is_reported(tmp_path):
    a, _ = make(tmp_path, "# STATUS {{STATUS_FILE}}\n# FAIL yes\n")
    with pytest.raises(StepError, match="simulated macro failure"):
        a.open_project(job())


def test_shipped_templates_are_refused_until_filled():
    cfg = InspectorConfig(runner_command="x {macro}")
    a = MacroInspector(cfg, "/tmp/w")
    probs = a.check_ready()
    assert len(probs) == len(STEP_MACROS) and all("Command History" in p for p in probs)
    with pytest.raises(StepError, match="ยังไม่มีคำสั่ง MSL จริง"):
        a.open_project(job())
