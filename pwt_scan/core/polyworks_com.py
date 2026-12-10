"""PolyWorks SDK COM bindings (Windows only, uses `comtypes`).

Every interface ID, method name and vtable order below is copied from the PolyWorks SDK
Reference Guide - COM API (PolyWorksSDKReferenceGuideCOM.chm, IDL sources):

  IIMCommandCenter      {214c846e-fbfd-11d6-9394-00b0d0224d3a}   IIMCommandCenter.idl
  IIMInspect            {10976620-fc02-11d6-9394-00b0d0224d3a}   IIMInspect.idl
  IIMInspectProject     {2d90e82a-1460-11d7-9397-00b0d0224d3a}   IIMInspectProject.idl
  IIMWorkspaceManager   {8FE51247-3886-4BD5-B2F2-746AC21A8FD2}   IIMWorkspaceManager.idl
  IIMWorkspaceManager2  {C2A13346-A194-4A07-BDE4-95FCA4FA1B67}   IIMWorkspaceManager2.idl
  EPWModuleTypes        E_PW_MODULE_TYPE_IMINSPECT = 2           IMTypes.idl

Path used:  Workspace Manager --ModuleGet/ModuleStart--> Inspector module (IUnknown)
            --QI--> IIMInspect --ProjectGetCurrent--> IIMInspectProject
            --CommandCenterCreate--> IIMCommandCenter --ScriptExecuteFromBuffer--> MSCL

NOT in the docs: the CLSID/ProgID of the Workspace Manager COM class (it lives in the SDK's
IMWorkspaceManager_i.c / the registry). It is a setting; tools/inspector_probe.py helps find it.
"""
from __future__ import annotations

import os
import sys
import threading

E_PW_MODULE_TYPE_IMINSPECT = 2
CO_E_SERVER_EXEC_FAILURE = -2146959355      # 0x80080005
RPC_E_CALL_REJECTED = -2147418111            # 0x80010001 "Call was rejected by callee" (Inspector busy)
RPC_E_SERVERCALL_RETRYLATER = -2147417846    # 0x8001010A
BUSY_RETRY_S = 300.0                         # how long to keep retrying a call Inspector rejected while busy


def _is_busy(e: Exception) -> bool:
    codes = {getattr(e, "hresult", None), getattr(e, "winerror", None)}
    if e.args and isinstance(e.args[0], int):
        codes.add(e.args[0])
    return bool(codes & {RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER}) or "rejected by callee" in str(e).lower()


def call_when_ready(fn, *args, retry_s: float | None = None, sleep=None):
    """COM call that Inspector may reject while it is still busy (e.g. right after an extraction):
    a rejected call was NOT executed, so it is safe to try again."""
    import time
    sleep = sleep or time.sleep
    deadline = time.monotonic() + (BUSY_RETRY_S if retry_s is None else retry_s)
    wait = 0.5
    while True:
        try:
            return fn(*args)
        except Exception as e:
            if not _is_busy(e) or time.monotonic() >= deadline:
                if _is_busy(e):
                    raise ComError(f"Inspector ไม่ว่างนานเกิน {int(BUSY_RETRY_S)} วินาที (Call was rejected by callee) "
                                   "ตรวจว่ามีหน้าต่างถาม/ข้อความค้างอยู่ใน Inspector หรือไม่") from e
                raise
            sleep(wait)
            wait = min(wait * 2, 5.0)
_com_thread = threading.local()


def ensure_com_thread() -> None:
    """comtypes initialises COM only for the thread that imports it; the job worker is another
    thread, so initialise it there (once per thread)."""
    if AVAILABLE and not getattr(_com_thread, "ready", False):
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_APARTMENTTHREADED)
        except OSError:
            pass                                   # already initialised in another mode
        _com_thread.ready = True

AVAILABLE = False
_IMPORT_ERROR = ""
if sys.platform == "win32":
    try:
        import comtypes
        import comtypes.client
        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
        from ctypes import POINTER, c_float, c_int, c_long
        from ctypes.wintypes import LPCWSTR
        from comtypes.automation import BSTR, _midlSAFEARRAY
        AVAILABLE = True
    except Exception as e:      # comtypes missing
        _IMPORT_ERROR = str(e)
else:
    _IMPORT_ERROR = "COM ใช้ได้เฉพาะบน Windows"


if AVAILABLE:
    class IIMCommandCenter(IUnknown):
        _iid_ = GUID("{214c846e-fbfd-11d6-9394-00b0d0224d3a}")
        _methods_ = [   # order = IIMCommandCenter.idl
            COMMETHOD([], HRESULT, "CommandExecute",
                      (["in"], LPCWSTR, "pCommand_"), (["out", "retval"], POINTER(c_long), "pReturnVal_")),
            COMMETHOD([], HRESULT, "ReturnValueGetAsString",
                      (["in"], c_long, "retCode_"), (["out", "retval"], POINTER(BSTR), "pStringCode_")),
            COMMETHOD([], HRESULT, "ReturnValueIsSuccess",
                      (["in"], c_long, "retCode_"), (["out", "retval"], POINTER(c_long), "pIsSuccess_")),
            COMMETHOD([], HRESULT, "ScriptExecuteFromBuffer",
                      (["in"], LPCWSTR, "pScriptBuf_"), (["in"], LPCWSTR, "arguments_"),
                      (["out", "retval"], POINTER(c_long), "pReturnVal_")),
            COMMETHOD([], HRESULT, "ScriptExecuteFromFile",
                      (["in"], LPCWSTR, "pFileName_"), (["in"], LPCWSTR, "arguments_"),
                      (["out", "retval"], POINTER(c_long), "pReturnVal_")),
            COMMETHOD([], HRESULT, "ScriptVariableGetValueAsFloat",
                      (["in"], LPCWSTR, "pVarName_"), (["in"], c_int, "index_"),
                      (["out"], POINTER(c_float), "pValue_"), (["out", "retval"], POINTER(c_long), "pReturnVal_")),
            COMMETHOD([], HRESULT, "ScriptVariableGetValueAsInt",
                      (["in"], LPCWSTR, "pVarName_"), (["in"], c_int, "index_"),
                      (["out"], POINTER(c_int), "pValue_"), (["out", "retval"], POINTER(c_long), "pReturnVal_")),
            COMMETHOD([], HRESULT, "ScriptVariableGetValueAsString",
                      (["in"], LPCWSTR, "pVarName_"), (["in"], c_int, "index_"),
                      (["out"], POINTER(BSTR), "pStringValue_"), (["out", "retval"], POINTER(c_long), "pReturnVal_")),
            COMMETHOD([], HRESULT, "ScriptVariableGetNbValues",
                      (["in"], LPCWSTR, "pVarName_"), (["out", "retval"], POINTER(c_long), "pNbValue_")),
        ]

    class IIMInspectProject(IUnknown):
        _iid_ = GUID("{2d90e82a-1460-11d7-9397-00b0d0224d3a}")
        _methods_ = [   # only the first method is used; order = IIMInspectProject.idl
            COMMETHOD([], HRESULT, "CommandCenterCreate",
                      (["out"], POINTER(POINTER(IIMCommandCenter)), "ppIIMCommandCenter_")),
        ]

    class IIMInspect(IUnknown):
        _iid_ = GUID("{10976620-fc02-11d6-9394-00b0d0224d3a}")
        _methods_ = [
            COMMETHOD([], HRESULT, "Login", (["in"], LPCWSTR, "pUserName_")),
            COMMETHOD([], HRESULT, "ProjectGetCurrent",
                      (["out"], POINTER(POINTER(IIMInspectProject)), "ppIIMInspectProject_")),
        ]

    class IIMWorkspaceManager(IUnknown):
        _iid_ = GUID("{8FE51247-3886-4BD5-B2F2-746AC21A8FD2}")
        _methods_ = [
            COMMETHOD([], HRESULT, "CommandCenterCreate",
                      (["out"], POINTER(POINTER(IIMCommandCenter)), "ppIIMCommandCenter_")),
        ]

    class IIMWorkspaceManager2(IIMWorkspaceManager):
        _iid_ = GUID("{C2A13346-A194-4A07-BDE4-95FCA4FA1B67}")
        _methods_ = [
            COMMETHOD([], HRESULT, "ModuleGet",
                      (["in"], LPCWSTR, "pPwkPath_"), (["in"], LPCWSTR, "pProjectName_"),
                      (["out", "retval"], POINTER(POINTER(IUnknown)), "ppIIMModule_")),
            COMMETHOD([], HRESULT, "ModuleStart",
                      (["in"], c_int, "pwModuleType_"), (["in"], LPCWSTR, "pPwkPath_"),
                      (["in"], LPCWSTR, "pProjectName_"),
                      (["out", "retval"], POINTER(POINTER(IUnknown)), "ppIIMModule_")),
            COMMETHOD([], HRESULT, "RunningModulesGet",
                      (["in"], c_int, "pwModuleType_"),
                      (["out"], POINTER(_midlSAFEARRAY(BSTR)), "ppPwkPaths_"),
                      (["out"], POINTER(_midlSAFEARRAY(BSTR)), "ppProjectNames_")),
        ]


class ComError(Exception):
    pass


# Command Reference: 'VERSION "Version_String"' - "Must be the first line in the script".
# Confirmed by the user from a macro saved by PolyWorks|Inspector 2026 IR6 (build 3498):
# every macro starts with  version "7.0"  (lowercase keyword).
MSCL_VERSION = "7.0"
HEADER = [
    "#==========================================",
    "# ---- PWT Scan Processing (generated)",
    "# ---- Module  :    PolyWorks|Inspector",
    "#------------------------------------------",
]
VERSION_CANDIDATES = ["7.0", "", "8.0", "9.0", "10.0", "6.0", "5.0", "4.0", "26.0", "2026"]
NEWLINES = ["\r\n", "\n"]
TEST_BODIES = ["DECLARE pwt_probe 42", 'MACRO ECHO ( "pwt probe" )']


class CommandCenter:
    """Thin wrapper; `cc` is IIMCommandCenter (or a test double with the same methods)."""

    def __init__(self, cc, version: str | None = MSCL_VERSION, newline: str = "\r\n"):
        self.cc = cc
        self.version = version          # None = not detected yet
        self.newline = newline
        self.dialect_log: list[dict] = []

    def _compose(self, script: str, version: str, newline: str) -> str:
        lines = [ln for ln in script.splitlines() if ln.strip() and not ln.lstrip().lower().startswith("version ")]
        if version:
            lines = [f'version "{version}"'] + HEADER + lines
        return newline.join(lines) + newline

    def detect_dialect(self) -> dict:
        """Find the VERSION header / line ending that the installed Inspector compiles."""
        for body in TEST_BODIES:
            for version in VERSION_CANDIDATES:
                for nl in NEWLINES:
                    rc = self.cc.ScriptExecuteFromBuffer(self._compose(body, version, nl), "")
                    ok = bool(self.cc.ReturnValueIsSuccess(rc))
                    entry = {"body": body, "version": version, "newline": repr(nl), "ok": ok}
                    if not ok:
                        entry["error"] = str(self.cc.ReturnValueGetAsString(rc))
                    self.dialect_log.append(entry)
                    if ok:
                        self.version, self.newline = version, nl
                        return entry
        raise ComError("ไม่มีรูปแบบ VERSION/บรรทัดใดที่ Inspector คอมไพล์ผ่าน: "
                       + "; ".join(f"{e['version'] or '-'}{e['newline']}: {e.get('error', '')}"
                                   for e in self.dialect_log[:6]))

    def _check(self, rc: int, what: str):
        if not call_when_ready(self.cc.ReturnValueIsSuccess, rc):
            raise ComError(f"{what}: {call_when_ready(self.cc.ReturnValueGetAsString, rc)}")

    def run_script(self, script: str, what: str = "MSCL") -> None:
        if self.version is None:
            self.detect_dialect()
        rc = call_when_ready(self.cc.ScriptExecuteFromBuffer, self._compose(script, self.version, self.newline), "")
        self._check(rc, what)

    def var_count(self, name: str) -> int:
        return int(call_when_ready(self.cc.ScriptVariableGetNbValues, name))

    def var_str(self, name: str, index: int = 1) -> str:
        value, rc = call_when_ready(self.cc.ScriptVariableGetValueAsString, name, index)
        self._check(rc, f"อ่านตัวแปร {name}[{index}]")
        return str(value)

    def var_strs(self, name: str) -> list[str]:
        n = self.var_count(name)
        if n < 0:
            raise ComError(f"ไม่พบตัวแปร {name} หลังรันสคริปต์")
        return [self.var_str(name, i) for i in range(1, n + 1)]


def _launch_polyworks(pwk_path: str, exe: str) -> None:
    import os
    import subprocess
    if exe:
        subprocess.Popen([exe, pwk_path] if pwk_path else [exe])
    elif pwk_path:
        os.startfile(pwk_path)                     # type: ignore[attr-defined]  (Windows file association)
    else:
        raise ComError("PolyWorks ปิดอยู่ และไม่ได้ระบุไฟล์ Workspace (.pwk) หรือโปรแกรม PolyWorks ให้เปิด")


def connect_workspace_manager(class_id: str, launch_pwk: str | None = None, exe: str = "",
                              timeout_s: float = 180.0, on_wait=None):
    """Connect to the running Workspace Manager. When launch_pwk is given (not None) and PolyWorks is not
    running, open the workspace with PolyWorks and wait for it instead of COM-activating a new server."""
    import time
    if AVAILABLE and class_id and launch_pwk is not None:
        ensure_com_thread()
        try:
            return comtypes.client.GetActiveObject(class_id, interface=IIMWorkspaceManager2)
        except OSError:
            pass
        if not os.path.exists(launch_pwk or "") and not exe:
            raise ComError(f"PolyWorks ปิดอยู่ และไม่พบไฟล์ Workspace '{launch_pwk}' ที่จะเปิด")
        try:
            _launch_polyworks(launch_pwk, exe)
        except OSError as e:
            raise ComError(f"เปิด PolyWorks ไม่ได้: {e}") from e
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            time.sleep(3)
            if on_wait:
                on_wait()
            try:
                return comtypes.client.GetActiveObject(class_id, interface=IIMWorkspaceManager2)
            except OSError:
                continue
        raise ComError(f"เปิด '{launch_pwk}' แล้ว แต่รอ PolyWorks ({class_id}) เกิน {int(timeout_s)} วินาที "
                       "ตรวจว่าไฟล์ .pwk เปิดด้วย PolyWorks 2026 หรือระบุโปรแกรม PolyWorks ในตั้งค่า")
    if not AVAILABLE:
        raise ComError(f"เชื่อม COM ไม่ได้: {_IMPORT_ERROR} (ติดตั้งด้วย pip install comtypes)")
    if not class_id:
        raise ComError("ยังไม่ได้ระบุ COM class ของ Workspace Manager")
    ensure_com_thread()
    try:
        try:
            obj = comtypes.client.GetActiveObject(class_id, interface=IIMWorkspaceManager2)
        except OSError:
            obj = comtypes.client.CreateObject(class_id, interface=IIMWorkspaceManager2)
    except Exception as e:
        hint = ""
        if CO_E_SERVER_EXEC_FAILURE in (getattr(e, "winerror", None), getattr(e, "hresult", None)) \
                or "-2146959355" in str(e):
            hint = (" | เปิด PolyWorks Workspace Manager และ Project ไว้ก่อน และเปิดโปรแกรมนี้กับ PolyWorks"
                    " ด้วยสิทธิ์ระดับเดียวกัน (ทั้งคู่ไม่ใช้ Run as administrator หรือใช้ทั้งคู่)")
        raise ComError(f"เชื่อม Workspace Manager ({class_id}) ไม่ได้: {e}{hint}") from e
    return obj


# ---- Workspace Manager MSCL (msl/polyworks_CmdDesc.htm, Workspace Manager Command Reference 2026) ----
def _q(value: str) -> str:
    if '"' in value or "\n" in value or "\r" in value:
        raise ComError(f"ค่า {value!r} มีอักขระที่ใส่ในคำสั่ง MSL ไม่ได้")
    return f'"{value}"'


def wm_command_center(wm) -> "CommandCenter":
    try:
        return CommandCenter(wm.CommandCenterCreate())
    except Exception as e:
        raise ComError(f"สร้าง Command Center ของ Workspace Manager ไม่ได้: {e}") from e


def open_workspace(wm, pwk_path: str, log=None) -> None:
    """Make pwk_path the active workspace: WORKSPACE SET_AS_ACTIVE if it is already open, otherwise
    FILE OPEN_WORKSPACE ( { path } ) then WORKSPACE SET_AS_ACTIVE."""
    cc = wm_command_center(wm)
    try:
        cc.run_script(f"WORKSPACE SET_AS_ACTIVE ( {_q(pwk_path)} )", "WORKSPACE SET_AS_ACTIVE")
        return
    except ComError:
        pass
    if log:
        log(f"เปิด Workspace: FILE OPEN_WORKSPACE ( {pwk_path} )")
    cc.run_script(f"FILE OPEN_WORKSPACE ( {{ {_q(pwk_path)} }} )\nWORKSPACE SET_AS_ACTIVE ( {_q(pwk_path)} )",
                  "FILE OPEN_WORKSPACE")


def workspace_projects(wm, pwk_path: str) -> list[str]:
    """Inspector project names of a workspace (opens it in the Workspace Manager if needed)."""
    open_workspace(wm, pwk_path)
    cc = wm_command_center(wm)
    cc.run_script("DECLARE pwt_n\nTREEVIEW POLYWORKS_INSPECTOR_PROJECT COUNT GET ( pwt_n )",
                  "TREEVIEW POLYWORKS_INSPECTOR_PROJECT COUNT GET")
    n = int(float((cc.var_strs("pwt_n") or ["0"])[0] or 0))
    if n <= 0:
        return []
    lines = [f"DECLARE pwt_p{i}\nTREEVIEW POLYWORKS_INSPECTOR_PROJECT NAME GET ( {i}, pwt_p{i} )" for i in range(1, n + 1)]
    cc.run_script("\n".join(lines), "TREEVIEW POLYWORKS_INSPECTOR_PROJECT NAME GET")
    return [(cc.var_strs(f"pwt_p{i}") or [""])[0] for i in range(1, n + 1)]


def start_inspector(wm, pwk_path: str, project_name: str, package: str = "Premium") -> None:
    """Open a project the way the Workspace Manager records a manual double-click (user's Command History,
    2026 IR6): select the project in the active workspace's tree, then
    MODULE POLYWORKS_INSPECTOR START USING_OBJECTS ( , , id, wait, package ) - "On" = wait until ready."""
    names = workspace_projects(wm, pwk_path)
    if project_name not in names:
        raise ComError(f"ไม่พบ Project '{project_name}' ใน Workspace '{pwk_path}' (มี: {', '.join(names) or '-'})")
    idx = names.index(project_name) + 1
    cc = wm_command_center(wm)
    cc.run_script("DECLARE pwt_mid\n"
                  "TREEVIEW OBJECT SELECT NONE\n"
                  f"TREEVIEW POLYWORKS_INSPECTOR_PROJECT SELECT ( {idx}, \"On\" )\n"
                  f"MODULE POLYWORKS_INSPECTOR START USING_OBJECTS ( , , pwt_mid, \"On\", {_q(package)} )",
                  "MODULE POLYWORKS_INSPECTOR START USING_OBJECTS")


def _module_get(wm, pwk, project_name):
    try:
        m = wm.ModuleGet(pwk, project_name)
        return m if m else None
    except Exception:
        return None


def inspector_command_center(wm, pwk_path: str, project_name: str, start_if_needed: bool,
                             timeout_s: float = 180.0, on_wait=None, log=None,
                             package: str = "Premium") -> CommandCenter:
    import time
    pwk = pwk_path or None          # None = current workspace (per IIMWorkspaceManager2 docs)
    module = _module_get(wm, pwk, project_name)
    if not module:
        if not start_if_needed:
            raise ComError(f"Project '{project_name}' ไม่ได้เปิดอยู่ใน Inspector")
        if not pwk_path:
            raise ComError(f"Project '{project_name}' ไม่ได้เปิดอยู่ และไม่ได้ระบุไฟล์ Workspace (.pwk) ให้เปิด")
        open_workspace(wm, pwk_path, log)
        if log:
            log(f"เปิด Project '{project_name}': เลือกใน Workspace แล้ว MODULE POLYWORKS_INSPECTOR START "
                f"USING_OBJECTS ( , , id, \"On\", \"{package}\" )")
        start_inspector(wm, pwk_path, project_name, package)
        module = _module_get(wm, pwk, project_name)
        # wait for the module to be reachable through COM
        deadline = time.monotonic() + timeout_s
        while not module and time.monotonic() < deadline:
            time.sleep(3)
            if on_wait:
                on_wait()
            module = _module_get(wm, pwk, project_name)
        if not module:
            running = []
            try:
                running = running_inspector_projects(wm)
            except Exception:
                pass
            raise ComError(f"สั่งเปิด Project '{project_name}' แล้วรอ {int(timeout_s)} วินาที แต่ยังไม่พบใน Inspector "
                           f"(Project ที่เปิดอยู่: {running or '-'}) ตรวจชื่อ Project และไฟล์ Workspace ในตั้งค่า")
        if log:
            log(f"เปิด Project '{project_name}' ใน Inspector แล้ว")
    insp = module.QueryInterface(IIMInspect)
    project = insp.ProjectGetCurrent()
    if not project:
        raise ComError("IIMInspect::ProjectGetCurrent ไม่คืน Project")
    cc = project.CommandCenterCreate()
    if not cc:
        raise ComError("CommandCenterCreate ไม่สำเร็จ")
    return CommandCenter(cc)


def running_inspector_projects(wm) -> list[tuple[str, str]]:
    paths, names = wm.RunningModulesGet(E_PW_MODULE_TYPE_IMINSPECT)
    return list(zip(paths or [], names or []))
