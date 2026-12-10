"""End-to-end with the shipped examples/config_IMPart.json and the real main window (offscreen):
a scan dropped into Watch must make the app start PolyWorks (when it is not running), open the
Workspace and the Inspector project with Workspace Manager commands, then run the job to Success.
PolyWorks itself is faked (no COM on this machine) - this is NOT a test against a real Inspector."""
import os
import re
import shutil
import sys
import time
import types
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from pwt_scan.core import polyworks_com as pc  # noqa: E402
from pwt_scan.core.config import AppConfig  # noqa: E402
from test_com_adapter import OK, FAIL, FakeCC  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class InspectorCC(FakeCC):
    def ScriptExecuteFromBuffer(self, script, args):
        m = re.search(r'FILE IMPORT_DATA POLYGONAL_MODEL \( "([^"]+)"', script)
        if m:
            self.source = m.group(1)
        return super().ScriptExecuteFromBuffer(script, args)


def test_scan_in_watch_folder_auto_opens_polyworks_workspace_and_project(tmp_path, monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from pwt_scan.ui.main_window import MainWindow

    # the user's own config; only the Windows paths are moved into tmp
    cfg = AppConfig.load(ROOT / "examples" / "config_IMPart.json")
    for k in ("watch_dir", "success_dir", "issues_dir", "pdf_dir"):
        d = tmp_path / Path(getattr(cfg, k).replace("\\", "/")).name
        d.mkdir()
        setattr(cfg, k, str(d))
    pwk = tmp_path / "Auto Inspection.pwk"
    pwk.write_bytes(b"pwk")
    cfg.projects[0].project_ref = str(pwk)
    cfg.inspector.macro_dir = str(ROOT / "msl")
    data = tmp_path / "data"
    data.mkdir()
    cfg.save(data / "config.json")

    # --- fake PolyWorks: not running until launched; project not open until START USING_OBJECTS
    state = {"launched": [], "ws_open": False, "project_open": False, "module_start": 0}
    insp_cc = InspectorCC()
    insp_cc.templates = ["template 1"]
    insp_cc.props = ["Serial number"]
    insp_cc.reports = ["report 1"]

    class WMCC(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            self.scripts.append(script)
            if "FILE OPEN_WORKSPACE" in script:
                state["ws_open"] = True
            if "SET_AS_ACTIVE" in script and not state["ws_open"]:
                return FAIL
            if "COUNT GET" in script:
                self.vars["pwt_n"] = ["1"]
            if "NAME GET" in script:
                self.vars["pwt_p1"] = ["IMPart"]
            if "MODULE POLYWORKS_INSPECTOR START USING_OBJECTS" in script:
                state["project_open"] = True
            return OK

    wmcc = WMCC()

    class Proj:
        def CommandCenterCreate(self):
            return insp_cc

    class Mod:
        def QueryInterface(self, iid):
            return self

        def ProjectGetCurrent(self):
            return Proj()

    class WM:
        def CommandCenterCreate(self):
            return wmcc

        def ModuleGet(self, path, name):
            return Mod() if state["project_open"] else None

        def RunningModulesGet(self):
            return ([], [], [])

        def ModuleStart(self, *a):
            state["module_start"] += 1
            raise AssertionError("ModuleStart must not be used")

    def get_active(class_id, interface=None):
        assert class_id == "InnovMetric.PolyWorks.WorkspaceManager.26"
        if not state["launched"]:
            raise OSError("Operation unavailable")      # PolyWorks closed
        return WM()

    fake_comtypes = types.SimpleNamespace(CoInitializeEx=lambda *a: None, COINIT_APARTMENTTHREADED=2,
                                          client=types.SimpleNamespace(GetActiveObject=get_active))
    monkeypatch.setattr(pc, "AVAILABLE", True)
    monkeypatch.setattr(pc, "comtypes", fake_comtypes, raising=False)
    monkeypatch.setattr(pc, "IIMWorkspaceManager2", object(), raising=False)
    monkeypatch.setattr(pc, "IIMInspect", object(), raising=False)
    monkeypatch.setattr(pc, "_launch_polyworks", lambda p, exe: state["launched"].append((p, exe)))
    real_sleep = time.sleep
    monkeypatch.setattr(time, "sleep", lambda s: real_sleep(min(s, 0.05)))

    w = MainWindow(data)
    try:
        assert w.cb_mode.currentData() == "inspector" and w.tabs.currentIndex() == 0
        w.on_start()
        assert w.engine.monitoring
        scan = Path(cfg.watch_dir) / "IMPart.stl"
        scan.write_bytes(b"solid x\nendsolid x\n")
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline and not any(Path(cfg.success_dir).iterdir()) \
                and not any(Path(cfg.issues_dir).iterdir()):
            app.processEvents()
            real_sleep(0.05)
        issues = list(Path(cfg.issues_dir).rglob("*reason*"))
        assert not issues, issues and issues[0].read_text(encoding="utf-8")
        assert [p.name for p in Path(cfg.success_dir).iterdir()] == ["IMPart.stl"]
    finally:
        w.engine.shutdown()
        w.close()

    assert state["launched"] == [(str(pwk), "")]          # PolyWorks started with the configured .pwk
    sent = "\n".join(wmcc.scripts)
    assert f'FILE OPEN_WORKSPACE ( {{ "{pwk}" }} )' in sent
    assert 'TREEVIEW POLYWORKS_INSPECTOR_PROJECT SELECT ( 1, "On" )' in sent
    assert 'MODULE POLYWORKS_INSPECTOR START USING_OBJECTS ( , , pwt_mid, "On", "Premium" )' in sent
    assert state["module_start"] == 0
    job_sent = "\n".join(insp_cc.scripts)
    assert re.search(r'PIECE NEW \( "IMPart_\d{8}_\d{6}", "template 1" \)', job_sent)
    assert "PIECE PLAY_EXTRACTION" in job_sent and "FILE SAVE_PROJECT" in job_sent
    assert list(Path(cfg.pdf_dir).glob("*.pdf"))
