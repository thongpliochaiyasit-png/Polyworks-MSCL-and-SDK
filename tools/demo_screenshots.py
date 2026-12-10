import os, sys, time, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from pwt_scan.core.config import AppConfig, ProjectConfig, SimulationConfig
from pwt_scan.ui.main_window import MainWindow
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
base = Path("/tmp/demo"); shutil.rmtree(base, ignore_errors=True)
for d in ("watch","success","issues","pdf","data"): (base/d).mkdir(parents=True)
cfg = AppConfig(watch_dir=str(base/"watch"), success_dir=str(base/"success"), issues_dir=str(base/"issues"),
    pdf_dir=str(base/"pdf"), stable_seconds=0.5, poll_interval_s=0.2,
    projects=[ProjectConfig("PumpCover", project_ref=r"D:\PolyWorks\PumpCover.pwk", piece_template="PT_PumpCover_Scan", extensions=[".stl"]),
              ProjectConfig("Bracket", project_name="BRK-200 Bracket", project_ref=r"D:\PolyWorks\BRK200.pwk", piece_template="PT_Bracket", extensions=[".stl",".ply"])],
    simulation=SimulationConfig(step_seconds=0.05, ng_rate=0.15, seed=7))
cfg.save(base/"data"/"config.json")
app = QApplication([])
f = QFont("Loma"); f.setPointSize(9); app.setFont(f)
w = MainWindow(base/"data"); w.resize(1500, 900); w.show()
def drop(n): (base/"watch"/n).write_bytes(b"solid\nendsolid\n")
def pump(sec):
    t=time.time()
    while time.time()-t<sec: app.processEvents(); time.sleep(0.02)
w.on_start(); w.tabs.setCurrentIndex(1); pump(0.3)
for i in range(10):
    drop(f"PumpCover ({i+1}).stl" if i else "PumpCover.stl"); pump(1.2)
drop("Bracket.stl"); drop("PumpCover.obj"); pump(2.5)
w.engine.adapter.cfg.step_seconds = 1.5
w.engine.set_serial(None, "SN-24-00871", "scanned")
drop("PumpCover (11).stl"); pump(1.0)
drop("Bracket (1).stl"); pump(5.5)
w.refresh(); w.refresh_spc_choices(); w.cb_spc_project.setCurrentText("PumpCover"); pump(0.5)
w.grab().save(str(out/"01_floor_measuring.png"))
w.on_stop_job(); pump(0.3); w.refresh(); w.grab().save(str(out/"02_stop_waiting_cancel.png"))
pump(3); w.refresh(); w.grab().save(str(out/"03_after_stop.png"))
w.tabs.setCurrentIndex(2); w.refresh_history(); pump(0.3); w.grab().save(str(out/"04_history.png"))
w.tabs.setCurrentIndex(0); w.on_check_settings(); pump(0.3); w.grab().save(str(out/"05_setup.png"))
w.open_settings(); pump(0.3); w.dlg_settings.grab().save(str(out/"06_settings_dialog.png")); w.dlg_settings.hide()
w.engine.shutdown(); print("ok")
