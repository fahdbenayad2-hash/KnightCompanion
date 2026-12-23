"""The knight itself: sprite frames, and a small brain that decides what to do next.

Brain has no user interface in it, so its behaviour can be tested without a screen.
Coordinates are where the knight's feet are.
"""
import json
import math
import random
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
SHEETS = json.loads((ASSETS / "sheets.json").read_text("utf-8"))
ANIMS = SHEETS["sheets"]
FEET = (160 / 320, 302 / 320)            # where the feet are inside a frame
FRAME_RATIO = 1.65                      # a frame is this much larger than the knight's height
WALK, RUN, CARRY = 62, 175, 88          # pixels per second for a knight 100 px tall
SLEEP_AFTER = 300                       # seconds without anybody using the computer


class Sprites:
    """Frames scaled for the current size and screen. A sheet is loaded when it is first needed."""

    def __init__(self):
        self.key, self.frames = None, {}

    def frame(self, anim, index, side, dpr):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage, QPixmap
        if self.key != (side, dpr):
            self.key, self.frames = (side, dpr), {}
        if anim not in self.frames:
            sheet, n = QImage(str(ASSETS / f"{anim}.png")), SHEETS["frame"]
            px = round(side * dpr)
            made = []
            for i in range(ANIMS[anim]["frames"]):
                pix = QPixmap.fromImage(sheet.copy(i * n, 0, n, n).scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
                pix.setDevicePixelRatio(dpr)
                made.append(pix)
            self.frames[anim] = made
        return self.frames[anim][index]


class Brain:
    def __init__(self, areas, x=0, y=0, rng=None):
        self.areas = areas                  # function returning [(left, top, right, bottom)], one per screen
        self.rng = rng or random.Random()
        self.size, self.speed, self.frequency, self.autonomous = 100, 1.0, .5, True
        self.facing, self.anim, self.clock = 1, "idle", 0.0
        self.target, self.queue, self.hold = None, [], 0.0
        self.held = self.working = self.staying = False     # in the user's hand / moving files / told to rest or repeat
        self.x, self.y = self.keep(x, y)
        self.wait = 6.0

    # ------------------------------------------------------------ screen
    @property
    def side(self):
        return round(self.size * FRAME_RATIO)

    def keep(self, x, y):
        """Nearest place where the whole frame is on a screen."""
        half, above, below = self.side / 2 + 2, self.side * FEET[1], self.side * (1 - FEET[1])
        best = None
        for l, t, r, b in self.areas():
            px, py = min(max(x, l + half), r - half), min(max(y, t + above), b - below)
            d = (px - x) ** 2 + (py - y) ** 2
            if best is None or d < best[0]:
                best = (d, px, py)
        return best[1], best[2]

    # --------------------------------------------------------- animation
    @property
    def frame(self):
        a = ANIMS[self.anim]
        i = int(self.clock * a["fps"])
        return i % a["frames"] if a["loop"] else min(i, a["frames"] - 1)

    @property
    def interval(self):
        """Milliseconds until the next look is needed: smooth while moving, cheap while still."""
        return 20 if self.target else round(1000 / (ANIMS[self.anim]["fps"] * self.speed))

    def _show(self, anim, seconds=0.0):
        if anim != self.anim or not ANIMS[anim]["loop"]:
            self.anim, self.clock = anim, 0.0
        self.hold = seconds

    # ----------------------------------------------------------- orders
    def play(self, anim, seconds=3.0):
        """Show one animation for a while (loops) or once, then go back to idle."""
        self.target, self.queue, self.staying = None, [], False
        if anim in ("sit", "sleep"):
            self.rest(anim)
        elif anim in ("walk", "run", "carry", "push"):
            self.wander(anim)
        else:
            self._show(anim, seconds)

    def go(self, x, y, anim="walk"):
        self.staying = False
        x, y = self.keep(x, y)
        if math.hypot(x - self.x, y - self.y) < 4:
            return
        side = 1 if x >= self.x else -1
        if side != self.facing and abs(x - self.x) > 2:
            self.target = None
            self._show("turn")
            self.queue = [("face", side), ("go", (x, y, anim))]
        else:
            self.target = (x, y)
            self._show(anim)

    def wander(self, anim="walk"):
        areas = self.areas()
        here = next((a for a in areas if a[0] <= self.x <= a[2] and a[1] <= self.y <= a[3]), areas[0])
        if len(areas) > 1 and self.rng.random() < .15:
            here = self.rng.choice(areas)
        far = self.rng.uniform(140, 420) * (1.7 if anim == "run" else 1)
        room_right, room_left = here[2] - self.x - self.side / 2, self.x - here[0] - self.side / 2
        side = self.rng.choice((1, -1))
        if (room_right if side > 0 else room_left) < 90:        # near an edge: turn round
            side = -side
        self.go(min(max(self.x + side * far, here[0]), here[2]), min(max(self.y + self.rng.uniform(-50, 50), here[1]), here[3]), anim)

    def rest(self, anim="sit"):
        self.target, self.staying = None, True
        if self.anim in ("sit", "sleep"):
            self.queue = []
            self._show(anim)
        else:
            self._show("sit_down")
            self.queue = [("show", anim)]

    @property
    def resting(self):
        return self.anim in ("sit_down", "sit", "sleep")

    def wake(self):
        self.staying, self.queue, self.target = False, [], None
        self._show("idle")
        self.wait = self._pause()

    def grab(self):
        self.held, self.staying, self.target, self.queue = True, False, None, []
        self._show("dangle")

    def drop(self, x, y):
        self.held = False
        self.x, self.y = self.keep(x, y)
        self._show("idle")
        self.wait = self._pause() + 5

    def work(self, on):
        """Carry things back and forth while files are being moved."""
        self.working = on
        if on:
            self.queue, self.staying = [], False
            self.wander("carry")
        else:
            self.target, self.queue = None, []
            self._show("idle")

    # ------------------------------------------------------------- time
    def _pause(self):
        return self.rng.uniform(.6, 1.4) * (70 - 60 * self.frequency)

    def tick(self, dt, quiet=0.0):
        """Advance by dt seconds. quiet = seconds since anybody used the computer."""
        dt = min(dt, .5)
        self.clock += dt * self.speed
        if self.held:
            return
        if self.target:
            self._step(dt)
            return
        a = ANIMS[self.anim]
        if a["loop"]:
            if self.hold > 0:
                self.hold -= dt
                if self.hold <= 0:
                    self._next()
        elif self.clock * a["fps"] >= a["frames"]:
            self._next()
        if self.anim == "sleep" and not self.staying and quiet < 2:
            self.wake()
        if self.anim != "idle" and not (self.anim == "sit" and not self.staying):
            return
        if self.working:
            self.wander(self.rng.choice(("carry", "carry", "push")))
        elif quiet > SLEEP_AFTER:
            self.rest("sleep")
            self.staying = False
        else:
            self.wait -= dt
            if self.wait <= 0:
                self.wait = self._pause()
                if self.autonomous:
                    self._something()

    def _something(self):
        if self.anim == "sit":
            self.wake()
            return
        choice = self.rng.choices(("walk", "run", "sit", "jump", "think"), (62, 8, 16, 7, 7))[0]
        if choice in ("walk", "run"):
            self.wander(choice)
        elif choice == "sit":
            self.rest("sit")
            self.staying = False
            self.wait = self.rng.uniform(12, 30)
        else:
            self._show(choice, 3)

    def _next(self):
        if self.queue:
            what, value = self.queue.pop(0)
            if what == "face":
                self.facing = value
                self._next()
            elif what == "go":
                self.go(*value)
            else:
                self._show(value)
        else:
            self._show("idle")

    def _step(self, dt):
        rate = {"run": RUN, "carry": CARRY, "push": WALK}.get(self.anim, WALK) * self.size / 100 * self.speed
        dx, dy = self.target[0] - self.x, self.target[1] - self.y
        far, step = math.hypot(dx, dy), rate * dt
        if far <= step:
            self.x, self.y = self.target
            self.target = None
            self._show("idle")
            return
        x, y = self.keep(self.x + dx / far * step, self.y + dy / far * step)
        if math.hypot(x - self.x, y - self.y) < step * .2:          # a gap between two screens: stop here
            self.target = None
            self._show("idle")
        self.x, self.y = x, y
