"""In-process H.264 decoder via ctypes (libavcodec.so.63 + libswscale.so.10).

Replaces the external `ffmpeg -f h264 -i pipe:0` subprocess.
Each packet from scrcpy v_sock is fed atomically via avcodec_send_packet,
so the first IDR is never truncated and we never see the green-band artifact.
"""
import ctypes
import ctypes.util

from PyQt6.QtGui import QImage

__all__ = ["H264Decoder"]

# --- Constants (stable across FFmpeg 4..9) ---
AV_CODEC_ID_H264 = 27
AV_PIX_FMT_YUV420P = 0
AV_PIX_FMT_RGBA = 26
SWS_BILINEAR = 2
AVERROR_EAGAIN = -11
AVERROR_EOF = -541478725

# --- ctypes structs (layout verified via C offsetof on this machine) ---
class AVFrame(ctypes.Structure):
    _fields_ = [
        ("data", ctypes.c_void_p * 8),
        ("linesize", ctypes.c_int * 8),
        ("_pad0", ctypes.c_uint8 * (96 - 64 - 32)),
        ("extended_data", ctypes.c_void_p),
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("_pad1", ctypes.c_uint8 * (116 - 108 - 4)),
        ("format", ctypes.c_int),
        ("_pad2", ctypes.c_uint8 * (136 - 116 - 4)),
        ("pts", ctypes.c_int64),
        # trailing fields unused; struct size not enforced (we never allocate via sizeof)
    ]


class AVPacket(ctypes.Structure):
    _fields_ = [
        ("buf", ctypes.c_void_p),          # 0
        ("pts", ctypes.c_int64),           # 8
        ("dts", ctypes.c_int64),           # 16
        ("data", ctypes.c_void_p),         # 24
        ("size", ctypes.c_int),            # 32
        # trailing fields unused
    ]


def _load_lib(name: str):
    import glob, os
    snap = os.environ.get("SNAP", "")
    search_dirs = []
    if snap:
        search_dirs.extend([
            os.path.join(snap, "usr", "lib", "x86_64-linux-gnu"),
            os.path.join(snap, "usr", "lib", "aarch64-linux-gnu"),
            os.path.join(snap, "usr", "lib"),
        ])
    search_dirs.extend(["/usr/lib", "/usr/lib/x86_64-linux-gnu", "/usr/local/lib"])
    for d in search_dirs:
        matches = sorted(glob.glob(os.path.join(d, f"lib{name}.so*")))
        for m in matches:
            if os.path.isfile(m):
                try:
                    return ctypes.CDLL(m)
                except OSError:
                    pass
    path = ctypes.util.find_library(name)
    if not path:
        raise RuntimeError(f"lib{name} not found")
    return ctypes.CDLL(path)


class H264Decoder:
    """Decodes raw H.264 Annex-B access units into QImage (RGBA8888).

    Usage:
        dec = H264Decoder()
        for pkt_bytes in stream:          # one v_sock packet = one AU
            for img in dec.decode(pkt_bytes):
                ...   # QImage ready for paint
        dec.close()

    Not thread-safe: use one instance per thread.
    """

    def __init__(self):
        self._avcodec = _load_lib("avcodec")
        self._avutil = _load_lib("avutil")
        self._swscale = _load_lib("swscale")

        # Signatures
        self._avcodec.avcodec_find_decoder.argtypes = [ctypes.c_int]
        self._avcodec.avcodec_find_decoder.restype = ctypes.c_void_p

        self._avcodec.avcodec_alloc_context3.argtypes = [ctypes.c_void_p]
        self._avcodec.avcodec_alloc_context3.restype = ctypes.c_void_p

        self._avcodec.avcodec_open2.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        self._avcodec.avcodec_open2.restype = ctypes.c_int

        self._avcodec.avcodec_send_packet.argtypes = [ctypes.c_void_p, ctypes.POINTER(AVPacket)]
        self._avcodec.avcodec_send_packet.restype = ctypes.c_int

        self._avcodec.avcodec_receive_frame.argtypes = [ctypes.c_void_p, ctypes.POINTER(AVFrame)]
        self._avcodec.avcodec_receive_frame.restype = ctypes.c_int

        self._avcodec.avcodec_free_context.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        self._avcodec.avcodec_free_context.restype = None

        self._avutil.av_frame_alloc.argtypes = []
        self._avutil.av_frame_alloc.restype = ctypes.POINTER(AVFrame)

        self._avutil.av_frame_unref.argtypes = [ctypes.POINTER(AVFrame)]
        self._avutil.av_frame_unref.restype = None

        self._avutil.av_frame_free.argtypes = [ctypes.POINTER(ctypes.POINTER(AVFrame))]
        self._avutil.av_frame_free.restype = None

        self._avcodec.av_packet_alloc.argtypes = []
        self._avcodec.av_packet_alloc.restype = ctypes.POINTER(AVPacket)

        self._avcodec.av_new_packet.argtypes = [ctypes.POINTER(AVPacket), ctypes.c_int]
        self._avcodec.av_new_packet.restype = ctypes.c_int

        self._avcodec.av_packet_unref.argtypes = [ctypes.POINTER(AVPacket)]
        self._avcodec.av_packet_unref.restype = None

        self._avcodec.av_packet_free.argtypes = [ctypes.POINTER(ctypes.POINTER(AVPacket))]
        self._avcodec.av_packet_free.restype = None

        self._swscale.sws_getContext.argtypes = [
            ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ]
        self._swscale.sws_getContext.restype = ctypes.c_void_p

        self._swscale.sws_scale.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int),
            ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int),
        ]
        self._swscale.sws_scale.restype = ctypes.c_int

        self._swscale.sws_freeContext.argtypes = [ctypes.c_void_p]
        self._swscale.sws_freeContext.restype = None

        # Init codec
        codec = self._avcodec.avcodec_find_decoder(AV_CODEC_ID_H264)
        if not codec:
            raise RuntimeError("H.264 decoder not found in libavcodec")
        self._codec = codec
        self._ctx = self._avcodec.avcodec_alloc_context3(codec)
        if not self._ctx:
            raise RuntimeError("avcodec_alloc_context3 failed")
        ret = self._avcodec.avcodec_open2(self._ctx, codec, None)
        if ret < 0:
            self._avcodec.avcodec_free_context(ctypes.byref(ctypes.c_void_p(self._ctx)))
            raise RuntimeError(f"avcodec_open2 failed: {ret}")

        self._frame = self._avutil.av_frame_alloc()
        self._pkt = self._avcodec.av_packet_alloc()
        if not self._frame or not self._pkt:
            raise RuntimeError("alloc frame/packet failed")

        # sws cache
        self._sws = None
        self._sws_key = None      # (w, h, src_fmt)
        self._rgba_buf = None
        self._rgba_w = 0
        self._rgba_h = 0

    # ---- internals ----
    def _ensure_sws(self, w, h, src_fmt):
        key = (w, h, src_fmt)
        if self._sws is not None and self._sws_key == key:
            return
        if self._sws is not None:
            self._swscale.sws_freeContext(self._sws)
        self._sws = self._swscale.sws_getContext(
            w, h, src_fmt, w, h, AV_PIX_FMT_RGBA, SWS_BILINEAR, None, None, None
        )
        if not self._sws:
            raise RuntimeError(f"sws_getContext failed for {w}x{h} fmt={src_fmt}")
        self._sws_key = key
        # (re)alloc RGBA buffer
        self._rgba_buf = ctypes.create_string_buffer(w * h * 4)
        self._rgba_w, self._rgba_h = w, h

    def _frame_to_qimage(self) -> QImage:
        fr = self._frame.contents
        w, h, fmt = fr.width, fr.height, fr.format
        if w <= 0 or h <= 0:
            return None
        self._ensure_sws(w, h, fmt)

        src_data = (ctypes.c_void_p * 4)()
        src_lines = (ctypes.c_int * 4)()
        for i in range(4):
            src_data[i] = fr.data[i]
            src_lines[i] = fr.linesize[i]

        dst_data = (ctypes.c_void_p * 4)()
        dst_lines = (ctypes.c_int * 4)()
        dst_data[0] = ctypes.cast(self._rgba_buf, ctypes.c_void_p)
        dst_lines[0] = w * 4

        self._swscale.sws_scale(self._sws, src_data, src_lines, 0, h, dst_data, dst_lines)

        addr = ctypes.addressof(self._rgba_buf)
        raw = ctypes.string_at(addr, w * h * 4)
        img = QImage(raw, w, h, w * 4, QImage.Format.Format_RGBA8888)
        return img.copy() if not img.isNull() else None

    # ---- public ----
    def decode(self, data: bytes):
        """Feed one H.264 access unit (Annex-B). Returns list[QImage] (usually 0 or 1)."""
        if not data:
            return []
        n = len(data)
        ret = self._avcodec.av_new_packet(self._pkt, n)
        if ret < 0:
            return []
        try:
            ctypes.memmove(self._pkt.contents.data, data, n)
            ret = self._avcodec.avcodec_send_packet(self._ctx, self._pkt)
            if ret < 0 and ret != AVERROR_EAGAIN:
                return []
        finally:
            self._avcodec.av_packet_unref(self._pkt)

        out = []
        while True:
            ret = self._avcodec.avcodec_receive_frame(self._ctx, self._frame)
            if ret == AVERROR_EAGAIN or ret == AVERROR_EOF:
                break
            if ret < 0:
                break
            img = self._frame_to_qimage()
            self._avutil.av_frame_unref(self._frame)
            if img is not None and not img.isNull():
                out.append(img)
        return out

    def close(self):
        try:
            if self._sws is not None:
                self._swscale.sws_freeContext(self._sws)
                self._sws = None
            if self._pkt is not None:
                p = self._pkt
                self._avcodec.av_packet_free(ctypes.byref(p))
                self._pkt = None
            if self._frame is not None:
                f = self._frame
                self._avutil.av_frame_free(ctypes.byref(f))
                self._frame = None
            if self._ctx is not None:
                c = ctypes.c_void_p(self._ctx)
                self._avcodec.avcodec_free_context(ctypes.byref(c))
                self._ctx = None
        except Exception:
            pass

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
