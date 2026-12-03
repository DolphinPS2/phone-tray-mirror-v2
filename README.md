# Phone Tray Mirror v2.3 (Universal Linux Desktop Edition)

Zero-config wireless Android screen mirror & remote widget for **any Linux desktop** (KDE Plasma, GNOME, XFCE, Cinnamon, Hyprland) featuring **1-scan QR code pairing**, **automatic USB provisioning**, **mDNS/MAC permanent binding** (no static IP required!), **1:1 Reading Zoom mode**, and a hardware-accelerated **animated ARGB border**.

## Key Features
- **Zero-Config QR Code & 6-Digit Pairing:** Scan the generated `WIFI:T:ADB;S:studio-...` QR code directly from Android *Wireless Debugging → Pair device with QR code*, or enter the 6-digit pairing code with automatic LAN port discovery.
- **Automatic Firewall & Dependency Assistant:** Detects `firewalld` blocking mDNS (`5353/udp`) and missing packages (`scrcpy`, `adb`, `avahi`) across Arch, Debian/Ubuntu, Fedora, and openSUSE, offering one-click `pkexec` setup.
- **3-Second USB Auto-Provisioning:** Plug in a USB cable once; the background worker enables Wi-Fi ADB (`tcpip 5555`), binds the device permanently by hardware ID & MAC address, and notifies you to unplug.
- **Cross-Desktop System Tray (`PyQt6`):** Works natively across KDE, GNOME, XFCE, and tiling compositors with a custom neon vector icon.
- **Smart Aspect Ratio & 1:1 Reading Zoom:** Automatically adapts window width to any phone aspect ratio (`16:9`, `20:9`, etc.) and toggles `1.35x` 1:1 reading mode via middle-click or tray menu without dropping the connection.
- **Auto-Minimize on Phone Sleep:** Detects Android `Asleep` / `Dozing` / `AOD` power states and softly minimizes to the system tray without showing a black rectangle.

## Quick Start
```bash
./install.sh
phone-tray-mirror
```
