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


def _bootstrap_modern_adb():
    user_bin = os.path.expanduser("~/.local/share/phone-tray-mirror/scrcpy-bin")
    os.makedirs(user_bin, exist_ok=True)
    os.environ["PATH"] = f"{user_bin}:{os.environ.get('PATH', '')}"

    def _ver(bin_path):
        try:
            out = subprocess.check_output([bin_path, "version"], text=True, timeout=2)
            m = re.search(r"Version\s+(\d+)\.", out)
            return int(m.group(1)) if m else 0
        except Exception:
            return 0

    local_adb = os.path.join(user_bin, "adb")
    if os.path.exists(local_adb) and _ver(local_adb) >= 31:
        return
    sys_adb = shutil.which("adb")
    if sys_adb and _ver(sys_adb) >= 31:
        return

    zip_path = "/tmp/pt-modern.zip"
    try:
        urllib.request.urlretrieve("https://dl.google.com/android/repository/platform-tools-latest-linux.zip", zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in ("platform-tools/adb", "platform-tools/lib64/libc++.so"):
                if member in zf.namelist():
                    dst = os.path.join(user_bin, os.path.basename(member))
                    with zf.open(member) as s, open(dst, "wb") as d:
                        d.write(s.read())
                    os.chmod(dst, 0o755)
        subprocess.run(["pkill", "-9", "adb"], stderr=subprocess.DEVNULL)
    except Exception:
        pass
    finally:
        if os.path.exists(zip_path):
            os.remove(zip_path)


_bootstrap_modern_adb()

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core import deps, mdns_qr
from ui.rgb_border import RgbBorderOverlay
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

        self.scrcpy_proc = None
        self._last_toggle = 0.0
        self.current_serial = ""
        self.window_visible = False
        self.frame_ready = False
        self.last_tex = None
        self.zoom_mode = False
        self.enable_rgb = True
        self.stay_awake = False
        self.awake_tick = 0
        self.base_height = 640

        self.rgb_overlay = RgbBorderOverlay()
        self.wizard = None

        self.tray = QSystemTrayIcon()
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.svg")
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

        self.border_timer = QTimer()
        self.border_timer.timeout.connect(self._border_tick)
        self.border_timer.start(50)

        _, missing, _ = deps.get_missing_packages()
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

        if active_id and active_id in devices:
            shot_act = QAction("📸 Сделать скриншот телефона", self.menu)
            shot_act.triggered.connect(self.take_screenshot)
            self.menu.addAction(shot_act)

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

    def _on_menu_open(self):
        # Рамку не скрываем — она остаётся всегда. Меню пытаемся поднять сверху.
        QTimer.singleShot(0, self._raise_menu)

    def _raise_menu(self):
        try:
            self.menu.raise_()
            self.menu.activateWindow()
        except Exception:
            pass
        self._log_border("menu_open | menu raised, overlay kept visible")

    def _on_menu_close(self):
        self._sync_overlay_visibility()
        self._log_border("menu_close | overlay synced")

    def _sync_overlay_visibility(self):
        if self.window_visible and self.enable_rgb and self.frame_ready:
            self.rgb_overlay.show()
            self.rgb_overlay.raise_()
            self._log_border(f"sync_show | geom={self.rgb_overlay.geometry().getRect()}")
        else:
            self.rgb_overlay.hide()
            self._log_border("sync_hide")

    def _current_texture(self):
        try:
            with open(os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-mirror-v2.log") as f:
                matches = re.findall(r"INFO: Texture.*?:\s*(\d+)x(\d+)", f.read())
            if matches:
                return int(matches[-1][0]), int(matches[-1][1])
        except Exception:
            pass
        return None

    def toggle_zoom(self):
        self.zoom_mode = not self.zoom_mode
        self._rebuild_menu()
        tex = self._current_texture()
        self._log_border(f"toggle_zoom | zoom_mode={self.zoom_mode} tex_from_log={tex} last_tex_before={self.last_tex}")
        if tex:
            self.last_tex = tex
        data = mdns_qr.load_devices()
        dev = data.get("devices", {}).get(data.get("active_id", ""))
        if not dev and not self.last_tex:
            self._log_border("toggle_zoom | abort: no dev, no last_tex")
            return
        pw, ph = self.last_tex if self.last_tex else (dev.get("pw", 1080), dev.get("ph", 1920))
        x, y, w, h = self._calc_geometry(pw, ph)
        self.rgb_overlay.sync_geometry(x, y, w, h)
        wid = self._find_window_id()
        self._log_border(f"toggle_zoom | wid={wid} target=({x},{y},{w},{h})")
        if wid and shutil.which("xdotool"):
            subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["xdotool", "windowmove", wid, str(x), str(y)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._sync_overlay_visibility()

    def take_screenshot(self):
        data = mdns_qr.load_devices()
        active_id = data.get("active_id", "")
        if not active_id or active_id not in data.get("devices", {}):
            return

        def _worker():
            serial = self.current_serial
            if not (self.scrcpy_proc and self.scrcpy_proc.poll() is None and serial):
                resolved = mdns_qr.resolve_endpoint(active_id)
                if not resolved:
                    self.tray.showMessage("Phone Tray Mirror", "Не удалось подключиться к смартфону для скриншота", QSystemTrayIcon.MessageIcon.Warning, 3000)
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
                    self.tray.showMessage("Скриншот сохранён", out_path, QSystemTrayIcon.MessageIcon.Information, 3500)
                else:
                    self.tray.showMessage("Ошибка скриншота", "Смартфон вернул некорректные данные", QSystemTrayIcon.MessageIcon.Warning, 3000)
            except Exception as e:
                self.tray.showMessage("Ошибка скриншота", str(e), QSystemTrayIcon.MessageIcon.Warning, 3000)

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_stay_awake(self):
        self.stay_awake = not self.stay_awake
        self._rebuild_menu()
        self._sync_overlay_visibility()
        QTimer.singleShot(150, self._sync_overlay_visibility)

    def toggle_rgb(self):
        self.enable_rgb = not self.enable_rgb
        self._rebuild_menu()
        self._sync_overlay_visibility()

    def toggle_mirror(self):
        now = time.monotonic()
        if now - self._last_toggle < 1.2:
            return
        self._last_toggle = now
        data = mdns_qr.load_devices()
        active_id = data.get("active_id", "")
        if not active_id or active_id not in data.get("devices", {}):
            self.open_wizard()
            return

        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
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
        self.rgb_overlay.sync_geometry(x, y, w, h)

        self.frame_ready = False
        self.last_tex = None
        self.window_visible = True
        log_f = open(os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-mirror-v2.log", "w")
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

    def _scrcpy_geometry(self):
        wid = self._find_window_id()
        if not wid or not shutil.which("xwininfo"):
            return None
        try:
            res = subprocess.run(
                ["xwininfo", "-id", wid],
                capture_output=True, text=True, timeout=1
            )
            out = res.stdout
            def grab(key):
                m = re.search(rf"{key}:\s*(-?\d+)", out)
                return int(m.group(1)) if m else None
            x = grab("Absolute upper-left X")
            y = grab("Absolute upper-left Y")
            w = grab("Width")
            h = grab("Height")
            if None in (x, y, w, h):
                return None
            return x, y, w, h
        except Exception:
            return None

    def _sync_border_to_scrcpy(self):
        geom = self._scrcpy_geometry()
        if not geom:
            return
        x, y, w, h = geom

        screen = self.app.primaryScreen().availableGeometry()
        dx = screen.x() + screen.width() - w - 12
        dy = screen.y() + screen.height() - h - 10

        # Если окно не в углу, двигаем его АТОМАРНО через wmctrl
        if (x, y) != (dx, dy):
            wid = self._find_window_id()
            if wid and shutil.which("wmctrl"):
                try:
                    wid_hex = "0x{:08x}".format(int(wid))
                    subprocess.run(
                        ["wmctrl", "-i", "-r", wid_hex, "-e", f"0,{dx},{dy},{w},{h}"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1
                    )
                except Exception:
                    pass
            x, y = dx, dy

        target = (x - self.rgb_overlay.border_size,
                  y - self.rgb_overlay.border_size,
                  w + self.rgb_overlay.border_size * 2,
                  h + self.rgb_overlay.border_size * 2)
        if self.rgb_overlay.geometry().getRect() != target:
            self.rgb_overlay.setGeometry(*target)


    def _border_tick(self):
        if self.window_visible and self.frame_ready:
            self._sync_border_to_scrcpy()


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

        if os.path.exists(os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-mirror-v2.log"):
            with open(os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-mirror-v2.log") as f:
                matches = re.findall(r"INFO: Texture.*?:\s*(\d+)x(\d+)", f.read())
            if matches:
                tw, th = int(matches[-1][0]), int(matches[-1][1])
                if self.last_tex != (tw, th):
                    old_pw, old_ph = self.last_tex if self.last_tex else (tw, th)
                    orientation_changed = (old_pw > old_ph) != (tw > th)
                    self._log_border(f"tex_changed | {self.last_tex} -> ({tw},{th}) orient_flip={orientation_changed}")
                    self.last_tex = (tw, th)
                    if orientation_changed and self.window_visible:
                        x, y, w, h = self._calc_geometry(tw, th)
                        self.rgb_overlay.sync_geometry(x, y, w, h)
                        wid = self._find_window_id()
                        if wid and shutil.which("xdotool"):
                            subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                            subprocess.run(["xdotool", "windowmove", wid, str(x), str(y)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if not self.frame_ready:
                    self.frame_ready = True
                    x, y, w, h = self._calc_geometry(tw, th)
                    self.rgb_overlay.sync_geometry(x, y, w, h)
                    wid = self._find_window_id()
                    if wid and shutil.which("xdotool"):
                        subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        subprocess.run(["xdotool", "windowmove", wid, str(x), str(y)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self._log_border(f"first_frame | tex={tw}x{th} -> {w}x{h}")
                    self._apply_scrcpy_wm_state()
                    self._sync_border_to_scrcpy()
                    self._sync_overlay_visibility()

        if self.window_visible and self.current_serial:
            if self.stay_awake:
                self.awake_tick = (self.awake_tick + 1) % 12
                if self.awake_tick == 0:
                    try:
                        subprocess.run(
                            ["adb", "-s", self.current_serial, "shell", "input", "keyevent", "224", "259"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2
                        )
                    except Exception:
                        pass
            else:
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

    def force_disconnect(self):
        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
            self.scrcpy_proc.terminate()
            try:
                self.scrcpy_proc.wait(timeout=2)
            except Exception:
                self.scrcpy_proc.kill()
                try:
                    self.scrcpy_proc.wait(timeout=1)
                except Exception:
                    pass
        self.scrcpy_proc = None
        self._last_toggle = 0.0
        self.frame_ready = False
        self.last_tex = None
        self.rgb_overlay.hide()
        self._rebuild_menu()

    def _quit(self):
        self.force_disconnect()
        self.app.quit()


if __name__ == "__main__":
    _lock_fp = open(os.environ.get("XDG_RUNTIME_DIR", "/tmp") + "/phone-tray-mirror-v2.lock", "w")
    try:
        fcntl.flock(_lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(0)
    app = QApplication(sys.argv)
    tray_app = PhoneTrayApp(app)
    sys.exit(app.exec())
