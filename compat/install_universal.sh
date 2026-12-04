#!/usr/bin/env bash
set -e

COMPAT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$(cd "$COMPAT_DIR/.." && pwd)"
INSTALL_DIR="$HOME/.local/share/phone-tray-mirror"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
AUTO_DIR="$HOME/.config/autostart"

echo "🔍 Проверка дистрибутива и установка системных пакетов..."
INSTALL_CMD="$(python3 "$COMPAT_DIR/distro_setup.py" | grep '^Install command:' | sed 's/^Install command: //')"

if [ -n "$INSTALL_CMD" ]; then
    echo "➡ Выполняю: $INSTALL_CMD"
    if command -v pkexec >/dev/null 2>&1; then
        pkexec bash -c "$INSTALL_CMD" || true
    elif command -v sudo >/dev/null 2>&1; then
        sudo bash -c "$INSTALL_CMD" || true
    fi
fi

if ! python3 -c "import qrcode, PyQt6, PIL" 2>/dev/null; then
    echo "⚠ Доустанавливаю недостающие Python-библиотеки через pip..."
    python3 -m pip install --user --break-system-packages qrcode pillow PyQt6 2>/dev/null \
        || python3 -m pip install --user qrcode pillow PyQt6 2>/dev/null || true
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APP_DIR" "$AUTO_DIR"

if [ "$SRC_DIR" != "$INSTALL_DIR" ]; then
    rm -rf "$INSTALL_DIR/core" "$INSTALL_DIR/ui" "$INSTALL_DIR/assets" "$INSTALL_DIR/compat"
    cp -r "$SRC_DIR/main.py" "$SRC_DIR/core" "$SRC_DIR/ui" "$SRC_DIR/assets" "$SRC_DIR/compat" "$INSTALL_DIR/"
fi

cat > "$BIN_DIR/phone-tray-mirror" << WRAP
#!/usr/bin/env bash
cd "$INSTALL_DIR" || exit 1
export QT_QPA_PLATFORM="\${QT_QPA_PLATFORM:-xcb}"
export SDL_VIDEODRIVER="\${SDL_VIDEODRIVER:-x11}"
exec python3 "$INSTALL_DIR/main.py" "\$@"
WRAP
chmod +x "$BIN_DIR/phone-tray-mirror"

for rc in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.profile"; do
    if [ -f "$rc" ] && ! grep -q '\.local/bin' "$rc"; then
        echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$rc"
    fi
done

cat > "$APP_DIR/phone-tray-mirror.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=$BIN_DIR/phone-tray-mirror
Icon=$INSTALL_DIR/assets/icon.svg
Terminal=false
Categories=Utility;Network;
DESK

cp "$APP_DIR/phone-tray-mirror.desktop" "$AUTO_DIR/"

DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -n "$DESKTOP_DIR" ] && [ -d "$DESKTOP_DIR" ]; then
    cp "$APP_DIR/phone-tray-mirror.desktop" "$DESKTOP_DIR/phone-tray-mirror.desktop"
    chmod +x "$DESKTOP_DIR/phone-tray-mirror.desktop"
    gio set "$DESKTOP_DIR/phone-tray-mirror.desktop" metadata::trusted true 2>/dev/null || true
fi

pkill -f "phone-tray-mirror/main.py" 2>/dev/null || true
nohup "$BIN_DIR/phone-tray-mirror" >/dev/null 2>&1 &
echo "✅ Универсальная установка завершена! Приложение запущено в трее."
