# AI Context Guide — Phone Tray Mirror (v3.3.2)

## Архитектура проекта
- `main.py`: точка входа, принудительный `QT_QPA_PLATFORM=xcb`, иконка в системном трее (`QSystemTrayIcon`), управление Z-порядком окна при открытии меню (`_set_mirror_on_top`), таймер мониторинга блокировки экрана (`_monitor_tick`) и режим **Stay Awake**.
- `ui/mirror_widget.py`: единое безрамочное прозрачное окно (`WA_TranslucentBackground`, `X11BypassWindowManagerHint`) с анимированной ARGB-рамкой (`QConicalGradient`), скруглением углов, перетаскиванием и пробросом тапов/свайпов/колеса мыши в `ScrcpyVideoPipe`.
- `ui/wizard.py`: мастер подключения Android по Wi-Fi (QR-код / 6-значный код сопряжения) и по USB.
- `core/video_pipe.py`: прямой TCP-клиент к `scrcpy-server` через `adb reverse`, автоопределение версии `scrcpy --version`, автоопределение 12/16-байтного заголовка кодека, обработка SPS/PPS `CONFIG` и рестарт при повороте экрана (`keep_window=True`).
- `core/h264_decoder.py`: in-process H.264 декодер на `ctypes` (`libavcodec` + `libswscale`) с прямым поиском `.so` в `$SNAP/usr/lib/*` и `/usr/lib/*`.
- `core/mdns_qr.py`: обнаружение устройств по mDNS (`avahi-browse` / `zeroconf`), генерация QR-кода для `WIFI:T:ADB;...` и хранение списка устройств в `~/.config/phone-tray-mirror/devices.json`.
- `core/deps.py`, `core/bootstrap.py`, `core/i18n.py`, `core/screenshot.py`: проверка системных зависимостей (`adb`, `scrcpy`, `ffmpeg`, `avahi-browse`), локализация RU/EN и снятие скриншотов.
