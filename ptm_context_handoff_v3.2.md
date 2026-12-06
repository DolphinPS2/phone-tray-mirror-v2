# Бортовой журнал разработки — Phone Tray Mirror (v3.1.18 -> v3.2.0)

## Архитектурный переход (v3.1 -> v3.2)
- **Было (v3.1.18)**: два отдельных окна (`scrcpy` + прозрачный `RgbBorderOverlay`), синхронизируемых через X11-утилиты `xdotool`/`wmctrl`/`xwininfo`. На X11 (KDE Plasma) работает идеально, но в GNOME Wayland и Snap strict confinement блокируется композитором.
- **Стало (v3.2-dev)**: единое нативное окно PyQt6 (`ui/mirror_widget.py`) + прямой сокет-клиент `scrcpy-server 5.0.1` (`core/video_pipe.py`) + in-process декодер H.264 через `ctypes` (`core/h264_decoder.py` -> `libavcodec.so.63` + `libswscale.so.10`).

## Решённые технические задачи
1. **Протокол `scrcpy-server 5.0.1` по `adb reverse`**:
   - Приём двух сокетов (`v_sock` и `c_sock`), чтение 64B имени устройства + 16B заголовка кодека (`>IIII`).
   - Атомарная подача H.264 пакетов в `H264Decoder` без `ffmpeg`-трубы и зелёных полос.
2. **Сенсорное управление (`c_sock`)**:
   - Исправлена упаковка `TYPE_INJECT_TOUCH_EVENT` (`>BBqiiHHHII`, 32 байта, signed `pointer_id = -1`). Тапы, свайпы, колесо мыши и кнопка «Назад» (ПКМ) работают напрямую.
3. **Поворот экрана (портрет <-> альбом)**:
   - При получении `CONFIG` (`pts_flags & (1 << 63)`) вызывается `restart_requested` -> штатный `force_disconnect()` + `toggle_mirror()` через 500 мс с зачисткой старого процесса `scrcpy-server.jar` на устройстве.
4. **Кнопка «Не гасить экран (Stay Awake)» и автоотключение**:
   - При включении «Не гасить экран» отправляется `adb shell svc power stayon 7` (AC+USB+Wireless WakeLock) + `screen_off_timeout 1800000` + `stay_awake=true` при старте `scrcpy.Server`.
   - При отключении или закрытии трансляции возвращается `svc power stayon false` и исходный `screen_off_timeout`.
   - При выключенной галочке «Не гасить экран» `_monitor_tick` отслеживает `mWakefulness=Asleep`, `mWakefulness=Dozing` и `mHoldingDisplaySuspendBlocker=false` и автоматически закрывает окно трансляции.
5. **Подготовка к GNOME Wayland / Ubuntu VM**:
   - `QT_QPA_PLATFORM` автоматически выбирает `wayland;xcb` в Wayland-сессии и `xcb` в X11.

## Следующий этап
- Тестирование на основном ПК (проверка кнопки «Не гасить экран» и автоотключения при блокировке телефона).
- Тестирование в Ubuntu VM (GNOME Wayland + Snap).
- Финальная сборка пакетов релиза `v3.2.0` и публикация на GitHub.
