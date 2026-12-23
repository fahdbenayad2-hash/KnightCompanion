"""Draws the knight and writes one sprite sheet per animation plus sheets.json.

Run:  python tools/make_sprites.py
Every frame is drawn from a pose (joint angles, bob, eyes...) so the look can be
changed here in one place and all animations follow.
"""
import json
import math
import struct
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "knight" / "assets"
UNIT = 128          # the knight is designed on a 128 x 128 grid
FRAME = 256         # saved pixels per frame
ZOOM = .84          # leaves room above the plume for jumps
S = 4               # drawing pixels per unit, reduced to FRAME for smooth edges

LINE = (27, 31, 48)
STEEL, STEEL_D, STEEL_L = (184, 195, 212), (126, 138, 163), (232, 238, 247)
BLUE, BLUE_D, BLUE_L = (52, 104, 214), (32, 66, 152), (108, 156, 246)
GOLD, GOLD_D = (240, 190, 84), (188, 132, 44)
DARK = (24, 26, 42)
LEATHER = (122, 78, 52)
PAPER, PAPER_D = (252, 250, 242), (206, 208, 218)

POSE = dict(y=0, x=0, lean=0, head=0, head_y=0, leg_a=0, leg_b=0, knee_a=0, knee_b=0, arm_a=18, arm_b=-20,
            sword=0, cape=0, eye=1.0, look=0, squash=0, sit=0, hold=None, armed=True, fx=None, t=0.0, mood="")


def rot(p, a, c=(0, 0)):
    a = math.radians(a)
    x, y = p[0] - c[0], p[1] - c[1]
    return c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a)


def oval(cx, cy, rx, ry, a0=0, a1=360, n=40):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def pill(a, b, ra, rb):
    """Tapered limb between two points."""
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    return oval(*a, ra, ra, ang + 90, ang + 270, 14) + oval(*b, rb, rb, ang - 90, ang + 90, 14)


def rbox(x0, y0, x1, y1, r):
    return (oval(x1 - r, y0 + r, r, r, -90, 0, 6) + oval(x1 - r, y1 - r, r, r, 0, 90, 6)
            + oval(x0 + r, y1 - r, r, r, 90, 180, 6) + oval(x0 + r, y0 + r, r, r, 180, 270, 6))


class Canvas:
    def __init__(self, pose):
        self.im = Image.new("RGBA", (UNIT * S, UNIT * S))
        self.p = pose
        self.tf = lambda p: p

    def px(self, pts):
        p = self.p
        out = []
        for q in pts:
            x, y = self.tf(q)
            x, y = rot((x, y), p["lean"], (62, 96))
            k = p["squash"]
            x = 62 + (x - 62) * (1 + k * .5)
            y = 118 + (y - 118) * (1 - k)
            x, y = x + p["x"], y + p["y"]
            out.append(((62 + (x - 62) * ZOOM) * S, (122 + (y - 122) * ZOOM) * S))
        return out

    def mask(self, pts):
        m = Image.new("L", self.im.size)
        ImageDraw.Draw(m).polygon(self.px(pts), fill=255)
        return m

    def shape(self, pts, fill, shade=(), line=2.4):
        """Filled shape with an ink outline; shade = [(points, colour)] clipped inside."""
        d = ImageDraw.Draw(self.im)
        q = self.px(pts)
        if line:
            d.line(q + q[:2], fill=LINE + (255,), width=round(line * 2 * S / 2), joint="curve")
            for a in q[::3]:
                r = line * S / 2
                d.ellipse((a[0] - r, a[1] - r, a[0] + r, a[1] + r), fill=LINE + (255,))
        d.polygon(q, fill=fill + (255,))
        if shade:
            m = self.mask(pts)
            for extra, colour in shade:
                self.im.paste(Image.new("RGBA", self.im.size, colour + (255,)), (0, 0), ImageChops.multiply(m, self.mask(extra)))

    def stroke(self, pts, colour, w):
        q = self.px(pts)
        ImageDraw.Draw(self.im).line(q, fill=colour + (255,), width=round(w * S), joint="curve")


def leg(c, hip, ang, knee, near):
    base, dark = (STEEL, STEEL_D) if near else (STEEL_D, (96, 107, 133))
    k = rot((hip[0], hip[1] + 10), -ang, hip)
    f = rot((k[0], k[1] + 11), -ang + knee, k)
    c.shape(pill(hip, k, 6.4, 5.8), base, [(pill((hip[0] - 4, hip[1]), (k[0] - 4, k[1]), 4, 4), dark)])
    c.shape(pill(k, f, 5.8, 5.4), base, [(pill((k[0] - 4, k[1]), (f[0] - 4, f[1]), 3.6, 3.6), dark)])
    c.shape(oval(*k, 4.2, 4.2), STEEL_L if near else base, line=1.6)
    foot = [rot(p, (-ang + knee) * .45, f) for p in oval(f[0] + 3.4, f[1] + 2.6, 8.6, 5, 180, 360, 16) + [(f[0] + 12, f[1] + 5), (f[0] - 5.2, f[1] + 5)]]
    c.shape(foot, base, [([(f[0] - 8, f[1] + 2.6), (f[0] + 14, f[1] + 2.6), (f[0] + 14, f[1] + 9), (f[0] - 8, f[1] + 9)], dark)])


def arm(c, sh, ang, near, bend=18):
    base, dark = (STEEL, STEEL_D) if near else (STEEL_D, (96, 107, 133))
    e = rot((sh[0], sh[1] + 9), -ang, sh)
    h = rot((e[0], e[1] + 9), -ang - bend, e)
    c.shape(pill(sh, e, 5, 4.4), base)
    c.shape(pill(e, h, 4.4, 4), base)
    c.shape(oval(*h, 4.9, 4.9), LEATHER, [(oval(h[0] - 1, h[1] - 1.6, 3, 2.4), (160, 108, 74))])
    c.shape(oval(sh[0], sh[1] - .5, 7.4, 6.6), base, [(oval(sh[0] - 1.6, sh[1] - 3, 4.4, 2.6), STEEL_L if near else base)])
    return h


def sword(c, h, ang):
    r = lambda pts: [rot((h[0] + x, h[1] + y), ang, h) for x, y in pts]
    c.shape(r([(-3, -6), (-3, -36), (0, -43), (3, -36), (3, -6)]), STEEL_L, [(r([(0, -6), (0, -43), (4, -36), (4, -6)]), (168, 182, 206))], 2)
    c.shape(r(rbox(-8.5, -8, 8.5, -4, 2)), GOLD, [(r(rbox(-9, -5.8, 9, -3, 1)), GOLD_D)], 2)
    c.shape(r(rbox(-1.9, -4, 1.9, 5, 1)), LEATHER, line=1.8)
    c.shape(r(oval(0, 6.6, 2.9, 2.9)), GOLD, line=1.8)


def shield(c, x, y, a=0, k=1.0):
    r = lambda pts: [rot((x + px * k, y + py * k), a, (x, y)) for px, py in pts]
    kite = lambda m: [(-11 * m, -12 * m), (0, -14.5 * m), (11 * m, -12 * m), (10.6 * m, 1), (6.4 * m, 10 * m), (0, 16.5 * m), (-6.4 * m, 10 * m), (-10.6 * m, 1)]
    c.shape(r(kite(1)), GOLD, [(r([(0, -20), (20, -20), (20, 20), (0, 20)]), GOLD_D)])
    c.shape(r(kite(.77)), BLUE, [(r([(0, -20), (20, -20), (20, 20), (0, 20)]), BLUE_D)], 0)
    star = []
    for i in range(8):
        q = 6.4 if i % 2 == 0 else 2.3
        star.append((q * math.sin(i * math.pi / 4), -q * math.cos(i * math.pi / 4) - .5))
    c.shape(r(star), STEEL_L, line=0)


def cape(c, sway, long=1.0):
    s, t = sway, c.p["t"] * 2 * math.pi
    edge = [(30 - s * 1.0 + 4 * math.sin(t), 99 * long + 6 * (1 - long)), (38 - s * .8, 105 * long + 2 * math.sin(t + 1)),
            (46 - s * .6, 101 * long), (56 - s * .3, 106 * long + 2 * math.sin(t + 2)), (68 - s * .1, 100 * long)]
    pts = [(50, 64), (74, 64), (76, 82)] + edge[::-1] + [(38 - s * .55, 84)]
    folds = [([(46, 66), (52, 66), (44 - s * .7, 108), (37 - s * .9, 108)], BLUE_D), ([(58, 66), (62, 66), (60 - s * .3, 108), (53 - s * .4, 108)], BLUE_D)]
    c.shape(pts, BLUE, folds)


def helmet(c):
    p = c.p
    cx, cy = 65, 43 + p["head_y"]
    keep = c.tf
    c.tf = lambda q: keep(rot(q, p["head"], (63, 64 + p["head_y"])))
    # plume
    s = p["cape"] * .35 + 2 * math.sin(p["t"] * 2 * math.pi)
    plume = [(cx - 1, cy - 22), (cx - 5, cy - 34), (cx - 18 - s * .4, cy - 38 + s * .2), (cx - 34 - s, cy - 29 + s * .5), (cx - 40 - s, cy - 14 + s * .7),
             (cx - 32 - s * .8, cy - 18 + s * .4), (cx - 30 - s * .6, cy - 9 + s * .3), (cx - 22, cy - 17), (cx - 10, cy - 20)]
    c.shape(plume, BLUE, [([(cx - 6, cy - 23), (cx - 20, cy - 29), (cx - 40 - s, cy - 12), (cx - 26, cy - 6), (cx - 8, cy - 14)], BLUE_D)])
    # dome, wide and round: big head, small body
    dome = oval(cx, cy, 28, 26, 180, 360, 30) + [(cx + 28, cy + 8), (cx + 24, cy + 20), (cx + 12, cy + 25), (cx - 12, cy + 25), (cx - 24, cy + 20), (cx - 28, cy + 8)]
    c.shape(dome, STEEL, [(oval(cx - 21, cy + 12, 17, 32), STEEL_D), ([(cx - 30, cy + 17), (cx + 30, cy + 17), (cx + 30, cy + 30), (cx - 30, cy + 30)], STEEL_D),
                          (oval(cx + 6, cy - 16, 11, 5), STEEL_L)])
    # face opening and eyes
    c.shape(rbox(cx - 9, cy - 5, cx + 28, cy + 11, 7), DARK, line=2)
    e = p["eye"]
    lk = p["look"] * 2.4
    for ex in (cx + 4 + lk, cx + 18 + lk):
        if p["mood"] == "happy":
            c.stroke([(ex - 3.6, cy + 4.6), (ex, cy + .8), (ex + 3.6, cy + 4.6)], (150, 220, 255), 2.2)
        elif e < .2:
            c.stroke([(ex - 3.4, cy + 3.6), (ex + 3.4, cy + 3.6)], (120, 180, 225), 1.7)
        else:
            c.shape(oval(ex, cy + 3, 3.3, 5 * e), (150, 222, 255), line=0)
            c.shape(oval(ex + .9, cy + 3 - 1.8 * e, 1.2, 1.5 * e), (255, 255, 255), line=0)
    # brow band, centre ridge, breathing holes, rivets
    c.shape(rbox(cx - 28.4, cy - 11, cx + 28.8, cy - 4.8, 2.6), GOLD, [(rbox(cx - 30, cy - 7.4, cx + 30, cy - 3, 1), GOLD_D)], 1.8)
    c.shape([(cx + 8.6, cy - 26.5), (cx + 13, cy - 25.4), (cx + 14, cy - 11), (cx + 9.4, cy - 11)], GOLD, line=1.6)
    for i in range(3):
        c.stroke([(cx + 4 + i * 6, cy + 15.4), (cx + 4 + i * 6, cy + 19.4)], LINE, 1.8)
    for rx in (-22, -8, 22):
        c.shape(oval(cx + rx, cy - 8, 1.2, 1.2), (255, 232, 170), line=0)
    c.tf = keep


def held(c, what, t):
    if what == "file":
        x, y = 88, 62 + math.sin(t * 2 * math.pi) * .8
        c.shape([(x, y), (x + 17, y), (x + 24, y + 7), (x + 24, y + 30), (x, y + 30)], PAPER, [([(x, y + 24), (x + 26, y + 24), (x + 26, y + 32), (x, y + 32)], PAPER_D)])
        c.shape([(x + 17, y), (x + 24, y + 7), (x + 17, y + 7)], PAPER_D, line=1.4)
        for i in range(3):
            c.stroke([(x + 5, y + 12 + i * 5), (x + (19 if i < 2 else 13), y + 12 + i * 5)], BLUE_L, 1.8)
    elif what == "folder":
        x, y = 91, 82
        c.shape([(x, y), (x + 13, y), (x + 16, y + 4), (x + 32, y + 4), (x + 32, y + 35), (x, y + 35)], GOLD_D)
        c.shape(rbox(x - .5, y + 8, x + 33, y + 35, 2.5), GOLD, [([(x, y + 29), (x + 34, y + 29), (x + 34, y + 38), (x, y + 38)], (222, 166, 62))])


def effects(c):
    p, t = c.p, c.p["t"]
    keep, c.p = c.p, dict(POSE)     # drawn upright, not leaning with the body
    if p["fx"] == "zzz":
        for i in range(3):
            q = (t + i / 3) % 1
            k = 2.6 + q * 3.4
            x, y = 92 + q * 18 + math.sin(q * 6) * 2, 44 - q * 34
            if .06 < q < .94:
                for colour, w in ((LINE, 4), ((190, 222, 255), 2)):
                    c.stroke([(x, y), (x + k * 1.6, y), (x, y + k * 1.7), (x + k * 1.6, y + k * 1.7)], colour, w)
    elif p["fx"] == "think":
        for i, (x, y, r) in enumerate(((98, 30, 2.4), (105, 22, 3.6), (114, 11, 6))):
            grow = max(0., min(1., (t * 4 - i)))
            if grow and t < .94:
                c.shape(oval(x, y, r * grow + .3, r * grow + .3), (240, 246, 255), line=1.8)
    elif p["fx"] == "question":
        y = 8 + 2 * math.sin(t * 2 * math.pi)
        q = oval(108, y + 6, 5.4, 5.4, 185, 400, 16) + [(108.4, y + 14), (108, y + 17)]
        for colour, w in ((LINE, 6.4), (GOLD, 3.6)):
            c.stroke(q, colour, w)
        c.shape(oval(108, y + 23, 2.2, 2.2), GOLD, line=1.7)
    elif p["fx"] == "sparkle":
        for i, (x, y, k) in enumerate(((20, 40, 5), (112, 30, 6), (104, 66, 4), (30, 16, 4), (116, 92, 4))):
            g = abs(math.sin((t + i * .21) * math.pi * 2)) * k
            if g > .8:
                star = [(x + (g if j % 2 == 0 else g * .3) * math.sin(j * math.pi / 4), y - (g if j % 2 == 0 else g * .3) * math.cos(j * math.pi / 4)) for j in range(8)]
                c.shape(star, (255, 226, 130), line=1.6)
    c.p = keep


def draw(**kw):
    p = dict(POSE, **kw)
    c = Canvas(p)
    sit = p["sit"]
    drop = 15 * sit
    move = lambda q: (q[0], q[1] + drop)
    # legs belong to the ground: they do not lean or drop with the body
    def legs():
        hip = 92 + drop
        leg(c, (69, hip), p["leg_b"] + 74 * sit, p["knee_b"] + 6 * sit, False)
        leg(c, (56, hip), p["leg_a"] + 66 * sit, p["knee_a"] + 2 * sit, True)
    c.tf = move
    cape(c, p["cape"], 1 - .10 * sit)
    if not p["armed"]:                                  # weapons on the back while the hands are busy
        sword(c, (38, 92), -38)
        shield(c, 40, 82, 14, .95)
    if p["armed"]:
        h = arm(c, (77, 73), p["arm_b"], False, -14)
        sword(c, h, p["sword"])
    c.tf = lambda q: q
    legs()
    c.tf = move
    # torso with a blue tabard and belt
    body = rbox(46, 64, 81, 97, 9)
    c.shape(body, STEEL, [(rbox(42, 60, 54, 100, 3), STEEL_D)])
    c.shape([(54, 66), (76, 66), (78, 101), (65, 104), (52, 101)], BLUE, [([(52, 66), (58, 66), (57, 106), (50, 106)], BLUE_D), ([(70, 66), (74, 66), (76, 104), (71, 104)], BLUE_L)], 1.8)
    c.shape(rbox(46, 88, 81.5, 93, 1.6), LEATHER, line=1.8)
    c.shape(rbox(62, 86.6, 71, 94.4, 1.6), GOLD, line=1.8)
    if p["hold"]:
        held(c, p["hold"], p["t"])
        if p["hold"] == "folder":
            arm(c, (77, 73), 82, False, 2)
            helmet(c)
            arm(c, (52, 74), 84, True, 4)
        else:
            helmet(c)
            arm(c, (54, 75), 66, True, 30)
    else:
        helmet(c)
        h = arm(c, (49, 74), p["arm_a"], True, 34)
        shield(c, h[0] - 1, h[1] + 1, -6 + p["arm_a"] * .12)
    c.tf = lambda q: q
    effects(c)
    return c.im.resize((FRAME, FRAME), Image.LANCZOS)


# ------------------------------------------------------------- animations
sin = lambda t, k=1, o=0: math.sin((t * k + o) * 2 * math.pi)
ease = lambda t: t * t * (3 - 2 * t)
lerp = lambda a, b, t: a + (b - a) * t


def idle(t):
    blink = 0.05 if .47 < t < .53 or .57 < t < .61 else 1
    return dict(y=0, head_y=.9 * sin(t), arm_a=18 + 2 * sin(t), arm_b=-20 - 2 * sin(t), sword=2 * sin(t), cape=2 * sin(t, 1, .2), eye=blink, look=.5 * sin(t, 1, .4), squash=.012 * sin(t))


def walk(t, k=1.0, armed=True, hold=None):
    a = sin(t)
    return dict(y=-abs(sin(t, 1, .25)) * 2.4 * k, leg_a=27 * a * k, leg_b=-27 * a * k, knee_a=max(0, sin(t, 1, .30)) * 30 * k, knee_b=max(0, sin(t, 1, .80)) * 30 * k,
                arm_a=18 - 14 * a * k, arm_b=-20 + 12 * a * k, sword=5 * a, lean=3 * k, cape=7 * k + 3 * sin(t, 2), head=1.6 * sin(t, 2), armed=armed, hold=hold)


def run(t):
    p = walk(t, 1.45)
    p.update(lean=13, cape=22 + 4 * sin(t, 2), head=-5, y=-abs(sin(t, 1, .25)) * 7, sword=38 + 6 * sin(t))
    return p


def jump(t):
    if t < .2:
        k = ease(t / .2)
        return dict(squash=.16 * k, arm_a=18 - 20 * k, cape=2)
    if t < .82:
        q = (t - .2) / .62
        h = 4 * q * (1 - q)
        return dict(y=-15 * h, squash=-.05 * (1 - q), leg_a=24 * h, leg_b=-14 * h, knee_a=40 * h, knee_b=26 * h, arm_a=44 * h, arm_b=-20 - 40 * h, cape=lerp(-4, 16, q), sword=-14 * h)
    k = 1 - ease((t - .82) / .18)
    return dict(squash=.15 * k, cape=4 * k)


def sit_down(t):
    k = ease(t)
    return dict(sit=k, squash=.05 * math.sin(k * math.pi), arm_a=lerp(18, 30, k), arm_b=lerp(-20, -8, k), sword=lerp(0, 24, k), cape=3 * (1 - k))


def sit(t):
    return dict(sit=1, arm_a=30, arm_b=-8, sword=24, head_y=1 * sin(t), head=2 * sin(t), look=sin(t, 1, .3), eye=.05 if .5 < t < .56 else 1, cape=1.5 * sin(t))


def sleep(t):
    return dict(sit=1, arm_a=30, arm_b=-8, sword=30, head=15 + 1.8 * sin(t), head_y=3 + 1.4 * sin(t), eye=0, fx="zzz", cape=1 * sin(t))


def celebrate(t):
    h = abs(sin(t, 1))
    return dict(y=-11 * h, squash=.07 * (1 - h) - .02, arm_b=-158 + 10 * sin(t, 2), sword=-6 + 10 * sin(t, 2), arm_a=30 + 34 * h, leg_a=12 * h, leg_b=-12 * h, cape=9 * h, head=-6, mood="happy", fx="sparkle")


def think(t):
    return dict(head=-7 + 2 * sin(t), look=.9, arm_a=64 + 3 * sin(t), arm_b=-14, fx="think", cape=sin(t), eye=.75, head_y=.6 * sin(t))


def confused(t):
    return dict(head=10 * sin(t), look=sin(t), arm_a=34, arm_b=-44, sword=16, eye=1.1, fx="question", lean=2 * sin(t), cape=2 * sin(t))


def carry(t):
    return walk(t, .85, armed=False, hold="file")


def push(t):
    p = walk(t, .8, armed=False, hold="folder")
    p.update(lean=0, x=-5 + 1.2 * sin(t, 2), head=5, cape=10 + 2 * sin(t, 2))
    return p


def turn(t):
    return dict(look=lerp(0, -1.6, ease(t)), head=-4 * math.sin(t * math.pi), cape=8 * math.sin(t * math.pi), y=-2 * math.sin(t * math.pi), eye=1 if t < .3 or t > .7 else .05)


def dangle(t):
    return dict(leg_a=12 * sin(t), leg_b=-14 * sin(t, 1, .1), knee_a=14, knee_b=20, arm_a=50 + 8 * sin(t), arm_b=-62 + 8 * sin(t), sword=20 * sin(t), cape=8 * sin(t), eye=1.15, head=3 * sin(t))


#          pose      frames fps  loops
SHEETS = {
    "idle": (idle, 20, 9, True), "walk": (walk, 12, 16, True), "run": (run, 10, 20, True), "jump": (jump, 14, 20, False),
    "sit_down": (sit_down, 7, 16, False), "sit": (sit, 14, 7, True), "sleep": (sleep, 16, 6, True), "celebrate": (celebrate, 14, 16, True),
    "think": (think, 12, 8, True), "confused": (confused, 12, 9, True), "carry": (carry, 12, 14, True), "push": (push, 12, 12, True),
    "turn": (turn, 5, 20, False), "dangle": (dangle, 10, 12, True),
}


def tone(name, notes, volume=.16, rate=22050):
    """Small bell-like sounds, so the project ships no third-party audio."""
    data = []
    for freq, length in notes:
        n = int(rate * length)
        for i in range(n):
            t = i / rate
            v = sum(a * math.sin(2 * math.pi * freq * m * t) for m, a in ((1, 1), (2.76, .35), (5.4, .12)))
            data.append(int(32767 * volume * v * math.exp(-t * 9) * min(1, i / 80) / 1.5))
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(struct.pack(f"<{len(data)}h", *data))


def make_sheet(name):
    fn, n, _, loop = SHEETS[name]
    sheet = Image.new("RGBA", (FRAME * n, FRAME))
    for i in range(n):
        t = i / n if loop else i / (n - 1)
        sheet.paste(draw(**dict(fn(t), t=t)), (FRAME * i, 0))
    sheet.save(OUT / f"{name}.png", optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    info = {}
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(make_sheet, SHEETS))
    for name, (_, n, fps, loop) in SHEETS.items():
        info[name] = {"frames": n, "fps": fps, "loop": loop}
    (OUT / "sheets.json").write_text(json.dumps({"frame": FRAME, "sheets": info}, indent=1))
    icon = draw(**idle(0)).crop((22, 32, 246, 256)).resize((256, 256), Image.LANCZOS)
    icon.save(OUT / "knight.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    for name, points in (("check", [(14, 34), (27, 47), (51, 18)]), ("down", [(16, 26), (32, 42), (48, 26)])):
        mark = Image.new("RGBA", (64, 64))
        ImageDraw.Draw(mark).line(points, fill=(18, 22, 31, 255) if name == "check" else GOLD + (255,), width=9, joint="curve")
        mark.save(OUT / f"{name}.png")
    tone("hello.wav", [(660, .12), (880, .35)])
    tone("done.wav", [(523, .1), (659, .1), (784, .1), (1047, .5)])
    tone("oops.wav", [(330, .14), (247, .4)])
    print("sprites:", sum(v["frames"] for v in info.values()), "frames")


if __name__ == "__main__":
    main()
