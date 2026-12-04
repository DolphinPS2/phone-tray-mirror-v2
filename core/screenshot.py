import os
import subprocess
import time
from PyQt6.QtCore import QThread, pyqtSignal
from core import mdns_qr


class ScreenshotWorker(QThread):
    finished_shot = pyqtSignal(bool, str)

    def __init__(self, active_id, current_serial=""):
        super().__init__()
        self.active_id = active_id
        self.current_serial = current_serial

    def run(self):
        serial = self.current_serial
        if not serial:
            resolved = mdns_qr.resolve_endpoint(self.active_id)
            if not resolved:
                self.finished_shot.emit(False, "Смартфон не найден в сети")
                return
            serial = resolved[0]

        try:
            pics_dir = subprocess.check_output(["xdg-user-dir", "PICTURES"], text=True).strip()
        except Exception:
            pics_dir = os.path.expanduser("~/Pictures")
        if not pics_dir or not os.path.isdir(pics_dir):
            pics_dir = os.path.expanduser("~")

        out_path = os.path.join(pics_dir, f"PhoneMirror_{time.strftime('%Y-%m-%d_%H-%M-%S')}.png")
        try:
            subprocess.run(["adb", "connect", serial], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            png_data = subprocess.check_output(["adb", "-s", serial, "exec-out", "screencap", "-p"], timeout=8)
            if png_data.startswith(b"\x89PNG"):
                with open(out_path, "wb") as f:
                    f.write(png_data)
                self.finished_shot.emit(True, out_path)
            else:
                self.finished_shot.emit(False, "Смартфон вернул некорректные данные")
        except Exception as e:
            self.finished_shot.emit(False, str(e))
