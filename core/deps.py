import os
import shutil
import subprocess

REQUIRED_BINS = {
    "adb": {"arch": "android-tools", "debian": "adb", "fedora": "android-tools", "suse": "android-tools"},
    "scrcpy": {"arch": "scrcpy", "debian": "scrcpy", "fedora": "scrcpy", "suse": "scrcpy"},
    "avahi-browse": {"arch": "avahi", "debian": "avahi-utils", "fedora": "avahi-tools", "suse": "avahi-utils"},
    "xdotool": {"arch": "xdotool", "debian": "xdotool", "fedora": "xdotool", "suse": "xdotool"},
    "xwininfo": {"arch": "xorg-xwininfo", "debian": "x11-utils", "fedora": "xwininfo", "suse": "xwininfo"},
}

# Пакеты, которые нужны всегда, даже если бинарник уже есть (например, сам демон avahi)
ALWAYS_INSTALL = {
    "arch": ["avahi"],
    "debian": ["avahi-daemon", "python3-pyqt6", "python3-qrcode", "python3-pil", "gnome-shell-extension-appindicator"],
    "fedora": ["avahi"],
    "suse": ["avahi"],
}

def detect_distro_family():
    if not os.path.exists("/etc/os-release"):
        return "unknown"
    with open("/etc/os-release") as f:
        data = f.read().lower()
    if "arch" in data or "manjaro" in data or "endeavouros" in data or "cachyos" in data:
        return "arch"
    if "debian" in data or "ubuntu" in data or "mint" in data or "pop" in data or "deepin" in data:
        return "debian"
    if "fedora" in data or "rhel" in data or "nobara" in data:
        return "fedora"
    if "suse" in data:
        return "suse"
    return "unknown"

def _avahi_daemon_active():
    try:
        res = subprocess.run(
            ["systemctl", "is-active", "avahi-daemon"],
            capture_output=True, text=True, timeout=2
        )
        return res.stdout.strip() == "active"
    except Exception:
        return False

def get_missing_packages():
    family = detect_distro_family()
    missing_pkgs = []
    for bin_name, pkg_map in REQUIRED_BINS.items():
        if shutil.which(bin_name) is None:
            pkg = pkg_map.get(family)
            if pkg and pkg not in missing_pkgs:
                missing_pkgs.append(pkg)
    need_avahi = not _avahi_daemon_active()
    return family, missing_pkgs, need_avahi

def _deps_install_cmd():
    """Возвращает bash-команду для pkexec, устанавливающую недостающие пакеты."""
    family, pkgs, need_avahi = get_missing_packages()
    if need_avahi:
        for p in ALWAYS_INSTALL.get(family, []):
            if p not in pkgs:
                pkgs.append(p)
    if not pkgs:
        return "true"
    if family == "arch":
        return f"pacman -Sy --noconfirm {' '.join(pkgs)} && systemctl enable --now avahi-daemon"
    if family == "debian":
        return f"apt-get update && apt-get install -y {' '.join(pkgs)} && (grep -q '^hosts:.*files' /etc/nsswitch.conf || sed -i 's/^hosts:.*/hosts:          files dns/' /etc/nsswitch.conf) && systemctl enable --now avahi-daemon"
    if family == "fedora":
        return f"dnf install -y {' '.join(pkgs)} && systemctl enable --now avahi-daemon"
    if family == "suse":
        return f"zypper install -y {' '.join(pkgs)} && systemctl enable --now avahi-daemon"
    return f"echo 'Установите вручную: {', '.join(pkgs)}'"
