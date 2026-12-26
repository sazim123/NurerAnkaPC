# -*- coding: utf-8 -*-
"""মাউস দিয়ে আঁকার লুপ — প্ল্যাটফর্ম-নিরপেক্ষ (মাউস/কী অবজেক্ট বাইরে থেকে আসে)

গেম/অ্যাপ প্রতি ফ্রেমে মাউসের জায়গা পড়ে। তাই:
  * জায়গায় পৌঁছে অপেক্ষা করে তবেই কলম নামে          (hold)
  * শেষ বিন্দুতে অপেক্ষা করে তবেই কলম ওঠে              (hold)
  * কলম তোলার পর অন্তত off_ms (ডিফল্ট ১ সেকেন্ড) অপেক্ষা করে তবেই অন্য জায়গায় যায়
  * ঘন ভরাটের সারি দ্রুত, সরু লাইন/আউটলাইন ধীরে আঁকে
  * আঁকা শেষে স্ক্রিন দেখে ফাঁকা অংশ খুঁজে আবার কালি করে (যাচাই)
"""
import math
import time

import numpy as np

import engine


def precise_sleep(sec):
    if sec <= 0:
        return
    end = time.perf_counter() + sec
    if sec > 0.003:
        time.sleep(sec - 0.0015)
    while time.perf_counter() < end:
        pass


TOOL_KEYS = {'brush': 'B', 'fill': 'G'}


class Painter:
    """
    stages: [{'kind':'draw'|'click', 'tool':'brush'|'fill', 'color':(b,g,r), 'brush':float,
              'strokes':[(comp, pts, kind)] | 'points':[(x,y)], 'label':str,
              'verify': {'mask': bool array, 'color': (b,g,r)} (স্তরের শেষ ধাপে)}]
    origin: ছবির উপরের-বাঁ কোণ স্ক্রিনে কোথায় (x, y)
    cfg: step, fill_step, delay_ms, hold_ms, off_ms, fg_pause, hotkeys, fill_pause,
         verify, verify_passes, ratio, canvas=(w,h)
    notify(kind, **kw): UI-কে জানায় (থ্রেড-সেফ হতে হবে)
    """

    def __init__(self, mouse, keys, stages, origin, cfg, notify):
        self.mouse = mouse
        self.keys = keys
        self.stages = stages
        self.ox, self.oy = origin
        self.step = max(1.0, float(cfg.get('step', 2)))
        self.fill_step = max(self.step, float(cfg.get('fill_step', 5)))
        self.delay = max(0.0, float(cfg.get('delay_ms', 18.0))) / 1000.0
        self.hold = max(0.0, float(cfg.get('hold_ms', 200.0))) / 1000.0
        self.off = max(0.0, float(cfg.get('off_ms', 1000.0))) / 1000.0
        self.fg_pause = bool(cfg.get('fg_pause', True))
        self.hotkeys = bool(cfg.get('hotkeys', False))
        self.fill_pause = bool(cfg.get('fill_pause', True))
        self.verify_on = bool(cfg.get('verify', False))
        self.verify_passes = int(cfg.get('verify_passes', 2))
        self.ratio = float(cfg.get('ratio', 0.6))
        self.canvas = cfg.get('canvas')
        self.notify = notify
        self.paused = False
        self.stopped = False
        self.ignore_rects = []
        self._hwnd0 = None
        self._last = None
        self._tool = None
        self._bg = None
        self.total_ms = 0.0
        for st in stages:
            self.total_ms += self._stage_ms(st)
        self.done_ms = 0.0

    # ---- বাইরে থেকে নিয়ন্ত্রণ
    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def stop(self):
        self.stopped = True

    # ---- সময়
    def _stroke_ms(self, item):
        _, p, kind = engine.unpack(item)
        stp = self.fill_step if kind == 'fill' else self.step
        moves = max(1.0, engine.stroke_len(p) / stp)
        return moves * (self.delay * 1000.0 + 0.15) + 3.0 * self.hold * 1000.0 + self.off * 1000.0 + 4.0

    def _click_ms(self):
        return 3.0 * self.hold * 1000.0 + self.off * 1000.0 + 20.0

    def _stage_ms(self, st):
        if st.get('kind') == 'click':
            return len(st['points']) * self._click_ms()
        return sum(self._stroke_ms(it) for it in st['strokes'])

    # ---- কী পরীক্ষা
    def _poll_keys(self):
        if self.keys is None:
            return
        if self.keys.pressed('ESC'):
            self.stopped = True
        if self.keys.edge('F8'):
            self.paused = not self.paused

    def _wait_while_paused(self, kind, msg):
        """পজ থাকলে অপেক্ষা; ফিরলে true = চালিয়ে যাও, false = থামো"""
        if not self.paused:
            return True
        self.mouse.up()
        self.notify('paused', kind=kind, msg=msg)
        while self.paused and not self.stopped:
            self._poll_keys()
            time.sleep(0.03)
        if self.stopped:
            return False
        self._hwnd0 = None           # রিজিউমের পর ফোরগ্রাউন্ড আবার মাপব
        self.notify('resumed')
        time.sleep(0.3)
        return True

    def _check_fg(self):
        """অন্য উইন্ডো সামনে এলে পজ। false = থামো"""
        if self.fg_pause and self._hwnd0 is not None:
            cur = self.mouse.foreground()
            if cur != self._hwnd0 and not self.mouse.is_own(cur):
                self.paused = True
                return self._wait_while_paused('fg', 'অন্য উইন্ডো সামনে এসেছে — পজ')
        return True

    # ---- মাউস
    def _move(self, x, y):
        xi = int(round(x))
        yi = int(round(y))
        if self._last != (xi, yi):
            self.mouse.move(xi, yi)
            self._last = (xi, yi)

    def draw_stroke(self, pts, kind='line'):
        ox, oy = self.ox, self.oy
        step = self.fill_step if kind == 'fill' else self.step
        n = len(pts)
        x0 = ox + float(pts[0][0])
        y0 = oy + float(pts[0][1])
        self._move(x0, y0)
        precise_sleep(self.hold)             # গেম জায়গাটা দেখে নিক
        self.mouse.down()
        precise_sleep(self.hold * 0.6)       # শুরুর বিন্দু ধরা পড়ুক
        px, py = x0, y0
        cnt = 0
        for i in range(1, n):
            x1 = ox + float(pts[i][0])
            y1 = oy + float(pts[i][1])
            seg = math.hypot(x1 - px, y1 - py)
            k = max(1, int(math.ceil(seg / step)))
            for j in range(1, k + 1):
                t = j / float(k)
                self._move(px + (x1 - px) * t, py + (y1 - py) * t)
                precise_sleep(self.delay)
                cnt += 1
                if cnt % 25 == 0:
                    self._poll_keys()
                    if self.stopped:
                        break
            px, py = x1, y1
            if self.stopped:
                break
        precise_sleep(self.hold)             # শেষ বিন্দুতে থামি (স্টেডি ধরুক)
        self.mouse.up()
        precise_sleep(self.off)              # কালি বন্ধ — অন্তত এক সেকেন্ড, তারপরেই অন্য জায়গায়

    def click_at(self, x, y):
        self._move(self.ox + x, self.oy + y)
        precise_sleep(self.hold)
        self.mouse.down()
        precise_sleep(max(0.04, self.hold * 0.5))
        self.mouse.up()
        precise_sleep(max(self.hold, self.off))

    def _select_tool(self, tool):
        if not self.hotkeys or tool == self._tool:
            self._tool = tool
            return
        key = TOOL_KEYS.get(tool)
        if key and self.keys is not None and hasattr(self.keys, 'tap'):
            self.keys.tap(key)
            time.sleep(0.4)
        self._tool = tool

    # ---- স্ট্রোকের তালিকা আঁকা (মূল ও মেরামত দুই জায়গায় ব্যবহার)
    def _draw_items(self, items, count_progress=True):
        for k, item in enumerate(items):
            _, pts, kind = engine.unpack(item)
            self._poll_keys()
            if self.stopped:
                return False
            if self.paused and not self._wait_while_paused('pause', 'পজ'):
                return False
            if not self._check_fg():
                return False
            self.draw_stroke(pts, kind)
            if self._hwnd0 is None:
                self._hwnd0 = self.mouse.foreground()
            if count_progress:
                self.done_ms += self._stroke_ms(item)
                if k % 3 == 0:
                    left = max(0.0, (self.total_ms - self.done_ms) / 1000.0)
                    self.notify('progress', pct=int(100.0 * self.done_ms / max(1.0, self.total_ms)), eta=left)
        return not self.stopped

    # ---- স্ক্রিন দেখে যাচাই ও মেরামত
    def _grab(self):
        if not self.canvas or not hasattr(self.mouse, 'grab'):
            return None
        w, h = self.canvas
        return self.mouse.grab(self.ox, self.oy, w, h)

    def _ignore_mask(self, w, h):
        if not self.ignore_rects:
            return None
        m = np.zeros((h, w), dtype=bool)
        for (x0, y0, x1, y1) in self.ignore_rects:
            a, b = max(0, int(x0 - self.ox)), max(0, int(y0 - self.oy))
            c, d = min(w, int(x1 - self.ox)), min(h, int(y1 - self.oy))
            if c > a and d > b:
                m[b:d, a:c] = True
        return m

    def _capture_bg(self):
        img = self._grab()
        if img is None:
            return
        self._bg = tuple(int(v) for v in np.median(img.reshape(-1, 3), axis=0))

    def _verify(self, st):
        v = st.get('verify')
        if not v or not self.verify_on or self._bg is None:
            return True
        mask = v['mask']
        col = v['color']
        h, w = mask.shape
        if max(abs(int(a) - int(b)) for a, b in zip(col, self._bg)) < 45:
            self.notify('verify_skip', msg='রঙ ব্যাকগ্রাউন্ডের কাছাকাছি — যাচাই করা গেল না')
            return True
        total = max(1, int(mask.sum()))
        for pass_i in range(self.verify_passes):
            if self.stopped:
                return False
            self.notify('verifying', n=pass_i + 1, total=self.verify_passes)
            time.sleep(0.8)
            img = self._grab()
            if img is None or img.shape[0] != h or img.shape[1] != w:
                self.notify('verify_skip', msg='স্ক্রিন পড়া গেল না')
                return True
            inked = engine.ink_on_screen(img, col, self._bg)
            ignore = self._ignore_mask(w, h)
            over = engine.find_overflow(mask, inked)
            if int(over.sum()) > max(3000, 0.4 * total):
                self.paused = True
                self.notify('leak', msg='বাইরে কালি ছড়িয়েছে মনে হচ্ছে (ফিল লিক?)')
                if not self._wait_while_paused('leak', 'গেমে Undo (Z) করে F8 চাপুন'):
                    return False
                continue
            miss = engine.find_missing(mask, inked, ignore)
            mp = int(miss.sum())
            if mp < max(25, 0.0015 * total):
                self.notify('verified', missing=mp)
                return True
            if mp > 0.7 * total:
                self.notify('verify_skip', msg='স্ক্রিনের সাথে মিলছে না — যাচাই বাদ')
                return True
            rep = engine.layer_strokes(miss, st['brush'], 0, self.ratio, 1200.0)
            if not rep:
                return True
            if self._tool != 'brush':
                if self.hotkeys:
                    self._select_tool('brush')
                else:
                    self.paused = True
                    if not self._wait_while_paused('tool', 'ফাঁকা অংশ ভরতে ব্রাশ টুল নিন, তারপর F8'):
                        return False
                    self._tool = 'brush'
            self.notify('repair', n=len(rep), missing=mp)
            if not self._draw_items(rep, count_progress=False):
                return False
        # শেষ পাসের পরে আরেকবার দেখে জানাই
        img = self._grab()
        if img is not None and img.shape[0] == h and img.shape[1] == w:
            inked = engine.ink_on_screen(img, col, self._bg)
            miss = engine.find_missing(mask, inked, self._ignore_mask(w, h))
            self.notify('verified', missing=int(miss.sum()))
        return True

    # ---- মূল লুপ
    def run(self):
        result = 'done'
        try:
            if self.verify_on:
                self._capture_bg()
            nst = len(self.stages)
            prev = None
            last_draw_brush = None
            for si, st in enumerate(self.stages):
                if self.stopped:
                    break
                kind = st.get('kind', 'draw')
                need = False
                reason = st['label']
                fill_only = False
                if prev is not None:
                    if st['color'] != prev['color']:
                        need = True
                    elif kind == 'draw' and last_draw_brush is not None and abs(st['brush'] - last_draw_brush) > 0.01:
                        need = True
                    elif kind == 'click' and self.fill_pause:
                        need = True
                        fill_only = True
                self.notify('stage', index=si, count=nst, stage=st, need_change=need)
                if need:
                    self.paused = True
                    if not self._wait_while_paused('fill' if fill_only else 'change', reason):
                        break
                prev = st
                if kind == 'draw':
                    last_draw_brush = st['brush']
                self._select_tool(st.get('tool', 'brush'))
                if kind == 'click':
                    for k, (x, y) in enumerate(st['points']):
                        self._poll_keys()
                        if self.stopped:
                            break
                        if self.paused and not self._wait_while_paused('pause', 'পজ'):
                            break
                        if not self._check_fg():
                            break
                        self.click_at(x, y)
                        if self._hwnd0 is None:
                            self._hwnd0 = self.mouse.foreground()
                        self.done_ms += self._click_ms()
                        left = max(0.0, (self.total_ms - self.done_ms) / 1000.0)
                        self.notify('progress', pct=int(100.0 * self.done_ms / max(1.0, self.total_ms)), eta=left)
                else:
                    if not self._draw_items(st['strokes']):
                        break
                if self.stopped:
                    break
                if not self._verify(st):
                    break
            if self.stopped:
                result = 'stopped'
        finally:
            try:
                self.mouse.up()
            except Exception:
                pass
        self.notify('finished', result=result)
        return result
