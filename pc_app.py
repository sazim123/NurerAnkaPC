# -*- coding: utf-8 -*-
"""
নূরের আঁকা — PC (Windows)
ছবি বেছে নিন → আঁকার জায়গা টেনে দিন → প্রসেস → শুরু।
প্রোগ্রাম মাউস চালিয়ে আপনার ড্রয়িং অ্যাপে (Photoshop, Krita, Paint...) নিখুঁতভাবে এঁকে দেয়।
হটকি: F8 = পজ/চালু, Esc = থামানো
"""
import base64
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
import numpy as np

import assets
import engine
import guide as guide_mod
import library
import painter
import ui_theme as T
import voice
import winmouse

APP_NAME = "নূরের আঁকা"

# গেম/অ্যাপ প্রোফাইল: কোন গেমে কোন বাটন কোথায় (বাচ্চাদের মতো করে বোঝানো)
PROFILES = {
    'A': {'name': "🎮 গেম ক — ওপরে Theme ও Submit, নিচে ১–৭ টুল বার",
          'keys': {'brush': '1', 'fill': '5'}, 'hotkeys': True, 'mode': 3, 'timing': 'game', 'fillp': True,
          'brush_hint': "নিচের টুল বারের ১ নম্বর ঘর (ব্রাশের ছবি)",
          'fill_hint': "নিচের টুল বারের ৫ নম্বর ঘর (বালতির ছবি)",
          'undo_hint': "ওপরে ডান দিকের বাঁকানো তীর (পেছনে ফেরার বাটন)"},
    'B': {'name': "🎮 গেম খ — ওপরে Draw…, ডানে BRUSH ও FILL বাটন",
          'keys': {'brush': 'B', 'fill': 'G'}, 'hotkeys': True, 'mode': 3, 'timing': 'game', 'fillp': True,
          'brush_hint': "ডান পাশের BRUSH বাটন",
          'fill_hint': "ডান পাশের FILL বাটন (বালতির ছবি)",
          'undo_hint': "ডান পাশের UNDO বাটন"},
    'X': {'name': "🖌 অন্য ড্রয়িং অ্যাপ (Photoshop, Krita, Paint…)",
          'keys': {'brush': 'B', 'fill': 'G'}, 'hotkeys': False, 'mode': 0, 'timing': 'mid', 'fillp': False,
          'brush_hint': "ব্রাশ/পেন টুলের বাটন",
          'fill_hint': "বাকেট/ফিল টুলের বাটন",
          'undo_hint': "Undo বাটন"},
}

DEFAULTS = {
    'bw': True, 'white': False, 'thr': 128, 'colors': 4, 'skip_biggest': False,
    'mode': 3, 'two_pass': True, 'brush_big': 10, 'brush_small': 5, 'ratio': 0.6,
    'min_area': 6, 'step': 2, 'fill_step': 5, 'delay': 18, 'hold': 200, 'off': 1000,
    'hotkeys': True, 'fill_pause': True, 'verify': True, 'verify_passes': 2,
    'fg_pause': True, 'countdown': 4, 'mouse_mode': 'input',
    'travel': 'slow', 'travel_step': 6, 'travel_delay': 14, 'settle': 700,
    'ai_key': '', 'ai_url': 'https://api.openai.com/v1', 'ai_model': 'gpt-image-1',
    'swatches': [], 'slider': None,
    'profile': 'A', 'tool_keys': {'brush': '1', 'fill': '5'}, 'tool_pos': {}, 'voice': True,
}

def settings_path():
    base = os.environ.get('APPDATA') or os.path.expanduser('~')
    d = os.path.join(base, 'NurerAnka')
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return os.path.join(d, 'settings.json')


def load_settings():
    cfg = dict(DEFAULTS)
    try:
        with open(settings_path(), 'r', encoding='utf-8') as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_settings(cfg):
    try:
        with open(settings_path(), 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def hexcolor(bgr):
    return '#%02x%02x%02x' % (int(bgr[2]), int(bgr[1]), int(bgr[0]))


def fmt_time(sec):
    sec = int(max(0, sec))
    m, s = divmod(sec, 60)
    if m == 0:
        return "%d সেকেন্ড" % s
    h, m = divmod(m, 60)
    if h == 0:
        return "%d মিনিট %d সেকেন্ড" % (m, s)
    return "%d ঘণ্টা %d মিনিট" % (h, m)


def bgr_to_photo(bgr, maxside):
    h, w = bgr.shape[:2]
    s = min(1.0, maxside / float(max(w, h)))
    if s < 1.0:
        bgr = cv2.resize(bgr, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode('.png', bgr)
    return tk.PhotoImage(data=base64.b64encode(buf.tobytes()))


class ScrollFrame(tk.Frame):
    def __init__(self, master, bg=None):
        tk.Frame.__init__(self, master)
        self.canvas = tk.Canvas(self, highlightthickness=0, bg=bg) if bg else tk.Canvas(self, highlightthickness=0)
        self.vsb = tk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg) if bg else tk.Frame(self.canvas)
        self.inner.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.pack(side='left', fill='both', expand=True)
        self.vsb.pack(side='right', fill='y')
        self.canvas.bind('<Enter>', lambda e: self.canvas.bind_all('<MouseWheel>', self._wheel))

    def _wheel(self, e):
        try:
            self.canvas.yview_scroll(int(-1 * (e.delta / 120)), 'units')
        except Exception:
            pass


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_settings()
        self.img = None
        self.fit = None              # (w, h) ছবির মাপ
        self.rect = None             # (x0, y0, x1, y1) স্ক্রিনে নির্বাচিত জায়গা
        self.layers = []
        self.layer_stages = []
        self.include = []
        self.var_inc = []
        self.q = queue.Queue()
        self.painter = None
        self.panel = None
        self.photo_src = None
        self.photo_prev = None
        self.busy = False

        f = tkfont.nametofont('TkDefaultFont')
        try:
            f.configure(family='Nirmala UI', size=10)
            tkfont.nametofont('TkTextFont').configure(family='Nirmala UI', size=10)
        except Exception:
            pass
        root.title(APP_NAME)
        root.geometry('660x920')
        root.configure(bg=T.BG)
        try:
            self._icon = tk.PhotoImage(data=assets.LOGO_B64)
            root.iconphoto(True, self._icon)
        except Exception:
            pass
        # অ্যাডভান্সড সেটিং (লুকানো জানালা) — সব ভ্যারিয়েবল এখানেই তৈরি হয়
        self.adv = tk.Toplevel(root)
        self.adv.title("অ্যাডভান্সড সেটিং")
        self.adv.geometry('640x860')
        self.adv_sf = ScrollFrame(self.adv)
        self.adv_sf.pack(fill='both', expand=True)
        self.build_advanced(self.adv_sf.inner)
        self.adv.protocol('WM_DELETE_WINDOW', self.adv.withdraw)
        self.adv.withdraw()
        # সহজ মূল পর্দা
        self.sf = ScrollFrame(root, bg=T.BG)
        self.sf.pack(fill='both', expand=True)
        self.build_simple(self.sf.inner)
        root.after(100, self.poll)
        self._auto_start = False

    # ------------------------------------------------------------- UI
    def build_advanced(self, p):
        c = self.cfg
        pad = {'padx': 12, 'pady': 3, 'anchor': 'w'}
        tk.Label(p, text="⚙ অ্যাডভান্সড সেটিং — সাধারণত লাগে না", font=('Nirmala UI', 15, 'bold')).pack(**pad)
        # ছবির ধরন
        tk.Label(p, text="ছবির ধরন", font=('Nirmala UI', 11, 'bold')).pack(**pad)
        self.v_bw = tk.IntVar(value=1 if c['bw'] else 0)
        tk.Radiobutton(p, text="সাদা-কালো ছবি (একটা রঙের অংশ আঁকবে)", variable=self.v_bw, value=1,
                       command=self.toggle_type).pack(**pad)
        tk.Radiobutton(p, text="রঙিন ছবি (রঙ ভাগ করে ধাপে ধাপে আঁকবে)", variable=self.v_bw, value=0,
                       command=self.toggle_type).pack(**pad)

        self.box_bw = tk.Frame(p)
        self.v_white = tk.IntVar(value=1 if c['white'] else 0)
        tk.Label(self.box_bw, text="কোন রঙের অংশ আঁকবেন?").pack(anchor='w')
        tk.Radiobutton(self.box_bw, text="কালো অংশ (সাদা অংশে কিছু আঁকবে না)", variable=self.v_white, value=0).pack(anchor='w')
        tk.Radiobutton(self.box_bw, text="সাদা অংশ (কালো অংশে কিছু আঁকবে না)", variable=self.v_white, value=1).pack(anchor='w')
        self.v_thr = tk.IntVar(value=c['thr'])
        self.scale(self.box_bw, "সাদা-কালো সীমা", self.v_thr, 30, 230, 1)
        self.box_bw.pack(fill='x', padx=24)

        self.box_col = tk.Frame(p)
        self.v_colors = tk.IntVar(value=c['colors'])
        self.scale(self.box_col, "রঙের সংখ্যা", self.v_colors, 2, 24, 1)
        self.v_skip = tk.IntVar(value=1 if c['skip_biggest'] else 0)
        tk.Checkbutton(self.box_col, text="সবচেয়ে বড় রঙ (সাধারণত ব্যাকগ্রাউন্ড) আঁকবেন না", variable=self.v_skip).pack(anchor='w')
        self.box_col.pack(fill='x', padx=24)
        self.toggle_type()

        # আঁকার ধরন
        tk.Label(p, text="আঁকার ধরন", font=('Nirmala UI', 11, 'bold')).pack(**pad)
        self.v_mode = tk.IntVar(value=c['mode'])
        tk.Radiobutton(p, text="লাইন আর্ট/সব ছবি (সুপারিশ): আগে কালো এরিয়া আউটলাইন + ফিল-ক্লিক, তারপর সরু ডিটেইল লাইন — আসল ছবির মতোই",
                       variable=self.v_mode, value=3, wraplength=560, justify='left').pack(**pad)
        tk.Radiobutton(p, text="পুরো ভরাট — কালো এরিয়া কলমেই ঠাসা ভরাট, তারপর সরু ডিটেইল (ফিল টুল লাগে না)",
                       variable=self.v_mode, value=0).pack(**pad)
        tk.Radiobutton(p, text="শুধু আউটলাইন — একটানা বন্ধ রেখা + সরু ডিটেইল (ভরাট নিজে বাকেট টুলে করবেন)",
                       variable=self.v_mode, value=1).pack(**pad)
        tk.Radiobutton(p, text="শুধু মাঝের রেখা (সব দাগ সরু রেখা হয়ে যায় — আসল ছবির মতো হবে না, বিশেষ কাজে)",
                       variable=self.v_mode, value=2).pack(**pad)

        self.v_two = tk.IntVar(value=1 if c['two_pass'] else 0)
        tk.Checkbutton(p, text="দুই ধাপে আঁকুন: বড় তুলিতে ভেতরটা দ্রুত, ছোট তুলিতে কিনারা ও সরু ডিটেইল (কম সময়, পুরো ডিটেইল)",
                       variable=self.v_two, wraplength=560, justify='left').pack(**pad)
        self.v_big = tk.IntVar(value=c['brush_big'])
        self.v_small = tk.IntVar(value=c['brush_small'])
        self.scale(p, "বড় তুলির সাইজ (px) — ড্রয়িং অ্যাপে যে সাইজ সেট করবেন", self.v_big, 3, 80, 1)
        self.scale(p, "ছোট তুলির সাইজ (px) / এক ধাপে আঁকলে তুলির সাইজ", self.v_small, 1, 30, 1)
        self.v_ratio = tk.DoubleVar(value=c['ratio'])
        self.scale(p, "ভরাটের ঘনত্ব (ছোট = আরও ঠাসা, কোনো দাগ নেই; বড় = দ্রুত)", self.v_ratio, 0.3, 1.0, 0.05)
        self.v_minarea = tk.IntVar(value=c['min_area'])
        self.scale(p, "ছোট দাগ বাদ দেওয়া (px)", self.v_minarea, 0, 60, 1)
        tk.Label(p, text="গতি ও বিরতি — সরু লাইন ধীরে, ঘন ভরাট দ্রুত; এক জায়গা থেকে অন্য জায়গায় যাওয়ার আগে কালি বন্ধ রেখে অপেক্ষা",
                 wraplength=560, justify='left', font=('Nirmala UI', 10, 'bold')).pack(**pad)
        pr = tk.Frame(p)
        tk.Button(pr, text="সবচেয়ে ধীর/নিরাপদ (গেম)", command=lambda: self.preset('game')).pack(side='left', padx=3)
        tk.Button(pr, text="মাঝারি", command=lambda: self.preset('mid')).pack(side='left', padx=3)
        tk.Button(pr, text="দ্রুত (Photoshop/Krita)", command=lambda: self.preset('fast')).pack(side='left', padx=3)
        pr.pack(anchor='w', padx=12, pady=2)
        self.v_step = tk.IntVar(value=c['step'])
        self.scale(p, "সরু লাইনের স্টেপ (px) — ছোট = মসৃণ ও ধীর", self.v_step, 1, 16, 1)
        self.v_fstep = tk.IntVar(value=c['fill_step'])
        self.scale(p, "ঘন ভরাটের স্টেপ (px) — এখানে জোরে চলবে", self.v_fstep, 1, 30, 1)
        self.v_delay = tk.IntVar(value=c['delay'])
        self.scale(p, "প্রতি নড়ার বিরতি (ms) — গেমে ১৮ (এক ফ্রেমের বেশি), Photoshop-এ ১-২", self.v_delay, 0, 60, 1)
        self.v_hold = tk.IntVar(value=c['hold'])
        self.scale(p, "জায়গায় পৌঁছে/শেষ বিন্দুতে অপেক্ষা (ms) — কলম নামানো-তোলার আগে", self.v_hold, 4, 600, 1)
        self.v_off = tk.IntVar(value=c['off'])
        self.scale(p, "কলম তোলার পর কালি বন্ধ রেখে অপেক্ষা (ms) — তারপরেই অন্য জায়গায় যাবে (গেমে ≥ ১০০০)", self.v_off, 0, 4000, 50)
        tk.Label(p, text="এক জায়গা থেকে অন্য জায়গায় যাওয়া (কলম তোলা অবস্থায়)", font=('Nirmala UI', 10, 'bold')).pack(**pad)
        self.v_travel = tk.StringVar(value=c['travel'])
        trow = tk.Frame(p)
        tk.Radiobutton(trow, text="ছোট ধীর ধাপে (সুপারিশ)", variable=self.v_travel, value='slow').pack(side='left')
        tk.Radiobutton(trow, text="এক লাফে (দ্রুত অ্যাপে)", variable=self.v_travel, value='jump').pack(side='left', padx=10)
        trow.pack(anchor='w', padx=24)
        self.v_tstep = tk.IntVar(value=c['travel_step'])
        self.scale(p, "যাত্রার স্টেপ (px) — ছোট = ধীর ও নিরাপদ", self.v_tstep, 1, 40, 1)
        self.v_tdelay = tk.IntVar(value=c['travel_delay'])
        self.scale(p, "যাত্রার প্রতি ধাপের বিরতি (ms)", self.v_tdelay, 0, 60, 1)
        self.v_settle = tk.IntVar(value=c['settle'])
        self.scale(p, "নতুন জায়গায় পৌঁছে থিতু হওয়ার অপেক্ষা (ms) — তারপর কলম নামবে", self.v_settle, 0, 3000, 50)
        tk.Button(p, text="🧪 ট্রাভেল টেস্ট — ৩ জোড়া দাগ এঁকে দেখুন কোনটায় সংযোগ-দাগ আসে (লাফ / ধীর / ধীর+অন্য মাউস)",
                  command=self.travel_test, wraplength=560).pack(fill='x', padx=12, pady=3)
        self.v_hotkeys = tk.IntVar(value=1 if c['hotkeys'] else 0)
        tk.Checkbutton(p, text="ফিল/ব্রাশ টুল নিজে চাপুক (ব্রাশ = B, ফিল = G — যেমন Roblox ড্রয়িং গেমে)",
                       variable=self.v_hotkeys, wraplength=560, justify='left').pack(**pad)
        self.v_fillp = tk.IntVar(value=1 if c['fill_pause'] else 0)
        tk.Checkbutton(p, text="ফিল-ক্লিকের আগে পজ (আউটলাইন ঠিক আছে কিনা দেখে নেওয়ার জন্য)",
                       variable=self.v_fillp, wraplength=560, justify='left').pack(**pad)
        self.v_verify = tk.IntVar(value=1 if c['verify'] else 0)
        tk.Checkbutton(p, text="স্মার্ট যাচাই: আঁকা শেষে স্ক্রিন দেখে ফাঁকা/অপূর্ণ অংশ খুঁজে আবার কালি করবে",
                       variable=self.v_verify, wraplength=560, justify='left').pack(**pad)
        self.v_vpass = tk.IntVar(value=c['verify_passes'])
        self.scale(p, "যাচাই-মেরামতের সর্বোচ্চ পাস", self.v_vpass, 1, 4, 1)
        self.v_count = tk.IntVar(value=c['countdown'])
        self.scale(p, "শুরুর আগে অপেক্ষা (সেকেন্ড)", self.v_count, 2, 10, 1)
        self.v_fg = tk.IntVar(value=1 if c['fg_pause'] else 0)
        tk.Checkbutton(p, text="অন্য উইন্ডো সামনে এলে (নোটিফিকেশন/পপআপ) অটো পজ", variable=self.v_fg).pack(**pad)
        self.v_mm = tk.StringVar(value=c['mouse_mode'])
        tk.Label(p, text="মাউস পদ্ধতি (আঁকা না হলে অন্যটা চেষ্টা করুন):").pack(**pad)
        rr = tk.Frame(p)
        tk.Radiobutton(rr, text="সাধারণ", variable=self.v_mm, value='cursor').pack(side='left')
        tk.Radiobutton(rr, text="সরাসরি ইনপুট (Photoshop/গেম)", variable=self.v_mm, value='input').pack(side='left', padx=10)
        rr.pack(anchor='w', padx=24)

        tk.Label(p, text="গেমের রঙ ও তুলি নিজে বদলানো (একবার শেখান)", font=('Nirmala UI', 10, 'bold')).pack(**pad)
        crow = tk.Frame(p)
        tk.Button(crow, text="🎨 প্যালেট শেখান", command=self.calibrate_palette).pack(side='left', padx=3)
        tk.Button(crow, text="📏 তুলির স্লাইডার শেখান", command=self.calibrate_slider).pack(side='left', padx=3)
        tk.Button(crow, text="মুছুন", command=self.clear_calibration).pack(side='left', padx=3)
        crow.pack(anchor='w', padx=12)
        self.lbl_calib = tk.Label(p, text=self.calib_text(), fg='#666', wraplength=560, justify='left')
        self.lbl_calib.pack(**pad)
        tk.Button(p, text="⚡ ফাস্ট মোড — দ্রুত অ্যাপে (Photoshop/Krita/Paint) কয়েক সেকেন্ডে", command=self.fast_mode,
                  bg='#d9f2d9').pack(fill='x', padx=12, pady=3)
        tk.Button(p, text="🎮 Roblox ড্রয়িং গেমের জন্য সেটিং এক ক্লিকে", command=self.roblox_preset,
                  bg='#ffe9a8').pack(fill='x', padx=12, pady=4)
        tk.Button(p, text="টেস্ট ড্র — ছোট নমুনা এঁকে সেটিং ঠিক আছে কিনা দেখুন", command=self.test_draw).pack(fill='x', padx=12, pady=2)
    # ------------------------------------------------------------- কণ্ঠস্বর
    def voice_on(self):
        return bool(self.cfg.get('voice', True))

    def say(self, bn, en=None):
        voice.speak(bn, en, self.voice_on())

    def toggle_voice(self):
        self.cfg['voice'] = not self.voice_on()
        save_settings(self.cfg)
        self.btn_voice.set_text("🔊 ভয়েস চালু" if self.voice_on() else "🔇 ভয়েস বন্ধ")
        if self.voice_on():
            self.say("ভয়েস চালু হয়েছে", "Voice is on")

    # ------------------------------------------------------------- সহজ মূল পর্দা
    def build_simple(self, p):
        FB = T.FancyButton
        head = tk.Frame(p, bg=T.PLUM)
        head.pack(fill='x')
        try:
            self.logo = tk.PhotoImage(data=assets.LOGO_B64)
            tk.Label(head, image=self.logo, bg=T.PLUM).pack(side='left', padx=16, pady=12)
        except Exception:
            pass
        tb = tk.Frame(head, bg=T.PLUM)
        tb.pack(side='left', pady=12)
        tk.Label(tb, text="নূরের আঁকা", bg=T.PLUM, fg='white', font=(T.FONT, 26, 'bold')).pack(anchor='w')
        tk.Label(tb, text="ছবি আঁকার যাদুকর  ✨", bg=T.PLUM, fg=T.SUN, font=(T.FONT, 13)).pack(anchor='w')
        tk.Frame(p, bg=T.SUN, height=5).pack(fill='x')

        # কোথায় আঁকবেন
        c0 = T.card(p, '🎨', "কোথায় আঁকবেন?", T.PURPLE)
        self.v_profile = tk.StringVar(value=self.cfg.get('profile', 'A'))
        for key in ('A', 'B', 'X'):
            tk.Radiobutton(c0, text=PROFILES[key]['name'], variable=self.v_profile, value=key, bg=T.CARD,
                           activebackground=T.CARD, fg=T.INK, font=(T.FONT, 12), anchor='w', justify='left',
                           wraplength=540, command=self.on_profile).pack(fill='x', pady=1)

        # ধাপ ১
        c1 = T.card(p, '১', "কী আঁকবেন? ছবি বাছুন, অথবা নাম লিখুন", T.CORAL)
        FB(c1, "📁  ছবি বাছুন", self.choose_image, bg=T.CORAL, parent_bg=T.CARD).pack(fill='x', pady=4)
        self.lbl_src = tk.Label(c1, text="(এখনো ছবি বাছা হয়নি)", bg=T.CARD, fg=T.SOFT, font=(T.FONT, 11))
        self.lbl_src.pack(anchor='w')
        tk.Label(c1, text="অথবা নাম লিখুন — যেমন: গরু, কাপকেক, জিরাফ, cat, car", bg=T.CARD, fg=T.INK,
                 font=(T.FONT, 11)).pack(anchor='w', pady=(8, 2))
        orow = tk.Frame(c1, bg=T.CARD)
        orow.pack(fill='x')
        self.v_obj = tk.StringVar(value='')
        tk.Entry(orow, textvariable=self.v_obj, font=(T.FONT, 15), relief='flat', bg='#FFF8E6',
                 highlightthickness=2, highlightbackground=T.SUN, highlightcolor=T.CORAL).pack(side='left', fill='x', expand=True, ipady=6)
        FB(orow, "🪄 বানাও", self.draw_object, bg=T.SUN, fg=T.INK, parent_bg=T.CARD, width=130, height=46).pack(side='left', padx=(8, 0))
        tk.Label(c1, text="আছে: " + ", ".join(library.all_names()), bg=T.CARD, fg=T.SOFT, font=(T.FONT, 9),
                 wraplength=540, justify='left').pack(anchor='w', pady=(4, 0))

        # ধাপ ২
        c2 = T.card(p, '২', "কোথায় আঁকবেন? ক্যানভাসের জায়গা দেখান", T.TEAL)
        FB(c2, "🖱  মাউস টেনে জায়গা বাছুন", self.select_area, bg=T.TEAL, parent_bg=T.CARD).pack(fill='x', pady=4)
        FB(c2, "🔍  প্রোগ্রাম নিজে খুঁজে নিক", self.auto_area, bg=T.SKY, parent_bg=T.CARD, height=46).pack(fill='x', pady=2)
        self.lbl_area = tk.Label(c2, text="(জায়গা বাছা হয়নি)", bg=T.CARD, fg=T.SOFT, font=(T.FONT, 11))
        self.lbl_area.pack(anchor='w')

        # ধাপ ৩
        c3 = T.card(p, '৩', "বাটন চেনান (একবারই করতে হয়)", T.PURPLE)
        tk.Label(c3, text="গেমের ব্রাশ ও ফিল বাটন কোথায় — আমি মুখে বলে দেব, আপনি শুধু রঙিন গোল চিহ্ন টেনে বসাবেন।",
                 bg=T.CARD, fg=T.INK, font=(T.FONT, 11), wraplength=540, justify='left').pack(anchor='w')
        FB(c3, "🧭  বাটন চেনান", self.run_guide, bg=T.PURPLE, parent_bg=T.CARD).pack(fill='x', pady=4)
        self.lbl_guide = tk.Label(c3, text=self.guide_text(), bg=T.CARD, fg=T.SOFT, font=(T.FONT, 11),
                                  wraplength=540, justify='left')
        self.lbl_guide.pack(anchor='w')

        o = T.card(p, '⚙', "কেমন আঁকবেন?", T.CORAL)
        rb = dict(bg=T.CARD, activebackground=T.CARD, fg=T.INK, font=(T.FONT, 12), anchor='w')
        for text, val in (("রঙিন ছবি", 0), ("সাদা-কালো ছবি (নিজে ধরবে)", 1)):
            tk.Radiobutton(o, text=text, variable=self.v_bw, value=val, command=self.toggle_type, **rb).pack(fill='x')
        for name, text, on in (('bg', "ব্যাকগ্রাউন্ডও আঁকবে", 1), ('merge', "কাছাকাছি শেড এক রঙ করবে (সময় বাঁচে)", 1),
                               ('shade', "শেষে আলো-ছায়া (Opacity ৩০%)", 0), ('manual', "বালতি আমি নিজে দেব (শুধু আউটলাইন)", 0),
                               ('four', "⏱ ৪ মিনিটের প্রতিযোগিতা", 0),
                               ('ps', "Photoshop-এ আঁকব (হুবহু ভরাট)", 0), ('line', "লাইন আর্ট: প্রতিটা দাগ একবার", 0)):
            var = tk.IntVar(value=int(self.cfg.get(name, on)))
            setattr(self, 'v_' + name, var)
            tk.Checkbutton(o, text=text, variable=var, **rb).pack(fill='x')
        tk.Scale(o, from_=3, to=24, orient='horizontal', variable=self.v_colors, label="রঙের সংখ্যা", bg=T.CARD).pack(fill='x')

        # ধাপ ৪
        c4 = T.card(p, '৪', "আঁকা শুরু!", T.GREEN)
        br = tk.Frame(c4, bg=T.CARD)
        br.pack(fill='x', pady=(0, 4))
        tk.Label(br, text="গেমে তুলির সাইজ (px):", bg=T.CARD, fg=T.INK, font=(T.FONT, 12)).pack(side='left')
        FB(br, "−", lambda: self.bump_brush(-1), bg=T.SOFT, parent_bg=T.CARD, width=46, height=40, radius=12).pack(side='left', padx=6)
        tk.Label(br, textvariable=self.v_small, bg=T.CARD, fg=T.CORAL, font=(T.FONT, 20, 'bold'), width=3).pack(side='left')
        FB(br, "+", lambda: self.bump_brush(1), bg=T.SOFT, parent_bg=T.CARD, width=46, height=40, radius=12).pack(side='left', padx=6)
        tk.Label(c4, text="👉 গেমে তুলির সাইজ ঠিক এই px-এ রাখুন (আমি বলে দেব)", bg=T.CARD, fg=T.SOFT,
                 font=(T.FONT, 10)).pack(anchor='w')
        FB(c4, "👁  আগে দেখে নিন — আঁকলে কেমন হবে", self.preview_only, bg=T.SKY, parent_bg=T.CARD,
           height=56).pack(fill='x', pady=(8, 0))
        FB(c4, "🚀  আঁকা শুরু করুন", self.start_simple, bg=T.GREEN, parent_bg=T.CARD, height=66,
           font=(T.FONT, 18, 'bold'), radius=22).pack(fill='x', pady=8)
        self.lbl_status = tk.Label(c4, text="", bg=T.CARD, fg=T.INK, font=(T.FONT, 11), wraplength=540, justify='left')
        self.lbl_status.pack(anchor='w')
        self.lbl_est = tk.Label(c4, text="", bg=T.CARD, fg=T.SKY, font=(T.FONT, 12, 'bold'), wraplength=540, justify='left')
        self.lbl_est.pack(anchor='w', pady=2)
        self.box_layers = tk.Frame(c4, bg=T.CARD)
        self.box_layers.pack(fill='x')
        self.lbl_prev = tk.Label(c4, bg=T.CARD)
        self.lbl_prev.pack(pady=6)

        # নিচের সারি
        foot = tk.Frame(p, bg=T.BG)
        foot.pack(fill='x', padx=18, pady=10)
        FB(foot, "⚙ অ্যাডভান্সড", self.open_advanced, bg='#8C7FB0', width=150, height=44, radius=14).pack(side='left', padx=4)
        FB(foot, "❓ সাহায্য", self.show_help, bg=T.SKY, width=120, height=44, radius=14).pack(side='left', padx=4)
        self.btn_voice = FB(foot, "🔊 ভয়েস চালু" if self.voice_on() else "🔇 ভয়েস বন্ধ", self.toggle_voice, bg=T.CORAL,
                            width=150, height=44, radius=14)
        self.btn_voice.pack(side='left', padx=4)
        tk.Label(p, text="⌨  F8 = পজ / চালু        Esc = থামান", bg=T.BG, fg=T.SOFT, font=(T.FONT, 11, 'bold')).pack(pady=(0, 16))

    def open_advanced(self):
        self.adv.deiconify()
        self.adv.lift()

    def bump_brush(self, d):
        v = max(1, min(30, int(self.v_small.get()) + d))
        self.v_small.set(v)
        self.cfg['brush_small'] = v
        save_settings(self.cfg)
        self.say("গেমে তুলির সাইজ %d করুন" % v, "Set the game brush size to %d" % v)

    def show_help(self):
        messagebox.showinfo(APP_NAME,
                            "🎨 খুব সহজ — ৪টা ধাপ:\n\n"
                            "১) ছবি বাছুন, অথবা নাম লিখে ‘বানাও’ চাপুন (গরু, কাপকেক...)\n"
                            "২) গেমের ক্যানভাসের ওপর মাউস টেনে জায়গা দেখান\n"
                            "৩) ‘বাটন চেনান’ — আমি বলব, আপনি রঙিন গোল চিহ্ন টেনে গেমের বাটনে বসাবেন (একবারই)\n"
                            "৪) গেমে তুলির সাইজ মিলিয়ে ‘আঁকা শুরু’ চাপুন\n\n"
                            "⏸ F8 = পজ / চালু        ⏹ Esc = থামান\n"
                            "অ্যাপ নিজেই বলে দেবে কখন কী করতে হবে।")

    # ------------------------------------------------------------- প্রোফাইল
    def on_profile(self):
        self.apply_profile(self.v_profile.get(), announce=True)

    def apply_profile(self, key, announce=True):
        pr = PROFILES.get(key, PROFILES['A'])
        self.cfg['profile'] = key
        self.cfg['tool_keys'] = dict(pr['keys'])
        self.v_hotkeys.set(1 if pr['hotkeys'] else 0)
        self.v_mode.set(pr['mode'])
        self.v_fillp.set(1 if pr['fillp'] else 0)
        self.preset(pr['timing'])
        if key in ('A', 'B'):
            self.v_small.set(5)
            self.v_fg.set(1)
            self.toggle_type()
        self.read_ui()
        if hasattr(self, 'lbl_guide'):
            self.lbl_guide.configure(text=self.guide_text())
        if announce:
            self.say("ঠিক আছে। এখন বাটন চেনানোর ধাপটা করুন", "OK. Now teach me the buttons")

    # ------------------------------------------------------------- বাটন চেনানো (গাইড)
    def guide_text(self):
        tp = self.cfg.get('tool_pos') or {}
        names = {'brush': 'ব্রাশ', 'fill': 'ফিল', 'undo': 'আনডু'}
        got = [names[k] for k in ('brush', 'fill', 'undo') if tp.get(k)]
        n = len(self.cfg.get('swatches') or [])
        if not got and not n:
            return "এখনো চেনানো হয়নি — না চেনালেও চলবে (তখন কীবোর্ড শর্টকাট ব্যবহার হবে)।"
        return "✔ চেনা আছে: " + (", ".join(got) if got else "—") + ("   |   রঙের ঘর: %d টি" % n if n else "")

    def run_guide(self):
        pr = PROFILES.get(self.cfg.get('profile', 'A'), PROFILES['A'])
        steps = [
            {'key': 'brush', 'title': "ব্রাশ বাটন", 'label': "ব্রাশ", 'color': '#FF4D4D',
             'bn': "লাল গোল চিহ্নটা মাউস দিয়ে টেনে গেমের ব্রাশ বাটনের ঠিক ওপরে বসান।\n👉 " + pr['brush_hint'],
             'en': "Drag the red circle and put it on the brush button of the game."},
            {'key': 'fill', 'title': "ফিল (বালতি) বাটন", 'label': "ফিল", 'color': '#2EA3FF',
             'bn': "নীল গোল চিহ্নটা টেনে ফিল বাটনের ওপর বসান — যেটা রঙ ভরে দেয়।\n👉 " + pr['fill_hint'],
             'en': "Drag the blue circle onto the fill bucket button."},
            {'key': 'undo', 'title': "আনডু (পেছনে) বাটন", 'label': "আনডু", 'color': '#FFB703', 'optional': True,
             'bn': "হলুদ গোল চিহ্নটা আনডু বাটনের ওপর বসান। ভুল হলে প্রোগ্রাম এটা চেপে পেছনে ফিরবে। না চাইলে ‘বাদ দিন’।\n👉 " + pr['undo_hint'],
             'en': "Put the yellow circle on the undo button, or skip."},
            {'key': 'palette', 'title': "রঙের ঘর (ঐচ্ছিক)", 'label': "রঙ", 'color': '#9B5DE5', 'optional': True, 'multi': True,
             'bn': "গেমে যত রঙের ঘর আছে, প্রতিটার ওপর একটা করে বেগুনি চিহ্ন বসান। নতুন চিহ্ন আনতে ‘আরেকটা রঙ’ চাপুন। রঙ নিজে বদলাতে না চাইলে ‘বাদ দিন’।",
             'en': "Put a purple circle on each color box. Press add for more, or skip."},
        ]
        self.say("চলুন বাটন চেনাই। আমি বলব, আপনি শুধু রঙিন গোল চিহ্ন টেনে বসাবেন", "Let's teach me the buttons. Just drag the colored circles.")
        guide_mod.Guide(self, steps, self.after_guide)

    def after_guide(self, res):
        tp = {}
        for k in ('brush', 'fill', 'undo'):
            if res.get(k):
                tp[k] = [int(res[k][0][0]), int(res[k][0][1])]
        self.cfg['tool_pos'] = tp
        pal = res.get('palette') or []
        self.root.after(700, lambda: self._sample_palette(pal))

    def _sample_palette(self, pts):
        samples = []
        for (x, y) in pts:
            img = winmouse.grab_region(x - 4, y - 4, 9, 9)
            if img is None:
                continue
            col = np.median(img.reshape(-1, 3), axis=0)
            samples.append([int(x), int(y), int(col[0]), int(col[1]), int(col[2])])
        self.cfg['swatches'] = samples
        save_settings(self.cfg)
        self.root.deiconify()
        try:
            self.lbl_calib.configure(text=self.calib_text())
        except Exception:
            pass
        self.lbl_guide.configure(text=self.guide_text())
        self.update_estimate()
        self.say("বাটন চেনানো শেষ। ধন্যবাদ!", "Done. Thank you!")
        if self.cfg.get('tool_pos') and winmouse.IS_WIN:
            if messagebox.askyesno(APP_NAME, "প্রোগ্রাম এখন বাটনগুলো একবার চেপে দেখাবে — ঠিকমতো চাপছে কিনা দেখতে চান?\n(গেম সামনে রাখুন)"):
                self.test_buttons()

    def test_buttons(self):
        tp = self.cfg.get('tool_pos') or {}
        if not tp or not winmouse.IS_WIN:
            return
        self.root.withdraw()
        mode = self.cfg['mouse_mode']

        def work():
            try:
                mouse = winmouse.Mouse(mode)
                pt = painter.Painter(mouse, winmouse.Keys(), [], (0, 0),
                                     {'hold_ms': 150, 'off_ms': 300, 'settle_ms': 300, 'travel': 'slow',
                                      'travel_step': 12, 'travel_delay_ms': 6}, lambda k, **kw: None)
                self.q.put(('say', "৩ সেকেন্ড পরে শুরু। গেমটা সামনে রাখুন", "Starting in three seconds. Keep the game in front."))
                time.sleep(3.5)
                for key, bn, en in (('brush', 'ব্রাশ', 'brush'), ('fill', 'ফিল', 'fill')):
                    if tp.get(key):
                        self.q.put(('say', "এখন %s বাটন চাপছি" % bn, "Now clicking the %s button" % en))
                        time.sleep(1.2)
                        pt.click_at(tp[key][0], tp[key][1], absolute=True)
                        time.sleep(2.2)
                self.q.put(('tested',))
            except Exception as ex:
                self.q.put(('proc_err', str(ex)))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- শুরু (সহজ)
    def start_simple(self):
        if self.painter is not None or self.busy:
            return
        if self.img is None:
            self.say("আগে ছবি বাছুন, অথবা একটা নাম লিখুন", "First choose a picture or type a name")
            messagebox.showinfo(APP_NAME, "ধাপ ১: আগে ছবি বাছুন, অথবা একটা বস্তুর নাম লিখে ‘বানাও’ চাপুন")
            return
        if self.fit is None:
            self.say("এবার ক্যানভাসের জায়গা দেখান", "Now show me the canvas area")
            messagebox.showinfo(APP_NAME, "ধাপ ২: ক্যানভাসের জায়গা বাছুন")
            return
        self._auto_start = True
        self.process()

    def preview_only(self):
        if self.painter is not None or self.busy:
            return
        if self.img is None or self.fit is None:
            messagebox.showinfo(APP_NAME, "আগে ছবি বাছুন (ধাপ ১) আর আঁকার জায়গা দেখান (ধাপ ২)")
            return
        self._auto_start = False
        self._preview = True
        self.process()

    def show_preview(self, prev):
        old = getattr(self, 'pv', None)
        if old is not None and old.winfo_exists():
            old.destroy()
        win = self.pv = tk.Toplevel(self.root)
        win.title("আঁকলে যেমন হবে")
        side = min(520, (self.root.winfo_screenwidth() - 80) // 2)
        win.photos = (bgr_to_photo(self.img, side), bgr_to_photo(prev, side))
        for col, (title, ph) in enumerate(zip(("আসল ছবি", "আঁকলে যেমন হবে"), win.photos)):
            tk.Label(win, text=title, font=('Nirmala UI', 13, 'bold')).grid(row=0, column=col, pady=4)
            tk.Label(win, image=ph, relief='solid', bd=1).grid(row=1, column=col, padx=8)
        tk.Label(win, text=self.lbl_est.cget('text'), wraplength=900, fg='#06c').grid(row=2, column=0, columnspan=2, pady=6)

        def go():
            win.destroy()
            self.start()
        tk.Button(win, text="🚀 এটাই আঁকো", font=('Nirmala UI', 13, 'bold'), bg='#d9f2d9',
                  command=go).grid(row=3, column=0, pady=8)
        tk.Button(win, text="✖ বন্ধ করে সেটিং বদলাব", font=('Nirmala UI', 12),
                  command=win.destroy).grid(row=3, column=1, pady=8)
        win.lift()

    def scale(self, parent, text, var, a, b, res):
        tk.Label(parent, text=text, wraplength=560, justify='left').pack(anchor='w', padx=12 if parent is not self.box_bw and parent is not self.box_col else 0)
        s = tk.Scale(parent, from_=a, to=b, resolution=res, orient='horizontal', variable=var, length=420)
        s.pack(anchor='w', padx=12 if parent is not self.box_bw and parent is not self.box_col else 0)
        return s

    def toggle_type(self):
        if self.v_bw.get() == 1:
            self.box_col.pack_forget()
            self.box_bw.pack(fill='x', padx=24)
        else:
            self.box_bw.pack_forget()
            self.box_col.pack(fill='x', padx=24)

    def read_ui(self):
        c = self.cfg
        c['bw'] = self.v_bw.get() == 1
        c['white'] = self.v_white.get() == 1
        c['thr'] = int(self.v_thr.get())
        c['colors'] = int(self.v_colors.get())
        c['skip_biggest'] = self.v_skip.get() == 1
        c['mode'] = int(self.v_mode.get())
        c['two_pass'] = self.v_two.get() == 1
        c['brush_big'] = int(self.v_big.get())
        c['brush_small'] = int(self.v_small.get())
        c['ratio'] = float(self.v_ratio.get())
        c['min_area'] = int(self.v_minarea.get())
        c['step'] = int(self.v_step.get())
        c['fill_step'] = int(self.v_fstep.get())
        c['delay'] = int(self.v_delay.get())
        c['hold'] = int(self.v_hold.get())
        c['off'] = int(self.v_off.get())
        c['travel'] = self.v_travel.get()
        c['travel_step'] = int(self.v_tstep.get())
        c['travel_delay'] = int(self.v_tdelay.get())
        c['settle'] = int(self.v_settle.get())
        c['verify'] = self.v_verify.get() == 1
        c['verify_passes'] = int(self.v_vpass.get())
        c['hotkeys'] = self.v_hotkeys.get() == 1
        c['fill_pause'] = self.v_fillp.get() == 1
        c['countdown'] = int(self.v_count.get())
        c['fg_pause'] = self.v_fg.get() == 1
        c['mouse_mode'] = self.v_mm.get()
        for k in ('bg', 'merge', 'shade', 'manual', 'four', 'ps', 'line'):
            c[k] = getattr(self, 'v_' + k).get() == 1
        c['skip_biggest'] = not c['bg']
        c['mode'] = 1 if c['manual'] else 0
        c['two_pass'] = True
        c['speed'] = 1.0
        if c['manual']:
            c['verify'] = False
        save_settings(c)
        c['ratio'] = min(c['ratio'], 0.5)
        if c['ps']:
            c.update(delay=3, step=3, fill_step=6, hold=25, off=50, settle=40, travel='jump')
        if c['ps'] or c['line']:
            c['verify'] = False
        if c['four']:
            c.update(colors=min(c['colors'], 8), merge=True, min_area=max(c['min_area'], 40), brush_big=16,
                     brush_small=7, step=4, fill_step=10, delay=8, hold=60, off=120, settle=150,
                     travel_step=30, travel_delay=5, verify=False)

    def preset(self, name):
        # (সরু স্টেপ, ভরাট স্টেপ, বিরতি ms, অপেক্ষা ms, কালি-বন্ধ ms, যাত্রা, যাত্রা-স্টেপ, যাত্রা-বিরতি, থিতু ms)
        vals = {'game': (2, 5, 18, 200, 1000, 'slow', 6, 14, 700),
                'mid': (3, 6, 12, 80, 300, 'slow', 10, 8, 250),
                'fast': (8, 12, 0, 4, 0, 'jump', 20, 1, 20)}[name]
        self.v_step.set(vals[0])
        self.v_fstep.set(vals[1])
        self.v_delay.set(vals[2])
        self.v_hold.set(vals[3])
        self.v_off.set(vals[4])
        self.v_travel.set(vals[5])
        self.v_tstep.set(vals[6])
        self.v_tdelay.set(vals[7])
        self.v_settle.set(vals[8])

    def fast_mode(self):
        self.preset('fast')
        self.v_fillp.set(0)
        self.v_verify.set(0)
        self.v_count.set(3)
        self.v_mm.set('input')
        messagebox.showinfo(APP_NAME, "ফাস্ট মোড চালু: বিরতি প্রায় নেই, এক লাফে যাত্রা, যাচাই বন্ধ।\n"
                                      "এটা দ্রুত ড্রয়িং অ্যাপের জন্য। ফ্রেম-সীমিত গেমে লাফানো দাগ আসবে — সেখানে ‘Roblox সেটিং’ ব্যবহার করুন।")

    def roblox_preset(self):
        self.preset('game')
        self.v_mode.set(3)
        self.v_bw.set(1)
        self.v_small.set(5)
        self.v_hotkeys.set(1)
        self.v_fillp.set(1)
        self.v_fg.set(1)
        self.toggle_type()
        messagebox.showinfo(APP_NAME, "সেট হয়েছে: আউটলাইন + অটো ফিল, ধীর-নিরাপদ গতি, তুলি ৫px।\n"
                                      "গেমে তুলির Thickness ৫ px রাখুন, স্টেডি/স্মুদিং কমান, রঙ কালো রাখুন।\n"
                                      "আগে ‘টেস্ট ড্র’ দিয়ে দেখে নিন।")

    # ------------------------------------------------------------- গেমের UI শেখানো
    def calib_text(self):
        n = len(self.cfg.get('swatches') or [])
        sl = self.cfg.get('slider')
        return "প্যালেট: %s   |   তুলির স্লাইডার: %s" % (
            ("%d রঙ শেখা আছে — রঙ বদলাতে নিজে ক্লিক করবে" % n) if n else "শেখানো নেই — রঙ বদলাতে পজ করবে",
            "শেখা আছে — তুলির সাইজ নিজে বদলাবে" if sl else "শেখানো নেই — সাইজ বদলাতে পজ করবে")

    def clear_calibration(self):
        self.cfg['swatches'] = []
        self.cfg['slider'] = None
        save_settings(self.cfg)
        self.lbl_calib.configure(text=self.calib_text())

    def click_overlay(self, prompt, max_points, on_done):
        """পুরো স্ক্রিনে হালকা স্তর; ক্লিকের জায়গাগুলো সংগ্রহ করে। Enter = শেষ, Esc = বাতিল"""
        self.root.withdraw()
        top = tk.Toplevel(self.root)
        top.attributes('-fullscreen', True)
        top.attributes('-topmost', True)
        top.attributes('-alpha', 0.30)
        top.configure(bg='black')
        cv = tk.Canvas(top, bg='black', highlightthickness=0, cursor='crosshair')
        cv.pack(fill='both', expand=True)
        cv.create_text(40, 30, anchor='nw', fill='white', font=('Nirmala UI', 16), text=prompt)
        pts = []

        def click(e):
            if len(pts) >= max_points:
                return
            pts.append((e.x_root, e.y_root))
            cv.create_oval(e.x - 8, e.y - 8, e.x + 8, e.y + 8, outline='lime', width=3)
            if len(pts) >= max_points:
                finish()

        def finish(e=None):
            top.destroy()
            self.root.after(500, lambda: on_done(list(pts)))

        def cancel(e=None):
            top.destroy()
            self.root.deiconify()

        cv.bind('<ButtonPress-1>', click)
        top.bind('<Return>', finish)
        top.bind('<Escape>', cancel)
        top.focus_force()

    def calibrate_palette(self):
        def done(pts):
            samples = []
            for (x, y) in pts:
                img = winmouse.grab_region(x - 4, y - 4, 9, 9)
                if img is None:
                    continue
                col = np.median(img.reshape(-1, 3), axis=0)
                samples.append([int(x), int(y), int(col[0]), int(col[1]), int(col[2])])
            self.root.deiconify()
            if not samples:
                messagebox.showerror(APP_NAME, "রঙ পড়া গেল না (শুধু Windows-এ, Pillow লাগে)")
                return
            self.cfg['swatches'] = samples
            save_settings(self.cfg)
            self.lbl_calib.configure(text=self.calib_text())
            self.update_estimate()

        self.click_overlay("গেমের রঙের প্যালেটের প্রতিটা রঙের ঘরে একবার করে ক্লিক করুন (যত রঙ ইচ্ছা)।\n"
                           "শেষ হলে Enter চাপুন।  Esc = বাতিল", 40, done)

    def calibrate_slider(self):
        def done(pts):
            self.root.deiconify()
            if len(pts) < 2:
                return
            p1 = simpledialog.askinteger(APP_NAME, "স্লাইডারের বাঁ প্রান্তে তুলির সাইজ কত px?", initialvalue=1)
            p2 = simpledialog.askinteger(APP_NAME, "স্লাইডারের ডান প্রান্তে তুলির সাইজ কত px?", initialvalue=30)
            if not p1 or not p2 or p1 == p2:
                return
            (xa, ya), (xb, yb) = pts[0], pts[1]
            self.cfg['slider'] = {'x1': xa, 'x2': xb, 'y': int((ya + yb) / 2), 'p1': p1, 'p2': p2}
            save_settings(self.cfg)
            self.lbl_calib.configure(text=self.calib_text())

        self.click_overlay("তুলির সাইজ স্লাইডারের একদম বাঁ প্রান্তে ক্লিক করুন, তারপর একদম ডান প্রান্তে ক্লিক করুন।\n"
                           "Esc = বাতিল", 2, done)

    def apply_palette(self, stages):
        sw = self.cfg.get('swatches') or []
        if not sw:
            return
        for st in stages:
            col = st['color']
            best = min(sw, key=lambda t: (t[2] - col[0]) ** 2 + (t[3] - col[1]) ** 2 + (t[4] - col[2]) ** 2)
            st['swatch'] = (best[0], best[1])
            st['color'] = (best[2], best[3], best[4])
            if st.get('verify'):
                st['verify'] = dict(st['verify'], color=st['color'])

    # ------------------------------------------------------------- ট্রাভেল টেস্ট ও AI
    def travel_test(self):
        if self.rect is None:
            messagebox.showinfo(APP_NAME, "আগে আঁকার জায়গা বেছে নিন (ছবি না থাকলেও চলবে)")
            return
        if self.painter is not None:
            return
        self.read_ui()
        stages = [{'kind': 'draw', 'tool': 'brush', 'color': (0, 0, 0), 'brush': float(self.cfg['brush_small']),
                   'strokes': [], 'label': "ট্রাভেল টেস্ট — ৩ জোড়া দাগ"}]
        x0, y0 = self.rect[0], self.rect[1]
        self._launch(stages, (x0 + 10, y0 + 10), verify=False, runner='test')

    def ai_object(self):
        text = self.v_obj.get().strip()
        if not text:
            messagebox.showinfo(APP_NAME, "আগে বস্তুর নাম/বর্ণনা লিখুন")
            return
        self.read_ui()
        key, url, model = self.cfg['ai_key'], self.cfg['ai_url'], self.cfg['ai_model']
        self.lbl_status.configure(text="AI ছবি বানাচ্ছে… (কয়েক সেকেন্ড)")

        def work():
            img, msg = library.ai_generate(text, key, url, model)
            self.q.put(('online', img, msg))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- ছবি
    def choose_image(self):
        path = filedialog.askopenfilename(
            title="ছবি বাছাই করুন",
            filetypes=[("ছবি", "*.png *.jpg *.jpeg *.bmp *.webp"), ("সব ফাইল", "*.*")])
        if not path:
            return
        img = engine.load_image(path)
        if img is None:
            messagebox.showerror(APP_NAME, "ছবি খোলা যায়নি")
            return
        self.set_image(img, "%s  (%d×%d)" % (os.path.basename(path), img.shape[1], img.shape[0]))

    def set_image(self, img, label):
        self.img = img
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        colorful = float(((hsv[:, :, 1] > 60) & (hsv[:, :, 2] > 60)).mean()) > 0.03
        self.v_bw.set(0 if colorful else 1)
        if not colorful:
            t = cv2.threshold(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0]
            self.v_thr.set(int(min(220, max(60, t))))
        self.toggle_type()
        self.v_line.set(int(not colorful and (cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) < 128).mean() < 0.25))
        self.layers = []
        self.layer_stages = []
        self.lbl_src.configure(text=label)
        self.photo_src = bgr_to_photo(img, 300)
        self.lbl_prev.configure(image=self.photo_src)
        self.lbl_status.configure(text="ছবি নেওয়া হয়েছে — এবার আঁকার জায়গা বেছে নিন")
        self.lbl_est.configure(text="")
        self.refresh_layer_list()

    # ------------------------------------------------------------- বস্তুর নাম থেকে ছবি
    def draw_object(self):
        name = library.find(self.v_obj.get())
        if name is None:
            messagebox.showinfo(APP_NAME, "এই নামের বস্তু লাইব্রেরিতে নেই।\nআছে: " + ", ".join(library.all_names())
                                + "\n\n‘অনলাইনে খুঁজুন’ চেষ্টা করতে পারেন।")
            return
        self.set_image(library.render(name, 600), "বস্তু: %s" % name)
        self.v_bw.set(0)
        self.v_colors.set(5)
        self.v_skip.set(1)
        self.toggle_type()

    def online_object(self):
        text = self.v_obj.get().strip()
        if not text:
            messagebox.showinfo(APP_NAME, "আগে বস্তুর নাম লিখুন")
            return
        self.lbl_status.configure(text="অনলাইনে খোঁজা হচ্ছে…")

        def work():
            img, msg = library.online_fetch(text)
            self.q.put(('online', img, msg))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- ক্যানভাস নিজে খোঁজা
    def auto_area(self):
        if self.img is None:
            messagebox.showinfo(APP_NAME, "আগে ছবি বাছাই করুন")
            return
        self.root.withdraw()
        self.root.after(700, self._auto_area_grab)

    def _auto_area_grab(self):
        shot = winmouse.grab_screen()
        self.root.deiconify()
        if shot is None:
            messagebox.showerror(APP_NAME, "স্ক্রিন পড়া গেল না (শুধু Windows-এ চলে, Pillow লাগে)")
            return
        r = engine.detect_canvas(shot)
        if r is None:
            messagebox.showinfo(APP_NAME, "ক্যানভাস খুঁজে পাইনি — ড্রয়িং অ্যাপ সামনে রেখে আবার চেষ্টা করুন, বা নিজে টেনে বাছুন")
            return
        x, y, w, h = r
        self.select_area(preset=(x, y, x + w, y + h))

    # ------------------------------------------------------------- জায়গা বাছা
    def select_area(self, preset=None):
        if self.img is None:
            messagebox.showinfo(APP_NAME, "আগে ছবি বাছাই করুন")
            return
        iw, ih = self.img.shape[1], self.img.shape[0]
        self.root.withdraw()
        top = tk.Toplevel(self.root)
        top.attributes('-fullscreen', True)
        top.attributes('-topmost', True)
        top.attributes('-alpha', 0.35)
        top.configure(bg='black')
        cv = tk.Canvas(top, bg='black', highlightthickness=0, cursor='crosshair')
        cv.pack(fill='both', expand=True)
        st = {'p0': None, 'sel': preset}
        cv.create_text(40, 30, anchor='nw', fill='white', font=('Nirmala UI', 16),
                       text="ড্রয়িং অ্যাপের ক্যানভাসের ওপর মাউস টেনে জায়গা বাছুন (ছবি এর ভেতরে মাঝখানে বসবে)\n"
                            "ছাড়লে সবুজ বক্স = আসল আঁকার জায়গা।  Enter = ঠিক আছে,  Esc = বাতিল/আবার")

        def off():
            return top.winfo_rootx(), top.winfo_rooty()

        def draw_boxes():
            cv.delete('box')
            p0, sel = st['p0'], st['sel']
            if not sel:
                return
            ox, oy = off()
            x0, y0, x1, y1 = sel
            cv.create_rectangle(x0 - ox, y0 - oy, x1 - ox, y1 - oy, outline='red', width=2, tags='box')
            fw, fh = engine.fit_size(iw, ih, x1 - x0, y1 - y0)
            fx = x0 + (x1 - x0 - fw) // 2
            fy = y0 + (y1 - y0 - fh) // 2
            cv.create_rectangle(fx - ox, fy - oy, fx + fw - ox, fy + fh - oy, outline='lime', width=3, tags='box')
            cv.create_text(fx - ox + 6, fy - oy + 6, anchor='nw', fill='lime', font=('Nirmala UI', 14),
                           text="%d×%d px" % (fw, fh), tags='box')

        def press(e):
            st['p0'] = (e.x_root, e.y_root)
            st['sel'] = None

        def drag(e):
            if not st['p0']:
                return
            x0, y0 = st['p0']
            st['sel'] = (min(x0, e.x_root), min(y0, e.y_root), max(x0, e.x_root), max(y0, e.y_root))
            draw_boxes()

        def release(e):
            drag(e)

        def accept(e=None):
            sel = st['sel']
            if not sel or sel[2] - sel[0] < 40 or sel[3] - sel[1] < 40:
                return
            x0, y0, x1, y1 = sel
            fw, fh = engine.fit_size(iw, ih, x1 - x0, y1 - y0)
            self.rect = sel
            self.fit = (fw, fh)
            self.layers = []
            self.layer_stages = []
            top.destroy()
            self.root.deiconify()
            self.lbl_area.configure(text="আঁকার জায়গা: %d×%d px  (স্ক্রিন %d,%d)" % (fw, fh, x0 + (x1 - x0 - fw) // 2, y0 + (y1 - y0 - fh) // 2))
            self.lbl_status.configure(text="এবার ‘প্রসেস’ চাপুন")
            self.refresh_layer_list()

        def cancel(e=None):
            top.destroy()
            self.root.deiconify()

        if preset:
            top.after(150, draw_boxes)
        cv.bind('<ButtonPress-1>', press)
        cv.bind('<B1-Motion>', drag)
        cv.bind('<ButtonRelease-1>', release)
        top.bind('<Return>', accept)
        top.bind('<Escape>', cancel)
        top.focus_force()

    # ------------------------------------------------------------- প্রসেস
    def process(self):
        if self.busy:
            return
        if self.img is None:
            messagebox.showinfo(APP_NAME, "আগে ছবি বাছাই করুন")
            return
        if self.fit is None:
            messagebox.showinfo(APP_NAME, "আগে আঁকার জায়গা বেছে নিন")
            return
        self.read_ui()
        self.busy = True
        self.lbl_status.configure(text="প্রসেস হচ্ছে… (বড় ছবিতে কয়েক সেকেন্ড লাগে)")
        cfg = dict(self.cfg)
        img = self.img
        fit = self.fit
        threading.Thread(target=self._process_worker, args=(cfg, img, fit), daemon=True).start()

    def _special_worker(self, cfg, img, w, h):
        prev = np.full((h, w, 3), 255, np.uint8)

        def stage(col, brush, label, **kw):
            return dict(kind='draw', tool='brush', color=col, brush=brush, strokes=[], label=label, **kw)
        stages = []
        if cfg['line']:
            mask = cv2.cvtColor(engine.resize_to(img, w, h), cv2.COLOR_BGR2GRAY) <= cfg['thr']
            bs = engine.suggest_brush(mask)
            chains, thick = engine.lineart_strokes(mask, bs)
            stages.append(stage((0, 0, 0), bs, "লাইন আর্ট"))
            stages[0]['strokes'] = [(0, c, 'thin') for c in chains] + engine.layer_strokes(thick, bs, 0, 0.5, thin=False)
            prev[engine.simulate(stages[0]['strokes'], w, h, bs) > 0] = 0
            warn = "তুলি %d px রাখুন" % bs
        else:
            for col, poly in engine.flat_regions(img, w, h):
                if not stages or stages[-1]['color'] != col:
                    stages.append(stage(col, 1, "রঙ %d" % (len(stages) + 1), lasso=True))
                stages[-1]['strokes'].append((0, poly, 'lasso'))
                cv2.fillPoly(prev, [poly.astype(np.int32)], col)
            warn = "%d বার রঙ বদলাতে হবে" % len(stages)
        self.q.put(('processed', [((0, 0, 0), np.zeros((h, w), bool))], [stages], prev, warn))

    def _process_worker(self, cfg, img, fit):
        try:
            w, h = fit
            if cfg['ps'] or cfg['line']:
                self._special_worker(cfg, img, w, h)
                return
            layers = engine.build_layers(img, w, h, bw=cfg['bw'], draw_white=cfg['white'], thr=cfg['thr'],
                                         colors=cfg['colors'], min_area=cfg['min_area'],
                                         skip_biggest=cfg['skip_biggest'], merge=cfg['merge'])
            if not layers:
                self.q.put(('proc_err', "কিছু পাওয়া যায়নি — রঙ/সীমা বদলান"))
                return
            bs = float(cfg['brush_small'])
            bb = float(cfg['brush_big'])
            two = cfg['mode'] == 0 and cfg['two_pass'] and bb > bs * 1.5
            layer_stages = []

            def split(strokes):
                area = [it for it in strokes if engine.unpack(it)[2] != 'thin']
                thin = [it for it in strokes if engine.unpack(it)[2] == 'thin']
                return area, thin

            def draw_stage(col, brush, strokes, label):
                return {'kind': 'draw', 'tool': 'brush', 'color': col, 'brush': brush, 'strokes': strokes, 'label': label}

            for li, (col, mask) in enumerate(layers):
                stages = []
                nm = li + 1
                if li == 0 and not cfg['bw'] and cfg['mode'] != 1:
                    # base: প্রথম রঙে পুরো ছবির জায়গা ভরি, পরের রঙ ওপরে বসে; তাই মাঝে ফাঁকা থাকে না
                    union = np.zeros(mask.shape, np.uint8)
                    for _, m in layers:
                        union |= m.astype(np.uint8)
                    mask = cv2.morphologyEx(union, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
                if cfg['mode'] == 3:
                    clicks = []
                    s3 = engine.layer_strokes(mask, bs, 3, cfg['ratio'], 1e9, True, clicks)
                    area, thin = split(s3)
                    if area:
                        stages.append(draw_stage(col, bs, area, "রঙ %d: কালো এরিয়ার আউটলাইন, তুলি %d px" % (nm, bs)))
                    if clicks:
                        stages.append({'kind': 'click', 'tool': 'fill', 'color': col, 'brush': bs, 'strokes': [],
                                       'points': clicks, 'label': "রঙ %d: ফিল-ক্লিক (%d জায়গা)" % (nm, len(clicks))})
                    if thin:
                        stages.append(draw_stage(col, bs, thin, "রঙ %d: সরু ডিটেইল, তুলি %d px" % (nm, bs)))
                elif two:
                    a2, b2 = engine.layer_strokes_two(mask, bb, bs, cfg['ratio'])
                    if a2:
                        stages.append(draw_stage(col, bb, a2, "রঙ %d: বড় তুলিতে ভেতর, %d px" % (nm, bb)))
                    area, thin = split(b2)
                    if area:
                        stages.append(draw_stage(col, bs, area, "রঙ %d: ছোট তুলিতে কিনারা, %d px" % (nm, bs)))
                    if thin:
                        stages.append(draw_stage(col, bs, thin, "রঙ %d: সরু ডিটেইল, %d px" % (nm, bs)))
                elif cfg['mode'] == 2:
                    s2 = engine.layer_strokes(mask, bs, 2, cfg['ratio'])
                    if s2:
                        stages.append(draw_stage(col, bs, s2, "রঙ %d: মাঝের রেখা, তুলি %d px" % (nm, bs)))
                else:
                    sx = engine.layer_strokes(mask, bs, cfg['mode'], cfg['ratio'])
                    area, thin = split(sx)
                    if area:
                        stages.append(draw_stage(col, bs, area, "রঙ %d: এরিয়া, তুলি %d px" % (nm, bs)))
                    if thin:
                        stages.append(draw_stage(col, bs, thin, "রঙ %d: সরু ডিটেইল, তুলি %d px" % (nm, bs)))
                layer_stages.append(stages)
            if cfg.get('verify'):
                for (vcol, vmask), vst in zip(layers, layer_stages):
                    if vst:
                        vst[-1]['verify'] = {'mask': vmask, 'color': vcol}
            if cfg['shade'] and not cfg['bw'] and not cfg['manual']:
                L = cv2.cvtColor(engine.resize_to(img, w, h), cv2.COLOR_BGR2GRAY).astype(int)
                dark = np.zeros((h, w), dtype=bool)
                lite = dark.copy()
                for _, m in layers:
                    base = np.median(L[m])
                    dark |= m & (L < base - 25)
                    lite |= m & (L > base + 25)
                for col, m, name in (((0, 0, 0), dark, "ছায়া"), ((255, 255, 255), lite, "আলো")):
                    sx = engine.layer_strokes(engine.cleanup(m, 60), bs, 0, cfg['ratio'])
                    if sx:
                        layer_stages.append([dict(draw_stage(col, bs, sx, name), opacity=30)])
            # প্রিভিউ: যে ক্রমে আঁকা হবে সেই ক্রমেই
            prev = np.full((h, w, 3), 32 if (cfg['bw'] and cfg['white']) else 255, np.uint8)
            sw = cfg.get('swatches') or []
            for stages in layer_stages:
                for stg in stages:
                    col = stg['color']
                    if sw:
                        t = min(sw, key=lambda t: sum((t[2 + n] - col[n]) ** 2 for n in range(3)))
                        col = t[2:5]
                    ink = engine.simulate(stg['strokes'], w, h, stg['brush']) > 0
                    a = stg.get('opacity', 100) / 100.0
                    prev[ink] = (prev[ink] * (1 - a) + np.array(col) * a).astype(np.uint8)
            warn = ""
            try:
                sug = engine.suggest_brush(layers[0][1])
                warn += "  💡 ছবির লাইন/দাগের সাধারণ মোটা ≈ %d px — তুলি এর কাছাকাছি রাখুন (এখন %d px)" % (sug, bs)
            except Exception:
                pass
            self.q.put(('processed', layers, layer_stages, prev, warn))
        except Exception as ex:
            self.q.put(('proc_err', "সমস্যা: %s" % ex))

    def refresh_layer_list(self):
        for wdg in self.box_layers.winfo_children():
            wdg.destroy()
        self.var_inc = []
        if len(self.layers) < 2:
            return
        tk.Label(self.box_layers, text="আঁকার ক্রম (বড় রঙ আগে) — যে রঙ আঁকবেন না তার টিক তুলে দিন:",
                 bg=T.CARD, fg=T.INK, wraplength=520, justify='left').pack(anchor='w')
        for i, (col, mask) in enumerate(self.layers):
            v = tk.IntVar(value=self.include[i] if i < len(self.include) and not self.include[i] is None else 1)
            self.var_inc.append(v)
            row = tk.Frame(self.box_layers, bg=T.CARD)
            tk.Label(row, bg=hexcolor(col), width=3).pack(side='left', padx=4)
            area = 100.0 * mask.sum() / mask.size
            tk.Checkbutton(row, text="রঙ %d — %.0f%% জায়গা" % (i + 1, area), variable=v,
                           command=self.update_estimate, bg=T.CARD, activebackground=T.CARD).pack(side='left')
            row.pack(anchor='w')

    def selected_stages(self):
        out = []
        for i, stages in enumerate(self.layer_stages):
            on = True
            if i < len(self.var_inc):
                on = self.var_inc[i].get() == 1
            if on:
                out.extend(stages)
        return out

    def update_estimate(self):
        stages = self.selected_stages()
        if not stages:
            self.lbl_est.configure(text="অন্তত একটা রঙ বেছে রাখুন")
            return
        step = max(1, int(self.cfg['step']))
        fstep = max(step, int(self.cfg['fill_step']))
        delay = float(self.cfg['delay'])
        hold = float(self.cfg['hold'])
        off = float(self.cfg['off'])
        total = 0.0
        strokes = 0
        clicks = 0
        for stg in stages:
            if stg.get('kind') == 'click':
                total += engine.estimate_clicks(len(stg['points']), max(hold, float(self.cfg['settle']) / 1.5), off)
                clicks += len(stg['points'])
            else:
                total += engine.estimate_seconds(stg['strokes'], step, delay, hold, off, fstep,
                                                 self.cfg['travel_step'] if self.cfg['travel'] == 'slow' else None,
                                                 float(self.cfg['travel_delay']), float(self.cfg['settle']))
                strokes += len(stg['strokes'])
        pauses = max(0, len(stages) - 1)
        self.lbl_est.configure(text="⏱ আনুমানিক সময়: %s  (স্ট্রোক %d, ফিল-ক্লিক %d%s)%s" % (
            fmt_time(total), strokes, clicks,
            ", মাঝে কয়েকবার পজ — রঙ/তুলি/টুল বদলাতে" if pauses else "",
            "  + যাচাই-মেরামত" if self.cfg.get('verify') else ""))

    # ------------------------------------------------------------- শুরু
    def start(self):
        if self.painter is not None:
            return
        if not self.layer_stages:
            messagebox.showinfo(APP_NAME, "আগে ‘প্রসেস’ করুন")
            return
        self.read_ui()
        stages = [dict(st) for st in self.selected_stages()]
        if not stages:
            messagebox.showinfo(APP_NAME, "অন্তত একটা রঙ বেছে রাখুন")
            return
        self.apply_palette(stages)
        x0, y0, x1, y1 = self.rect
        fw, fh = self.fit
        origin = (x0 + (x1 - x0 - fw) // 2, y0 + (y1 - y0 - fh) // 2)
        self._launch(stages, origin)

    def test_draw(self):
        if self.rect is None:
            messagebox.showinfo(APP_NAME, "আগে আঁকার জায়গা বেছে নিন")
            return
        if self.painter is not None:
            return
        self.read_ui()
        f32 = np.float32
        sq = np.array([[20, 20], [120, 20], [120, 120], [20, 120], [20, 20], [120, 20], [120, 20]], f32)
        diag = np.array([[160, 20], [260, 120]], f32)
        zig = np.array([[20, 170], [60, 210], [100, 170], [140, 210], [180, 170], [220, 210]], f32)
        dots = [np.array([[x, 260]], f32) for x in (30, 70, 110)]
        strokes = [(0, sq), (1, diag), (2, zig)] + [(3 + i, d) for i, d in enumerate(dots)]
        bs = float(self.cfg['brush_small'])
        stages = [{'kind': 'draw', 'tool': 'brush', 'color': (0, 0, 0), 'brush': bs, 'strokes': strokes,
                   'label': "টেস্ট: তুলি %d px" % bs}]
        if self.cfg['mode'] == 3:
            stages.append({'kind': 'click', 'tool': 'fill', 'color': (0, 0, 0), 'brush': bs, 'strokes': [],
                           'points': [(70, 70)], 'label': "টেস্ট: ফিল-ক্লিক"})
        x0, y0 = self.rect[0], self.rect[1]
        self._launch(stages, (x0 + 10, y0 + 10), verify=False)

    def _launch(self, stages, origin, verify=True, runner='run'):
        if not winmouse.IS_WIN:
            messagebox.showerror(APP_NAME, "এই প্রোগ্রাম এখন শুধু Windows-এ মাউস চালাতে পারে")
            return
        pcfg = {'step': self.cfg['step'], 'fill_step': self.cfg['fill_step'], 'delay_ms': self.cfg['delay'],
                'hold_ms': self.cfg['hold'], 'off_ms': self.cfg['off'],
                'fg_pause': self.cfg['fg_pause'], 'hotkeys': self.cfg['hotkeys'],
                'fill_pause': self.cfg['fill_pause'], 'ratio': self.cfg['ratio'],
                'verify': bool(self.cfg['verify'] and verify), 'verify_passes': self.cfg['verify_passes'],
                'canvas': self.fit, 'travel': self.cfg['travel'], 'travel_step': self.cfg['travel_step'],
                'travel_delay_ms': self.cfg['travel_delay'], 'settle_ms': self.cfg['settle'],
                'slider': self.cfg.get('slider'),
                'tool_pos': self.cfg.get('tool_pos') or {}, 'tool_keys': self.cfg.get('tool_keys') or {}}
        try:
            mouse = winmouse.Mouse(self.cfg['mouse_mode'])
            self._alt_mouse = winmouse.Mouse('cursor' if self.cfg['mouse_mode'] == 'input' else 'input')
        except Exception as ex:
            messagebox.showerror(APP_NAME, str(ex))
            return
        keys = winmouse.Keys()
        self._runner = runner
        self.painter = painter.Painter(mouse, keys, stages, origin, pcfg, lambda k, **kw: self.q.put((k, kw)))
        if self.cfg.get('four') and runner == 'run':
            need = sum(self.painter._stage_ms(st) for st in stages) / 1000.0
            self.painter.speed = min(4.0, max(1.0, need / 200.0))
        self.make_panel(stages)
        self.root.withdraw()
        self.count_down(int(self.cfg['countdown']) if runner == 'test' else 0)

    def make_panel(self, stages):
        pn = tk.Toplevel(self.root)
        pn.title("আঁকা চলছে")
        pn.attributes('-topmost', True)
        try:
            pn.attributes('-toolwindow', True)
        except Exception:
            pass
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        pw, ph = 420, 320
        cands = [(sw - pw - 10, 10), (10, 10), (sw - pw - 10, sh - ph - 70), (10, sh - ph - 70)]
        rc = self.rect

        def overlap(c):
            if rc is None:
                return 0
            ix = max(0, min(c[0] + pw, rc[2]) - max(c[0], rc[0]))
            iy = max(0, min(c[1] + ph, rc[3]) - max(c[1], rc[1]))
            return ix * iy
        px, py = min(cands, key=overlap)
        pn.geometry("+%d+%d" % (px, py))
        pn.protocol('WM_DELETE_WINDOW', lambda: None)
        self.panel = pn
        self.pn_swatch = tk.Label(pn, width=4, bg=hexcolor(stages[0]['color']), relief='solid')
        self.pn_swatch.grid(row=0, column=0, rowspan=2, padx=6, pady=6, sticky='ns')
        self.pn_stage = tk.Label(pn, text=stages[0]['label'], anchor='w', width=36)
        self.pn_stage.grid(row=0, column=1, columnspan=2, sticky='w')
        self.pn_msg = tk.Label(pn, text="", anchor='w', fg='#06c', wraplength=300, justify='left')
        self.pn_msg.grid(row=1, column=1, columnspan=2, sticky='w')
        self.pn_bar = ttk.Progressbar(pn, length=300, maximum=100)
        self.pn_bar.grid(row=2, column=0, columnspan=3, padx=6, pady=4)
        self.pn_eta = tk.Label(pn, text="", anchor='w')
        self.pn_eta.grid(row=3, column=0, columnspan=3, sticky='w', padx=6)
        self.pn_btn = tk.Button(pn, text="পজ (F8)", width=12, command=self.toggle_pause)
        self.pn_btn.grid(row=4, column=0, columnspan=2, padx=6, pady=6)
        tk.Button(pn, text="থামান (Esc)", width=12, command=self.stop_draw).grid(row=4, column=2, padx=6, pady=6)
        self.pn_code = tk.Entry(pn, font=('Consolas', 22, 'bold'), width=10, justify='center')
        self.pn_code.grid(row=5, column=0, columnspan=3, pady=2)
        self.pn_tool = tk.Label(pn, font=('Nirmala UI', 11, 'bold'))
        self.pn_tool.grid(row=6, column=0, columnspan=3)
        row = tk.Frame(pn)
        row.grid(row=7, column=0, columnspan=3, pady=4)
        for text, cmd in (("⏪ ৩০ সে. (F6)", lambda: self.painter and self.painter.rewind()),
                          ("🐢 (F7)", lambda: self.painter and self.painter.faster(0.8)),
                          ("🐇 (F4)", lambda: self.painter and self.painter.faster(1.25))):
            tk.Button(row, text=text, command=cmd).pack(side='left', padx=3)
        self.pn_speed = tk.Label(row, text="%.1fx" % self.painter.speed)
        self.pn_speed.pack(side='left')

    def count_down(self, n):
        if self.painter is None:
            return
        if n > 0:
            self.pn_msg.configure(text="%d সেকেন্ড পরে শুরু… ড্রয়িং অ্যাপ সামনে আনুন, রঙ ও তুলি ঠিক করুন" % n)
            self.root.after(1000, lambda: self.count_down(n - 1))
        else:
            self.pn_msg.configure(text="আঁকা চলছে…")
            if getattr(self, '_runner', 'run') == 'test':
                threading.Thread(target=lambda: self.painter.run_test(getattr(self, '_alt_mouse', None)), daemon=True).start()
            else:
                threading.Thread(target=self.painter.run, daemon=True).start()

    def toggle_pause(self):
        pt = self.painter
        if pt is None:
            return
        if pt.paused:
            pt.resume()
        else:
            pt.pause()

    def stop_draw(self):
        if self.painter is not None:
            self.painter.stop()

    # ------------------------------------------------------------- থ্রেড থেকে আসা খবর
    def poll(self):
        try:
            while True:
                kind, data = self._get()
                self.handle(kind, data)
        except queue.Empty:
            pass
        except Exception:
            pass
        try:
            if self.panel is not None and self.painter is not None:
                x0 = self.panel.winfo_rootx()
                y0 = self.panel.winfo_rooty()
                self.painter.ignore_rects = [(x0, y0, x0 + self.panel.winfo_width(), y0 + self.panel.winfo_height())]
        except Exception:
            pass
        self.root.after(100, self.poll)

    def _get(self):
        item = self.q.get_nowait()
        if isinstance(item, tuple) and len(item) == 2 and isinstance(item[1], dict):
            return item[0], item[1]
        return item[0], list(item[1:])

    def handle(self, kind, data):
        if kind == 'proc_err':
            self.busy = False
            self._auto_start = False
            self._preview = False
            self.lbl_status.configure(text=data[0])
        elif kind == 'say':
            self.say(data[0], data[1] if len(data) > 1 else None)
        elif kind == 'tested':
            self.root.deiconify()
            self.say("পরীক্ষা শেষ", "Test finished")
        elif kind == 'processed':
            layers, layer_stages, prev, warn = data
            self.busy = False
            self.layers = layers
            self.layer_stages = layer_stages
            self.include = [1] * len(layers)
            self.refresh_layer_list()
            self.photo_prev = bgr_to_photo(prev, 420)
            self.lbl_prev.configure(image=self.photo_prev)
            self.lbl_status.configure(text="প্রস্তুত ✔ — রঙের স্তর: %d টি%s" % (len(layers), warn))
            self.update_estimate()
            if getattr(self, '_preview', False):
                self._preview = False
                self.show_preview(prev)
            if self._auto_start:
                self._auto_start = False
                b = int(self.cfg['brush_small'])
                self.say("গেমে তুলির সাইজ %d পিক্সেল করে নিন। এখন আঁকা শুরু হবে" % b,
                         "Set the game brush size to %d. Drawing will start now." % b)
                self.start()
        elif kind == 'stage' and self.panel is not None:
            stg = data['stage']
            self.pn_swatch.configure(bg=hexcolor(stg['color']))
            self.pn_stage.configure(text="ধাপ %d/%d — %s" % (data['index'] + 1, data['count'], stg['label']))
            code = hexcolor(stg['color']).upper()
            self.pn_code.delete(0, 'end')
            self.pn_code.insert(0, code)
            if data.get('need_change'):
                self.root.clipboard_clear()
                self.root.clipboard_append(code[1:] if stg.get('lasso') else code)
            self.pn_tool.configure(text="তুলি %d px   |   Opacity %d%%" % (stg['brush'], stg.get('opacity', 100)))
        elif kind == 'speed' and self.panel is not None:
            self.pn_speed.configure(text="%.1fx" % data['v'])
        elif kind == 'paused' and self.panel is not None:
            kd = data.get('kind')
            if kd == 'fill':
                self.say("আউটলাইন ঠিক আছে কিনা দেখুন। ঠিক থাকলে এফ-এইট চাপুন", "Check the outline. If good, press F8 to fill.")
            elif kd == 'change':
                self.say("ড্রয়িং অ্যাপে রঙ আর তুলির সাইজ ঠিক করুন, তারপর এফ-এইট চাপুন", "Set the color and brush, then press F8.")
            elif kd == 'fg':
                self.say("অন্য একটা উইন্ডো সামনে এসেছে। গেম সামনে আনুন, তারপর এফ-এইট চাপুন", "Another window came in front. Bring the game back, then press F8.")
            elif kd == 'leak':
                self.say("ফিল বাইরে ছড়িয়েছে। আনডু করে এফ-এইট চাপুন", "The fill leaked. Undo, then press F8.")
            if data.get('kind') == 'fill':
                self.pn_msg.configure(text="⏸ আউটলাইন ঠিক আছে কিনা দেখুন। রঙ ঠিক থাকলে F8 চাপুন — এবার প্রতিটা এলাকার ভেতরে ফিল ক্লিক হবে", fg='#c40')
                try:
                    self.root.bell()
                except Exception:
                    pass
            elif data.get('kind') in ('leak', 'tool'):
                self.pn_msg.configure(text="⏸ %s — %s" % (data.get('msg', ''), 'F8 চাপুন'), fg='#c40')
                try:
                    self.root.bell()
                except Exception:
                    pass
            elif data.get('kind') == 'change':
                self.pn_msg.configure(text="⏸ নিচের রঙ কোড (কপি হয়ে আছে) ও তুলি বসান, তারপর ▶ বা F8", fg='#c40')
                try:
                    self.root.bell()
                except Exception:
                    pass
            else:
                self.pn_msg.configure(text="⏸ %s — F8 চাপলে চলবে" % data.get('msg', 'পজ'), fg='#c40')
            self.pn_btn.configure(text="▶ চালু (F8)")
        elif kind == 'online':
            img, msg = data
            if img is None:
                self.lbl_status.configure(text=msg)
            else:
                self.set_image(img, msg)
                self.v_bw.set(0)
                self.v_colors.set(6)
                self.v_skip.set(1)
                self.toggle_type()
        elif kind == 'verifying' and self.panel is not None:
            self.pn_msg.configure(text="🔍 স্ক্রিন দেখে যাচাই হচ্ছে… (পাস %d/%d) — মাউস ছোঁবেন না" % (data['n'], data['total']), fg='#06c')
        elif kind == 'repair' and self.panel is not None:
            self.pn_msg.configure(text="🖌 ফাঁকা অংশ (%d px) আবার ভরা হচ্ছে — %d স্ট্রোক" % (data['missing'], data['n']), fg='#06c')
        elif kind == 'verified' and self.panel is not None:
            self.pn_msg.configure(text="✔ যাচাই শেষ — বাকি ফাঁকা: %d px" % data['missing'], fg='#080')
        elif kind == 'verify_skip' and self.panel is not None:
            self.pn_msg.configure(text="ℹ " + data.get('msg', ''), fg='#666')
        elif kind == 'resumed' and self.panel is not None:
            self.pn_msg.configure(text="আঁকা চলছে…", fg='#06c')
            self.pn_btn.configure(text="পজ (F8)")
        elif kind == 'progress' and self.panel is not None:
            self.pn_bar['value'] = data['pct']
            self.pn_eta.configure(text="%d%% — বাকি প্রায় %s" % (data['pct'], fmt_time(data['eta'])))
        elif kind == 'finished':
            res = data.get('result')
            if self.panel is not None:
                try:
                    self.panel.destroy()
                except Exception:
                    pass
            self.panel = None
            self.painter = None
            self.root.deiconify()
            self.lbl_status.configure(text="ড্রয়িং শেষ ✔" if res == 'done' else "থামানো হয়েছে")
            self.say("আঁকা শেষ! দারুণ হয়েছে" if res == 'done' else "আঁকা থামানো হয়েছে", "Drawing finished!" if res == 'done' else "Stopped")
            try:
                self.root.bell()
            except Exception:
                pass


def main():
    winmouse.make_dpi_aware()
    winmouse.fine_timer(True)
    root = tk.Tk()
    App(root)
    try:
        root.mainloop()
    finally:
        winmouse.fine_timer(False)


if __name__ == '__main__':
    main()
