#!/usr/bin/env bash
set -e

COMPAT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$(cd "$COMPAT_DIR/.." && pwd)"
VER="${1:-3.1.0}"
DIST_DIR="$SRC_DIR/dist"
BUILD_TMP="$(mktemp -d)"

rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR"

echo "1/5 Сборка .run установщика в 1 клик..."
RUN_FILE="$DIST_DIR/PhoneTrayMirror-${VER}-linux.run"
cat > "$RUN_FILE" << 'STUB'
#!/usr/bin/env bash
set -e
TMP_EXT="$(mktemp -d)"
trap 'rm -rf "$TMP_EXT"' EXIT
SKIP=$(awk '/^__ARCHIVE_BELOW__/ {print NR + 1; exit 0;}' "$0")
tail -n +"$SKIP" "$0" | tar -xz -C "$TMP_EXT"
chmod +x "$TMP_EXT/compat/install_universal.sh"
exec "$TMP_EXT/compat/install_universal.sh"
__ARCHIVE_BELOW__
STUB
tar -czf - -C "$SRC_DIR" main.py core ui assets compat >> "$RUN_FILE"
chmod +x "$RUN_FILE"

echo "2/5 Сборка gui-installer.tar.gz..."
GUI_STAGE="$BUILD_TMP/phone-tray-mirror-v${VER}-gui-installer"
mkdir -p "$GUI_STAGE"
cp -r "$SRC_DIR/main.py" "$SRC_DIR/core" "$SRC_DIR/ui" "$SRC_DIR/assets" "$SRC_DIR/compat" "$SRC_DIR/install.sh" "$SRC_DIR/requirements.txt" "$GUI_STAGE/"
cat > "$GUI_STAGE/INSTALL.desktop" << 'GDESK'
[Desktop Entry]
Type=Application
Name=Install Phone Tray Mirror
Exec=bash -c 'cd "$(dirname "%k")" && ./compat/install_universal.sh'
Icon=system-software-install
Terminal=true
GDESK
chmod +x "$GUI_STAGE/INSTALL.desktop" "$GUI_STAGE/install.sh" "$GUI_STAGE/compat/install_universal.sh"
tar -czf "$DIST_DIR/phone-tray-mirror-v${VER}-gui-installer.tar.gz" -C "$BUILD_TMP" "phone-tray-mirror-v${VER}-gui-installer"

echo "3/5 Сборка .deb пакета (Deepin / Debian / Ubuntu)..."
DEB_ROOT="$BUILD_TMP/deb"
mkdir -p "$DEB_ROOT/DEBIAN" \
         "$DEB_ROOT/usr/share/phone-tray-mirror" \
         "$DEB_ROOT/usr/bin" \
         "$DEB_ROOT/usr/share/applications" \
         "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps"

cp -r "$SRC_DIR/main.py" "$SRC_DIR/core" "$SRC_DIR/ui" "$SRC_DIR/assets" "$SRC_DIR/compat" \
      "$DEB_ROOT/usr/share/phone-tray-mirror/"

cat > "$DEB_ROOT/usr/bin/phone-tray-mirror" << 'BIN'
#!/usr/bin/env bash
USER_DIR="$HOME/.local/share/phone-tray-mirror"
[ -d "$USER_DIR/scrcpy-bin" ] && export PATH="$USER_DIR/scrcpy-bin:$PATH"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-x11}"
PY_EXEC="python3"
[ -x "$USER_DIR/venv/bin/python" ] && PY_EXEC="$USER_DIR/venv/bin/python"
if ! "$PY_EXEC" -c "import PyQt6, qrcode, PIL" >/dev/null 2>&1 || ! command -v adb >/dev/null 2>&1 || ! command -v scrcpy >/dev/null 2>&1; then
    exec /usr/share/phone-tray-mirror/compat/install_universal.sh
fi
exec "$PY_EXEC" /usr/share/phone-tray-mirror/main.py "$@"
BIN
chmod 755 "$DEB_ROOT/usr/bin/phone-tray-mirror"
cp "$SRC_DIR/assets/icon.svg" "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps/phone-tray-mirror.svg"

cat > "$DEB_ROOT/usr/share/applications/phone-tray-mirror.desktop" << 'DESK'
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=phone-tray-mirror
Icon=phone-tray-mirror
Terminal=false
Categories=Utility;Network;
DESK

cat > "$DEB_ROOT/DEBIAN/control" << CTRL
Package: phone-tray-mirror
Version: ${VER}
Section: utils
Priority: optional
Architecture: all
Depends: python3, python3-pyqt6
Recommends: libgl1, libegl1, libxkbcommon-x11-0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, scrcpy, adb, avahi-daemon, avahi-utils, python3-qrcode, python3-pil, xdotool, x11-utils
Maintainer: DolphinPS2 <dolphinps2@github.com>
Description: Wireless Android screen mirror and floating widget for Linux
 Lightweight system tray utility with animated ARGB border and zero-config pairing.
CTRL

cat > "$DEB_ROOT/DEBIAN/postinst" << 'POST'
#!/bin/sh
systemctl enable --now avahi-daemon >/dev/null 2>&1 || true
python3 -c "import qrcode, PIL" >/dev/null 2>&1 || pip3 install --break-system-packages --quiet qrcode pillow >/dev/null 2>&1 || true
exit 0
POST
chmod 755 "$DEB_ROOT/DEBIAN/postinst"

DEB_FILE="$DIST_DIR/phone-tray-mirror_${VER}_all.deb"
if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb --build "$DEB_ROOT" "$DEB_FILE" >/dev/null
else
    echo "2.0" > "$BUILD_TMP/debian-binary"
    tar -czf "$BUILD_TMP/control.tar.gz" -C "$DEB_ROOT/DEBIAN" .
    tar -czf "$BUILD_TMP/data.tar.gz" -C "$DEB_ROOT" usr
    rm -f "$DEB_FILE"
    ar r "$DEB_FILE" "$BUILD_TMP/debian-binary" "$BUILD_TMP/control.tar.gz" "$BUILD_TMP/data.tar.gz" >/dev/null 2>&1
fi

echo "4/5 Сборка Arch пакета (.pkg.tar.zst)..."
if command -v makepkg >/dev/null 2>&1; then
    ARCH_BUILD="$BUILD_TMP/arch"
    mkdir -p "$ARCH_BUILD/src/phone-tray-mirror-v2-${VER}"
    cp -r "$SRC_DIR/main.py" "$SRC_DIR/core" "$SRC_DIR/ui" "$SRC_DIR/assets" "$SRC_DIR/compat" \
          "$ARCH_BUILD/src/phone-tray-mirror-v2-${VER}/"
    sed -e "s/^pkgver=.*/pkgver=${VER}/" -e "s/^source=.*/source=()/" -e "s/^sha256sums=.*/sha256sums=()/" "$SRC_DIR/packaging/aur/PKGBUILD" > "$ARCH_BUILD/PKGBUILD"
    (cd "$ARCH_BUILD" && PKGDEST="$DIST_DIR" makepkg -f --noextract --nodeps) || true
fi

echo "5/5 Сборка AppImage (x86_64)..."
APPDIR="$BUILD_TMP/PhoneTrayMirror.AppDir"
mkdir -p "$APPDIR/usr/share/phone-tray-mirror" "$APPDIR/usr/bin"
cp -r "$SRC_DIR/main.py" "$SRC_DIR/core" "$SRC_DIR/ui" "$SRC_DIR/assets" "$SRC_DIR/compat" \
      "$APPDIR/usr/share/phone-tray-mirror/"
cp "$SRC_DIR/assets/icon.svg" "$APPDIR/phone-tray-mirror.svg"
ln -sf phone-tray-mirror.svg "$APPDIR/.DirIcon"

cat > "$APPDIR/phone-tray-mirror.desktop" << 'ADESK'
[Desktop Entry]
Type=Application
Name=Phone Tray Mirror
Comment=Wireless Android screen mirror in system tray
Exec=AppRun
Icon=phone-tray-mirror
Terminal=false
Categories=Utility;Network;
ADESK

cat > "$APPDIR/AppRun" << 'APPRUN'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-x11}"
if ! python3 -c "import qrcode, PyQt6" 2>/dev/null; then
    "$HERE/usr/share/phone-tray-mirror/compat/install_universal.sh"
    exit 0
fi
exec python3 "$HERE/usr/share/phone-tray-mirror/main.py" "$@"
APPRUN
chmod 755 "$APPDIR/AppRun"

APPTOOL="$(command -v appimagetool || true)"
if [ -z "$APPTOOL" ]; then
    mkdir -p "$HOME/.cache"
    APPTOOL="$HOME/.cache/appimagetool-x86_64.AppImage"
    if [ ! -x "$APPTOOL" ]; then
        curl --connect-timeout 5 --max-time 20 -fL "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage" -o "$APPTOOL" || rm -f "$APPTOOL"
        [ -f "$APPTOOL" ] && chmod +x "$APPTOOL"
    fi
fi
if [ -x "$APPTOOL" ]; then
    ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$APPTOOL" --no-appstream "$APPDIR" "$DIST_DIR/PhoneTrayMirror-${VER}-x86_64.AppImage" >/dev/null 2>&1 || true
fi

rm -rf "$BUILD_TMP"
echo "✅ Все пакеты собраны в: $DIST_DIR"
ls -lh "$DIST_DIR"
