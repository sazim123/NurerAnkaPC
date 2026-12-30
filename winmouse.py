# -*- coding: utf-8 -*-
"""Windows-এ মাউস চালানো ও কী পড়া (ctypes; বাইরের কোনো লাইব্রেরি লাগে না)"""
import os
import sys
import time

import numpy as np

IS_WIN = sys.platform.startswith('win')

if IS_WIN:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_ABSOLUTE = 0x8000
    MOUSEEVENTF_VIRTUALDESK = 0x4000

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    def make_dpi_aware():
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass

    def fine_timer(on=True):
        try:
            if on:
                ctypes.windll.winmm.timeBeginPeriod(1)
            else:
                ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass

    def screen_size():
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    def grab_region(x, y, w, h):
        try:
            from PIL import ImageGrab
            im = ImageGrab.grab(bbox=(int(x), int(y), int(x + w), int(y + h)))
            return np.asarray(im.convert('RGB'))[:, :, ::-1].copy()
        except Exception:
            return None

    def grab_screen():
        sw_, sh_ = screen_size()
        return grab_region(0, 0, sw_, sh_)

    _VK = {'F8': 0x77, 'F4': 0x73, 'F6': 0x75, 'F7': 0x76, 'ESC': 0x1B}

    class Keys:
        def __init__(self):
            self._prev = {}

        def pressed(self, name):
            return bool(user32.GetAsyncKeyState(_VK[name]) & 0x8000)

        def edge(self, name):
            now = self.pressed(name)
            was = self._prev.get(name, False)
            self._prev[name] = now
            return now and not was

        def combo(self, mod, vk):
            for v, up in ((mod, 0), (vk, 0), (vk, 2), (mod, 2)):
                user32.keybd_event(v, user32.MapVirtualKeyW(v, 0), up, 0)
                time.sleep(0.03)

        def tap(self, ch):
            """একটা অক্ষর কী চাপে (স্ক্যানকোড সহ — গেমেও কাজ করে)"""
            vk = ord(ch.upper())
            scan = user32.MapVirtualKeyW(vk, 0)
            user32.keybd_event(vk, scan, 0x0008, 0)             # KEYEVENTF_SCANCODE
            time.sleep(0.05)
            user32.keybd_event(vk, scan, 0x0008 | 0x0002, 0)    # + KEYUP

    class Mouse:
        """mode: 'cursor' = SetCursorPos (ঠিক পিক্সেল), 'input' = SendInput absolute"""

        def __init__(self, mode='cursor'):
            self.mode = mode
            self.pid = os.getpid()
            self._vx = user32.GetSystemMetrics(76)
            self._vy = user32.GetSystemMetrics(77)
            self._vw = max(2, user32.GetSystemMetrics(78))
            self._vh = max(2, user32.GetSystemMetrics(79))
            self._down = False

        def _send(self, flags, dx=0, dy=0):
            inp = INPUT()
            inp.type = 0
            inp.u.mi = MOUSEINPUT(dx, dy, 0, flags, 0, 0)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

        def move(self, x, y):
            if self.mode == 'input':
                nx = int(65536 * (x - self._vx) // self._vw) + 1
                ny = int(65536 * (y - self._vy) // self._vh) + 1
                self._send(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny)
            else:
                user32.SetCursorPos(int(x), int(y))

        def down(self):
            self._send(MOUSEEVENTF_LEFTDOWN)
            self._down = True

        def up(self):
            if self._down:
                self._send(MOUSEEVENTF_LEFTUP)
                self._down = False

        def foreground(self):
            return int(user32.GetForegroundWindow() or 0)

        def grab(self, x, y, w, h):
            """স্ক্রিনের একটা অংশের ছবি (BGR numpy) — Pillow লাগে"""
            return grab_region(x, y, w, h)

        def is_own(self, hwnd):
            try:
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                return pid.value == self.pid
            except Exception:
                return False
else:
    def grab_region(x, y, w, h):
        return None

    def grab_screen():
        return None

    def make_dpi_aware():
        pass

    def fine_timer(on=True):
        pass

    def screen_size():
        return 1920, 1080

    class Keys:
        def pressed(self, name):
            return False

        def edge(self, name):
            return False

        def tap(self, ch):
            pass

    class Mouse:
        def __init__(self, mode='cursor'):
            raise RuntimeError("এই প্রোগ্রাম এখন শুধু Windows-এ মাউস চালাতে পারে")
