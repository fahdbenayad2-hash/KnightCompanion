"""Windows are driven without a screen (offscreen platform) on throwaway folders."""
import os
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from knight import app as appmod
from knight import tools
from knight.dialogs import Confirm, Preview, valid_target
from knight.theme import QSS


@pytest.fixture(scope="session")
def qt():
    q = QApplication.instance() or QApplication([])
    q.setStyleSheet(QSS)
    return q


@pytest.fixture
def app(qt, ctx, desk, monkeypatch, tmp_path):
    monkeypatch.setenv("KNIGHT_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(appmod.winutil, "start_apps", lambda: {"Google Chrome": "chrome"})
    monkeypatch.setattr(appmod.winutil, "seconds_since_input", lambda: 0)
    monkeypatch.setattr(tools.winutil, "user_folders", lambda: ctx.folders)
    a = appmod.App(qt)
    a.opened = []
    a.ctx.launch = a.opened.append
    yield a
    a.shutdown()
    a.knight.timer.stop()
    a.chatter.stop()
    for w in qt.topLevelWidgets():
        w.close()


def until(test, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        if test():
            return
        time.sleep(.01)
    raise AssertionError("timed out")


def question(app, kind):
    until(lambda: isinstance(app.windows.get("question"), kind) and app.windows["question"].isVisible())
    return app.windows["question"]


def test_organize_from_menu_with_preview_and_undo(app, desk):
    app.act("organize")
    p = question(app, Preview)
    assert (desk / "a.png").exists() and len(p.chosen()) == 12
    p.tree.topLevelItem(0).child(0).setCheckState(0, Qt.Unchecked)
    until(lambda: "11" in p.go.text())
    QTest.mouseClick(p.go, Qt.LeftButton)
    until(lambda: not app.busy)
    assert (desk / "a.png").exists() and (desk / "PDFs" / "paper.pdf").exists() and app.knight.brain.working
    until(lambda: app.knight.brain.anim == "celebrate", 7)
    app.act("undo")
    question(app, Confirm).accept()
    until(lambda: not app.busy)
    assert (desk / "paper.pdf").exists() and not (desk / "PDFs").exists()


def test_closing_or_enter_changes_nothing(app, desk):
    for close in (lambda w: w.close(), lambda w: QTest.keyClick(w, Qt.Key_Escape), lambda w: QTest.keyClick(w, Qt.Key_Return)):
        app.windows.pop("question", None)
        app.act("organize")
        w = question(app, Preview)
        close(w)
        if w.isVisible():
            w.close()
        until(lambda: not app.busy)
        assert (desk / "a.png").exists() and not (desk / "Images").exists()


def test_chat_in_both_languages(app, desk):
    app.act("talk")
    for text in ("Find my latest PDF file", "افتح كروم", "sing me a song of the sea"):
        app.chat.input.setText(text)
        QTest.mouseClick(app.chat.send_button, Qt.LeftButton)
        assert app.chat.typing.isVisible()
        until(lambda: not app.busy)
    assert app.opened == ["chrome"] and app.knight.brain.anim == "confused" and app.chat.log.count() == 8


def test_quit_while_a_question_is_open(app, desk):
    app.act("organize")
    question(app, Preview)
    app.shutdown()
    until(lambda: not app.questions)
    assert (desk / "a.png").exists()


def test_settings_save_cancel_and_language(app, monkeypatch):
    changed = []
    monkeypatch.setattr(appmod.winutil, "starts_with_windows", lambda: False)
    monkeypatch.setattr(appmod.winutil, "set_start_with_windows", changed.append)
    app.act("settings")
    d = app.windows["settings"]
    d.sliders["size"].setValue(140)
    assert app.knight.brain.size == 140
    d.reject()
    assert app.knight.brain.size == 100 and app.settings["size"] == 100
    app.act("settings")
    d = app.windows["settings"]
    d.sliders["size"].setValue(120)
    d.language.setCurrentIndex(1)
    d.provider.setCurrentIndex(2)
    assert d.url.isVisibleTo(d) and d.key.isVisibleTo(d)
    d.key.setText("secret-abc")
    d.startup.setChecked(True)
    d.accept()
    assert app.settings["size"] == 120 and app.settings["language"] == "ar" and app.settings.api_key("openai") and changed == [True]
    assert app.voice.text("organize") == "تنظيم سطح المكتب"
    app.qt.setLayoutDirection(Qt.LeftToRight)


def test_drag_click_and_menus(app):
    k = app.knight
    x = k.brain.x
    QTest.mousePress(k, Qt.LeftButton, pos=QPoint(60, 60))
    QTest.mouseMove(k, QPoint(-100, 30))
    QTest.mouseMove(k, QPoint(-140, 20))
    assert k.brain.anim == "dangle"
    QTest.mouseRelease(k, Qt.LeftButton, pos=QPoint(60, 60))
    assert k.brain.x < x and app.settings["position"][0] == round(k.brain.x)
    QTest.mouseClick(k, Qt.LeftButton, pos=QPoint(60, 60))
    assert any(type(w).__name__ == "ActionMenu" and w.isVisible() for w in app.qt.topLevelWidgets())
    assert len(app.context_menu().actions()) == 8


def test_cleanup_lists_unticked_and_asks(app, desk, monkeypatch):
    trashed = []
    monkeypatch.setattr(appmod.QFile, "moveToTrash", lambda p: trashed.append(p) or True)
    (desk / "Empty").mkdir()
    app.act("cleanup")
    until(lambda: "cleanup" in app.windows and app.windows["cleanup"].isVisible())
    w = app.windows["cleanup"]
    assert w.chosen() == []
    w.tree.topLevelItem(0).setCheckState(0, Qt.Checked)
    w.accept()
    question(app, Confirm).reject()
    until(lambda: not app.busy)
    assert trashed == []
    app._trash([(str(desk / "Empty"), 0)])
    question(app, Confirm).accept()
    until(lambda: not app.busy)
    assert trashed == [str(desk / "Empty")]


def test_find_window_recent_and_custom_targets(app, desk):
    app.act("recent")
    w = app.windows["find"]
    until(lambda: w.list.count() == 13)
    assert valid_target(str(desk)) and valid_target("https://example.com")
    assert not any(map(valid_target, ("calc.exe", "http://x.com", "file:///c:/x", r"\\srv\x", "", "cmd /c del *")))

def test_summon_gate(app):
    from knight.gate import DURATION
    from PySide6.QtWidgets import QSystemTrayIcon
    k = app.knight
    assert not k.gate.atlas.isNull()
    app._tray(QSystemTrayIcon.Trigger)
    first = k.entrance
    assert first is not None and k.brain.facing == -1
    app.bell.write_text("summon", encoding="ascii")
    until(lambda: k.entrance is not None and k.entrance > first, 1)
    for size in (80, 160):
        k.apply({**app.settings.values, "size":size})
        k.entrance = time.monotonic() - .9
        k.tick()
        assert not k.grab().isNull()
    pos = k.pos()
    k.entrance = time.monotonic() - DURATION - .1
    k.tick()
    assert k.entrance is None and k.pos() == pos
    assert k.timer.interval() == k.brain.interval
    k.summon()
    QTest.mousePress(k, Qt.LeftButton, pos=QPoint(60, 60))
    assert k.entrance is None


def test_dismiss_goes_through_the_gate_once(app):
    k, gone, menus = app.knight, [], []
    k.gone.disconnect()                                       # do not quit the test's own application
    k.gone.connect(lambda: gone.append(1))
    k.menu_wanted.connect(menus.append)
    k.brain.grab()                                            # even while he is being dragged
    app.bell.write_text("dismiss 1", encoding="ascii")
    until(lambda: k.leaving, 1)
    assert not k.brain.held and app.ctx.stopping.is_set()
    started = k.entrance
    app.dismiss()
    assert k.entrance == started                              # a second order does not restart it
    QTest.mouseClick(k, Qt.LeftButton, pos=QPoint(60, 60))
    QTest.mouseClick(k, Qt.RightButton, pos=QPoint(60, 60))
    assert k.leaving and not menus
    until(lambda: gone, 4)
    assert gone == [1] and not k.isVisible()


def test_summon_cancels_dismiss(app):
    k, gone = app.knight, []
    k.gone.disconnect()
    k.gone.connect(lambda: gone.append(1))
    app.dismiss()
    app.bell.write_text("summon 2", encoding="ascii")
    until(lambda: not k.leaving, 1)
    until(lambda: k.entrance is None, 4)
    assert not gone and k.isVisible()
