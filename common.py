"""Shared wire protocol + image helpers for payl0ad net."""
import ctypes
import io
import os
import socket
import struct
import time

from PIL import Image, ImageGrab

DEFAULT_PORT = 6767
MAX_FRAME = 8 * 1024 * 1024
SRCCOPY_CAPTURE = 0x00CC0020 | 0x40000000  # SRCCOPY | CAPTUREBLT

# Frame types: one byte tag + uint32 big-endian length + payload
T_CMD = b"C"      # server -> client: utf-8 command string
T_TEXT = b"R"     # client -> server: utf-8 status/reply
T_SCREEN = b"S"   # client -> server: desktop JPEG
T_CAM = b"W"      # client -> server: webcam JPEG
T_ACK = b"A"      # client -> server: screenshot upload result


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


class GdiGrabber:
    """Fast screen capture: one StretchBlt from the screen DC into the target bitmap.

    Resources are reused between frames; capture() returns a PIL image already
    scaled to the requested width. Falls back to PIL off Windows.
    """

    def __init__(self, target_width=1024):
        self.ok = False
        self.target_width = target_width
        self.state = None
        if os.name != "nt":
            return
        try:
            self.user32 = ctypes.windll.user32
            self.gdi32 = ctypes.windll.gdi32
            u, g = self.user32, self.gdi32
            u.GetDC.restype = ctypes.c_void_p
            u.GetDC.argtypes = [ctypes.c_void_p]
            u.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            g.CreateCompatibleDC.restype = ctypes.c_void_p
            g.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
            g.CreateCompatibleBitmap.restype = ctypes.c_void_p
            g.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
            g.SelectObject.restype = ctypes.c_void_p
            g.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            g.StretchBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
            g.SetStretchBltMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
            g.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                                    ctypes.c_uint32, ctypes.c_void_p,
                                    ctypes.POINTER(_BITMAPINFO), ctypes.c_uint32]
            g.DeleteObject.argtypes = [ctypes.c_void_p]
            g.DeleteDC.argtypes = [ctypes.c_void_p]
            self.ok = True
        except Exception:
            self.ok = False

    def _ensure(self, w, h):
        tw = min(self.target_width, w)
        th = max(int(h * tw / w), 1)
        st = self.state
        if st and st[0] == w and st[1] == h and st[2] == tw and st[3] == th:
            return st
        self.release()
        u, g = self.user32, self.gdi32
        hdc = u.GetDC(0)
        if not hdc:
            return None
        smdc = g.CreateCompatibleDC(hdc)
        sbmp = g.CreateCompatibleBitmap(hdc, tw, th)
        sold = g.SelectObject(smdc, sbmp)
        g.SetStretchBltMode(smdc, 3)  # COLORONCOLOR: ~1ms vs ~17ms HALFTONE
        buf = ctypes.create_string_buffer(tw * th * 4)
        self.state = (w, h, tw, th, hdc, smdc, sbmp, sold, buf)
        return self.state

    def release(self):
        st = self.state
        if not st:
            return
        w, h, tw, th, hdc, smdc, sbmp, sold, buf = st
        u, g = self.user32, self.gdi32
        try:
            g.SelectObject(smdc, sold)
            g.DeleteObject(sbmp)
            g.DeleteDC(smdc)
            u.ReleaseDC(0, hdc)
        except Exception:
            pass
        self.state = None

    def capture(self):
        if not self.ok:
            return None
        u, g = self.user32, self.gdi32
        if os.environ.get("PAYL0AD_ALL_SCREENS") == "1":
            x = u.GetSystemMetrics(76)
            y = u.GetSystemMetrics(77)
            w = u.GetSystemMetrics(78)
            h = u.GetSystemMetrics(79)
        else:
            # Primary monitor only: keeps the stream at 30fps; virtual desktop
            # doubles BitBlt pixels and drops to ~17.
            x, y = 0, 0
            w = u.GetSystemMetrics(0)
            h = u.GetSystemMetrics(1)
        if w <= 0 or h <= 0:
            return None
        st = self._ensure(w, h)
        if st is None:
            return None
        _, _, tw, th, hdc, smdc, sbmp, sold, buf = st
        if not g.StretchBlt(smdc, 0, 0, tw, th, hdc, x, y, w, h, SRCCOPY_CAPTURE):
            return None
        bi = _BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = tw
        bi.bmiHeader.biHeight = -th
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = 0
        if not g.GetDIBits(smdc, sbmp, 0, th, buf, ctypes.byref(bi), 0):
            return None
        return Image.frombuffer("RGB", (tw, th), buf.raw, "raw", "BGRX", 0, 1)


_GRABBER = GdiGrabber(1024)


def send_frame(sock, tag, payload):
    if not isinstance(payload, (bytes, bytearray)):
        payload = payload.encode("utf-8")
    sock.sendall(tag + struct.pack(">I", len(payload)) + payload)


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def recv_frame(sock):
    head = recv_exact(sock, 5)
    if head is None:
        return None
    tag = head[:1]
    (length,) = struct.unpack(">I", head[1:])
    if length > MAX_FRAME:
        return None
    payload = recv_exact(sock, length) if length else b""
    if payload is None:
        return None
    return tag, payload


def encode_jpeg(img, quality=55, max_width=1024):
    w, h = img.size
    if w > max_width:
        img = img.resize((max_width, int(h * max_width / w)), Image.BILINEAR)
    if img.mode != "RGB":
        img = img.convert("RGB")
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, subsampling=2)
    return out.getvalue()


def capture_desktop_jpeg(quality=55, max_width=1024):
    try:
        img = _GRABBER.capture()
        if img is None:
            img = ImageGrab.grab(all_screens=True)
        return encode_jpeg(img, quality, max_width)
    except Exception:
        return None


def capture_webcam_frame(cap, quality=60, max_width=960):
    ok, frame = cap.read()
    if not ok or frame is None:
        return None
    rgb = frame[:, :, ::-1]  # BGR -> RGB
    img = Image.fromarray(rgb)
    return encode_jpeg(img, quality, max_width)


def now_stamp():
    return time.strftime("%H:%M:%S")
