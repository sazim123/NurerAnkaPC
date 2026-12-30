# -*- coding: utf-8 -*-
"""
নূরের আঁকা (PC) — আঁকার ইঞ্জিন (শুধু numpy + opencv)

ধারণা:
  * ছবিটা আঁকার জায়গার পিক্সেল মাপেই বানানো হয়, তাই প্রতিটা পাথ ১:১ স্ক্রিন পিক্সেলে।
  * তুলির মাপ (px) জানা থাকে। যেসব অংশে তুলির বৃত্ত পুরোপুরি ঢোকে (E) সেখানে:
        আউটলাইন (একটানা বন্ধ লাইন) + ঘন সারি-ভরাট (শুধু ওই অংশের ভেতরে)।
    তুলির চেয়ে সরু অংশ (R) একটানা মাঝের রেখা (skeleton) ধরে এক দাগে।
  * প্রতিটা আলাদা অংশ (ঠোঁট, নাক, চোখ...) পুরো শেষ করে তারপর পরের অংশ।
  * এক স্ট্রোকের ভেতরে মাউস কখনো অংশের বাইরে যায় না; অংশ বদলাতে মাউস বাটন ছাড়া অবস্থায় সরে।
"""
import math
import numpy as np
import cv2


# ------------------------------------------------------------------ ছবি
def load_image(path):
    """ইউনিকোড পাথ সহ ছবি পড়ে (BGR)"""
    return decode_image(np.fromfile(path, dtype=np.uint8))


def decode_image(data):
    """bytes/ndarray থেকে ছবি (BGR); স্বচ্ছ অংশ সাদা"""
    img = cv2.imdecode(np.asarray(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        return None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        a = img[:, :, 3:4].astype(np.float32) / 255.0
        rgb = img[:, :, :3].astype(np.float32)
        img = (rgb * a + 255.0 * (1.0 - a)).astype(np.uint8)
    return img


def fit_size(iw, ih, bw, bh):
    """ছবিকে বক্সের ভেতরে অনুপাত ঠিক রেখে বসানোর মাপ"""
    s = min(bw / float(iw), bh / float(ih))
    return max(8, int(round(iw * s))), max(8, int(round(ih * s)))


def resize_to(img, w, h):
    ih, iw = img.shape[:2]
    interp = cv2.INTER_AREA if (w < iw or h < ih) else cv2.INTER_CUBIC
    return cv2.resize(img, (w, h), interpolation=interp)


# ------------------------------------------------------------------ মাস্ক পরিষ্কার
def remove_small(mask, min_area):
    """min_area-র চেয়ে ছোট দাগ বাদ"""
    if min_area <= 1:
        return mask
    u = mask.astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(u, connectivity=8)
    if n <= 1:
        return mask
    keep = np.zeros(n, dtype=bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    return keep[lab]


def cleanup(mask, min_area):
    m = remove_small(mask, min_area)
    inv = remove_small(~m, min_area)      # ছোট ফুটো ভরাট
    return ~inv


def merge_shades(centers, lab):
    """একই রঙের হালকা-গাঢ় শেড সবচেয়ে বড় শেডটার সাথে মিশিয়ে দেয়"""
    hsv = cv2.cvtColor(np.uint8([centers]), cv2.COLOR_BGR2HSV)[0].astype(int)

    def grey(s, v):
        if v < 60:
            return 'k'
        if s < 45:
            return 'w' if v > 190 else 'g'
        return None
    out = np.arange(len(centers))
    reps = []
    for j in np.argsort(-np.bincount(lab, minlength=len(centers))):
        h, s, v = hsv[j]
        for r in reps:
            h2, s2, v2 = hsv[r]
            a, b = grey(s, v), grey(s2, v2)
            if (a == b) if (a or b) else (min(abs(h - h2), 180 - abs(h - h2)) <= 9
                                           and abs(s - s2) <= 110 and abs(v - v2) <= 110):
                out[j] = r
                break
        else:
            reps.append(j)
    return out[lab]


# ------------------------------------------------------------------ রঙের স্তর
def build_layers(img_bgr, w, h, bw=True, draw_white=False, thr=128, colors=4,
                 min_area=6, skip_biggest=False, merge=False):
    """[(color_bgr(tuple), mask(bool HxW))] — বড় স্তর আগে"""
    im = resize_to(img_bgr, w, h)
    layers = []
    if bw:
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        m = (g >= thr) if draw_white else (g < thr)
        m = cleanup(m, min_area)
        col = (255, 255, 255) if draw_white else (0, 0, 0)
        layers.append((col, m))
    else:
        data = im.reshape(-1, 3).astype(np.float32)
        step = max(1, len(data) // 40000)
        sample = data[::step]
        k = int(max(2, min(colors, 24)))
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0)
        _, _, centers = cv2.kmeans(sample, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        d = ((data[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        flat = d.argmin(axis=1)
        if merge:
            flat = merge_shades(centers, flat)
        lab = flat.reshape(h, w)
        items = []
        for j in range(k):
            m = lab == j
            a = int(m.sum())
            if a == 0:
                continue
            items.append((a, tuple(int(v) for v in centers[j]), m))
        items.sort(key=lambda t: -t[0])
        for a, col, m in items:
            m = cleanup(m, min_area)
            if m.any():
                layers.append((col, m))
        if skip_biggest and len(layers) > 1:
            # ব্যাকগ্রাউন্ড = ছবির কিনারায় যে রঙ সবচেয়ে বেশি
            edge = [m[0].sum() + m[-1].sum() + m[:, 0].sum() + m[:, -1].sum() for _, m in layers]
            layers.pop(int(np.argmax(edge)))
    return layers


# ------------------------------------------------------------------ চিকন করা (skeleton)
def thin_zs(img):
    """Zhang-Suen (numpy দিয়ে দ্রুত)"""
    a = np.pad(img.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p2 = a[:-2, 1:-1]; p3 = a[:-2, 2:]; p4 = a[1:-1, 2:]; p5 = a[2:, 2:]
            p6 = a[2:, 1:-1]; p7 = a[2:, :-2]; p8 = a[1:-1, :-2]; p9 = a[:-2, :-2]
            c = a[1:-1, 1:-1]
            nb = (p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9).astype(np.int16)
            tr = ((p2 == 0) & (p3 == 1)).astype(np.int16)
            tr += ((p3 == 0) & (p4 == 1))
            tr += ((p4 == 0) & (p5 == 1))
            tr += ((p5 == 0) & (p6 == 1))
            tr += ((p6 == 0) & (p7 == 1))
            tr += ((p7 == 0) & (p8 == 1))
            tr += ((p8 == 0) & (p9 == 1))
            tr += ((p9 == 0) & (p2 == 1))
            cond = (c == 1) & (nb >= 2) & (nb <= 6) & (tr == 1)
            if step == 0:
                cond &= ~((p2 == 1) & (p4 == 1) & (p6 == 1))
                cond &= ~((p4 == 1) & (p6 == 1) & (p8 == 1))
            else:
                cond &= ~((p2 == 1) & (p4 == 1) & (p8 == 1))
                cond &= ~((p2 == 1) & (p6 == 1) & (p8 == 1))
            if cond.any():
                a[1:-1, 1:-1][cond] = 0
                changed = True
        if not changed:
            break
    return a[1:-1, 1:-1].astype(bool)


_NB = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)]


def trace_skeleton(sk):
    """skeleton -> লাইনের তালিকা [(N,2) int array (x,y)]"""
    ys, xs = np.nonzero(sk)
    pts = set(zip(xs.tolist(), ys.tolist()))
    if not pts:
        return []
    vis = set()

    def nxt(p):
        x, y = p
        for dx, dy in _NB:
            q = (x + dx, y + dy)
            if q in pts and q not in vis:
                return q
        return None

    def deg(p):
        x, y = p
        n = 0
        for dx, dy in _NB:
            if (x + dx, y + dy) in pts:
                n += 1
        return n

    def walk(s):
        out = []
        cur = s
        while True:
            q = nxt(cur)
            if q is None:
                break
            vis.add(q)
            out.append(q)
            cur = q
        return out

    res = []
    order = [p for p in pts if deg(p) == 1] + sorted(pts)
    for s in order:
        if s in vis:
            continue
        vis.add(s)
        a = walk(s)
        b = walk(s)
        chain = list(reversed(b)) + [s] + a
        res.append(np.array(chain, dtype=np.float32))
    return res


def chain_len(c):
    if len(c) < 2:
        return 0.0
    d = np.diff(c, axis=0)
    return float(np.sqrt((d ** 2).sum(axis=1)).sum())


def simplify(c, eps=0.7, closed=False):
    if len(c) < 3:
        return c
    a = c.reshape(-1, 1, 2).astype(np.float32)
    r = cv2.approxPolyDP(a, eps, closed)
    return r.reshape(-1, 2).astype(np.float32)


# ------------------------------------------------------------------ ভরাটের সারি (অংশের ভেতরেই)
def _inside(E, x0, y0, x1, y1):
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    xs = np.rint(np.linspace(x0, x1, n)).astype(int)
    ys = np.rint(np.linspace(y0, y1, n)).astype(int)
    h, w = E.shape
    if xs.min() < 0 or ys.min() < 0 or xs.max() >= w or ys.max() >= h:
        return False
    return bool(E[ys, xs].all())


def fill_rows(E, spacing):
    """E-র ভেতরে সার্পেন্টাইন সারি। শুধু ভেতরে থাকা সংযোগ জোড়া হয়; নইলে নতুন স্ট্রোক"""
    h, w = E.shape
    ys_any = np.nonzero(E.any(axis=1))[0]
    if len(ys_any) == 0:
        return []
    y_first = int(ys_any[0])
    y_last = int(ys_any[-1])
    out = []
    opn = []              # [pts(list of (x,y)), dir_right]
    tol = spacing + 2.0
    k = 0
    seen = set()
    while True:
        y = int(round(y_first + k * spacing))
        k += 1
        if y > y_last:
            break
        if y in seen:
            continue
        seen.add(y)
        row = E[y].astype(np.int8)
        d = np.diff(np.concatenate(([0], row, [0])))
        st = np.nonzero(d == 1)[0]
        en = np.nonzero(d == -1)[0] - 1
        used = [False] * len(opn)
        nopn = []
        for xs, xe in zip(st.tolist(), en.tolist()):
            best = -1
            bd = 1e9
            for c in range(len(opn)):
                if used[c]:
                    continue
                pts, dr = opn[c]
                px, py = pts[-1]
                ex = xe if dr else xs
                dd = abs(ex - px)
                if dd <= tol and dd < bd and _inside(E, px, py, ex, y):
                    bd = dd
                    best = c
            if best >= 0:
                used[best] = True
                pts, dr = opn[best]
                if dr:
                    pts.append((xe, y)); pts.append((xs, y))
                    nopn.append([pts, False])
                else:
                    pts.append((xs, y)); pts.append((xe, y))
                    nopn.append([pts, True])
            else:
                nopn.append([[(xs, y), (xe, y)], True])
        for c in range(len(opn)):
            if not used[c]:
                out.append(np.array(opn[c][0], dtype=np.float32))
        opn = nopn
    for c in opn:
        out.append(np.array(c[0], dtype=np.float32))
    return out


# ------------------------------------------------------------------ স্ট্রোক সাজানো ও জোড়া
def order_and_link(items, allowed, maxjump=160.0):
    """items: [(pts, kind)]। কাছের স্ট্রোক পরপর সাজায়; একই ধরনের দুই স্ট্রোকের মাঝের সংযোগ রেখা
    পুরোটা আঁকার অংশের ভেতরে থাকলে জুড়ে এক স্ট্রোক করে (কলম তোলা-নামানো কমে)।
    রিটার্ন: [(pts, kind)]"""
    n = len(items)
    if n <= 1 or n > 2500:
        return items
    strokes = [a for a, _ in items]
    kinds = [k for _, k in items]
    starts = np.array([s0[0] for s0 in strokes], dtype=np.float64)
    ends = np.array([s0[-1] for s0 in strokes], dtype=np.float64)
    alive = np.ones(n, dtype=bool)
    alive[0] = False
    groups = [([strokes[0]], kinds[0])]
    tail = strokes[0][-1].astype(np.float64)
    for _ in range(n - 1):
        d1 = ((starts - tail) ** 2).sum(axis=1)
        d2 = ((ends - tail) ** 2).sum(axis=1)
        d1[~alive] = 1e18
        d2[~alive] = 1e18
        i1 = int(d1.argmin())
        i2 = int(d2.argmin())
        if d1[i1] <= d2[i2]:
            best, rev, bd = i1, False, d1[i1]
        else:
            best, rev, bd = i2, True, d2[i2]
        alive[best] = False
        s0 = strokes[best][::-1] if rev else strokes[best]
        dist = math.sqrt(float(bd))
        if (kinds[best] == groups[-1][1] and dist <= maxjump and
                (dist < 0.5 or _inside(allowed, tail[0], tail[1], float(s0[0][0]), float(s0[0][1])))):
            groups[-1][0].append(s0)
        else:
            groups.append(([s0], kinds[best]))
        tail = s0[-1].astype(np.float64)
    return [(np.vstack(g).astype(np.float32), k) for g, k in groups]


# ------------------------------------------------------------------ একটা অংশ (connected component)
def component_strokes(sub, brush, mode, ratio, thin=True, clicks=None):
    """sub: bool crop (শুধু এই অংশ)।
    mode: 0 = আউটলাইন+ভরাট, 1 = শুধু আউটলাইন, 2 = শুধু রেখা ধরে, 3 = আউটলাইন + বাকেট-ফিলের ক্লিক পয়েন্ট
    রিটার্ন: স্ট্রোকের তালিকা (crop-এর স্থানাঙ্কে). clicks তালিকা দিলে ফিল-ক্লিকের জায়গা তাতে যোগ হয়।"""
    r = brush / 2.0
    bucket = (mode == 3)
    strokes = []
    subu = np.pad(sub, 2).astype(np.uint8)       # চারপাশে ২px ফাঁকা
    off = -2.0
    H, W = subu.shape

    line_like = False
    if mode != 2:
        dmax = float(cv2.distanceTransform(subu, cv2.DIST_L2, 5).max())
        # পুরো অংশটাই তুলির প্রায় সমান সরু (লাইন আর্টের লাইন) -> একটানা মাঝের রেখা, ভাঙা দাগ নয়
        line_like = (2.0 * dmax) <= (1.7 * brush + 1.0)
    if mode == 2 or line_like:
        E = np.zeros((H, W), dtype=bool)
        R = subu.astype(bool)
    else:
        d = cv2.distanceTransform(subu, cv2.DIST_L2, 5)
        E = d >= (r + 0.5)
        if E.any():
            E = remove_small(E, int(max(4, 0.8 * brush * brush)))     # ছোট ছোট আউটলাইন-লুপ বাদ
        if E.any():
            inv = (~E).astype(np.uint8)
            dc = cv2.distanceTransform(inv, cv2.DIST_L2, 5)
            cover = dc <= (r + 0.5)
        else:
            cover = np.zeros((H, W), dtype=bool)
        R = subu.astype(bool) & ~cover

    # ১) আউটলাইন: E-র সীমানা বরাবর বন্ধ লাইন (শুরু-শেষ একটু মিলিয়ে)
    if E.any():
        cnts, _ = cv2.findContours(E.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        cl = []
        for c in cnts:
            p = c.reshape(-1, 2).astype(np.float32)
            if len(p) < 3:
                cl.append(p[:1] if len(p) else p)
                continue
            p = simplify(p, 0.7, True)
            if len(p) >= 3:
                p = np.vstack([p, p[:1], p[1:3]])      # বন্ধ করা + ওভারল্যাপ
            else:
                p = np.vstack([p, p[:1]])
            cl.append(p)
        cl = [c for c in cl if len(c) >= 1]
        cl.sort(key=lambda c: -len(c))
        strokes.extend([(c, 'line') for c in cl])
        # ২) ভরাট (শুধু মোড ০) — ঘন কালির সারি, এগুলো দ্রুত আঁকা যায়
        if mode == 0:
            s = max(1.0, brush * ratio)
            strokes.extend([(c, 'fill') for c in fill_rows(E, s)])
        # বাকেট: ভেতরের ফাঁকা অংশের মাঝখানে ক্লিক
        if bucket and clicks is not None:
            dE = cv2.distanceTransform(E.astype(np.uint8), cv2.DIST_L2, 5)
            I = (dE >= (r + 1.5)).astype(np.uint8)
            nI, labI, stI, _ = cv2.connectedComponentsWithStats(I, connectivity=8)
            for k in range(1, nI):
                x, y, bw, bh, area = [int(v) for v in stI[k]]
                if area < 4:
                    continue
                crop = dE[y:y + bh, x:x + bw] * (labI[y:y + bh, x:x + bw] == k)
                j = int(np.argmax(crop))
                yy, xx = divmod(j, bw)
                clicks.append((float(x + xx + off), float(y + yy + off)))

    # ৩) সরু অংশ: একটানা মাঝের রেখা
    if thin and R.any():
        Ru = R.astype(np.uint8)
        nR, labR = cv2.connectedComponents(Ru, connectivity=8)
        attached = set()
        if E.any():
            near = cv2.dilate(E.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
            attached = set(np.unique(labR[near & R]).tolist())
        sk = thin_zs(R)
        chs = trace_skeleton(sk)
        minlen = max(2.0, 0.5 * brush)
        for ch in chs:
            lab = int(labR[int(ch[0][1]), int(ch[0][0])])
            ln = chain_len(ch)
            if mode == 2 or line_like:
                strokes.append((simplify(ch, 0.7, False) if len(ch) >= 3 else ch, 'thin'))
                continue
            if ln >= minlen:
                strokes.append((simplify(ch, 0.7, False), 'thin'))
            elif lab not in attached:
                c = ch.mean(axis=0, keepdims=True) if len(ch) else ch
                strokes.append((c.astype(np.float32), 'thin'))      # ছোট ফোঁটা

    # ৪) সাজানো ও জোড়া: মাউস শুধু আঁকার অংশের ভেতর দিয়েই যায়
    allowed = E | R
    strokes = order_and_link(strokes, allowed)
    return [(s0 + np.array([off, off], dtype=np.float32), k) for s0, k in strokes]


# ------------------------------------------------------------------ পুরো স্তর
def split_long(pts, maxlen):
    if len(pts) < 2:
        return [pts]
    out = []
    cur = [pts[0]]
    acc = 0.0
    for i in range(1, len(pts)):
        p0 = cur[-1]
        p1 = pts[i]
        seg = float(np.hypot(*(p1 - p0)))
        while acc + seg > maxlen and seg > 1e-6:
            t = (maxlen - acc) / seg
            m = p0 + (p1 - p0) * t
            cur.append(m)
            out.append(np.array(cur, dtype=np.float32))
            cur = [m]
            p0 = m
            seg = float(np.hypot(*(p1 - p0)))
            acc = 0.0
        cur.append(p1)
        acc += seg
    if len(cur) >= 2:
        out.append(np.array(cur, dtype=np.float32))
    return out


def layer_strokes(mask, brush, mode=0, ratio=0.6, maxlen=1200.0, thin=True, clicks_out=None):
    """একটা স্তরের সব স্ট্রোক, অংশ ধরে ধরে সাজানো। রিটার্ন: [ (comp_id, pts) ]
    mode ৩ হলে clicks_out তালিকায় বাকেট-ফিলের ক্লিক জায়গা (পুরো ছবির স্থানাঙ্কে) জমা হয়"""
    h, w = mask.shape
    u = mask.astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(u, connectivity=8)
    comps = []
    pad = int(math.ceil(brush / 2.0)) + 3
    for c in range(1, n):
        x, y, bw, bh, area = [int(v) for v in stats[c]]
        x0 = max(0, x - pad); y0 = max(0, y - pad)
        x1 = min(w, x + bw + pad); y1 = min(h, y + bh + pad)
        sub = lab[y0:y1, x0:x1] == c
        ck = [] if clicks_out is not None else None
        st = component_strokes(sub, brush, mode, ratio, thin, ck)
        if not st and not ck:
            continue
        sh = np.array([x0, y0], dtype=np.float32)
        st = [(s0 + sh, k) for s0, k in st]
        ck = [(px + x0, py + y0) for (px, py) in (ck or [])]
        comps.append((c, st, ck))
    # অংশগুলো কাছাকাছি-আগে ক্রমে (ঠোঁট -> নাক -> চোখ...)
    order = []
    cx, cy = 0.0, 0.0
    rem = list(range(len(comps)))
    while rem:
        best = None
        bd = 1e18
        for i in rem:
            st_i = comps[i][1]
            if st_i:
                s0 = st_i[0][0][0]
            else:
                s0 = comps[i][2][0]
            d = (s0[0] - cx) ** 2 + (s0[1] - cy) ** 2
            if d < bd:
                bd = d
                best = i
        rem.remove(best)
        order.append(best)
        st_b = comps[best][1]
        if st_b:
            cx, cy = float(st_b[-1][0][-1][0]), float(st_b[-1][0][-1][1])
    res = []
    for oi, i in enumerate(order):
        c, st, ck = comps[i]
        for s0, k in st:
            for piece in split_long(s0, maxlen):
                res.append((oi, piece, k))
        if clicks_out is not None:
            clicks_out.extend(ck)
    return res


def layer_strokes_two(mask, b1, b2, ratio=0.6, maxlen=600.0):
    """দুই ধাপ: বড় তুলিতে ভেতরটা দ্রুত ভরাট, তারপর ছোট তুলিতে কিনারা ও সরু ডিটেইল।
    রিটার্ন: (ধাপ১ স্ট্রোক, ধাপ২ স্ট্রোক)"""
    u = mask.astype(np.uint8)
    r1 = b1 / 2.0
    d = cv2.distanceTransform(u, cv2.DIST_L2, 5)
    E1 = d >= (r1 + 0.5)
    if not E1.any():
        return [], layer_strokes(mask, b2, 0, ratio, maxlen)
    st1 = layer_strokes(mask, b1, 0, ratio, maxlen, thin=False)
    inv = (~E1).astype(np.uint8)
    dc = cv2.distanceTransform(inv, cv2.DIST_L2, 5)
    cover1 = dc <= (r1 + 0.5 - 1.5)        # ১.৫px মিলিয়ে রাখি, যাতে মাঝে ফাঁক না থাকে
    R1 = mask & ~cover1
    st2 = layer_strokes(R1, b2, 0, ratio, maxlen)
    return st1, st2


# ------------------------------------------------------------------ সময় ও প্রিভিউ
def stroke_len(p):
    if len(p) < 2:
        return 0.0
    d = np.diff(p, axis=0)
    return float(np.sqrt((d ** 2).sum(axis=1)).sum())


def unpack(item):
    """(comp, pts) বা (comp, pts, kind) -> (comp, pts, kind)"""
    if len(item) >= 3:
        return item[0], item[1], item[2]
    return item[0], item[1], 'line'


def estimate_seconds(strokes, step_px, delay_ms, hold_ms, off_ms=0.0, fill_step=None,
                     travel_step=None, travel_delay_ms=0.0, settle_ms=0.0):
    """মোটামুটি সময় (সেকেন্ড)। প্রতি স্ট্রোকে বিরতি + কলম-বন্ধ অপেক্ষা + ধীর যাত্রার সময় ধরা হয়"""
    total_ms = 0.0
    prev = None
    for item in strokes:
        _, p, kind = unpack(item)
        stp = float(fill_step) if (kind == 'fill' and fill_step) else float(step_px)
        ln = stroke_len(p)
        moves = max(1.0, ln / stp)
        total_ms += moves * (delay_ms + 0.15) + 2.0 * hold_ms + max(hold_ms, settle_ms) + off_ms + 4.0
        if travel_step and prev is not None:
            d = float(np.hypot(p[0][0] - prev[0], p[0][1] - prev[1]))
            total_ms += (d / float(travel_step)) * (travel_delay_ms + 0.15)
        prev = p[-1]
    return total_ms / 1000.0


def estimate_clicks(n, hold_ms, off_ms=0.0):
    return n * (3.0 * hold_ms + off_ms + 20.0) / 1000.0


def simulate(strokes, w, h, brush):
    """পরীক্ষা/প্রিভিউ: তুলির দাগ আসলে কেমন পড়বে (uint8 0/255)"""
    can = np.zeros((h, w), dtype=np.uint8)
    t = max(1, int(round(brush)))
    for item in strokes:
        p = item[1]
        pts = np.rint(p).astype(np.int32).reshape(-1, 1, 2)
        if len(pts) == 1:
            cv2.circle(can, (int(pts[0, 0, 0]), int(pts[0, 0, 1])), t // 2, 255, -1)
        else:
            cv2.polylines(can, [pts], False, 255, thickness=t, lineType=cv2.LINE_8)
    return can


# ------------------------------------------------------------------ স্ক্রিন দেখে যাচাই
def ink_on_screen(img_bgr, ink_bgr, bg_bgr):
    """স্ক্রিন ক্যাপচারে কোথায় কালি পড়েছে (bool)"""
    pix = img_bgr.astype(np.int16)
    dI = np.abs(pix - np.array(ink_bgr, dtype=np.int16)).max(axis=2)
    D = max(abs(int(a) - int(b)) for a, b in zip(ink_bgr, bg_bgr))
    thr = max(35, int(0.5 * D))
    return dI < thr


def find_missing(mask, inked, ignore=None, tol=2, min_area=14):
    """যেখানে কালি পড়ার কথা কিন্তু পড়েনি (ফাঁকা) — ১-২px কিনারার ফারাক ধরা হয় না"""
    k = np.ones((2 * tol + 1, 2 * tol + 1), np.uint8)
    near = cv2.dilate(inked.astype(np.uint8), k).astype(bool)
    miss = mask & ~near
    if ignore is not None:
        miss &= ~ignore
    miss = cv2.morphologyEx(miss.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    return remove_small(miss, min_area)


def find_overflow(mask, inked, tol=4):
    """যেখানে কালি পড়ার কথা না (লিক/বাড়তি দাগ)"""
    k = np.ones((2 * tol + 1, 2 * tol + 1), np.uint8)
    allowed = cv2.dilate(mask.astype(np.uint8), k).astype(bool)
    return inked & ~allowed


def detect_canvas(bgr):
    """স্ক্রিনশটে সবচেয়ে বড় সাদাটে আয়তক্ষেত্র (ক্যানভাস) খোঁজে। রিটার্ন (x, y, w, h) বা None"""
    h, w = bgr.shape[:2]
    scale = 0.5 if max(h, w) > 1200 else 1.0
    im = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale != 1.0 else bgr
    g = im.astype(np.int16)
    mx = g.max(axis=2)
    mn = g.min(axis=2)
    p = float(np.percentile(mn, 97))                  # সবচেয়ে উজ্জ্বল অংশের মান (সাদা কাগজ)
    light = ((mn > p * 0.88) & ((mx - mn) < (0.18 * p + 8))).astype(np.uint8)
    light = cv2.morphologyEx(light, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    light = cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(light, connectivity=4)
    ih, iw = light.shape
    best = None
    ba = 0
    for i in range(1, n):
        x, y, bw, bh, a = [int(v) for v in stats[i]]
        if a < 0.05 * iw * ih:
            continue
        if a / float(bw * bh) < 0.6:
            continue
        if a > ba:
            ba = a
            best = (x, y, bw, bh)
    if best is None:
        return None
    x, y, bw, bh = best
    return (int(x / scale), int(y / scale), int(bw / scale), int(bh / scale))


def suggest_brush(mask):
    """ছবির লাইন/দাগের সাধারণ মোটা (px) অনুমান — তুলির সাইজ ঠিক করতে সাহায্য করে"""
    if not mask.any():
        return 3
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    sub = np.pad(mask[y0:y1, x0:x1], 2).astype(np.uint8)
    d = cv2.distanceTransform(sub, cv2.DIST_L2, 5)
    if sub.size > 900 * 900:
        k = max(1, int(sub.shape[0] / 900))
        small = sub[::k, ::k]
        d = cv2.distanceTransform(small, cv2.DIST_L2, 5) * k
        sub = small
    sk = thin_zs(sub.astype(bool))
    vals = 2.0 * d[sk]
    if len(vals) == 0:
        return 3
    return int(max(1, min(30, round(float(np.percentile(vals, 40))))))


# ------------------------------------------------------------------ Photoshop: সমান রঙের অংশ (ল্যাসো ভরাট)
def flat_regions(img, w, h, k=14):
    """রিটার্ন: [(BGR, বহুভুজ)] আঁকার ক্রমে। ঘিরে রাখা বড় অংশ আগে, ভেতরেরটা পরে; একই রঙ যতটা পারা যায় একসাথে"""
    im = cv2.medianBlur(resize_to(img, w, h), 3)
    data = im.reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, lab, cen = cv2.kmeans(data, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    lab = lab.reshape(h, w)
    ker = np.ones((3, 3), np.uint8)
    keep = []
    for j in np.argsort(-np.bincount(lab.ravel(), minlength=k)):
        m = (lab == j).astype(np.uint8)
        if cv2.erode(m, ker).sum() < max(12, 0.3 * m.sum()):
            continue                                    # কিনারার ঝাপসা রঙ, আসল রঙ নয়
        if all(np.linalg.norm(cen[j] - cen[i]) > 30 for i in keep):
            keep.append(j)
    pal = cen[keep]
    dist = np.stack([((data - c) ** 2).sum(axis=1) for c in pal])
    lab = cv2.medianBlur(dist.argmin(axis=0).reshape(h, w).astype(np.uint8), 3)
    reg = []
    for c in range(len(pal)):
        m = cv2.dilate((lab == c).astype(np.uint8), np.ones((2, 2), np.uint8))
        cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        for i, cn in enumerate(cnts):
            area = cv2.contourArea(cn)
            if hier[0][i][3] == -1 and area >= 4:
                reg.append((area, c, cv2.approxPolyDP(cn, 0.7, True).reshape(-1, 2), cn))
    reg.sort(key=lambda r: -r[0])
    parent = [None] * len(reg)
    for i, r in enumerate(reg):
        pts = r[3].reshape(-1, 2)[::max(1, len(r[3]) // 9)]
        for j in range(i - 1, -1, -1):
            inside = sum(cv2.pointPolygonTest(reg[j][2], (float(x), float(y)), False) >= 0 for x, y in pts)
            if inside > 0.8 * len(pts):
                parent[i] = j
                break
    done, out = set(), []
    while len(done) < len(reg):
        ready = {}
        for i, r in enumerate(reg):
            if i not in done and (parent[i] is None or parent[i] in done):
                ready[r[1]] = ready.get(r[1], 0) + r[0]
        col = max(ready, key=ready.get)
        for i, r in enumerate(reg):
            if i not in done and r[1] == col and (parent[i] is None or parent[i] in done):
                done.add(i)
                out.append((tuple(int(v) for v in pal[col]), r[2].astype(np.float32)))
    return out


# ------------------------------------------------------------------ লাইন আর্ট: প্রতিটা দাগ একবার
def lineart_strokes(mask, brush):
    """রিটার্ন: (মাঝের রেখাগুলো, ঘন কালির অংশ)। রেখা জোড়া লাগানো হয় না, তাই আঁকা দাগের ওপর ফেরে না"""
    m = mask.astype(np.uint8)
    size = int(round(brush * 2)) | 1
    thick = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
    sk = thin_zs((m & (1 - cv2.dilate(thick, np.ones((3, 3), np.uint8)))) > 0)
    _, comp = cv2.connectedComponents(sk.astype(np.uint8), connectivity=8)
    total = np.bincount(comp.ravel())
    rest = []
    for c in trace_skeleton(sk):
        if len(c) <= 2 and total[comp[int(c[0][1]), int(c[0][0])]] > 4:
            continue                                    # জোড়ের ছোট খোঁচা
        if len(c) > 4 and np.abs(c[0] - c[-1]).max() <= 1.5:
            c = np.vstack([c, c[:1]])                   # বন্ধ গোল দাগ
        rest.append(simplify(c, 0.7))
    out, tail = [], np.zeros(2)
    while rest:
        d = [min(((c[0] - tail) ** 2).sum(), ((c[-1] - tail) ** 2).sum()) for c in rest]
        c = rest.pop(int(np.argmin(d)))
        if ((c[-1] - tail) ** 2).sum() < ((c[0] - tail) ** 2).sum():
            c = c[::-1]
        out.append(c)
        tail = c[-1]
    return out, thick > 0
