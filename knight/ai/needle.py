"""Understands English commands with Needle 3 (Cactus Compute, Apache 2.0), trained on the knight's commands.

It runs inside this program: no internet, no key, nothing is sent anywhere. It only chooses among
the functions in tools.py, which check the arguments and ask the user as for any other assistant.
"""
import ctypes
import json
import logging
import re
import threading
from pathlib import Path

from .base import Reply
from .offline import BIN, Offline, parse

log = logging.getLogger("knight")
HOME = Path(__file__).resolve().parent.parent / "assets" / "needle"


def _t(name, description, required="", optional=""):
    props = {k: {"type": "string"} for k in (*required.split(), *optional.split())}
    return {"name": name, "description": description, "parameters": {"type": "object", "properties": props, "required": required.split()}}


# The exact list the model was trained with. Changing a word here makes its answers worse.
TOOLS = [
    _t("tidy_folder", "Tidy, organize or clean up a folder.", "", "folder"), _t("find_latest", "Find the newest file of a kind.", "", "kind folder"),
    _t("find_biggest", "Find what takes the most space.", "", "kind folder"), _t("search_files", "Find files by words in the name.", "words"),
    _t("move_files", "Move files of a kind into a folder.", "kind source to"), _t("create_folder", "Make a new folder.", "name"),
    _t("count_files", "Tell what is inside a folder.", "folder"), _t("open_folder", "Open a folder.", "folder"), _t("open_app", "Open an application.", "app"),
    _t("take_screenshot", "Capture the screen."), _t("undo", "Put moved files back."), _t("empty_trash", "Empty the recycle bin."),
]
TOOLS[4]["parameters"]["required"].remove("source")
KIND = [("Images", r"pictures?|photos?|images?|pics?"), ("Videos", r"videos?|movies?|clips?|video files?"), ("Audio", r"songs?|music|music files?|audio|audio files?|tracks?"), ("PDFs", r"pdfs?|pdf files?"),
        ("Word", r"word|word (?:files?|documents?)|docx files?"), ("Excel", r"excel|excel (?:files?|sheets?)|spreadsheets?"), ("Documents", r"documents?|docs?|text documents?"),
        ("Archives", r"zips?|zip files?|archives?|rar files?"), ("Shortcuts", r"(?:app )?shortcuts?"), ("screenshots", r"screen ?shots?|screen captures?")]
PLACES = ("desktop", "downloads", "documents", "pictures", "music", "videos")


class Unclear(Exception):
    """The model's answer does not fit what the user wrote, so nothing is done."""


def _words(text):
    return " ".join(re.findall(r"\w+", text.lower()))


def to_calls(message, answer):
    """The model's calls as calls of tools.py. All or nothing: one doubtful call stops the whole message."""
    said, calls = _words(message), []

    def copied(value):                                   # names and search words must be the user's own
        if not _words(value) or f" {_words(value)} " not in f" {said} ":
            raise Unclear(f"{value!r} was not said")
        return value.strip()

    def place(args, key, default=None):
        value = args.get(key) or default
        if value not in (*PLACES, None) or (args.get(key) and value[:-1] not in said and not (value == "pictures" and "photo" in said)):
            raise Unclear(f"{value!r} is not a place that was named")
        return value

    def kind(args):
        if not args.get("kind"):
            return {}
        text = re.sub(r"^(?:my|the|all) ", "", copied(args["kind"]).lower())
        name = next((k for k, pattern in KIND if re.fullmatch(pattern, text)), None)
        if not name:
            raise Unclear(f"{text!r} is not a kind of file")
        return {"screenshots": True} if name == "screenshots" else {"kind": name}

    for call in answer:
        name, args = call["name"], {k: str(v) for k, v in call["arguments"].items() if v not in ("", None)}
        if name == "tidy_folder":
            new = ("organize_folder", {"folder": place(args, "folder", "desktop")})
        elif name in ("find_latest", "find_biggest"):
            what, where = kind(args), place(args, "folder")
            if name == "find_biggest" and not what:
                new = ("largest_items", {"folder": where or "desktop"})
            else:
                many = args.get("kind", "").lower().endswith("s") or name == "find_biggest"
                new = ("find_files", {**what, **({"folder": where} if where else {}), "order": "newest" if name == "find_latest" else "largest", "limit": 10 if many else 1})
        elif name == "search_files":
            new = ("find_files", {"text": copied(args.get("words", ""))})
        elif name == "move_files":
            what = kind(args)
            if not what:
                raise Unclear("no kind of file to move")
            new = ("move_files", {"source": place(args, "source", "desktop"), "destination": copied(args.get("to", "")), **what})
        elif name == "create_folder":
            new = ("create_folder", {"name": copied(args.get("name", ""))})
        elif name in ("count_files", "open_folder"):
            where = place(args, "folder")
            if not where:
                raise Unclear("no folder")
            new = ("scan_folder", {"folder": where}) if name == "count_files" else ("open_path", {"path": where})
        elif name == "open_app":
            new = ("open_application", {"name": copied(args.get("app", ""))})
        elif name == "empty_trash":
            if not re.search(rf"{BIN}|\bbin\b|\bgarbage\b", message.lower()):
                raise Unclear("the bin was not named")
            new = ("empty_recycle_bin", {})
        elif name in ("take_screenshot", "undo"):
            new = ({"undo": "undo_last"}.get(name, name), {})
        else:
            raise Unclear(f"no tool {name}")
        if new not in calls:
            calls.append(new)
    if len(calls) > 3:
        raise Unclear("too many steps")
    return calls


class Engine:
    """The native library. It holds one model per process, so there is one Engine."""
    lock, ready = threading.Lock(), None

    def __init__(self):
        lib = self.lib = ctypes.CDLL(str(HOME / "libcactus.dll"))
        text, number = ctypes.c_char_p, ctypes.c_int
        for name, arguments, result in (("load", [text, ctypes.c_uint64], number), ("init", [text] * 3, number), ("last_error", [], text), ("reset", [], None), ("set_threads", [number], None),
                                        ("complete", [text, ctypes.POINTER(ctypes.c_float), number, number, text, number], number)):
            function = getattr(lib, "cactus_" + name)
            function.argtypes, function.restype = arguments, result
        lib.cactus_set_threads(4)
        weights = (HOME / "knight.cact").read_bytes()
        self.check(lib.cactus_load(weights, len(weights)))
        self.check(lib.cactus_init(b"", json.dumps(TOOLS).encode(), None))
        self.buffer = ctypes.create_string_buffer(65536)

    def check(self, code):
        if code < 0:
            raise OSError(self.lib.cactus_last_error().decode("utf-8", "replace"))

    def calls(self, message):
        self.lib.cactus_reset()                          # every message stands alone
        self.check(self.lib.cactus_complete(message.encode(), None, 0, 200, self.buffer, len(self.buffer)))
        return json.loads(self.buffer.value.decode("utf-8")).get("function_calls") or []

    @classmethod
    def ask(cls, message):
        with cls.lock:
            if cls.ready is None:
                cls.ready = cls()
            return cls.ready.calls(message)


def available():
    return (HOME / "knight.cact").is_file() and (HOME / "libcactus.dll").is_file()


class Needle:
    def __init__(self, voice):
        self.voice, self.built_in = voice, Offline(voice)

    def understand(self, text):
        """[(tool, arguments)], [] if there is nothing to do."""
        text = " ".join(text.split())
        if not re.search(r"[a-zA-Z]", text) or len(text) > 300:
            return []
        try:
            return to_calls(text, Engine.ask(text))
        except (Unclear, KeyError, TypeError, AttributeError, ValueError) as e:
            log.info("needle: %s", e)
            return []

    def ask(self, text, lang, run_tool):
        small_talk = (parse(text) or [("",)])[0][0] == "say"
        if lang != "en" or small_talk:                   # it was trained on English commands only
            return self.built_in.ask(text, lang, run_tool)
        try:
            calls = self.understand(text)
        except OSError as e:                             # the engine is missing, blocked or broken
            log.warning("needle is not usable, using the built-in commands: %s", e)
            return self.built_in.ask(text, lang, run_tool)
        if not calls:
            return Reply(self.voice.say("unknown", lang), understood=False)
        texts, files = [], []
        for name, args in calls:
            result = run_tool(name, args)
            texts.append(result.text)
            files += result.files
            if not result.ok:                            # cancelled or failed: do not go on with the rest
                break
        return Reply("\n".join(t for t in texts if t), files)
