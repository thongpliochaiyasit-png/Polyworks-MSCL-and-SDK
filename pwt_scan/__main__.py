"""Start the program:  python -m pwt_scan  [--data-dir PATH]"""
import argparse
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path


def _crash_log(data_dir, text: str) -> Path:
    base = Path(data_dir) if data_dir else Path(os.environ.get("APPDATA") or Path.home()) / "PWTScanProcessing"
    base.mkdir(parents=True, exist_ok=True)
    f = base / "crash.log"
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(f"\n===== {datetime.now().isoformat(timespec='seconds')} =====\n{text}")
    return f


def main():
    ap = argparse.ArgumentParser(prog="pwt_scan")
    ap.add_argument("--data-dir", help="folder for config.json and history.db (default %%APPDATA%%\\PWTScanProcessing)")
    ap.add_argument("--show", choices=["floor", "history", "settings"], default="",
                    help="tab to show (used by the PolyWorks macro); an already running window is brought to front")
    args = ap.parse_args()
    try:
        _run(args)
    except SystemExit:
        raise
    except BaseException:
        text = traceback.format_exc()
        print(text, file=sys.stderr)
        try:
            print(f"บันทึกไว้ที่ {_crash_log(args.data_dir, text)}", file=sys.stderr)
        except OSError:
            pass
        sys.exit(1)


def _run(args):
    from PySide6.QtWidgets import QApplication
    from .ui.main_window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName("PWT Scan Processing")
    f = app.font()
    if sys.platform == "win32":
        f.setFamily("Leelawadee UI")   # Thai-capable UI font shipped with Windows
    f.setPointSize(10)
    app.setFont(f)
    from .single_instance import SingleInstance
    inst = SingleInstance("PWTScanProcessing")
    if inst.notify_running(args.show or "floor"):
        return                       # the running window was brought to front
    w = MainWindow(Path(args.data_dir) if args.data_dir else None)
    inst.listen(w.bring_to_front)
    w.show()
    if args.show:
        w.bring_to_front(args.show)
    try:
        from .polyworks_macro import write_launcher_macros
        w.launcher_macros = write_launcher_macros(w.data_dir)
    except Exception as e:           # never block start-up
        print(f"สร้าง macro สำหรับ PolyWorks ไม่ได้: {e}", file=sys.stderr)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
