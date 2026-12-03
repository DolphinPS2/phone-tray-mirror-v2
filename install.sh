#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
AUTO_DIR="$HOME/.config/autostart"
mkdir -p "$BIN_DIR" "$APP_DIR" "$AUTO_DIR"

cat > "$BIN_DIR/phone-tray-mirror" << WRAP
#!/usr/bin/env bash
cd "$DIR" || exit 1
exec python3 "$DIR/main.py" "\$@"
WRAP
chmod +x "$BIN_DIR/phone-tray-mirror"

cat > "$APP_DIR/phone-tray-mirror.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=$BIN_DIR/phone-tray-mirror
Icon=$DIR/assets/icon.svg
Terminal=false
Categories=Utility;Network;
DESK

cp "$APP_DIR/phone-tray-mirror.desktop" "$AUTO_DIR/"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -n "$DESKTOP_DIR" ] && [ -d "$DESKTOP_DIR" ]; then
    cp "$APP_DIR/phone-tray-mirror.desktop" "$DESKTOP_DIR/phone-tray-mirror.desktop"
    chmod +x "$DESKTOP_DIR/phone-tray-mirror.desktop"
    gio set "$DESKTOP_DIR/phone-tray-mirror.desktop" metadata::trusted true 2>/dev/null || true
    echo "✅ Ярлык создан: $DESKTOP_DIR/phone-tray-mirror.desktop"
fi

if ! python3 -c "import qrcode, PyQt6" 2>/dev/null; then
    echo "⚠ Устанавливаю Python-зависимости (qrcode, pillow, PyQt6)..."
    python3 -m pip install --user qrcode pillow PyQt6
fi
echo "✅ Установка завершена. Запуск: phone-tray-mirror"
