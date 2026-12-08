# -*- coding: utf-8 -*-
"""winmouse.py — Windows-এ আসল মাউস/কিবোর্ড ইনপুট (SendInput)। অন্য সিস্টেমে টেস্টের জন্য ভুয়া ক্লাস।"""
import sys
import time
import ctypes

IS_WIN = sys.platform.startswith("win")
VK_F8 = 0x77
VK_ESC = 0x1B

if IS_WIN:
    from ctypes import wintypes

    user32 = ctypes.windll.user32

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    MOVE, LEFTDOWN, LEFTUP = 0x0001, 0x0002, 0x0004
    VIRTUALDESK, ABSOLUTE = 0x4000, 0x8000


def set_dpi_aware():
    """Tk তৈরির আগে ডাকতে হবে — যাতে স্ক্রিন পিক্সেল = আসল পিক্সেল হয়"""
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen():
    """(x, y, w, h) — সব মনিটর মিলিয়ে"""
    if not IS_WIN:
        return (0, 0, 1920, 1080)
    return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
            user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))


class Mouse:
    def __init__(self):
        self.vx, self.vy, self.vw, self.vh = virtual_screen()
        self._inp = INPUT()
        self._inp.type = 0  # INPUT_MOUSE

    def _send(self, flags, x=0, y=0):
        mi = self._inp.mi
        mi.dx = x
        mi.dy = y
        mi.mouseData = 0
        mi.dwFlags = flags
        mi.time = 0
        mi.dwExtraInfo = 0
        user32.SendInput(1, ctypes.byref(self._inp), ctypes.sizeof(INPUT))

    def move(self, x, y):
        nx = int(((x - self.vx) + 0.5) * 65535.0 / self.vw)
        ny = int(((y - self.vy) + 0.5) * 65535.0 / self.vh)
        self._send(MOVE | ABSOLUTE | VIRTUALDESK, nx, ny)

    def down(self):
        self._send(LEFTDOWN)

    def up(self):
        self._send(LEFTUP)


class Keys:
    def pressed(self, vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class FakeMouse:
    def __init__(self):
        self.events = []

    def move(self, x, y):
        self.events.append(("m", x, y))

    def down(self):
        self.events.append(("d",))

    def up(self):
        self.events.append(("u",))


class FakeKeys:
    def __init__(self):
        self.state = {}

    def pressed(self, vk):
        return self.state.get(vk, False)


def get_mouse():
    return Mouse() if IS_WIN else FakeMouse()


def get_keys():
    return Keys() if IS_WIN else FakeKeys()


def time_begin_period():
    if IS_WIN:
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
        except Exception:
            pass


def time_end_period():
    if IS_WIN:
        try:
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass


def beep(freq=800, ms=80):
    if not IS_WIN:
        return
    try:
        import winsound
        winsound.Beep(int(freq), int(ms))
    except Exception:
        pass


def click_through(widget):
    """টপলেভেল উইন্ডো যেন মাউস ক্লিক আটকায় না (শুধু দেখা যায়)"""
    if not IS_WIN:
        return
    try:
        widget.update_idletasks()
        hwnd = user32.GetParent(widget.winfo_id()) or widget.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80)
    except Exception:
        pass
