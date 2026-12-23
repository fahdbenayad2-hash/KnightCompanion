"""The shortcut listener: key names, start and stop, and that it stays free of Qt."""
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest

from knight import listen
from knight.settings import DEFAULTS

ROOT = Path(__file__).resolve().parent.parent
FREE = "Ctrl+Alt+Shift+F22"                                   # nothing uses this key


@pytest.mark.parametrize("text, made", [
    ("Ctrl+Alt+K", (3, 0x4B)), (" alt + CTRL + k ", (3, 0x4B)), ("Win+F1", (8, 0x70)), ("Ctrl+Shift+7", (6, 0x37)), ("Ctrl+F24", (2, 0x87)),
    ("K", None), ("Shift+K", None), ("Ctrl+", None), ("Ctrl+F25", None), ("Ctrl+F", (2, 0x46)), ("Ctrl+ك", None), ("Hyper+K", None), ("", None)])
def test_key_names(text, made):
    assert listen.parse(text) == made


def test_default_key_is_valid():
    assert listen.parse(DEFAULTS["spell_key"])


def test_stop_second_listener_and_taken_key():
    name, other, result = f"Local\\t{uuid.uuid4()}", f"Local\\t{uuid.uuid4()}", []
    first = threading.Thread(target=lambda: result.append(listen.listen(lambda: None, name, FREE)), daemon=True)
    first.start()
    time.sleep(.3)
    assert first.is_alive()
    assert listen.listen(lambda: None, name, FREE) == 0       # already running: ends at once
    assert listen.listen(lambda: None, other, FREE) == 1      # the key belongs to the first
    listen.stop_listening(name)
    first.join(3)
    assert result == [0]
    assert listen.stop_listening(name) == 0                   # nothing to stop is fine


def test_listener_loads_no_qt():
    code = "import sys; import knight.listen; print(any(m.startswith('PySide6') for m in sys.modules))"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True).stdout.strip() == "False"
