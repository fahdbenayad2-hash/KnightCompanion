"""Moves the parts of Astra's knight (art-src) and writes one sprite sheet per animation plus sheets.json.

Run:  python tools/make_sprites.py
Every frame comes from a pose (joint angles, bob, eyes...), so all animations use the same knight.
Angles are degrees; positive swings a limb forward, to the viewer's right. Positions are pixels of the 2048 px art.
The first, drawn knight is kept in art-src/classic.
"""
import json
import math
import struct
import wave
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT, ART = ROOT / "knight" / "assets", ROOT / "art-src"
FRAME = 320                     # saved pixels per frame
TALL = 194                      # height of the standing knight inside a frame
FEET = (160, 302)               # where his feet are inside a frame, see FEET in knight/character.py
STAND = (1210, 1930)            # the same point in the art
SS = 2                          # frames are put together larger, then reduced
K = TALL / 1680 * SS            # art pixels to working pixels
J = json.loads((ART / "joints.json").read_text("utf-8"))
HIPS = (1168, 1440)

LINE, GOLD = (20, 22, 30), (240, 190, 84)

POSE = dict(x=0, y=0, sit=0, lean=0, squash=0, head=0, head_y=0, leg_a=0, leg_b=0, knee_a=0, knee_b=0,
            arm=0, elbow=0, sword=0, arm_b=0, elbow_b=0, shield=0, cape=0, wave=1.0, eye=1, look=0, armed=True, hold=None, fx=None, t=0.0)


def oval(cx, cy, rx, ry, a0=0, a1=360, n=40):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


# ------------------------------------------------------------- matrices
def move(x, y):
    return np.array([[1, 0, x], [0, 1, y], [0, 0, 1.]])


def turn_at(deg, c):
    a = math.radians(-deg)
    r = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.]])
    return move(*c) @ r @ move(-c[0], -c[1])


def size_at(sx, sy, c):
    return move(*c) @ np.diag([sx, sy, 1.]) @ move(-c[0], -c[1])


@lru_cache(None)
def part(name):
    """A part at working size. The first run keeps the small copies, which makes later ones quick."""
    small = ART / "small" / f"{name}-{TALL * SS}.png"
    if not small.exists():
        im = Image.open(ART / f"{name}.png").convert("RGBA")
        n = round(im.width * K)
        small.parent.mkdir(exist_ok=True)
        im.resize((n, n), Image.LANCZOS).save(small)
    return Image.open(small).convert("RGBA")


VIEW = move(FEET[0] * SS, FEET[1] * SS) @ np.diag([K, K, 1.]) @ move(-STAND[0], -STAND[1])


def put(canvas, im, m):
    """Lay a part on the frame. m moves art pixels."""
    if isinstance(im, str):
        im = part(im)
    go = VIEW @ m @ np.diag([1 / K, 1 / K, 1.])
    l, t, r, b = im.getbbox()
    corners = (go @ np.array([[l, r, l, r], [t, t, b, b], [1, 1, 1, 1]]))[:2]
    x0, y0 = np.floor(corners.min(1)).astype(int) - 2
    x1, y1 = np.ceil(corners.max(1)).astype(int) + 2
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, canvas.width), min(y1, canvas.height)
    if x1 <= x0 or y1 <= y0:
        return
    inv = np.linalg.inv(go) @ move(x0, y0)
    canvas.alpha_composite(im.transform((int(x1 - x0), int(y1 - y0)), Image.AFFINE, tuple(inv[:2].ravel()), Image.BICUBIC), (int(x0), int(y0)))


def cloak(t, wave, k=1):
    """The cloak ripples: every column slides up and down, more the further it is from the shoulder."""
    a = np.asarray(part("01_cloak_back").convert("RGBa"), np.float32)
    h, w = a.shape[:2]
    x = np.arange(w) / K
    far = np.clip((1050 - x) / 1000, 0, 1) ** 1.3
    d = far * wave * K * (30 * np.sin(2 * np.pi * (t * k + x / 620)) + 12 * np.sin(2 * np.pi * (2 * t * k + x / 330)))
    y = np.arange(h)[:, None] - d[None]
    i = np.clip(np.floor(y).astype(int), 0, h - 2)
    f = (y - i)[..., None].clip(0, 1)
    c = np.arange(w)[None]
    return Image.fromarray((a[i, c] * (1 - f) + a[i + 1, c] * f).round().clip(0, 255).astype("uint8"), "RGBa").convert("RGBA")


class Marks:
    """Signs beside the head, on a 128 x 128 grid. Upright, not leaning with the body."""
    def __init__(self, size):
        self.im, self.k = Image.new("RGBA", (size, size)), size / 128

    def px(self, pts):
        return [((x * .8 + 6) * self.k, (y * .8 + 24) * self.k) for x, y in pts]

    def shape(self, pts, fill, line=2.4):
        d, pts = ImageDraw.Draw(self.im), self.px(pts)
        d.polygon(pts, fill=fill + (255,))
        d.line(pts + pts[:2], fill=LINE + (255,), width=round(line * .8 * self.k), joint="curve")

    def stroke(self, pts, colour, w):
        d, pts, w = ImageDraw.Draw(self.im), self.px(pts), w * .8 * self.k
        d.line(pts, fill=colour + (255,), width=round(w), joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=colour + (255,))


def effects(c, p):
    t = p["t"]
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
            g = abs(math.sin((t + i * .21) * math.pi * 2)) * k * 1.5
            if g > 1.6:
                star = [(x + (g if j % 2 == 0 else g * .3) * math.sin(j * math.pi / 4), y - (g if j % 2 == 0 else g * .3) * math.cos(j * math.pi / 4)) for j in range(8)]
                c.shape(star, (255, 226, 130), line=.9)


def draw(**kw):
    p = dict(POSE, **kw)
    im = Image.new("RGBA", (FRAME * SS, FRAME * SS))
    s = p["sit"]
    root = move(p["x"], p["y"]) @ size_at(1 + p["squash"] * .6, 1 - p["squash"], STAND)
    body = root @ move(-60 * s, 235 * s) @ turn_at(-p["lean"], HIPS)
    legs = root @ move(-60 * s, 235 * s)

    def leg(side, angle, knee):
        hip = legs @ turn_at(angle, J[f"{side}_hip"])
        shin = hip @ turn_at(-knee, J[f"{side}_knee"])
        put(im, {"near": "08_near_shin_boot", "far": "05_far_shin_boot"}[side], shin)
        put(im, {"near": "07_near_thigh", "far": "04_far_thigh"}[side], hip)

    near = body @ turn_at(p["arm"], J["near_shoulder"])
    fore = near @ turn_at(p["elbow"], J["near_elbow"])
    far = body @ turn_at(p["arm_b"], J["far_shoulder"])
    fore_b = far @ turn_at(p["elbow_b"], J["far_elbow"])
    put(im, cloak(p["t"], p["wave"]), body @ turn_at(-p["cape"], J["cloak_top"]))
    if not p["armed"]:                                   # both hands are busy: the weapons hang on his back
        put(im, "14_sword", body @ move(-60, -620) @ turn_at(8, J["near_hand"]))
        put(im, "15_shield", body @ move(-930, -60) @ turn_at(-10, (1720, 1235)))
    put(im, "02_far_upper_arm", far)
    if p["armed"]:
        put(im, "03_far_forearm_hand", fore_b)
    if s < .5:
        leg("far", p["leg_b"], p["knee_b"])
        leg("near", p["leg_a"], p["knee_a"])
    put(im, "06_torso", body)
    if s >= .5:                                          # sitting: the legs lie in front of him
        leg("far", p["leg_b"], p["knee_b"])
        leg("near", p["leg_a"], p["knee_a"])
    if p["hold"] == "crate":
        put(im, "03_far_forearm_hand", fore_b)
    put(im, "09_cloak_front", body)
    head = body @ move(0, p["head_y"]) @ turn_at(-p["head"], J["neck"])
    put(im, "10_helm", head)
    if p["eye"] > .3:
        put(im, "11_eyes", head @ move(p["look"] * 34, 0) @ size_at(1, 1, (1250, 483)))
    if p["hold"] == "file":
        put(im, "03_far_forearm_hand", fore_b)
        put(im, "file", body @ move(1330 - 1024, 1090 - 1024 + 8 * math.sin(p["t"] * 4 * math.pi)) @ turn_at(-24, (1024, 1024)) @ size_at(1.15, 1.15, (1024, 1024)))
    if p["hold"] == "crate":
        put(im, "crate", root @ move(1930 - 1024 - p["x"], 1930 - 1365) @ size_at(1.12, 1.12, (1024, 1365)))
    put(im, "12_near_upper_arm", near)
    put(im, "13_near_forearm_hand", fore)
    if p["armed"]:
        put(im, "14_sword", fore @ turn_at(p["sword"], J["near_hand"]))
        put(im, "15_shield", fore_b @ turn_at(p["shield"], J["far_hand"]))
    if p["fx"]:
        c = Marks(FRAME * SS)
        effects(c, p)
        im.alpha_composite(c.im)
    return im.resize((FRAME, FRAME), Image.LANCZOS)


# ------------------------------------------------------------- animations
sin = lambda t, k=1, o=0: math.sin((t * k + o) * 2 * math.pi)
ease = lambda t: t * t * (3 - 2 * t)
lerp = lambda a, b, t: a + (b - a) * t
SEAT = dict(sit=1, leg_a=78, leg_b=74, knee_a=2, knee_b=0, arm=4, elbow=12, sword=-66, arm_b=4, elbow_b=34, shield=-30)


def idle(t):
    return dict(head_y=7 * sin(t), arm=1.5 * sin(t), elbow=1.5 * sin(t, 1, .1), arm_b=-1.5 * sin(t), sword=1.5 * sin(t), eye=0 if .47 < t < .56 else 1, look=.5 * sin(t, 1, .4), squash=.010 * sin(t))


def walk(t, k=1.0):
    a = sin(t)
    return dict(y=-abs(sin(t, 1, .25)) * 34 * k, leg_a=26 * a * k, leg_b=-26 * a * k, knee_a=max(0, sin(t, 1, .30)) * 34 * k, knee_b=max(0, sin(t, 1, .80)) * 34 * k,
                arm=-15 * a * k, elbow=10 + 5 * a, sword=-16 - 6 * a, arm_b=7 * a * k, shield=-3 * a, lean=3 * k, cape=4 * k, wave=1.5 * k, head=1.6 * sin(t, 2), head_y=6 * sin(t, 2, .1))


def run(t):
    p = walk(t, 1.45)
    p.update(lean=12, cape=14, wave=2.4, head=-6, y=-abs(sin(t, 1, .25)) * 90, sword=-26, elbow=30)
    return p


def jump(t):
    if t < .2:
        k = ease(t / .2)
        return dict(squash=.13 * k, arm=-16 * k, elbow=14 * k)
    if t < .82:
        q = (t - .2) / .62
        h = 4 * q * (1 - q)
        return dict(y=-430 * h, squash=-.04 * (1 - q), leg_a=24 * h, leg_b=-10 * h, knee_a=40 * h, knee_b=26 * h, arm=-46 * h, elbow=10 * h, arm_b=16 * h, cape=lerp(6, -12, q), wave=1 + 1.4 * h)
    k = 1 - ease((t - .82) / .18)
    return dict(squash=.13 * k, arm=-10 * k)


def sit_down(t):
    k = ease(t)
    p = {n: v * k for n, v in SEAT.items()}
    p["squash"] = .05 * math.sin(k * math.pi)
    return p


def sit(t):
    return dict(SEAT, head_y=8 * sin(t), head=2 * sin(t), look=sin(t, 1, .3), eye=0 if .5 < t < .58 else 1, wave=.7)


def sleep(t):
    return dict(SEAT, head=13 + 1.8 * sin(t), head_y=26 + 9 * sin(t), eye=0, fx="zzz", wave=.4, squash=.008 * sin(t))


def celebrate(t):
    h = abs(sin(t, 1))
    return dict(y=-190 * h, squash=.06 * (1 - h) - .02, arm=-142 + 8 * sin(t, 2), elbow=-6, sword=22 + 8 * sin(t, 2), arm_b=26 * h, leg_a=12 * h, leg_b=-8 * h, cape=5 * h, wave=1.8, head=-6, fx="sparkle")


def think(t):
    return dict(head=-7 + 2 * sin(t), look=.9, arm=3 * sin(t), arm_b=5, shield=-4, fx="think", head_y=5 * sin(t))


def confused(t):
    return dict(head=9 * sin(t), look=sin(t), arm=-24, elbow=-14, sword=40, arm_b=14, fx="question", lean=2 * sin(t))


def carry(t):
    p = walk(t, .85)
    p.update(armed=False, hold="file", arm=26 + 2 * sin(t, 2), elbow=62, arm_b=-14, elbow_b=-92 + 2 * sin(t, 2))
    return p


def push(t):
    p = walk(t, .8)
    p.update(armed=False, hold="crate", lean=10, x=-150 + 14 * sin(t, 2), head=-4, arm=60, elbow=26, arm_b=26, elbow_b=14, cape=6, y=0)
    return p


def turn(t):
    return dict(look=lerp(0, -1.4, ease(t)), head=-4 * math.sin(t * math.pi), cape=6 * math.sin(t * math.pi), wave=2, y=-30 * math.sin(t * math.pi), eye=1 if t < .3 or t > .7 else 0)


def dangle(t):
    return dict(leg_a=12 * sin(t), leg_b=-10 * sin(t, 1, .1), knee_a=14, knee_b=16, arm=-34 + 6 * sin(t), elbow=-8, arm_b=22 + 6 * sin(t), sword=48 - 6 * sin(t), cape=-8 + 4 * sin(t), wave=2, head=3 * sin(t))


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
    for f in ART.glob("*.png"):
        if f.stem not in ("master", "preview"):
            part(f.stem)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(make_sheet, SHEETS))
    for name, (_, n, fps, loop) in SHEETS.items():
        info[name] = {"frames": n, "fps": fps, "loop": loop}
    (OUT / "sheets.json").write_text(json.dumps({"frame": FRAME, "sheets": info}, indent=1))
    head = [Image.open(ART / f"{n}.png").convert("RGBA").crop((820, 170, 1550, 900)) for n in ("09_cloak_front", "10_helm", "11_eyes")]
    icon = Image.new("RGBA", head[0].size)
    for im in head:
        icon.alpha_composite(im)
    icon = icon.resize((256, 256), Image.LANCZOS)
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
