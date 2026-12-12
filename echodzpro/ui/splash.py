"""Startup artwork based on the original SonarDZPRO vector sonar symbol."""
from pathlib import Path
import math
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPixmap,QPainter,QColor,QFont,QLinearGradient,QPen,QPainterPath
from PySide6.QtWidgets import QSplashScreen
from echodzpro import __version__

def splash_pixmap():
    pix=QPixmap(720,396)
    pix.fill(QColor("#101e2d"))
    painter=QPainter(pix)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient=QLinearGradient(0,0,720,396)
        gradient.setColorAt(0,QColor("#0e1929"))
        gradient.setColorAt(1,QColor("#142f40"))
        painter.fillRect(pix.rect(),gradient)
        symbol=QPixmap(str(Path(__file__).with_name("sonar_symbol.png")))
        if not symbol.isNull():
            painter.drawPixmap(310,58,symbol)
        # Original sonar motif and credits; name/version updated for EchoDZPRO.
        for row in range(15):
            path=QPainterPath()
            for x in range(0,721,5):
                y=216+row*4+13*math.sin(x/79+row*.14)+7*math.sin(x/39+row*.2)
                if x==0:path.moveTo(x,y)
                else:path.lineTo(x,y)
            painter.setPen(QPen(QColor(34,166,185,30+row*2),1))
            painter.drawPath(path)
        def text(y,h,content,size,color,bold=False):
            font=QFont("Segoe UI",size)
            font.setBold(bold)
            painter.setFont(font);painter.setPen(QColor(color))
            painter.drawText(QRectF(12,y,696,h),Qt.AlignmentFlag.AlignCenter,content)
        text(137,58,"EchoDZPRO",36,"#ecf4fa",True)
        text(193,22,"SONAR & SEISMIC INTERPRETATION",11,"#b4c8d5")
        text(222,33,f"Version {__version__}",15,"#d8edf5",True)
        text(286,23,"Starting EchoDZPRO…",11,"#b4c8d5")
        painter.fillRect(QRectF(46,319,628,3),QColor("#35505e"))
        text(337,20,"Developed by Diego Zamorano and Andrés Rivera",11,"#b4c8d5")
        text(359,20,"University of Chile · 2026",11,"#b4c8d5")
    finally:
        painter.end()
    return pix

def startup_splash(app):
    splash=QSplashScreen(splash_pixmap(),Qt.WindowType.WindowStaysOnTopHint)
    splash.show()
    app.processEvents()
    return splash
