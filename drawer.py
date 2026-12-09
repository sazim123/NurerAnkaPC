# -*- coding: utf-8 -*-
"""drawer.py — স্ট্রোকগুলো মাউস দিয়ে আঁকে। F8 = পজ/চালু, Esc = বন্ধ।"""
import math
import time

import winmouse


def estimate(layers, speed, pen_ms):
    """আনুমানিক সময় (সেকেন্ড)"""
    length = 0.0
    n = 0
    for L in layers:
        for s in L.strokes:
            n += 1
            for i in range(1, len(s)):
                length += math.hypot(s[i][0] - s[i - 1][0], s[i][1] - s[i - 1][1])
    return length / max(1.0, speed) + n * (pen_ms * 2.7 / 1000.0 + 0.004)


def fmt_time(sec):
    sec = int(sec)
    return "%d মিনিট %02d সেকেন্ড" % (sec // 60, sec % 60) if sec >= 60 else "%d সেকেন্ড" % sec


class Drawer:
    def __init__(self, mouse, keys, status=None, progress=None, beep=None,
                 sleep=time.sleep, clock=time.perf_counter):
        self.mouse = mouse
        self.keys = keys
        self.status = status or (lambda t, c=None: None)
        self.progress = progress or (lambda d, t, eta: None)
        self.beep = beep or (lambda f, m: None)
        self.sleep = sleep
        self.clock = clock
        self.stop = False
        self.paused = False
        self._f8 = False
        self._last = 0.0

    # ---- কিবোর্ড
    def _poll(self, force=False):
        now = self.clock()
        if not force and now - self._last < 0.012:
            return
        self._last = now
        if self.keys.pressed(winmouse.VK_ESC):
            self.stop = True
        f8 = self.keys.pressed(winmouse.VK_F8)
        if f8 and not self._f8:
            self.paused = not self.paused
        self._f8 = f8

    def _wait_resume(self):
        while self.paused and not self.stop:
            self._poll(True)
            self.sleep(0.02)

    def _pace(self, due):
        while True:
            rem = due - self.clock()
            if rem <= 0:
                return
            if rem > 0.003:
                self.sleep(rem - 0.002)

    # ---- একটা স্ট্রোক
    def _points(self, st, ox, oy, step):
        out = []
        lx = ly = None
        x0, y0 = float(st[0][0]), float(st[0][1])
        seq = [(x0, y0)]
        for i in range(1, len(st)):
            ax, ay = seq[-1]
            bx, by = float(st[i][0]), float(st[i][1])
            d = math.hypot(bx - ax, by - ay)
            n = max(1, int(math.ceil(d / step)))
            for k in range(1, n + 1):
                seq.append((ax + (bx - ax) * k / n, ay + (by - ay) * k / n))
        for x, y in seq:
            ix, iy = int(round(x + ox)), int(round(y + oy))
            if (ix, iy) != (lx, ly):
                out.append((ix, iy))
                lx, ly = ix, iy
        return out

    def _stroke(self, st, ox, oy, speed, step, pen_s):
        return self._run_pts(self._points(st, ox, oy, step), speed, pen_s)

    def _run_pts(self, pts, speed, pen_s, post_s=None):
        """pen_s: ফ্রেম-ভিত্তিক অ্যাপ/গেম যেন কলম ওঠা-নামা ঠিকমতো ধরে — তাই প্রতিটা ধাপে বিরতি"""
        if post_s is None:
            post_s = pen_s
        m = self.mouse
        x0, y0 = pts[0]
        m.move(x0, y0)              # কলম ওপরে থাকা অবস্থায় যাওয়া
        self.sleep(pen_s)
        m.down()
        self.sleep(pen_s * 0.6)
        px, py = x0, y0
        due = self.clock()
        for x, y in pts[1:]:
            self._poll()
            if self.stop:
                m.up()
                return False
            if self.paused:
                m.up()
                self._wait_resume()
                if self.stop:
                    return False
                m.move(px, py)
                self.sleep(max(0.02, pen_s))
                m.down()
                self.sleep(pen_s * 0.6)
                due = self.clock()
            due += math.hypot(x - px, y - py) / speed
            self._pace(due)
            m.move(x, y)
            px, py = x, y
        self.sleep(pen_s * 0.5)     # শেষ বিন্দু যেন নথিভুক্ত হয়
        m.up()
        self.sleep(post_s * 0.6)    # ছাড়া যেন নথিভুক্ত হয়, তারপর সরবে
        return True

    def pen_test(self, x, y, delays, length, gap, speed=500.0):
        """পাশাপাশি ছোট দাগ; প্রতি দাগের আগের বিরতি আলাদা। কোথায় জোড়া-রেখা আসে তা দেখে বিরতি ঠিক করা যায়"""
        self.stop = False
        self.paused = False
        self._f8 = False
        self.mouse.up()
        ds = [d / 1000.0 for d in delays]
        try:
            for i, d in enumerate(ds):
                x0 = x + i * (length + gap)
                pts = [(x0, y), (x0 + length // 2, y), (x0 + length, y)]
                post = ds[i + 1] if i + 1 < len(ds) else d
                if not self._run_pts(pts, speed, d, post):
                    return False
            return True
        finally:
            self.mouse.up()

    # ---- সব স্তর
    def run(self, layers, ox, oy, speed=1200.0, step=2.0, pen_ms=45):
        self.stop = False
        self.paused = False
        self._f8 = False
        speed = max(50.0, float(speed))
        step = max(float(step), speed / 350.0)   # সেকেন্ডে ~৩৫০ ইভেন্টের বেশি নয়
        pen_s = max(0.0, pen_ms / 1000.0)
        total = sum(len(L.strokes) for L in layers)
        total_t = estimate(layers, speed, pen_ms)
        done = 0
        try:
            self.mouse.up()
            for L in layers:
                if L.ask:
                    r, g, b = L.color
                    self.status("🎨 রঙ বেছে নিন: #%02X%02X%02X — তারপর F8 চাপুন" % (r, g, b), L.color)
                    self.beep(1200, 150)
                    self.paused = True
                    self._wait_resume()
                    if self.stop:
                        return False
                    self.status("আঁকছে…  (F8 = পজ, Esc = বন্ধ)", L.color)
                for s in L.strokes:
                    self._poll()
                    if self.stop:
                        return False
                    if self.paused:
                        self.status("⏸ পজ — F8 চাপলে চালু হবে")
                        self._wait_resume()
                        if self.stop:
                            return False
                        self.status("আঁকছে…  (F8 = পজ, Esc = বন্ধ)", L.color)
                    if not self._stroke(s, ox, oy, speed, step, pen_s):
                        return False
                    done += 1
                    if done % 5 == 0 or done == total:
                        frac = done / float(total)
                        eta = max(0.0, total_t * (1.0 - frac))
                        self.progress(done, total, eta)
            return True
        finally:
            try:
                self.mouse.up()
            except Exception:
                pass
