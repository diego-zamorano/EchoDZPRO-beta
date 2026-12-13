"""Small original line icons, independent of OS icon themes."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_PATHS = {
    "settings":"M3 6h18 M3 12h18 M3 18h18 M8 3v6 M16 9v6 M10 15v6",
    "pick_manual":"M3 21l1-6L16 3l5 5L9 20z M4 15l5 5 M13 6l5 5",
    "pick_gap":"M3 15l5-3 M16 11l5-5 M10 8l4 8 M14 8l-4 8",
    "pick_smart":"M3 19L15 7l3 3L6 22z M12 10l3 3 M6 2v7 M2.5 5.5h7 M19 1v4 M17 3h4 M20 14v6 M17 17h6",

    "measure_ab":"M4 4h4v4H4z M16 16h4v4h-4z M8 8l8 8 M5 14l3-3 M10 19l3-3",
    "measure_depth":"M3 5h18 M12 5v15 M8 16l4 4 4-4",
    "measure_shadow":"M3 20h18 M4 4l7 9 9 7 M11 13v7 M4 4l16 16",
    "inspect":"M3 6h7l2 2h9v12H3z M3 6V4h7l2 2h7v2",
    "undo":"M9 5 3 11l6 6 M3 11h11q7 0 7 7",
    "redo":"m15 5 6 6-6 6 M21 11H10q-7 0-7 7",
    "add":"M12 4v16 M4 12h16",
    "delete":"M5 7h14 M9 7V4h6v3 M7 7l1 13h8l1-13 M10 10v7 M14 10v7",
    "rename":"m4 16 12-12 4 4L8 20H4z M13 7l4 4",
    "color":"M12 3a9 9 0 1 0 0 18h2q2 0 1-3t3-2q3 0 3-4a9 9 0 0 0-9-9z M7 10h1 M11 7h1 M16 9h1",
    "visibility":"M2 12q10-14 20 0-10 14-20 0z M12 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6",
    "hidden":"M2 12q10-14 20 0-10 14-20 0z M3 3l18 18",
    "unlock":"M6 11h12v10H6z M9 11V7a3 3 0 0 1 6 0 M12 15v3",
    "lock":"M6 11h12v10H6z M9 11V7a3 3 0 0 1 6 0v4 M12 15v3",
    "reset_view":"M3 11 12 3l9 8 M5 10v11h14V10 M10 21v-7h4v7",
    "map_follow":"M12 3v4 M12 17v4 M3 12h4 M17 12h4 M12 7a5 5 0 1 0 0 10 5 5 0 1 0 0-10 M12 11v2 M11 12h2",
    "measure_clear":"M3 7h18 M9 7V4h6v3 M6 7l1 13h10l1-13 M10 10v7 M14 10v7",
    "stretch_h":"M3 12h18 M7 8l-4 4 4 4 M17 8l4 4-4 4",
    "shrink_h":"M3 12h7 M21 12h-7 M6 8l4 4-4 4 M18 8l-4 4 4 4",
    "stretch_v":"M12 3v18 M8 7l4-4 4 4 M8 17l4 4 4-4",
    "shrink_v":"M12 3v7 M12 21v-7 M8 6l4 4 4-4 M8 18l4-4 4 4",
    "export":"M4 14v7h16v-7 M12 3v12 M7 8l5-5 5 5",
    "cut":"M4 4l16 16 M20 4 4 20 M3 3h3v3H3z M18 3h3v3h-3z",
    "merge":"M3 5h6l6 7h6 M3 19h6l6-7 M17 8l4 4-4 4",
    "brush":"m9 14 9-11 3 3-10 11 M9 14q-5 0-5 7 7 0 7-4z",
    "erase":"m3 14 10-10 8 8-8 8H9z M8 9l8 8 M13 20h8",
    "poi":"M12 3v18 M4 12h16 M8 8h8v8H8z",
    "waypoint":"M6 21V3l14 4-14 4 M3 21h6",
    "capture":"M3 7h5l2-3h4l2 3h5v13H3z M12 9a4 4 0 1 0 0 8 4 4 0 1 0 0-8",
    "annotation_erase":"m3 14 10-10 8 8-8 8H9z M8 9l8 8 M13 20h8",
    "save_picking":"M4 3h13l3 3v15H4z M8 3v7h8V3 M8 21v-7h8v7",
    "load_picking":"M3 6h7l2 2h9v12H3z M12 10v7 M9 14l3 3 3-3",
    "flip":"M12 3v18 M9 5 3 12l6 7z M15 5l6 7-6 7z",
}
def tool_icon(name):
    path = _PATHS.get(name)
    if not path:
        return QIcon()
    ink = "#7750bb" if name=="pick_smart" else "#344b63"
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode("ascii")))
    pix = QPixmap(48,48)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    try:
        renderer.render(painter)
    finally:
        painter.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def horizon_icon(color):
    pixmap=QPixmap(32,32)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2)
    painter=QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    from PySide6.QtGui import QColor
    painter.setPen(QColor("#485463"))
    painter.setBrush(QColor(color))
    painter.drawEllipse(2,2,12,12)
    painter.end()
    return QIcon(pixmap)
