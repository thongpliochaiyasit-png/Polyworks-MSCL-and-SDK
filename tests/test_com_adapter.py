"""ComInspector with a fake IIMCommandCenter (no PolyWorks). Checks the MSCL that would be sent
and the COM call sequence. This is NOT a test against a real Inspector."""
import re
from pathlib import Path

import pytest

from pwt_scan.core.config import AppConfig, InspectorConfig, ProjectConfig
from pwt_scan.core.history import Job
from pwt_scan.core.inspector import ComInspector, StepError, msl_str
from pwt_scan.core.polyworks_com import CommandCenter

OK, FAIL = 0, 7


class FakeCC:
    """Mimics IIMCommandCenter as exposed by comtypes (out params returned as tuples)."""
    def __init__(self, fail_on=None):
        self.scripts, self.vars, self.fail_on = [], {}, fail_on
        self.data_objects, self.import_adds = ["IMPart.stl"], False
        self.source = ""
        self.reports = ["report 1", "Report OK-NG"]
        self.templates, self.props, self.piece_new_ok = ["PT Scan", "PT"], ["Serial Number"], True

    def ScriptExecuteFromBuffer(self, script, args):
        self.scripts.append(script)
        if self.fail_on and self.fail_on in script:
            return FAIL
        if "PIECE TEMPLATE NAME ALL GET" in script:
            self.vars.update(pwt_tpls=list(self.templates), pwt_props=list(self.props),
                             pwt_e1=["No Error"], pwt_e2=["No Error"])
        if "PIECE NEW (" in script:
            self.vars.update(pwt_e1=["No Error"] if self.piece_new_ok else ["Error"],
                             pwt_m1=[""] if self.piece_new_ok else ["Piece template not found"])
        if "PIECE PROPERTIES CUSTOMIZABLE (" in script:
            self.vars.update(pwt_e1=["No Error"])
        if "TREEVIEW FORMATTED_REPORT NAME ALL GET" in script:
            self.vars["pwt_reports"] = list(self.reports)
        m = re.search(r'EDIT OBJECT DELETE \( \{ "([^"]+)" \} \)', script)
        if m and m.group(1) in self.data_objects:
            self.data_objects.remove(m.group(1))
        if "TREEVIEW DATA PROPERTIES SOURCE_FILE PATH GET" in script:
            self.vars.update(pwt_src=[self.source], pwt_pts=["1000"])
        if "TREEVIEW DATA NAME ALL GET" in script:
            self.vars["pwt_data"] = list(self.data_objects)
        if "FILE IMPORT_DATA POLYGONAL_MODEL" in script and self.import_adds:
            self.data_objects.append("IMPart.stl (2)")
        if "MEASURE CONTROL_VIEW CONTROL NAME ALL GET" in script:
            self.vars["pwt_ctrls"] = ["Diameter", "Flatness"]
            self.vars["pwt_objs"] = ["Circle 1", "Plane Top"]
        m = re.search(r'MEASURE CONTROL MEASURED GET \( "([^"]+)"', script)
        if m:
            dia = m.group(1) == "Diameter"
            self.vars.update(pwt_meas=["20.08" if dia else "0.02"], pwt_nom=["20" if dia else "0"],
                             pwt_utl=["0.05"], pwt_uwl=["0.04"], pwt_lwl=["-0.04"], pwt_ltl=["-0.05"],
                             pwt_test=["Beyond upper tolerance limit" if dia else "Within positive safe zone"],
                             **{f"pwt_e{i}": ["No Error"] for i in range(1, 6)})
        m = re.search(r'FILE EXPORT_FORMATTED_REPORT PDF \( "([^"]+)"', script)
        if m:
            Path(m.group(1)).write_bytes(b"%PDF fake")
        return OK

    def ReturnValueIsSuccess(self, rc):
        return 1 if rc == OK else 0

    def ReturnValueGetAsString(self, rc):
        return "Error: fake failure"

    def ScriptVariableGetNbValues(self, name):
        return len(self.vars[name]) if name in self.vars else -1

    def ScriptVariableGetValueAsString(self, name, index):
        return self.vars[name][index - 1], OK


def make(fail_on=None, serial_property="Serial Number"):
    cfg = AppConfig(projects=[ProjectConfig("PumpCover", project_ref=r"D:\PW\Plant.pwk", piece_template="PT Scan",
                                            extensions=[".stl"], report_name="Report OK-NG", control_view="SPC",
                                            data_object="IMPart.stl", alignment_group="alignment group 1",
                                            alignment_name="best-fit to ref 1", measure_objects=["circle 1", "surf pt 1"],
                                            measure_method="extract")],
                    inspector=InspectorConfig(workspace_manager_class="X", serial_property=serial_property))
    fake = FakeCC(fail_on)
    opened = []
    a = ComInspector(cfg, session_factory=lambda job: (opened.append(job.project_name), CommandCenter(fake))[1])
    return a, fake, opened


def job():
    return Job(1, r"C:\scan\PumpCover (1).stl", "PumpCover (1).stl", model="PumpCover", project_name="PumpCover",
               project_ref=r"D:\PW\Plant.pwk", piece_template="PT Scan", piece_name="PumpCover_20261208_182115",
               serial="SN-001")


def test_full_job_sequence(tmp_path):
    a, fake, opened = make()
    j = job()
    a.open_project(j); a.create_piece(j); a.import_scan(j, j.source_path); a.measure(j)
    meas = a.save_piece(j)
    pdf = tmp_path / "r.pdf"
    a.export_pdf(j, str(pdf))
    assert opened == ["PumpCover"]
    sent = "\n".join(fake.scripts)
    assert 'PIECE NEW ( "PumpCover_20261208_182115", "PT Scan" )' in sent
    assert 'PIECE PROPERTIES CUSTOMIZABLE ( "PumpCover_20261208_182115", { "Serial Number" }, { "SN-001" } )' in sent
    assert re.search(r'FILE IMPORT_DATA POLYGONAL_MODEL \( ".*PumpCover \(1\)\.stl", "stl", "IMPart.stl" \)', sent)
    assert 'ALIGN DATA_ALIGNMENT ACTIVE ( "alignment group 1", "best-fit to ref 1", "Off" )' in sent
    assert 'MEASURE EXTRACT MEASURED ( { "circle 1", "surf pt 1" } )' in sent
    assert "PIECE PLAY_INSPECTION\r\n" not in sent and "FILE SAVE_PROJECT" in sent
    assert 'MEASURE CONTROL_VIEW CONTROL NAME ALL GET ( "SPC", pwt_ctrls, pwt_objs )' in sent
    assert f'FILE EXPORT_FORMATTED_REPORT PDF ( "{pdf}", "Off", "Report OK-NG" )' in sent
    assert "{{" not in sent and "# Commands verified" not in sent   # template comments + placeholders stripped
    assert [(m.control, m.status) for m in meas] == [("Circle 1 / Diameter", "NG"), ("Plane Top / Flatness", "OK")]
    assert meas[0].value == 20.08 and meas[0].tol_high == 0.05
    assert pdf.exists()


def test_no_serial_property_skips_serial_line():
    a, fake, _ = make(serial_property="")
    j = job()
    a.open_project(j); a.create_piece(j)
    assert "PIECE PROPERTIES" not in "\n".join(fake.scripts)


def test_inspector_error_becomes_step_error():
    a, fake, _ = make(fail_on="MEASURE EXTRACT MEASURED")
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="fake failure"):
        a.measure(j)


def test_unsupported_format_and_bad_chars():
    a, _, _ = make()
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="POLYGONAL_MODEL"):
        a.import_scan(j, r"C:\scan\x.stp")
    with pytest.raises(StepError):
        msl_str('bad"name')


def test_shipped_macros_exist():
    a, _, _ = make()
    probs = [p for p in a.check_ready() if "COM" not in p]
    assert probs == []


class VersionedCC(FakeCC):
    """Compiles only scripts whose first line is VERSION "8.0" with CRLF line endings."""
    def ScriptExecuteFromBuffer(self, script, args):
        if not script.startswith('version "8.0"\r\n'):
            self.scripts.append(script)
            return FAIL
        return super().ScriptExecuteFromBuffer(script, args)


def test_version_header_is_detected_and_used():
    fake = VersionedCC()
    cc = CommandCenter(fake, version=None)
    cc.run_script("PIECE PLAY_INSPECTION\n")
    assert cc.version == "8.0" and cc.newline == "\r\n"
    assert fake.scripts[-1].startswith('version "8.0"\r\n#=')
    assert fake.scripts[-1].endswith("PIECE PLAY_INSPECTION\r\n")


def test_default_header_is_version_7():
    fake = FakeCC()
    CommandCenter(fake).run_script("PIECE PLAY_INSPECTION\n")
    assert fake.scripts[0].splitlines()[0] == 'version "7.0"'
    assert len(fake.scripts) == 1          # no detection round-trips


def test_no_dialect_compiles_reports_error():
    class Never(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            return FAIL
    with pytest.raises(Exception, match="คอมไพล์ผ่าน"):
        CommandCenter(Never(), version=None).run_script("PIECE PLAY_INSPECTION\n")


class EmptyViewCC(FakeCC):
    def ScriptExecuteFromBuffer(self, script, args):
        rc = super().ScriptExecuteFromBuffer(script, args)
        if "PIECE TEMPLATE NAME ALL GET" in script:
            self.vars.update(pwt_tpls=list(self.templates), pwt_props=list(self.props),
                             pwt_e1=["No Error"], pwt_e2=["No Error"])
        if "PIECE NEW (" in script:
            self.vars.update(pwt_e1=["No Error"] if self.piece_new_ok else ["Error"],
                             pwt_m1=[""] if self.piece_new_ok else ["Piece template not found"])
        if "PIECE PROPERTIES CUSTOMIZABLE (" in script:
            self.vars.update(pwt_e1=["No Error"])
        m = re.search(r'EDIT OBJECT DELETE \( \{ "([^"]+)" \} \)', script)
        if m and m.group(1) in self.data_objects:
            self.data_objects.remove(m.group(1))
        if "TREEVIEW DATA PROPERTIES SOURCE_FILE PATH GET" in script:
            self.vars.update(pwt_src=[self.source], pwt_pts=["1000"])
        if "TREEVIEW DATA NAME ALL GET" in script:
            self.vars["pwt_data"] = list(self.data_objects)
        if "FILE IMPORT_DATA POLYGONAL_MODEL" in script and self.import_adds:
            self.data_objects.append("IMPart.stl (2)")
        if "MEASURE CONTROL_VIEW CONTROL NAME ALL GET" in script:
            self.vars["pwt_ctrls"], self.vars["pwt_objs"] = [], []
        if "TREEVIEW FEATURE NAME ALL GET" in script:
            self.vars["pwt_objs"] = ["cylinder 22", "cylinder 23"]
        if "MEASURE CONTROL NAME ALL GET" in script:
            self.vars["pwt_ctrls"] = ["Dia"]
        return rc


def test_empty_control_view_falls_back_to_features():
    cfg = AppConfig(projects=[ProjectConfig("PumpCover", piece_template="PT", report_name="r", control_view="control view 1")])
    fake = EmptyViewCC()
    a = ComInspector(cfg, session_factory=lambda job: CommandCenter(fake))
    j = job()
    a.open_project(j)
    ctrls, objs = a.list_controls(j, "control view 1")
    assert list(zip(objs, ctrls)) == [("cylinder 22", "Dia"), ("cylinder 23", "Dia")]
    assert 'TREEVIEW FEATURE NAME ALL GET ( pwt_objs, "On", "On" )' in "\n".join(fake.scripts)


def test_unavailable_value_is_skipped_not_fatal():
    class PartCC(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            rc = super().ScriptExecuteFromBuffer(script, args)
            if 'MEASURED GET ( "Flatness"' in script:
                self.vars["pwt_e1"], self.vars["pwt_m1"] = ["Error"], ["Control is not measured"]
            return rc
    a, _, _ = make()
    fake = PartCC()
    a._factory = lambda job: CommandCenter(fake)
    j = job()
    a.open_project(j)
    meas = a.save_piece(j)
    assert [m.control for m in meas] == ["Circle 1 / Diameter"]
    assert "not measured" in a.last_missing[0]


def test_measure_objects_default_to_all_features_and_points():
    class ObjCC(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            rc = super().ScriptExecuteFromBuffer(script, args)
            if "TREEVIEW COMPARISON_POINT NAME ALL GET" in script:
                self.vars["pwt_feats"], self.vars["pwt_cpts"] = ["circle 1", "slot 1"], ["surf pt 1"]
            return rc
    cfg = AppConfig(projects=[ProjectConfig("PumpCover", piece_template="PT", report_name="r",
                                            measure_method="extract")])
    fake = ObjCC()
    a = ComInspector(cfg, session_factory=lambda job: CommandCenter(fake))
    j = job()
    a.open_project(j)
    a.measure(j)
    sent = "\n".join(fake.scripts)
    assert 'MEASURE EXTRACT MEASURED ( { "circle 1", "slot 1", "surf pt 1" } )' in sent
    assert "ALIGN DATA_ALIGNMENT" not in sent


def test_missing_nominal_is_not_a_failure():
    """Real IR6 result (IMPart, surf pt 1-4): Surface Distance has no nominal value."""
    class NoNomCC(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            rc = super().ScriptExecuteFromBuffer(script, args)
            if 'MEASURED GET ( "Flatness"' in script:
                self.vars.update(pwt_meas=["0.3448"], pwt_dev=["0.3448"], pwt_nom=[],
                                 pwt_utl=["0.5"], pwt_ltl=["-0.5"], pwt_test=["Within upper warning zone"],
                                 pwt_e2=["Error"], pwt_m2=["The control does not have a nominal value."])
            return rc
    a, _, _ = make()
    fake = NoNomCC()
    a._factory = lambda job: CommandCenter(fake)
    j = job()
    a.open_project(j)
    meas = {m.control: m for m in a.save_piece(j)}
    flat = meas["Plane Top / Flatness"]
    assert flat.nominal == 0.0 and flat.status == "OK"
    assert a.last_missing == []


def test_import_replaces_existing_data_object():
    a, fake, _ = make()
    j = job()
    a.open_project(j)
    a.import_scan(j, j.source_path if hasattr(j, "source_path") else r"C:\scan\PumpCover (1).stl")
    sent = "\n".join(fake.scripts)
    assert 'TREEVIEW OBJECT SELECT ( { "IMPart.stl" }, "On" )' in sent
    assert re.search(r'FILE IMPORT_DATA POLYGONAL_MODEL \( ".*", "stl", "IMPart.stl" \)', sent)
    assert "PIECE PLAY_EXTRACTION\r\n" not in sent


def test_import_added_as_new_object_is_moved_into_target():
    a, fake, _ = make()
    fake.import_adds = True
    j = job()
    a.open_project(j)
    a.import_scan(j, r"C:\scan\PumpCover (1).stl")
    sent = "\n".join(fake.scripts)
    assert 'TREEVIEW OBJECT_ELEMENTS SELECT ALL ( { "IMPart.stl (2)" } )' in sent
    assert 'DATA REPLACE FROM_SELECTED_ELEMENTS ( "Move", "IMPart.stl" )' in sent
    assert 'EDIT OBJECT DELETE ( { "IMPart.stl (2)" } )' in sent
    assert fake.data_objects == ["IMPart.stl"]
    assert "DATA REPLACE FROM_SELECTED_ELEMENTS" in a.notes[0]



def test_import_not_replaced_is_detected_by_source_file():
    a, fake, _ = make()
    fake.source = r"C:\old\IMPart.stl"
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="ไม่ได้ replace"):
        a.import_scan(j, r"C:\scan\PumpCover (1).stl")


def test_import_refuses_unknown_data_object():
    a, fake, _ = make()
    fake.data_objects = ["Scan A"]
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="IMPart.stl"):
        a.import_scan(j, r"C:\scan\PumpCover (1).stl")
    assert not any("FILE IMPORT_DATA" in s for s in fake.scripts)


def test_import_without_configured_object_uses_first_data_object():
    cfg = AppConfig(projects=[ProjectConfig("PumpCover", piece_template="PT", report_name="r")])
    fake = FakeCC()
    fake.data_objects = ["scan 1", "scan 2"]
    a = ComInspector(cfg, session_factory=lambda job: CommandCenter(fake))
    j = job()
    a.open_project(j)
    a.import_scan(j, r"C:\scan\PumpCover (1).stl")
    assert re.search(r'POLYGONAL_MODEL \( ".*", "stl", "scan 1" \)', "\n".join(fake.scripts))


def test_wrong_piece_template_is_reported_before_piece_new():
    a, fake, _ = make()
    fake.templates = ["template 1"]
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="template 1"):
        a.create_piece(j)
    assert not any("PIECE NEW (" in s for s in fake.scripts)


def test_piece_new_error_message_is_shown():
    a, fake, _ = make()
    fake.piece_new_ok = False
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="Piece template not found"):
        a.create_piece(j)
    assert not any("PIECE PROPERTIES CUSTOMIZABLE (" in s for s in fake.scripts)


def test_missing_serial_property_is_a_note_not_a_failure():
    a, fake, _ = make()
    fake.props = ["Operator"]
    j = job()
    a.open_project(j)
    a.create_piece(j)
    assert not any("PIECE PROPERTIES CUSTOMIZABLE (" in s for s in fake.scripts)
    assert "Serial Number" in a.notes[0]



class PlayCC(FakeCC):
    """Sequence commands for Play Inspection mode."""
    def __init__(self, seqs=(), types=("Data Object", "Alignment", "Measurement Object")):
        super().__init__()
        self.seqs, self.types = list(seqs), list(types)

    def ScriptExecuteFromBuffer(self, script, args):
        rc = super().ScriptExecuteFromBuffer(script, args)
        if "SEQUENCE NAME ALL GET" in script:
            self.vars["pwt_seqs"] = list(self.seqs)
        m = re.search(r'SEQUENCE CREATE FROM_AUTOGENERATED_SEQUENCE \( "([^"]+)"', script)
        if m:
            self.seqs.append(m.group(1))
        if "SEQUENCE STEP COUNT GET" in script:
            self.vars["pwt_n"] = [str(len(self.types))]
        m = re.search(r"SEQUENCE STEP TYPE GET \( \"[^\"]+\", (\d+), pwt_t \)", script)
        if m:
            self.vars["pwt_t"] = [self.types[int(m.group(1)) - 1]]
        if "TREEVIEW FORMATTED_REPORT NAME ALL GET" in script:
            self.vars["pwt_reports"] = ["report 1"]
        return rc


def _play_inspector(fake, **kw):
    kw.setdefault("measure_method", "play_inspection")
    cfg = AppConfig(projects=[ProjectConfig("PumpCover", piece_template="PT", **kw)])
    a = ComInspector(cfg, session_factory=lambda job: CommandCenter(fake))
    j = job()
    a.open_project(j)
    return a, j


def test_play_inspection_creates_sequence_and_skips_data_steps():
    fake = PlayCC()
    a, j = _play_inspector(fake)
    a.measure(j)
    sent = "\n".join(fake.scripts)
    assert 'SEQUENCE CREATE FROM_AUTOGENERATED_SEQUENCE ( "PWT Auto Sequence", "PWT Scan Processing" )' in sent
    assert 'SEQUENCE ACTIVE ( "Custom", "PWT Auto Sequence" )' in sent
    assert 'SEQUENCE STEP IGNORE ( "PWT Auto Sequence", { 1 } )' in sent
    assert sent.index("SEQUENCE STEP IGNORE") < sent.index("PIECE PLAY_INSPECTION\r\n") \
        or sent.rstrip().endswith("PIECE PLAY_INSPECTION")
    assert "MEASURE EXTRACT" not in sent
    assert "สร้าง Sequence" in a.notes[0]


def test_play_inspection_reuses_existing_sequence():
    fake = PlayCC(seqs=["PWT Auto Sequence"], types=("Alignment", "Measurement Object"))
    a, j = _play_inspector(fake)
    a.measure(j)
    sent = "\n".join(fake.scripts)
    assert "SEQUENCE CREATE" not in sent and "SEQUENCE STEP IGNORE" not in sent
    assert "PIECE PLAY_INSPECTION" in sent


def test_named_sequence_must_exist():
    fake = PlayCC(seqs=["Other"])
    a, j = _play_inspector(fake, sequence_name="My Seq")
    with pytest.raises(StepError, match="My Seq"):
        a.measure(j)


def test_pdf_uses_first_report_when_not_configured(tmp_path):
    fake = PlayCC()
    a, j = _play_inspector(fake)
    a.export_pdf(j, str(tmp_path / "x.pdf"))
    assert re.search(r'FILE EXPORT_FORMATTED_REPORT PDF \( ".*x\.pdf", "Off", "report 1" \)', "\n".join(fake.scripts))


def test_project_not_open_is_opened_with_workspace_manager_commands(monkeypatch):
    from pwt_scan.core import polyworks_com as pc
    monkeypatch.setattr(pc, "IIMInspect", object(), raising=False)
    monkeypatch.setattr("time.sleep", lambda s: None)

    class Proj:
        def CommandCenterCreate(self):
            return FakeCC()

    class Mod:
        def QueryInterface(self, iid):
            return self

        def ProjectGetCurrent(self):
            return Proj()

    class WMCC(FakeCC):
        opened = False

        def ScriptExecuteFromBuffer(self, script, args):
            self.scripts.append(script)
            if "FILE OPEN_WORKSPACE" in script:
                WMCC.opened = True
            if "COUNT GET" in script:
                self.vars["pwt_n"] = ["2"]
            if "NAME GET" in script:
                self.vars.update(pwt_p1=["Other"], pwt_p2=["IMPart"])
            return FAIL if "SET_AS_ACTIVE" in script and not WMCC.opened else OK

    wmcc = WMCC()

    class WM:
        gets = 0

        def CommandCenterCreate(self):
            return wmcc

        def ModuleGet(self, pwk, name):
            WM.gets += 1
            return Mod() if WM.gets >= 3 else None

        def ModuleStart(self, t, pwk, name):
            raise AssertionError("ModuleStart closed the workspace on 2026 IR6 - must not be used")

    logs = []
    cc = pc.inspector_command_center(WM(), r"C:\W\a.pwk", "IMPart", True, timeout_s=60, log=logs.append)
    assert isinstance(cc, CommandCenter) and WM.gets == 3
    sent = "\n".join(wmcc.scripts)
    assert 'WORKSPACE SET_AS_ACTIVE ( "C:\\W\\a.pwk" )' in sent
    assert 'FILE OPEN_WORKSPACE ( { "C:\\W\\a.pwk" } )' in sent
    assert 'TREEVIEW POLYWORKS_INSPECTOR_PROJECT SELECT ( 2, "On" )' in sent
    assert 'MODULE POLYWORKS_INSPECTOR START USING_OBJECTS ( , , pwt_mid, "On", "Premium" )' in sent
    assert all(sc.startswith('version "7.0"') for sc in wmcc.scripts)
    assert "OPEN_WORKSPACE" in logs[0] and "START USING_OBJECTS" in logs[1] and "แล้ว" in logs[-1]


def test_workspace_projects_lists_names(monkeypatch):
    from pwt_scan.core import polyworks_com as pc

    class WMCC(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            self.scripts.append(script)
            if "COUNT GET" in script:
                self.vars["pwt_n"] = ["2"]
            if "NAME GET" in script:
                self.vars.update(pwt_p1=["IMPart"], pwt_p2=["ThrottleBody"])
            return OK

    wmcc = WMCC()

    class WM:
        def CommandCenterCreate(self):
            return wmcc

    assert pc.workspace_projects(WM(), r"C:\W\a.pwk") == ["IMPart", "ThrottleBody"]



def test_measure_aligns_extracts_then_play_extraction():
    class AlignCC(FakeCC):
        def ScriptExecuteFromBuffer(self, script, args):
            rc = super().ScriptExecuteFromBuffer(script, args)
            if "ALIGNMENT_GROUP NAME ALL GET" in script:
                self.vars["pwt_agroups"] = ["alignment group 1"]
            if "ALIGN DATA_ALIGNMENT ACTIVE GET" in script:
                self.vars["pwt_align"] = ["best-fit to ref 1"]
            if "TREEVIEW COMPARISON_POINT NAME ALL GET" in script:
                self.vars["pwt_feats"], self.vars["pwt_cpts"] = ["circle 1"], ["surf pt 1"]
            return rc
    cfg = AppConfig(projects=[ProjectConfig("PumpCover", piece_template="PT")])     # nothing configured
    fake = AlignCC()
    a = ComInspector(cfg, session_factory=lambda job: CommandCenter(fake))
    j = job()
    a.open_project(j)
    a.measure(j)
    sent = "\n".join(fake.scripts)
    i_align = sent.index('ALIGN DATA_ALIGNMENT ACTIVE ( "alignment group 1", "best-fit to ref 1", "Off" )')
    i_extract = sent.index('MEASURE EXTRACT MEASURED ( { "circle 1", "surf pt 1" } )')
    assert i_align < i_extract
    assert fake.scripts[-1].rstrip().endswith("PIECE PLAY_EXTRACTION")


def test_pdf_selects_report_like_command_history(tmp_path):
    a, fake, _ = make()
    j = job()
    a.open_project(j)
    a.export_pdf(j, str(tmp_path / "out" / "x.pdf"))
    sent = fake.scripts[-1]
    assert "TREEVIEW OBJECT SELECT NONE" in sent
    assert 'TREEVIEW FORMATTED_REPORT SELECT ( 2, "On" )' in sent
    assert re.search(r'FILE EXPORT_FORMATTED_REPORT PDF \( ".*x\.pdf", "Off", "Report OK-NG" \)', sent)


def test_pdf_unknown_report_is_reported(tmp_path):
    a, fake, _ = make()
    fake.reports = ["report 1"]
    j = job()
    a.open_project(j)
    with pytest.raises(StepError, match="report 1"):
        a.export_pdf(j, str(tmp_path / "x.pdf"))


def test_call_rejected_while_inspector_busy_is_retried(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)

    class Rejected(Exception):
        pass

    class BusyCC(FakeCC):
        rejects = 2

        def ScriptExecuteFromBuffer(self, script, args):
            if "FILE SAVE_PROJECT" in script and BusyCC.rejects:
                BusyCC.rejects -= 1
                raise Rejected(-2147418111, "Call was rejected by callee.", (None, None, None, 0, None))
            return super().ScriptExecuteFromBuffer(script, args)

    a, _, _ = make()
    fake = BusyCC()
    a._factory = lambda job: CommandCenter(fake)
    j = job()
    a.open_project(j)
    a.save_piece(j)
    assert BusyCC.rejects == 0
    assert sum("FILE SAVE_PROJECT" in s for s in fake.scripts) == 1
