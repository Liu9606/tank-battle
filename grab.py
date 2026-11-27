# -*- coding: utf-8 -*-
"""按窗口标题截取 pygame 窗口（自动处理 DPI 与遮挡）"""
import ctypes
import ctypes.wintypes as wt
import sys

try:
    ctypes.windll.shcore.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

u32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32

target = sys.argv[1] if len(sys.argv) > 1 else "坦克大战 Tank Battle"
outfile = sys.argv[2] if len(sys.argv) > 2 else "shot.png"

found = []


def cb(hwnd, _):
    if not u32.IsWindowVisible(hwnd):
        return True
    n = u32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return True
    buf = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(hwnd, buf, n + 1)
    if target in buf.value:
        cls = ctypes.create_unicode_buffer(256)
        u32.GetClassNameW(hwnd, cls, 256)
        found.append((hwnd, buf.value, cls.value))
    return True


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
u32.EnumWindows(WNDENUMPROC(cb), 0)

if not found:
    print("未找到窗口: %s" % target)
    sys.exit(1)

hwnd, title, cls = found[0]

# 用 DwmGetWindowAttribute 拿真实边界（不受阴影/DPI 影响）
class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG),
                ("right", wt.LONG), ("bottom", wt.LONG)]


r = RECT()
dwm = ctypes.windll.dwmapi
dwm.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r))

# 移到左上角，避免被别的窗口遮挡
u32.SetWindowPos(hwnd, 0, 20, 20, 0, 0, 0x0001 | 0x0010)
ctypes.windll.user32.SetForegroundWindow(hwnd)
import time

time.sleep(0.6)

r = RECT()
dwm.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r))
w = r.right - r.left
h = r.bottom - r.top
print("窗口 %r class=%s hwnd=%d bounds=(%d,%d) %dx%d"
      % (title, cls, hwnd, r.left, r.top, w, h))

hdc_screen = u32.GetDC(0)
hdc_mem = g32.CreateCompatibleDC(hdc_screen)
hbm = g32.CreateCompatibleBitmap(hdc_screen, w, h)
g32.SelectObject(hdc_mem, hbm)
g32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, r.left, r.top, 0x00CC0020)

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


bi = BITMAPINFOHEADER()
bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
bi.biWidth = w
bi.biHeight = -h
bi.biPlanes = 1
bi.biBitCount = 32
bi.biCompression = 0

buf = ctypes.create_string_buffer(w * h * 4)
g32.GetDIBits(hdc_mem, hbm, 0, h, buf, ctypes.byref(bi), 0)

from PIL import Image

img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1)
img.convert("RGB").save(outfile)
print("已保存 %s" % outfile)

g32.DeleteObject(hbm)
g32.DeleteDC(hdc_mem)
u32.ReleaseDC(0, hdc_screen)
