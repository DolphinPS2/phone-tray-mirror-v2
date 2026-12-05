import io, json, os, re, shutil, subprocess, tarfile, urllib.request, zipfile

USER_BIN_DIR = os.path.expanduser("~/.local/share/phone-tray-mirror/scrcpy-bin")

def _ver(bin_path, arg, pat):
    try:
        out = subprocess.check_output([bin_path, arg], text=True, timeout=2)
        m = re.search(pat, out)
        return int(m.group(1)) if m else 0
    except Exception:
        return 0

def bootstrap_modern_adb():
    os.makedirs(USER_BIN_DIR, exist_ok=True)
    if USER_BIN_DIR not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{USER_BIN_DIR}:{os.environ.get('PATH', '')}"
    if _ver(os.path.join(USER_BIN_DIR, "adb"), "version", r"Version\s+(\d+)\.") >= 31: return
    if _ver(shutil.which("adb") or "", "version", r"Version\s+(\d+)\.") >= 31: return
    zp = "/tmp/pt-modern-adb.zip"
    try:
        urllib.request.urlretrieve("https://" + "dl.google." + "com/android/repository/platform-tools-latest-linux.zip", zp)
        with zipfile.ZipFile(zp, "r") as zf:
            for m in ("platform-tools/adb", "platform-tools/lib64/libc++.so"):
                if m in zf.namelist():
                    dst = os.path.join(USER_BIN_DIR, os.path.basename(m))
                    open(dst, "wb").write(zf.open(m).read()); os.chmod(dst, 0o755)
        subprocess.run(["pkill", "-9", "adb"], stderr=subprocess.DEVNULL)
    except Exception: pass
    finally:
        if os.path.exists(zp): os.remove(zp)

def bootstrap_modern_scrcpy():
    os.makedirs(USER_BIN_DIR, exist_ok=True)
    if USER_BIN_DIR not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{USER_BIN_DIR}:{os.environ.get('PATH', '')}"
    for base in (os.path.join(os.environ.get("SNAP", ""), "opt", "scrcpy") if os.environ.get("SNAP") else "", USER_BIN_DIR):
        sc, sv = os.path.join(base, "scrcpy"), os.path.join(base, "scrcpy-server")
        if base and _ver(sc, "--version", r"scrcpy\s+(\d+)\.") >= 2:
            if os.path.exists(sv): os.environ["SCRCPY_SERVER_PATH"] = sv
            return
    if _ver(shutil.which("scrcpy") or "", "--version", r"scrcpy\s+(\d+)\.") >= 2: return
    try:
        req = urllib.request.Request("https://" + "api.github." + "com/repos/Genymobile/scrcpy/releases/latest", headers={"User-Agent": "PTM/3.1.2"})
        data = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        url = next(a["browser_download_url"] for a in data.get("assets", []) if "linux-x86_64" in a.get("name", "") and a.get("name", "").endswith(".tar.gz"))
        raw = urllib.request.urlopen(url, timeout=30).read()
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
            for m in tf.getmembers():
                if m.isfile(): m.name = os.path.basename(m.name); tf.extract(m, USER_BIN_DIR)
        os.chmod(os.path.join(USER_BIN_DIR, "scrcpy"), 0o755)
        if os.path.exists(os.path.join(USER_BIN_DIR, "scrcpy-server")): os.environ["SCRCPY_SERVER_PATH"] = os.path.join(USER_BIN_DIR, "scrcpy-server")
    except Exception: pass

def get_missing_snap_plugs():
    if not os.environ.get("SNAP") or not shutil.which("snapctl"): return []
    return [p for p in ("avahi-observe", "raw-usb") if subprocess.run(["snapctl", "is-connected", p], capture_output=True).returncode != 0]
