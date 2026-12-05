import os
from core import mdns_qr

def get_lang_mode():
    return mdns_qr.load_devices().get("lang", "auto")

def set_lang_mode(mode):
    data = mdns_qr.load_devices()
    data["lang"] = mode
    mdns_qr.save_devices(data)

def is_ru():
    mode = get_lang_mode()
    if mode == "ru":
        return True
    if mode == "en":
        return False
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = os.environ.get(var, "").lower()
        if val:
            return val.startswith("ru")
    return False

STRINGS = {
    "tray_tooltip": ("Phone Tray Mirror — Управление смартфоном", "Phone Tray Mirror — Wireless Android Mirror"),
    "add_device": ("➕ Подключить смартфон (QR / USB)...", "➕ Connect smartphone (QR / USB)..."),
    "zoom_135": ("🔍 Крупный масштаб 1:1 (для чтения)", "🔍 Large 1:1 Zoom (Reading Mode)"),
    "rgb_border": ("🌈 ARGB-подсветка рамки", "🌈 ARGB Border Glow"),
    "stay_awake": ("☕ Не выключать экран", "☕ Keep Screen Awake"),
    "screenshot": ("📸 Сделать скриншот телефона", "📸 Take phone screenshot"),
    "disconnect": ("⏹ Полностью отключить смартфон", "⏹ Disconnect smartphone"),
    "lang_menu": ("🌐 Язык / Language", "🌐 Language / Язык"),
    "lang_auto": ("Авто (система)", "Auto (System)"),
    "quit": ("Выход", "Quit"),
    "shot_saved": ("Скриншот сохранён", "Screenshot saved"),
    "shot_err": ("Ошибка скриншота", "Screenshot error"),
    "phone_offline": ("Смартфон не найден в сети", "Phone not found on network"),
    "bad_png": ("Смартфон вернул некорректные данные", "Invalid PNG data from phone"),
    "wiz_title": ("Подключение смартфона", "Connect Smartphone"),
    "wiz_deps_btn": ("⚠ Установить недостающие пакеты (scrcpy / adb / avahi)", "⚠ Install missing packages (scrcpy / adb / avahi)"),
    "wiz_deps_wait": ("⏳ Установка пакетов... (введите пароль в окне pkexec)", "⏳ Installing packages... (enter password in pkexec)"),
    "wiz_deps_ok": ("✅ Зависимости установлены!", "✅ Dependencies installed!"),
    "wiz_deps_err": ("Ошибка установки", "Installation error"),
    "wiz_tab_qr": ("1. По QR-коду", "1. QR Code"),
    "wiz_qr_hint": (
        "1. Откройте на смартфоне <b>Настройки → Для разработчиков → Отладка по Wi-Fi</b>.<br>2. Нажмите <b>«Подключить устройство по QR-коду»</b> и наведите камеру сюда.",
        "1. On your phone, open <b>Settings → Developer options → Wireless debugging</b>.<br>2. Tap <b>«Pair device with QR code»</b> and scan this code."
    ),
    "wiz_qr_refresh": ("Обновить QR-код", "Refresh QR code"),
    "wiz_tab_code": ("2. По 6-значному коду", "2. 6-Digit Code"),
    "wiz_code_hint": (
        "1. Нажмите <b>«Подключить устройство с помощью кода подключения»</b>.<br>2. Введите ниже <b>только 6 цифр</b> с экрана телефона:",
        "1. Tap <b>«Pair device with pairing code»</b>.<br>2. Enter <b>only the 6 digits</b> shown on your phone:"
    ),
    "wiz_pair_btn": ("Подключить", "Pair & Connect"),
    "wiz_tab_usb": ("3. По кабелю USB", "3. USB Cable"),
    "wiz_usb_hint": (
        "<h3>Подключение по USB-кабелю за 3 секунды</h3><p>Просто воткните USB-кабель от телефона в ПК — программа сама настроит Wi-Fi и напишет, когда кабель можно вытащить!</p>",
        "<h3>3-Second USB Cable Setup</h3><p>Simply plug your phone into the PC via USB — the app will configure Wi-Fi automatically and notify you when it's safe to unplug!</p>"
    ),
    "wiz_status_wait": ("Ожидание сканирования QR-кода, ввода 6 цифр или кабеля USB...", "Waiting for QR scan, 6-digit code, or USB cable..."),
    "wiz_pair_fail": ("Не удалось сопрячь. Убедитесь, что окно с кодом открыто на телефоне.", "Pairing failed. Make sure the pairing code dialog is open on your phone."),
    "wiz_cancelled": ("Отменено", "Cancelled"),
    "wiz_bad_code": ("Введите ровно 6 цифр с экрана смартфона!", "Enter all 6 digits from your phone screen!"),
    "wiz_searching": ("Ищем смартфон в сети и подключаем...", "Searching for phone on network and connecting..."),
    "wiz_snap_plugs": ("⚠ Snap: выполните: sudo snap connect phone-tray-mirror:{plugs}", "⚠ Snap: run: sudo snap connect phone-tray-mirror:{plugs}"),
    "wiz_lang_btn": ("🌐 English", "🌐 Русский"),
}

def t(key):
    pair = STRINGS.get(key)
    if not pair:
        return key
    return pair[0] if is_ru() else pair[1]
