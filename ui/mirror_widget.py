import time
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QPainter, QConicalGradient, QColor, QPen, QPainterPath, QImage
from PyQt6.QtWidgets import QWidget


class MirrorWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.angle = 0.0
        self.border_size = 4
        self.enable_rgb = True
        self.current_frame: QImage | None = None
        self.video_pipe = None
        self._press_pos = None
        self._press_time = 0.0
        self._dragging_window = False
        self._user_pos = None
        self._drag_offset = None

        self.setWindowTitle("PhoneTrayMirror")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._tick)

    def set_video_pipe(self, pipe):
        self.video_pipe = pipe

    def set_rgb_enabled(self, enabled: bool):
        self.enable_rgb = enabled
        self.update()

    def update_frame(self, img: QImage):
        self.current_frame = img
        self.update()

    def set_content_geometry(self, x: int, y: int, w: int, h: int):
        b = self.border_size if self.enable_rgb else 0
        self.resize(w + b * 2, h + b * 2)
        self.move(x - b, y - b)
        self.update()

    def showEvent(self, event):
        self.anim_timer.start(25)
        super().showEvent(event)

    def hideEvent(self, event):
        self.anim_timer.stop()
        super().hideEvent(event)

    def _tick(self):
        if self.enable_rgb:
            self.angle = (self.angle + 3.0) % 360.0
            self.update()

    def _content_rect(self) -> QRectF:
        b = float(self.border_size if self.enable_rgb else 0)
        return QRectF(b, b, max(1.0, self.width() - b * 2.0), max(1.0, self.height() - b * 2.0))

    def _to_norm(self, pos: QPointF):
        cr = self._content_rect()
        nx = (pos.x() - cr.x()) / cr.width()
        ny = (pos.y() - cr.y()) / cr.height()
        return max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny))

    def mousePressEvent(self, event):
        pos = event.position()
        cr = self._content_rect()
        if event.button() == Qt.MouseButton.RightButton:
            if self.video_pipe:
                self.video_pipe.send_keyevent(4)
            return
        if event.button() == Qt.MouseButton.MiddleButton:
            if self.video_pipe:
                self.video_pipe.send_keyevent(3)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            in_border = not cr.contains(pos) or (pos.y() - cr.y() < 14)
            if in_border or (event.modifiers() & Qt.KeyboardModifier.AltModifier):
                self._dragging_window = True
                if self.windowHandle() and self.windowHandle().startSystemMove():
                    return
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return
            self._press_pos = pos
            self._press_time = time.monotonic()

    def mouseMoveEvent(self, event):
        if self._dragging_window and self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._dragging_window:
                self._dragging_window = False
                self._user_pos = self.pos()
                self._drag_offset = None
                return
            if self._press_pos is not None and self.video_pipe:
                rel_pos = event.position()
                dx = abs(rel_pos.x() - self._press_pos.x())
                dy = abs(rel_pos.y() - self._press_pos.y())
                nx1, ny1 = self._to_norm(self._press_pos)
                nx2, ny2 = self._to_norm(rel_pos)
                if dx < 8 and dy < 8:
                    self.video_pipe.send_tap(nx1, ny1)
                else:
                    dt_ms = int((time.monotonic() - self._press_time) * 1000)
                    self.video_pipe.send_swipe(nx1, ny1, nx2, ny2, dt_ms)
                self._press_pos = None

    def wheelEvent(self, event):
        if not self.video_pipe:
            return
        nx, ny = self._to_norm(event.position())
        step = 0.16 if event.angleDelta().y() > 0 else -0.16
        self.video_pipe.send_swipe(nx, ny, nx, max(0.05, min(0.95, ny + step)), 140)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        cr = self._content_rect()
        radius = 10.0
        path = QPainterPath()
        path.addRoundedRect(cr, radius, radius)
        painter.save()
        painter.setClipPath(path)
        if self.current_frame and not self.current_frame.isNull():
            painter.drawImage(cr, self.current_frame)
        else:
            painter.fillRect(cr, QColor("#111318"))
        painter.restore()

        if self.enable_rgb:
            b = float(self.border_size)
            rect = QRectF(b / 2.0, b / 2.0, self.width() - b, self.height() - b)
            grad = QConicalGradient(rect.center(), self.angle)
            grad.setColorAt(0.00, QColor("#ff0040"))
            grad.setColorAt(0.17, QColor("#ff8000"))
            grad.setColorAt(0.33, QColor("#ffff00"))
            grad.setColorAt(0.50, QColor("#00ff40"))
            grad.setColorAt(0.67, QColor("#00ffff"))
            grad.setColorAt(0.83, QColor("#4000ff"))
            grad.setColorAt(1.00, QColor("#ff0040"))
            painter.setPen(QPen(grad, b))
            painter.drawRoundedRect(rect, radius, radius)
