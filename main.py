#!/usr/bin/env python3
import fcntl
import os
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
import shutil
import subprocess
import re
import sys
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core import deps, mdns_qr
from ui.rgb_border import RgbBorderOverlay
from ui.wizard import PairingWizard

class PhoneTrayApp:
    def __init__(self, app):
        self.app = app
        self.app.setQuitOnLastWindowClosed(False)

        self.scrcpy_proc = None
        self.current_serial = ""
        self.window_visible = False
        self.frame_ready = False
        self.last_tex = None
        self.zoom_mode = False
        self.enable_rgb = True
        self.stay_awake = False
        self.awake_tick = 0
        self.base_height = 640
        self.win_geom = (2188, 744, 360, 640)

        self.rgb_overlay = RgbBorderOverlay()
        self.wizard = None

        self.tray = QSystemTrayIcon()
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.svg")
        icon = QIcon(icon_path) if os.path.exists(icon_path) else QIcon.fromTheme("smartphone")
        self.tray.setIcon(icon)
        self.tray.setToolTip("Phone Tray Mirror — Нажмите для подключения")
        self.tray.activated.connect(self._on_tray_activated)

        self.menu = QMenu()
        self.tray.setContextMenu(self.menu)
        self._rebuild_menu()
        self.tray.show()

        self.monitor_timer = QTimer()
        self.monitor_timer.timeout.connect(self._monitor_tick)
        self.monitor_timer.start(800)

        _, missing = deps.get_missing_packages()
        devs = mdns_qr.load_devices().get("devices", {})
        if missing or not devs:
            QTimer.singleShot(300, self.open_wizard)

    def _rebuild_menu(self):
        self.menu.clear()
        data = mdns_qr.load_devices()
        active_id = data.get("active_id", "")
        devices = data.get("devices", {})

        add_act = QAction("➕ Подключить смартфон (QR / USB)...", self.menu)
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
        zoom_act = QAction("🔍 Крупный масштаб 1:1 (для чтения)", self.menu)
        zoom_act.setCheckable(True)
        zoom_act.setChecked(self.zoom_mode)
        zoom_act.triggered.connect(self.toggle_zoom)
        self.menu.addAction(zoom_act)

        rgb_act = QAction("🌈 ARGB-подсветка рамки", self.menu)
        rgb_act.setCheckable(True)
        rgb_act.setChecked(self.enable_rgb)
        rgb_act.triggered.connect(self.toggle_rgb)
        self.menu.addAction(rgb_act)

        awake_act = QAction("☕ Не выключать экран", self.menu)
        awake_act.setCheckable(True)
        awake_act.setChecked(self.stay_awake)
        awake_act.triggered.connect(self.toggle_stay_awake)
        self.menu.addAction(awake_act)

        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
            disc_act = QAction("⏹ Полностью отключить смартфон", self.menu)
            disc_act.triggered.connect(self.force_disconnect)
            self.menu.addAction(disc_act)

        self.menu.addSeparator()
        quit_act = QAction("Выход", self.menu)
        quit_act.triggered.connect(self._quit)
        self.menu.addAction(quit_act)

    def open_wizard(self):
        if self.wizard and self.wizard.isVisible():
            self.wizard.raise_()
            self.wizard.activateWindow()
            return
        self.wizard = PairingWizard()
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
        h = int(round(self.base_height * 1.35)) if self.zoom_mode else self.base_height
        w = (h * pw + ph // 2) // ph
        screen = self.app.primaryScreen().availableGeometry()
        x = screen.x() + screen.width() - w - 12
        y = screen.y() + screen.height() - h - 10
        return x, y, w, h

    def _find_window_id(self):
        if shutil.which("xdotool"):
            res = subprocess.run(["xdotool", "search", "--name", "^PhoneTrayMirror$"], capture_output=True, text=True)
            lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
            if lines:
                return lines[0]
        return ""

    def toggle_zoom(self):
        self.zoom_mode = not self.zoom_mode
        self._rebuild_menu()
        data = mdns_qr.load_devices()
        dev = data.get("devices", {}).get(data.get("active_id", ""))
        if not dev:
            return
        pw, ph = self.last_tex if self.last_tex else (dev.get("pw", 1080), dev.get("ph", 1920))
        x, y, w, h = self._calc_geometry(pw, ph)
        self.win_geom = (x, y, w, h)
        self.rgb_overlay.sync_geometry(x, y, w, h)
        wid = self._find_window_id()
        if wid and shutil.which("xdotool"):
            subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["xdotool", "windowmove", wid, str(x), str(y)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def toggle_stay_awake(self):
        self.stay_awake = not self.stay_awake
        self._rebuild_menu()
        if self.current_serial:
            mode = "true" if self.stay_awake else "false"
            subprocess.run(["adb", "-s", self.current_serial, "shell", "svc", "power", "stayon", mode], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def toggle_rgb(self):
        self.enable_rgb = not self.enable_rgb
        self._rebuild_menu()
        if self.enable_rgb and self.window_visible and self.frame_ready:
            self.rgb_overlay.show()
        else:
            self.rgb_overlay.hide()

    def toggle_mirror(self):
        data = mdns_qr.load_devices()
        active_id = data.get("active_id", "")
        if not active_id or active_id not in data.get("devices", {}):
            self.open_wizard()
            return

        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
            wid = self._find_window_id()
            if self.window_visible:
                if wid:
                    subprocess.run(["xdotool", "windowunmap", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.window_visible = False
                self.rgb_overlay.hide()
            else:
                if self.current_serial:
                    subprocess.run(["adb", "-s", self.current_serial, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if wid:
                    subprocess.run(["xdotool", "windowmap", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    subprocess.run(["xdotool", "windowraise", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    subprocess.run(["xdotool", "windowactivate", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.window_visible = True
                if self.enable_rgb and self.frame_ready:
                    self.rgb_overlay.show()
            return

        resolved = mdns_qr.resolve_endpoint(active_id)
        if not resolved:
            self.open_wizard()
            return

        serial, dev = resolved
        self.current_serial = serial
        subprocess.run(["adb", "connect", serial], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["adb", "-s", serial, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        pw, ph = self.last_tex if self.last_tex else (dev.get("pw", 1080), dev.get("ph", 1920))
        x, y, w, h = self._calc_geometry(pw, ph)
        self.win_geom = (x, y, w, h)
        self.rgb_overlay.sync_geometry(x, y, w, h)

        self.frame_ready = False
        self.last_tex = None
        self.window_visible = True
        log_f = open("/tmp/phone-mirror-v2.log", "w")
        args = [
            "stdbuf", "-oL", "scrcpy",
            "-s", serial,
            "--window-title=PhoneTrayMirror",
            "--window-borderless",
            "--always-on-top",
            "--no-clipboard-autosync",
            "--no-audio",
            "--max-size=1600",
            "--max-fps=30",
            f"--window-x={x}",
            f"--window-y={y}",
            f"--window-width={w}",
            f"--window-height={h}",
        ]
        env = os.environ.copy()
        env["SDL_VIDEODRIVER"] = "x11"
        self.scrcpy_proc = subprocess.Popen(args, stdout=log_f, stderr=subprocess.STDOUT, env=env)
        QTimer.singleShot(800, lambda: subprocess.run(["adb", "-s", serial, "shell", "input", "keyevent", "224"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        self._rebuild_menu()

    def _monitor_tick(self):
        if not self.scrcpy_proc:
            return
        if self.scrcpy_proc.poll() is not None:
            self.scrcpy_proc = None
            self.window_visible = False
            self.frame_ready = False
            self.last_tex = None
            self.rgb_overlay.hide()
            self._rebuild_menu()
            return

        if os.path.exists("/tmp/phone-mirror-v2.log"):
            with open("/tmp/phone-mirror-v2.log") as f:
                matches = re.findall(r"INFO: Texture.*?:\s*(\d+)x(\d+)", f.read())
            if matches:
                tw, th = int(matches[-1][0]), int(matches[-1][1])
                if not self.frame_ready:
                    self.frame_ready = True
                    if self.window_visible and self.enable_rgb:
                        self.rgb_overlay.show()
                        QTimer.singleShot(150, self.rgb_overlay.raise_)
                if self.last_tex != (tw, th):
                    self.last_tex = (tw, th)
                    x, y, w, h = self._calc_geometry(tw, th)
                    self.win_geom = (x, y, w, h)
                    self.rgb_overlay.sync_geometry(x, y, w, h)
                    wid = self._find_window_id()
                    if wid and shutil.which("xdotool"):
                        subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        subprocess.run(["xdotool", "windowmove", wid, str(x), str(y)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if shutil.which("xdotool") and shutil.which("xprop"):
                        ids = subprocess.run(["xdotool", "search", "--class", "scrcpy"], capture_output=True, text=True).stdout.split()
                        for w_item in ids:
                            subprocess.run(["xprop", "-id", w_item.strip(), "-f", "_NET_WM_STATE", "32a", "-set", "_NET_WM_STATE", "_NET_WM_STATE_SKIP_TASKBAR,_NET_WM_STATE_SKIP_PAGER,_NET_WM_STATE_ABOVE"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if self.window_visible and self.enable_rgb:
                        self.rgb_overlay.show()
                        self.rgb_overlay.raise_()

        if self.window_visible and self.current_serial:
            if shutil.which("xdotool") and shutil.which("xprop"):
                for q in [["--class", "scrcpy"]]:
                    for w_id in subprocess.run(["xdotool", "search"] + q, capture_output=True, text=True).stdout.split():
                        subprocess.run(["xprop", "-id", w_id.strip(), "-f", "_NET_WM_STATE", "32a", "-set", "_NET_WM_STATE", "_NET_WM_STATE_SKIP_TASKBAR,_NET_WM_STATE_SKIP_PAGER,_NET_WM_STATE_ABOVE"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if self.stay_awake:
                self.awake_tick += 1
                if self.awake_tick % 12 == 1:
                    subprocess.run(["adb", "-s", self.current_serial, "shell", "input", "keyevent", "224", "259"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            wid = self._find_window_id()
            if shutil.which("xdotool") and shutil.which("xprop"):
                for q in [["--class", "scrcpy"]]:
                    for w_id in subprocess.run(["xdotool", "search"] + q, capture_output=True, text=True).stdout.split():
                        subprocess.run(["xprop", "-id", w_id.strip(), "-f", "_NET_WM_STATE", "32a", "-set", "_NET_WM_STATE", "_NET_WM_STATE_SKIP_TASKBAR,_NET_WM_STATE_SKIP_PAGER,_NET_WM_STATE_ABOVE"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            res = subprocess.run(
                ["adb", "-s", self.current_serial, "shell", "dumpsys", "power"],
                capture_output=True, text=True, timeout=2
            )
            if "mWakefulness=Asleep" in res.stdout or "mWakefulness=Dozing" in res.stdout or "mHoldingDisplaySuspendBlocker=false" in res.stdout:
                if wid:
                    subprocess.run(["xdotool", "windowunmap", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.window_visible = False
                self.rgb_overlay.hide()

    def force_disconnect(self):
        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
            self.scrcpy_proc.terminate()
        self.scrcpy_proc = None
        self.window_visible = False
        self.frame_ready = False
        self.last_tex = None
        self.rgb_overlay.hide()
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
