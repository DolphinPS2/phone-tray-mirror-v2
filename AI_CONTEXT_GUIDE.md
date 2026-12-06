# 🤖 AI INTERACTION GUIDE: Phone Tray Mirror Project

Привет, ИИ! Если ты читаешь это, значит ты подключился к проекту Phone Tray Mirror (v3.1.6+). Пользователь устал от галлюцинаций Google Gemini и хочет четкой, прозрачной работы. Следуй этим правилам строго.

## 1. Правила общения (STRICT RULES)
*   **Только ОДНА команда в терминал за раз.** Не давай списки из 3-4 команд. Пользователь копирует только одну строку за раз.
*   **Никакого бизнес-кода в `main.py`.** Только архитектура модулей (`core/`, `ui/`).
*   **Проверяй импорты перед пушем.** Если создаешь новый файл (например, `ui/mirror_window.py`), 100% убедись, что он импортирован в `main.py`, иначе приложение упадет с `AttributeError`.
*   **Никакого "AI Slop"** (как было с Flathub). Код должен быть рабочим, а не сгенерированной кашей.

## 2. Обязательные файлы для скармливания ИИ (Starter Pack)
Чтобы ИИ понял контекст с нуля, пользователь должен скинуть следующие файлы:
1.  `main.py` (ядро, управление процессами и трей)
2.  `ui/mirror_window.py` (НОВОЕ! Встраивание scrcpy в PyQt для Wayland)
3.  `core/bootstrap.py` (скачивание свежих adb и scrcpy)
4.  `core/deps.py` (кросс-дистро установщик зависимостей)
5.  `snap/snapcraft.yaml` (упаковка в Snap Store)
6.  `AI_CONTEXT_GUIDE.md` (этот файл)
7.  `ptm_context_handoff.txt` (последнее состояние дел)

## 3. Текущая архитектура (Важно!)
*   **Проблема Wayland:** Ubuntu (GNOME) запрещает двигать чужие окна и рисовать поверх них.
*   **Решение (v3.1.6):** Мы используем `QWindow.fromWinId` и `QWidget.createWindowContainer` в `ui/mirror_window.py`, чтобы **встроить** окно `scrcpy` внутрь нашей PyQt-рамки. Теперь это единое окно.
*   **Анимация рамки:** Рисуется в `paintEvent` класса `MirrorWindow`. Важно, чтобы `container_widget.setGeometry(b, b, w-2*b, h-2*b)` сдвигал окно телефона внутрь, оставляя место для рамки.
*   **Очистка `main.py`:** Мы удалили все старые методы, связанные с `rgb_overlay`. Теперь единственное окно — это `self.mirror_window`.

## 4. Как тестировать (Workflow)
Пользователь работает на EndeavourOS (хост) + Ubuntu 26.04 (виртуалка QEMU).
1.  На хосте ИИ дает команду запаковать архив: `tar -czf ptm-v3-dev.tar.gz phone-tray-mirror-v3-dev/`
2.  На хосте ИИ дает команду запустить сервер: `cd .../SeaGate && python3 -m http.server 8098`
3.  В виртуалке пользователь скачивает и запускает:
    `pkill -f main.py; cd /tmp && rm -rf * && python3 -c 'import urllib.request; urllib.request.urlretrieve("http://10.0.2.2:8098/ptm-v3-dev.tar.gz", "ptm.tar.gz")' && tar -xzf ptm.tar.gz && cd phone-tray-mirror-v3-dev && python3 main.py`

## 5. Как выпускать релиз
1.  Убедиться, что код работает локально.
2.  `git commit --amend --no-edit` (если правим только что сделанный коммит).
3.  `git tag -f v3.1.x` и `git push origin main --tags -f`.
4.  Сборка Snap: `gh workflow run snap.yml -f mode=publish`.

Удачи, ИИ. Не подведи пользователя.
