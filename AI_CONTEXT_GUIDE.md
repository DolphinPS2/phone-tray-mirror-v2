# 🤖 AI INTERACTION GUIDE: Phone Tray Mirror Project

Привет, ИИ! Если ты читаешь это, значит ты подключился к проекту **Phone Tray Mirror (v3.1.17+)**. Следуй этим правилам строго.

## 1. Правила общения (STRICT RULES)
*   **Только ОДНА команда в терминал за раз.** Не давай списки из 3-4 команд. Пользователь копирует только одну строку за раз.
*   **Проверяй импорты и `git diff` перед пушем.**
*   **Никакого "AI Slop" и не проверенных экспериментов в `main`.** Любое изменение сначала тестируется локально и в Ubuntu VM, и только потом пушится.

## 2. Обязательные файлы для скармливания ИИ (Starter Pack)
Чтобы ИИ понял контекст с нуля, пользователь предоставляет:
1.  `main.py` (ядро, системный трей, управление `scrcpy` и Caffeine `Stay Awake`)
2.  `ui/rgb_border.py` (анимированная ARGB-рамка `RgbBorderOverlay`)
3.  `ui/wizard.py` (мастер подключения и проверки зависимостей)
4.  `core/bootstrap.py` и `core/deps.py` (автозагрузка свежих `adb`/`scrcpy` и системные пакеты)
5.  `snap/snapcraft.yaml` (упаковка в Snap Store с `confinement: strict`)
6.  `AI_CONTEXT_GUIDE.md`, `DEVLOG.md`, `ROADMAP.md` (актуальная документация и журналы)

## 3. Текущая рабочая архитектура (v3.1.17+)
*   **Окно трансляции и рамка:** Раздельная архитектура — безрамочное окно `scrcpy` (`--window-borderless --always-on-top`) + отдельный оверлей `RgbBorderOverlay` (`ui/rgb_border.py`), синхронизируемый через `xdotool`/`wmctrl` в X11 и KDE Plasma. (Попытки встраивания через `QWindow.fromWinId` и `SDL_WINDOWID` признаны нерабочими и удалены).
*   **Snap Store:** Обязательно `confinement: strict` (переход на `classic` блокирует автоматическую публикацию в `latest/stable` ручной модерацией Canonical).
*   **Не выключать экран (Caffeine Stay Awake):** Реализовано через динамическое сохранение и восстановление системного таймаута Android (`settings get/put system screen_off_timeout`), что надёжно работает по Wi-Fi на любых AOSP-прошивках без мигания дисплея.
*   **Ограничение GNOME Wayland:** В сессиях GNOME Wayland композитор Mutter изолирует окна XWayland и запрещает `xdotool` читать/перемещать их глобальные координаты.

## 4. Как тестировать (Workflow)
Пользователь работает на EndeavourOS (хост) + Ubuntu VM (QEMU).
1.  На хосте упаковать архив без мусора:
    `tar --exclude='*.snap' --exclude='.git' -czf /run/media/dolphin/SeaGate/ptm-v3-dev.tar.gz -C /run/media/dolphin/SeaGate phone-tray-mirror-v3-dev`
2.  На хосте поднять HTTP-сервер:
    `python3 -m http.server 8099 --directory /run/media/dolphin/SeaGate`
3.  В виртуалке скачать и запустить:
    `pkill -f phone-tray-mirror 2>/dev/null || true; pkill -f main.py 2>/dev/null || true; cd /tmp && rm -rf phone-tray-mirror-v3-dev ptm.tar.gz && python3 -c 'import urllib.request; urllib.request.urlretrieve("http://" + "10.0.2." + "2:8099/ptm-v3-dev.tar.gz", "ptm.tar.gz")' && tar -xzf ptm.tar.gz && cd phone-tray-mirror-v3-dev && python3 main.py`

## 5. Как выпускать релиз
1.  Убедиться, что код протестирован в Ubuntu VM, и обновить версию в `snap/snapcraft.yaml`.
2.  Закоммитить изменения, создать тег `v3.1.x` и выполнить `git push origin main --tags`.
3.  Запустить публикацию в Snap Store: `gh workflow run snap.yml -R DolphinPS2/phone-tray-mirror-v2 -f mode=publish`.
