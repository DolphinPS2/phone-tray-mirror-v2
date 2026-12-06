import os
import subprocess
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QConicalGradient, QColor, QPen
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QApplication

class MirrorWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PhoneTrayMirror")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.border_size = 6
        self.angle = 0.0
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._tick)
        self.anim_timer.start(25)

        self.inner_widget = QWidget(self)
        self.inner_widget.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(self.border_size, self.border_size, self.border_size, self.border_size)
        self.layout.addWidget(self.inner_widget)

        self.scrcpy_proc = None
        self.log_f = None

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

    def start_mirror(self, serial, x, y, w, h, stay_awake=False, max_fps=30):
        self.setGeometry(x, y, w, h)
        self.show()
        QApplication.processEvents()

        inner_wid = int(self.inner_widget.winId())
        
        args = [
            "scrcpy", "-s", serial,
            "--no-clipboard-autosync", "--no-audio",
            *( ["--stay-awake"] if stay_awake else [] ),
            "--max-size=1600", f"--max-fps={max_fps}"
        ]

        env = os.environ.copy()
        env["SDL_VIDEODRIVER"] = "x11"
        env["SDL_VIDEO_DRIVER"] = "x11"
        env["SDL_WINDOWID"] = str(inner_wid) # Прямая отрисовка, Snap не помешает

        log_path = os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-mirror-v2.log"
        self.log_f = open(log_path, "w")
        self.scrcpy_proc = subprocess.Popen(args, stdout=self.log_f, stderr=subprocess.STDOUT, env=env)

    def sync_geometry(self, x, y, w, h):
        self.setGeometry(x, y, w, h)

    def stop_mirror(self):
        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
            self.scrcpy_proc.terminate()
            try: self.scrcpy_proc.wait(timeout=2)
            except: self.scrcpy_proc.kill()
        self.scrcpy_proc = None
        if self.log_f: self.log_f.close()
        self.hide()
