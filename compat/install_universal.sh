#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_SRC="$(cd "$SCRIPT_DIR/.." && pwd)"
INSTALL_DIR="$HOME/.local/share/phone-tray-mirror"
BIN_DIR="$HOME/.local/bin"
APP_MENU_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
GH="github.com"

fetch_url() {
    local url="$1"
    local out="$2"
    curl -fSL "$url" -o "$out" 2>/dev/null || curl --noproxy '*' -fSL "$url" -o "$out"
}

echo "🔍 Проверка дистрибутива и установка системных пакетов..."

install_system_deps() {
    local cmd=""
    if command -v pacman >/dev/null 2>&1; then
        cmd="pacman -Sy --noconfirm --needed python python-pyqt6 python-qrcode python-pillow scrcpy android-tools avahi xdotool wmctrl xorg-xprop xorg-xwininfo && systemctl enable --now avahi-daemon"
    elif command -v apt-get >/dev/null 2>&1; then
        cmd="apt-get update; for p in python3 python3-pyqt6 python3-qrcode python3-pil scrcpy adb avahi-utils avahi-daemon xdotool wmctrl x11-utils libxcb-cursor0 libgl1 curl tar xz-utils; do apt-get install -y \$p || true; done; systemctl enable --now avahi-daemon || true"
    elif command -v dnf >/dev/null 2>&1; then
        cmd="dnf install -y python3 python3-pyqt6 python3-qrcode python3-pillow scrcpy android-tools avahi avahi-tools xdotool wmctrl xprop xwininfo && systemctl enable --now avahi-daemon"
    elif command -v zypper >/dev/null 2>&1; then
        cmd="zypper install -y python3 python3-qt6 python3-qrcode python3-Pillow scrcpy android-tools avahi avahi-utils xdotool wmctrl xprop xwininfo && systemctl enable --now avahi-daemon"
    else
        return 0
    fi

    if [ "$(id -u)" -eq 0 ]; then
        bash -c "$cmd"
    elif command -v pkexec >/dev/null 2>&1 && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
        pkexec bash -c "$cmd" || sudo bash -c "$cmd" || true
    else
        sudo bash -c "$cmd" || true
    fi
}

install_system_deps

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APP_MENU_DIR" "$ICON_DIR"

if [ "$APP_SRC" != "$INSTALL_DIR" ]; then
    cp -r "$APP_SRC/main.py" "$APP_SRC/core" "$APP_SRC/ui" "$APP_SRC/assets" "$APP_SRC/compat" "$INSTALL_DIR/"
fi

PY_EXEC="python3"
if [ -x "$INSTALL_DIR/venv/bin/python" ]; then
    PY_EXEC="$INSTALL_DIR/venv/bin/python"
fi

if ! "$PY_EXEC" -c "import PyQt6, qrcode, PIL" >/dev/null 2>&1; then
    echo "📦 Разворачиваю автономное Python-окружение (PyQt6, qrcode, pillow)..."
    mkdir -p "$INSTALL_DIR/tools"
    if ! command -v uv >/dev/null 2>&1 && [ ! -x "$INSTALL_DIR/tools/uv" ]; then
        ARCH_NAME="$(uname -m)"
        UV_PATH="astral-sh/uv/releases/latest/download/uv-${ARCH_NAME}-unknown-linux-gnu.tar.gz"
        fetch_url "https://${GH}/${UV_PATH}" /tmp/uv.tar.gz
        tar -xzf /tmp/uv.tar.gz -C /tmp
        mv /tmp/uv-*/uv "$INSTALL_DIR/tools/uv"
        chmod +x "$INSTALL_DIR/tools/uv"
        rm -rf /tmp/uv.tar.gz /tmp/uv-*
    fi
    UV_BIN="$(command -v uv || echo "$INSTALL_DIR/tools/uv")"
    if ! "$UV_BIN" venv "$INSTALL_DIR/venv" --python 3.12 >/dev/null 2>&1; then
        NO_PROXY="*" no_proxy="*" "$UV_BIN" venv "$INSTALL_DIR/venv" --python 3.12 >/dev/null 2>&1 || NO_PROXY="*" no_proxy="*" "$UV_BIN" venv "$INSTALL_DIR/venv"
    fi
    if ! "$UV_BIN" pip install --python "$INSTALL_DIR/venv/bin/python" PyQt6 qrcode pillow; then
        NO_PROXY="*" no_proxy="*" "$UV_BIN" pip install --python "$INSTALL_DIR/venv/bin/python" PyQt6 qrcode pillow
    fi
    PY_EXEC="$INSTALL_DIR/venv/bin/python"
fi

if ! command -v scrcpy >/dev/null 2>&1 || ! command -v adb >/dev/null 2>&1; then
    if [ ! -x "$INSTALL_DIR/scrcpy-bin/scrcpy" ]; then
        echo "📱 Скачиваю портативный scrcpy + adb..."
        SCRCPY_VER="v3.1"
        SC_PATH="Genymobile/scrcpy/releases/download/${SCRCPY_VER}/scrcpy-linux-x86_64-${SCRCPY_VER}.tar.gz"
        fetch_url "https://${GH}/${SC_PATH}" /tmp/scrcpy.tar.gz
        mkdir -p "$INSTALL_DIR/scrcpy-bin"
        tar -xzf /tmp/scrcpy.tar.gz --strip-components=1 -C "$INSTALL_DIR/scrcpy-bin"
        rm -f /tmp/scrcpy.tar.gz
    fi
fi

cat > "$BIN_DIR/phone-tray-mirror" << 'LAUNCH'
#!/usr/bin/env bash
INSTALL_DIR="$HOME/.local/share/phone-tray-mirror"
[ -d "$INSTALL_DIR/scrcpy-bin" ] && export PATH="$INSTALL_DIR/scrcpy-bin:$PATH"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-x11}"
PY_EXEC="python3"
[ -x "$INSTALL_DIR/venv/bin/python" ] && PY_EXEC="$INSTALL_DIR/venv/bin/python"
exec "$PY_EXEC" "$INSTALL_DIR/main.py" "$@"
LAUNCH
chmod +x "$BIN_DIR/phone-tray-mirror"

cp "$INSTALL_DIR/assets/icon.svg" "$ICON_DIR/phone-tray-mirror.svg"

cat > "$APP_MENU_DIR/phone-tray-mirror.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=$BIN_DIR/phone-tray-mirror
Icon=phone-tray-mirror
Terminal=false
Categories=Utility;Network;
StartupNotify=false
DESK

if [ -d "$HOME/Desktop" ] && [ ! -L "$HOME/Desktop" ] && [ ! -e "$HOME/Desktop/phone-tray-mirror.desktop" ]; then
    cp "$APP_MENU_DIR/phone-tray-mirror.desktop" "$HOME/Desktop/" 2>/dev/null || true
    chmod +x "$HOME/Desktop/phone-tray-mirror.desktop" 2>/dev/null || true
fi

echo "✅ Установка завершена! Запускаю Phone Tray Mirror..."
nohup "$BIN_DIR/phone-tray-mirror" >/tmp/phone-tray-mirror.log 2>&1 &
