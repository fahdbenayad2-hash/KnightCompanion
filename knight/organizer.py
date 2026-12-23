"""Scanning, planning, moving and undoing. No user interface in here.

Rules this module enforces for every caller, the AI included:
  * only folders the user allowed, never protected ones (Guard)
  * a change is first a Plan that can be shown; nothing moves until execute()
  * nothing is overwritten: a taken name becomes "name (2).ext"
  * every step is written to a journal before it happens, so it can be undone
  * nothing is ever deleted
"""
import hashlib
import heapq
import json
import os
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import winutil

KINDS = {
    "Images": "jpg jpeg png gif bmp webp svg ico tif tiff heic heif avif raw cr2 nef arw psd",
    "Videos": "mp4 mkv avi mov wmv flv webm m4v mpg mpeg 3gp ts",
    "Audio": "mp3 wav flac aac ogg m4a wma opus mid midi aiff",
    "PDFs": "pdf",
    "Word": "doc docx docm dot dotx rtf odt",
    "Excel": "xls xlsx xlsm xlsb xltx csv ods",
    "Documents": "txt md ppt pptx pptm odp epub tex log json xml yaml yml ini html htm",
    "Archives": "zip rar 7z tar gz bz2 xz zst iso cab",
    "Shortcuts": "lnk url appref-ms",
}
KIND_OF = {"." + ext: kind for kind, exts in KINDS.items() for ext in exts.split()}
FOLDER_FOR = {"Word": "Documents", "Excel": "Documents", "Unknown": "Other"}      # the rest use their own name
CATEGORY_FOLDERS = ("Images", "Videos", "Documents", "PDFs", "Audio", "Archives", "Shortcuts", "Other")
BUSY = (".tmp", ".crdownload", ".part", ".partial", ".download", ".opdownload")
SCREENSHOT = re.compile(r"^(screen[ _-]?shot|screen[ _-]?capture|capture d.?[eé]cran|snip|لقطة)", re.I)
EXECUTABLE = {".exe", ".msi", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".scr", ".reg", ".lnk",
              ".url", ".hta", ".jar", ".pif", ".msc", ".cpl", ".appref-ms", ".py", ".pyw", ".msix", ".appx", ".inf", ".chm"}


class Refused(Exception):
    """The operation is not allowed. The text is safe to show."""


class NeedsPermission(Refused):
    def __init__(self, folder):
        super().__init__(f"The user has not allowed access to {folder}")
        self.folder = folder


def kind_of(path):
    return KIND_OF.get(Path(path).suffix.lower(), "Unknown")


def inside(path, root):
    path, root = os.path.normcase(str(path)), os.path.normcase(str(root)).rstrip("\\")
    return path == root or path.startswith(root + "\\")


def protected_folders():
    env = os.environ.get
    names = [env("SystemRoot"), env("ProgramFiles"), env("ProgramFiles(x86)"), env("ProgramW6432"), env("ProgramData"), env("APPDATA"), env("LOCALAPPDATA")]
    home = Path.home()
    names += [home / "AppData", home / ".ssh", home / ".aws", home / ".gnupg", home / ".config", home / ".claude"]
    return [Path(n) for n in names if n]


class Guard:
    """Decides which paths may be read or changed."""

    def __init__(self, roots, protected=None):
        self.roots = [Path(r).resolve() for r in roots]
        self.protected = protected_folders() if protected is None else [Path(p) for p in protected]

    def allow(self, folder):
        self.roots.append(self.not_protected(folder))

    def not_protected(self, path):
        text = str(path)
        if not text or "\0" in text or text.startswith(("\\\\", "//")) or not Path(text).is_absolute():
            raise Refused("Only full paths on this computer's own drives are accepted")
        if ":" in text[2:]:
            raise Refused("That path is not valid")
        real = Path(text).resolve()                   # follows links, so a link cannot lead somewhere forbidden
        parts = {p.lower() for p in real.parts}
        if any(inside(real, p) for p in self.protected) or parts & {"$recycle.bin", "system volume information", "recovery", "$windows.~bt"}:
            raise Refused(f"{real} is a protected system or private folder")
        if real == Path(real.anchor) or real.parent == real or real == Path.home() or real == Path.home().parent:
            raise Refused(f"{real} is too broad to work on")
        return real

    def read(self, path):
        real = self.not_protected(path)
        if not any(inside(real, r) for r in self.roots):
            raise NeedsPermission(real if real.is_dir() else real.parent)
        return real

    def write(self, path):
        """For something that will be moved or created: never the user folder itself."""
        path = Path(path)
        parent = self.read(path.parent)
        if path.name in ("", ".", "..") or ":" in path.name:
            raise Refused("That path is not valid")
        real = parent / path.name                     # the entry itself, not what a link points at
        if any(inside(r, real) for r in self.roots) or any(inside(p, real) or inside(real, p) for p in self.protected):
            raise Refused(f"{real} itself cannot be changed")
        return real


def clean_name(name):
    """Validate one file or folder name from a person or a model."""
    name = str(name).strip().rstrip(". ")
    if (not name or len(name) > 120 or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name, re.I)):
        raise Refused("That name cannot be used for a file or folder")
    return name


# --------------------------------------------------------------- scanning
@dataclass
class Item:
    path: Path
    kind: str
    size: int
    mtime: float
    cloud_only: bool = False

    @property
    def name(self):
        return self.path.name


def _item(entry):
    """Item for a directory entry, or None for hidden, system and half-written files."""
    st = entry.stat(follow_symlinks=False)
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & (winutil.HIDDEN | winutil.SYSTEM) or entry.name.startswith(("~$", ".")):
        return None
    if entry.is_symlink() or entry.is_junction():
        return None
    if entry.is_dir(follow_symlinks=False):
        return Item(Path(entry.path), "Folders", 0, st.st_mtime)
    if entry.name.lower().endswith(BUSY):
        return None
    cloud = bool(attrs & (winutil.OFFLINE | winutil.RECALL_OPEN | winutil.RECALL_DATA))
    return Item(Path(entry.path), kind_of(entry.name), st.st_size, st.st_mtime, cloud)


def scan(folder, guard):
    """Visible items directly inside a folder."""
    items = []
    with os.scandir(guard.read(folder)) as entries:
        for entry in entries:
            try:
                item = _item(entry)
            except OSError:
                continue
            if item:
                items.append(item)
    return sorted(items, key=lambda i: i.name.lower())


def walk(folder, guard, limit=80000, seconds=20):
    """All visible files below a folder, without following links. Bounded, never hangs."""
    stack, seen, end = [guard.read(folder)], 0, time.monotonic() + seconds
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > limit or time.monotonic() > end:
                return
            try:
                item = _item(entry)
            except OSError:
                continue
            if item is None:
                continue
            if item.kind == "Folders":
                if entry.name.lower() not in ("node_modules", "__pycache__") and not any(inside(entry.path, p) for p in guard.protected):
                    stack.append(entry.path)
            else:
                yield item


def find(folders, guard, text="", kind="", screenshots=False, min_mb=0, order="newest", limit=20):
    words = [w for w in text.lower().split() if w]

    def matches():
        for folder in folders:
            for i in walk(folder, guard):
                if (all(w in i.name.lower() for w in words) and (not kind or i.kind == kind or FOLDER_FOR.get(i.kind) == kind)
                        and i.size >= min_mb * 1048576 and (not screenshots or is_screenshot(i))):
                    yield i
    key = (lambda i: i.size) if order == "largest" else (lambda i: i.mtime)
    return heapq.nlargest(limit, matches(), key=key)


def is_screenshot(item):
    return item.kind == "Images" and bool(SCREENSHOT.match(item.name))


def usage(folder, guard, limit=10):
    """Largest things directly inside a folder; folders count with everything in them."""
    out = []
    for item in scan(folder, guard):
        if item.kind == "Folders":
            item.size = sum(i.size for i in walk(item.path, guard, seconds=6))
        out.append(item)
    return heapq.nlargest(limit, out, key=lambda i: i.size)


def duplicates(items):
    """Groups of files with identical content. Files that live only in the cloud are not downloaded to compare."""
    by_size = {}
    for i in items:
        if i.size and not i.cloud_only and i.kind != "Folders":
            by_size.setdefault(i.size, []).append(i)
    groups = {}
    for same in by_size.values():
        if len(same) > 1:
            for i in same:
                try:
                    with open(i.path, "rb") as f:
                        groups.setdefault((i.size, hashlib.file_digest(f, "sha256").hexdigest()), []).append(i)
                except OSError:
                    pass
    return [sorted(g, key=lambda i: i.mtime) for g in groups.values() if len(g) > 1]


def review(folder, guard, old_days=180, large_mb=200):
    """What might be worth clearing out. A list to look at, never an action."""
    items = scan(folder, guard)
    old = time.time() - old_days * 86400
    found = {}
    for group in duplicates(items):
        for extra in group[1:]:
            found[extra.path] = (extra, "duplicate", group[0].name)
    for i in items:
        if i.path in found:
            continue
        if i.kind == "Folders":
            try:
                if not any(os.scandir(i.path)):
                    found[i.path] = (i, "empty", "")
            except OSError:
                pass
        elif i.size >= large_mb * 1048576:
            found[i.path] = (i, "large", "")
        elif i.mtime < old and i.kind != "Shortcuts":
            found[i.path] = (i, "old", str(int((time.time() - i.mtime) / 86400)))
    return list(found.values())


# --------------------------------------------------------------- planning
@dataclass
class Move:
    src: Path
    dst: Path
    size: int
    mtime: float


@dataclass
class Plan:
    title: str
    root: Path
    moves: list = field(default_factory=list)
    folders: list = field(default_factory=list)       # may already exist; created only when needed

    def only(self, chosen):
        """The same plan with just the moves the user left ticked."""
        moves = [m for m in self.moves if m.src in chosen]
        return Plan(self.title, self.root, moves, [f for f in self.folders if any(m.dst.parent == f for m in moves)])


def free_name(path, taken=()):
    path = Path(path)
    n, candidate = 2, path
    while os.path.lexists(candidate) or os.path.normcase(candidate) in taken:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate


def plan_moves(title, items, target_for, root, guard):
    """target_for(item) -> destination folder, or None to leave the item where it is."""
    plan, taken = Plan(title, Path(root)), set()
    for item in items:
        target = target_for(item)
        if target is None or item.path.parent == target or inside(target, item.path):
            continue
        src = guard.write(item.path)
        folder = guard.write(target) if not target.exists() else guard.read(target)
        if folder.exists() and not folder.is_dir():
            raise Refused(f"{folder.name} already exists and is not a folder")
        if src.drive.lower() != folder.drive.lower():
            raise Refused("Moving between drives is not supported")
        dst = free_name(folder / src.name, taken)
        taken.add(os.path.normcase(dst))
        if folder not in plan.folders:
            plan.folders.append(folder)
        plan.moves.append(Move(src, dst, item.size, item.mtime))
    return plan


def plan_organize(folder, guard, title="Organize"):
    root = guard.read(folder)
    items = [i for i in scan(root, guard) if i.kind != "Folders"]
    return plan_moves(title, items, lambda i: root / FOLDER_FOR.get(i.kind, i.kind), root, guard)


def summary(items):
    return dict(Counter(i.kind for i in items))


# ------------------------------------------------------ journal, run, undo
class Journal:
    """One append-only file per transaction. A line is on disk before the step it describes."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def new(self, title, root):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = free_name(self.folder / f"{stamp}.jsonl")
        self.add(path, {"title": title, "root": str(root), "time": time.strftime("%Y-%m-%d %H:%M:%S")})
        return path

    @staticmethod
    def add(path, record):
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def load(self, path):
        tx = {"path": path, "title": "", "time": "", "steps": {}, "closed": False}
        for line in Path(path).read_text("utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue                              # a torn last line after a power cut
            if "title" in r:
                tx.update(r)
            elif "do" in r:
                tx["steps"][r["n"]] = dict(r, state="started")
            elif "n" in r:
                tx["steps"][r["n"]]["state"] = r["state"]
            elif r.get("closed"):
                tx["closed"] = True
        for step in tx["steps"].values():             # crashed between the line and the result: look at the disk
            if step["state"] == "started":
                happened = os.path.lexists(step["to"]) and (step["do"] == "mkdir" or not os.path.lexists(step["from"]))
                step["state"] = "done" if happened else "failed"
        return tx

    def history(self):
        """Newest first. Transactions with something left to undo have undoable=True."""
        out = []
        for path in sorted(self.folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime_ns, reverse=True):
            tx = self.load(path)
            tx["undoable"] = any(s["state"] == "done" for s in tx["steps"].values())
            tx["moved"] = sum(s["do"] == "move" and s["state"] == "done" for s in tx["steps"].values())
            out.append(tx)
        return out

    def last_undoable(self):
        return next((t for t in self.history() if t["undoable"]), None)

    def interrupted(self):
        return [t for t in self.history() if not t["closed"] and t["undoable"]]


@dataclass
class Outcome:
    done: int = 0
    problems: list = field(default_factory=list)      # (file name, reason)
    journal: Path = None


def _rename(src, dst):
    """os.rename on Windows fails when the target exists, so it can never overwrite."""
    for _ in range(50):
        dst = free_name(dst)
        try:
            os.rename(src, dst)
            return dst
        except FileExistsError:
            continue
    raise OSError("no free name")


def execute(plan, guard, journal, progress=lambda done, total, name: None, stop=lambda: False):
    """Carry out a plan the user has approved. A file that changed or vanished since is skipped."""
    out, n = Outcome(journal=journal.new(plan.title, plan.root)), 0
    log = lambda **r: journal.add(out.journal, r)
    for folder in plan.folders:
        folder = guard.write(folder) if not folder.exists() else folder
        if not folder.exists():
            log(n=n, do="mkdir", to=str(folder))
            try:
                folder.mkdir()
                log(n=n, state="done")
            except OSError as e:
                log(n=n, state="failed")
                out.problems.append((folder.name, e.strerror or str(e)))
            n += 1
    for i, m in enumerate(plan.moves):
        if stop():
            break
        progress(i, len(plan.moves), m.src.name)
        try:
            src, folder = guard.write(m.src), guard.read(m.dst.parent)
            st = os.lstat(src)
            if not os.path.isdir(src) and (st.st_size, st.st_mtime) != (m.size, m.mtime):
                raise OSError(0, "changed since the preview")
            dst = free_name(folder / m.dst.name)
            log(**{"n": n, "do": "move", "from": str(src), "to": str(dst)})
            try:
                real = _rename(src, dst)
                if real != dst:
                    log(**{"n": n, "do": "move", "from": str(src), "to": str(real)})
                log(n=n, state="done")
                out.done += 1
            except OSError:
                log(n=n, state="failed")
                raise
            finally:
                n += 1
        except (OSError, Refused) as e:
            out.problems.append((m.src.name, getattr(e, "strerror", None) or str(e)))
    progress(len(plan.moves), len(plan.moves), "")
    log(closed=True)
    return out


def create_folder(parent, name, guard, journal):
    path = guard.write(Path(guard.read(parent)) / clean_name(name))
    if path.exists():
        return path, False
    tx = journal.new(f"New folder {path.name}", parent)
    journal.add(tx, {"n": 0, "do": "mkdir", "to": str(path)})
    path.mkdir()
    journal.add(tx, {"n": 0, "state": "done"})
    journal.add(tx, {"closed": True})
    return path, True


def undo(tx, guard, journal, progress=lambda done, total, name: None):
    """Put everything back, newest step first. Created folders go only if they are empty."""
    out = Outcome(journal=tx["path"])
    steps = [s for s in tx["steps"].values() if s["state"] == "done"]
    for i, s in enumerate(sorted(steps, key=lambda s: -s["n"])):
        name = Path(s["to"]).name
        progress(i, len(steps), name)
        try:
            here = guard.write(s["to"])
            if s["do"] == "move":
                back = guard.write(s["from"])
                if not os.path.lexists(here):
                    raise OSError(0, "no longer where I put it")
                _rename(here, back)
                out.done += 1
            else:
                try:
                    os.rmdir(here)                    # refuses when anything is inside
                except OSError:
                    continue
            journal.add(tx["path"], {"n": s["n"], "state": "undone"})
        except (OSError, Refused) as e:
            out.problems.append((name, getattr(e, "strerror", None) or str(e)))
    progress(len(steps), len(steps), "")
    if not tx["closed"]:
        journal.add(tx["path"], {"closed": True})
    return out


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in "B KB" else f"{n:.1f} {unit}"
        n /= 1024
