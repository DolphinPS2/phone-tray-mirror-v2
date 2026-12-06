#!/usr/bin/env python3
import atexit
import concurrent.futures
import fcntl
import os
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile


from core import bootstrap
bootstrap.bootstrap_modern_adb()
bootstrap.bootstrap_modern_scrcpy()

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core import deps, mdns_qr
from core.i18n import t, get_lang_mode, set_lang_mode
from core.screenshot import ScreenshotWorker
from core.video_pipe import ScrcpyVideoPipe
from ui.mirror_widget import MirrorWidget
from ui.wizard import PairingWizard


def _patch_lan_discovery():
    orig_neighbors = mdns_qr.get_lan_neighbors

    def _fast_arp_neighbors():
        if shutil.which("avahi-browse"):
            return orig_neighbors()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
            prefix = ".".join(local_ip.split(".")[:3])
            targets = [f"{prefix}.{i}" for i in range(1, 255) if f"{prefix}.{i}" != local_ip]
            with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
                list(ex.map(
                    lambda ip: subprocess.run(
                        ["ping", "-c", "1", "-W", "1", ip],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    ),
                    targets,
                ))
        except Exception:
            pass
        return orig_neighbors()

    mdns_qr.get_lan_neighbors = _fast_arp_neighbors


_patch_lan_discovery()


class PhoneTrayApp:
    def __init__(self, app):
        self.app = app
        self.app.setQuitOnLastWindowClosed(False)

        self.video_pipe = None
        self._last_toggle = 0.0
        self.current_serial = ""
        self.window_visible = False
        self.frame_ready = False
        self.last_tex = None
        self.zoom_mode = False
        self.enable_rgb = True
        self.stay_awake = False
        self._saved_screen_timeout = None
        self.awake_tick = 0
        self.base_height = 640

        self.mirror_widget = MirrorWidget()
        self.wizard = None

        self.tray = QSystemTrayIcon()
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.svg")
        if not os.path.exists(icon_path) and os.environ.get("SNAP"):
            icon_path = os.path.join(os.environ["SNAP"], "usr/share/icons/hicolor/scalable/apps/phone-tray-mirror.svg")
        icon = QIcon(icon_path) if os.path.exists(icon_path) else QIcon.fromTheme("smartphone")
        self.tray.setIcon(icon)
        self.tray.setToolTip("Phone Tray Mirror — Нажмите для подключения")
        self.tray.activated.connect(self._on_tray_activated)

        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._on_menu_open)
        self.menu.aboutToHide.connect(self._on_menu_close)
        atexit.register(self.force_disconnect)
        self.tray.setContextMenu(self.menu)
        self._rebuild_menu()
        self.tray.show()

        self.monitor_timer = QTimer()
        self.monitor_timer.timeout.connect(self._monitor_tick)
        self.monitor_timer.start(2000)

        _, missing, _ = deps.get_missing_packages()
        devs = mdns_qr.load_devices().get("devices", {})
        if (not os.environ.get("SNAP") and missing) or not devs:
            QTimer.singleShot(300, self.open_wizard)

    def _rebuild_menu(self):
        self.menu.clear()
        data = mdns_qr.load_devices()
        active_id = data.get("active_id", "")
        devices = data.get("devices", {})

        add_act = QAction(t("add_device"), self.menu)
        add_act.triggered.connect(self.open_wizard)
        self.menu.addAction(add_act)

        if devices:
            self.menu.addSeparator()
            for hw_id, info in devices.items():
                act = QAction(f"📱 {info.get('name', hw_id)}", self.menu)
                act.setCheckable(True)
                act.setChecked(hw_id == active_id)
                act.triggered.connect(lambda checked, hid=hw_id: self.select_device(hid))
                self.menu.addAction(act)

        self.menu.addSeparator()
        zoom_act = QAction(t("zoom_135"), self.menu)
        zoom_act.setCheckable(True)
        zoom_act.setChecked(self.zoom_mode)
        zoom_act.triggered.connect(self.toggle_zoom)
        self.menu.addAction(zoom_act)

        rgb_act = QAction(t("rgb_border"), self.menu)
        rgb_act.setCheckable(True)
        rgb_act.setChecked(self.enable_rgb)
        rgb_act.triggered.connect(self.toggle_rgb)
        self.menu.addAction(rgb_act)

        awake_act = QAction(t("stay_awake"), self.menu)
        awake_act.setCheckable(True)
        awake_act.setChecked(self.stay_awake)
        awake_act.triggered.connect(self.toggle_stay_awake)
        self.menu.addAction(awake_act)

        if active_id and active_id in devices:
            shot_act = QAction(t("screenshot"), self.menu)
            shot_act.triggered.connect(self.take_screenshot)
            self.menu.addAction(shot_act)

        if self.video_pipe and self.video_pipe.isRunning():
            disc_act = QAction(t("disconnect"), self.menu)
            disc_act.triggered.connect(self.force_disconnect)
            self.menu.addAction(disc_act)

        self.menu.addSeparator()
        lang_menu = self.menu.addMenu(t("lang_menu"))
        cur_lang = get_lang_mode()
        for code, title in (("auto", t("lang_auto")), ("ru", "Русский"), ("en", "English")):
            l_act = QAction(title, lang_menu)
            l_act.setCheckable(True)
            l_act.setChecked(cur_lang == code)
            l_act.triggered.connect(lambda checked, c=code: (set_lang_mode(c), self._rebuild_menu()))
            lang_menu.addAction(l_act)

        quit_act = QAction(t("quit"), self.menu)
        quit_act.triggered.connect(self._quit)
        self.menu.addAction(quit_act)

    def open_wizard(self):
        if self.wizard and self.wizard.isVisible():
            self.wizard.raise_()
            self.wizard.activateWindow()
            return
        self.wizard = PairingWizard()
        self.wizard.on_lang_changed = self._rebuild_menu
        self.wizard.device_paired.connect(self._on_device_paired)
        self.wizard.show()

    def _on_device_paired(self, hw_id, name):
        self._rebuild_menu()
        self.force_disconnect()
        QTimer.singleShot(400, self.toggle_mirror)

    def select_device(self, hw_id):
        data = mdns_qr.load_devices()
        data["active_id"] = hw_id
        mdns_qr.save_devices(data)
        self._rebuild_menu()
        self.force_disconnect()
        QTimer.singleShot(400, self.toggle_mirror)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_mirror()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.toggle_zoom()

    def _calc_geometry(self, pw, ph):
        # Пропорции сохраняем точно как у экрана — без чёрных полос.
        # Ограничиваем ДЛИННУЮ сторону (обычный 640, zoom 864).
        box = 864 if self.zoom_mode else 640
        if pw > ph:
            w = box
            h = (box * ph + pw // 2) // pw
        else:
            h = box
            w = (box * pw + ph // 2) // ph
        screen = self.app.primaryScreen().availableGeometry()
        x = screen.x() + screen.width() - w - 12
        y = screen.y() + screen.height() - h - 10
        self._log_border(f"calc_geom | zoom={self.zoom_mode} pw={pw} ph={ph} box={box} -> x={x} y={y} w={w} h={h}")
        return x, y, w, h

    def _find_window_id(self):
        if shutil.which("xdotool"):
            res = subprocess.run(["xdotool", "search", "--name", "^PhoneTrayMirror$"], capture_output=True, text=True)
            lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
            if lines:
                return lines[0]
        return ""

    def _apply_scrcpy_wm_state(self):
        if shutil.which("xdotool"):
            ids = subprocess.run(["xdotool", "search", "--class", "scrcpy"], capture_output=True, text=True).stdout.split()
            for w_id in ids:
                w_id = w_id.strip()
                if shutil.which("wmctrl"):
                    subprocess.run(["wmctrl", "-i", "-r", w_id, "-b", "add,skip_taskbar,skip_pager,above"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if shutil.which("xprop"):
                    subprocess.run(
                        ["xprop", "-id", w_id, "-f", "_NET_WM_STATE", "32a", "-set", "_NET_WM_STATE",
                         "_NET_WM_STATE_SKIP_TASKBAR,_NET_WM_STATE_SKIP_PAGER,_NET_WM_STATE_ABOVE"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                    )

    def _log_border(self, msg):
        if "--debug" not in __import__("sys").argv: return
        with open("/tmp/rgb-border-debug.log", "a") as lf:
            lf.write(f"{time.strftime('%H:%M:%S')} | {msg}\n")

    def _set_mirror_on_top(self, on_top: bool):
        if not self.window_visible or not self.mirror_widget.isVisible():
            return
        self.mirror_widget.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
        self.mirror_widget.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint, on_top)
        if self.last_tex:
            x, y, w, h = self._calc_geometry(*self.last_tex)
            self.mirror_widget.set_content_geometry(x, y, w, h)
        self.mirror_widget.show()
        if on_top:
            self.mirror_widget.raise_()
        else:
            self.mirror_widget.lower()

    def _on_menu_open(self):
        self._set_mirror_on_top(False)
        QTimer.singleShot(0, self._raise_menu)

    def _raise_menu(self):
        try:
            self.menu.raise_()
            self.menu.activateWindow()
        except Exception:
            pass

    def _on_menu_close(self):
        self._set_mirror_on_top(True)

    def _sync_overlay_visibility(self):
        self.mirror_widget.set_rgb_enabled(self.enable_rgb)
        if self.window_visible and self.frame_ready:
            self.mirror_widget.show()
            self.mirror_widget.raise_()
        else:
            self.mirror_widget.hide()

    def _on_stream_resolution(self, tw: int, th: int):
        import sys as _sys
        _sys.stderr.write(f"[main] _on_stream_resolution({tw},{th}) visible={self.window_visible}\n"); _sys.stderr.flush()
        self.last_tex = (tw, th)
        self.frame_ready = True
        x, y, w, h = self._calc_geometry(tw, th)
        self.mirror_widget.set_rgb_enabled(self.enable_rgb)
        self.mirror_widget.set_content_geometry(x, y, w, h)
        if self.window_visible:
            self.mirror_widget.show()
            self.mirror_widget.raise_()
            QTimer.singleShot(0, self.mirror_widget.update)

    def _on_restart_requested(self, reason: str):
        print(f"RESTART: {reason}", flush=True)
        self.force_disconnect(keep_window=True)
        QTimer.singleShot(300, self.toggle_mirror)

    def _on_stream_stopped(self, reason: str):
        print("STREAM STOPPED:", reason, flush=True)
        self.video_pipe = None
        self.window_visible = False
        self.frame_ready = False
        self.last_tex = None
        self.mirror_widget.hide()
        self._rebuild_menu()

    def toggle_zoom(self):
        self.zoom_mode = not self.zoom_mode
        self._rebuild_menu()
        data = mdns_qr.load_devices()
        dev = data.get("devices", {}).get(data.get("active_id", ""))
        if not dev and not self.last_tex:
            return
        pw, ph = self.last_tex if self.last_tex else (dev.get("pw", 1080), dev.get("ph", 1920))
        x, y, w, h = self._calc_geometry(pw, ph)
        self.mirror_widget.set_content_geometry(x, y, w, h)
        self._sync_overlay_visibility()

    def take_screenshot(self):
        active_id = mdns_qr.load_devices().get("active_id", "")
        if not active_id:
            return
        serial = self.current_serial if (self.video_pipe and self.video_pipe.isRunning()) else ""
        self._shot_worker = ScreenshotWorker(active_id, serial)
        self._shot_worker.finished_shot.connect(
            lambda ok, msg: self.tray.showMessage(
                t("shot_saved") if ok else t("shot_err"),
                msg,
                QSystemTrayIcon.MessageIcon.Information if ok else QSystemTrayIcon.MessageIcon.Warning,
                3500
            )
        )
        self._shot_worker.start()

    def _apply_stay_awake_state(self, enable: bool):
        if not self.current_serial:
            return
        try:
            if enable:
                res = subprocess.run(
                    ["adb", "-s", self.current_serial, "shell", "settings", "get", "system", "screen_off_timeout"],
                    capture_output=True, text=True, timeout=2
                )
                val = res.stdout.strip()
                if val.isdigit() and int(val) < 600000:
                    self._saved_screen_timeout = val
                subprocess.Popen(["adb", "-s", self.current_serial, "shell", "svc", "power", "stayon", "7"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.Popen(["adb", "-s", self.current_serial, "shell", "settings", "put", "system", "screen_off_timeout", "1800000"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.Popen(["adb", "-s", self.current_serial, "shell", "input", "keyevent", "224"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                restore_val = self._saved_screen_timeout or "30000"
                subprocess.Popen(["adb", "-s", self.current_serial, "shell", "settings", "put", "system", "screen_off_timeout", str(restore_val)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.Popen(["adb", "-s", self.current_serial, "shell", "svc", "power", "stayon", "false"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._saved_screen_timeout = None
        except Exception:
            pass

    def toggle_stay_awake(self):
        self.stay_awake = not self.stay_awake
        self._rebuild_menu()
        self._apply_stay_awake_state(self.stay_awake)
        self._sync_overlay_visibility()

    def toggle_rgb(self):
        self.enable_rgb = not self.enable_rgb
        self._rebuild_menu()
        self._sync_overlay_visibility()

    def toggle_mirror(self):
        now = time.monotonic()
        if now - self._last_toggle < 1.0:
            return
        self._last_toggle = now
        data = mdns_qr.load_devices()
        active_id = data.get("active_id", "")
        if not active_id or active_id not in data.get("devices", {}):
            self.open_wizard()
            return

        if self.video_pipe and self.video_pipe.isRunning():
            self.force_disconnect()
            return

        resolved = mdns_qr.resolve_endpoint(active_id)
        if not resolved:
            self.open_wizard()
            return

        serial, dev = resolved
        self.current_serial = serial
        try:
            subprocess.run(["adb", "connect", serial], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except Exception:
            pass
        subprocess.run(["adb", "-s", serial, "shell", "input", "keyevent", "224"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        x, y, w, h = self._calc_geometry(dev.get("pw", 1080), dev.get("ph", 1920))
        self.mirror_widget.set_rgb_enabled(self.enable_rgb)
        self.mirror_widget.set_content_geometry(x, y, w, h)

        self.frame_ready = False
        self.last_tex = None
        self.window_visible = True

        self.video_pipe = ScrcpyVideoPipe(serial, max_size=1600, max_fps=30, stay_awake=self.stay_awake)
        self.mirror_widget.set_video_pipe(self.video_pipe)
        self.video_pipe.resolution_changed.connect(self._on_stream_resolution)
        self.video_pipe.frame_ready.connect(self.mirror_widget.update_frame)
        self.video_pipe.stream_stopped.connect(self._on_stream_stopped)
        self.video_pipe.restart_requested.connect(self._on_restart_requested)
        self.video_pipe.start()

        if self.stay_awake:
            self._apply_stay_awake_state(True)
        self._rebuild_menu()

    def _monitor_tick(self):
        if not self.video_pipe:
            return
        if not self.video_pipe.isRunning():
            self._on_stream_stopped("stopped")
            return
        if self.window_visible and self.current_serial and not self.stay_awake:
            try:
                res = subprocess.run(
                    ["adb", "-s", self.current_serial, "shell", "dumpsys", "power"],
                    capture_output=True, text=True, timeout=2
                )
                if ("mWakefulness=Asleep" in res.stdout
                        or "mWakefulness=Dozing" in res.stdout
                        or "mHoldingDisplaySuspendBlocker=false" in res.stdout):
                    self.force_disconnect()
            except Exception:
                pass

    def force_disconnect(self, keep_window: bool = False):
        if not keep_window and self.current_serial and (self.stay_awake or self._saved_screen_timeout):
            self._apply_stay_awake_state(False)
        if self.video_pipe:
            try:
                self.video_pipe.stop()
                if not self.video_pipe.wait(3000):
                    self.video_pipe.terminate()
                    self.video_pipe.wait(1000)
            except Exception:
                pass
        self.video_pipe = None
        self.mirror_widget.set_video_pipe(None)
        self._last_toggle = 0.0
        if not keep_window:
            self.window_visible = False
            self.frame_ready = False
            self.last_tex = None
            self.mirror_widget.hide()
        self._rebuild_menu()

    def _quit(self):
        self.force_disconnect()
        self.app.quit()


if __name__ == "__main__":
    _lock_fp = open("/tmp/phone-tray-mirror-v2.lock", "w")
    try:
        fcntl.flock(_lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(0)

    app = QApplication(sys.argv)
    tray_app = PhoneTrayApp(app)
    sys.exit(app.exec())
