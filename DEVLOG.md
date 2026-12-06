# Бортовой журнал разработки — Phone Tray Mirror (v3.3.2)

## Релиз v3.3.2 — Стабильная кросс-дистрибутивная версия (GitHub Releases + Snap Store)
- **Z-порядок контекстного меню трея поверх окна трансляции (`main.py`)**: при открытии меню трея (`aboutToShow`) окно `MirrorWidget` временно снимает флаги `WindowStaysOnTopHint | X11BypassWindowManagerHint` и опускается на слой ниже (`lower()`), оставаясь видимым в правом нижнем углу, а при закрытии (`aboutToHide`) возвращает их обратно. Контекстное меню KDE Plasma и GNOME всегда отображается поверх экрана смартфона.
- **Единое нативное окно с ARGB-подсветкой (`ui/mirror_widget.py`)**: прозрачный безрамочный виджет PyQt6 (`WA_TranslucentBackground`) с анимированным коническим градиентом по периметру и скруглёнными углами (без внешних утилит `xdotool`/`wmctrl` и рассинхрона окон).
- **Встроенный H.264 декодер (`core/h264_decoder.py`)**: нативное декодирование через `ctypes` (`libavcodec` + `libswscale`) с прямым поиском библиотек `libavcodec.so*` / `libswscale.so*` в `$SNAP/usr/lib/*` и `/usr/lib/*` для работы внутри строго изолированной песочницы Snap (`confinement: strict`).
- **Универсальный сокет-клиент `scrcpy 3.x` (`core/video_pipe.py`)**:
  - Автоматическое определение версии установленного `scrcpy` (`scrcpy --version`) и распознавание 12-байтного (Ubuntu / upstream `scrcpy 3.3.4`) и 16-байтного (Arch / CachyOS) заголовка кодека.
  - Корректная обработка первичного SPS/PPS `CONFIG`-пакета и бесшовный перезапуск потока при повороте экрана (`keep_window=True`).
- **Точная привязка к правому нижнему углу на Wayland / XWayland (`main.py`)**: принудительный `QT_QPA_PLATFORM=xcb` + `Qt.WindowType.X11BypassWindowManagerHint` гарантируют размещение окна строго над системным треем на KDE Plasma Wayland и Ubuntu GNOME Wayland.
- **Режим «Не гасить экран (Stay Awake)» и автоотключение**: удержание экрана Android активным во время сеанса (`svc power stayon 7` + `screen_off_timeout` + `stay_awake=true`) и автоматическое закрытие окна при блокировке телефона (`mWakefulness=Asleep/Dozing`), если режим выключен.
- **Чистые зависимости для всех дистрибутивов**: актуализированы `core/deps.py`, `install.sh`, `compat/install_universal.sh`, `packaging/aur/PKGBUILD`, `.deb` и `snap/snapcraft.yaml` (`ffmpeg`, `scrcpy`, `adb`, `avahi-utils`, `PyQt6`, `qrcode`, `pillow`).
