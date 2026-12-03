from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QConicalGradient, QColor, QPen, QPainterPath
from PyQt6.QtWidgets import QWidget

class RgbBorderOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.angle = 0.0
        self.border_size = 4
        self.setWindowTitle("PhoneTrayMirrorRGB")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._tick)

    def sync_geometry(self, x, y, w, h):
        dpr = self.devicePixelRatioF() or 1.0
        b = self.border_size
        self.setGeometry(int(round((x - b) / dpr)), int(round((y - b) / dpr)), int(round((w + b * 2) / dpr)), int(round((h + b * 2) / dpr)))

    def showEvent(self, event):
        self.anim_timer.start(25)
        super().showEvent(event)

    def hideEvent(self, event):
        self.anim_timer.stop()
        super().hideEvent(event)

    def _tick(self):
        self.angle = (self.angle + 3.0) % 360.0
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        b = self.border_size
        rect = QRectF(b / 2.0, b / 2.0, self.width() - b, self.height() - b)

        grad = QConicalGradient(rect.center(), self.angle)
        grad.setColorAt(0.00, QColor("#ff0040"))
        grad.setColorAt(0.17, QColor("#ff8000"))
        grad.setColorAt(0.33, QColor("#ffff00"))
        grad.setColorAt(0.50, QColor("#00ff40"))
        grad.setColorAt(0.67, QColor("#00ffff"))
        grad.setColorAt(0.83, QColor("#4000ff"))
        grad.setColorAt(1.00, QColor("#ff0040"))

        pen = QPen(grad, b)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 10, 10)
