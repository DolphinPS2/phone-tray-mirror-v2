#!/usr/bin/env bash
set -e
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.local/share/phone-tray-mirror"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
AUTO_DIR="$HOME/.config/autostart"
mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APP_DIR" "$AUTO_DIR"

if [ "$SRC_DIR" != "$INSTALL_DIR" ]; then
    rm -rf "$INSTALL_DIR/core" "$INSTALL_DIR/ui" "$INSTALL_DIR/assets"
    cp -r "$SRC_DIR/main.py" "$SRC_DIR/core" "$SRC_DIR/ui" "$SRC_DIR/assets" "$INSTALL_DIR/"
fi

cat > "$BIN_DIR/phone-tray-mirror" << WRAP
#!/usr/bin/env bash
cd "$INSTALL_DIR" || exit 1
exec python3 "$INSTALL_DIR/main.py" "\$@"
WRAP
chmod +x "$BIN_DIR/phone-tray-mirror"

for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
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
    echo "✅ Ярлык создан: $DESKTOP_DIR/phone-tray-mirror.desktop"
fi

if ! python3 -c "import qrcode, PyQt6" 2>/dev/null; then
    echo "⚠ Устанавливаю Python-зависимости (qrcode, pillow, PyQt6)..."
    python3 -m pip install --user --break-system-packages qrcode pillow PyQt6 2>/dev/null || python3 -m pip install --user qrcode pillow PyQt6
fi

pkill -f "[p]hone-tray-mirror/main.py" 2>/dev/null || true
nohup "$BIN_DIR/phone-tray-mirror" >/dev/null 2>&1 &
echo "✅ Установка завершена! Программа запущена в системном трее."

if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update && sudo apt-get install -y python3-pyqt6 python3-qrcode python3-pil ffmpeg scrcpy adb avahi-utils gnome-shell-extension-appindicator
fi
