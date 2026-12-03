#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.config/autostart"
cat << WRAP > "$HOME/.local/bin/phone-tray-mirror"
#!/usr/bin/env bash
cd "$DIR"
exec python3 "$DIR/main.py" "\$@"
WRAP
chmod +x "$HOME/.local/bin/phone-tray-mirror"

cat << DESK > "$HOME/.local/share/applications/phone-tray-mirror.desktop"
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=$HOME/.local/bin/phone-tray-mirror
Icon=$DIR/assets/icon.svg
Terminal=false
Categories=Utility;Network;
DESK

cp "$HOME/.local/share/applications/phone-tray-mirror.desktop" "$HOME/.config/autostart/"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$DESKTOP_DIR"
cp "$HOME/.local/share/applications/phone-tray-mirror.desktop" "$DESKTOP_DIR/phone-tray-mirror.desktop"
chmod +x "$DESKTOP_DIR/phone-tray-mirror.desktop"
echo "✅ Установлено в меню приложений, автозапуск и на Рабочий стол ($DESKTOP_DIR)!"
