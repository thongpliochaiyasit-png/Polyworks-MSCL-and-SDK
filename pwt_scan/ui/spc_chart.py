"""Individuals chart drawn with QPainter (no extra plotting dependency)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..core.spc import individuals

C_LINE = QColor("#2a6fdb")
C_NG = QColor("#d1342f")
C_MEAN = QColor("#3c8d40")
C_CL = QColor("#7a7a7a")
C_SPEC = QColor("#d1342f")
C_GRID = QColor("#e4e4e4")
C_TEXT = QColor("#222222")


class SpcChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(260)
        self.rows: list[dict] = []
        self.title = ""
        self.subtitle = ""
        self.simulated = False

    def set_data(self, rows: list[dict], title: str, subtitle: str, simulated: bool):
        self.rows, self.title, self.subtitle, self.simulated = rows, title, subtitle, simulated
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), Qt.white)
        f = QFont(self.font())
        f.setBold(True)
        f.setPointSize(f.pointSize() + 1)
        p.setFont(f)
        p.setPen(C_TEXT)
        p.drawText(QRectF(10, 4, self.width() - 20, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(self.font())
        p.setPen(QColor("#555"))
        p.drawText(QRectF(10, 24, self.width() - 20, 18), Qt.AlignLeft | Qt.AlignVCenter, self.subtitle)
        if self.simulated:
            p.setPen(QColor("#b36b00"))
            p.drawText(QRectF(10, 4, self.width() - 20, 22), Qt.AlignRight | Qt.AlignVCenter, "ข้อมูลจำลอง")
        if not self.rows:
            p.setPen(QColor("#888"))
            p.drawText(self.rect(), Qt.AlignCenter, "ยังไม่มีชิ้นที่บันทึกผลแล้วสำหรับ Project/Control นี้")
            return
        vals = [r["value"] for r in self.rows]
        r0 = self.rows[-1]
        st = individuals(vals, r0["nominal"], r0["tol_low"], r0["tol_high"])
        lines = [st.mean, st.ucl, st.lcl] + [v for v in (st.usl, st.lsl) if v is not None]
        lo, hi = min(vals + lines), max(vals + lines)
        pad = (hi - lo) * 0.08 or 0.01
        lo, hi = lo - pad, hi + pad
        L, T, R, B = 70, 50, self.width() - 80, self.height() - 34
        n = len(vals)

        def x(i):
            return L + (R - L) * (i + 0.5) / max(n, 1)

        def y(v):
            return B - (B - T) * (v - lo) / (hi - lo)
        # grid + axis labels
        p.setPen(QPen(C_GRID, 1))
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            p.drawLine(QPointF(L, y(v)), QPointF(R, y(v)))
            p.setPen(QColor("#666"))
            p.drawText(QRectF(0, y(v) - 8, L - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v:.3f}")
            p.setPen(QPen(C_GRID, 1))

        def hline(v, color, label, dash):
            pen = QPen(color, 1.4)
            if dash:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(L, y(v)), QPointF(R, y(v)))
            p.drawText(QRectF(R + 4, y(v) - 8, 76, 16), Qt.AlignLeft | Qt.AlignVCenter, f"{label} {v:.3f}")
        hline(st.mean, C_MEAN, "X̄", False)
        hline(st.ucl, C_CL, "UCL", True)
        hline(st.lcl, C_CL, "LCL", True)
        if st.usl is not None:
            hline(st.usl, C_SPEC, "USL", False)
            hline(st.lsl, C_SPEC, "LSL", False)
        p.setPen(QPen(C_LINE, 2))
        for i in range(1, n):
            p.drawLine(QPointF(x(i - 1), y(vals[i - 1])), QPointF(x(i), y(vals[i])))
        for i, r in enumerate(self.rows):
            ng = r["status"] == "NG"
            p.setPen(QPen(C_NG if ng else C_LINE, 2))
            p.setBrush(C_NG if ng else Qt.white)
            p.drawEllipse(QPointF(x(i), y(r["value"])), 4.5, 4.5)
            p.setPen(QColor("#555"))
            p.drawText(QRectF(x(i) - 20, B + 4, 40, 14), Qt.AlignCenter, str(i + 1))
        p.setPen(QColor("#555"))
        cpk = f"   Cpk≈{st.cpk:.2f}" if st.cpk is not None else ""
        p.drawText(QRectF(L, B + 16, R - L, 16), Qt.AlignCenter,
                   f"ชิ้นที่ (เก่า → ใหม่)   n={n}{cpk}   จุดแดง = NG")
