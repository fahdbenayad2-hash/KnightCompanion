"""The written spell: a small gate that waits for the right words.

It runs in its own short-lived process (--spell), started by the shortcut key (listen.py).
The words themselves are in the settings.
"""
import re
import time
import unicodedata

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QDialog, QLineEdit

from .settings import DEFAULTS
from .theme import ASSETS, GOLD, SOFT, TEXT, label

ORDERS = ("summon", "dismiss")
WIDTH, HEIGHT, GATE = 380, 372, 270
FPS, OPEN, TURNS = 32, 16, 18               # frames 0-15 open the gate, the next 18 swing to and fro while it waits


def plain(text):
    """The words without capitals, vowel marks, punctuation or Arabic spelling variants."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c) and c != "\u0640")
    text = text.translate(str.maketrans("أإآٱىة", "اااايه"))
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def spells(settings, order):
    """All accepted wordings, as written in the settings. Without usable words the original spell applies."""
    name = f"{order}_spell"
    made = lambda text: [w.strip() for w in re.split(r"[,،]", text) if plain(w)]
    return made(settings[name]) or made(DEFAULTS[name])


def order_for(settings, text):
    said = plain(text)
    return next((o for o in ORDERS if said and said in map(plain, spells(settings, o))), None)


class Spell(QDialog):
    def __init__(self, voice, settings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(voice.text("spell"))
        self.setFixedSize(WIDTH, HEIGHT)
        self.voice, self.settings, self.order, self.failed = voice, settings, None, 0
        self.atlas, self.born, self.shaken = QPixmap(f"{ASSETS}/gate.png"), time.monotonic(), 0.0
        self.words = QLineEdit(self, maxLength=80, alignment=Qt.AlignCenter)
        self.words.setAccessibleName(voice.text("spell"))
        self.words.setStyleSheet(f"font-family: 'Palatino Linotype','Segoe UI'; font-size: 18px; color: {TEXT}; background: transparent; border: 0;")
        self.words.setGeometry(24, 285, WIDTH - 48, 38)
        self.words.returnPressed.connect(self.cast)
        self.note = label("", "note")
        self.note.setParent(self)
        self.note.setAlignment(Qt.AlignCenter)
        self.note.setStyleSheet(f"color: {SOFT};")
        self.note.setGeometry(20, 322, WIDTH - 40, 40)
        self.timer = QTimer(self, interval=round(1000 / FPS), timeout=self.update)
        self.timer.start()

    def cast(self):
        if not plain(self.words.text()):
            return
        self.order = order_for(self.settings, self.words.text())
        if self.order:
            self.accept()
            return
        self.failed += 1
        self.shaken = time.monotonic()
        self.words.selectAll()
        if self.failed < 3:
            self.note.setText(self.voice.text("spell_wrong"))
        else:                                                 # locked out of one's own knight is no fun
            self.note.setText(self.voice.text("spell_help", a=spells(self.settings, "summon")[-1], b=spells(self.settings, "dismiss")[-1]))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isVisible() and not self.isActiveWindow():
            self.reject()                                     # the user turned to something else

    def paintEvent(self, _):
        now = time.monotonic()
        i = int((now - self.born) * FPS)
        if i >= OPEN:
            i = (i - OPEN) % (2 * TURNS - 2)
            i = OPEN + (i if i < TURNS else 2 * TURNS - 2 - i)
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        since = now - self.shaken
        if since < .4:                                        # the gate flinches at wrong words
            p.translate(7 * (1 - since / .4) * (1 if int(since * 25) % 2 else -1), 0)
        k = GATE / 320                                        # the gate's centre is at 129, 169 of a 320 px frame
        p.drawPixmap(QRectF(WIDTH / 2 - 129 * k, 0, GATE, GATE), self.atlas, QRectF(i % 8 * 320, i // 8 * 320, 320, 320))
        plate = QPainterPath()
        plate.addRoundedRect(QRectF(12, 278, WIDTH - 24, 88 if self.note.text() else 52), 8, 8)
        p.fillPath(plate, QColor(20, 14, 18, 242))
        p.setPen(QPen(QColor(GOLD), 1.3))
        p.drawPath(plate)
        if not self.words.text():                             # Qt hides a centred placeholder while the field has the focus
            p.setFont(self.words.font())
            p.setPen(QColor(242, 236, 220, 120))
            p.drawText(QRectF(self.words.geometry()), Qt.AlignCenter, self.voice.text("spell_hint"))


def ask(voice, settings):
    """Show the gate on the screen with the mouse. Returns summon, dismiss or None."""
    w = Spell(voice, settings)
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    w.move(screen.availableGeometry().center() - QPoint(WIDTH // 2, HEIGHT // 2))
    w.show()
    w.raise_()
    w.activateWindow()
    w.words.setFocus()
    w.exec()
    w.timer.stop()
    return w.order
