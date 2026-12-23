"""The only things an assistant can do. Each tool is a fixed function with a checked schema.

There is no tool that runs a command, deletes a file or writes file contents. Anything that
moves files goes through ctx.confirm_plan(), which shows the preview to the user.
"""
import difflib
import logging
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import organizer as org
from . import winutil

log = logging.getLogger("knight")
PLACES = ["desktop", "downloads", "documents", "pictures", "music", "videos"]
KIND_NAMES = list(org.KINDS)


@dataclass
class Result:
    text: str                                         # what the user reads
    data: dict = field(default_factory=dict)          # what the model reads
    files: list = field(default_factory=list)         # paths shown as clickable rows
    ok: bool = True


class Context:
    """What the tools need from the app. The app overrides the asking and moving parts."""

    def __init__(self, settings, voice, folders=None, protected=None):
        self.settings, self.voice = settings, voice
        self.folders = folders or winutil.user_folders()
        self.guard = org.Guard(self.folders.values(), protected)
        for extra in settings["allowed_folders"]:
            try:
                self.guard.allow(extra)
            except org.Refused:
                pass
        self.journal = org.Journal(settings.folder / "transactions")
        self.apps = {}
        self.lang = settings["language"]

    def t(self, key, **values):
        return self.voice.text(key, self.lang, **values)

    # -- replaced by the app; the defaults refuse everything
    def ask(self, question):
        return False

    def confirm_plan(self, plan):
        return None

    def progress(self, done, total, name):
        pass

    def stop(self):
        return False

    def screenshot(self):
        raise org.Refused("Screenshots are not available")

    def launch(self, target):
        os.startfile(target)

    # -- shared helpers
    def folder(self, place):
        """A place name or a full path. An unknown folder needs the user's permission once."""
        path = self.folders.get(str(place).lower()) or place
        try:
            return self.guard.read(path)
        except org.NeedsPermission as e:
            if not self.ask(self.t("access_q", folder=e.folder)):
                raise org.Refused("The user did not allow access to that folder") from None
            self.guard.allow(e.folder)
            self.settings.update(allowed_folders=[*self.settings["allowed_folders"], str(e.folder)])
            log.info("access allowed: %s", e.folder)
            return self.guard.read(path)

    def where(self, path):
        return next((self.t(n) for n, p in self.folders.items() if Path(p) == Path(path)), Path(path).name)

    def run_plan(self, plan):
        if not plan.moves:
            return Result(self.voice.say("tidy", self.lang), {"moved": 0, "note": "nothing to move"})
        total = len(plan.moves)
        plan = self.confirm_plan(plan)
        if not plan or not plan.moves:
            return Result(self.voice.say("cancelled", self.lang), {"moved": 0, "note": "the user cancelled"}, ok=False)
        out = org.execute(plan, self.guard, self.journal, self.progress, self.stop)
        log.info("moved %d of %d files in %s, journal %s", out.done, total, plan.root, out.journal.name)
        text = self.t("moved", n=out.done)
        if out.done + len(out.problems) < len(plan.moves):
            text = self.t("stopped", n=out.done)
        if out.problems:
            text += "\n" + self.t("problems", n=len(out.problems), list="; ".join(f"{a} ({b})" for a, b in out.problems[:5]))
        return Result(text, {"moved": out.done, "problems": out.problems[:20]}, ok=not out.problems)


TOOLS = {}


def tool(description, **params):
    """Register a function. params: name=(type, description, extra schema). A leading ? marks an optional one."""
    def add(fn):
        props, required = {}, []
        for name, (kind, text, *extra) in params.items():
            if kind.startswith("?"):
                kind = kind[1:]
            else:
                required.append(name)
            props[name] = {"type": kind, "description": text, **(extra[0] if extra else {})}
        TOOLS[fn.__name__] = (fn, {"name": fn.__name__, "description": description,
                                   "input_schema": {"type": "object", "properties": props, "required": required, "additionalProperties": False}})
        return fn
    return add


def schemas():
    return [schema for _, schema in TOOLS.values()]


def check(schema, args):
    """Validate arguments from a model. Raises Refused with a reason the model can act on."""
    if not isinstance(args, dict):
        raise org.Refused("Arguments must be an object")
    props = schema["properties"]
    if extra := set(args) - set(props):
        raise org.Refused(f"Unknown arguments: {', '.join(sorted(extra))}")
    if missing := [r for r in schema["required"] if r not in args]:
        raise org.Refused(f"Missing arguments: {', '.join(missing)}")
    types = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list}
    for name, value in args.items():
        p = props[name]
        if not isinstance(value, types[p["type"]]) or (isinstance(value, bool) and p["type"] != "boolean"):
            raise org.Refused(f"{name} must be of type {p['type']}")
        if "enum" in p and value not in p["enum"]:
            raise org.Refused(f"{name} must be one of {', '.join(p['enum'])}")
        if isinstance(value, str) and len(value) > 500:
            raise org.Refused(f"{name} is too long")
        if isinstance(value, list) and (len(value) > 500 or not all(isinstance(v, str) for v in value)):
            raise org.Refused(f"{name} must be a list of at most 500 texts")
        if "minimum" in p and not p["minimum"] <= value <= p["maximum"]:
            raise org.Refused(f"{name} must be between {p['minimum']} and {p['maximum']}")


def run(name, args, ctx):
    """Every request, from a model or the offline parser, comes through here."""
    if name not in TOOLS:
        return Result("", {"error": f"There is no tool called {name}"}, ok=False)
    fn, schema = TOOLS[name]
    try:
        check(schema["input_schema"], args)
        log.info("tool %s %s", name, args)
        return fn(ctx, **args)
    except org.Refused as e:
        log.warning("tool %s refused: %s", name, e)
        return Result(str(e), {"error": str(e)}, ok=False)
    except OSError as e:
        log.warning("tool %s failed: %s", name, e)
        reason = e.strerror or str(e)
        return Result(f"{ctx.voice.say('error', ctx.lang)} {reason}", {"error": reason}, ok=False)


def _rows(items):
    return [{"name": i.name, "path": str(i.path), "type": i.kind, "size": org.size_text(i.size), "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(i.mtime))} for i in items]


WHERE = "desktop, downloads, documents, pictures, music, videos, or a full folder path"
LIMIT = {"minimum": 1, "maximum": 50}


@tool("Count what is directly inside a folder, by type. Changes nothing.", folder=("string", WHERE))
def scan_folder(ctx, folder):
    path = ctx.folder(folder)
    counts = org.summary(org.scan(path, ctx.guard))
    text = ctx.t("contains", where=ctx.where(path), what=ctx.voice.counts(counts, ctx.lang)) if counts else ctx.t("empty_folder", where=ctx.where(path))
    return Result(text, {"folder": str(path), "counts": counts})


@tool("Search for files by name, type, size or age, including subfolders. The result lists full paths.",
      text=("?string", "words that must be in the file name"), kind=("?string", "file type", {"enum": KIND_NAMES}),
      folder=("?string", f"where to search: {WHERE}. Leave out to search desktop, downloads and documents"),
      screenshots=("?boolean", "only screenshots"), min_mb=("?number", "minimum size in MB", {"minimum": 0, "maximum": 1000000}),
      order=("?string", "newest first or largest first", {"enum": ["newest", "largest"]}), limit=("?integer", "how many, default 10", LIMIT))
def find_files(ctx, text="", kind="", folder="", screenshots=False, min_mb=0, order="newest", limit=10):
    folders = [ctx.folder(folder)] if folder else [ctx.folders[p] for p in ("desktop", "downloads", "documents")]
    items = org.find(folders, ctx.guard, text, kind, screenshots, min_mb, order, limit)
    return Result(ctx.t("files_found", n=len(items)) if items else ctx.t("none_found"), {"files": _rows(items)}, [(i.path, i.size) for i in items])


@tool("List what takes the most space directly inside a folder. Folders count with everything in them.", folder=("string", WHERE), limit=("?integer", "how many, default 10", LIMIT))
def largest_items(ctx, folder, limit=10):
    path = ctx.folder(folder)
    items = org.usage(path, ctx.guard, limit)
    return Result(ctx.t("biggest", where=ctx.where(path)) if items else ctx.t("empty_folder", where=ctx.where(path)), {"items": _rows(items)}, [(i.path, i.size) for i in items])


@tool("Sort the loose files of a folder into Images, Videos, Documents, PDFs, Audio, Archives, Shortcuts and Other. The user sees a preview and approves or cancels.", folder=("string", WHERE))
def organize_folder(ctx, folder):
    path = ctx.folder(folder)
    return ctx.run_plan(org.plan_organize(path, ctx.guard, f"{ctx.t('organize') if path == Path(ctx.folders['desktop']) else ctx.where(path)}"))


@tool("Move files that are directly inside one folder into another folder, which is created if needed. Choose them by names, type, words or screenshots; "
      "at least one is required. The user sees a preview and approves or cancels.",
      source=("string", f"folder the files are in: {WHERE}"), destination=("string", "name of a folder inside the source folder, or a full path"),
      names=("?array", "exact file or folder names", {"items": {"type": "string"}}), kind=("?string", "file type", {"enum": KIND_NAMES}),
      text=("?string", "words in the file name"), screenshots=("?boolean", "only screenshots"))
def move_files(ctx, source, destination, names=(), kind="", text="", screenshots=False):
    root = ctx.folder(source)
    if not (names or kind or text or screenshots):
        raise org.Refused("Say which files to move: names, kind, text or screenshots")
    if destination.lower() in ctx.folders:
        target = Path(ctx.folders[destination.lower()])
    elif Path(destination).is_absolute():
        target = Path(destination)
        ctx.folder(target if target.exists() else target.parent)
    else:
        target = root / org.clean_name(destination)
    wanted, words = {n.lower() for n in names}, text.lower().split()
    items = [i for i in org.scan(root, ctx.guard)
             if (i.name.lower() in wanted if wanted else i.kind != "Folders") and (not kind or i.kind == kind)
             and all(w in i.name.lower() for w in words) and (not screenshots or org.is_screenshot(i))]
    if not items:
        return Result(ctx.t("none_found"), {"moved": 0, "note": "no matching files"}, ok=False)
    return ctx.run_plan(org.plan_moves(f"{target.name}", items, lambda i: target, root, ctx.guard))


@tool("Create an empty folder.", name=("string", "name of the new folder"), folder=("?string", f"where to create it, default desktop: {WHERE}"))
def create_folder(ctx, name, folder="desktop"):
    path, new = org.create_folder(ctx.folder(folder), name, ctx.guard, ctx.journal)
    return Result(ctx.t("created" if new else "exists", name=path.name), {"path": str(path), "created": new}, [(path, 0)])


@tool("Open a file or folder with its normal program.", path=("string", "a place name such as downloads, or a full path from a search result"))
def open_path(ctx, path):
    known = ctx.folders.get(path.lower())
    target = Path(known) if known else Path(path)
    if not known:
        ctx.folder(target if target.is_dir() else target.parent)
        target = ctx.guard.read(target)
    if not target.exists():
        raise org.Refused("That file no longer exists")
    if target.is_file() and target.suffix.lower() in org.EXECUTABLE and not ctx.ask(ctx.t("run_q", name=target)):
        return Result(ctx.t("cancelled"), {"note": "the user declined"}, ok=False)
    ctx.launch(str(target))
    return Result(ctx.t("opened", name=ctx.where(target)), {"opened": str(target)})


def _plain(text):
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    for a, b in (("أإآٱ", "ا"), ("ة", "ه"), ("ى", "ي")):
        text = re.sub(f"[{a}]", b, text)
    return re.sub(r"[^\w\s+#]", " ", text).strip()


ALIASES = {"كروم": "google chrome", "جوجل كروم": "google chrome", "قوقل كروم": "google chrome", "chrome": "google chrome", "المفكره": "notepad", "الحاسبه": "calculator", "الاله الحاسبه": "calculator",
           "calc": "calculator", "calculatrice": "calculator", "وورد": "word", "الوورد": "word", "اكسل": "excel", "الاكسل": "excel", "بوربوينت": "powerpoint", "الاعدادات": "settings",
           "اعدادات ويندوز": "settings", "الرسام": "paint", "ديسكورد": "discord", "تلغرام": "telegram", "واتساب": "whatsapp", "سبوتيفاي": "spotify", "فوتوشوب": "photoshop", "فاير فوكس": "firefox",
           "فايرفوكس": "firefox", "vs code": "visual studio code", "vscode": "visual studio code", "bloc notes": "notepad", "كلود": "claude"}
BUILTIN = {"notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe", "file explorer": "explorer.exe", "explorer": "explorer.exe", "المستكشف": "explorer.exe", "مستكشف الملفات": "explorer.exe",
           "browser": "https://www.google.com", "my browser": "https://www.google.com", "المتصفح": "https://www.google.com", "متصفح": "https://www.google.com", "settings": "ms-settings:"}


def match_app(name, apps):
    """Best installed match for a spoken name, or None."""
    wanted = _plain(name)
    wanted = ALIASES.get(wanted, wanted)
    if not wanted:
        return None
    if wanted in BUILTIN:
        return wanted.title(), BUILTIN[wanted]
    names = {_plain(n): n for n in apps if not re.search(r"uninstall|désinstaller|إلغاء التثبيت", n, re.I)}
    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted + " "), lambda n: re.search(rf"\b{re.escape(wanted)}\b", n)):
        hits = sorted(filter(test, names), key=len)
        if hits:
            return names[hits[0]], apps[names[hits[0]]]
    close = difflib.get_close_matches(wanted, names, 1, .82)
    return (names[close[0]], apps[names[close[0]]]) if close else None


@tool("Open an installed application, chosen from the Start menu by name.", name=("string", "application name, for example Chrome or Notepad"))
def open_application(ctx, name):
    hit = match_app(name, ctx.apps)
    if not hit:
        return Result(ctx.t("no_app", name=name), {"error": "not installed", "similar": difflib.get_close_matches(name, ctx.apps, 5, .4)}, ok=False)
    ctx.launch(hit[1])
    return Result(ctx.t("opened", name=hit[0]), {"opened": hit[0]})


@tool("Take a screenshot of all screens and save it in the Pictures folder.")
def take_screenshot(ctx):
    path = ctx.screenshot()
    return Result(ctx.t("saved_shot", name=path.name), {"path": str(path)}, [(path, path.stat().st_size)])


@tool("Undo the last change the knight made to files. The user is asked first.")
def undo_last(ctx):
    tx = ctx.journal.last_undoable()
    if not tx:
        return Result(ctx.t("no_undo"), {"note": "nothing to undo"}, ok=False)
    if not ctx.ask(ctx.t("undo_q", title=tx["title"], time=tx["time"], n=tx["moved"])):
        return Result(ctx.t("cancelled"), {"note": "the user cancelled"}, ok=False)
    out = org.undo(tx, ctx.guard, ctx.journal, ctx.progress)
    log.info("undid %s: %d files back", tx["path"].name, out.done)
    text = ctx.t("undone", n=out.done)
    if out.problems:
        text += "\n" + ctx.t("problems", n=len(out.problems), list="; ".join(f"{a} ({b})" for a, b in out.problems[:5]))
    return Result(text, {"restored": out.done, "problems": out.problems[:20]}, ok=not out.problems)


@tool("Empty the Recycle Bin. The user is always asked first, because this is permanent.")
def empty_recycle_bin(ctx):
    count, size = winutil.recycle_bin()
    if not count:
        return Result(ctx.t("bin_empty"), {"items": 0})
    if not ctx.ask(ctx.t("bin_q", n=count, size=org.size_text(size))):
        return Result(ctx.t("cancelled"), {"note": "the user cancelled"}, ok=False)
    winutil.empty_recycle_bin()
    log.info("recycle bin emptied: %d items", count)
    return Result(ctx.t("bin_done"), {"deleted": count})
