"""Connects the windows, the tools and the assistant.

Slow work runs on one worker thread at a time. When that thread needs an answer
from the user it sends a signal and waits; the window thread is never blocked.
"""
import logging
import os
import sys
import threading
import time
import winsound
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QFile, QLockFile, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import ai, organizer, spell, tools, winutil
from .character import ASSETS
from .gate import DURATION
from .chat import Chat
from .dialogs import Apps, Cleanup, Confirm, Find, Preview, Quick, ask_name, valid_target
from .personality import Voice, is_arabic
from .settings import Settings
from .settings_dialog import SettingsDialog
from .theme import QSS, near
from .window import ActionMenu, Bubble, KnightWindow

log = logging.getLogger("knight")
POSES = ("idle", "walk", "run", "jump", "sit", "sleep", "celebrate", "think", "confused", "carry", "push")


class Question:
    """An answer the worker thread waits for."""

    def __init__(self):
        self.event, self.value = threading.Event(), None

    def answer(self, value):
        self.value = value
        self.event.set()


class Bridge(QObject):
    call, progress = Signal(object), Signal(int, int, str)       # call: a function to run on the window thread


class AppContext(tools.Context):
    def __init__(self, app):
        super().__init__(app.settings, app.voice)
        self.app = app
        self.stopping = threading.Event()

    def _on_window_thread(self, fn):
        q = Question()
        self.app.questions.add(q)
        self.app.bridge.call.emit(lambda: fn(q))
        q.event.wait()
        self.app.questions.discard(q)
        return q.value

    def ask(self, question):
        return bool(self._on_window_thread(lambda q: self.app.confirm(question, q.answer)))

    def confirm_plan(self, plan):
        return self._on_window_thread(lambda q: self.app.preview(plan, q.answer))

    def screenshot(self):
        path = self._on_window_thread(self.app.screenshot)
        if not path:
            raise OSError(0, "the screenshot could not be saved")
        return path

    def progress(self, done, total, name):
        self.app.bridge.progress.emit(done, total, name)

    def stop(self):
        return self.stopping.is_set()


class App(QObject):
    def __init__(self, qt):
        super().__init__()
        self.qt, self.settings = qt, Settings()
        self.voice = Voice(self.settings)
        self.questions, self.windows, self.busy, self.assistant, self.chat = set(), {}, False, None, None
        self.work_since = 0
        self.bridge = Bridge()
        self.bridge.call.connect(lambda fn: fn(), Qt.QueuedConnection)
        self.bridge.progress.connect(self._progress, Qt.QueuedConnection)
        self.ctx = AppContext(self)
        qt.setLayoutDirection(Qt.RightToLeft if self.voice.lang == "ar" else Qt.LeftToRight)
        self.knight = KnightWindow(self.settings)
        self.bubble = Bubble(self.knight)
        self.knight.clicked.connect(self._clicked)
        self.knight.menu_wanted.connect(lambda at: self.context_menu().popup(at))
        self.knight.dropped.connect(self.save_position)
        self.knight.gone.connect(qt.quit)
        for signal in (qt.screenAdded, qt.screenRemoved, qt.primaryScreenChanged):
            signal.connect(lambda *_: QTimer.singleShot(500, lambda: self.knight.apply(self.settings)))
        self.tray = QSystemTrayIcon(QIcon(str(ASSETS / "knight.ico")), toolTip=self.voice.text("app"))
        self.tray.activated.connect(self._tray)
        self.tray.show()
        qt.aboutToQuit.connect(self.shutdown)
        threading.Thread(target=self._load_apps, daemon=True).start()
        self.greeting = QTimer(self, singleShot=True, timeout=self._greet)
        self.greeting.start(round(1000 * DURATION) + 100)
        # A second launch signals this instance (summon, or dismiss with --dismiss) without starting another pet.
        self.bell = self.settings.folder / "summon.signal"
        self.bell.touch()
        self.watcher = QFileSystemWatcher([str(self.bell)], self)
        self.recall = QTimer(self, singleShot=True, timeout=self._called)
        self.watcher.fileChanged.connect(lambda _: self.recall.start(80))
        self.chatter = QTimer(self, interval=20 * 60000, timeout=self._chatter)
        self.chatter.start()

    # -------------------------------------------------------- small talk
    def say(self, key, **values):
        self.bubble.say(self.voice.say(key, **values))

    def sound(self, name):
        if self.settings["sounds"]:
            winsound.PlaySound(str(ASSETS / f"{name}.wav"), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    def _greet(self):
        b = self.knight.brain
        if not self.busy and not b.held and not b.working and b.anim == "idle" and self.knight.entrance is None:
            self.say("hello")
            self.sound("hello")
            self.knight.brain.play("celebrate", 1.8)
        QTimer.singleShot(7000, self._look_around)

    def _look_around(self):
        if self.ctx.journal.interrupted():
            self.say("interrupted")
            return
        try:
            loose = [i for i in organizer.scan(self.ctx.folders["desktop"], self.ctx.guard) if i.kind != "Folders"]
        except (OSError, organizer.Refused):
            return
        if len(loose) >= 20:
            self.say("messy", n=len(loose))

    def _chatter(self):
        if not self.busy and self.settings["autonomous"] and winutil.seconds_since_input() < 60 and not self.knight.brain.resting:
            self.say("idle")

    def _load_apps(self):
        self.ctx.apps = winutil.start_apps()
        log.info("%d applications found", len(self.ctx.apps))

    # ------------------------------------------------------------- menus
    def _clicked(self):
        if self.knight.brain.anim == "sleep":
            self.knight.brain.wake()
            self.say("wake")
            return
        if not self.busy:
            self.knight.brain.play("idle", 20)
        ActionMenu(self.voice, self.act).open_at(self.knight)

    def _tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.reset_position()
        elif reason == QSystemTrayIcon.Context:
            self.context_menu().popup(QPoint(self.tray.geometry().center()))

    def context_menu(self):
        t, menu = self.voice.text, QMenu()
        menu.setAttribute(Qt.WA_TranslucentBackground, False)
        menu.addAction(t("ask"), lambda: self.act("talk"))
        menu.addAction(t("organize"), lambda: self.act("organize"))
        menu.addAction(t("undo"), lambda: self.act("undo"))
        resting = self.knight.brain.resting
        menu.addAction(t("wake_up" if resting else "break"), self.knight.brain.wake if resting else self.take_break)
        poses = menu.addMenu(t("animation"))
        for name in POSES:
            poses.addAction(t(name), lambda n=name: self.knight.brain.play(n, 6))
        menu.addSeparator()
        menu.addAction(t("settings"), lambda: self.act("settings"))
        menu.addAction(t("exit"), self.dismiss)
        self.menu = menu                                      # keep it alive while it is open
        return menu

    def take_break(self):
        self.knight.brain.rest("sit")
        self.say("rest")

    def act(self, key):
        """Everything the menus and quick tasks can start."""
        simple = {"organize": ("organize_folder", {"folder": "desktop"}), "undo": ("undo_last", {}), "empty_bin": ("empty_recycle_bin", {}), "screenshot": ("take_screenshot", {}),
                  "downloads": ("open_path", {"path": "downloads"}), "notepad": ("open_application", {"name": "notepad"}), "calculator": ("open_application", {"name": "calculator"}),
                  "explorer": ("open_application", {"name": "explorer"}), "browser": ("open_application", {"name": "browser"})}
        if key in simple:
            self.run_tool(*simple[key])
        elif key == "new_folder":
            if name := ask_name(self.voice):
                self.run_tool("create_folder", {"name": name})
        elif key == "talk":
            self.open_chat()
        elif key == "cleanup":
            self.cleanup()
        elif key == "find":
            self._show("find", lambda: Find(self.voice, self.search, self.open_path, self.reveal))
        elif key == "recent":
            self.act("find")
            self.windows["find"]._search()
        elif key == "open_app":
            self._show("apps", lambda: Apps(self.voice, self.ctx.apps, lambda name: self.run_tool("open_application", {"name": name})))
        elif key == "quick":
            self._show("quick", lambda: Quick(self.voice, self.settings, self.act, self.run_custom))
        elif key == "settings":
            self.open_settings()

    def _show(self, name, make):
        """One window of each sort. It stays referenced until it is replaced."""
        old = self.windows.get(name)
        if old and old.isVisible():
            old.raise_()
            old.activateWindow()
            return old
        w = self.windows[name] = make()
        x, y = self.knight.head()
        near(w, x, y + self.settings["size"], self.settings["size"] * .6)
        w.show()
        w.raise_()
        w.activateWindow()
        return w

    # ------------------------------------------------------------ worker
    def start(self, job, done, thinking=True):
        """Run job() on a thread and done(result) here. False if something else is still running."""
        if self.busy:
            self.bubble.say(self.voice.text("busy"))
            return False
        self.busy = True
        self.ctx.stopping.clear()
        if self.chat:
            self.chat.busy(True)
        if thinking:
            self.knight.brain.play("think", 60)

        def body():
            try:
                result = job()
            except ai.AssistantError as e:
                log.warning("assistant: %s", e)
                result = tools.Result(self.voice.text(e.key, self.ctx.lang, **({"x": e.detail} if e.key == "provider_err" else {})), ok=False)
            except organizer.Refused as e:
                result = tools.Result(str(e), ok=False)
            except Exception:
                log.exception("worker failed")
                result = tools.Result(self.voice.say("error", self.ctx.lang), ok=False)
            self.bridge.call.emit(lambda: self._finished(done, result))
        threading.Thread(target=body, daemon=True).start()
        return True

    def _finished(self, done, result):
        self.busy = False
        if self.chat:
            self.chat.busy(False)
        brain, ok = self.knight.brain, getattr(result, "ok", True)
        if brain.working:                                     # let the carrying be seen, then celebrate
            left = max(0, 4.5 - (time.monotonic() - self.work_since))
            QTimer.singleShot(int(left * 1000), lambda: self._celebrate(ok))
        elif not ok:
            brain.play("confused", 3)
        elif not brain.staying:
            brain.play("idle", .1)
        done(result)

    def _celebrate(self, ok):
        brain = self.knight.brain
        if self.busy or not brain.working:
            return
        brain.work(False)
        brain.play("celebrate" if ok else "confused", 3)
        self.say("done" if ok else "error")
        self.sound("done" if ok else "oops")

    def _progress(self, done, total, name):
        brain = self.knight.brain
        if done < total and not brain.working:
            self.work_since = time.monotonic()
            brain.work(True)
            self.say("begin")
        if self.chat:
            self.chat.progress(done, total, name)

    def run_tool(self, name, args, done=None):
        self.ctx.lang = self.voice.lang

        def show(result):
            if self.chat and self.chat.isVisible():
                self.chat.add(result.text, files=result.files)
            if not self.knight.brain.working or not result.ok:
                self.bubble.say(result.text)
        return self.start(lambda: tools.run(name, args, self.ctx), done or show, thinking=False)

    def search(self, args, done):
        return self.run_tool("find_files", args, done)

    def open_path(self, path):
        self.run_tool("open_path", {"path": path})

    def reveal(self, path):
        try:
            winutil.reveal(self.ctx.guard.read(path))
        except (OSError, organizer.Refused) as e:
            self.bubble.say(str(e))

    def run_custom(self, action):
        """The user's own shortcut, opened as Explorer would open it."""
        if not valid_target(action["target"]):
            self.bubble.say(self.voice.text("none_found"))
            return
        log.info("custom action %s", action["name"])
        try:
            os.startfile(action["target"])
        except OSError as e:
            self.bubble.say(f"{self.voice.say('error')} {e.strerror or ''}")

    # -------------------------------------------- questions to the user
    def _ask(self, window, answer, value):
        """Show a question window; call answer exactly once, with a refusal if it is closed."""
        window.finished.connect(lambda code: answer(value() if code else None))
        self.windows["question"] = window
        x, y = self.knight.head()
        near(window, x, y + self.settings["size"], self.settings["size"] * .6)
        window.show()
        window.raise_()
        window.activateWindow()

    def confirm(self, question, answer):
        self._ask(Confirm(self.voice, question), answer, lambda: True)

    def preview(self, plan, answer):
        kinds = {}
        for m in plan.moves:
            kind = "Folders" if m.src.is_dir() else organizer.kind_of(m.src)
            kinds[kind] = kinds.get(kind, 0) + 1
        w = Preview(self.voice, plan, self.voice.text("found", what=self.voice.counts(kinds)))
        self._ask(w, answer, w.result_plan)

    def cleanup(self):
        def show(found):
            if isinstance(found, tools.Result):
                self.bubble.say(found.text)
            elif not found:
                self.bubble.say(self.voice.text("cleanup_none"))
            else:
                w = self._show("cleanup", lambda: Cleanup(self.voice, found))
                w.accepted.connect(lambda: self._trash(w.chosen()))
        self.start(lambda: organizer.review(self.ctx.folders["desktop"], self.ctx.guard), show)

    def _trash(self, chosen):
        size = organizer.size_text(sum(s for _, s in chosen))

        def job():
            if not self.ctx.ask(self.voice.text("trash_q", n=len(chosen), size=size)):
                return tools.Result(self.voice.say("cancelled"), ok=False)
            done, failed = 0, []
            for path, _ in chosen:
                try:
                    real = self.ctx.guard.write(path)
                    ok = QFile.moveToTrash(str(real))
                    ok = ok[0] if isinstance(ok, tuple) else ok
                except organizer.Refused:
                    ok = False
                log.info("to recycle bin (%s): %s", "ok" if ok else "failed", path)
                done += bool(ok)
                if not ok:
                    failed.append(Path(path).name)
            text = self.voice.text("trashed", n=done)
            if failed:
                text += "\n" + self.voice.text("problems", n=len(failed), list="; ".join(failed[:5]))
            return tools.Result(text, ok=not failed)
        self.start(job, lambda r: self.bubble.say(r.text), thinking=False)

    def screenshot(self, q):
        """All screens in one picture, without the knight's own windows."""
        mine = [w for w in self.qt.topLevelWidgets() if w.isVisible()]
        for w in mine:
            w.setWindowOpacity(0)

        def shoot():
            path = None
            try:
                screens = QGuiApplication.screens()
                whole = QRect()
                for s in screens:
                    whole = whole.united(s.geometry())
                ratio = max(s.devicePixelRatio() for s in screens)
                picture = QPixmap(round(whole.width() * ratio), round(whole.height() * ratio))
                picture.setDevicePixelRatio(ratio)
                picture.fill(Qt.black)
                p = QPainter(picture)
                for s in screens:
                    p.drawPixmap(s.geometry().translated(-whole.topLeft()), s.grabWindow(0))
                p.end()
                folder = Path(self.ctx.folders["pictures"]) / "Screenshots"
                folder.mkdir(exist_ok=True)
                target = organizer.free_name(folder / time.strftime("Screenshot %Y-%m-%d %H%M%S.png"))
                path = target if picture.save(str(target)) else None
            except OSError:
                log.exception("screenshot")
            finally:
                for w in mine:
                    w.setWindowOpacity(self.settings["opacity"] if w is self.knight else 1)
                q.answer(path)
        QTimer.singleShot(250, shoot)

    # -------------------------------------------------------------- chat
    def open_chat(self):
        def make():
            if self.chat is None:
                self.chat = Chat(self.voice, self.settings["always_on_top"])
                self.chat.sent.connect(self.send)
                self.chat.stop_wanted.connect(self.ctx.stopping.set)
                self.chat.open_wanted.connect(self.open_path)
                self.chat.reveal_wanted.connect(self.reveal)
                self.chat.add(self.voice.say("hello"))
            return self.chat
        self._show("chat", make)
        self.chat.input.setFocus()

    def send(self, text):
        self.ctx.lang = "ar" if is_arabic(text) else "en"

        def job():
            if self.assistant is None:
                self.assistant = ai.make(self.settings, self.voice)
            return self.assistant.ask(text, self.ctx.lang, lambda name, args: tools.run(name, args, self.ctx))

        def show(reply):
            self.chat.add(reply.text or "...", files=reply.files)
            if not getattr(reply, "understood", True):
                self.knight.brain.play("confused", 3)
        if not self.start(job, show):
            self.chat.add(self.voice.text("busy"))

    # ---------------------------------------------------------- settings
    def open_settings(self):
        if (old := self.windows.get("settings")) and old.isVisible():
            old.raise_()
            return
        d = SettingsDialog(self.voice, self.settings, lambda looks: self.knight.apply({**self.settings.values, **looks}), self.reset_position)

        def finished(code):
            if code and (error := d.save()):
                self.bubble.say(f"{self.voice.say('error')} {error}")
            self.knight.apply(self.settings)
            if code:
                self.assistant = None                         # the next message uses the new choices
                self.qt.setLayoutDirection(Qt.RightToLeft if self.voice.lang == "ar" else Qt.LeftToRight)
                if self.chat and not self.busy:
                    self.chat.close()
                    self.chat = None
                    self.windows.pop("chat", None)
        d.finished.connect(finished)
        self._show("settings", lambda: d)

    def _called(self):
        if self.bell.read_text("ascii", "ignore").startswith("dismiss"):
            self.dismiss()
        else:
            self.reset_position()

    def dismiss(self):
        """Back through the gate, then quit. File work stops after the current file, as with any exit."""
        log.info("dismissed")
        self.ctx.stopping.set()
        self.bubble.hide()
        self.knight.leave()

    def reset_position(self):
        b, g = self.knight.brain, QGuiApplication.primaryScreen().availableGeometry()
        if b.held:
            return
        self.bubble.hide()
        b.wake()
        b.facing = -1
        b.x, b.y = b.keep(g.right() - 160, g.bottom())
        if not b.working:
            self.knight.summon()
        self.knight.place()
        self.knight.raise_()
        self.save_position()

    def save_position(self):
        self.settings.update(position=[round(self.knight.brain.x), round(self.knight.brain.y)])

    def shutdown(self):
        self.ctx.stopping.set()
        for q in list(self.questions):
            q.answer(None)
        end = time.monotonic() + 3
        while self.busy and threading.active_count() > 1 and time.monotonic() < end and self.knight.brain.working:
            time.sleep(.05)                                   # let the file being moved right now finish
        self.save_position()
        self.tray.hide()
        log.info("closed")


def make_qt():
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qt = QApplication(sys.argv)
    qt.setApplicationName("Knight Companion")
    qt.setWindowIcon(QIcon(str(ASSETS / "knight.ico")))
    qt.setStyle("Fusion")
    qt.setStyleSheet(QSS)
    qt.setQuitOnLastWindowClosed(False)
    return qt


def ask_spell(settings):
    """The order the user writes, or None. A second window is not opened."""
    lock = QLockFile(str(settings.folder / "spell.lock"))
    if not lock.tryLock(0):
        return None
    try:
        return spell.ask(Voice(settings), settings)
    finally:
        lock.unlock()


def main():
    qt = None
    order = "dismiss" if "--dismiss" in sys.argv[1:] else "summon"
    settings = Settings()
    settings_folder = settings.folder
    if "--spell" in sys.argv[1:]:
        qt = make_qt()
        order = ask_spell(settings)
        if order is None:
            return 0
    handler = RotatingFileHandler(settings_folder / "knight.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    lock = QLockFile(str(settings_folder / "running.lock"))
    if not lock.tryLock(100):
        (settings_folder / "summon.signal").write_text(f"{order} {time.time_ns()}", encoding="ascii")
        return 0
    if order == "dismiss":                                    # he is not here
        return 0
    qt = qt or make_qt()
    app = App(qt)

    def crashed(kind, error, trace):
        """A bug in one action is logged and mentioned; the knight stays on its feet."""
        log.error("unexpected error", exc_info=(kind, error, trace))
        app.bridge.call.emit(lambda: app.say("error"))
    sys.excepthook = crashed
    threading.excepthook = lambda a: crashed(a.exc_type, a.exc_value, a.exc_traceback)
    log.info("started")
    code = qt.exec()
    lock.unlock()
    return code
