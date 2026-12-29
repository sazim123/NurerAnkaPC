# -*- coding: utf-8 -*-
"""শিল্পীর রঙ-তুলির থিম: গরম কাগজের ব্যাকগ্রাউন্ড, গাঢ় বেগুনি হেডার, রঙিন গোল বাটন"""
import tkinter as tk

BG = '#FFF4DD'       # ক্যানভাস-কাগজ
CARD = '#FFFFFF'
PLUM = '#3B2A5A'     # হেডার
CORAL = '#FF6B6B'
TEAL = '#2EC4B6'
SUN = '#FFC94D'
SKY = '#4EA8FF'
GREEN = '#34B36B'
PURPLE = '#9B5DE5'
INK = '#2B2B3A'
SOFT = '#7A6F94'
FONT = 'Nirmala UI'


def shade(hexcolor, f):
    h = hexcolor.lstrip('#')
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = max(0, min(255, int(r * f)))
    g = max(0, min(255, int(g * f)))
    b = max(0, min(255, int(b * f)))
    return '#%02x%02x%02x' % (r, g, b)


def rrect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class FancyButton(tk.Canvas):
    """গোল কোণার রঙিন বাটন (ছায়া, হোভার, চাপার প্রভাবসহ)"""

    def __init__(self, master, text, command, bg=CORAL, fg='white', height=54, radius=18,
                 font=(FONT, 13, 'bold'), parent_bg=BG, width=200):
        tk.Canvas.__init__(self, master, height=height, width=width, bg=parent_bg, highlightthickness=0, cursor='hand2')
        self._text = text
        self._cmd = command
        self._bg = bg
        self._fg = fg
        self._h = height
        self._r = radius
        self._font = font
        self._hover = False
        self._down = False
        self.bind('<Configure>', lambda e: self._draw())
        self.bind('<Enter>', self._enter)
        self.bind('<Leave>', self._leave)
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)

    def _draw(self):
        try:
            self.delete('all')
            w = max(40, self.winfo_width())
            h = self._h
            col = shade(self._bg, 1.08) if self._hover else self._bg
            dy = 2 if self._down else 0
            rrect(self, 3, 6, w - 3, h - 1, self._r, fill=shade(self._bg, 0.62), outline='')
            rrect(self, 3, 2 + dy, w - 3, h - 5 + dy, self._r, fill=col, outline='')
            self.create_text(w // 2, (h - 3) // 2 + dy, text=self._text, fill=self._fg, font=self._font,
                             width=w - 30, justify='center')
        except Exception:
            pass

    def set_text(self, text):
        self._text = text
        self._draw()

    def set_color(self, bg):
        self._bg = bg
        self._draw()

    def _enter(self, e):
        self._hover = True
        self._draw()

    def _leave(self, e):
        self._hover = False
        self._down = False
        self._draw()

    def _press(self, e):
        self._down = True
        self._draw()

    def _release(self, e):
        was = self._down
        self._down = False
        self._draw()
        if was and self._cmd is not None:
            try:
                self._cmd()
            except Exception as ex:   # বাটন চাপলে ভুল হলেও প্রোগ্রাম বন্ধ হবে না
                try:
                    from tkinter import messagebox
                    messagebox.showerror('সমস্যা', str(ex))
                except Exception:
                    pass


def card(parent, number, title, color, parent_bg=BG):
    """ধাপের কার্ড: বাঁয়ে রঙিন নম্বর-গোল, ওপরে বড় শিরোনাম। রিটার্ন: ভেতরের ফ্রেম"""
    outer = tk.Frame(parent, bg=parent_bg)
    outer.pack(fill='x', padx=18, pady=7)
    box = tk.Frame(outer, bg=CARD, highlightbackground=shade(color, 1.25), highlightthickness=2)
    box.pack(fill='x')
    head = tk.Frame(box, bg=CARD)
    head.pack(fill='x', padx=12, pady=(10, 2))
    tk.Label(head, text=str(number), bg=color, fg='white', font=(FONT, 15, 'bold'), width=3).pack(side='left')
    tk.Label(head, text=title, bg=CARD, fg=INK, font=(FONT, 15, 'bold')).pack(side='left', padx=10)
    body = tk.Frame(box, bg=CARD)
    body.pack(fill='x', padx=14, pady=(2, 12))
    return body
