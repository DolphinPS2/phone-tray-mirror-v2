from core.i18n import t, is_ru, set_lang_mode
import shutil, subprocess, time
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QPixmap, QIcon
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QTabWidget, QWidget, QMessageBox, QLineEdit, QHBoxLayout
)
from core import bootstrap, deps, mdns_qr

class BackgroundPairWorker(QThread):
    paired = pyqtSignal(str, str)

    def __init__(self, service_name, password):
        super().__init__()
        self.service_name = service_name
        self.password = password
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        while self._running:
            res = mdns_qr.provision_usb_devices()
            if not res and self._running:
                res = mdns_qr.try_pair_from_mdns(self.service_name, self.password)
            if res and self._running:
                self.paired.emit(res[0], res[1])
                return
            for _ in range(15):
                if not self._running:
                    return
                time.sleep(0.1)

class ManualCodeWorker(QThread):
    finished_pair = pyqtSignal(bool, str, str)

    def __init__(self, code):
        super().__init__()
        self.code = code

    def run(self):
        candidates = []
        if shutil.which("avahi-browse"):
            try:
                out = subprocess.check_output(["avahi-browse", "-t", "-r", "-p", "_adb-tls-pairing._tcp"], text=True, timeout=3)
                for line in out.splitlines():
                    if line.startswith("="):
                        parts = line.split(";")
                        if len(parts) >= 9 and "." in parts[7]:
                            candidates.append((parts[7], int(parts[8])))
            except Exception:
                pass
        neighbors = mdns_qr.get_lan_neighbors()
        for ip, port in mdns_qr.find_open_adb_ports(list(neighbors.keys()), include_5555=False):
            if (ip, port) not in candidates:
                candidates.append((ip, port))

        for ip, port in candidates:
            try:
                res = subprocess.run(["adb", "pair", f"{ip}:{port}", self.code], capture_output=True, text=True, timeout=6)
            except Exception:
                continue
            if res.returncode == 0 and "Successfully paired" in res.stdout:
                time.sleep(1.0)
                conn_ports = mdns_qr.find_open_adb_ports([ip], include_5555=True)
                for c_ip, c_port in conn_ports:
                    try:
                        c_res = subprocess.run(["adb", "connect", f"{c_ip}:{c_port}"], capture_output=True, text=True, timeout=5)
                    except Exception:
                        continue
                    if "connected" in c_res.stdout:
                        hw_id, name = mdns_qr.register_connected_device(f"{c_ip}:{c_port}", "")
                        self.finished_pair.emit(True, hw_id, name)
                        return
        self.finished_pair.emit(False, "", t("wiz_pair_fail"))

class PkexecWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, cmd):
        super().__init__()
        self.cmd = cmd

    def run(self):
        try:
            res = subprocess.run(self.cmd, capture_output=True, text=True, timeout=600)
            ok = res.returncode == 0
            msg = res.stdout.strip() if ok else (res.stderr.strip() or t("wiz_cancelled"))
            self.done.emit(ok, msg)
        except Exception as e:
            self.done.emit(False, str(e))


class PairingWizard(QDialog):
    device_paired = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("wiz_title"))
        icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icon.svg")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.setFixedSize(470, 540)
        self.service_name = ""
        self.password = ""
        self.bg_worker = None
        self.code_worker = None

        layout = QVBoxLayout(self)

        self.deps_banner = QPushButton(t("wiz_deps_btn"))
        self.deps_banner.setStyleSheet("background:#d9534f; color:white; font-weight:bold; padding:8px; border-radius:6px;")
        self.deps_banner.clicked.connect(self._install_deps)
        layout.addWidget(self.deps_banner)

        self.fw_banner = QPushButton("🛡 Разрешить mDNS в файрволе (нужно для подключения по QR-коду)")
        self.fw_banner.setStyleSheet("background:#f0ad4e; color:black; font-weight:bold; padding:8px; border-radius:6px;")
        self.fw_banner.clicked.connect(self._allow_mdns_firewall)
        layout.addWidget(self.fw_banner)
        self.snap_banner = QLabel()
        self.snap_banner.setWordWrap(True)
        self.snap_banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.snap_banner.setStyleSheet("background:#f0ad4e; color:black; font-weight:bold; padding:8px; border-radius:6px;")
        layout.addWidget(self.snap_banner)
        self._refresh_banners()


        self.tabs = QTabWidget()
        self._tabs = self.tabs
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs)

        # Вкладка 1: QR-код
        qr_tab = QWidget()
        qr_lay = QVBoxLayout(qr_tab)
        qr_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_lay.addWidget(self.qr_label)
        self.qr_hint = QLabel(
            t("wiz_qr_hint")
        )
        self.qr_hint.setWordWrap(True)
        qr_lay.addWidget(self.qr_hint)
        self.refresh_btn = QPushButton(t("wiz_qr_refresh"))
        self.refresh_btn.clicked.connect(self._restart_qr_worker)
        qr_lay.addWidget(self.refresh_btn)
        self.tabs.addTab(qr_tab, t("wiz_tab_qr"))

        # Вкладка 2: По 6-значному коду
        code_tab = QWidget()
        code_lay = QVBoxLayout(code_tab)
        code_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_hint = QLabel(
            t("wiz_code_hint")
        )
        self.code_hint.setWordWrap(True)
        code_lay.addWidget(self.code_hint)

        row = QHBoxLayout()
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText("482910")
        self.code_input.setMaxLength(6)
        self.code_input.setStyleSheet("font-size: 20px; padding: 6px; letter-spacing: 4px;")
        self.pair_btn = QPushButton(t("wiz_pair_btn"))
        self.pair_btn.setStyleSheet("font-size: 15px; padding: 8px 16px; font-weight: bold;")
        self.pair_btn.clicked.connect(self._pair_by_6_digits)
        row.addWidget(self.code_input)
        row.addWidget(self.pair_btn)
        code_lay.addLayout(row)
        self.tabs.addTab(code_tab, t("wiz_tab_code"))

        # Вкладка 3: USB
        usb_tab = QWidget()
        usb_lay = QVBoxLayout(usb_tab)
        usb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.usb_hint = QLabel(
            t("wiz_usb_hint")
        )
        self.usb_hint.setWordWrap(True)
        usb_lay.addWidget(self.usb_hint)
        self.tabs.addTab(usb_tab, t("wiz_tab_usb"))

        self.status_lbl = QLabel(t("wiz_status_wait"))
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("color: #2ecc71; font-weight: bold; padding: 8px;")
        bottom_bar = QHBoxLayout()
        bottom_bar.addWidget(self.status_lbl, 1)
        self.lang_btn = QPushButton(t("wiz_lang_btn"))
        self.lang_btn.setFixedWidth(96)
        self.lang_btn.clicked.connect(self._toggle_wizard_lang)
        bottom_bar.addWidget(self.lang_btn)
        layout.addLayout(bottom_bar)

        self._restart_qr_worker()

    def _on_tab_changed(self, index):
        if index == 2:
            self.deps_banner.setVisible(False)
            self.fw_banner.setVisible(False)
            self.snap_banner.setVisible(False)
            self._restart_qr_worker()
        else:
            self._refresh_banners()

    def _is_mdns_blocked_by_firewalld(self):
        return False

    def _refresh_banners(self):
        if os.environ.get("SNAP"):
            self.deps_banner.setVisible(False); self.fw_banner.setVisible(False)
            plugs = bootstrap.get_missing_snap_plugs()
            self.snap_banner.setText(t("wiz_snap_plugs").format(plugs=" && sudo snap connect phone-tray-mirror:".join(plugs)))
            self.snap_banner.setVisible(bool(plugs)); return
        self.snap_banner.setVisible(False)
        _, missing, _ = deps.get_missing_packages()
        self.deps_banner.setVisible(len(missing) > 0)
        self.fw_banner.setVisible(self._is_mdns_blocked_by_firewalld())

    def _install_deps(self):
        self.deps_banner.setEnabled(False)
        self.deps_banner.setText(t("wiz_deps_wait"))
        self._pkexec_worker = PkexecWorker(
            ["pkexec", "bash", "-c", deps._deps_install_cmd()]
        )
        self._pkexec_worker.done.connect(self._on_deps_installed)
        self._pkexec_worker.start()

    def _on_deps_installed(self, ok, msg):
        self.deps_banner.setEnabled(True)
        self.deps_banner.setText(t("wiz_deps_btn"))
        self.snap_banner = QLabel()
        self.snap_banner.setWordWrap(True)
        self.snap_banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.snap_banner.setStyleSheet("background:#f0ad4e; color:black; font-weight:bold; padding:8px; border-radius:6px;")
        layout.addWidget(self.snap_banner)
        self._refresh_banners()
        if ok:
            self.status_lbl.setText(t("wiz_deps_ok"))
        else:
            QMessageBox.warning(self, t("wiz_deps_err"), msg)

    def _allow_mdns_firewall(self):
        self.fw_banner.setEnabled(False)
        self.fw_banner.setText("⏳ Открываю порт mDNS...")
        self._pkexec_worker = PkexecWorker(
            ["pkexec", "bash", "-c", "firewall-cmd --add-service=mdns --permanent && firewall-cmd --reload"]
        )
        self._pkexec_worker.done.connect(self._on_firewall_done)
        self._pkexec_worker.start()

    def _on_firewall_done(self, ok, msg):
        self.fw_banner.setEnabled(True)
        self.fw_banner.setText("🛡 Разрешить mDNS в файрволе (нужно для подключения по QR-коду)")
        self.snap_banner = QLabel()
        self.snap_banner.setWordWrap(True)
        self.snap_banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.snap_banner.setStyleSheet("background:#f0ad4e; color:black; font-weight:bold; padding:8px; border-radius:6px;")
        layout.addWidget(self.snap_banner)
        self._refresh_banners()
        if ok:
            self.status_lbl.setText("✅ Порт mDNS открыт! Теперь QR-код сработает мгновенно.")
        else:
            QMessageBox.warning(self, "Ошибка файрвола", msg)

    def _restart_qr_worker(self):
        if self.bg_worker:
            self.bg_worker.stop()
            self.bg_worker.wait(2000)
        self.service_name, self.password, qr_path = mdns_qr.generate_pairing_session()
        pix = QPixmap(qr_path).scaled(220, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.qr_label.setPixmap(pix)
        self.bg_worker = BackgroundPairWorker(self.service_name, self.password)
        self.bg_worker.paired.connect(self._finish_pairing)
        self.bg_worker.start()

    def _pair_by_6_digits(self):
        code = self.code_input.text().strip()
        if len(code) != 6 or not code.isdigit():
            self.status_lbl.setText(t("wiz_bad_code"))
            return
        self.pair_btn.setEnabled(False)
        self.status_lbl.setText(t("wiz_searching"))
        self.code_worker = ManualCodeWorker(code)
        self.code_worker.finished_pair.connect(self._on_manual_done)
        self.code_worker.start()

    def _on_manual_done(self, ok, hw_id, info):
        self.pair_btn.setEnabled(True)
        if ok:
            self._finish_pairing(hw_id, info)
        else:
            self.status_lbl.setText(info)

    def _finish_pairing(self, hw_id, name):
        if self.bg_worker:
            self.bg_worker.stop()
        self.status_lbl.setText(f"✅ Готово! Подключён {name} (кабель можно отключить)")
        self.device_paired.emit(hw_id, name)
        QTimer.singleShot(1000, self.accept)

    def closeEvent(self, event):
        if self.bg_worker:
            self.bg_worker.stop()
            self.bg_worker.wait(2000)
        super().closeEvent(event)

    def _toggle_wizard_lang(self):
        set_lang_mode("en" if is_ru() else "ru")
        self.setWindowTitle(t("wiz_title"))
        self.deps_banner.setText(t("wiz_deps_btn"))
        self.tabs.setTabText(0, t("wiz_tab_qr"))
        self.tabs.setTabText(1, t("wiz_tab_code"))
        self.tabs.setTabText(2, t("wiz_tab_usb"))
        self.qr_hint.setText(t("wiz_qr_hint"))
        self.refresh_btn.setText(t("wiz_qr_refresh"))
        self.code_hint.setText(t("wiz_code_hint"))
        self.pair_btn.setText(t("wiz_pair_btn"))
        self.usb_hint.setText(t("wiz_usb_hint"))
        self.status_lbl.setText(t("wiz_status_wait"))
        self.lang_btn.setText(t("wiz_lang_btn"))
        if hasattr(self, "on_lang_changed") and callable(self.on_lang_changed):
            self.on_lang_changed()
