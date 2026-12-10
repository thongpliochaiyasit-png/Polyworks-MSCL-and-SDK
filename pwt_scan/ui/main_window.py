"""Main window: shop-floor screen, history, settings."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .. import __version__
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from ..core import history as H
from ..core.config import MODE_INSPECTOR, MODE_SIMULATION, AppConfig, ProjectConfig
from ..core.engine import Engine
from ..core.history import History
from ..core.inspector import ComInspector, SimulatedInspector
from .spc_chart import SpcChart

COMMON_EXTS = [".stl", ".ply", ".obj", ".igs", ".stp", ".asc", ".txt", ".pwzip"]

STATE_COLOR = {
    H.DONE: "#e3f4e1", H.ISSUE: "#fbe0de", H.STOPPED: "#fff1d6", H.RECOVERY: "#fff1d6",
    H.RUNNING: "#dde9fb", H.CANCELLING: "#fff1d6", H.WAITING_FILE: "#f1f1f1",
}


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / ("PWTScanProcessing" if os.name == "nt" else ".pwt_scan")
    d.mkdir(parents=True, exist_ok=True)
    return d


def fmt_time(iso: str) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m %H:%M:%S")
    except ValueError:
        return iso


class Bridge(QObject):
    changed = Signal(str)


LOGO_PATH = Path(__file__).resolve().parent / "assets" / "polyworks_thailand.png"
TAB_SETUP, TAB_FLOOR, TAB_HISTORY = 0, 1, 2

# palette: PolyWorks red as brand, calm neutrals, clear status colours
BRAND = "#e31b23"
ACCENT = "#1d4ed8"
OK_GREEN = "#15803d"
WARN_AMBER = "#d97706"
BAD_RED = "#b91c1c"
MUTED = "#6b7280"

APP_QSS = f"""
QMainWindow, QDialog {{ background:#f4f6f9; }}
QWidget {{ font-family:"Leelawadee UI","Noto Sans Thai","Segoe UI",sans-serif; font-size:10pt; color:#1f2937; }}
QFrame#header {{ background:white; border:1px solid #e5e7eb; border-radius:12px; }}
QFrame#sep {{ color:#e5e7eb; }}
QLabel#appTitle {{ font-size:15pt; font-weight:bold; color:#111827; }}
QLabel#hint {{ color:{MUTED}; }}
QLabel#fieldLabel {{ color:#374151; font-weight:bold; }}
QGroupBox {{ background:white; border:1px solid #e5e7eb; border-radius:10px; margin-top:14px;
             padding:14px 12px 10px 12px; font-weight:bold; }}
QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 6px; color:#111827; }}
QLineEdit {{ background:white; border:1px solid #d1d5db; border-radius:6px; padding:5px 8px; min-height:20px; }}
QLineEdit:focus {{ border:1px solid {ACCENT}; }}
QComboBox, QSpinBox, QDoubleSpinBox {{ min-height:26px; }}
QPushButton {{ background:white; border:1px solid #d1d5db; border-radius:6px; padding:6px 14px; }}
QPushButton:hover {{ background:#f3f4f6; border-color:#9ca3af; }}
QPushButton:pressed {{ background:#e5e7eb; }}
QPushButton#ghost {{ background:transparent; border:1px solid #d1d5db; color:#374151; }}
QPushButton#ghost:hover {{ background:#eef2ff; border-color:{ACCENT}; color:{ACCENT}; }}
QTabWidget::pane {{ border:none; }}
QTabBar::tab {{ background:transparent; padding:8px 18px; margin-right:4px; color:{MUTED};
                border-bottom:3px solid transparent; font-weight:bold; }}
QTabBar::tab:selected {{ color:#111827; border-bottom:3px solid {BRAND}; }}
QTabBar::tab:hover {{ color:#111827; }}
QTableWidget {{ background:white; border:1px solid #e5e7eb; border-radius:8px; gridline-color:#eef0f3;
                alternate-background-color:#f9fafb; selection-background-color:#dbeafe; selection-color:#111827; }}
QHeaderView::section {{ background:#f3f4f6; border:none; border-bottom:1px solid #e5e7eb;
                        padding:6px 8px; font-weight:bold; color:#374151; }}
QProgressBar {{ border:1px solid #d1d5db; border-radius:6px; background:#f3f4f6; text-align:center; }}
QProgressBar::chunk {{ background:{ACCENT}; border-radius:5px; }}
QStatusBar {{ color:{MUTED}; }}
"""


def big_button(text: str, color: str) -> QPushButton:
    b = QPushButton(text)
    b.setMinimumHeight(44)
    f = b.font()
    f.setPointSize(f.pointSize() + 1)
    f.setBold(True)
    b.setFont(f)
    b.setCursor(Qt.PointingHandCursor)
    b.setStyleSheet(f"QPushButton{{background:{color};color:white;border:none;border-radius:8px;padding:6px 18px}}"
                    f"QPushButton:hover{{background:{QColor(color).darker(115).name()}}}"
                    "QPushButton:disabled{background:#d1d5db;color:#f9fafb}")
    return b


class MainWindow(QMainWindow):
    def __init__(self, data_dir: Path | None = None):
        super().__init__()
        self.data_dir = data_dir or app_data_dir()
        self.cfg_path = self.data_dir / "config.json"
        self.cfg = AppConfig.load(self.cfg_path)
        self.hist = History(self.data_dir / "history.db")
        self.bridge = Bridge()
        self.bridge.changed.connect(self._on_engine_change)
        self.engine: Engine | None = None
        self._build_engine()

        self.setWindowTitle(f"PWT Scan Processing {__version__} - PolyWorks|Inspector")
        self.resize(1440, 900)
        self.setStyleSheet(APP_QSS)
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 8)
        root.setSpacing(10)
        root.addWidget(self._build_header())
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_setup_tab(), "Project และโฟลเดอร์")
        self.tabs.addTab(self._build_floor_tab(), "หน้างาน (คิว + งานปัจจุบัน + SPC)")
        self.tabs.addTab(self._build_history_tab(), "ประวัติงาน")
        root.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.dlg_settings = self._build_settings_dialog()

        self._load_settings_into_form()
        self.statusBar().showMessage(f"ไฟล์ตั้งค่า: {self.cfg_path}" + ("" if self.cfg_path.exists() else " (ยังไม่มี ใช้ค่าเริ่มต้น)"), 30000)
        self._refresh_banner()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.refresh()
        self.refresh_spc_choices()
        self.tabs.setCurrentIndex(TAB_SETUP)

    # ------------------------------------------------------------------ engine
    def _build_engine(self):
        if self.cfg.mode == MODE_INSPECTOR:
            adapter = ComInspector(self.cfg)
        else:
            adapter = SimulatedInspector(self.cfg.simulation)
        self.engine = Engine(self.cfg, self.hist, adapter, on_change=lambda k, j: self.bridge.changed.emit(k))
        try:
            self.engine.recover()       # check unfinished jobs from last run before anything is re-measured
        except OSError:
            pass
        self.engine.start_threads()

    def _on_engine_change(self, kind: str):
        if kind == "spc":
            self.refresh_spc()
            self.refresh_spc_choices()

    # ------------------------------------------------------------------ header (logo, mode, status, main buttons)
    def _build_header(self):
        card = QFrame()
        card.setObjectName("header")
        h = QHBoxLayout(card)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(14)
        self.lbl_logo = QLabel()
        pm = QPixmap(str(LOGO_PATH))
        if not pm.isNull():
            self.lbl_logo.setPixmap(pm.scaledToHeight(52, Qt.SmoothTransformation))
        else:
            self.lbl_logo.setText("PolyWorks")
            self.lbl_logo.setStyleSheet(f"color:{BRAND};font-size:22px;font-weight:bold")
        h.addWidget(self.lbl_logo)
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setObjectName("sep")
        h.addWidget(sep)

        info = QVBoxLayout()
        info.setSpacing(4)
        title = QLabel(f"PWT Scan Processing  <span style='color:{MUTED};font-weight:normal'>v{__version__}</span>")
        title.setObjectName("appTitle")
        info.addWidget(title)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.banner = QLabel()           # mode + Inspector version chip
        self.banner.setObjectName("chip")
        self.lbl_mon = QLabel()          # monitoring status chip
        self.lbl_mon.setObjectName("chip")
        chips.addWidget(self.banner)
        chips.addWidget(self.lbl_mon)
        chips.addStretch(1)
        info.addLayout(chips)
        h.addLayout(info, 1)

        # ordered by how often they are used: start, pause, stop, settings
        self.btn_start = big_button("▶  Start Monitoring", OK_GREEN)
        self.btn_stopmon = big_button("⏸  หยุด Monitoring", WARN_AMBER)
        self.btn_stopjob = big_button("■  Stop งานปัจจุบัน", BAD_RED)
        self.btn_start.setToolTip("ตรวจการตั้งค่าและสิทธิ์โฟลเดอร์ แล้วเริ่มเฝ้าโฟลเดอร์และวัดงานในคิว")
        self.btn_stopmon.setToolTip("หยุดเฝ้าโฟลเดอร์และไม่เริ่มงานถัดไป ชิ้นที่กำลังวัดจะทำต่อจนจบ")
        self.btn_stopjob.setToolTip("หยุด Monitoring และขอยกเลิกงานที่กำลังวัด (หยุดที่จุดปลอดภัยถัดไป)")
        self.btn_start.clicked.connect(self.on_start)
        self.btn_stopmon.clicked.connect(self.on_stop_monitoring)
        self.btn_stopjob.clicked.connect(self.on_stop_job)
        for w in (self.btn_start, self.btn_stopmon, self.btn_stopjob):
            h.addWidget(w)
        self.btn_settings = QPushButton("⚙  Settings")
        self.btn_settings.setObjectName("ghost")
        self.btn_settings.setMinimumHeight(44)
        self.btn_settings.setToolTip("ตั้งค่าทั่วไป: โหมด, เงื่อนไขไฟล์, SPC, การเชื่อมต่อ Inspector")
        self.btn_settings.clicked.connect(self.open_settings)
        h.addWidget(self.btn_settings)
        return card

    @staticmethod
    def _chip_style(bg: str, fg: str) -> str:
        return f"background:{bg};color:{fg};border-radius:11px;padding:3px 12px;font-weight:bold;"

    def _refresh_banner(self):
        if self.cfg.mode == MODE_SIMULATION:
            self.banner.setText("โหมดจำลอง (SIMULATION) - ผลวัดและ PDF เป็นข้อมูลจำลอง ห้ามใช้ตัดสินคุณภาพ")
            self.banner.setStyleSheet(self._chip_style("#fff4d6", "#8a5a00"))
        else:
            v = self.cfg.inspector.polyworks_version or "ไม่ระบุเวอร์ชัน"
            self.banner.setText(f"Inspector จริง  •  {v}")
            self.banner.setStyleSheet(self._chip_style("#e6f4ea", "#1e6b34"))

    def on_start(self):
        problems = self.engine.start_monitoring()
        if problems:
            QMessageBox.warning(self, "ยังเริ่ม Monitoring ไม่ได้",
                                "กรุณาแก้ไขก่อน:\n\n• " + "\n• ".join(problems))
            self.tabs.setCurrentIndex(TAB_SETUP)
        else:
            self.tabs.setCurrentIndex(TAB_FLOOR)
        self.refresh()

    def on_stop_monitoring(self):
        self.engine.stop_monitoring()
        self.refresh()

    def on_stop_job(self):
        if self.engine.current is None:
            self.engine.stop_monitoring()
        else:
            self.engine.stop_current()
        self.refresh()

    # ------------------------------------------------------------------ floor tab
    def _build_floor_tab(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)

        # current job panel
        g = QGroupBox("งานปัจจุบัน")
        gl = QGridLayout(g)
        self.cur = {}
        for i, (key, label) in enumerate([("project", "Project"), ("file", "ไฟล์สแกน"), ("piece", "ชื่อ Piece"),
                                          ("serial", "รหัสชิ้นงาน"), ("step", "ขั้นตอน")]):
            gl.addWidget(QLabel(label + ":"), i, 0)
            v = QLabel("-")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            f = v.font()
            f.setBold(True)
            f.setPointSize(f.pointSize() + 1)
            v.setFont(f)
            gl.addWidget(v, i, 1)
            self.cur[key] = v
        self.progress = QProgressBar()
        self.progress.setMinimumHeight(26)
        self.progress.setFormat("%p%")
        gl.addWidget(QLabel("ความคืบหน้า:"), 5, 0)
        gl.addWidget(self.progress, 5, 1)
        self.lbl_prog_note = QLabel("ความคืบหน้าตามขั้นตอน: เปิด Project 33% • วัดเสร็จ 67% • บันทึกผลและ PDF สำเร็จ 100%")
        self.lbl_prog_note.setStyleSheet("color:#666")
        gl.addWidget(self.lbl_prog_note, 6, 1)
        self.lbl_problem = QLabel("")
        self.lbl_problem.setWordWrap(True)
        self.lbl_problem.setStyleSheet("color:#c62828;font-weight:bold")
        gl.addWidget(self.lbl_problem, 7, 0, 1, 2)
        lv.addWidget(g)

        # serial / barcode
        sg = QGroupBox("Serial Number / บาร์โค้ด")
        sl = QHBoxLayout(sg)
        self.ed_serial = QLineEdit()
        self.ed_serial.setPlaceholderText("สแกนบาร์โค้ดหรือพิมพ์ Serial แล้วกด Enter")
        self.ed_serial.returnPressed.connect(lambda: self.on_assign_serial("scanned"))
        b1 = QPushButton("ผูกรหัส")
        b1.clicked.connect(lambda: self.on_assign_serial("manual"))
        b2 = QPushButton("ออกรหัสอัตโนมัติ (ไม่มี Serial)")
        b2.clicked.connect(self.on_generate_ref)
        sl.addWidget(self.ed_serial, 1)
        sl.addWidget(b1)
        sl.addWidget(b2)
        self.lbl_serial_hint = QLabel("ถ้าเลือกงานในคิว รหัสจะผูกกับงานนั้น ถ้าไม่เลือก จะผูกกับไฟล์สแกนถัดไปที่เข้าคิว")
        self.lbl_serial_hint.setStyleSheet("color:#666")
        sv = QVBoxLayout()
        sv.addWidget(sg)
        sv.addWidget(self.lbl_serial_hint)
        lv.addLayout(sv)

        # queue
        qg = QGroupBox("คิวงาน (ทำทีละงานตามลำดับ)")
        ql = QVBoxLayout(qg)
        self.tbl_queue = QTableWidget(0, 8)
        self.tbl_queue.setHorizontalHeaderLabels(["#", "ไฟล์", "Project", "Piece", "รหัสชิ้นงาน", "เวลารับเข้า",
                                                  "สถานะ", "หมายเหตุ"])
        self._table_defaults(self.tbl_queue)
        ql.addWidget(self.tbl_queue)
        lv.addWidget(qg, 1)
        split.addWidget(left)

        # SPC
        right = QGroupBox("SPC ของชิ้นที่บันทึกผลแล้ว")
        rv = QVBoxLayout(right)
        row = QHBoxLayout()
        self.cb_spc_project = QComboBox()
        self.cb_spc_control = QComboBox()
        self.sp_spc_n = QSpinBox()
        self.sp_spc_n.setRange(2, 200)
        self.sp_spc_n.setValue(self.cfg.spc_n)
        self.cb_spc_project.currentIndexChanged.connect(self._spc_project_changed)
        self.cb_spc_control.currentIndexChanged.connect(self.refresh_spc)
        self.sp_spc_n.valueChanged.connect(self.refresh_spc)
        row.addWidget(QLabel("Project"))
        row.addWidget(self.cb_spc_project, 2)
        row.addWidget(QLabel("Control"))
        row.addWidget(self.cb_spc_control, 2)
        row.addWidget(QLabel("ล่าสุด N ชิ้น"))
        row.addWidget(self.sp_spc_n)
        rv.addLayout(row)
        self.chart = SpcChart()
        rv.addWidget(self.chart, 1)
        self.tbl_spc = QTableWidget(0, 5)
        self.tbl_spc.setHorizontalHeaderLabels(["#", "Piece", "รหัสชิ้นงาน", "ค่า", "ผล"])
        self._table_defaults(self.tbl_spc)
        self.tbl_spc.setMaximumHeight(220)
        rv.addWidget(self.tbl_spc)
        note = QLabel("กราฟเลื่อนเมื่อบันทึกผลชิ้นใหม่สำเร็จเท่านั้น ชิ้นที่ถูกหยุดหรือวัดไม่เสร็จไม่เข้ากราฟ "
                      "ชิ้น NG ที่วัดครบเข้ากราฟ (แผงนี้อ่านจากผลที่บันทึกแล้ว ไม่ใช่หน้าต่าง SPC ของ Inspector)")
        note.setWordWrap(True)
        note.setStyleSheet("color:#666")
        rv.addWidget(note)
        split.addWidget(right)
        split.setSizes([760, 640])
        lay.addWidget(split)
        return w

    def _table_defaults(self, t: QTableWidget):
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.verticalHeader().setVisible(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        t.setAlternatingRowColors(True)

    def _selected_job_id(self, table: QTableWidget) -> int | None:
        rows = table.selectionModel().selectedRows()
        if not rows:
            return None
        item = table.item(rows[0].row(), 0)
        return item.data(Qt.UserRole) if item else None

    def on_assign_serial(self, kind: str):
        serial = self.ed_serial.text().strip()
        if not serial:
            return
        jid = self._selected_job_id(self.tbl_queue)
        msg = self.engine.set_serial(jid, serial, kind)
        self.ed_serial.clear()
        self.statusBar().showMessage(f"{serial}: {msg}", 8000)
        self.refresh()

    def on_generate_ref(self):
        ref = self.engine.generate_reference()
        jid = self._selected_job_id(self.tbl_queue)
        msg = self.engine.set_serial(jid, ref, "generated")
        QMessageBox.information(self, "รหัสอ้างอิงที่ระบบออก",
                                f"รหัส: {ref}\n{msg}\n\nเขียนหรือพิมพ์รหัสนี้ติดชิ้นงาน/ภาชนะประจำชิ้น")
        self.refresh()

    # ------------------------------------------------------------------ history tab
    def _build_history_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.ed_hist_filter = QLineEdit()
        self.ed_hist_filter.setPlaceholderText("ค้นหา: ไฟล์ / Project / Piece / Serial")
        self.ed_hist_filter.textChanged.connect(self.refresh_history)
        row.addWidget(self.ed_hist_filter, 1)
        for text, fn in [("ลองใหม่เฉพาะ PDF", self.on_retry_pdf), ("ส่งกลับเข้าคิว", self.on_requeue),
                         ("ส่งไป Issues", self.on_send_issues), ("เปิด PDF", self.on_open_pdf),
                         ("ผูก/แก้รหัสชิ้นงาน", self.on_hist_serial), ("รีเฟรช", self.refresh_history)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)
        self.tbl_hist = QTableWidget(0, 16)
        self.tbl_hist.setHorizontalHeaderLabels([
            "ID", "ไฟล์ต้นฉบับ", "Project", "Piece Template", "Piece", "รหัสชิ้นงาน", "เข้าคิว", "เริ่ม",
            "ออกจากคิว", "สถานะ", "ขั้นล่าสุด", "ผล", "PDF", "ไฟล์อยู่ที่", "สาเหตุ", "แหล่งผล"])
        self._table_defaults(self.tbl_hist)
        self.tbl_hist.itemSelectionChanged.connect(self._show_hist_log)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.tbl_hist)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        split.addWidget(self.txt_log)
        split.setSizes([500, 180])
        v.addWidget(split, 1)
        return w

    def refresh_history(self):
        flt = self.ed_hist_filter.text().strip().lower()
        jobs = self.hist.jobs(limit=2000)
        if flt:
            jobs = [j for j in jobs if flt in " ".join([j.original_name, j.project_name, j.piece_name,
                                                        j.serial]).lower()]
        sel = self._selected_job_id(self.tbl_hist)
        t = self.tbl_hist
        t.setRowCount(len(jobs))
        for r, j in enumerate(jobs):
            vals = [j.id, j.original_name, j.project_name, j.piece_template, j.piece_name,
                    (j.serial + (" (ระบบออก)" if j.serial_kind == "generated" else "")) if j.serial else "⚠ ไม่มี",
                    fmt_time(j.queued_at), fmt_time(j.started_at), fmt_time(j.finished_at),
                    H.STATE_LABEL.get(j.state, j.state), H.CP_LABEL.get(j.checkpoint, ""), j.result,
                    j.pdf_path, j.final_path, (j.failed_step + ": " if j.failed_step else "") + j.error,
                    "จำลอง" if j.simulated else (j.engine_info or "Inspector")]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                if c == 0:
                    it.setData(Qt.UserRole, j.id)
                if j.state in STATE_COLOR:
                    it.setBackground(QColor(STATE_COLOR[j.state]))
                if c == 11 and j.result == "NG":
                    it.setForeground(QColor("#c62828"))
                if c == 15 and j.simulated:
                    it.setForeground(QColor("#b36b00"))
                t.setItem(r, c, it)
            if j.id == sel:
                t.selectRow(r)

    def _show_hist_log(self):
        jid = self._selected_job_id(self.tbl_hist)
        if jid is None:
            self.txt_log.clear()
            return
        lines = [f"{fmt_time(at)}  {txt}" for at, txt in self.hist.events(jid)]
        meas = self.hist.measurements(jid)
        if meas:
            lines.append("")
            lines.append("ผลวัด:")
            for m in meas:
                lines.append(f"  {m['control']:<20} ค่า {m['value']:.4f}  Nominal {m['nominal']:.3f}  "
                             f"Tol {m['tol_low']:+.3f}/{m['tol_high']:+.3f}  {m['status']}")
        self.txt_log.setPlainText("\n".join(lines))

    def _hist_action(self, fn):
        jid = self._selected_job_id(self.tbl_hist)
        if jid is None:
            QMessageBox.information(self, "เลือกงาน", "กรุณาเลือกงานในตารางก่อน")
            return
        msg = fn(jid)
        self.statusBar().showMessage(msg, 8000)
        self.refresh_history()

    def on_retry_pdf(self):
        self._hist_action(self.engine.retry_pdf)

    def on_requeue(self):
        self._hist_action(self.engine.requeue)

    def on_send_issues(self):
        self._hist_action(self.engine.send_to_issues)

    def on_hist_serial(self):
        jid = self._selected_job_id(self.tbl_hist)
        serial = self.ed_serial.text().strip()
        if jid is None or not serial:
            QMessageBox.information(self, "ผูกรหัส", "เลือกงานในตาราง และกรอกรหัสในช่อง Serial ที่แท็บหน้างานก่อน")
            return
        self.statusBar().showMessage(self.engine.set_serial(jid, serial, "manual"), 8000)
        self.ed_serial.clear()
        self.refresh_history()

    def on_open_pdf(self):
        jid = self._selected_job_id(self.tbl_hist)
        j = self.hist.get(jid) if jid else None
        if j and j.pdf_path and os.path.exists(j.pdf_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(j.pdf_path))

    # ------------------------------------------------------------------ main setup tab: folders + projects
    def _build_setup_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        fg = QGroupBox("โฟลเดอร์ (ใช้ร่วมกันทุก Project)")
        fl = QGridLayout(fg)
        fl.setHorizontalSpacing(10)
        fl.setVerticalSpacing(8)
        self.ed_dirs = {}
        for i, (key, label) in enumerate([("watch_dir", "Watch (ไฟล์สแกนเข้า)"), ("success_dir", "Success"),
                                          ("issues_dir", "Issues"), ("pdf_dir", "PDF Reports")]):
            ed = QLineEdit()
            b = QPushButton("เลือก…")
            b.clicked.connect(lambda _=False, e=ed: self._browse_dir(e))
            bo = QPushButton("เปิด")
            bo.setObjectName("ghost")
            bo.setToolTip("เปิดโฟลเดอร์นี้ใน Explorer")
            bo.clicked.connect(lambda _=False, e=ed: self._open_dir(e))
            r, c = divmod(i, 2)
            lab = QLabel(label)
            lab.setObjectName("fieldLabel")
            fl.addWidget(lab, r, c * 4)
            fl.addWidget(ed, r, c * 4 + 1)
            fl.addWidget(b, r, c * 4 + 2)
            fl.addWidget(bo, r, c * 4 + 3)
            self.ed_dirs[key] = ed
        fl.setColumnStretch(1, 1)
        fl.setColumnStretch(5, 1)
        v.addWidget(fg)

        pg = QGroupBox("Project  (เลือก Workspace หรือดึง Project ที่เปิดอยู่ แล้วเลือก Piece Template)")
        pl = QVBoxLayout(pg)
        self.tbl_proj = QTableWidget(0, 15)
        self.tbl_proj.setHorizontalHeaderLabels(["ใช้งาน", "ชื่อ Model (ในชื่อไฟล์)", "ชื่อ Project",
                                                 "Workspace (.pwk)",
                                                 "Piece Template (สำหรับ New Piece)", "นามสกุลไฟล์สแกน",
                                                 "Formatted Report (ว่าง = อันแรก)", "Control View (ว่าง = ทุก Control)",
                                                 "รูปแบบนำเข้า (ว่าง = ตามนามสกุล)", "Data Object ที่จะแทนที่ (ว่าง = อันแรก)",
                                                 "Alignment Group", "Alignment ที่ใช้",
                                                 "Object ที่วัด (คั่นด้วย , ว่าง = ทั้งหมด)",
                                                 "วิธีวัด", "Sequence (ว่าง = สร้างจาก Autogenerated)"])
        self.tbl_proj.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.tbl_proj.horizontalHeader().setDefaultSectionSize(150)
        self.tbl_proj.setColumnWidth(0, 70)
        self.tbl_proj.setColumnWidth(1, 200)
        self.tbl_proj.setColumnWidth(4, 260)
        self.tbl_proj.setColumnWidth(5, 120)
        self.tbl_proj.setColumnWidth(13, 190)
        self.tbl_proj.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_proj.setAlternatingRowColors(True)
        self.tbl_proj.verticalHeader().setDefaultSectionSize(34)
        self.tbl_proj.verticalHeader().setVisible(False)
        self.tbl_proj.itemChanged.connect(self._proj_item_changed)
        pl.addWidget(self.tbl_proj)
        r = QHBoxLayout()
        bws = big_button("เลือก Workspace (.pwk)…", ACCENT)
        bws.setToolTip("เลือกไฟล์ Workspace แล้วโปรแกรมจะเปิดใน PolyWorks และเพิ่มทุก Project ในนั้นลงตาราง")
        bws.clicked.connect(self.on_pick_workspace)
        r.addWidget(bws)
        bdisc = big_button("ดึง Project ที่เปิดอยู่", "#4338ca")
        bdisc.setToolTip("อ่านรายชื่อ Project ที่เปิดอยู่ใน PolyWorks|Inspector พร้อม Piece Template, Report, "
                         "Data Object ของแต่ละ Project แล้วเพิ่มลงตาราง")
        bdisc.clicked.connect(self.on_discover_projects)
        r.addWidget(bdisc)
        for text, fn in [("+ เพิ่ม Project เอง", self._add_proj_row), ("ลบที่เลือก", self._del_proj_row),
                         ("เลือกไฟล์ Workspace…", self._browse_proj_ref)]:
            bb = QPushButton(text)
            bb.clicked.connect(fn)
            r.addWidget(bb)
        self.chk_more_cols = QCheckBox("แสดงช่องเพิ่มเติม (ไม่บังคับ)")
        self.chk_more_cols.toggled.connect(self._show_optional_cols)
        r.addWidget(self.chk_more_cols)
        self._show_optional_cols(False)
        r.addStretch(1)
        pl.addLayout(r)
        v.addWidget(pg, 1)

        r = QHBoxLayout()
        self.lbl_settings = QLabel("")
        self.lbl_settings.setWordWrap(True)
        bimport = QPushButton("โหลดไฟล์ตั้งค่า (.json)...")
        bimport.setToolTip("อ่านไฟล์ตั้งค่า เช่น examples\\config_IMPart.json เข้าฟอร์ม แล้วกดบันทึกการตั้งค่าเพื่อใช้งาน")
        bimport.clicked.connect(self.on_import_settings)
        bcheck = QPushButton("ตรวจความพร้อม")
        bcheck.clicked.connect(self.on_check_settings)
        bsave = big_button("บันทึกการตั้งค่า", OK_GREEN)
        bsave.clicked.connect(self.on_save_settings)
        r.addWidget(self.lbl_settings, 1)
        r.addWidget(bimport)
        r.addWidget(bcheck)
        r.addWidget(bsave)
        v.addLayout(r)
        return w

    # ------------------------------------------------------------------ general settings dialog
    def _build_settings_dialog(self) -> QDialog:
        dlg = QDialog(self)
        dlg.setWindowTitle("Settings - ตั้งค่าทั่วไป")
        dlg.setMinimumWidth(760)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 16, 16, 12)
        v.setSpacing(12)

        og = QGroupBox("การทำงาน")
        ol = QFormLayout(og)
        ol.setVerticalSpacing(8)
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("โหมดจำลอง (ไม่ต้องมี Inspector)", MODE_SIMULATION)
        self.cb_mode.addItem("PolyWorks|Inspector จริง (ผ่าน MSL)", MODE_INSPECTOR)
        ol.addRow("โหมด", self.cb_mode)
        self.sp_stable = QDoubleSpinBox()
        self.sp_stable.setRange(0.5, 600)
        self.sp_stable.setSuffix(" วินาที")
        ol.addRow("ไฟล์ต้องนิ่ง (ขนาด/เวลาไม่เปลี่ยน)", self.sp_stable)
        self.ed_marker = QLineEdit()
        self.ed_marker.setPlaceholderText("เว้นว่างถ้าไม่ใช้  เช่น .done (ต้นทางเขียน PumpCover.stl.done เมื่อส่งเสร็จ)")
        ol.addRow("ไฟล์สัญญาณส่งเสร็จ (ถ้ามี)", self.ed_marker)
        self.sp_parallel = QSpinBox()
        self.sp_parallel.setRange(1, 1)
        self.sp_parallel.setEnabled(False)
        ol.addRow("จำนวนงานวัดพร้อมกัน", self._with_note(
            self.sp_parallel, "ล็อกไว้ที่ 1 จนกว่าจะยืนยันกับ Inspector, MSL และไลเซนส์จริง"))
        self.sp_spc_default = QSpinBox()
        self.sp_spc_default.setRange(2, 200)
        ol.addRow("SPC ค่าเริ่มต้น (ชิ้น)", self.sp_spc_default)
        v.addWidget(og)

        ig = QGroupBox("การเชื่อมต่อ Inspector (โหมดจริง)")
        il = QFormLayout(ig)
        il.setVerticalSpacing(8)
        self.ed_runner = QLineEdit()
        self.ed_runner.setPlaceholderText("ProgID หรือ {CLSID} ของ Workspace Manager - หาได้ด้วย tools\\inspector_probe.py")
        il.addRow("COM class ของ Workspace Manager", self.ed_runner)
        self.ed_serial_prop = QLineEdit()
        self.ed_serial_prop.setPlaceholderText("ชื่อ Customizable Piece Property ที่เก็บ Serial (เว้นว่าง = ไม่ส่ง Serial เข้า Inspector)")
        il.addRow("Piece Property สำหรับ Serial", self.ed_serial_prop)
        note = QLabel("ถ้า PolyWorks, Workspace หรือ Project ยังไม่ได้เปิด โปรแกรมจะเปิดให้อัตโนมัติ")
        note.setObjectName("hint")
        note.setWordWrap(True)
        il.addRow("", note)
        self.ed_pw_exe = QLineEdit()
        self.ed_pw_exe.setPlaceholderText("ว่าง = เปิดไฟล์ .pwk ด้วยโปรแกรมที่ Windows ตั้งไว้ (ควรเป็น PolyWorks 2026)")
        bexe = QPushButton("เลือก…")
        bexe.clicked.connect(self._browse_pw_exe)
        h = QHBoxLayout()
        h.addWidget(self.ed_pw_exe, 1)
        h.addWidget(bexe)
        il.addRow("โปรแกรม PolyWorks (.exe)", h)
        bmac = QPushButton("เปิดโฟลเดอร์ macro สำหรับเปิดโปรแกรมนี้จาก PolyWorks")
        bmac.setToolTip("PWT_Settings_Inspector.pwmacro / PWT_Settings_WorkspaceManager.pwmacro "
                        "ลากไปวางใน Custom Tab หรือ Macro Script ของ PolyWorks")
        bmac.clicked.connect(self._open_macro_folder)
        il.addRow("Macro PolyWorks", bmac)
        self.ed_macro_dir = QLineEdit()
        b = QPushButton("เลือก…")
        b.clicked.connect(lambda: self._browse_dir(self.ed_macro_dir))
        h = QHBoxLayout()
        h.addWidget(self.ed_macro_dir, 1)
        h.addWidget(b)
        il.addRow("โฟลเดอร์ไฟล์ MSL", h)
        self.ed_pw_version = QLineEdit()
        self.ed_pw_version.setPlaceholderText("เช่น PolyWorks 2026 IR6")
        il.addRow("เวอร์ชัน PolyWorks / IR", self.ed_pw_version)
        v.addWidget(ig)

        r = QHBoxLayout()
        hint = QLabel("ค่าในหน้านี้ใช้งานเมื่อกด 'บันทึกการตั้งค่า'")
        hint.setObjectName("hint")
        r.addWidget(hint, 1)
        bclose = QPushButton("ปิด")
        bclose.clicked.connect(dlg.reject)
        bsave = big_button("บันทึกการตั้งค่า", ACCENT)
        bsave.clicked.connect(lambda: self.on_save_settings() and dlg.accept())
        r.addWidget(bclose)
        r.addWidget(bsave)
        v.addLayout(r)
        return dlg

    def open_settings(self):
        self.dlg_settings.show()
        self.dlg_settings.raise_()
        self.dlg_settings.activateWindow()

    def _open_dir(self, ed: QLineEdit):
        d = ed.text().strip()
        if d and os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        else:
            self.statusBar().showMessage(f"ไม่พบโฟลเดอร์: {d or '(ว่าง)'}", 6000)

    def _with_note(self, widget, note):
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(widget)
        lab = QLabel(note)
        lab.setStyleSheet("color:#666")
        h.addWidget(lab, 1)
        return box

    def _browse_dir(self, ed: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์", ed.text() or str(Path.home()))
        if d:
            ed.setText(d)

    def _add_proj_row(self, pc: ProjectConfig | None = None):
        pc = pc or ProjectConfig("", extensions=[".stl"])
        t = self.tbl_proj
        t.blockSignals(True)
        r = t.rowCount()
        t.insertRow(r)
        chk = QTableWidgetItem()
        chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        chk.setCheckState(Qt.Checked if pc.enabled else Qt.Unchecked)
        t.setItem(r, 0, chk)
        t.setItem(r, 1, QTableWidgetItem(pc.model_name))
        t.setItem(r, 2, QTableWidgetItem(pc.project_name if pc.project_name != pc.model_name else ""))
        t.item(r, 2).setToolTip("เว้นว่าง = ใช้ชื่อเดียวกับ Model")
        t.setItem(r, 3, QTableWidgetItem(pc.project_ref))
        t.setItem(r, 4, QTableWidgetItem(pc.piece_template))
        self._set_template_choices(r, [], pc.piece_template)
        cb = QComboBox()
        cb.setEditable(True)
        cb.addItems(COMMON_EXTS + [", ".join(COMMON_EXTS[:2])])
        cb.setCurrentText(", ".join(pc.extensions))
        cb.setToolTip("เลือกหรือพิมพ์ คั่นหลายนามสกุลด้วยจุลภาค (.stl กับ .STL ถือว่าเหมือนกัน)")
        t.setCellWidget(r, 5, cb)
        t.setItem(r, 6, QTableWidgetItem(pc.report_name))
        t.setItem(r, 7, QTableWidgetItem(pc.control_view))
        t.setItem(r, 8, QTableWidgetItem(pc.import_format))
        t.setItem(r, 9, QTableWidgetItem(pc.data_object))
        t.setItem(r, 10, QTableWidgetItem(pc.alignment_group))
        t.setItem(r, 11, QTableWidgetItem(pc.alignment_name))
        t.setItem(r, 12, QTableWidgetItem(", ".join(pc.measure_objects)))
        mcb = QComboBox()
        mcb.addItem("Extract (ทดสอบแล้ว)", "extract")
        mcb.addItem("Play Inspection (ทดลอง)", "play_inspection")
        mcb.setCurrentIndex(1 if pc.measure_method == "play_inspection" else 0)
        mcb.setToolTip("Play Inspection = ใช้ Sequence ของ Inspector (ข้ามขั้น Data Object เพราะโปรแกรม replace สแกนให้แล้ว)")
        t.setCellWidget(r, 13, mcb)
        t.setItem(r, 14, QTableWidgetItem(pc.sequence_name))
        t.blockSignals(False)
        return r

    OPTIONAL_COLS = (2, 6, 7, 8, 9, 10, 11, 12, 14)

    def _open_macro_folder(self):
        from ..polyworks_macro import write_launcher_macros
        files = write_launcher_macros(self.data_dir)
        if files:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(files[0].parent)))
        else:
            QMessageBox.warning(self, "สร้าง macro ไม่ได้", "เขียนไฟล์ macro ไม่ได้")

    def bring_to_front(self, tab: str = "floor"):
        idx = {"setup": TAB_SETUP, "floor": TAB_FLOOR, "history": TAB_HISTORY, "settings": TAB_SETUP}.get(tab, TAB_FLOOR)
        self.tabs.setCurrentIndex(idx)
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()
        if tab == "settings":
            self.open_settings()

    def _show_optional_cols(self, on: bool):
        for c in self.OPTIONAL_COLS:
            self.tbl_proj.setColumnHidden(c, not on)

    def _set_template_choices(self, r: int, names: list[str], current: str = ""):
        cb = QComboBox()
        cb.setEditable(True)
        cb.addItems(names)
        cb.setCurrentText(current or (names[0] if names else ""))
        cb.setToolTip("Piece Template ที่ใช้ทำ New Piece" + (f" (ใน Project มี: {', '.join(names)})" if names else ""))
        self.tbl_proj.setCellWidget(r, 4, cb)

    def _template_of_row(self, r: int) -> str:
        w = self.tbl_proj.cellWidget(r, 4)
        if isinstance(w, QComboBox):
            return w.currentText().strip()
        return self._cell(self.tbl_proj, r, 4)

    def _apply_discovery(self, r: int, info: dict):
        t = self.tbl_proj
        self._set_template_choices(r, info["templates"], self._template_of_row(r))
        for col, key in [(6, "reports"), (7, "control_views"), (9, "data"), (10, "alignment_groups"),
                         (14, "sequences")]:
            it = t.item(r, col)
            if it is not None and info[key]:
                it.setToolTip("ใน Project มี: " + ", ".join(info[key]))

    def _row_for(self, pwk: str, name: str):
        t = self.tbl_proj
        for r in range(t.rowCount()):
            if self._cell(t, r, 3).lower() == pwk.lower() and \
                    (self._cell(t, r, 2) or self._cell(t, r, 1)).lower() == name.lower():
                return r
        return None

    def on_pick_workspace(self):
        if self.engine.current is not None:
            QMessageBox.warning(self, "กำลังวัดงาน", "รอให้งานปัจจุบันจบก่อน")
            return
        f, _ = QFileDialog.getOpenFileName(self, "เลือกไฟล์ Workspace ของ PolyWorks", "",
                                           "PolyWorks Workspace (*.pwk)")
        if not f:
            return
        pwk = os.path.normpath(f)
        insp = ComInspector(self._form_to_cfg())
        self.setCursor(Qt.WaitCursor)
        try:
            names = insp.workspace_projects(pwk)
        except Exception as e:
            self.unsetCursor()
            QMessageBox.warning(self, "อ่าน Workspace ไม่ได้", str(e))
            return
        self.unsetCursor()
        if not names:
            QMessageBox.information(self, "ไม่พบ Project", f"ไม่มี Project ของ Inspector ใน {pwk}")
            return
        rows = {}
        for name in names:
            r = self._row_for(pwk, name)
            if r is None:
                r = self._add_proj_row(ProjectConfig(name, project_ref=pwk, project_name=name))
            rows[name] = r
        ask = QMessageBox.question(self, "อ่านรายชื่อ Piece Template",
                                   f"พบ {len(names)} Project: {', '.join(names)}\n\n"
                                   "ให้โปรแกรมเปิดแต่ละ Project ใน Inspector เพื่ออ่านรายชื่อ Piece Template เลยไหม?\n"
                                   "(ถ้าไม่ ให้พิมพ์ชื่อ Template เอง)")
        failed = []
        if ask == QMessageBox.Yes:
            self.setCursor(Qt.WaitCursor)
            for name, r in rows.items():
                try:
                    self._apply_discovery(r, insp.discover(pwk, name, open_if_needed=True))
                except Exception as e:
                    failed.append(f"{name}: {e}")
            self.unsetCursor()
        self.lbl_settings.setStyleSheet("color:#1565c0")
        self.lbl_settings.setText(f"เพิ่ม/อัปเดต {len(names)} Project จาก {os.path.basename(pwk)}"
                                  + (" • อ่านไม่ได้: " + "; ".join(failed) if failed else "")
                                  + " • ตรวจ Piece Template แล้วกด 'บันทึกการตั้งค่า'")

    def on_discover_projects(self):
        if self.engine.current is not None:
            QMessageBox.warning(self, "กำลังวัดงาน", "รอให้งานปัจจุบันจบก่อน แล้วค่อยดึง Project จาก Inspector")
            return
        cfg = self._form_to_cfg()
        insp = ComInspector(cfg)
        self.setCursor(Qt.WaitCursor)
        try:
            running = insp.running_projects()
        except Exception as e:
            self.unsetCursor()
            QMessageBox.warning(self, "เชื่อม PolyWorks ไม่ได้", f"{e}\n\nเปิด PolyWorks และเปิด Project ใน Inspector ก่อน")
            return
        t = self.tbl_proj
        existing = {(self._cell(t, r, 3).lower(), (self._cell(t, r, 2) or self._cell(t, r, 1)).lower()): r
                    for r in range(t.rowCount())}
        added, updated, failed = [], [], []
        for pwk, name in running:
            try:
                info = insp.discover(pwk, name)
            except Exception as e:
                failed.append(f"{name}: {e}")
                continue
            r = existing.get((pwk.lower(), name.lower()))
            if r is None:
                r = self._add_proj_row(ProjectConfig(name, project_ref=pwk, project_name=name))
                added.append(name)
            else:
                updated.append(name)
            self._apply_discovery(r, info)
        self.unsetCursor()
        if not running:
            QMessageBox.information(self, "ไม่พบ Project", "ยังไม่มี Project ที่เปิดอยู่ใน Inspector\n"
                                    "เปิด Workspace และ Project ใน PolyWorks ก่อน แล้วกดอีกครั้ง")
            return
        msg = []
        if added:
            msg.append("เพิ่ม: " + ", ".join(added))
        if updated:
            msg.append("อัปเดตรายชื่อ Template: " + ", ".join(updated))
        if failed:
            msg.append("อ่านไม่ได้: " + "; ".join(failed))
        msg.append("ตรวจช่อง Piece Template แล้วกด 'บันทึกการตั้งค่า'")
        self.lbl_settings.setStyleSheet("color:#1565c0")
        self.lbl_settings.setText(" • ".join(msg))

    def _proj_item_changed(self, item):
        if item.column() == 1:
            ph = self.tbl_proj.item(item.row(), 2)
            if ph is not None and not ph.text():
                ph.setToolTip(f"เว้นว่าง = ใช้ชื่อ '{item.text()}'")

    def _del_proj_row(self):
        r = self.tbl_proj.currentRow()
        if r >= 0:
            self.tbl_proj.removeRow(r)

    def _browse_pw_exe(self):
        f, _ = QFileDialog.getOpenFileName(self, "เลือกโปรแกรม PolyWorks 2026", r"C:\Program Files\InnovMetric",
                                           "โปรแกรม (*.exe)")
        if f:
            self.ed_pw_exe.setText(f)

    def _browse_proj_ref(self):
        r = self.tbl_proj.currentRow()
        if r < 0:
            QMessageBox.information(self, "เลือกแถว", "เลือกแถว Project ก่อน")
            return
        f, _ = QFileDialog.getOpenFileName(self, "เลือกไฟล์ Workspace ของ PolyWorks", "",
                                           "PolyWorks Workspace (*.pwk);;ทุกไฟล์ (*)")
        if f:
            self.tbl_proj.item(r, 3).setText(f)

    @staticmethod
    def _cell(t, r, c) -> str:
        it = t.item(r, c)
        return it.text().strip() if it else ""

    def _form_to_cfg(self) -> AppConfig:
        cfg = AppConfig.from_dict(self.cfg.to_dict())
        for k, ed in self.ed_dirs.items():
            setattr(cfg, k, ed.text().strip())
        cfg.mode = self.cb_mode.currentData()
        cfg.stable_seconds = self.sp_stable.value()
        m = self.ed_marker.text().strip()
        cfg.done_marker_ext = ("." + m.lstrip(".")) if m else ""
        cfg.spc_n = self.sp_spc_default.value()
        cfg.inspector.workspace_manager_class = self.ed_runner.text().strip()
        cfg.inspector.serial_property = self.ed_serial_prop.text().strip()
        cfg.inspector.start_module_if_needed = True
        cfg.inspector.polyworks_exe = self.ed_pw_exe.text().strip()
        cfg.inspector.macro_dir = self.ed_macro_dir.text().strip()
        cfg.inspector.polyworks_version = self.ed_pw_version.text().strip()
        projects = []
        t = self.tbl_proj
        for r in range(t.rowCount()):
            model = (t.item(r, 1).text() if t.item(r, 1) else "").strip()
            if not model:
                continue
            exts = [e for e in t.cellWidget(r, 5).currentText().replace(";", ",").split(",") if e.strip()]
            projects.append(ProjectConfig(
                model_name=model, project_name=(t.item(r, 2).text().strip() if t.item(r, 2) else ""),
                project_ref=t.item(r, 3).text().strip(), piece_template=self._template_of_row(r),
                extensions=exts, enabled=t.item(r, 0).checkState() == Qt.Checked,
                report_name=self._cell(t, r, 6), control_view=self._cell(t, r, 7),
                import_format=self._cell(t, r, 8), data_object=self._cell(t, r, 9),
                alignment_group=self._cell(t, r, 10), alignment_name=self._cell(t, r, 11),
                measure_objects=[o.strip() for o in self._cell(t, r, 12).split(",") if o.strip()],
                measure_method=(t.cellWidget(r, 13).currentData() if t.cellWidget(r, 13) else "extract"),
                sequence_name=self._cell(t, r, 14)))
        cfg.projects = projects
        return cfg

    def _load_settings_into_form(self):
        c = self.cfg
        for k, ed in self.ed_dirs.items():
            ed.setText(getattr(c, k))
        self.cb_mode.setCurrentIndex(0 if c.mode == MODE_SIMULATION else 1)
        self.sp_stable.setValue(c.stable_seconds)
        self.ed_marker.setText(c.done_marker_ext)
        self.sp_spc_default.setValue(c.spc_n)
        self.ed_runner.setText(c.inspector.workspace_manager_class)
        self.ed_serial_prop.setText(c.inspector.serial_property)
        self.ed_pw_exe.setText(c.inspector.polyworks_exe)
        self.ed_macro_dir.setText(c.inspector.macro_dir)
        self.ed_pw_version.setText(c.inspector.polyworks_version)
        self.tbl_proj.setRowCount(0)
        for p in c.projects:
            self._add_proj_row(p)

    def on_import_settings(self):
        f, _ = QFileDialog.getOpenFileName(self, "เลือกไฟล์ตั้งค่า", str(Path.cwd()), "Config (*.json)")
        if not f:
            return
        try:
            loaded = AppConfig.load(f)
        except Exception as e:                       # bad JSON etc.
            QMessageBox.warning(self, "โหลดไฟล์ตั้งค่าไม่ได้", f"{f}\n{e}")
            return
        keep = self.cfg
        self.cfg = loaded
        self._load_settings_into_form()
        self.cfg = keep
        self.lbl_settings.setStyleSheet("color:#1565c0")
        self.lbl_settings.setText(f"โหลดจาก {f} แล้ว กด 'บันทึกการตั้งค่า' เพื่อใช้งาน")

    def on_check_settings(self):
        cfg = self._form_to_cfg()
        problems = cfg.validate()
        if cfg.mode == MODE_INSPECTOR:
            problems += ComInspector(cfg).check_ready()
        if problems:
            self.lbl_settings.setStyleSheet("color:#c62828")
            self.lbl_settings.setText("ยังไม่พร้อม: " + " • ".join(problems))
        else:
            self.lbl_settings.setStyleSheet("color:#2e7d32")
            self.lbl_settings.setText("พร้อมใช้งาน: โฟลเดอร์เข้าถึงได้และการตั้งค่าครบ")

    def on_save_settings(self):
        if self.engine.current is not None or self.engine.monitoring:
            QMessageBox.warning(self, "บันทึกไม่ได้", "กรุณาหยุด Monitoring และรอให้งานปัจจุบันจบก่อนแก้การตั้งค่า")
            return False
        new = self._form_to_cfg()
        new.save(self.cfg_path)
        self.engine.shutdown()
        self.cfg = new
        self._build_engine()
        self._refresh_banner()
        self.sp_spc_n.setValue(new.spc_n)
        self.on_check_settings()
        self.statusBar().showMessage(f"บันทึกการตั้งค่าแล้ว ({self.cfg_path})", 8000)
        return True

    # ------------------------------------------------------------------ periodic refresh
    def refresh(self):
        e = self.engine
        running = e.current is not None
        self.btn_start.setEnabled(not e.monitoring)
        self.btn_stopmon.setEnabled(e.monitoring)
        self.btn_stopjob.setEnabled(running or e.monitoring)
        if e.monitoring:
            self.lbl_mon.setText("● กำลังเฝ้าโฟลเดอร์")
            self.lbl_mon.setStyleSheet(self._chip_style("#dcfce7", OK_GREEN))
        elif running:
            self.lbl_mon.setText("● หยุด Monitoring แล้ว: รองานปัจจุบันจบ ไม่เริ่มงานถัดไป")
            self.lbl_mon.setStyleSheet(self._chip_style("#fef3c7", "#92400e"))
        else:
            self.lbl_mon.setText("○ ไม่ได้ Monitoring")
            self.lbl_mon.setStyleSheet(self._chip_style("#f3f4f6", MUTED))

        job = self.hist.get(e.current.id) if running else None
        if job:
            self.cur["project"].setText(job.project_name)
            self.cur["file"].setText(job.original_name)
            self.cur["piece"].setText(job.piece_name or "-")
            self.cur["serial"].setText(job.serial or "⚠ ไม่มีรหัสชิ้นจริง: ค้นงานได้จาก Model/เวลา แต่ยืนยันชิ้นจริงไม่ได้")
            self.cur["serial"].setStyleSheet("" if job.serial else "color:#b36b00")
            step = e.current.status_text or H.CP_LABEL[job.checkpoint]
            if job.state == H.CANCELLING:
                step = f"กำลังรอการยกเลิก… (Inspector กำลังทำ: {step}) จะหยุดที่จุดปลอดภัยถัดไป"
            self.cur["step"].setText(step)
            self.progress.setValue(job.progress)
            self.lbl_problem.setText("")
            self._last_job_id = job.id
        else:
            last = self.hist.get(getattr(self, "_last_job_id", -1)) if getattr(self, "_last_job_id", None) else None
            if last and last.state in (H.ISSUE, H.STOPPED, H.RECOVERY):
                # keep last values on stop / error
                self.cur["step"].setText(f"{H.STATE_LABEL[last.state]} (ค้างหลังขั้น: {H.CP_LABEL[last.checkpoint]})")
                self.progress.setValue(last.progress)
                self.lbl_problem.setText(("ขั้นที่ล้มเหลว: " + last.failed_step + " - " if last.failed_step else "")
                                         + last.error)
            elif last and last.state == H.DONE:
                self.cur["step"].setText(f"เสร็จ: {last.piece_name} ผล {last.result} → PDF {Path(last.pdf_path).name}")
                self.progress.setValue(100)
                self.lbl_problem.setText("")
            else:
                for k in self.cur:
                    self.cur[k].setText("-")
                self.progress.setValue(0)
        self._refresh_queue()
        if self.tabs.currentIndex() == TAB_HISTORY:
            self.refresh_history()

    def _refresh_queue(self):
        e = self.engine
        jobs = e.queue()
        if e.current is not None:
            cur = self.hist.get(e.current.id)
            jobs = [cur] + [j for j in jobs if j.id != cur.id]
        stuck = self.hist.jobs((H.STOPPED, H.RECOVERY))
        jobs += stuck
        sel = self._selected_job_id(self.tbl_queue)
        t = self.tbl_queue
        t.setRowCount(len(jobs))
        for r, j in enumerate(jobs):
            note = ""
            if j.state == H.WAITING_FILE:
                note = e.last_status
            elif j.state in (H.STOPPED, H.RECOVERY):
                note = j.error + "  (จัดการได้ที่แท็บประวัติงาน)"
            elif not j.serial:
                note = "⚠ ไม่มีรหัสชิ้นจริง"
            vals = [r + 1, j.original_name, j.project_name, j.piece_name, j.serial,
                    fmt_time(j.queued_at), H.STATE_LABEL.get(j.state, j.state), note]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if c == 0:
                    it.setData(Qt.UserRole, j.id)
                if j.state in STATE_COLOR:
                    it.setBackground(QColor(STATE_COLOR[j.state]))
                t.setItem(r, c, it)
            if j.id == sel:
                t.selectRow(r)
        if e.pending_serial:
            self.lbl_serial_hint.setText(f"รหัส {e.pending_serial[0]} รอผูกกับไฟล์สแกนถัดไปที่เข้าคิว")
        else:
            self.lbl_serial_hint.setText("ถ้าเลือกงานในคิว รหัสจะผูกกับงานนั้น ถ้าไม่เลือก จะผูกกับไฟล์สแกนถัดไปที่เข้าคิว")

    # ------------------------------------------------------------------ SPC
    def refresh_spc_choices(self):
        cur = self.cb_spc_project.currentText()
        projects = self.hist.spc_projects()
        self.cb_spc_project.blockSignals(True)
        self.cb_spc_project.clear()
        self.cb_spc_project.addItems(projects)
        if cur in projects:
            self.cb_spc_project.setCurrentText(cur)
        elif self.engine.current is not None and self.engine.current.project_name in projects:
            self.cb_spc_project.setCurrentText(self.engine.current.project_name)
        self.cb_spc_project.blockSignals(False)
        self._spc_project_changed()

    def _spc_project_changed(self):
        cur = self.cb_spc_control.currentText()
        controls = self.hist.controls(self.cb_spc_project.currentText())
        self.cb_spc_control.blockSignals(True)
        self.cb_spc_control.clear()
        self.cb_spc_control.addItems(controls)
        if cur in controls:
            self.cb_spc_control.setCurrentText(cur)
        self.cb_spc_control.blockSignals(False)
        self.refresh_spc()

    def refresh_spc(self):
        proj, ctrl, n = self.cb_spc_project.currentText(), self.cb_spc_control.currentText(), self.sp_spc_n.value()
        sim = self.engine.adapter.simulated
        rows = self.hist.spc_series(proj, ctrl, n, simulated=sim) if proj and ctrl else []
        sub = f"ล่าสุด {len(rows)}/{n} ชิ้นที่บันทึกผลแล้ว"
        if rows:
            sub += f"  ({rows[0]['piece_name']} … {rows[-1]['piece_name']})"
        if self.engine.current is not None and self.engine.current.project_name == proj:
            sub += f"   •   กำลังวัด {self.engine.current.piece_name} (ยังไม่เข้ากราฟ)"
        self.chart.set_data(rows, f"Project: {proj or '-'}   |   Control: {ctrl or '-'}", sub, sim)
        t = self.tbl_spc
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, v in enumerate([i + 1, r["piece_name"], r["serial"] or "-", f"{r['value']:.4f}", r["status"]]):
                it = QTableWidgetItem(str(v))
                if r["status"] == "NG":
                    it.setForeground(QColor("#c62828"))
                t.setItem(i, c, it)

    def closeEvent(self, ev):
        if self.engine.current is not None:
            r = QMessageBox.question(self, "ยังมีงานกำลังวัด",
                                     "มีงานกำลังวัดอยู่ ถ้าปิดตอนนี้ งานจะถูกตรวจอีกครั้งเมื่อเปิดโปรแกรมใหม่\nปิดโปรแกรมหรือไม่?")
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        self.engine.shutdown()
        ev.accept()
