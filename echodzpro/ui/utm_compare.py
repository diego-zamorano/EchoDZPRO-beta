"""Offline comparison before assigning a WGS84 southern UTM zone."""
import numpy as np
from pyproj import Transformer
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPolygonF, QPen
from PySide6.QtWidgets import (QDialog, QLabel, QVBoxLayout, QHBoxLayout,
                               QPushButton, QWidget, QCheckBox)

CODES = ("EPSG:32718", "EPSG:32719")
COLORS = ("#0053ad", "#ac3400")


def candidates(p):
    c = p.coordinates
    if c is None or c.crs or c.x_unit != "m" or c.y_unit != "m":
        return None
    x, y = np.asarray(c.x), np.asarray(c.y)
    valid = np.isfinite(x) & np.isfinite(y) & ((x != 0) | (y != 0))
    x, y = x[valid], y[valid]
    if not x.size or x.min() < 50000 or x.max() > 1050000 or y.min() < 1100000 or y.max() > 10000000:
        return None
    return [np.column_stack(Transformer.from_crs(code, 4326, always_xy=True).transform(x, y))
            for code in CODES]


class Comparison(QWidget):
    def __init__(self, tracks):
        super().__init__()
        self.tracks = tracks
        self.setMinimumSize(540, 300)

    def paintEvent(self, event):
        from .south_america import rings
        points = np.concatenate(self.tracks)
        center = (points.min(axis=0) + points.max(axis=0)) / 2
        aspect = np.cos(np.radians(center[1]))
        w, h = self.width(), self.height()
        scale = min((w-112)/(max(8, np.ptp(points[:,0]))*aspect),
                    (h-90)/max(2, np.ptp(points[:,1])))

        def xy(lon, lat):
            return QPointF(w/2+(lon-center[0])*aspect*scale, h/2-(lat-center[1])*scale)

        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor("#cfe7fa"))
            painter.setPen(QColor("#787e76"))
            for ring in rings():
                if abs(ring[0][1]-center[1]) > h/scale and len(ring)<20:
                    continue
                painter.setBrush(QColor("#f4f1df"))
                painter.drawPolygon(QPolygonF([xy(*pt) for pt in ring]))
            painter.setPen(QColor("#545e64"))
            for lon, lat, label in [(-71.2,-33.3,"CHILE"),(-68,-34,"ARGENTINA"),
                    (-72.5,-39,"CHILE"),(-69,-40,"ARGENTINA"),(-73,-45,"CHILE"),
                    (-69,-46,"ARGENTINA"),(-69.5,-24,"CHILE"),(-66,-25,"ARGENTINA"),
                    (-70,-29,"CHILE"),(-67,-30,"ARGENTINA"),(-73,-50,"CHILE"),
                    (-69,-51,"ARGENTINA"),(-70,-20,"CHILE"),(-67,-20,"BOLIVIA")]:
                painter.drawText(xy(lon,lat)-QPointF(18,0),label)
            for i, track in enumerate(self.tracks):
                color = QColor(COLORS[i])
                painter.setPen(QPen(color, 2))
                painter.drawPolyline(QPolygonF([xy(*pt) for pt in track[::max(1,len(track)//3000)]]))
                pos = xy(*track[len(track)//2])
                painter.setBrush(color)
                painter.drawEllipse(pos, 6, 6)
                painter.setBrush(QColor("white"))
                painter.drawRoundedRect(int(pos.x())-23,int(pos.y())-35,46,24,5,5)
                painter.drawText(pos+QPointF(-12,-18),f"{18+i}S")


def choose(parent, name, tracks, current=None, remaining=0):
    dlg = QDialog(parent)
    dlg.setWindowTitle("Compare UTM zones")
    layout = QVBoxLayout(dlg)
    label = QLabel(f"{name}\nWhich location matches your survey?  WGS 84 / Southern Hemisphere")
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    layout.addWidget(label)
    layout.addWidget(Comparison(tracks))
    layout.addWidget(QLabel("Natural Earth 1:50m  |  Southern South America only  |  Middle trace latitude, longitude"))
    batch = QCheckBox(f"Use this choice for the remaining {remaining} unassigned profiles in this import")
    if remaining:
        layout.addWidget(batch)
    row = QHBoxLayout()
    layout.addLayout(row)
    options = []
    for i, track in enumerate(tracks):
        lon, lat = track[len(track)//2]
        options.append((f"{18+i}S   {CODES[i]}\n{lat:.5f}, {lon:.5f}", CODES[i]))
    options.extend([("Local XY", ""), ("Other CRS...", "custom"), ("Cancel", None)])
    for i, (title, code) in enumerate(options):
        btn = QPushButton(title + (" (current)" if code and code == current else ""))
        btn.setAutoDefault(False)
        if i < 2:
            btn.setStyleSheet(f"background:{COLORS[i]};color:white;padding:8px")
        btn.clicked.connect(lambda checked=False, n=i: dlg.done(n+1))
        row.addWidget(btn)
    btn.setFocus()
    value = dlg.exec()
    return (options[value-1][1] if value else None), batch.isChecked()
