import random

from knight.character import ANIMS, FEET, Brain

ONE = [(0, 0, 1280, 680)]
TWO = [(0, 0, 1280, 680), (1280, 200, 3200, 1240)]


def inside(b, areas):
    h, up, down = b.side / 2, b.side * FEET[1], b.side * (1 - FEET[1])
    return any(l <= b.x - h and b.x + h <= r and t <= b.y - up + 1 and b.y + down <= m + 1 for l, t, r, m in areas)


def test_never_leaves_the_screen_and_does_varied_things():
    for areas in (ONE, TWO):
        b = Brain(lambda: areas, 600, 600, random.Random(1))
        b.frequency, seen = 1.0, set()
        moving = steps = 0
        for _ in range(60000):
            b.tick(.05)
            seen.add(b.anim)
            steps += 1
            moving += bool(b.target)
            assert inside(b, areas), (b.x, b.y)
        assert {"idle", "walk", "run", "sit", "jump", "think", "turn"} <= seen
        assert .05 < moving / steps < .7


def test_autonomy_off_stays_put():
    b = Brain(lambda: ONE, 600, 600, random.Random(1))
    b.autonomous = False
    at = (b.x, b.y)
    for _ in range(5000):
        b.tick(.1)
    assert (b.x, b.y) == at


def test_sleeps_and_wakes():
    b = Brain(lambda: ONE, 600, 600, random.Random(1))
    for _ in range(100):
        b.tick(.1, quiet=400)
    assert b.anim == "sleep"
    b.tick(.1, quiet=0)
    assert b.anim == "idle"
    b.rest("sleep")                             # told to sleep: stays asleep while the user works
    for _ in range(3000):
        b.tick(.1, quiet=0)
    assert b.anim == "sleep"
    b.wake()
    assert b.anim == "idle"


def test_work_carries_until_told_to_stop():
    b, seen = Brain(lambda: ONE, 600, 600, random.Random(3)), set()
    b.work(True)
    for _ in range(3000):
        b.tick(.05)
        seen.add(b.anim)
    assert {"carry", "push"} <= seen
    b.work(False)
    assert b.anim == "idle"


def test_every_animation_ends():
    for name in ANIMS:
        if name in ("sit", "sleep", "dangle", "sit_down", "turn"):
            continue
        b = Brain(lambda: ONE, 600, 600, random.Random(5))
        b.autonomous = False
        b.play(name)
        for _ in range(1500):
            b.tick(.05)
        assert b.anim == "idle", name


def test_drag_and_screen_removed():
    areas = list(TWO)
    b = Brain(lambda: areas, 2500, 900, random.Random(1))
    b.grab()
    b.drop(-500, 99999)
    assert inside(b, areas)
    b.drop(2500, 900)
    areas.pop()
    b.x, b.y = b.keep(b.x, b.y)
    assert inside(b, areas)
