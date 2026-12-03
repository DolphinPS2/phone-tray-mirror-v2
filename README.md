<div align="center">
  <img src="assets/logo.png" width="96" height="96" alt="Phone Tray Mirror Logo">
  <h1>Phone Tray Mirror v3.0</h1>
  <h3>Беспроводной мини-дисплей смартфона поверх окон Linux</h3>
  <p><b>Wireless Android screen mirror & floating widget for Linux desktops (KDE Plasma, GNOME, XFCE, Hyprland)</b></p>
  <p><a href="#english">English</a> • <a href="#русский">Русский</a></p>
</div>

---

<a name="english"></a>
## English

**Phone Tray Mirror** is a lightweight system tray utility (`PyQt6` + `scrcpy`) that turns your Android smartphone into an always-on-top borderless floating widget on Linux, complete with an animated ARGB gradient border, automatic orientation detection, and zero-config wireless pairing.

### Key Features
- **3-Way Wireless Pairing:**
  1. **1-Scan QR Code:** Instant `WIFI:T:ADB;S:studio-...` pairing via mDNS (`avahi`) or automatic LAN ARP discovery.
  2. **6-Digit Pairing Code:** Enter the Android *Wireless Debugging* 6-digit code with automatic port scanning.
  3. **USB Auto-Provisioning:** Plug in a USB cable once to automatically enable `adb tcpip 5555` and bind the phone permanently.
- **Permanent Device Binding (No Static IP Needed):** Tracks your smartphone by hardware `android_id` and MAC address (`ip neigh`), reconnecting seamlessly even after router IP changes.
- **Animated ARGB Border & Smart Aspect Ratio:** Hardware-accelerated conical gradient frame that snaps to the bottom-right corner and adapts automatically when rotating between portrait and landscape.
- **1:1 Reading Zoom:** Middle-click the tray icon (or use the menu) to toggle a `1.35x` high-readability zoom mode without dropping the stream.
- **Smart Power & Sleep Detection:** Automatically minimizes when the phone goes to sleep/AOD (`mWakefulness=Asleep`) or keeps the screen awake (`Stay Awake` mode).
- **Cross-Distro Dependency Assistant:** One-click `pkexec` installation of `scrcpy`, `adb`, `avahi`, and X11 helpers on Arch/EndeavourOS, Debian/Ubuntu, Fedora, and openSUSE.

### Quick Installation
```bash
git clone https://github.com/DolphinPS2/phone-tray-mirror-v2.git
cd phone-tray-mirror-v2
chmod +x install.sh
./install.sh
```

### Controls
- **Left-click tray icon:** Show / hide phone mirror window
- **Middle-click tray icon:** Toggle `1:1` Reading Zoom (`1.35x`)
- **Right-click tray icon:** Switch devices, pair new phone, toggle ARGB border or Stay Awake mode

---

<a name="русский"></a>
## Русский

**Phone Tray Mirror** — лёгкая утилита для системного трея Linux (`PyQt6` + `scrcpy`), которая выводит экран Android-смартфона в компактное окно без рамок поверх обычных окон с анимированной ARGB-подсветкой, автоповоротом и быстрым беспроводным подключением без настройки статического IP.

### Основные возможности
- **3 способа беспроводного подключения:**
  1. **По QR-коду в 1 касание:** генерация стандартного QR-кода Android (`WIFI:T:ADB;S:studio-...`) с автопоиском через mDNS (`avahi`) и ARP-сканированием подсети.
  2. **По 6-значному коду:** ввод кода из меню *Отладка по Wi-Fi* с автоматическим поиском порта.
  3. **Автонастройка по USB-кабелю:** однократное подключение кабелем автоматически включает `adb tcpip 5555` и привязывает устройство.
- **Постоянная привязка без статического IP:** запоминает смартфон по аппаратному `android_id` и MAC-адресу (`ip neigh`), автоматически находя его даже при смене IP-адреса роутером.
- **Анимированная ARGB-рамка и точные пропорции:** плавный конический градиент, автоматическая привязка к правому нижнему углу экрана и мгновенная перестройка при повороте смартфона.
- **Крупный масштаб 1:1 для чтения:** нажатие средней кнопкой мыши по иконке в трее (или через меню) увеличивает окно в `1.35x` без разрыва трансляции.
- **Умное управление питанием:** автосворачивание при блокировке экрана / переходе в AOD или режим *«Не выключать экран»*.
- **Автоустановщик зависимостей:** установка `scrcpy`, `adb`, `avahi` и X11-утилит в один клик через `pkexec` (Arch/EndeavourOS, Debian/Ubuntu, Fedora, openSUSE).

### Быстрая установка
```bash
git clone https://github.com/DolphinPS2/phone-tray-mirror-v2.git
cd phone-tray-mirror-v2
chmod +x install.sh
./install.sh
```

### Управление
- **ЛКМ по иконке в трее:** показать / скрыть окно смартфона
- **СКМ (средний клик) по иконке:** включить / выключить крупный масштаб `1:1` (`1.35x`)
- **ПКМ по иконке в трее:** выбор устройства, мастер подключения (QR / код / USB), включение/выключение ARGB-рамки и режима *«Не выключать экран»*
