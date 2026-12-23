"""Shared look: dark steel panels with a thin gold edge."""
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

INK, PANEL, FIELD, GOLD, TEXT, SOFT, BLUE = "#12161f", "#1c2333", "#131926", "#d8a94c", "#f2ecdc", "#aab2c5", "#3468d6"
ASSETS = (Path(__file__).resolve().parent / "assets").as_posix()
ICONS = "'Segoe Fluent Icons','Segoe MDL2 Assets'"

QSS = f"""
* {{ font-family: 'Segoe UI'; font-size: 13px; color: {TEXT}; }}
QToolTip {{ background: {INK}; border: 1px solid {GOLD}; padding: 4px; }}
QLabel#title {{ font-family: 'Palatino Linotype','Segoe UI'; font-size: 17px; font-weight: 600; }}
QLabel#note {{ color: {SOFT}; font-size: 12px; }}
QLabel#icon, QPushButton#icon {{ font-family: {ICONS}; font-size: 15px; color: {GOLD}; }}
QPushButton {{ background: #2a3347; border: 1px solid #3c4761; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ background: #35415b; border-color: {GOLD}; }}
QPushButton:pressed {{ background: #222a3c; }}
QPushButton:focus {{ border-color: {GOLD}; }}
QPushButton:disabled {{ color: #68718a; border-color: #2c3449; }}
QPushButton#main {{ background: {BLUE}; border-color: #5c8af0; font-weight: 600; }}
QPushButton#main:hover {{ background: #4177e8; }}
QPushButton#main:disabled {{ background: #2a3347; border-color: #2c3449; }}
QPushButton#icon {{ background: transparent; border: 1px solid transparent; padding: 4px; min-width: 22px; min-height: 22px; }}
QPushButton#icon:hover, QPushButton#icon:focus {{ background: #2a3347; }}
QPushButton#row {{ background: transparent; border: 1px solid transparent; text-align: left; padding: 6px 10px; }}
QPushButton#row:hover, QPushButton#row:focus {{ background: #2a3347; }}
QLineEdit, QComboBox, QListWidget, QTreeWidget {{ background: {FIELD}; border: 1px solid #333d55; border-radius: 6px; padding: 6px; selection-background-color: {BLUE}; }}
QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTreeWidget:focus {{ border-color: {GOLD}; }}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox::down-arrow {{ image: url('{ASSETS}/down.png'); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {FIELD}; border: 1px solid {GOLD}; selection-background-color: {BLUE}; }}
QListWidget::item, QTreeWidget::item {{ padding: 4px; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: #2c4374; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: #232c40; }}
QHeaderView::section {{ background: {PANEL}; border: 0; border-bottom: 1px solid #333d55; padding: 5px; color: {SOFT}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTreeWidget::indicator {{ width: 15px; height: 15px; border: 1px solid #5a6684; border-radius: 4px; background: {FIELD}; }}
QCheckBox::indicator:checked, QTreeWidget::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; image: url('{ASSETS}/check.png'); }}
QCheckBox::indicator:focus {{ border-color: {GOLD}; }}
QTreeWidget::indicator:indeterminate {{ background: #8a7340; }}
QSlider::groove:horizontal {{ height: 4px; background: #333d55; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {GOLD}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:focus {{ background: {GOLD}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: #45506b; border-radius: 4px; min-height: 26px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; height: 0; }}
QProgressBar {{ background: {FIELD}; border: 0; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {GOLD}; border-radius: 3px; }}
QMenu {{ background: {PANEL}; border: 1px solid {GOLD}; padding: 5px; }}
QMenu::item {{ padding: 6px 26px 6px 16px; border-radius: 5px; }}
QMenu::item:selected {{ background: #2c4374; }}
QMenu::separator {{ height: 1px; background: #333d55; margin: 4px 8px; }}
"""


def paint_panel(widget, radius=12):
    p = QPainter(widget)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(widget.rect()).adjusted(1, 1, -1, -1), radius, radius)
    p.fillPath(path, QColor(PANEL))
    p.setPen(QPen(QColor(GOLD), 1.4))
    p.drawPath(path)


def near(widget, x, y, gap):
    """Move a window beside the point, completely on that point's screen."""
    widget.adjustSize()
    screen = QGuiApplication.screenAt(QPoint(int(x), int(y))) or QGuiApplication.primaryScreen()
    a, w, h = screen.availableGeometry(), widget.width(), widget.height()
    left = x + gap if x + gap + w <= a.right() else x - gap - w
    widget.move(int(min(max(left, a.left() + 4), a.right() - w - 4)), int(min(max(y - h, a.top() + 4), a.bottom() - h - 4)))


def button(text, slot, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setAutoDefault(False)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: slot())
    return b


def ltr(text):
    """Keep "4 KB" or a date in one piece inside right-to-left text."""
    return f"\u200e{text}\u200e"


def label(text, name="", wrap=True):
    w = QLabel(text)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)             # file names must never be read as markup
    return w


class Panel(QDialog):
    """Frameless window with a title that can be dragged. Escape closes it."""

    def __init__(self, title, width=400, on_top=True):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Dialog | (Qt.WindowStaysOnTopHint if on_top else Qt.Widget))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 14, 18, 18)
        self.box.setSpacing(10)
        self.title = label(title, "title", False)
        close = button("\ue711", self.close, "icon")
        close.setAccessibleName("Close")
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(close)
        self.box.addLayout(head)
        self._grab = None

    def paintEvent(self, _):
        paint_panel(self)

    def mousePressEvent(self, e):
        self._grab = e.globalPosition().toPoint() - self.pos() if e.position().y() < 52 else None

    def mouseMoveEvent(self, e):
        if self._grab is not None:
            self.move(e.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, _):
        self._grab = None

    def actions(self, *buttons):
        row = QHBoxLayout()
        row.addStretch(1)
        for b in buttons:
            row.addWidget(b)
        self.box.addLayout(row)
