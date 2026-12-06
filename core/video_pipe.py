import os, random, socket, struct, subprocess, threading, time
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

from core.h264_decoder import H264Decoder

def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return b""
        buf.extend(chunk)
    return bytes(buf)

class ScrcpyVideoPipe(QThread):
    frame_ready = pyqtSignal(QImage)
    resolution_changed = pyqtSignal(int, int)
    stream_stopped = pyqtSignal(str)
    restart_requested = pyqtSignal(str)

    def __init__(self, serial: str, max_size: int = 1280, max_fps: int = 30, stay_awake: bool = False):
        super().__init__()
        self.serial = serial
        self.max_size = max_size
        self.stay_awake = stay_awake
        self.stay_awake = stay_awake
        self._stop_flag = False
        self.server_proc = None
        self._decoder = None
        self.srv_sock = None
        self.v_sock = None
        self.c_sock = None
        self._ctrl_lock = threading.Lock()
        self.scid = ""
        self.stream_w = 0
        self.stream_h = 0

    def _detect_scrcpy_ver(self) -> str:
        try:
            out = subprocess.check_output(["scrcpy", "--version"], text=True, timeout=2)
            for tok in out.split():
                if tok[0].isdigit() and "." in tok:
                    return tok
        except Exception:
            pass
        return "3.3.4"

    def _find_server_jar(self) -> str:
        env_p = os.environ.get("SCRCPY_SERVER_PATH", "")
        if env_p and os.path.exists(env_p):
            return env_p
        snap = os.environ.get("SNAP", "")
        for c in (
            os.path.join(snap, "opt", "scrcpy", "scrcpy-server") if snap else "",
            os.path.expanduser("~/.local/share/phone-tray-mirror/scrcpy-bin/scrcpy-server"),
            "/usr/share/scrcpy/scrcpy-server",
            "/usr/local/share/scrcpy/scrcpy-server",
        ):
            if c and os.path.exists(c):
                return c
        return "/usr/share/scrcpy/scrcpy-server"

    def _close_client_socks(self):
        """Soft close: only v_sock + c_sock. Keep srv_sock, reverse, server_proc alive
        so app_process can reconnect on the same port after rotation."""
        for s in (self.v_sock, self.c_sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass
        self.v_sock = self.c_sock = None
        if self._decoder:
            try:
                self._decoder.close()
            except Exception:
                pass
            self._decoder = None

    def _close_session(self):
        # Kill leftover scrcpy-server processes on device — otherwise old Java
        # procs pile up, hold reverse ports, and new accept() times out.
        try:
            subprocess.run(["adb", "-s", self.serial, "shell", "pkill", "-f", "scrcpy-server.jar"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1)
        except Exception:
            pass
        try:
            subprocess.run(["adb", "-s", self.serial, "reverse", "--remove-all"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1)
        except Exception:
            pass
        import time as _t; _t.sleep(0.4)
        for s in (self.v_sock, self.c_sock, self.srv_sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass
        self.v_sock = self.c_sock = self.srv_sock = None
        if self.server_proc and self.server_proc.poll() is None:
            try:
                self.server_proc.kill()
                self.server_proc.wait(timeout=1)
            except Exception:
                pass
        self.server_proc = None
        if self._decoder:
            try:
                self._decoder.close()
            except Exception:
                pass
            self._decoder = None
        if self.scid:
            try:
                subprocess.run(["adb", "-s", self.serial, "reverse", "--remove", f"localabstract:scrcpy_{self.scid}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
            except Exception:
                pass
            self.scid = ""

    def _read_new_header(self):
        """Read 64B device name + 16B codec header from freshly accepted v_sock."""
        if not _recv_exact(self.v_sock, 64):
            raise RuntimeError("no device header")
        codec_hdr = _recv_exact(self.v_sock, 16)
        if len(codec_hdr) < 16:
            raise RuntimeError("no codec header")
        _, _, w, h = struct.unpack(">IIII", codec_hdr)
        return w, h

    def stop(self):
        self._stop_flag = True
        for sock_attr in ("v_sock", "c_sock", "srv_sock"):
            sk = getattr(self, sock_attr, None)
            if sk:
                try:
                    sk.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                try:
                    sk.close()
                except Exception:
                    pass
                setattr(self, sock_attr, None)
        if self.server_proc and self.server_proc.poll() is None:
            try:
                self.server_proc.kill()
            except Exception:
                pass

    def _send_ctrl(self, payload: bytes):
        if not self.c_sock:
            return
        with self._ctrl_lock:
            try:
                self.c_sock.sendall(payload)
            except Exception as e:
                import sys; sys.stderr.write(f"[ctrl] send failed: {e}\n"); sys.stderr.flush()

    def send_touch(self, action: int, nx: float, ny: float):
        if not self.stream_w or not self.stream_h:
            return
        x = max(0, min(self.stream_w - 1, int(nx * self.stream_w)))
        y = max(0, min(self.stream_h - 1, int(ny * self.stream_h)))
        pressure = 0xFFFF if action in (0, 2) else 0
        buttons = 1 if action in (0, 2) else 0
        self._send_ctrl(struct.pack(">BBqiiHHHII", 2, action, -1, x, y, self.stream_w, self.stream_h, pressure, 1, buttons))

    def send_tap(self, nx: float, ny: float):
        self.send_touch(0, nx, ny)
        self.send_touch(1, nx, ny)

    def send_swipe(self, nx1: float, ny1: float, nx2: float, ny2: float, duration_ms: int = 160):
        def _worker():
            steps = max(4, min(15, duration_ms // 16))
            self.send_touch(0, nx1, ny1)
            for i in range(1, steps + 1):
                t = i / steps
                self.send_touch(2, nx1 + (nx2 - nx1) * t, ny1 + (ny2 - ny1) * t)
                time.sleep(0.012)
            self.send_touch(1, nx2, ny2)
        threading.Thread(target=_worker, daemon=True).start()

    def send_keyevent(self, keycode: int):
        for act in (0, 1):
            self._send_ctrl(struct.pack(">BBiii", 0, act, keycode, 0, 0))

    def run(self):
        jar = self._find_server_jar()
        if not os.path.exists(jar):
            self.stream_stopped.emit("scrcpy-server not found")
            return
        try:
            subprocess.run(["adb", "-s", self.serial, "push", jar, "/data/local/tmp/scrcpy-server.jar"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=5)
        except Exception as e:
            self.stream_stopped.emit(str(e))
            return

        while not self._stop_flag:
            try:
                self.scid = f"{random.randint(1, 0x7fffffff):08x}"
                self.srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.srv_sock.bind(("127.0.0.1", 0))
                self.srv_sock.listen(2)
                subprocess.run(["adb", "-s", self.serial, "reverse", f"localabstract:scrcpy_{self.scid}", f"tcp:{self.srv_sock.getsockname()[1]}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=3)
                self.server_proc = subprocess.Popen(
                    ["adb", "-s", self.serial, "shell", f"CLASSPATH=/data/local/tmp/scrcpy-server.jar app_process / com.genymobile.scrcpy.Server {self._detect_scrcpy_ver()} scid={self.scid} log_level=info audio=false max_size={self.max_size}" + (" stay_awake=true" if self.stay_awake else "")],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                import sys as _sys
                _sys.stderr.write(f"[pipe] Popen pid={self.server_proc.pid} scid={self.scid} port={self.srv_sock.getsockname()[1]}\n"); _sys.stderr.flush()
                self.srv_sock.settimeout(5.0)
                _sys.stderr.write("[pipe] waiting v_sock...\n"); _sys.stderr.flush()
                try:
                    self.v_sock, _ = self.srv_sock.accept()
                except socket.timeout:
                    _sys.stderr.write("[pipe] accept TIMEOUT (5s), server didn't connect\n"); _sys.stderr.flush()
                    raise
                _sys.stderr.write("[pipe] v_sock OK, waiting c_sock...\n"); _sys.stderr.flush()
                self.c_sock, _ = self.srv_sock.accept()
                self.v_sock.settimeout(None)
                _sys.stderr.write("[pipe] c_sock OK\n"); _sys.stderr.flush()

                if not _recv_exact(self.v_sock, 64):
                    raise RuntimeError("no device header")
                codec_hdr = _recv_exact(self.v_sock, 12)
                if len(codec_hdr) < 12:
                    raise RuntimeError("no codec header")
                _, w, h = struct.unpack(">III", codec_hdr)
                if w <= 0 or w > 16384 or h <= 0 or h > 16384:
                    extra = _recv_exact(self.v_sock, 4)
                    if len(extra) < 4:
                        raise RuntimeError("no codec header ext")
                    w = h
                    h = struct.unpack(">I", extra)[0]
                self.stream_w, self.stream_h = w, h
                import sys; sys.stderr.write(f"[pipe] HEADER {w}x{h}\n"); sys.stderr.flush()
                self.resolution_changed.emit(w, h)

                self._decoder = H264Decoder()
                got_first_frame = False

                while not self._stop_flag and self.v_sock:
                    try:
                        hdr = _recv_exact(self.v_sock, 12)
                    except socket.timeout:
                        break
                    if len(hdr) < 12:
                        break
                    pts_flags, sz = struct.unpack(">QI", hdr)
                    if sz <= 0 or sz > 16_000_000:
                        break
                    try:
                        data = _recv_exact(self.v_sock, sz)
                    except socket.timeout:
                        break
                    if len(data) < sz:
                        break

                    # CONFIG packet (bit 63): codec reconfiguration signal (rotation, etc).
                    # Server closes v_sock after this and reopens with a fresh header
                    # at the new resolution. Skip decode — just reset and reconnect.
                    if pts_flags & (1 << 63):
                        if not got_first_frame:
                            for _ in self._decoder.decode(data):
                                pass
                            continue
                        import sys
                        sys.stderr.write("[pipe] CONFIG -> emit restart_requested\n"); sys.stderr.flush()
                        self.restart_requested.emit("rotation")
                        self._close_session()
                        return

                    for img in self._decoder.decode(data):
                        got_first_frame = True
                        iw, ih = img.width(), img.height()
                        if (iw, ih) != (self.stream_w, self.stream_h):
                            self.stream_w, self.stream_h = iw, ih
                            sys.stderr.write(f"[pipe] res {iw}x{ih}\n"); sys.stderr.flush()
                            self.resolution_changed.emit(iw, ih)
                        self.frame_ready.emit(img)
            except Exception as e:
                if not self._stop_flag and self.stream_w == 0:
                    self._close_session()
                    self.stream_stopped.emit(str(e))
                    return
            import sys; sys.stderr.write("[pipe] reconnect\n"); sys.stderr.flush()
            self._close_session()
            if not self._stop_flag:
                time.sleep(0.15)
