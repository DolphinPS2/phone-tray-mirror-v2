import concurrent.futures
import json
import os
import random
import re
import socket
import string
import subprocess
import time
import qrcode

CONFIG_DIR = os.path.expanduser("~/.config/phone-tray-mirror")
DEVICES_FILE = os.path.join(CONFIG_DIR, "devices.json")

def ensure_config():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(DEVICES_FILE):
        with open(DEVICES_FILE, "w") as f:
            json.dump({"active_id": "", "devices": {}}, f, indent=2)

def load_devices():
    ensure_config()
    with open(DEVICES_FILE) as f:
        return json.load(f)

def save_devices(data):
    ensure_config()
    with open(DEVICES_FILE, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def generate_pairing_session():
    suffix = "".join(random.choices(string.ascii_letters + string.digits, k=8))
    service_name = f"studio-{suffix}"
    password = "".join(random.choices(string.digits, k=6))
    qr_payload = f"WIFI:T:ADB;S:{service_name};P:{password};;"
    img = qrcode.make(qr_payload)
    qr_path = "/tmp/phone-tray-qr.png"
    img.save(qr_path)
    return service_name, password, qr_path

_MAC_RE = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", re.IGNORECASE)
_IPV4_RE = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")

def get_lan_neighbors():
    # Читаем ARP-таблицу ядра Linux (IP -> MAC) — работает мгновенно без mDNS
    neighbors = {}
    try:
        out = subprocess.check_output(["ip", "neigh"], text=True, timeout=2)
        for line in out.splitlines():
            parts = line.split()
            if not parts or parts[-1] in ("FAILED", "INCOMPLETE"):
                continue
            if not _IPV4_RE.match(parts[0]):
                continue
            m = _MAC_RE.search(line)
            if m:
                neighbors[parts[0]] = m.group(0).lower()
    except Exception:
        pass
    return neighbors

ADB_PORT_RANGE = range(35000, 50001)

def _check_port(ip_port):
    ip, port = ip_port
    try:
        with socket.create_connection((ip, port), timeout=0.15):
            return (ip, port)
    except Exception:
        return None

def find_open_adb_ports(target_ips, include_5555=True):
    candidates = []
    for ip in target_ips:
        if include_5555:
            candidates.append((ip, 5555))
        for p in ADB_PORT_RANGE:
            candidates.append((ip, p))
    found = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=128) as ex:
        for res in ex.map(_check_port, candidates):
            if res:
                found.append(res)
    return found

def scan_mdns_services(service_type):
    results = []
    try:
        out = subprocess.check_output(
            ["avahi-browse", "-rpt", service_type],
            stderr=subprocess.DEVNULL, text=True, timeout=2
        )
        for line in out.splitlines():
            if line.startswith("="):
                parts = line.split(";")
                if len(parts) >= 9 and "." in parts[7]:
                    results.append((parts[3], parts[7], parts[8]))
    except Exception:
        pass
    return results

def get_device_metadata(serial):
    def prop(cmd):
        try:
            return subprocess.check_output(
                ["adb", "-s", serial, "shell"] + cmd,
                stderr=subprocess.DEVNULL, text=True, timeout=3
            ).strip()
        except Exception:
            return ""

    name = prop(["getprop", "ro.product.marketname"])
    if not name:
        name = prop(["settings", "get", "global", "device_name"])
    if not name or name == "null":
        name = prop(["getprop", "ro.product.model"]) or "Android Device"

    wm = prop(["wm", "size"])
    m = re.findall(r"(\d+)x(\d+)", wm)
    pw, ph = (int(m[-1][0]), int(m[-1][1])) if m else (1080, 1920)
    if pw > ph:
        pw, ph = ph, pw

    hw_id = prop(["settings", "get", "secure", "android_id"]) or serial
    return name, pw, ph, hw_id

def register_connected_device(serial, mdns_prefix=""):
    name, pw, ph, hw_id = get_device_metadata(serial)
    ip = serial.split(":")[0] if ":" in serial else ""
    mac = get_lan_neighbors().get(ip, "")
    data = load_devices()
    data["devices"][hw_id] = {
        "name": name,
        "pw": pw,
        "ph": ph,
        "last_ip": ip,
        "mac": mac,
        "mdns_prefix": mdns_prefix,
        "last_seen": int(time.time())
    }
    data["active_id"] = hw_id
    save_devices(data)
    return hw_id, name

def try_pair_from_mdns(expected_service, password):
  try:
    # 1. Пробуем через mDNS (если роутер пропускает мультикаст)
    for inst, ip, port in scan_mdns_services("_adb-tls-pairing._tcp"):
        if expected_service in inst:
            res = subprocess.run(["adb", "pair", f"{ip}:{port}", password], capture_output=True, text=True, timeout=4)
            if res.returncode == 0 and "Successfully paired" in res.stdout:
                time.sleep(0.8)
                for c_inst, c_ip, c_port in scan_mdns_services("_adb-tls-connect._tcp"):
                    if c_ip == ip:
                        subprocess.run(["adb", "connect", f"{c_ip}:{c_port}"], capture_output=True)
                        return register_connected_device(f"{c_ip}:{c_port}", c_inst.split("-")[1] if "-" in c_inst else "")

    # 2. Fallback для роутеров без mDNS: быстрый параллельный скан соседей по ARP
    neighbors = get_lan_neighbors()
    if neighbors:
        open_ports = find_open_adb_ports(list(neighbors.keys()), include_5555=False)
        for ip, port in open_ports:
            res = subprocess.run(["adb", "pair", f"{ip}:{port}", password], capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and "Successfully paired" in res.stdout:
                time.sleep(1.0)
                conn_ports = find_open_adb_ports([ip], include_5555=True)
                for c_ip, c_port in conn_ports:
                    c_res = subprocess.run(["adb", "connect", f"{c_ip}:{c_port}"], capture_output=True, text=True, timeout=3)
                    if "connected" in c_res.stdout:
                        return register_connected_device(f"{c_ip}:{c_port}", "")
  except Exception:
    pass
  return None

_USB_TRIED = set()

def provision_usb_devices(force=False):
    print('DEBUG: provision_usb_devices() started')
    try:
        out = subprocess.check_output(["adb", "devices"], text=True, timeout=3)
        lines = [l.strip() for l in out.splitlines()[1:] if "\tdevice" in l]
        present = {l.split("\t")[0].strip() for l in lines}
        print(f"DEBUG: adb devices present={present}")
        _USB_TRIED.intersection_update(present)

        for serial in present:
            if ":" not in serial and "._adb-" not in serial:
                if serial in _USB_TRIED and not force:
                    print(f"DEBUG: {serial} already tried")
                    continue

                # 1. Если в adb devices уже есть беспроводной TLS-канал для этого серийника — берём его сразу
                tls_match = next((s for s in present if s.startswith(f"adb-{serial}-")), "")
                if tls_match:
                    res = register_connected_device(tls_match, serial)
                    _USB_TRIED.add(serial)
                    return res

                # 2. Получаем данные устройства ДО отключения кабеля
                name, pw, ph, hw_id = get_device_metadata(serial)

                # 3. Узнаем Wi-Fi IP телефона (ПОКА КАБЕЛЬ РАБОТАЕТ)
                ip = ""
                try:
                    ip_out = subprocess.check_output(
                        ["adb", "-s", serial, "shell", "ip", "route"],
                        stderr=subprocess.DEVNULL, text=True, timeout=3
                    )
                    m = re.search(r"src\s+(\d+\.\d+\.\d+\.\d+)", ip_out)
                    if m:
                        ip = m.group(1)
                except Exception:
                    pass
                mac = get_lan_neighbors().get(ip, "")

                # 3. Включаем Wi-Fi ADB (tcpip 5555)
                print(f"DEBUG: running adb tcpip 5555 for {serial}")
                try:
                    subprocess.run(["adb", "-s", serial, "tcpip", "5555"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                    time.sleep(1.5) # Ждем перезапуска adbd на телефоне
                except Exception:
                    pass

                if ip:
                    # Принудительно подключаемся по Wi-Fi (после tcpip 5555)
                    try:
                        print(f"DEBUG: running adb connect {ip}:5555")
                        subprocess.run(["adb", "connect", f"{ip}:5555"], capture_output=True, text=True, timeout=3)
                        time.sleep(1)
                    except Exception:
                        pass
                    data = load_devices()
                    data["devices"][hw_id] = {
                        "name": name,
                        "pw": pw,
                        "ph": ph,
                        "last_ip": ip,
                        "mac": mac,
                        "mdns_prefix": serial,
                        "last_seen": int(time.time())
                    }
                    data["active_id"] = hw_id
                    save_devices(data)
                    _USB_TRIED.add(serial)
                    return hw_id, name

                # 3. Регистрируем напрямую по USB-серийнику (работает мгновенно без сброса интерфейса)
                res = register_connected_device(serial, serial)
                _USB_TRIED.add(serial)
                return res
    except Exception:
        pass
    return None

def resolve_endpoint(hw_id):
    data = load_devices()
    dev = data.get("devices", {}).get(hw_id)
    if not dev:
        return None
    prefix = dev.get("mdns_prefix", "")
    last_ip = dev.get("last_ip", "")
    saved_mac = dev.get("mac", "")

    # 0. Проверяем уже активные подключения в adb devices (TLS, IP:5555 или USB)
    try:
        devs_out = subprocess.check_output(["adb", "devices"], text=True, timeout=2)
        active = [l.split("\t")[0].strip() for l in devs_out.splitlines()[1:] if "\tdevice" in l]
        if prefix:
            for s in active:
                if s.startswith(f"adb-{prefix}-"):
                    return s, dev
        if last_ip and f"{last_ip}:5555" in active:
            return f"{last_ip}:5555", dev
        if prefix and prefix in active:
            return prefix, dev
    except Exception:
        pass

    # 1. mDNS поиск
    for inst, ip, port in scan_mdns_services("_adb-tls-connect._tcp"):
        if (prefix and prefix in inst) or (last_ip and ip == last_ip):
            dev["last_ip"] = ip
            save_devices(data)
            return f"{ip}:{port}", dev

    # 2. Поиск по неизменному MAC-адресу в ARP-таблице
    neighbors = get_lan_neighbors()
    target_ip = last_ip
    if saved_mac:
        for ip, mac in neighbors.items():
            if mac == saved_mac:
                target_ip = ip
                break

    if target_ip:
        for ip, port in find_open_adb_ports([target_ip], include_5555=True):
            res = subprocess.run(["adb", "connect", f"{ip}:{port}"], capture_output=True, text=True, timeout=3)
            if "connected" in res.stdout:
                dev["last_ip"] = ip
                save_devices(data)
                return f"{ip}:{port}", dev
    return None
