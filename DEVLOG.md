# Бортовой журнал разработки — Phone Tray Mirror (v3.3.2)

## Исправление в v3.3.2
- **Z-порядок контекстного меню трея поверх окна трансляции (`main.py`)**: при открытии меню системного трея (`aboutToShow`) окно `MirrorWidget` временно снимает флаги `WindowStaysOnTopHint | X11BypassWindowManagerHint` и опускается на слой ниже (`lower()`), оставаясь видимым в правом нижнем углу, а при закрытии меню (`aboutToHide`) возвращает их обратно. Благодаря этому контекстное меню KDE Plasma и GNOME всегда отображается поверх экрана телефона.

## Актуальная архитектура (v3.3.1 — Стабильный кросс-дистрибутивный релиз)
- **Единое нативное окно (`ui/mirror_widget.py`)**: прозрачный безрамочный виджет PyQt6 (`WA_TranslucentBackground`) с анимированным коническим градиентом по периметру и скруглёнными углами. Полностью устраняет рассинхрон окон и не требует внешних X11-утилит (`xdotool`, `wmctrl`, `xwininfo`).
- **Прямой сокет-клиент `scrcpy-server` (`core/video_pipe.py`)**:
  - Динамическое определение версии установленного `scrcpy` (`scrcpy --version`) и автоматическое распознавание 12-байтного (Ubuntu / upstream `scrcpy 3.3.4`) и 16-байтного (Arch / CachyOS) заголовка кодека.
  - Передача первичного SPS/PPS `CONFIG`-пакета в декодер и плавный перезапуск потока при повороте экрана (`keep_window=True` без мигания и сброса позиции).
- **In-Process декодер H.264 (`core/h264_decoder.py`)**:
  - Декодирование через `ctypes` (`libavcodec` + `libswscale`) без внешней трубы `ffmpeg` и без артефактов зелёной полосы на первом IDR-кадре.
  - Прямой поиск библиотек `libavcodec.so*` / `libswscale.so*` в `$SNAP/usr/lib/*` и `/usr/lib/*` для работы внутри строго изолированной песочницы Snap (`confinement: strict`).
- **Точное позиционирование в правом нижнем углу на Wayland / XWayland (`main.py`)**:
  - Принудительный выбор `QT_QPA_PLATFORM=xcb` + `Qt.WindowType.X11BypassWindowManagerHint`, благодаря чему окно сразу открывается в правом нижнем углу над треем и ровно перестраивается при повороте телефона как в KDE Plasma Wayland, так и в Ubuntu GNOME Wayland.
- **Режим «Не гасить экран (Stay Awake)» и автоотключение**:
  - Комбинация `adb shell svc power stayon 7`, сохранения/восстановления `screen_off_timeout` и флага `stay_awake=true` для `scrcpy-server`.
  - Автоматическое закрытие окна трансляции при блокировке экрана телефона (`mWakefulness=Asleep/Dozing`), если галочка «Не гасить экран» выключена.
- **Полная совместимость с Ubuntu / Debian / Arch / Fedora / Snap**:
  - Добавлены пакеты `avahi-utils` и `ffmpeg` во все установщики (`install.sh`, `compat/install_universal.sh`, `core/deps.py`, `PKGBUILD`, `.deb`).
