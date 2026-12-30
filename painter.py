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
import threading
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
        self.travel_mode = cfg.get('travel', 'slow')          # slow = ছোট ধীর ধাপে যাত্রা, jump = এক লাফে
        self.travel_step = max(1.0, float(cfg.get('travel_step', 6)))
        self.travel_delay = max(0.0, float(cfg.get('travel_delay_ms', 14.0))) / 1000.0
        self.settle = max(0.0, float(cfg.get('settle_ms', 700.0))) / 1000.0
        self.slider = cfg.get('slider')                        # {'x1','x2','y','p1','p2'} বা None
        self.tool_pos = cfg.get('tool_pos') or {}                 # শেখানো বাটনের জায়গা {'brush':[x,y],'fill':..,'undo':..}
        self.tool_keys = cfg.get('tool_keys') or dict(TOOL_KEYS)  # শর্টকাট কী
        self.verify_on = bool(cfg.get('verify', False))
        self.verify_passes = int(cfg.get('verify_passes', 2))
        self.ratio = float(cfg.get('ratio', 0.6))
        self.canvas = cfg.get('canvas')
        self.notify = notify
        self.paused = False
        self.stopped = False
        self.speed = float(cfg.get('speed', 1.0))
        self.rewind_req = False
        self._listening = False
        self.ignore_rects = []
        self._hwnd0 = None
        self._last = None
        self._tool = None
        self._bg = None
        self.total_ms = 0.0
        for st in stages:
            self.total_ms += self._stage_ms(st)
        self.done_ms = 0.0
        self._prev_end = None

    # ---- বাইরে থেকে নিয়ন্ত্রণ
    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def stop(self):
        self.stopped = True

    def rewind(self):
        self.rewind_req = True
        self.paused = False

    def faster(self, f=1.25):
        self.speed = min(5.0, max(0.3, self.speed * f))
        self.notify('speed', v=self.speed)

    def _wait(self, sec):
        precise_sleep(sec / self.speed)

    def _listen(self):
        # আলাদা থ্রেড: আঁকার বিরতির মাঝেও কী-চাপ হারায় না
        while self._listening:
            k = self.keys
            if k.pressed('ESC'):
                self.stopped = True
            if k.edge('F8'):
                self.paused = not self.paused
            if k.edge('F6'):
                self.rewind()
            if k.edge('F4'):
                self.faster(1.25)
            if k.edge('F7'):
                self.faster(0.8)
            time.sleep(0.02)

    # ---- সময়
    def _stroke_ms(self, item):
        _, p, kind = engine.unpack(item)
        stp = self.fill_step if kind == 'fill' else self.step
        moves = max(1.0, engine.stroke_len(p) / stp)
        return (moves * (self.delay * 1000.0 + 0.15) + 1000.0 * (max(self.hold, self.settle) + 1.6 * self.hold)
                + self.off * 1000.0 + 4.0)

    def _click_ms(self):
        return 1000.0 * (max(self.hold, self.settle) + 1.5 * self.hold) + self.off * 1000.0 + 20.0

    def _stage_ms(self, st):
        if st.get('kind') == 'click':
            return len(st['points']) * self._click_ms()
        return sum(self._stroke_ms(it) for it in st['strokes'])

    # ---- কী পরীক্ষা
    def _poll_keys(self):
        if self.keys is None or self._listening:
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
        time.sleep(0.8)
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

    def _travel(self, x1, y1):
        """কলম তোলা অবস্থায় এক জায়গা থেকে অন্য জায়গায় যাওয়া — ছোট ও ধীর ধাপে (হুট করে লাফ নয়)"""
        cur = self._last
        if cur is None or self.travel_mode == 'jump':
            self._move(x1, y1)
            return
        x0, y0 = cur
        dist = math.hypot(x1 - x0, y1 - y0)
        k = max(1, int(math.ceil(dist / self.travel_step)))
        for j in range(1, k + 1):
            t = j / float(k)
            self._move(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            self._wait(self.travel_delay)
            if j % 25 == 0:
                self._poll_keys()
                if self.stopped:
                    return

    def draw_lasso(self, pts):
        """Photoshop: ল্যাসো দিয়ে ঘিরে Alt+Backspace-এ ভরাট, তারপর Ctrl+D"""
        p = [(self.ox + float(x), self.oy + float(y)) for x, y in pts]
        p.append(p[0])
        self._last = None
        self._move(*p[0])
        self._wait(0.03)
        self.mouse.down()
        for (ax, ay), (bx, by) in zip(p, p[1:]):
            n = max(1, int(math.hypot(bx - ax, by - ay) / 4))
            for k in range(1, n + 1):
                if self.stopped:
                    break
                self._move(ax + (bx - ax) * k / n, ay + (by - ay) * k / n)
                self._wait(0.003)
        self.mouse.up()
        if not self.stopped:
            for mod, key in ((0x12, 0x08), (0x11, 0x44)):
                self._wait(0.08)
                self.keys.combo(mod, key)
            self._wait(0.06)

    def draw_stroke(self, pts, kind='line'):
        ox, oy = self.ox, self.oy
        step = self.fill_step if kind == 'fill' else self.step
        n = len(pts)
        x0 = ox + float(pts[0][0])
        y0 = oy + float(pts[0][1])
        self._travel(x0, y0)                 # ধীরে পৌঁছাই
        self._wait(max(self.hold, self.settle))   # থিতু হই — গেমের তুলির ডগা ধরুক
        self.mouse.down()
        self._wait(self.hold * 0.6)       # শুরুর বিন্দু ধরা পড়ুক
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
                self._wait(self.delay)
                if self.paused:
                    here = self._last
                    if not self._wait_while_paused('pause', 'পজ'):
                        break
                    if self.rewind_req:
                        break
                    self._last = None
                    self._move(*here)
                    self._wait(self.settle)
                    self.mouse.down()
                if self.rewind_req:
                    break
                cnt += 1
                if cnt % 25 == 0:
                    self._poll_keys()
                    if self.stopped:
                        break
            px, py = x1, y1
            if self.stopped or self.rewind_req:
                break
        self._wait(self.hold)             # শেষ বিন্দুতে থামি (স্টেডি ধরুক)
        self.mouse.up()
        self._wait(self.off)              # কালি বন্ধ — অন্তত এক সেকেন্ড, তারপরেই অন্য জায়গায়

    def click_at(self, x, y, absolute=False):
        if absolute:
            self._travel(x, y)
        else:
            self._travel(self.ox + x, self.oy + y)
        precise_sleep(max(self.hold, self.settle))
        self.mouse.down()
        precise_sleep(max(0.05, self.hold * 0.5))
        self.mouse.up()
        precise_sleep(max(self.hold, self.off))

    # ---- গেমের রঙ/তুলি নিজে বদলানো (শেখানো থাকলে)
    def _set_brush_px(self, px):
        sl = self.slider
        if not sl:
            return False
        try:
            t = (float(px) - sl['p1']) / float(sl['p2'] - sl['p1'])
            t = min(1.0, max(0.0, t))
            x = sl['x1'] + (sl['x2'] - sl['x1']) * t
            self.click_at(x, sl['y'], absolute=True)
            return True
        except Exception:
            return False

    def _pick_swatch(self, st):
        sw = st.get('swatch')
        if not sw:
            return False
        self.click_at(sw[0], sw[1], absolute=True)
        return True

    def _select_tool(self, tool):
        """টুল বদলানো: বাটনের জায়গা শেখানো থাকলে সেখানে ক্লিক, নইলে শর্টকাট কী (হটকি চালু থাকলে)"""
        if tool == self._tool:
            return
        pos = self.tool_pos.get(tool)
        if pos:
            self.click_at(pos[0], pos[1], absolute=True)
            time.sleep(0.3)
        elif self.hotkeys:
            key = self.tool_keys.get(tool)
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
                up = self.tool_pos.get('undo')
                if up:
                    self.click_at(up[0], up[1], absolute=True)     # নিজেই একবার Undo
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
                if self.hotkeys or self.tool_pos.get('brush'):
                    if st.get('lasso'):
                        self.keys.tap('L')
                    else:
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

    # ---- মূল লুপ: সব স্ট্রোক এক সারিতে, তাই ৩০ সেকেন্ড পিছনে যাওয়া যায়
    def _do_rewind(self, log):
        self.rewind_req = False
        sec, n, i = 0.0, 0, None
        while log and sec < 30.0:
            i, d = log.pop()
            sec += d
            n += 1
        if i is None:
            return None
        if any(st.get('lasso') for st in self.stages):
            return i        # ভরাট আবার করলেই ভুল রঙ ঢেকে যায়, Undo লাগে না
        undo = self.tool_pos.get('undo')
        if undo:
            for _ in range(n):
                self.click_at(undo[0], undo[1], absolute=True)
        self.paused = True
        self._wait_while_paused('tool', 'পিছনে গেছি' if undo else 'গেমে %d বার Undo করুন' % n)
        return i

    def run(self):
        result = 'done'
        try:
            if self.keys is not None:
                self._listening = True
                threading.Thread(target=self._listen, daemon=True).start()
            if self.verify_on:
                self._capture_bg()
            work = [(si, it) for si, st in enumerate(self.stages) for it in st['strokes']]
            ms = [self._stroke_ms(it) for _, it in work]
            total = max(1.0, sum(ms))
            log, i, cur, setting = [], 0, None, None
            while i < len(work) and not self.stopped:
                if self.rewind_req:
                    j = self._do_rewind(log)
                    i, cur, setting = (i if j is None else j), None, None
                    continue
                si, item = work[i]
                st = self.stages[si]
                if si != cur:
                    cur = si
                    key = (tuple(st['color']), st['brush'], st.get('opacity', 100))
                    change = key != setting
                    setting = key
                    self.notify('stage', index=si, count=len(self.stages), stage=st, need_change=change)
                    if change:
                        if st.get('swatch'):
                            self._pick_swatch(st)
                        if self.slider and not st.get('lasso'):
                            self._set_brush_px(st['brush'])
                        self.paused = True      # রঙ/তুলি ঠিক করে ▶ চাপলে শুরু
                        if not self._wait_while_paused('change', st['label']):
                            break
                        if self.rewind_req:
                            continue
                    self._select_tool('brush')
                if self.paused and not self._wait_while_paused('pause', 'পজ'):
                    break
                if self.rewind_req or not self._check_fg():
                    continue
                if st.get('lasso'):
                    self.draw_lasso(item[1])
                else:
                    self.draw_stroke(item[1], engine.unpack(item)[2])
                if self.rewind_req:
                    log.append((i, ms[i] / 1000.0 / self.speed))
                    continue
                if self._hwnd0 is None:
                    self._hwnd0 = self.mouse.foreground()
                log.append((i, ms[i] / 1000.0 / self.speed))
                i += 1
                left = sum(ms[i:])
                self.notify('progress', pct=int(100 - 100.0 * left / total), eta=left / 1000.0 / self.speed)
                if i == len(work) or work[i][0] != si:
                    if not self._verify(st):
                        break
            if self.stopped:
                result = 'stopped'
        finally:
            self._listening = False
            try:
                self.mouse.up()
            except Exception:
                pass
        self.notify('finished', result=result)
        return result

    # ---- ট্রাভেল টেস্ট: কোন পদ্ধতিতে দুই দাগের মাঝে সংযোগ-দাগ পড়ে তা দেখার জন্য
    def run_test(self, mouse_alt=None):
        import numpy as _np
        result = 'done'
        try:
            def vline(x, y):
                return _np.array([[x, y], [x, y + 70]], dtype=_np.float32)
            groups = [('জোড়া ১: লাফ (হুট করে)', 'jump', self.mouse),
                      ('জোড়া ২: ধীর ছোট ধাপে', 'slow', self.mouse),
                      ('জোড়া ৩: ধীর + অন্য মাউস পদ্ধতি', 'slow', mouse_alt or self.mouse)]
            base = self.mouse
            for gi, (label, mode, ms) in enumerate(groups):
                if self.stopped:
                    break
                self.notify('progress', pct=int(100 * gi / 3), eta=0.0)
                self.notify('verify_skip', msg=label)
                bx = 20 + gi * 230
                self.mouse = base
                self.travel_mode = 'slow'
                self._poll_keys()
                self.draw_stroke(vline(bx, 20))
                self.mouse = ms
                self.travel_mode = mode
                self.draw_stroke(vline(bx + 130, 120))
            self.mouse = base
            if self.stopped:
                result = 'stopped'
        finally:
            try:
                self.mouse.up()
            except Exception:
                pass
        self.notify('finished', result=result)
        return result
