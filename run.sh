#!/bin/bash
if ! python3 -c "import PyQt6" 2>/dev/null; then
    echo "⚠️ PyQt6 не найден! Устанавливаю зависимости..."
    if command -v apt-get &> /dev/null; then
        sudo apt-get update && sudo apt-get install -y python3-pyqt6 python3-qrcode python3-pil adb avahi-utils xdotool wmctrl x11-utils
    elif command -v pacman &> /dev/null; then
        sudo pacman -S --noconfirm python-pyqt6 python-qrcode python-pillow android-tools avahi xdotool wmctrl xorg-xwininfo
    fi
fi
python3 main.py "$@"
