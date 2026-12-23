"""One-shot summoning entrance. Atlas coordinates are in a 320 px sprite frame."""
from math import pi, sin
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from .character import ANIMS, ASSETS, FEET

FPS = 32
DURATION = 56 / FPS


def ease(t):
    t = min(1., max(0., t))
    return t * t * (3 - 2 * t)


class Gate:
    def __init__(self):
        self.atlas = QPixmap(str(ASSETS / 'gate.png'))

    def draw(self, p, seconds, sprites, side, dpr):
        index = min(55, max(0, int(seconds * FPS)))
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.scale(side / 320, side / 320)
        if seconds < DURATION:
            p.drawPixmap(QRectF(0, 0, 320, 320), self.atlas,
                         QRectF(index % 8 * 320, index // 8 * 320, 320, 320))
        if seconds > .33:
            # Start behind the rim. The boots advance downstage as the knight
            # grows to his normal height, then settle at the usual foot anchor.
            u = ease((seconds - .33) / 1.15)
            if seconds < .81:
                path = QPainterPath()
                margin = 100 * ease((seconds - .5) / .31)
                path.addEllipse(QRectF(36, 55, 186, 228).adjusted(-margin, -margin, margin, margin))
                p.setClipPath(path)
            p.setOpacity(ease((seconds - .33) / .48))
            stride = (seconds - .33) / 1.14
            walking = stride < 1
            anim = 'walk' if walking else 'idle'
            frame = int(2 * stride * ANIMS[anim]['frames']) % ANIMS[anim]['frames'] if walking else 0
            size = 320 * (.38 + .62 * u)
            x = 129 + 31 * u
            y = 215 + 87 * u - 3 * abs(sin(stride * 4 * pi)) * (1 - u)
            knight = sprites.frame(anim, frame, side, dpr)
            p.drawPixmap(QRectF(x - FEET[0]*size, y - FEET[1]*size, size, size),
                         knight, QRectF(knight.rect()))
        p.restore()
