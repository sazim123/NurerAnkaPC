# -*- coding: utf-8 -*-
"""বস্তুর নাম -> সহজ রঙিন ছবি (অফলাইন লাইব্রেরি) + অনলাইনে খোঁজার চেষ্টা (পরীক্ষামূলক)"""
import difflib
import math
import json
import urllib.parse
import urllib.request

import cv2
import numpy as np

K = (0, 0, 0)
W = (255, 255, 255)
RED = (60, 60, 230)
PINK = (190, 150, 250)
LPINK = (215, 195, 255)
ORANGE = (40, 150, 250)
YELLOW = (60, 220, 250)
GREEN = (80, 180, 70)
DGREEN = (60, 130, 40)
BLUE = (230, 150, 60)
LBLUE = (250, 220, 170)
BROWN = (50, 90, 150)
TAN = (120, 175, 225)
GRAY = (170, 170, 170)
PURPLE = (190, 80, 160)
TH = 7


class Cv:
    def __init__(self, n=600):
        self.n = n
        self.im = np.full((n, n, 3), 255, np.uint8)

    def poly(self, pts, fill=W, line=K, th=TH):
        a = np.array(pts, np.int32).reshape(-1, 1, 2)
        if fill is not None:
            cv2.fillPoly(self.im, [a], fill)
        if line is not None:
            cv2.polylines(self.im, [a], True, line, th)

    def ell(self, c, ax, ang=0, fill=W, line=K, th=TH):
        c = (int(c[0]), int(c[1]))
        ax = (int(ax[0]), int(ax[1]))
        if fill is not None:
            cv2.ellipse(self.im, c, ax, ang, 0, 360, fill, -1)
        if line is not None:
            cv2.ellipse(self.im, c, ax, ang, 0, 360, line, th)

    def circ(self, c, r, fill=W, line=K, th=TH):
        self.ell(c, (r, r), 0, fill, line, th)

    def rect(self, x0, y0, x1, y1, fill=W, line=K, th=TH):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, line, th)

    def line(self, p0, p1, col=K, th=TH):
        cv2.line(self.im, (int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])), col, th)

    def arc(self, c, ax, a0, a1, ang=0, col=K, th=TH):
        cv2.ellipse(self.im, (int(c[0]), int(c[1])), (int(ax[0]), int(ax[1])), ang, a0, a1, col, th)

    def curve(self, pts, col=K, th=TH):
        a = np.array(pts, np.int32).reshape(-1, 1, 2)
        cv2.polylines(self.im, [a], False, col, th)


def _arcpoly(c, r, a0, a1, n=24):
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


# ---------------------------------------------------------------- বস্তুগুলো
def cow(c):
    c.line((470, 250), (525, 335), K, 9)
    c.ell((528, 345), (14, 26), 20, K, K)
    for x in (205, 262, 372, 428):
        c.rect(x, 350, x + 34, 480, W)
        c.rect(x, 462, x + 34, 492, (60, 60, 60))
    c.ell((320, 295), (175, 100), 0, W)
    c.ell((395, 395), (30, 20), 0, PINK)
    c.ell((290, 265), (45, 30), 20, K, K)
    c.ell((375, 325), (36, 26), -15, K, K)
    c.ell((235, 335), (26, 20), 10, K, K)
    c.ell((430, 255), (28, 20), 0, K, K)
    c.ell((165, 195), (34, 15), 25, PINK)
    c.poly([(105, 190), (122, 140), (140, 190)], (200, 230, 245))
    c.poly([(150, 185), (172, 135), (186, 190)], (200, 230, 245))
    c.ell((140, 250), (68, 58), 0, W)
    c.ell((108, 285), (46, 32), 0, PINK)
    c.circ((95, 285), 6, K, K, 1)
    c.circ((122, 285), 6, K, K, 1)
    c.circ((132, 232), 8, K, K, 1)
    c.circ((172, 232), 8, K, K, 1)


def cupcake(c):
    c.poly([(175, 320), (425, 320), (385, 505), (215, 505)], RED)
    for x in (215, 255, 295, 335, 375):
        c.line((x, 325), (x + (x - 300) * 0.12 + 5, 500), K, 5)
    c.ell((300, 300), (135, 50), 0, PINK)
    c.ell((300, 245), (105, 45), 0, LPINK)
    c.ell((300, 195), (72, 38), 0, PINK)
    c.ell((300, 155), (38, 28), 0, LPINK)
    c.circ((300, 118), 24, RED)
    c.curve([(300, 95), (312, 60), (335, 45)], K, 6)
    for (x, y, x2, y2) in [(240, 260, 255, 250), (350, 215, 365, 225), (265, 205, 280, 212), (320, 290, 338, 280)]:
        c.line((x, y), (x2, y2), (200, 120, 40), 7)


def giraffe(c):
    for x in (210, 255, 360, 405):
        c.rect(x, 380, x + 26, 520, YELLOW)
        c.rect(x, 505, x + 26, 530, BROWN)
    c.line((430, 330), (480, 410), K, 8)
    c.ell((480, 415), (10, 18), 0, BROWN)
    c.ell((320, 360), (140, 72), 0, YELLOW)
    c.poly([(205, 340), (262, 330), (240, 130), (180, 150)], YELLOW)
    c.ell((165, 120), (60, 38), 20, YELLOW)
    c.ell((130, 135), (30, 22), 20, LPINK)
    c.poly([(205, 95), (210, 50), (225, 95)], BROWN)
    c.poly([(165, 85), (170, 40), (186, 85)], BROWN)
    c.circ((208, 50), 9, BROWN, K, 4)
    c.circ((171, 40), 9, BROWN, K, 4)
    c.circ((175, 112), 9, K, K, 1)
    c.circ((115, 135), 5, K, K, 1)
    for (x, y, r) in [(300, 345, 24), (370, 385, 20), (250, 395, 18), (225, 240, 20), (215, 175, 15), (400, 330, 17)]:
        c.circ((x, y), r, BROWN, K, 3)


def cat(c):
    c.curve([(430, 440), (520, 430), (540, 340), (500, 300)], K, 14)
    c.ell((300, 430), (120, 90), 0, ORANGE)
    c.ell((230, 500), (30, 18), 0, ORANGE)
    c.ell((370, 500), (30, 18), 0, ORANGE)
    c.poly([(185, 215), (205, 100), (275, 170)], ORANGE)
    c.poly([(415, 215), (395, 100), (325, 170)], ORANGE)
    c.poly([(205, 150), (208, 120), (240, 160)], PINK, None)
    c.circ((300, 250), 120, ORANGE)
    c.ell((255, 235), (18, 24), 0, W)
    c.ell((345, 235), (18, 24), 0, W)
    c.circ((260, 240), 9, K, K, 1)
    c.circ((340, 240), 9, K, K, 1)
    c.poly([(285, 275), (315, 275), (300, 292)], PINK)
    c.curve([(300, 292), (300, 310), (275, 322)], K, 5)
    c.curve([(300, 310), (325, 322)], K, 5)
    for dy in (0, 16, 32):
        c.line((235, 290 + dy), (165, 280 + dy * 1.3), K, 4)
        c.line((365, 290 + dy), (435, 280 + dy * 1.3), K, 4)


def dog(c):
    c.ell((300, 440), (120, 85), 0, TAN)
    c.ell((230, 505), (30, 18), 0, TAN)
    c.ell((370, 505), (30, 18), 0, TAN)
    c.ell((165, 230), (50, 100), 15, BROWN)
    c.ell((435, 230), (50, 100), -15, BROWN)
    c.circ((300, 240), 120, TAN)
    c.ell((300, 300), (70, 55), 0, W)
    c.ell((255, 215), (16, 20), 0, W)
    c.ell((345, 215), (16, 20), 0, W)
    c.circ((258, 220), 8, K, K, 1)
    c.circ((342, 220), 8, K, K, 1)
    c.ell((300, 275), (28, 20), 0, K, K)
    c.curve([(300, 295), (300, 320), (275, 332)], K, 5)
    c.curve([(300, 320), (325, 332)], K, 5)
    c.ell((300, 350), (22, 16), 0, PINK)


def fish(c):
    c.poly([(450, 300), (560, 210), (560, 390)], ORANGE)
    c.ell((290, 300), (170, 105), 0, ORANGE)
    c.poly([(260, 200), (330, 130), (360, 215)], RED)
    c.poly([(260, 400), (330, 470), (360, 385)], RED)
    for (x, y) in [(250, 300), (310, 270), (310, 335), (370, 300)]:
        c.arc((x, y), (35, 35), -70, 70, 0, K, 5)
    c.circ((175, 270), 20, W)
    c.circ((170, 270), 9, K, K, 1)
    c.arc((140, 335), (30, 18), 0, 90, 0, K, 6)


def bird(c):
    c.line((265, 430), (255, 520), ORANGE, 9)
    c.line((335, 430), (345, 520), ORANGE, 9)
    c.poly([(440, 340), (545, 300), (520, 380), (545, 440), (440, 400)], BLUE)
    c.ell((300, 360), (150, 100), 0, BLUE)
    c.ell((315, 380), (85, 55), -15, LBLUE)
    c.circ((205, 250), 70, BLUE)
    c.poly([(140, 245), (75, 270), (140, 295)], ORANGE)
    c.circ((220, 235), 13, W)
    c.circ((216, 235), 6, K, K, 1)


def house(c):
    c.rect(400, 120, 450, 230, RED)
    c.rect(140, 270, 460, 500, LPINK)
    c.poly([(110, 280), (300, 110), (490, 280)], RED)
    c.rect(255, 360, 345, 500, BROWN)
    c.circ((330, 435), 7, YELLOW, K, 3)
    c.rect(170, 320, 235, 385, LBLUE)
    c.line((202, 320), (202, 385), K, 5)
    c.line((170, 352), (235, 352), K, 5)
    c.rect(365, 320, 430, 385, LBLUE)
    c.line((397, 320), (397, 385), K, 5)
    c.line((365, 352), (430, 352), K, 5)


def tree(c):
    c.poly([(265, 330), (335, 330), (350, 520), (250, 520)], BROWN)
    for (x, y, r) in [(300, 200, 100), (215, 270, 80), (385, 270, 80), (300, 300, 85)]:
        c.circ((x, y), r, None, K, TH)
    for (x, y, r) in [(300, 200, 100), (215, 270, 80), (385, 270, 80), (300, 300, 85)]:
        c.circ((x, y), r - 4, GREEN, None, 1)
    c.circ((270, 180), 12, RED, K, 3)
    c.circ((340, 240), 12, RED, K, 3)
    c.circ((230, 280), 12, RED, K, 3)


def sun(c):
    for i in range(12):
        a = math.radians(i * 30)
        p0 = (300 + 120 * math.cos(a), 300 + 120 * math.sin(a))
        pl = (300 + 125 * math.cos(a - 0.14), 300 + 125 * math.sin(a - 0.14))
        pr = (300 + 125 * math.cos(a + 0.14), 300 + 125 * math.sin(a + 0.14))
        tip = (300 + 230 * math.cos(a), 300 + 230 * math.sin(a))
        c.poly([pl, tip, pr], ORANGE)
    c.circ((300, 300), 115, YELLOW)
    c.circ((262, 280), 12, K, K, 1)
    c.circ((338, 280), 12, K, K, 1)
    c.arc((300, 315), (50, 40), 15, 165, 0, K, 7)


def moon(c):
    outer = _arcpoly((300, 300), 190, 60, 300)
    inner = _arcpoly((380, 300), 150, 300, 60, 24)
    inner = list(reversed(_arcpoly((380, 300), 150, 60, 300)))
    c.poly(outer + inner, YELLOW)
    for (x, y, r) in [(235, 250, 18), (215, 340, 12)]:
        c.circ((x, y), r, (40, 190, 225), K, 3)
    c.circ((155, 150), 8, YELLOW, K, 3)
    c.circ((480, 470), 8, YELLOW, K, 3)


def star(c):
    pts = []
    for i in range(10):
        r = 230 if i % 2 == 0 else 95
        a = math.radians(-90 + i * 36)
        pts.append((300 + r * math.cos(a), 310 + r * math.sin(a)))
    c.poly(pts, YELLOW)
    c.circ((265, 300), 10, K, K, 1)
    c.circ((335, 300), 10, K, K, 1)
    c.arc((300, 325), (35, 25), 15, 165, 0, K, 6)


def heart(c):
    pts = []
    for i in range(80):
        t = math.pi * 2 * i / 80
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((300 + x * 17, 290 - y * 17))
    c.poly(pts, RED)
    c.arc((220, 230), (45, 35), 200, 270, -20, W, 10)


def flower(c):
    c.line((300, 330), (300, 530), DGREEN, 14)
    c.ell((365, 440), (55, 22), -30, GREEN)
    c.ell((235, 400), (55, 22), 30, GREEN)
    for i in range(8):
        a = math.radians(i * 45)
        c.ell((300 + 95 * math.cos(a), 220 + 95 * math.sin(a)), (50, 30), i * 45, PINK)
    c.circ((300, 220), 55, YELLOW)


def car(c):
    c.poly([(120, 330), (150, 250), (240, 195), (400, 195), (470, 250), (520, 270), (520, 360), (120, 360)], RED)
    c.poly([(175, 265), (245, 215), (300, 215), (300, 265)], LBLUE)
    c.poly([(320, 215), (395, 215), (440, 265), (320, 265)], LBLUE)
    c.rect(480, 295, 520, 320, YELLOW)
    for x in (210, 430):
        c.circ((x, 375), 52, (60, 60, 60))
        c.circ((x, 375), 22, GRAY, K, 4)


def apple(c):
    c.ell((245, 330), (118, 140), 0, RED)
    c.ell((355, 330), (118, 140), 0, RED)
    c.ell((300, 345), (140, 125), 0, RED, None)
    c.curve([(300, 205), (310, 140), (345, 105)], BROWN, 12)
    c.ell((360, 150), (55, 25), -35, GREEN)
    c.arc((220, 300), (35, 60), 190, 260, 0, W, 10)


def banana(c):
    outer = _arcpoly((300, 150), 330, 55, 125)
    inner = _arcpoly((300, 85), 260, 125, 55)
    c.poly(outer + inner, YELLOW)
    c.poly([(105, 330), (85, 300), (130, 320)], BROWN)
    c.rect(135, 225, 160, 250, BROWN, K, 3) if False else None
    c.curve(_arcpoly((300, 118), 295, 62, 118), (40, 170, 210), 5)


def umbrella(c):
    c.curve([(300, 300), (300, 470), (330, 520), (365, 500)], K, 12)
    c.poly([(80, 300), (100, 200), (190, 130), (300, 105), (410, 130), (500, 200), (520, 300),
            (470, 270), (410, 300), (355, 270), (300, 300), (245, 270), (190, 300), (130, 270)], RED)
    for x in (190, 245, 300, 355, 410):
        c.line((300, 105), (x if x != 300 else 300, 285), K, 4)


def balloon(c):
    c.line((300, 440), (270, 500), K, 5)
    c.curve([(270, 500), (320, 535), (270, 570)], K, 5)
    c.ell((300, 250), (135, 175), 0, RED)
    c.poly([(300, 420), (275, 450), (325, 450)], RED)
    c.arc((225, 190), (30, 60), 190, 260, 0, W, 10)


def sailboat(c):
    c.poly([(90, 400), (510, 400), (440, 480), (160, 480)], BROWN)
    c.line((300, 400), (300, 90), K, 10)
    c.poly([(310, 100), (310, 380), (470, 380)], W)
    c.poly([(290, 130), (290, 380), (150, 380)], LBLUE)
    c.poly([(300, 90), (350, 110), (300, 130)], RED)
    for y in (520, 560):
        c.curve([(60 + i * 40, y + (14 if (i % 2) else 0)) for i in range(14)], BLUE, 8)


def airplane(c):
    c.poly([(250, 300), (170, 190), (215, 190), (330, 290)], GRAY)
    c.poly([(250, 340), (170, 450), (215, 450), (330, 350)], GRAY)
    c.poly([(95, 300), (70, 220), (110, 220), (170, 290)], GRAY)
    c.ell((300, 320), (230, 38), 0, W)
    c.poly([(520, 305), (570, 320), (520, 336)], RED)
    for x in range(220, 440, 45):
        c.circ((x, 312), 12, LBLUE, K, 4)


def rocket(c):
    c.poly([(215, 400), (140, 500), (215, 470)], RED)
    c.poly([(385, 400), (460, 500), (385, 470)], RED)
    c.poly([(300, 40), (390, 150), (390, 420), (210, 420), (210, 150)], W)
    c.poly([(300, 40), (390, 150), (210, 150)], RED)
    c.circ((300, 250), 45, LBLUE)
    c.poly([(240, 420), (360, 420), (330, 540), (300, 500), (270, 540)], ORANGE)
    c.poly([(268, 420), (332, 420), (315, 490), (300, 470), (285, 490)], YELLOW, None)


def clock(c):
    c.circ((300, 300), 230, W, K, 16)
    for i in range(12):
        a = math.radians(i * 30)
        c.line((300 + 190 * math.cos(a), 300 + 190 * math.sin(a)), (300 + 215 * math.cos(a), 300 + 215 * math.sin(a)), K, 9)
    c.line((300, 300), (300, 150), K, 12)
    c.line((300, 300), (400, 340), K, 9)
    c.circ((300, 300), 14, RED, K, 3)


def smiley(c):
    c.circ((300, 300), 240, YELLOW, K, 12)
    c.ell((225, 235), (24, 38), 0, K, K)
    c.ell((375, 235), (24, 38), 0, K, K)
    c.arc((300, 330), (120, 100), 15, 165, 0, K, 14)


def snowman(c):
    c.line((165, 300), (90, 240), BROWN, 10)
    c.line((435, 300), (510, 240), BROWN, 10)
    c.circ((300, 440), 120, W)
    c.circ((300, 300), 90, W)
    c.circ((300, 190), 65, W)
    c.rect(235, 90, 365, 140, K, K, 3)
    c.rect(255, 30, 345, 95, K, K, 3)
    c.poly([(300, 190), (370, 200), (300, 210)], ORANGE)
    c.circ((278, 170), 8, K, K, 1)
    c.circ((322, 170), 8, K, K, 1)
    for y in (290, 330, 375):
        c.circ((300, y), 9, K, K, 1)


def butterfly(c):
    c.ell((195, 215), (110, 70), 30, ORANGE)
    c.ell((405, 215), (110, 70), -30, ORANGE)
    c.ell((215, 385), (80, 55), -25, PURPLE)
    c.ell((385, 385), (80, 55), 25, PURPLE)
    c.ell((300, 300), (22, 120), 0, K, K)
    c.circ((300, 170), 24, K, K)
    c.curve([(290, 150), (265, 95), (240, 80)], K, 5)
    c.curve([(310, 150), (335, 95), (360, 80)], K, 5)
    for (x, y) in [(170, 205), (430, 205), (205, 385), (395, 385)]:
        c.circ((x, y), 22, W, K, 4)


def icecream(c):
    c.poly([(205, 290), (395, 290), (300, 540)], TAN)
    for i in range(5):
        c.line((222 + i * 15, 300 + i * 0), (300, 530), (60, 120, 170), 4)
        c.line((378 - i * 15, 300), (300, 530), (60, 120, 170), 4)
    c.circ((300, 250), 100, LPINK)
    c.circ((300, 170), 82, (140, 190, 130))
    c.circ((300, 88), 22, RED)
    c.arc((235, 240), (30, 40), 200, 260, 0, W, 9)


def pizza(c):
    c.poly([(300, 540), (90, 160), (510, 160)], YELLOW)
    c.arc((300, 160), (230, 60), 0, 180, 0, K, 1)
    c.poly([(90, 160), (510, 160), (500, 120), (100, 120)], TAN)
    for (x, y) in [(300, 220), (230, 270), (370, 270), (300, 340), (300, 440)]:
        c.circ((x, y), 28, RED)
    for (x, y) in [(255, 195), (345, 195)]:
        c.circ((x, y), 10, GREEN, K, 3)


def cloud(c):
    parts = [((200, 360), 85), ((300, 290), 115), ((410, 340), 95), ((490, 380), 65), ((300, 400), 90)]
    for p, r in parts:
        c.circ(p, r, None, K, TH)
    for p, r in parts:
        c.circ(p, r - 4, LBLUE, None, 1)


def rainbow(c):
    cols = [RED, ORANGE, YELLOW, GREEN, BLUE, PURPLE]
    for i, col in enumerate(cols):
        r = 250 - i * 32
        a = np.array(_arcpoly((300, 400), r, 180, 360, 40), np.int32)
        cv2.polylines(c.im, [a.reshape(-1, 1, 2)], False, col, 36)
    c.arc((300, 400), (266, 266), 180, 360, 0, K, 5)
    c.arc((300, 400), (74, 74), 180, 360, 0, K, 5)


# name -> (func, [aliases...])
OBJECTS = {
    'cow': (cow, ['গরু', 'গাই', 'cattle']),
    'cupcake': (cupcake, ['কাপকেক', 'muffin', 'কেক', 'cake']),
    'giraffe': (giraffe, ['জিরাফ']),
    'cat': (cat, ['বিড়াল', 'বিড়ালছানা', 'kitten']),
    'dog': (dog, ['কুকুর', 'puppy']),
    'fish': (fish, ['মাছ']),
    'bird': (bird, ['পাখি', 'পাখী']),
    'house': (house, ['ঘর', 'বাড়ি', 'বাসা', 'home']),
    'tree': (tree, ['গাছ']),
    'sun': (sun, ['সূর্য', 'সুর্য', 'রোদ']),
    'moon': (moon, ['চাঁদ', 'চাদ']),
    'star': (star, ['তারা', 'তারকা']),
    'heart': (heart, ['হার্ট', 'হৃদয়', 'love']),
    'flower': (flower, ['ফুল']),
    'car': (car, ['গাড়ি', 'গাড়ী']),
    'apple': (apple, ['আপেল']),
    'banana': (banana, ['কলা']),
    'umbrella': (umbrella, ['ছাতা']),
    'balloon': (balloon, ['বেলুন']),
    'boat': (sailboat, ['নৌকা', 'জাহাজ', 'ship', 'sailboat']),
    'airplane': (airplane, ['প্লেন', 'উড়োজাহাজ', 'বিমান', 'plane', 'aeroplane']),
    'rocket': (rocket, ['রকেট']),
    'clock': (clock, ['ঘড়ি', 'watch']),
    'smiley': (smiley, ['হাসি', 'হাসিমুখ', 'smile', 'emoji', 'face']),
    'snowman': (snowman, ['তুষারমানব', 'স্নোম্যান']),
    'butterfly': (butterfly, ['প্রজাপতি']),
    'ice cream': (icecream, ['আইসক্রিম', 'icecream']),
    'pizza': (pizza, ['পিৎজা', 'পিজা']),
    'cloud': (cloud, ['মেঘ', 'মেঘলা']),
    'rainbow': (rainbow, ['রংধনু', 'রামধনু']),
}


def all_names():
    return sorted(OBJECTS.keys())


def _norm(t):
    return ' '.join(t.strip().lower().split())


def find(text):
    """নাম/বাংলা/ভুল বানানসহ খুঁজে canonical নাম দেয়; না পেলে None"""
    t = _norm(text)
    if not t:
        return None
    table = {}
    for name, (_, aliases) in OBJECTS.items():
        table[name] = name
        for a in aliases:
            table[_norm(a)] = name
    if t in table:
        return table[t]
    for key in table:
        if t in key.split() or key in t.split():
            return table[key]
    m = difflib.get_close_matches(t, list(table.keys()), n=1, cutoff=0.72)
    if m:
        return table[m[0]]
    return None


def render(name, size=600):
    """canonical নাম -> BGR ছবি (সাদা ব্যাকগ্রাউন্ড, কালো আউটলাইন)"""
    fn = OBJECTS[name][0]
    c = Cv(600)
    fn(c)
    im = c.im
    if size != 600:
        im = cv2.resize(im, (size, size), interpolation=cv2.INTER_NEAREST)
    return im


# ---------------------------------------------------------------- অনলাইন (পরীক্ষামূলক)
def english_query(text):
    n = find(text)
    return n if n else text.strip()


def online_fetch(text, timeout=12):
    """Wikimedia Commons থেকে ক্লিপআর্ট-জাতীয় ছবি আনার চেষ্টা। রিটার্ন (BGR বা None, বার্তা)"""
    import engine
    q = english_query(text)
    ua = {'User-Agent': 'NurerAnka/2.0 (personal drawing helper)'}
    try:
        params = urllib.parse.urlencode({
            'action': 'query', 'format': 'json', 'generator': 'search',
            'gsrsearch': q + ' clipart', 'gsrnamespace': '6', 'gsrlimit': '10',
            'prop': 'imageinfo', 'iiprop': 'url|mime', 'iiurlwidth': '800'})
        req = urllib.request.Request('https://commons.wikimedia.org/w/api.php?' + params, headers=ua)
        data = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8'))
        pages = list((data.get('query') or {}).get('pages', {}).values())
        pages.sort(key=lambda p: p.get('index', 0))
        for p in pages:
            info = (p.get('imageinfo') or [{}])[0]
            url = info.get('thumburl') or info.get('url')
            mime = info.get('mime', '')
            if not url or mime not in ('image/png', 'image/jpeg', 'image/svg+xml'):
                continue
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=timeout).read()
            img = engine.decode_image(np.frombuffer(raw, np.uint8))
            if img is not None:
                return img, "পাওয়া গেছে: " + p.get('title', '')
        return None, "অনলাইনে মিলল না"
    except Exception as ex:
        return None, "ইন্টারনেট/সার্ভার সমস্যা: %s" % ex


# ---------------------------------------------------------------- AI ছবি তৈরি (OpenAI-সামঞ্জস্যপূর্ণ API; পরীক্ষামূলক)
def ai_generate(text, api_key, base_url='https://api.openai.com/v1', model='gpt-image-1', timeout=90):
    """নাম/বর্ণনা -> সহজ কার্টুন ছবি। রিটার্ন (BGR বা None, বার্তা). API key ও ইন্টারনেট লাগে।"""
    import base64
    import engine
    if not api_key:
        return None, "AI API key দেওয়া হয়নি"
    prompt = ("%s, simple flat cartoon drawing, thick clean black outline, flat solid colors, "
              "no gradients, no shadows, plain pure white background, centered, no text" % text)
    body = {'model': model, 'prompt': prompt, 'size': '1024x1024', 'n': 1}
    try:
        req = urllib.request.Request(
            base_url.rstrip('/') + '/images/generations',
            data=json.dumps(body).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + api_key})
        resp = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8'))
        item = resp['data'][0]
        if item.get('b64_json'):
            raw = base64.b64decode(item['b64_json'])
        elif item.get('url'):
            raw = urllib.request.urlopen(item['url'], timeout=timeout).read()
        else:
            return None, "AI থেকে ছবি আসেনি"
        img = engine.decode_image(np.frombuffer(raw, np.uint8))
        if img is None:
            return None, "AI-র ছবি পড়া যায়নি"
        return img, "AI দিয়ে বানানো: " + text
    except Exception as ex:
        return None, "AI সংযোগ সমস্যা: %s" % ex
