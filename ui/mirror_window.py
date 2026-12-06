import os
import subprocess
import time
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QConicalGradient, QColor, QPen, QWindow
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QApplication

class MirrorWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PhoneTrayMirror")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.border_size = 6
        self.angle = 0.0
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._tick)
        self.anim_timer.start(25)

        self.container_widget = None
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

        args = [
            "scrcpy", "-s", serial,
            "--window-title=PhoneTrayMirrorScrcpy", 
            "--window-borderless",
            "--no-clipboard-autosync", "--no-audio",
            *( ["--stay-awake"] if stay_awake else [] ),
            "--max-size=1600", f"--max-fps={max_fps}"
        ]
        # Убираем --always-on-top из scrcpy, чтобы оно не перекрывало нашу рамку
        env = os.environ.copy()
        env["SDL_VIDEODRIVER"] = "x11"
        env["SDL_VIDEO_DRIVER"] = "x11"

        log_path = os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-mirror-v2.log"
        self.log_f = open(log_path, "w")
        self.scrcpy_proc = subprocess.Popen(args, stdout=self.log_f, stderr=subprocess.STDOUT, env=env)

        QTimer.singleShot(2500, self._embed_scrcpy_window)

    def _embed_scrcpy_window(self):
        if not self.scrcpy_proc or self.scrcpy_proc.poll() is not None:
            return
        try:
            wid = None
            # Ищем окно через wmctrl (в Snap работает надежнее)
            res = subprocess.check_output(["wmctrl", "-l"], text=True)
            for line in res.splitlines():
                if "PhoneTrayMirrorScrcpy" in line:
                    wid = line.split()[0]
                    break
                    
            if not wid:
                # Если wmctrl не нашел, пробуем xdotool
                res = subprocess.check_output(["xdotool", "search", "--name", "PhoneTrayMirrorScrcpy"], text=True)
                wids = [line.strip() for line in res.splitlines() if line.strip()]
                if not wids:
                    QTimer.singleShot(2500, self._embed_scrcpy_window) # Ждем еще секунду
                    return
                wid = wids[0]
                
            # Конвертируем ID (wmctrl выдает hex, xdotool - dec)
            wid_int = int(wid, 16) if isinstance(wid, str) and wid.startswith("0x") else int(wid)
            self.foreign_window = QWindow.fromWinId(wid_int)
            
            if self.container_widget:
                self.container_widget.deleteLater()
                
            self.container_widget = QWidget.createWindowContainer(self.foreign_window, self)
            b = self.border_size
            self.container_widget.setGeometry(b, b, self.width() - 2*b, self.height() - 2*b)
            self.container_widget.show()
            self.raise_()
        except Exception as e:
            print(f"Ошибка встраивания: {e}")
            QTimer.singleShot(2500, self._embed_scrcpy_window)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.container_widget:
            b = self.border_size
            self.container_widget.setGeometry(b, b, self.width() - 2*b, self.height() - 2*b)
        self.update()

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
