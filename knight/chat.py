"""Conversation window: history, typing indicator, progress and clickable results."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QProgressBar, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .organizer import size_text
from .personality import is_arabic
from .theme import Panel, button, label, ltr


class Chat(Panel):
    sent, stop_wanted, open_wanted, reveal_wanted = Signal(str), Signal(), Signal(str), Signal(str)

    def __init__(self, voice, on_top):
        super().__init__(voice.text("app"), 380, on_top)
        self.voice = voice
        self.area = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.log = QVBoxLayout(inner)
        self.log.setContentsMargins(0, 0, 6, 0)
        self.log.setSpacing(8)
        self.log.addStretch(1)
        self.area.setWidget(inner)
        self.area.verticalScrollBar().rangeChanged.connect(lambda _, high: self.area.verticalScrollBar().setValue(high))
        self.box.addWidget(self.area, 1)
        self.typing = label("", "note")
        self.typing.hide()
        self.box.addWidget(self.typing)
        self.bar_box = QWidget()
        row = QHBoxLayout(self.bar_box)
        row.setContentsMargins(0, 0, 0, 0)
        self.bar, self.step = QProgressBar(textVisible=False), label("", "note", False)
        row.addWidget(self.bar, 1)
        row.addWidget(self.step)
        row.addWidget(button(voice.text("cancel"), self.stop_wanted.emit))
        self.bar_box.hide()
        self.box.addWidget(self.bar_box)
        row = QHBoxLayout()
        self.input = QLineEdit(placeholderText=voice.text("placeholder"), maxLength=2000)
        self.input.returnPressed.connect(self._send)
        self.input.textChanged.connect(lambda t: self.input.setLayoutDirection(Qt.RightToLeft if is_arabic(t) else self.layoutDirection()))
        self.send_button = button(voice.text("send"), self._send, "main")
        row.addWidget(self.input, 1)
        row.addWidget(self.send_button)
        self.box.addLayout(row)
        self.dots = QTimer(self, interval=350, timeout=self._dots)
        self.count = 0
        self.area.setMinimumHeight(340)

    def _send(self):
        text = self.input.text().strip()
        if text and self.send_button.isEnabled():
            self.input.clear()
            self.add(text, mine=True)
            self.sent.emit(text)

    def add(self, text, mine=False, files=()):
        bubble = QFrame(objectName="mine" if mine else "his")
        bubble.setStyleSheet("QFrame#mine { background: #2a4a92; border-radius: 9px; } QFrame#his { background: #283146; border-radius: 9px; }")
        bubble.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Minimum)
        bubble.setMaximumWidth(310)
        box = QVBoxLayout(bubble)
        box.setContentsMargins(11, 8, 11, 8)
        box.setSpacing(3)
        words = label(text)
        words.setTextInteractionFlags(Qt.TextSelectableByMouse)
        words.setLayoutDirection(Qt.RightToLeft if is_arabic(text) else Qt.LeftToRight)
        box.addWidget(words)
        words.ensurePolished()                    # measure with the real font
        words.setMinimumWidth(min(286, max(map(words.fontMetrics().horizontalAdvance, text.split("\n"))) + 8))
        for path, size in list(files)[:12]:
            path, row = Path(path), QHBoxLayout()
            b = button("", lambda p=path: self.open_wanted.emit(str(p)), "row")
            b.setText(ltr(b.fontMetrics().elidedText(path.name, Qt.ElideMiddle, 170)) + (f"   {ltr(size_text(size))}" if size else ""))
            b.setToolTip(str(path))
            show = button("\ue838", lambda p=path: self.reveal_wanted.emit(str(p)), "icon")
            show.setToolTip(self.voice.text("show"))
            show.setAccessibleName(self.voice.text("show"))
            row.addWidget(b, 1)
            row.addWidget(show)
            box.addLayout(row)
        line = QHBoxLayout()
        if mine:
            line.addStretch(1)
        line.addWidget(bubble)
        if not mine:
            line.addStretch(1)
        self.log.addLayout(line)

    def busy(self, on):
        self.send_button.setEnabled(not on)
        self.typing.setVisible(on)
        self.count = 0
        self._dots()
        self.dots.start() if on else self.dots.stop()
        if not on:
            self.bar_box.hide()
            self.input.setFocus()

    def _dots(self):
        self.count = self.count % 3 + 1
        self.typing.setText("●" * self.count + "○" * (3 - self.count))

    def progress(self, done, total, name):
        self.bar_box.setVisible(done < total)
        self.bar.setRange(0, total)
        self.bar.setValue(done)
        self.step.setText(f"{done} / {total}")
