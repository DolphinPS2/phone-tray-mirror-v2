#!/usr/bin/env bash
set -e
DIR="/run/media/dolphin/SeaGate/phone-tray-mirror-v2"
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.config/autostart"

cat << 'WRAP' > "$HOME/.local/bin/phone-tray-mirror"
#!/usr/bin/env bash
cd "/run/media/dolphin/SeaGate/phone-tray-mirror-v2" || exit 1
exec python3 "/run/media/dolphin/SeaGate/phone-tray-mirror-v2/main.py" "$@"
WRAP
chmod +x "$HOME/.local/bin/phone-tray-mirror"

cat << 'DESK' > "$HOME/.local/share/applications/phone-tray-mirror.desktop"
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=/home/dolphin/.local/bin/phone-tray-mirror
Icon=/run/media/dolphin/SeaGate/phone-tray-mirror-v2/assets/icon.svg
Terminal=false
Categories=Utility;Network;
DESK

cp "$HOME/.local/share/applications/phone-tray-mirror.desktop" "$HOME/.config/autostart/"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$DESKTOP_DIR"
cp "$HOME/.local/share/applications/phone-tray-mirror.desktop" "$DESKTOP_DIR/phone-tray-mirror.desktop"
chmod +x "$DESKTOP_DIR/phone-tray-mirror.desktop"
gio set "$DESKTOP_DIR/phone-tray-mirror.desktop" metadata::trusted true 2>/dev/null || true
echo "✅ Ярлык обновлён ($DESKTOP_DIR/phone-tray-mirror.desktop)!"
