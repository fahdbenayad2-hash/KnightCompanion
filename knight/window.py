"""The windows on the desktop: the knight, its speech bubble and the round-cornered menu."""
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import winutil
from .gate import Gate, DURATION
from .character import FEET, Brain, Sprites
from .personality import is_arabic
from .theme import GOLD, INK, near, paint_panel


def areas():
    """Usable part of every screen, without the taskbar."""
    return [(g.left(), g.top(), g.right() + 1, g.bottom() + 1) for g in (s.availableGeometry() for s in QGuiApplication.screens())]


class KnightWindow(QWidget):
    """Only the pixels of the knight react to the mouse: Windows passes clicks through fully transparent ones."""
    clicked, menu_wanted, dropped, moved, gone = Signal(), Signal(QPoint), Signal(), Signal(), Signal()

    def __init__(self, settings):
        super().__init__()
        self.setWindowTitle("Knight Companion")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.sprites, self.last = Sprites(), time.monotonic()
        l, t, r, b = areas()[0]
        x, y = settings["position"] or (r - 160, b)
        self.brain = Brain(areas, x, y)
        self.drawn, self.press, self.dragging = None, None, False
        self.timer = QTimer(self, timerType=Qt.PreciseTimer, timeout=self.tick)
        self.gate = Gate()
        self.entrance, self.leaving = None, False
        self.apply(settings)
        self.summon()

    def apply(self, settings):
        """Take over size, speed and so on; safe to call at any time."""
        b = self.brain
        b.size, b.speed = settings["size"], settings["animation_speed"]
        b.frequency, b.autonomous = settings["movement_frequency"], settings["autonomous"]
        b.x, b.y = b.keep(b.x, b.y)
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint
        if settings["always_on_top"]:
            flags |= Qt.WindowStaysOnTopHint
        if flags != self.windowFlags():
            self.setWindowFlags(flags)
        self.setWindowOpacity(settings["opacity"])
        self.setFixedSize(b.side, b.side)
        self.drawn = None
        self.show()
        self.place()

    def place(self):
        b = self.brain
        ax = FEET[0] if b.facing > 0 else 1 - FEET[0]
        self.move(round(b.x - b.side * ax), round(b.y - b.side * FEET[1]))
        self.moved.emit()

    def head(self):
        b = self.brain
        return b.x, b.y - b.size * (.88 if b.resting else 1.02)

    def summon(self):
        """Restart the entrance without changing the saved position or queuing timers."""
        self.drawn, self.leaving = None, False
        self.entrance = self.last = time.monotonic()
        self.timer.start(16)
        self.update()

    def leave(self):
        """The entrance backwards: he returns to the gate, it closes, and gone is sent once."""
        if self.leaving:
            return
        self.press, self.dragging, self.brain.held = None, False, False
        self.brain.wake()
        self.summon()
        self.leaving = True

    def tick(self):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        b = self.brain
        if self.leaving:
            self.update()
            if now - self.entrance >= DURATION:
                self.timer.stop()
                self.hide()
                self.gone.emit()
            return
        if self.entrance is not None:
            if now - self.entrance < DURATION and not b.working and b.anim == "idle":
                self.update()
                return
            self.entrance = None
            self.drawn = None
        before = (b.x, b.y, b.facing)
        b.tick(dt, winutil.seconds_since_input())
        if not b.held and (b.x, b.y, b.facing) != before:
            self.place()
        look = (b.anim, b.frame, b.facing)
        if look != self.drawn:
            self.drawn = look
            self.update()
        if self.timer.interval() != b.interval:
            self.timer.setInterval(b.interval)

    def paintEvent(self, _):
        b, p = self.brain, QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        if b.facing < 0:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        if self.entrance is not None:
            seconds = time.monotonic() - self.entrance
            self.gate.draw(p, max(0, DURATION - seconds) if self.leaving else seconds, self.sprites, b.side, self.devicePixelRatioF())
        else:
            p.drawPixmap(0, 0, self.sprites.frame(b.anim, b.frame, b.side, self.devicePixelRatioF()))
        p.end()

    # ------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if self.leaving:
            return
        if self.entrance is not None:
            self.entrance = None
            self.update()
        if e.button() == Qt.LeftButton:
            self.press, self.dragging = e.globalPosition(), False

    def mouseMoveEvent(self, e):
        if self.press is None:
            return
        d = e.globalPosition() - self.press
        if not self.dragging and abs(d.x()) + abs(d.y()) > 6:
            self.dragging = True
            self.brain.grab()
            self.timer.setInterval(20)
        if self.dragging:
            b, at = self.brain, e.globalPosition()
            b.x, b.y = at.x(), at.y() + b.size * .75         # held by the top of the helmet
            self.place()

    def mouseReleaseEvent(self, e):
        if self.leaving:
            return
        if e.button() == Qt.RightButton:
            self.menu_wanted.emit(e.globalPosition().toPoint())
        elif e.button() == Qt.LeftButton and self.press is not None:
            self.press = None
            if self.dragging:
                self.dragging = False
                self.brain.drop(self.brain.x, self.brain.y)
                self.place()
                self.dropped.emit()
            else:
                self.clicked.emit()


class Bubble(QWidget):
    """What the knight says. The mouse goes straight through it."""

    def __init__(self, knight):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.knight = knight
        self.text = QLabel(self, wordWrap=True, textFormat=Qt.PlainText)
        self.text.setStyleSheet(f"color: {INK}; font-size: 13px;")
        self.timer = QTimer(self, singleShot=True, timeout=self.hide)
        knight.moved.connect(lambda: self.isVisible() and self.follow())

    def say(self, text):
        self.text.setLayoutDirection(Qt.RightToLeft if is_arabic(text) else Qt.LeftToRight)
        self.text.setText(text)
        self.text.setMaximumWidth(240)
        metrics = self.text.fontMetrics()
        width = min(240, metrics.boundingRect(0, 0, 9999, 9999, 0, text).width() + 6)
        height = self.text.heightForWidth(width)
        self.text.setGeometry(13, 10, width, height)
        self.resize(width + 26, height + 30)
        self.follow()
        self.show()
        self.update()
        self.timer.start(2200 + 55 * len(text))

    def follow(self):
        x, y = self.knight.head()
        screen = QGuiApplication.screenAt(QPoint(int(x), int(y))) or QGuiApplication.primaryScreen()
        a = screen.availableGeometry()
        left = min(max(x - self.width() / 2, a.left() + 4), a.right() - self.width() - 4)
        self.tail = x - left
        self.move(int(left), int(max(y - self.height(), a.top() + 2)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QPainterPath()
        body.addRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 12), 10, 10)
        x = min(max(self.tail, 20), self.width() - 20)
        tail = QPainterPath(QPointF(x - 7, self.height() - 13))
        tail.lineTo(x, self.height() - 2)
        tail.lineTo(x + 7, self.height() - 13)
        shape = body.united(tail)
        p.fillPath(shape, QColor("#f7f1e1"))
        p.setPen(QPen(QColor(GOLD), 1.5))
        p.drawPath(shape)


class ActionMenu(QWidget):
    """Small floating menu on left click. It closes as soon as something else is clicked."""
    ITEMS = (("talk", "\ue8bd"), ("organize", "\ue8b7"), ("cleanup", "\ue74c"), ("find", "\ue721"), ("open_app", "\ue71d"), ("quick", "\ue945"), ("settings", "\ue713"))

    def __init__(self, voice, act):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        box = QVBoxLayout(self)
        box.setContentsMargins(7, 8, 7, 8)
        box.setSpacing(1)
        for key, glyph in self.ITEMS:
            b = QPushButton(objectName="row", cursor=Qt.PointingHandCursor)
            row = QHBoxLayout(b)
            row.setContentsMargins(10, 0, 14, 0)
            row.setSpacing(11)
            for w in (QLabel(glyph, objectName="icon"), QLabel(voice.text(key))):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
                row.addWidget(w)
            row.addStretch(1)
            b.setAccessibleName(voice.text(key))
            b.setMinimumSize(196, 33)
            b.clicked.connect(lambda _=False, k=key: (self.close(), act(k)))
            box.addWidget(b)

    def paintEvent(self, _):
        paint_panel(self, 10)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Down, Qt.Key_Up):
            self.focusNextPrevChild(e.key() == Qt.Key_Down)
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and QApplication.focusWidget():
            QApplication.focusWidget().click()
        else:
            super().keyPressEvent(e)

    def open_at(self, knight):
        x, y = knight.head()
        near(self, x, y + knight.brain.size * .8, knight.brain.size * .45)
        self.show()
