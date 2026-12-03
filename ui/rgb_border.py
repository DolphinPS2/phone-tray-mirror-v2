from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QConicalGradient, QColor, QPen, QWindow
from PyQt6.QtWidgets import QWidget


class RgbBorderOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.angle = 0.0
        self.border_size = 4
        self.rgb_enabled = True
        self.embed_container = None
        self.embedded_wid = None

        self.setWindowTitle("PhoneTrayMirrorContainer")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._tick)

    def embed_window(self, wid_str):
        wid_int = int(wid_str)
        if self.embedded_wid == wid_int and self.embed_container is not None:
            return
        self.clear_embedded()
        foreign = QWindow.fromWinId(wid_int)
        self.embed_container = QWidget.createWindowContainer(foreign, self)
        self.embedded_wid = wid_int
        b = self.border_size
        self.embed_container.setGeometry(b, b, max(1, self.width() - b * 2), max(1, self.height() - b * 2))
        self.embed_container.show()

    def clear_embedded(self):
        if self.embed_container is not None:
            self.embed_container.hide()
            self.embed_container.deleteLater()
            self.embed_container = None
        self.embedded_wid = None

    def set_rgb_enabled(self, enabled):
        self.rgb_enabled = enabled
        if enabled and self.isVisible():
            self.anim_timer.start(25)
        else:
            self.anim_timer.stop()
        self.update()

    def sync_geometry(self, x, y, w, h):
        b = self.border_size
        self.setGeometry(x - b, y - b, w + b * 2, h + b * 2)
        if self.embed_container is not None:
            self.embed_container.setGeometry(b, b, w, h)

    def showEvent(self, event):
        if self.rgb_enabled:
            self.anim_timer.start(25)
        super().showEvent(event)

    def hideEvent(self, event):
        self.anim_timer.stop()
        super().hideEvent(event)

    def _tick(self):
        self.angle = (self.angle + 3.0) % 360.0
        self.update()

    def paintEvent(self, event):
        if not self.rgb_enabled:
            return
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
