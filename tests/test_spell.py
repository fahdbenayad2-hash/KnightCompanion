"""The written spell: matching, the window, and what main() does with the order."""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import sys

import pytest
from PySide6.QtCore import QLockFile, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from knight import app as appmod
from knight import spell
from knight.personality import Voice
from knight.settings import DEFAULTS, Settings
from knight.settings_dialog import SettingsDialog


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path)


@pytest.fixture(scope="module")
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def spelled(qt, tmp_path, monkeypatch):
    """main() started with --spell, where the user writes the given order."""
    def run(order):
        monkeypatch.setenv("KNIGHT_HOME", str(tmp_path))
        monkeypatch.setattr(sys, "argv", ["knight", "--spell"])
        monkeypatch.setattr(appmod, "make_qt", lambda: qt)
        monkeypatch.setattr(spell, "ask", lambda *_: order)
        monkeypatch.setattr(appmod, "App", lambda _: pytest.fail("started a knight"))
        return appmod.main()
    return run


@pytest.mark.parametrize("text, order", [
    ("arise", "summon"), ("  ARISE! ", "summon"), ("انهض يا فارس", "summon"), ("إنهَضْ  يا فــارس", "summon"),
    ("begone", "dismiss"), ("ارجع يا فارس.", "dismiss"), ("arise now", None), ("", None), ("!!", None), (",", None), ("فارس", None)])
def test_words(settings, text, order):
    assert spell.order_for(settings, text) == order


def test_own_words_and_empty_fallback(settings):
    settings.update(summon_spell="Abra Cadabra، تعال", dismiss_spell=" , ")
    assert [spell.order_for(settings, t) for t in ("abra cadabra", "تعال", "arise", "begone")] == ["summon", "summon", None, "dismiss"]


def test_window(qt, settings):
    w = spell.Spell(Voice(settings), settings)
    w.show()
    w.cast()
    assert w.failed == 0                                      # empty words are not a try
    for _ in range(3):
        w.words.setText("open sesame")
        QTest.keyClick(w.words, Qt.Key_Return)
        assert w.isVisible() and w.order is None and not w.grab().isNull()
    assert "انهض يا فارس" in w.note.text()
    w.words.setText("begone")
    QTest.keyClick(w.words, Qt.Key_Return)
    assert w.order == "dismiss" and not w.isVisible()
    again = spell.Spell(Voice(settings), settings)
    again.show()
    QTest.keyClick(again.words, Qt.Key_Escape)
    assert again.order is None and not again.isVisible()


def test_settings_window_keeps_spells(qt, settings):
    d = SettingsDialog(Voice(settings), settings, lambda _: None, lambda: None)
    d.spells["summon_spell"].setText("rise")
    assert d.save() == ""
    assert Settings(settings.folder)["summon_spell"] == "rise" and settings["dismiss_spell"] == DEFAULTS["dismiss_spell"]


@pytest.mark.parametrize("order", ["summon", "dismiss", None])
def test_order_reaches_the_running_knight(spelled, tmp_path, order):
    here = QLockFile(str(tmp_path / "running.lock"))
    assert here.tryLock(0)
    assert spelled(order) == 0
    bell = tmp_path / "summon.signal"
    assert bell.read_text().startswith(order) if order else not bell.exists()
    here.unlock()


def test_dismiss_without_a_knight_starts_nothing(spelled):
    assert spelled("dismiss") == 0


def test_one_window_at_a_time(qt, settings, monkeypatch):
    monkeypatch.setattr(spell, "ask", lambda *_: pytest.fail("second window"))
    first = QLockFile(str(settings.folder / "spell.lock"))
    assert first.tryLock(0)
    assert appmod.ask_spell(settings) is None
    first.unlock()
