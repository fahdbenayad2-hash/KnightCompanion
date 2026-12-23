"""Settings in %APPDATA%\\KnightCompanion\\settings.json. API keys are kept apart, encrypted by Windows."""
import copy
import json
import os
from pathlib import Path

from . import winutil

DEFAULTS = {
    "size": 100,                  # height of the knight in pixels
    "animation_speed": 1.0,
    "movement_frequency": 0.5,    # 0 = rarely, 1 = often
    "autonomous": True,
    "sounds": False,
    "opacity": 1.0,
    "always_on_top": True,
    "language": "en",             # en or ar
    "personality": "noble",       # noble, playful or plain
    "address": "",                # how the knight addresses you; empty = "my lord" / "مولاي"
    "summon_spell": "arise, انهض يا فارس",      # accepted wordings, separated by commas
    "dismiss_spell": "begone, ارجع يا فارس",
    "spell_key": "Ctrl+Alt+K",    # opens the spell window while the listener runs
    "provider": "offline",        # offline, anthropic or openai
    "anthropic_model": "claude-opus-5-6",
    "openai_model": "",
    "openai_url": "https://api.openai.com/v1",
    "position": None,             # [x, y] of the last place, set by the app
    "allowed_folders": [],        # extra folders you let the knight work in
    "quick_actions": [],          # [{"name": "...", "target": "path or https address"}]
}
LIMITS = {"size": (80, 160), "animation_speed": (0.5, 2.0), "movement_frequency": (0.0, 1.0), "opacity": (0.3, 1.0)}
CHOICES = {"language": ("en", "ar"), "personality": ("noble", "playful", "plain"), "provider": ("offline", "anthropic", "openai")}
KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


def data_folder():
    base = os.environ.get("KNIGHT_HOME") or Path(os.environ["APPDATA"]) / "KnightCompanion"
    path = Path(base)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _valid(name, value):
    default = DEFAULTS[name]
    if name == "position":
        ok = isinstance(value, list) and len(value) == 2 and all(isinstance(v, int) for v in value)
        return value if ok else None
    if name in CHOICES:
        return value if value in CHOICES[name] else default
    if name in LIMITS:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return default
        return type(default)(min(max(value, LIMITS[name][0]), LIMITS[name][1]))
    if name == "allowed_folders":
        return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []
    if name == "quick_actions":
        good = lambda a: isinstance(a, dict) and all(isinstance(a.get(k), str) and a[k] for k in ("name", "target"))
        return [a for a in value if good(a)] if isinstance(value, list) else []
    return value if isinstance(value, type(default)) else default


def _write(path, data):
    """Write beside the old file, then swap, so a crash cannot leave half a file."""
    temp = path.with_suffix(".new")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
    os.replace(temp, path)


class Settings:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else data_folder()
        self.path = self.folder / "settings.json"
        self.keys_path = self.folder / "keys.json"
        try:
            saved = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            saved = {}
        saved = saved if isinstance(saved, dict) else {}
        self.values = {k: _valid(k, saved.get(k, copy.deepcopy(d))) for k, d in DEFAULTS.items()}

    def __getitem__(self, name):
        return self.values[name]

    def update(self, **changes):
        for name, value in changes.items():
            self.values[name] = _valid(name, value)
        _write(self.path, self.values)

    # -------------------------------------------------------------- keys
    def _keys(self):
        try:
            return json.loads(self.keys_path.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def api_key(self, provider):
        """Environment variable first, then the encrypted key. None if there is neither."""
        value = os.environ.get(KEY_ENV.get(provider, ""), "")
        if not value and provider in (keys := self._keys()):
            try:
                value = winutil.unprotect(keys[provider])
            except (OSError, ValueError):
                value = ""
        return value or None

    def set_api_key(self, provider, value):
        keys = self._keys()
        keys.pop(provider, None)
        if value.strip():
            keys[provider] = winutil.protect(value.strip())
        _write(self.keys_path, keys)
