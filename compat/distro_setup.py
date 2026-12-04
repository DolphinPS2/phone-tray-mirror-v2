#!/usr/bin/env python3
import os
import shutil
import subprocess

PKG_MAP = {
    "debian": [
        "python3-pyqt6", "python3-qrcode", "python3-pil",
        "scrcpy", "adb", "avahi-utils", "avahi-daemon",
        "xdotool", "wmctrl", "x11-utils"
    ],
    "arch": [
        "python-pyqt6", "python-qrcode", "python-pillow",
        "scrcpy", "android-tools", "avahi",
        "xdotool", "wmctrl", "xorg-xwininfo", "xorg-xprop"
    ],
    "fedora": [
        "python3-pyqt6", "python3-qrcode", "python3-pillow",
        "scrcpy", "android-tools", "avahi", "avahi-tools",
        "xdotool", "wmctrl", "xwininfo", "xprop"
    ],
    "suse": [
        "python3-qt6", "python3-qrcode", "python3-Pillow",
        "scrcpy", "android-tools", "avahi", "avahi-utils",
        "xdotool", "wmctrl", "xwininfo", "xprop"
    ],
}


def detect_family():
    info = {}
    if os.path.exists("/etc/os-release"):
        with open("/etc/os-release", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    info[k] = v.strip('"').lower()

    tokens = f"{info.get('ID', '')} {info.get('ID_LIKE', '')} {info.get('NAME', '')}"
    if any(x in tokens for x in ("debian", "ubuntu", "deepin", "mint", "pop", "astra", "kali", "elementary")):
        return "debian"
    if any(x in tokens for x in ("arch", "manjaro", "endeavouros", "cachyos", "garuda")):
        return "arch"
    if any(x in tokens for x in ("fedora", "rhel", "centos", "rocky", "alma", "nobara")):
        return "fedora"
    if any(x in tokens for x in ("suse", "opensuse")):
        return "suse"

    if shutil.which("apt-get"):
        return "debian"
    if shutil.which("pacman"):
        return "arch"
    if shutil.which("dnf"):
        return "fedora"
    if shutil.which("zypper"):
        return "suse"
    return "unknown"


def get_install_command(family=None):
    fam = family or detect_family()
    pkgs = " ".join(PKG_MAP.get(fam, []))
    if fam == "debian":
        return f"apt-get update && apt-get install -y {pkgs} && systemctl enable --now avahi-daemon"
    if fam == "arch":
        return f"pacman -Sy --noconfirm --needed {pkgs} && systemctl enable --now avahi-daemon"
    if fam == "fedora":
        return f"dnf install -y {pkgs} && systemctl enable --now avahi-daemon"
    if fam == "suse":
        return f"zypper install -y {pkgs} && systemctl enable --now avahi-daemon"
    return ""


if __name__ == "__main__":
    fam = detect_family()
    print(f"Detected family: {fam}")
    print(f"Install command: {get_install_command(fam)}")
