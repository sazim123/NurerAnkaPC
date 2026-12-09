# -*- coding: utf-8 -*-
"""নূরের আঁকা — PC (Windows)। ছবি বেছে নিন, এলাকা বাছুন, ▶ শুরু। F8 = পজ, Esc = বন্ধ।"""
import json
import os
import queue
import sys
import threading
import time
import traceback

import winmouse
winmouse.set_dpi_aware()          # Tk তৈরির আগে

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox

from PIL import ImageTk

import drawer
import engine
from engine import Params, MODES

PROC_KEYS = ("mode", "detail", "thr", "edge", "gap", "brush", "levels", "colors", "minlen",
             "invert", "outline", "skip_white", "ask_color", "rot", "flip")

SLIDERS = [
    ("ডিটেইল % (কম = দ্রুত)", "detail", 20, 100),
    ("কালো-সীমা (০ = অটো)", "thr", 0, 230),
    ("ব্রাশ মোটা px (গেমের ব্রাশ সাইজ)", "brush", 1, 15),
    ("কলম বিরতি ms (জোড়া-দাগ হলে বাড়ান)", "pen_ms", 0, 250),
    ("আঁকার গতি (px/সেকেন্ড)", "speed", 200, 4000),
    ("শুরুর আগে অপেক্ষা (সেকেন্ড)", "delay", 0, 15),
    ("ছোট আকার/রেখা বাদ (px)", "minlen", 2, 40),
    ("স্কেচ: রেখার পরিমাণ", "edge", 2, 30),
    ("ছায়া: হ্যাচিং দূরত্ব px", "gap", 2, 14),
    ("ছায়ার স্তর (১–৪)", "levels", 1, 4),
    ("রঙের সংখ্যা", "colors", 2, 12),
]


def data_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "NurerAnkaPC")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = "."
    return d


def rects_overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    return ix * iy


class Hud:
    """ছোট ভাসমান স্ট্যাটাস বক্স (ক্লিক আটকায় না)"""

    def __init__(self, root, area):
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        try:
            self.top.attributes("-alpha", 0.92)
        except Exception:
            pass
        self.top.configure(bg="#202020")
        self.sw = tk.Label(self.top, width=3, bg="#202020")
        self.sw.pack(side="left", fill="y", padx=(6, 0), pady=6)
        self.lb = tk.Label(self.top, text="", fg="white", bg="#202020", justify="left",
                           wraplength=420, font=("Nirmala UI", 11))
        self.lb.pack(side="left", padx=8, pady=6)
        vx, vy, vw, vh = winmouse.virtual_screen()
        w, h = 470, 70
        cands = [(vx + 8, vy + 8), (vx + vw - w - 8, vy + 8),
                 (vx + 8, vy + vh - h - 60), (vx + vw - w - 8, vy + vh - h - 60)]
        best = min(cands, key=lambda c: rects_overlap((c[0], c[1], w, h), area))
        self.top.geometry("%dx%d%+d%+d" % (w, h, best[0], best[1]))
        winmouse.click_through(self.top)

    def set(self, text, color=None):
        try:
            self.lb.config(text=text)
            if color:
                self.sw.config(bg="#%02x%02x%02x" % tuple(color))
        except Exception:
            pass

    def close(self):
        try:
            self.top.destroy()
        except Exception:
            pass


class App:
    def __init__(self, root):
        self.root = root
        root.title("নূরের আঁকা — PC")
        root.geometry("1290x690")
        try:
            for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
                tkfont.nametofont(n).configure(family="Nirmala UI", size=10)
        except Exception:
            pass
        self.p = Params.from_dict(self._load())
        self.path = None
        self.area = None            # (x, y, w, h) স্ক্রিন পিক্সেলে
        self.result = None
        self.result_p = None
        self.result_wh = None
        self.busy = False
        self.hud = None
        self.q = queue.Queue()
        self.vars = {}
        self._photo = None
        self._build()
        root.after(100, self._poll)
        root.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------ সেটিং ফাইল
    def _file(self):
        return os.path.join(data_dir(), "settings.json")

    def _load(self):
        try:
            with open(self._file(), "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save(self):
        try:
            with open(self._file(), "w", encoding="utf-8") as f:
                json.dump(self.p.to_dict(), f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    # ------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill="x")
        for text, cmd in [("📂 ছবি বাছুন", self.pick_image), ("🔲 এলাকা বাছুন", self.pick_area),
                          ("👁 এলাকা দেখাও", self.show_area), ("⟳ ঘোরান", self.rotate),
                          ("⇋ উল্টান", self.flip)]:
            ttk.Button(top, text=text, command=cmd).pack(side="left", padx=3)
        self.lbl_file = ttk.Label(top, text="ছবি: —")
        self.lbl_file.pack(side="left", padx=12)
        self.lbl_area = ttk.Label(top, text="এলাকা: —")
        self.lbl_area.pack(side="left", padx=6)

        body = ttk.Frame(self.root, padding=6)
        body.pack(fill="both", expand=True)

        c1 = ttk.Frame(body)
        c1.pack(side="left", fill="y", padx=(0, 10))
        ttk.Label(c1, text="ড্রয়িং-এর ধরন", font=("Nirmala UI", 11, "bold")).pack(anchor="w")
        self.mode_var = tk.StringVar(value=self.p.mode)
        for key, label in MODES:
            ttk.Radiobutton(c1, text=label, value=key, variable=self.mode_var).pack(anchor="w", pady=2)
        ttk.Separator(c1).pack(fill="x", pady=8)
        for text, key in [("উজ্জ্বল অংশ আঁকবে (উল্টো)", "invert"),
                          ("আউটলাইনও আঁকবে (ভরাট/রঙিন)", "outline"),
                          ("সাদা/হালকা রঙ বাদ (রঙিন)", "skip_white"),
                          ("প্রতি রঙের আগে থামবে (রঙিন)", "ask_color")]:
            v = tk.BooleanVar(value=bool(getattr(self.p, key)))
            self.vars[key] = v
            ttk.Checkbutton(c1, text=text, variable=v).pack(anchor="w", pady=2)
        ttk.Separator(c1).pack(fill="x", pady=8)
        ttk.Label(c1, text="F8 = পজ / চালু\nEsc = বন্ধ\nআঁকার সময় মাউস ধরবেন না।\n\n"
                           "প্রথমে ‘🧪 কলম টেস্ট’ করে দেখুন — দাগের\nমাঝে জোড়া-রেখা এলে ‘কলম বিরতি’ বাড়ান।\n\n"
                           "গেমে অটোফিল থাকলে ‘🔲 আউটলাইন’ নিন:\nএক আকার শেষ করে পরের আকার, ফাঁকা\nজায়গায় কোনো দাগ পড়বে না।",
                  justify="left").pack(anchor="w")

        c2 = ttk.Frame(body)
        c2.pack(side="left", fill="y", padx=(0, 10))
        for i, (text, key, lo, hi) in enumerate(SLIDERS):
            v = tk.IntVar(value=int(getattr(self.p, key)))
            self.vars[key] = v
            tk.Scale(c2, from_=lo, to=hi, orient="horizontal", resolution=1, label=text,
                     variable=v, length=215).grid(row=i // 2, column=i % 2, padx=4, pady=2, sticky="w")

        c3 = ttk.Frame(body)
        c3.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(c3, width=420, height=440, bg="#eeeeee", highlightthickness=1)
        self.canvas.pack(fill="both", expand=True)
        self.lbl_info = ttk.Label(c3, text="", wraplength=420, justify="left")
        self.lbl_info.pack(anchor="w", pady=4)
        row = ttk.Frame(c3)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="⚙ প্রসেস / প্রিভিউ", command=self.process).pack(side="left", padx=3)
        ttk.Button(row, text="▶ শুরু", command=self.start).pack(side="left", padx=3)
        ttk.Button(row, text="🧪 কলম টেস্ট", command=self.pen_test).pack(side="left", padx=3)
        self.bar = ttk.Progressbar(c3, mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=4)
        self.lbl_status = ttk.Label(c3, text="প্রস্তুত — ছবি বাছুন", wraplength=420, justify="left")
        self.lbl_status.pack(anchor="w")

    def _read(self):
        d = self.p.to_dict()
        d["mode"] = self.mode_var.get()
        for k, v in self.vars.items():
            d[k] = v.get()
        return Params.from_dict(d)

    def status(self, t):
        self.lbl_status.config(text=t)

    # ------------------------------------------------ ছবি
    def pick_image(self):
        path = filedialog.askopenfilename(
            title="ছবি বাছুন",
            filetypes=[("ছবি", "*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff"), ("সব ফাইল", "*.*")])
        if not path:
            return
        try:
            engine.load_image(path)
        except Exception as e:
            messagebox.showerror("ছবি খোলা যায়নি", str(e))
            return
        self.path = path
        self.result = None
        self.lbl_file.config(text="ছবি: " + os.path.basename(path))
        self._refresh_src()
        self.status("ছবি নেওয়া হয়েছে — এলাকা বাছুন, তারপর ‘প্রসেস’ চাপুন")

    def _refresh_src(self):
        if not self.path:
            return
        try:
            im = engine.load_image(self.path, self.p.rot, self.p.flip)
            self._show(im)
        except Exception:
            pass

    def rotate(self):
        self.p.rot = (self.p.rot + 1) % 4
        self._refresh_src()
        self.status("ঘোরানো হয়েছে — আবার ‘প্রসেস’ চাপুন")

    def flip(self):
        self.p.flip = not self.p.flip
        self._refresh_src()
        self.status("উল্টানো হয়েছে — আবার ‘প্রসেস’ চাপুন")

    def _show(self, pil):
        cw = max(100, self.canvas.winfo_width())
        ch = max(100, self.canvas.winfo_height())
        im = pil.copy()
        im.thumbnail((cw - 4, ch - 4))
        self._photo = ImageTk.PhotoImage(im)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self._photo)

    # ------------------------------------------------ এলাকা
    def pick_area(self):
        self.root.withdraw()
        self.root.after(300, self._area_overlay)

    def _area_overlay(self):
        vx, vy, vw, vh = winmouse.virtual_screen()
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.geometry("%dx%d%+d%+d" % (vw, vh, vx, vy))
        top.attributes("-topmost", True)
        try:
            top.attributes("-alpha", 0.28)
        except Exception:
            pass
        top.configure(bg="black")
        cv = tk.Canvas(top, bg="black", highlightthickness=0, cursor="crosshair")
        cv.pack(fill="both", expand=True)
        cv.create_text(vw // 2, 50, fill="white", font=("Nirmala UI", 18),
                       text="ড্রয়িং এলাকা মাউস টেনে বাছুন (ডান-ক্লিক বা Esc = বাতিল)")
        st = {}

        def finish(area):
            top.destroy()
            self.root.deiconify()
            if area:
                self.area = area
                self.lbl_area.config(text="এলাকা: %d×%d" % (area[2], area[3]))
                self.status("এলাকা ঠিক হয়েছে — এবার ‘প্রসেস’ চাপুন")

        def press(e):
            st["x0"], st["y0"] = e.x, e.y
            st["r"] = cv.create_rectangle(e.x, e.y, e.x, e.y, outline="#00ffcc", width=3)

        def move(e):
            if "r" in st:
                cv.coords(st["r"], st["x0"], st["y0"], e.x, e.y)

        def release(e):
            if "x0" not in st:
                return
            x0, x1 = sorted((st["x0"], e.x))
            y0, y1 = sorted((st["y0"], e.y))
            if x1 - x0 >= 30 and y1 - y0 >= 30:
                finish((vx + x0, vy + y0, x1 - x0, y1 - y0))
            else:
                finish(None)

        cv.bind("<ButtonPress-1>", press)
        cv.bind("<B1-Motion>", move)
        cv.bind("<ButtonRelease-1>", release)
        cv.bind("<Button-3>", lambda e: finish(None))
        top.bind("<Escape>", lambda e: finish(None))
        cv.bind("<Escape>", lambda e: finish(None))
        top.focus_force()
        cv.focus_set()

    def show_area(self):
        if not self.area:
            messagebox.showinfo("এলাকা নেই", "আগে ‘এলাকা বাছুন’ চাপুন।")
            return
        ax, ay, aw, ah = self.area
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        try:
            top.attributes("-alpha", 0.55)
        except Exception:
            pass
        if self.result and self.result.preview is not None:
            r = self.result
            ox, oy = ax + (aw - r.fw) // 2, ay + (ah - r.fh) // 2
            top.geometry("%dx%d%+d%+d" % (r.fw, r.fh, ox, oy))
            self._ghost = ImageTk.PhotoImage(r.preview)
            tk.Label(top, image=self._ghost, bd=0).pack()
        else:
            top.geometry("%dx%d%+d%+d" % (aw, ah, ax, ay))
            top.configure(bg="#00aaff")
        winmouse.click_through(top)
        top.after(2500, top.destroy)

    # ------------------------------------------------ প্রসেস
    def process(self):
        if self.busy:
            return
        if not self.path:
            messagebox.showinfo("ছবি নেই", "আগে ‘ছবি বাছুন’।")
            return
        if not self.area:
            messagebox.showinfo("এলাকা নেই", "আগে ‘এলাকা বাছুন’ — যেখানে আঁকবেন সেই জায়গা।")
            return
        self.p = self._read()
        self._save()
        self.busy = True
        self.status("প্রসেস হচ্ছে…")
        p, path = self.p, self.path
        aw, ah = self.area[2], self.area[3]

        def work():
            try:
                im = engine.load_image(path, p.rot, p.flip)
                r = engine.build(im, aw, ah, p, progress=lambda m: self.q.put(("status", m)))
                self.q.put(("result", r, p, (aw, ah)))
            except Exception:
                self.q.put(("error", traceback.format_exc()))

        threading.Thread(target=work, daemon=True).start()

    def _stale(self):
        if self.result is None or self.result_p is None:
            return True
        cur = self._read().to_dict()
        old = self.result_p.to_dict()
        if any(cur[k] != old[k] for k in PROC_KEYS):
            return True
        return self.result_wh != (self.area[2], self.area[3])

    # ------------------------------------------------ আঁকা
    def start(self):
        if self.busy:
            return
        if not self.path or not self.area:
            messagebox.showinfo("প্রস্তুত নয়", "আগে ছবি বাছুন, এলাকা বাছুন, তারপর ‘প্রসেস’ চাপুন।")
            return
        if self._stale():
            messagebox.showinfo("আবার প্রসেস করুন", "সেটিং/এলাকা বদলেছে — আগে ‘প্রসেস / প্রিভিউ’ চাপুন।")
            return
        self.p = self._read()
        self._save()
        if self.result.count == 0:
            messagebox.showinfo("কিছু নেই", "কোনো রেখা পাওয়া যায়নি — সেটিং বদলে আবার প্রসেস করুন।")
            return
        self.busy = True
        r, area, p = self.result, self.area, self.p
        self.bar["value"] = 0
        self.hud = Hud(self.root, area)
        self.root.withdraw()
        threading.Thread(target=self._draw_thread, args=(r, area, p), daemon=True).start()

    def _countdown(self, keys, n):
        """False = Esc দিয়ে বাতিল"""
        for k in range(int(n), 0, -1):
            self.q.put(("hud", "শুরু হবে %d সেকেন্ডে… ড্রয়িং অ্যাপে একবার ক্লিক করে ফোকাস দিন (Esc = বাতিল)" % k, None))
            winmouse.beep(800, 80)
            t_end = time.time() + 1.0
            while time.time() < t_end:
                if keys.pressed(winmouse.VK_ESC):
                    return False
                time.sleep(0.03)
        return True

    def _draw_thread(self, r, area, p):
        q = self.q
        mouse = None
        try:
            winmouse.time_begin_period()
            keys = winmouse.get_keys()
            if not self._countdown(keys, p.delay):
                q.put(("finished", False, "বাতিল করা হয়েছে"))
                return
            ox = area[0] + (area[2] - r.fw) // 2
            oy = area[1] + (area[3] - r.fh) // 2
            mouse = winmouse.get_mouse()
            dr = drawer.Drawer(
                mouse, keys,
                status=lambda t, c=None: q.put(("hud", t, c)),
                progress=lambda d, t, eta: q.put(("progress", d, t, eta)),
                beep=winmouse.beep)
            q.put(("hud", "আঁকছে…  (F8 = পজ, Esc = বন্ধ)", None))
            ok = dr.run(r.layers, ox, oy, p.speed, 2.0, p.pen_ms)
            q.put(("finished", ok, "ড্রয়িং শেষ ✔" if ok else "থামানো হয়েছে"))
        except Exception:
            q.put(("error", traceback.format_exc()))
            q.put(("finished", False, "ত্রুটি হয়েছে"))
        finally:
            try:
                if mouse is not None:
                    mouse.up()
            except Exception:
                pass
            winmouse.time_end_period()

    # ------------------------------------------------ কলম টেস্ট
    def pen_test(self):
        if self.busy:
            return
        if not self.area:
            messagebox.showinfo("এলাকা নেই", "আগে ‘এলাকা বাছুন’ — টেস্টের দাগ ওই এলাকার মাঝখানে পড়বে।")
            return
        self.p = self._read()
        self._save()
        self.busy = True
        area, p = self.area, self.p
        self.hud = Hud(self.root, area)
        self.root.withdraw()
        threading.Thread(target=self._test_thread, args=(area, p), daemon=True).start()

    def _test_thread(self, area, p):
        q = self.q
        mouse = None
        try:
            winmouse.time_begin_period()
            keys = winmouse.get_keys()
            if not self._countdown(keys, max(3, p.delay)):
                q.put(("finished", False, "বাতিল করা হয়েছে"))
                return
            mouse = winmouse.get_mouse()
            dr = drawer.Drawer(mouse, keys, beep=winmouse.beep)
            step = max(24, min(90, (area[2] - 30) // 6))
            length = max(10, int(step * 0.45))
            q.put(("hud", "টেস্ট চলছে…", None))
            ok = dr.pen_test(area[0] + 15, area[1] + area[3] // 2, (0, 10, 20, 40, 80, 150),
                             length, step - length)
            q.put(("finished", ok, "টেস্ট শেষ" if ok else "থামানো হয়েছে"))
            if ok:
                q.put(("testdone",))
        except Exception:
            q.put(("error", traceback.format_exc()))
            q.put(("finished", False, "ত্রুটি হয়েছে"))
        finally:
            try:
                if mouse is not None:
                    mouse.up()
            except Exception:
                pass
            winmouse.time_end_period()

    # ------------------------------------------------ থ্রেড থেকে বার্তা
    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "status":
                    self.status(msg[1])
                elif kind == "result":
                    self.result, self.result_p, self.result_wh = msg[1], msg[2], msg[3]
                    self.busy = False
                    r = self.result
                    est = drawer.estimate(r.layers, msg[2].speed, msg[2].pen_ms)
                    self._show(r.preview)
                    self.lbl_info.config(
                        text="স্ট্রোক: %d • স্তর: %d • আনুমানিক সময়: %s" % (r.count, len(r.layers), drawer.fmt_time(est)))
                    self.status("প্রিভিউ প্রস্তুত — ঠিক থাকলে ▶ শুরু চাপুন")
                elif kind == "error":
                    self.busy = False
                    self.status("ত্রুটি হয়েছে")
                    try:
                        with open(os.path.join(data_dir(), "crash.txt"), "w", encoding="utf-8") as f:
                            f.write(msg[1])
                    except Exception:
                        pass
                    messagebox.showerror("ত্রুটি", msg[1][-900:])
                elif kind == "hud":
                    if self.hud:
                        self.hud.set(msg[1], msg[2])
                elif kind == "progress":
                    done, total, eta = msg[1], msg[2], msg[3]
                    self.bar["value"] = 100.0 * done / max(1, total)
                    if self.hud:
                        self.hud.set("আঁকছে… %d%%  •  বাকি ~%s  (F8 = পজ, Esc = বন্ধ)" % (
                            100 * done // max(1, total), drawer.fmt_time(eta)))
                elif kind == "testdone":
                    messagebox.showinfo(
                        "কলম টেস্টের ফল",
                        "বাম থেকে ডানে ৬টা দাগ আঁকা হয়েছে। প্রতিটার আগের কলম-বিরতি:\n"
                        "১ম: 0ms (আগে কিছু নেই)  ২য়: 10  ৩য়: 20  ৪র্থ: 40  ৫ম: 80  ৬ষ্ঠ: 150\n\n"
                        "দাগগুলোর মাঝে যেখানে জোড়া-রেখা (আগের দাগের শেষ থেকে পরের দাগের শুরু) আছে, "
                        "সেই বিরতি কম। যে দাগের আগে আর জোড়া-রেখা নেই, সেই ms-এর চেয়ে একটু বেশি "
                        "‘কলম বিরতি’ স্লাইডারে দিন। সব জায়গায় জোড়া-রেখা থাকলে ২০০–২৫০ দিন।\n\n"
                        "গেমে UNDO করে দাগগুলো মুছে নিন।")
                elif kind == "finished":
                    self.busy = False
                    if self.hud:
                        self.hud.close()
                        self.hud = None
                    self.root.deiconify()
                    self.root.lift()
                    self.status(msg[2])
                    if msg[1]:
                        self.bar["value"] = 100
                        winmouse.beep(1000, 300)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _close(self):
        try:
            self.p = self._read()
            self._save()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err = traceback.format_exc()
        try:
            with open(os.path.join(data_dir(), "crash.txt"), "w", encoding="utf-8") as f:
                f.write(err)
        except Exception:
            pass
        try:
            messagebox.showerror("নূরের আঁকা — ত্রুটি", err[-900:])
        except Exception:
            print(err)
        sys.exit(1)
