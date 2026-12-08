"""Read-only check of the PolyWorks COM connection, to run on the PolyWorks PC.

    python tools\\inspector_probe.py                         -> list PolyWorks COM classes in the registry
    python tools\\inspector_probe.py --class <ProgID|{CLSID}> -> + list running Inspector projects
    python tools\\inspector_probe.py --class X --project "PumpCover" [--pwk D:\\PW\\Plant.pwk]
                                                           -> + read-only MSCL checks in that project

Sends only GET commands (no New Piece, no save). Writes inspector_probe_result.json next to this
file: send it back so the integration can be confirmed.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pwt_scan.core import polyworks_com as pc  # noqa: E402

PROBE_VERSION = "2026-12-08h (per-GET error status)"
KEYWORDS = ("polyworks", "iminspect", "workspacemanager", "imworkspace", "innovmetric")


def registry_classes():
    import winreg
    found = []
    root = winreg.HKEY_CLASSES_ROOT
    i = 0
    while True:
        try:
            name = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        if name.startswith(".") or not any(k in name.lower() for k in KEYWORDS):
            continue
        try:
            clsid = winreg.QueryValue(root, name + r"\CLSID")
        except OSError:
            clsid = ""
        found.append({"progid": name, "clsid": clsid})
    with winreg.OpenKey(root, "CLSID") as ck:
        j = 0
        while True:
            try:
                clsid = winreg.EnumKey(ck, j)
            except OSError:
                break
            j += 1
            try:
                desc = winreg.QueryValue(ck, clsid)
            except OSError:
                continue
            if desc and any(k in desc.lower().replace(" ", "") for k in KEYWORDS):
                found.append({"clsid": clsid, "description": desc})
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--class", dest="cls", default="")
    ap.add_argument("--project", default="")
    ap.add_argument("--pwk", default="")
    ap.add_argument("--control-view", default="",
                    help="read (GET only) the controls of this control view with the app's msl/05b + 05c scripts")
    ap.add_argument("--file-test", action="store_true",
                    help="also try ScriptExecuteFromFile (Inspector shows a modal 'Compilation Failed' box on error)")
    a = ap.parse_args()
    print(f"inspector_probe เวอร์ชัน {PROBE_VERSION}  ไฟล์: {Path(__file__).resolve()}")
    out = {"probe_version": PROBE_VERSION, "probe_path": str(Path(__file__).resolve()),
           "python": sys.version, "com_available": pc.AVAILABLE, "com_error": pc._IMPORT_ERROR}
    if sys.platform == "win32":
        out["registry"] = registry_classes()
        print("COM classes ที่เกี่ยวกับ PolyWorks ใน registry:")
        for r in out["registry"]:
            print("  ", r)
    if a.cls:
        try:
            wm = pc.connect_workspace_manager(a.cls)
            out["running_inspector_projects"] = pc.running_inspector_projects(wm)
            print("Inspector ที่เปิดอยู่:", out["running_inspector_projects"])
            if a.project:
                cc = pc.inspector_command_center(wm, a.pwk, a.project, start_if_needed=False)
                checks = {}
                cc.version = None          # diagnostics: try header variants, "7.0" first
                try:
                    found = cc.detect_dialect()
                    print("รูปแบบสคริปต์ที่คอมไพล์ผ่าน:", found)
                except Exception as e:
                    print("ไม่มีรูปแบบใดคอมไพล์ผ่าน:", e)
                out["dialect_tries"] = cc.dialect_log
                # same tiny script run from a file (ScriptExecuteFromFile), with and without VERSION
                import tempfile
                file_tries = []
                for body in ([] if not a.file_test else ['DECLARE pwt_probe 42', 'version "7.0"\r\nDECLARE pwt_probe 42',
                             'MACRO ECHO ( "pwt probe" )']):
                    fd, fpath = tempfile.mkstemp(suffix=".pwmacro")
                    with open(fd, "w", encoding="utf-8", newline="") as f:
                        f.write(body + "\r\n")
                    try:
                        rc = cc.cc.ScriptExecuteFromFile(fpath, "")
                        file_tries.append({"body": body, "ok": bool(cc.cc.ReturnValueIsSuccess(rc)),
                                           "message": str(cc.cc.ReturnValueGetAsString(rc))})
                    except Exception as e:
                        file_tries.append({"body": body, "ok": False, "error": str(e)})
                out["file_tries"] = file_tries
                print("ScriptExecuteFromFile:", file_tries)
                try:
                    rc = cc.cc.CommandExecute('MACRO ECHO ( "pwt probe command" )')
                    out["command_execute_echo"] = {"ok": bool(cc.cc.ReturnValueIsSuccess(rc)),
                                                   "message": str(cc.cc.ReturnValueGetAsString(rc))}
                except Exception as e:
                    out["command_execute_echo"] = {"ok": False, "error": str(e)}
                print("CommandExecute:", out["command_execute_echo"])

                def probe(label, script, var):
                    try:
                        cc.run_script(script, label)
                        checks[label] = {"ok": True, "values": cc.var_strs(var)}
                    except Exception as e:
                        checks[label] = {"ok": False, "error": str(e)}
                    print(label, checks[label])
                probe("variable_kept_after_script", "DECLARE pwt_probe 42\n", "pwt_probe")
                probe("pieces", "DECLARE pwt_v\nPIECE NAME ALL GET ( pwt_v )\n", "pwt_v")
                probe("control_views", "DECLARE pwt_v\nMEASURE CONTROL_VIEW NAME ALL GET ( pwt_v )\n", "pwt_v")
                probe("formatted_reports", "DECLARE pwt_v\nTREEVIEW FORMATTED_REPORT NAME ALL GET ( pwt_v )\n", "pwt_v")
                out["checks"] = checks
                if a.control_view:
                    from pwt_scan.core.inspector import STEP_MACROS, _default_macro_dir, msl_str, render_macro
                    md = _default_macro_dir()
                    reads = {"control_view": a.control_view, "controls": []}
                    try:
                        cc.run_script(render_macro((md / STEP_MACROS["list_controls"]).read_text(encoding="utf-8"),
                                                   {"CONTROL_VIEW": msl_str(a.control_view)}), "list_controls")
                        ctrls, objs = cc.var_strs("pwt_ctrls"), cc.var_strs("pwt_objs")
                        print(f"Control ใน '{a.control_view}':", list(zip(objs, ctrls)))
                        reads["control_view_count"] = len(ctrls)
                        if not ctrls:
                            # same fallback as the app: every feature -> its controls
                            cc.run_script(render_macro((md / STEP_MACROS["list_features"]).read_text(encoding="utf-8"), {}),
                                          "list_features")
                            feats = cc.var_strs("pwt_objs")
                            reads["features"] = feats
                            print(f"Feature ทั้งหมด ({len(feats)}):", feats[:20])
                            for obj in feats:
                                cc.run_script(render_macro(
                                    (md / STEP_MACROS["list_object_controls"]).read_text(encoding="utf-8"),
                                    {"OBJECT": msl_str(obj)}), "list_object_controls")
                                for c in cc.var_strs("pwt_ctrls"):
                                    ctrls.append(c)
                                    objs.append(obj)
                            print("Control จาก Feature:", list(zip(objs, ctrls))[:20])
                        for ctrl, obj in list(zip(ctrls, objs))[:5]:
                            row = {"object": obj, "control": ctrl}
                            try:
                                cc.run_script(render_macro((md / STEP_MACROS["read_control"]).read_text(encoding="utf-8"),
                                                           {"CONTROL": msl_str(ctrl), "OBJECT": msl_str(obj)}), "read_control")
                                for v in ("pwt_meas", "pwt_nom", "pwt_dev", "pwt_utl", "pwt_ltl", "pwt_test",
                                          "pwt_e1", "pwt_m1", "pwt_e2", "pwt_m2", "pwt_e3", "pwt_m3",
                                          "pwt_e4", "pwt_m4", "pwt_e5", "pwt_m5"):
                                    try:
                                        row[v] = cc.var_strs(v)
                                    except Exception as e:
                                        row[v] = f"error: {e}"
                            except Exception as e:
                                row["error"] = str(e)
                            print("  ", row)
                            reads["controls"].append(row)
                    except Exception as e:
                        reads["error"] = str(e)
                        print("อ่าน Control View ไม่ได้:", e)
                    out["control_view_read"] = reads
        except Exception as e:
            out["error"] = str(e)
            print("ผิดพลาด:", e)
    res = Path(__file__).with_name("inspector_probe_result.json")
    res.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("บันทึกผลที่", res)


if __name__ == "__main__":
    main()
