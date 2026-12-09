# -*- coding: utf-8 -*-
"""engine.py — ছবি থেকে স্ট্রোক বানানোর ইঞ্জিন (স্ক্রিন-পিক্সেল মাপে)।

মোড:
  outline : কালো আকারের সীমানা — প্রতিটা আকার একটানা বদ্ধ রেখায় (অটোফিল দিয়ে ভরার জন্য)
  fill    : আউটলাইন + ভেতরে ফাঁকহীন সলিড ভরাট (শুধু আকারের ভেতরেই চলে)
  sketch  : ফটো -> রেখাচিত্র (Canny এজ)
  lineart : কালো রেখা ধরে আঁকা (স্কেলিটন)
  shade   : গ্রে-টোন ছায়া (ক্রস-হ্যাচিং, ৪ স্তর)
  color   : রঙ ভাগ করে প্রতি রঙ আলাদা স্তরে
"""
import math
from dataclasses import dataclass, asdict, fields

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

MODES = [
    ("outline", "🔲 আউটলাইন — কালো আকারের সীমানা (অটোফিল দিয়ে ভরবেন) • দ্রুত ও নিখুঁত"),
    ("fill", "⬛ সলিড ভরাট — আউটলাইন + ভেতরে ফাঁক ছাড়া ভরাট"),
    ("sketch", "✏️ স্কেচ — ফটো থেকে রেখা বের করে আঁকবে"),
    ("lineart", "🖋 লাইন-আর্ট — কালো রেখা/লেখা ধরে আঁকবে"),
    ("shade", "🌗 ছায়া — গ্রে-টোন ক্রস-হ্যাচিং (ফটো/পোর্ট্রেট)"),
    ("color", "🎨 রঙিন — রঙ ভাগ করে প্রতি রঙ আলাদা"),
]


@dataclass
class Params:
    mode: str = "outline"
    detail: int = 100       # প্রসেসিং রেজোলিউশন % (কম = দ্রুত)
    thr: int = 0            # কালো-সীমা (০ = অটো)
    edge: int = 10          # স্কেচ: রেখার পরিমাণ
    gap: int = 4            # ছায়ার হ্যাচিং দূরত্ব (পিক্সেল)
    brush: int = 3          # গেম/অ্যাপের ব্রাশের মোটা (পিক্সেল)
    levels: int = 4         # ছায়ার স্তর ১–৪
    colors: int = 5         # রঙের সংখ্যা
    minlen: int = 6         # এর চেয়ে ছোট রেখা বাদ
    invert: bool = False    # উজ্জ্বল অংশ আঁকবে
    outline: bool = True    # ভরাট/রঙিনে আউটলাইনও আঁকবে
    skip_white: bool = True # রঙিনে সাদা/হালকা রঙ বাদ
    ask_color: bool = True  # রঙিনে প্রতি রঙের আগে থামবে
    rot: int = 0
    flip: bool = False
    speed: int = 1200       # পিক্সেল/সেকেন্ড
    delay: int = 5          # শুরুর আগে অপেক্ষা (সেকেন্ড)
    pen_ms: int = 45        # কলম ওঠা-নামার বিরতি (মিলিসেকেন্ড)

    @staticmethod
    def from_dict(d):
        p = Params()
        names = {f.name: f for f in fields(Params)}
        for k, v in (d or {}).items():
            if k in names:
                try:
                    setattr(p, k, type(getattr(p, k))(v))
                except Exception:
                    pass
        return p

    def to_dict(self):
        return asdict(self)


class Layer:
    def __init__(self, color, strokes, ask=False):
        self.color = color          # (r,g,b)
        self.strokes = strokes      # [ndarray(N,2) float32] — ফিট-স্পেসে
        self.ask = ask


class Result:
    def __init__(self, layers, fw, fh, preview):
        self.layers = layers
        self.fw = fw
        self.fh = fh
        self.preview = preview

    @property
    def count(self):
        return sum(len(l.strokes) for l in self.layers)

    @property
    def length(self):
        t = 0.0
        for l in self.layers:
            for s in l.strokes:
                if len(s) > 1:
                    d = np.diff(s, axis=0)
                    t += float(np.hypot(d[:, 0], d[:, 1]).sum())
        return t


# ---------------------------------------------------------------- ছবি লোড
def load_image(path, rot=0, flip=False):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    im = im.convert("RGB")
    if flip:
        im = ImageOps.mirror(im)
    r = rot % 4
    if r:
        im = im.rotate(-90 * r, expand=True)
    return im


def fit_size(iw, ih, aw, ah):
    s = min(aw / float(iw), ah / float(ih))
    return max(1, int(iw * s)), max(1, int(ih * s)), s


# ---------------------------------------------------------------- মর্ফোলজি / ট্রেসিং
def thin(mask):
    """Zhang–Suen চিকন করা (numpy)"""
    a = np.pad(mask.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p2 = a[:-2, 1:-1]; p3 = a[:-2, 2:]; p4 = a[1:-1, 2:]; p5 = a[2:, 2:]
            p6 = a[2:, 1:-1]; p7 = a[2:, :-2]; p8 = a[1:-1, :-2]; p9 = a[:-2, :-2]
            c = a[1:-1, 1:-1]
            B = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            seq = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
            A = np.zeros(c.shape, np.uint8)
            for k in range(8):
                A += ((seq[k] == 0) & (seq[k + 1] == 1))
            if step == 0:
                cond = ((p2 * p4 * p6) == 0) & ((p4 * p6 * p8) == 0)
            else:
                cond = ((p2 * p4 * p8) == 0) & ((p2 * p6 * p8) == 0)
            d = (c == 1) & (B >= 2) & (B <= 6) & (A == 1) & cond
            if d.any():
                inner = a[1:-1, 1:-1]
                inner[d] = 0
                changed = True
        if not changed:
            break
    return a[1:-1, 1:-1].astype(bool)


def remove_small(mask, minarea):
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return mask
    keep = stats[:, cv2.CC_STAT_AREA] >= minarea
    keep[0] = False
    return keep[lab]


def trace_chains(sk, minlen=4):
    """চিকন (১ পিক্সেল) স্কেলিটন থেকে একটানা রেখার তালিকা"""
    a = np.pad(sk.astype(np.uint8), 1)
    H, W = a.shape
    ar = bytearray(a.tobytes())
    vs = bytearray(H * W)
    offs = (1, W, -1, -W, W + 1, W - 1, -W - 1, -W + 1)
    deg = np.zeros(a.shape, np.uint8)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy or dx:
                deg[1:-1, 1:-1] += a[1 + dy:H - 1 + dy, 1 + dx:W - 1 + dx]
    ends = np.flatnonzero((a == 1) & (deg == 1))
    rest = np.flatnonzero(a)

    def walk(i):
        out = []
        while True:
            j = -1
            for o in offs:
                k = i + o
                if ar[k] and not vs[k]:
                    j = k
                    break
            if j < 0:
                break
            vs[j] = 1
            out.append(j)
            i = j
        return out

    chains = []
    for seq in (ends, rest):
        for i in seq.tolist():
            if vs[i]:
                continue
            vs[i] = 1
            fwd = walk(i)
            bwd = walk(i)
            idx = bwd[::-1] + [i] + fwd
            if len(idx) < minlen:
                continue
            arr = np.array(idx)
            chains.append(np.stack([arr % W - 1, arr // W - 1], 1).astype(np.float32))
    return chains


def simplify(strokes, eps=0.8):
    out = []
    for s in strokes:
        if len(s) < 3:
            out.append(s)
            continue
        ap = cv2.approxPolyDP(s.reshape(-1, 1, 2), eps, False)
        out.append(ap.reshape(-1, 2).astype(np.float32))
    return out


def order_strokes(strokes, join=2.5):
    """কলম তোলা কমাতে: সবচেয়ে কাছের স্ট্রোক আগে; খুব কাছের হলে জোড়া লাগায়"""
    n = len(strokes)
    if n == 0:
        return []
    if n > 20000:
        return strokes
    S = np.array([s[0] for s in strokes], np.float32)
    E = np.array([s[-1] for s in strokes], np.float32)
    used = np.zeros(n, bool)
    cur = np.array([0.0, 0.0], np.float32)
    out = []
    for _ in range(n):
        d1 = ((S - cur) ** 2).sum(1)
        d2 = ((E - cur) ** 2).sum(1)
        d1[used] = np.inf
        d2[used] = np.inf
        i1 = int(d1.argmin())
        i2 = int(d2.argmin())
        if d1[i1] <= d2[i2]:
            i, rev, dd = i1, False, d1[i1]
        else:
            i, rev, dd = i2, True, d2[i2]
        used[i] = True
        s = strokes[i][::-1] if rev else strokes[i]
        if out and dd <= join * join:
            out[-1] = np.vstack([out[-1], s])
        else:
            out.append(s)
        cur = out[-1][-1]
    return out


def join_strokes(strokes, maxd):
    out = []
    for s in strokes:
        if out:
            d = np.hypot(*(out[-1][-1] - s[0]))
            if d <= maxd:
                out[-1] = np.vstack([out[-1], s])
                continue
        out.append(s)
    return out


def contour_strokes(mask, minlen=6, eps=0.8):
    res = cv2.findContours(mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in res[-2]:
        if len(c) < minlen:
            continue
        ap = cv2.approxPolyDP(c, eps, True).reshape(-1, 2).astype(np.float32)
        if len(ap) < 2:
            continue
        out.append(np.vstack([ap, ap[:1]]))
    return out


def hatch(mask, angle, spacing, min_run=3, gap_merge=2):
    """মাস্কের ভেতরে নির্দিষ্ট কোণে সমান্তরাল লাইন (সার্পেন্টাইন ক্রম)"""
    h, w = mask.shape
    th = math.radians(angle)
    ux, uy = math.cos(th), math.sin(th)
    nx, ny = -uy, ux
    diag = int(math.hypot(w, h)) + 4
    half = diag // 2
    T = np.arange(-half, half + 1, dtype=np.float32)
    UX = T * ux
    UY = T * uy
    cx, cy = w / 2.0, h / 2.0
    strokes = []
    k = 0
    d = -half
    spacing = max(1.0, float(spacing))
    while d <= half:
        xs = cx + d * nx + UX
        ys = cy + d * ny + UY
        xi = np.rint(xs).astype(np.int32)
        yi = np.rint(ys).astype(np.int32)
        inb = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
        if inb.any():
            v = np.zeros(len(T), bool)
            v[inb] = mask[yi[inb], xi[inb]]
            dv = np.diff(v.astype(np.int8), prepend=0, append=0)
            st = np.flatnonzero(dv == 1)
            en = np.flatnonzero(dv == -1) - 1
            if len(st) > 1 and gap_merge > 0:
                keep = (st[1:] - en[:-1] - 1) > gap_merge
                st = st[np.concatenate([[True], keep])]
                en = en[np.concatenate([keep, [True]])]
            runs = [(a, b) for a, b in zip(st.tolist(), en.tolist()) if b - a + 1 >= min_run]
            if k % 2:
                runs = [(b, a) for a, b in reversed(runs)]
            for a, b in runs:
                strokes.append(np.array([[xs[a], ys[a]], [xs[b], ys[b]]], np.float32))
            k += 1
        d += spacing
    return join_strokes(strokes, spacing * 1.6)


# ---------------------------------------------------------------- আকার ধরে আউটলাইন + সলিড ভরাট
def closed_smooth(c, eps):
    """কনট্যুর মসৃণ করে বদ্ধ লাইন বানায় (সিঁড়ি-ভাব কমে)"""
    p = c.reshape(-1, 2).astype(np.float32)
    if len(p) >= 8:
        for _ in range(2):
            p = (np.roll(p, 1, 0) + 2 * p + np.roll(p, -1, 0)) / 4.0
    ap = cv2.approxPolyDP(p.reshape(-1, 1, 2), eps, True).reshape(-1, 2).astype(np.float32)
    if len(ap) < 2:
        return None
    return np.vstack([ap, ap[:1]])


def _inside(pm, a, b):
    d = float(np.hypot(b[0] - a[0], b[1] - a[1]))
    n = int(d) + 2
    xs = np.rint(np.linspace(a[0], b[0], n)).astype(np.int32)
    ys = np.rint(np.linspace(a[1], b[1], n)).astype(np.int32)
    h, w = pm.shape
    if xs.min() < 0 or ys.min() < 0 or xs.max() >= w or ys.max() >= h:
        return False
    return bool(pm[ys, xs].all())


def snake_fill(reg, step):
    """আকারের ভেতরে সারি-সারি লাইন; পাশের সারির সাথে কেবল আকারের ভেতর দিয়েই জোড়া লাগে"""
    h, w = reg.shape
    pm = cv2.dilate(reg.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    maxd = step * 3.0 + 3.0
    out = []
    cur = None
    k = 0
    for y in range(0, h, max(1, int(step))):
        row = reg[y].astype(np.int8)
        dv = np.diff(row, prepend=0, append=0)
        st = np.flatnonzero(dv == 1)
        en = np.flatnonzero(dv == -1) - 1
        runs = [(int(a), int(b)) for a, b in zip(st, en) if b - a >= 1]
        if k % 2:
            runs = [(b, a) for a, b in reversed(runs)]
        for a, b in runs:
            p0 = (float(a), float(y))
            p1 = (float(b), float(y))
            if cur is not None and np.hypot(p0[0] - cur[-1][0], p0[1] - cur[-1][1]) <= maxd \
                    and _inside(pm, cur[-1], p0):
                cur.append(p0)
                cur.append(p1)
            else:
                if cur is not None:
                    out.append(np.array(cur, np.float32))
                cur = [p0, p1]
        k += 1
    if cur is not None:
        out.append(np.array(cur, np.float32))
    return out


def groups_from_mask(mu, k, brush, fill, minarea, outline=True):
    """মাস্ক -> আকারভিত্তিক গ্রুপ। প্রতি গ্রুপ = একটা আকারের সব স্ট্রোক (বাইরের সীমা, ভেতরের ফাঁকের সীমা, ভরাট)।
    স্ট্রোকগুলো mu-র পিক্সেল স্পেসে (k গুণ বড়) থাকে।"""
    mu = remove_small(mu, max(4, int(minarea)))
    res = cv2.findContours(mu.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    contours, hier = res[-2], res[-1]
    if hier is None:
        return []
    hier = hier[0]
    step = max(1, int(brush) - 1) * k
    eps = 0.35 * k
    groups = []
    for i, c in enumerate(contours):
        if hier[i][3] != -1:
            continue
        cons = [c]
        j = hier[i][2]
        while j != -1:
            cons.append(contours[j])
            j = hier[j][0]
        strokes = []
        if outline or not fill:
            for cc in cons:
                s = closed_smooth(cc, eps)
                if s is not None:
                    strokes.append(s)
        if fill:
            x, y, w, h = cv2.boundingRect(c)
            reg = np.zeros((h, w), np.uint8)
            off = np.array([x, y], np.int32)
            cv2.drawContours(reg, [c - off], -1, 255, -1)
            holes = [hh - off for hh in cons[1:]]
            if holes:
                cv2.drawContours(reg, holes, -1, 0, -1)
            for s in snake_fill(reg > 0, step):
                strokes.append(s + off.astype(np.float32))
        if strokes:
            groups.append(strokes)
    return groups


def _rotate_closed(s, cur):
    if len(s) < 4 or np.hypot(*(s[0] - s[-1])) > 1e-3:
        return s
    pts = s[:-1]
    i = int(((pts - cur) ** 2).sum(1).argmin())
    return np.vstack([pts[i:], pts[:i + 1]])


def order_groups(groups):
    """৩ডি-প্রিন্টারের মতো: একটা আকার শেষ করে তারপর সবচেয়ে কাছের পরের আকার"""
    n = len(groups)
    if n == 0:
        return []
    firsts = [g[0] for g in groups]
    exact = n <= 1500
    used = [False] * n
    cur = np.array([0.0, 0.0], np.float32)
    out = []
    for _ in range(n):
        best, bd = -1, None
        for i in range(n):
            if used[i]:
                continue
            f = firsts[i]
            d = float(((f - cur) ** 2).sum(1).min()) if exact else float(((f[0] - cur) ** 2).sum())
            if bd is None or d < bd:
                best, bd = i, d
        used[best] = True
        g = groups[best]
        g[0] = _rotate_closed(g[0], cur)
        out.extend(g)
        cur = g[-1][-1]
    return out


# ---------------------------------------------------------------- মোড অনুযায়ী মাস্ক
def ink_mask(gray, thr, invert):
    g = cv2.GaussianBlur(gray, (0, 0), 0.8)
    if invert:
        g = 255 - g
    if thr <= 0:
        t, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        thr = int(t)
    return g < thr


def sketch_strokes(gray, edge_pct, minlen):
    g = cv2.GaussianBlur(gray, (0, 0), 1.2)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.abs(gx) + np.abs(gy)
    # Canny নন-ম্যাক্স সাপ্রেশনে কমে যায়, তাই শতাংশ ৩ গুণ ধরা হয়েছে
    hi = float(np.percentile(mag, max(50.0, 100.0 - edge_pct * 3.0)))
    hi = max(hi, 15.0)
    edges = cv2.Canny(g, hi * 0.5, hi) > 0
    edges = thin(edges)
    chains = trace_chains(edges, max(2, minlen))
    return order_strokes(simplify(chains), 2.5)


SHADE_DEFS = [(205, 45), (150, 135), (100, 0), (55, 90)]   # (গাঢ়তার সীমা, কোণ)


def build(img, aw, ah, p, progress=None):
    """img: PIL RGB; aw, ah: আঁকার এলাকার মাপ (স্ক্রিন পিক্সেল)"""
    def say(m):
        if progress:
            progress(m)

    iw, ih = img.size
    fw, fh, _ = fit_size(iw, ih, aw, ah)
    ps = max(0.1, min(1.0, p.detail / 100.0))
    pw, ph = max(16, int(fw * ps)), max(16, int(fh * ps))
    cap = 1800
    if max(pw, ph) > cap:
        f = cap / float(max(pw, ph))
        pw, ph = max(16, int(pw * f)), max(16, int(ph * f))
    small = img.resize((pw, ph), Image.LANCZOS)
    arr = np.asarray(small)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    sx, sy = fw / float(pw), fh / float(ph)
    gap = max(2, int(p.gap))
    minlen = max(2, int(p.minlen))
    layers = []

    say("প্রসেস হচ্ছে…")
    if p.mode == "sketch":
        layers.append(Layer((0, 0, 0), sketch_strokes(gray, p.edge, minlen)))

    elif p.mode == "lineart":
        m = ink_mask(gray, p.thr, p.invert)
        m = remove_small(m, max(3, minlen // 2))
        sk = thin(m)
        chains = trace_chains(sk, max(2, minlen))
        layers.append(Layer((0, 0, 0), order_strokes(simplify(chains), 2.5)))

    elif p.mode in ("outline", "fill"):
        g = cv2.GaussianBlur(gray, (0, 0), 0.8)
        if p.invert:
            g = 255 - g
        thr = int(p.thr)
        if thr <= 0:
            t, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            thr = int(t)
        big = max(g.shape)
        k = 3 if big <= 700 else (2 if big <= 1300 else 1)
        gu = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC) if k > 1 else g
        groups = groups_from_mask(gu < thr, k, p.brush, p.mode == "fill", max(4, minlen * minlen // 2) * k * k)
        strokes = [(s_ + 0.5) / k - 0.5 for s_ in order_groups(groups)]
        layers.append(Layer((0, 0, 0), strokes))

    elif p.mode == "shade":
        g = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        g = cv2.GaussianBlur(g, (0, 0), 1.0)
        if p.invert:
            g = 255 - g
        strokes = []
        for lv in range(max(1, min(4, p.levels))):
            thr, ang = SHADE_DEFS[lv]
            m = (g < thr).astype(np.uint8) * 255
            m = cv2.medianBlur(m, 5) > 0
            strokes += hatch(m, ang, gap, min_run=4, gap_merge=2)
        layers.append(Layer((0, 0, 0), strokes))

    elif p.mode == "color":
        q = small.quantize(colors=max(2, min(16, p.colors)))
        pal = q.getpalette() or []
        labels = np.asarray(q)
        cols = []
        for i in range(max(2, min(16, p.colors))):
            if 3 * i + 2 >= len(pal):
                break
            rgb = tuple(int(v) for v in pal[3 * i:3 * i + 3])
            cols.append((i, rgb))
        # হালকা রঙ আগে, গাঢ় পরে
        cols.sort(key=lambda t: -(0.299 * t[1][0] + 0.587 * t[1][1] + 0.114 * t[1][2]))
        for i, rgb in cols:
            lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
            if p.skip_white and lum >= 232:
                continue
            m = labels == i
            groups = groups_from_mask(m, 1, p.brush, True, max(6, minlen), outline=p.outline)
            strokes = order_groups(groups)
            if strokes:
                layers.append(Layer(rgb, strokes, ask=p.ask_color))
    else:
        raise ValueError("অজানা মোড: %s" % p.mode)

    # ফিট-স্পেসে স্কেল
    sc = np.array([sx, sy], np.float32)
    for L in layers:
        L.strokes = [np.clip((s + 0.5) * sc - 0.5, 0, [fw - 1, fh - 1]).astype(np.float32) for s in L.strokes]
    pw_ = max(1, int(round(p.brush * min(sx, sy)))) if p.mode in ("outline", "fill", "color") else 1
    prev = render_preview(layers, fw, fh, pw_)
    return Result(layers, fw, fh, prev)


def render_preview(layers, fw, fh, width=1):
    im = Image.new("RGB", (fw, fh), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for L in layers:
        for s in L.strokes:
            pts = [(float(x), float(y)) for x, y in s]
            if len(pts) == 1:
                pts = pts * 2
            d.line(pts, fill=L.color, width=width)
    return im
