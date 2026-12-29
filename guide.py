# -*- coding: utf-8 -*-
"""বাটন চেনানোর ধাপে-ধাপে গাইড।
স্ক্রিনের ওপর রঙিন গোল চিহ্ন (মার্কার) আসে; ব্যবহারকারী মাউস দিয়ে টেনে গেমের বাটনের ওপর বসায়।
গেম পরিষ্কার দেখা যায় (ওপরের স্তরটা স্বচ্ছ)। প্রতিটা ধাপে কণ্ঠস্বর বলে দেয় কী করতে হবে।"""
import tkinter as tk

import ui_theme as T
import voice

KEY = '#010203'          # এই রঙটা স্বচ্ছ হয়ে যায়
R = 34


class Guide:
    def __init__(self, app, steps, on_done):
        self.app = app
        self.root = app.root
        self.steps = steps
        self.on_done = on_done
        self.i = 0
        self.markers = {}     # key -> [tag]
        self.pos = {}         # tag -> [x, y]
        self.nid = 0
        self.last = None
        self.root.withdraw()
        try:
            app.adv.withdraw()
        except Exception:
            pass
        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()

        self.ov = tk.Toplevel(self.root)
        self.ov.overrideredirect(True)
        self.ov.geometry('%dx%d+0+0' % (self.sw, self.sh))
        self.ov.attributes('-topmost', True)
        self.ov.configure(bg=KEY)
        try:
            self.ov.attributes('-transparentcolor', KEY)
        except Exception:
            pass
        self.cv = tk.Canvas(self.ov, bg=KEY, highlightthickness=0)
        self.cv.pack(fill='both', expand=True)

        self.bar = tk.Toplevel(self.root)
        self.bar.title("বাটন চেনানো")
        self.bar.attributes('-topmost', True)
        self.bar.configure(bg=T.PLUM)
        self.bar.geometry('+%d+%d' % (max(0, (self.sw - 860) // 2), 16))
        self.bar.protocol('WM_DELETE_WINDOW', self.cancel)
        self.lbl_step = tk.Label(self.bar, text='', bg=T.PLUM, fg=T.SUN, font=(T.FONT, 15, 'bold'))
        self.lbl_step.pack(padx=20, pady=(14, 2), anchor='w')
        self.lbl_text = tk.Label(self.bar, text='', bg=T.PLUM, fg='white', font=(T.FONT, 17), wraplength=820, justify='left')
        self.lbl_text.pack(padx=20, pady=4, anchor='w')
        row = tk.Frame(self.bar, bg=T.PLUM)
        row.pack(padx=14, pady=(6, 14))
        self.b_back = T.FancyButton(row, '⬅ আগের ধাপ', self.back, bg='#6C5B8E', parent_bg=T.PLUM, width=150, height=46)
        self.b_back.pack(side='left', padx=4)
        self.b_next = T.FancyButton(row, '✅ বসানো হয়েছে — পরের ধাপ', self.next, bg=T.GREEN, parent_bg=T.PLUM, width=280, height=46)
        self.b_next.pack(side='left', padx=4)
        self.b_add = T.FancyButton(row, '➕ আরেকটা রঙ', self.add_extra, bg=T.SKY, parent_bg=T.PLUM, width=150, height=46)
        self.b_skip = T.FancyButton(row, '⏭ বাদ দিন', self.skip, bg=T.CORAL, parent_bg=T.PLUM, width=130, height=46)
        self.b_again = T.FancyButton(row, '🔊 আবার বলো', self.say, bg='#6C5B8E', parent_bg=T.PLUM, width=140, height=46)
        self.b_again.pack(side='left', padx=4)
        self.b_cancel = T.FancyButton(row, '✖ বন্ধ', self.cancel, bg='#8A3B3B', parent_bg=T.PLUM, width=100, height=46)
        self.b_cancel.pack(side='left', padx=4)
        self.bar.bind('<Return>', lambda e: self.next())
        self.bar.lift()
        self.show()

    # ---------------------------------------------------------- মার্কার
    def add_marker(self, key, label, color):
        n = len(self.markers.get(key, []))
        x = self.sw // 2 - 260 + 70 * n
        y = self.sh // 2
        tag = 'm%d' % self.nid
        self.nid += 1
        cv = self.cv
        g = 'g_' + key
        cv.create_oval(x - R, y - R, x + R, y + R, outline=color, width=6, fill=color, stipple='gray25', tags=(tag, g))
        cv.create_line(x - R - 26, y, x + R + 26, y, fill=color, width=3, tags=(tag, g))
        cv.create_line(x, y - R - 26, x, y + R + 26, fill=color, width=3, tags=(tag, g))
        cv.create_oval(x - 5, y - 5, x + 5, y + 5, fill='white', outline='black', width=2, tags=(tag, g))
        text = label if n == 0 else '%s %d' % (label, n + 1)
        cv.create_rectangle(x - 70, y - R - 60, x + 70, y - R - 32, fill=color, outline='white', width=2, tags=(tag, g))
        cv.create_text(x, y - R - 46, text=text, fill='white', font=(T.FONT, 12, 'bold'), tags=(tag, g))
        cv.tag_bind(tag, '<ButtonPress-1>', lambda e, t=tag: self._press(t, e))
        cv.tag_bind(tag, '<B1-Motion>', lambda e, t=tag: self._motion(t, e))
        self.pos[tag] = [x, y]
        self.markers.setdefault(key, []).append(tag)

    def _press(self, tag, e):
        self.last = (e.x_root, e.y_root)
        self.cv.tag_raise(tag)
        self.bar.lift()

    def _motion(self, tag, e):
        if self.last is None:
            return
        dx = e.x_root - self.last[0]
        dy = e.y_root - self.last[1]
        self.last = (e.x_root, e.y_root)
        self.cv.move(tag, dx, dy)
        self.pos[tag][0] += dx
        self.pos[tag][1] += dy

    # ---------------------------------------------------------- ধাপ
    def say(self):
        st = self.steps[self.i]
        voice.speak(st['bn'], st.get('en'), self.app.voice_on())

    def show(self):
        st = self.steps[self.i]
        last = self.i == len(self.steps) - 1
        self.lbl_step.configure(text="ধাপ %d / %d — %s" % (self.i + 1, len(self.steps), st['title']))
        self.lbl_text.configure(text=st['bn'])
        if not self.markers.get(st['key']):
            self.add_marker(st['key'], st['label'], st['color'])
        self.cv.tag_raise('g_' + st['key'])
        self.b_next.set_text("🏁 শেষ করুন" if last else "✅ বসানো হয়েছে — পরের ধাপ")
        for b in (self.b_add, self.b_skip):
            b.pack_forget()
        if st.get('multi'):
            self.b_add.pack(side='left', padx=4, before=self.b_again)
        if st.get('optional'):
            self.b_skip.pack(side='left', padx=4, before=self.b_again)
        self.say()

    def add_extra(self):
        st = self.steps[self.i]
        if len(self.markers.get(st['key'], [])) < 14:
            self.add_marker(st['key'], st['label'], st['color'])
            self.cv.tag_raise('g_' + st['key'])

    def next(self):
        self.i += 1
        if self.i >= len(self.steps):
            self.finish()
        else:
            self.show()

    def back(self):
        if self.i > 0:
            self.i -= 1
            self.show()

    def skip(self):
        st = self.steps[self.i]
        self.cv.delete('g_' + st['key'])
        self.markers[st['key']] = []
        self.next()

    def finish(self):
        res = {k: [tuple(self.pos[t]) for t in tags] for k, tags in self.markers.items() if tags}
        self.close()
        self.on_done(res)

    def cancel(self):
        self.close()
        try:
            self.root.deiconify()
        except Exception:
            pass

    def close(self):
        for w in (self.bar, self.ov):
            try:
                w.destroy()
            except Exception:
                pass
