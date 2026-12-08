"""Start the program:  python -m pwt_scan  [--data-dir PATH]"""
import argparse
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(prog="pwt_scan")
    ap.add_argument("--data-dir", help="folder for config.json and history.db (default %%APPDATA%%\\PWTScanProcessing)")
    args = ap.parse_args()
    from PySide6.QtWidgets import QApplication
    from .ui.main_window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName("PWT Scan Processing")
    f = app.font()
    if sys.platform == "win32":
        f.setFamily("Leelawadee UI")   # Thai-capable UI font shipped with Windows
    f.setPointSize(10)
    app.setFont(f)
    w = MainWindow(Path(args.data_dir) if args.data_dir else None)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
