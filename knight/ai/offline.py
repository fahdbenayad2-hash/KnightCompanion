"""Understands common commands in English and Arabic without any AI service."""
import re

from ..tools import _plain
from .base import Reply

KIND = [("PDFs", r"pdfs?|بي دي اف"), ("Images", r"images?|photos?|pictures?|pics|الصور|صور[هه]?|صوره"), ("Videos", r"videos?|movies?|(?:ال)?فيديو\w*"),
        ("Audio", r"audio|music|songs?|(?:ال)?صوتيات|موسيقي|(?:ال)?اغاني"), ("Word", r"word|docx?|(?:ال)?وورد"), ("Excel", r"excel|spreadsheets?|xlsx?|(?:ال)?اكسل"),
        ("Archives", r"archives?|zips?|rar|(?:ال)?مضغوط\w*"), ("Shortcuts", r"shortcuts?|(?:ال)?اختصارات"), ("Documents", r"documents?|docs|(?:ال)?مستندات|(?:ال)?وثائق")]
PLACE = [("desktop", r"desktop|سطح المكتب|البيرو|bureau"), ("downloads", r"downloads?(?: folder)?|(?:ال)?تنزيلات|(?:ال)?تحميلات"),
         ("documents", r"(?:my )?documents folder|(?:my )?documents$|مجلد المستندات|المستندات$"), ("pictures", r"pictures folder|(?:my )?pictures$|مجلد الصور"),
         ("music", r"music folder|مجلد الموسيقي"), ("videos", r"videos folder|مجلد الفيديو")]
SHOTS = r"screen ?shots?|screen captures?|لقطات(?: الشاشه)?|لقطه شاشه|سكرين ?شوت\w*"
UNDO = r"\bundo\b|\brevert\b|put (?:it|them|everything) back|تراجع|(?:ا)?رجع (?:كل|الملفات|كلش)"
BIN = r"recycle bin|\btrash\b|سله (?:ال)?(?:محذوفات|مهملات)|corbeille"
CREATE = r"\b(?:create|make|new|add)\b|انشي|انشيء|انشئ|اصنع|اعمل|دير(?:لي)?|اضف"
FOLDER = r"\b(?:folder|directory)\b|مجلد|دوسي|ملف جديد"
MOVE = r"\b(?:move|put)\b|انقل|حط|ضع"
SPACE = r"most space|taking (?:up )?(?:the )?(?:most )?space|\b(?:biggest|largest)\b|اكبر|مساحه|اكثر حجما"
LARGE = r"\b(?:large|big|huge|heavy)\b|كبير\w*|ثقيل\w*"
ORGANIZE = r"\borgani[sz]e\b|\btidy\b|\bclean up\b|\bsort\b|\barrange\b|نظم\w*|رتب\w*|تنظيم|ترتيب"
FIND = r"\b(?:find|search|show|list|where|locate|latest|newest|last|recent)\b|ابحث|جد\b|وين|اين|اعثر|لقالي|اظهر|اعرض|ورين?ي|اخر|احدث"
OPEN = r"^(?:please )?(?:open|launch|start|run)\b|^(?:من فضلك )?(?:افتح|حل|شغل)(?:لي)?\b"
SCAN = r"\b(?:scan|what is on|whats on|what s on|how many)\b|افحص|كم ملف|واش كاين|ماذا يوجد"
HELLO = r"^(?:hi|hello|hey|salam|salut)\b|^(?:مرحبا|سلام|السلام|اهلا|صباح|مساء)"
NOISE = (r"\b(?:find|search|for|show|me|my|all|the|a|an|file|files|latest|newest|last|recent|where|is|are|locate|list|please|on|in|named|called|with|name|large|big|huge|from|any|folder)\b"
         r"|ابحث|عن|لي|كل|جميع|الملفات|ملفات|ملف|الملف|اخر|احدث|اين|وين|اعثر|علي|لقالي|اظهر|اعرض|ورين?ي|في|من|اسمه|اسمها|باسم|الكبيره|كبيره|جد\b")
LATEST = r"\b(?:latest|newest|last|recent)\b|اخر|احدث"


def _first(table, text):
    return next((name for name, pattern in table if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", text)), "")


def parse(message):
    """[(tool, arguments)] for a message; [] if it is not understood. ("say", key) is a plain answer."""
    text = re.sub(r"\s+", " ", _plain(message))
    has = lambda pattern: re.search(pattern, text)
    kind, place, shots = _first(KIND, text), _first(PLACE, text), bool(has(SHOTS))
    if has(UNDO):
        return [("undo_last", {})]
    if has(BIN) and has(r"\b(?:empty|clear)\b|فرغ|افرغ|نظف|vide"):
        return [("empty_recycle_bin", {})]
    if has(MOVE):
        where = re.search(r"(?:\binto\b|\bto\b|\bin\b|\bإلى\b|\bالى\b|\bفي\b|\bداخل\b)\s+(?:a |an |the |my )?(?:new )?(?:folder |مجلد )?(?:called |named |اسمه |باسم )?[\"'«“]?(.+?)[\"'»”]?(?:\s+folder)?\s*[.!؟?]*$", message.strip(), re.I)
        if where and (kind or shots):
            name = where[1].strip()
            args = {"source": place if place and place != _first(PLACE, _plain(name)) else "desktop", "destination": _first(PLACE, _plain(name)) or name}
            args.update({"screenshots": True} if shots else {"kind": kind})
            return [("move_files", args)]
        return []
    if has(CREATE) and has(FOLDER):
        name = re.search(r"(?:called|named|name|اسمه|اسمو|باسم|سميه|بعنوان)\s+[\"'«“]?(.+?)[\"'»”]?\s*(?:on (?:my |the )?desktop|على سطح المكتب|في سطح المكتب)?\s*[.!؟?]*$", message.strip(), re.I) \
            or re.search(r"(?:folder|مجلدا?|دوسي)\s+[\"'«“]?(?!on\b|in\b|في\b|على\b)(\S.*?)[\"'»”]?\s*(?:on (?:my |the )?desktop|على سطح المكتب|في سطح المكتب)?\s*[.!؟?]*$", message.strip(), re.I)
        return [("create_folder", {"name": name[1], "folder": place or "desktop"})] if name else []
    if shots and has(r"\b(?:take|make|capture)\b|خذ|التقط|صور\b|دير"):
        return [("take_screenshot", {})]
    if has(OPEN):
        if has(LATEST) and (kind or shots):
            return [("find_files", {"limit": 1, **({"kind": kind} if kind else {"screenshots": True})}), ("open_path", {})]
        name = re.sub(r"(?i)^\s*(?:please\s+)?(?:open|launch|start|run|من فضلك|افتح|حل|شغل)(?:لي)?\s+(?:the |my |up )?(?:app(?:lication)? |program |تطبيق |برنامج )?", "", message).strip(" .!?؟\"'")
        plain = _plain(name)
        spot = _first(PLACE, plain)
        if spot and len(plain.split()) <= 3:
            return [("open_path", {"path": spot})]
        return [("open_application", {"name": name})] if name else []
    if has(SPACE) and not kind:
        return [("largest_items", {"folder": place or "desktop"})]
    if has(ORGANIZE):
        return [("organize_folder", {"folder": place or "desktop"})]
    if has(SCAN):
        return [("scan_folder", {"folder": place or "desktop"})]
    if has(FIND):
        args = {}
        if kind:
            args["kind"] = kind
        if shots:
            args["screenshots"] = True
            args.pop("kind", None)
        if place:
            args["folder"] = place
        if has(LARGE) or has(SPACE):
            args.update(order="largest", **({"min_mb": 50} if has(LARGE) else {}))
        if has(LATEST):
            args["limit"] = 1 if re.search(r"\b(?:file|pdf|image|photo|video|screenshot|document)\b|ملف|صوره|لقطه", text) and not re.search(r"files\b|ملفات", text) else 10
        rest = text
        for _, pattern in KIND + PLACE:
            rest = re.sub(rf"(?<!\w)(?:{pattern})(?!\w)", " ", rest)
        rest = " ".join(re.sub(NOISE, " ", re.sub(SHOTS, " ", rest)).split())
        if rest:
            args["text"] = rest
        return [("find_files", args)] if args else []
    if has(HELLO):
        return [("say", "hello")]
    if has(r"\bthanks?\b|شكرا|صحيت|بارك الله|يعطيك"):
        return [("say", "poke")]
    return []


class Offline:
    def __init__(self, voice):
        self.voice = voice

    def ask(self, text, lang, run_tool):
        calls = parse(text)
        if not calls:
            return Reply(self.voice.say("unknown", lang), understood=False)
        if calls[0][0] == "say":
            return Reply(self.voice.say(calls[0][1], lang))
        result = None
        for name, args in calls:
            if name == "open_path" and not args:            # "open my latest PDF": open what was just found
                if not result.files:
                    break
                args = {"path": str(result.files[0][0])}
            result = run_tool(name, args)
        return Reply(result.text, result.files)
