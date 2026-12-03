import os
import shutil
import subprocess

REQUIRED_BINS = {
    "adb": {"arch": "android-tools", "debian": "adb", "fedora": "android-tools", "suse": "android-tools"},
    "scrcpy": {"arch": "scrcpy", "debian": "scrcpy", "fedora": "scrcpy", "suse": "scrcpy"},
    "avahi-browse": {"arch": "avahi", "debian": "avahi-utils", "fedora": "avahi-tools", "suse": "avahi-utils"},
}

def detect_distro_family():
    if not os.path.exists("/etc/os-release"):
        return "unknown"
    with open("/etc/os-release") as f:
        data = f.read().lower()
    if "arch" in data or "manjaro" in data or "endeavouros" in data or "cachyos" in data:
        return "arch"
    if "debian" in data or "ubuntu" in data or "mint" in data or "pop" in data:
        return "debian"
    if "fedora" in data or "rhel" in data or "nobara" in data:
        return "fedora"
    if "suse" in data:
        return "suse"
    return "unknown"

def get_missing_packages():
    family = detect_distro_family()
    missing_pkgs = []
    for bin_name, pkg_map in REQUIRED_BINS.items():
        if shutil.which(bin_name) is None:
            pkg = pkg_map.get(family)
            if pkg and pkg not in missing_pkgs:
                missing_pkgs.append(pkg)
    return family, missing_pkgs

def install_missing_with_pkexec():
    family, pkgs = get_missing_packages()
    if not pkgs:
        return True, "Все системные компоненты установлены."
    if family == "arch":
        cmd = ["pkexec", "bash", "-c", f"pacman -Sy --noconfirm {' '.join(pkgs)} && systemctl enable --now avahi-daemon"]
    elif family == "debian":
        cmd = ["pkexec", "bash", "-c", f"apt-get update && apt-get install -y {' '.join(pkgs)} && systemctl enable --now avahi-daemon"]
    elif family == "fedora":
        cmd = ["pkexec", "bash", "-c", f"dnf install -y {' '.join(pkgs)} && systemctl enable --now avahi-daemon"]
    elif family == "suse":
        cmd = ["pkexec", "bash", "-c", f"zypper install -y {' '.join(pkgs)} && systemctl enable --now avahi-daemon"]
    else:
        return False, f"Установите вручную: {', '.join(pkgs)}"

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        return True, "Зависимости успешно установлены!"
    return False, res.stderr.strip() or "Установка отменена пользователем."
