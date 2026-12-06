# Roadmap: Phone Tray Mirror — Универсальная поддержка Ubuntu (GNOME/Wayland), KDE Plasma и Arch Linux (v3.1.2+)

## Диагностированные причины (по итогам тестирования в Ubuntu 26.04 Snap)
1. **Устаревший `scrcpy 1.25` в репозиториях Ubuntu 24.04 (`core24`):**
   - Не поддерживает флаг `--no-audio` (появился в `scrcpy 2.0+`).
   - Падает на современных версиях Android 14–17 (`java.lang.NoSuchMethodException: SurfaceControl.createDisplay`).
   - В `main.py` реализован `_bootstrap_modern_adb()`, но отсутствует аналогичный `_bootstrap_modern_scrcpy()`.
2. **Пути к библиотекам и ресурсам внутри `strict` Snap (`snap/snapcraft.yaml`):**
   - Относительный путь `assets/icon.svg` не находился без `cd "$SNAP"` в скрипте запуска (`QSystemTrayIcon::setVisible: No Icon set`).
   - Не указана переменная `SCRCPY_SERVER_PATH` и подпапки библиотек (`/usr/lib/x86_64-linux-gnu/pulseaudio`, `blas`, `lapack`).
   - Для автоматического mDNS-поиска и USB-подключения в `strict` Snap требуются подключения интерфейсов `avahi-observe` и `raw-usb`.
3. **Позиционирование окна и анимированная ARGB-рамка в GNOME Wayland:**
   - В сеансах Wayland (Ubuntu по умолчанию) композитор Mutter изолирует окна XWayland и запрещает внешнее перемещение/чтение глобальных координат через `wmctrl` / `xdotool` / `xwininfo`.
   - В результате отдельное окно `RgbBorderOverlay` не может привязаться к окну `scrcpy` в GNOME Wayland, хотя идеально работает в X11 и KDE Plasma.

---

## План доработки (Roadmap)

### Этап 1. Автоподхват свежего `scrcpy` и упаковка `v3.1.2` для Snap Store (Высокий приоритет)
- [ ] **В `snap/snapcraft.yaml` (`v3.1.2`):**
  - Убрать старый `scrcpy` из `stage-packages` (`apt`).
  - В `override-build` скачивать официальный статический релиз `scrcpy-linux-x86_64-*.tar.gz` (со встроенными свежими FFmpeg/SDL и `scrcpy-server`) в `$CRAFT_PART_INSTALL/opt/scrcpy`.
  - В обёртке `bin/phone-tray-mirror` прописать `PATH="$SNAP/opt/scrcpy:$PATH"`, `SCRCPY_SERVER_PATH="$SNAP/opt/scrcpy/scrcpy-server"`, `LD_LIBRARY_PATH` (включая `opt/scrcpy`, `android`, `pulseaudio`) и `cd "$SNAP"`.
- [ ] **В `main.py` (`_bootstrap_modern_scrcpy()`):**
  - Добавить автопроверку версии системного `scrcpy` (по аналогии с `_bootstrap_modern_adb()`): если версия `< 2.0` и отсутствует `$SNAP/opt/scrcpy/scrcpy`, автоматически загружать свежий статический бинарник в `~/.local/share/phone-tray-mirror/scrcpy-bin`.
- [x] **Добавление системных зависимостей Ubuntu (`python3-pyqt6`, `qrcode`, `pil`, `appindicator`) в `core/deps.py` и `install.sh` (ВЫПОЛНЕНО 05.12.2026).**
- [ ] **Проверка разрешения Snap-интерфейсов в UI (`ui/wizard.py`):**
  - Если приложение запущено внутри Snap (`os.environ.get("SNAP")`) и `avahi-browse` или `adb` недоступны из-за неподключённых plugs, показывать понятную подсказку (`sudo snap connect phone-tray-mirror:avahi-observe` / `raw-usb`), а также подать заявку на auto-connect в Snapcraft Forum.

### Этап 2. Единое окно с ARGB-рамкой для работы и в Wayland (Ubuntu), и в X11 / KDE / Arch
- [x] **Встраивание окна `scrcpy` внутрь PyQt6 (`QWindow.fromWinId` + `QWidget.createWindowContainer`):** (ОТМЕНЕНО 06.12.2026 — X11 ID не работал в Snap).
- [x] **Встраивание через `SDL_WINDOWID`:** (ВЫПОЛНЕНО 06.12.2026 в v3.1.10. `scrcpy` отрисовывает видео напрямую в PyQt окно, обходя песочницу Snap).
- [x] **Добавить проверку Wayland в `main.py` (ВЫПОЛНЕНО 06.12.2026 — программа выводит QMessageBox с объяснением ограничений, если рамка не работает).**
  - Объединить `RgbBorderOverlay` и окно трансляции `scrcpy` в единый родительский виджет PyQt6 с отступом `border_size` по краям.
  - Передавать X11 ID созданного контейнера или захватывать дочернее окно `PhoneTrayMirror` внутрь контейнера.
  - **Результат:** (Отменено, так как ломает отображение в XWayland).

### Этап 3. Сборка, проверка и релиз `v3.1.2`
- [ ] Собрать тестовый `.snap` (`gh workflow run snap.yml -f mode=build`) и проверить в виртуальной машине **Ubuntu 26.04** (`~/Рабочий стол/Ubuntu 26.04 VM.desktop`).
- [ ] Опубликовать `v3.1.2` в **Snap Store** (`gh workflow run snap.yml -f mode=publish`) и обновить `PKGBUILD` / README при необходимости.
