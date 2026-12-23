import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace as NS

import pytest

from knight import tools
from knight.ai import AssistantError
from knight.ai.claude import Claude
from knight.ai.offline import Offline, parse
from knight.ai.openai_compat import OpenAICompatible

F, D = "find_files", "desktop"


@pytest.mark.parametrize("text,tool,args", [
    ("Organize my desktop", "organize_folder", {"folder": D}), ("Find my latest PDF file", F, {"kind": "PDFs", "limit": 1}), ("Open Chrome", "open_application", {"name": "Chrome"}),
    ("Show me all large files on my desktop", F, {"folder": D, "order": "largest", "min_mb": 50}), ("Create a folder called Projects", "create_folder", {"name": "Projects", "folder": D}),
    ("Move all screenshots into a Screenshots folder", "move_files", {"source": D, "destination": "Screenshots", "screenshots": True}),
    ("What files are taking up the most space?", "largest_items", {"folder": D}), ("undo", "undo_last", {}), ("Empty the recycle bin", "empty_recycle_bin", {}),
    ("take a screenshot", "take_screenshot", {}), ("open downloads", "open_path", {"path": "downloads"}), ("open my downloads folder", "open_path", {"path": "downloads"}),
    ("clean up my downloads", "organize_folder", {"folder": "downloads"}), ("find invoice", F, {"text": "invoice"}), ("Move all PDFs to Papers", "move_files", {"source": D, "destination": "Papers", "kind": "PDFs"}),
    ("create a new folder My Work on my desktop", "create_folder", {"name": "My Work", "folder": D}), ("what is on my desktop", "scan_folder", {"folder": D}),
    ("نظم سطح المكتب", "organize_folder", {"folder": D}), ("رتبلي سطح المكتب", "organize_folder", {"folder": D}), ("ابحث عن آخر ملف PDF", F, {"kind": "PDFs", "limit": 1}),
    ("افتح كروم", "open_application", {"name": "كروم"}), ("حل كروم", "open_application", {"name": "كروم"}), ("أنشئ مجلدا باسم مشاريع", "create_folder", {"name": "مشاريع", "folder": D}),
    ("انقل كل لقطات الشاشة إلى مجلد لقطات", "move_files", {"source": D, "destination": "لقطات", "screenshots": True}), ("ما هي الملفات التي تأخذ أكبر مساحة؟", "largest_items", {"folder": D}),
    ("أظهر الملفات الكبيرة في سطح المكتب", F, {"folder": D, "order": "largest", "min_mb": 50}), ("تراجع", "undo_last", {}), ("أفرغ سلة المحذوفات", "empty_recycle_bin", {}),
    ("خذ لقطة شاشة", "take_screenshot", {}), ("افتح التنزيلات", "open_path", {"path": "downloads"}), ("انقل كل الصور الى مجلد صوري", "move_files", {"source": D, "destination": "صوري", "kind": "Images"}),
    ("ابحث عن فاتورة", F, {"text": "فاتوره"}),
])
def test_offline_understands(text, tool, args):
    assert parse(text) == [(tool, args)]
    tools.check(tools.TOOLS[tool][1]["input_schema"], args)


@pytest.mark.parametrize("text", ["", "what is the meaning of life", "delete everything", "احذف كل شيء", "format c:", "move everything", "rm -rf /"])
def test_offline_does_not_guess(text):
    assert parse(text) == []


def test_offline_end_to_end(ctx, desk):
    a = Offline(ctx.voice)
    run = lambda n, x: tools.run(n, x, ctx)
    assert "1" in a.ask("Find my latest PDF file", "en", run).text
    a.ask("Move all screenshots into a Screenshots folder", "en", run)
    assert (desk / "Screenshots" / "Screenshot 2026.png").exists()
    assert a.ask("open my latest pdf", "en", run) and ctx.opened
    assert not a.ask("sing", "en", run).understood


APPS = {"Google Chrome": "c", "Chrome Remote Desktop": "r", "Notepad++": "n", "Visual Studio Code": "v", "Uninstall Foo": "u", "Word": "w", "WordPad": "p", "Foo": "f"}


@pytest.mark.parametrize("name,target", [("Chrome", "c"), ("كروم", "c"), ("notepad", "notepad.exe"), ("vs code", "v"), ("الحاسبة", "calc.exe"), ("word", "w"), ("foo", "f"), ("Chrom", None), ("uninstall", None), ("cmd /c del", None)])
def test_app_names(name, target):
    hit = tools.match_app(name, APPS)
    assert (hit and hit[1]) == target


def block(**k):
    return NS(**k)


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **k):
        self.sent.append(dict(k, messages=list(k["messages"])))
        return self.answers.pop(0)


def test_claude_loop(ctx, desk):
    c = FakeClient(NS(stop_reason="tool_use", content=[block(type="thinking", thinking="", signature="s"), block(type="tool_use", id="1", name="scan_folder", input={"folder": D}),
                                                       block(type="tool_use", id="2", name="format_disk", input={})]),
                   NS(stop_reason="end_turn", content=[block(type="text", text="Aye.")]))
    a = Claude("claude-opus-5-6", None, ctx.voice, c)
    assert a.ask("scan", "en", lambda n, x: tools.run(n, x, ctx)).text == "Aye."
    results = c.sent[1]["messages"][2]["content"]
    assert [r["tool_use_id"] for r in results] == ["1", "2"] and [r["is_error"] for r in results] == [False, True]
    assert '"Images": 3' in results[0]["content"] and c.sent[1]["messages"][:1] == c.sent[0]["messages"]
    assert len(a.messages) == 4


def test_claude_refusal_runs_nothing(ctx, desk):
    c = FakeClient(NS(stop_reason="refusal", content=[block(type="tool_use", id="1", name="organize_folder", input={"folder": D})]))
    a = Claude("claude-opus-5-6", None, ctx.voice, c)
    with pytest.raises(AssistantError):
        a.ask("x", "en", lambda *a: pytest.fail("must not run"))
    assert a.messages == []


@pytest.fixture
def server():
    """A stand-in chat-completions server on this computer."""
    seen, answers = [], []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            code, body = answers.pop(0)
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield NS(url=f"http://127.0.0.1:{s.server_port}/v1", seen=seen, answers=answers)
    s.shutdown()


def test_openai_loop(ctx, desk, server):
    call = lambda args: {"choices": [{"message": {"content": None, "tool_calls": [{"id": "a", "type": "function", "function": {"name": "find_files", "arguments": args}}]}}]}
    server.answers += [(200, call('{"kind": "PDFs"}')), (200, call("{broken")), (200, {"choices": [{"message": {"content": "Found them."}}]})]
    a = OpenAICompatible(server.url, "m", "k", ctx.voice)
    r = a.ask("find", "en", lambda n, x: tools.run(n, x, ctx))
    assert r.text == "Found them." and len(r.files) == 3 and server.seen[0][0] == "Bearer k"
    assert "not valid JSON" in server.seen[2][1]["messages"][-1]["content"]


def test_openai_errors(ctx, server):
    server.answers += [(401, {}), (429, {}), (500, {}), (200, {"nope": 1})]
    a = OpenAICompatible(server.url, "m", "k", ctx.voice)
    for key in ("bad_key", "limit_err", "provider_err", "provider_err"):
        with pytest.raises(AssistantError) as e:
            a.ask("x", "en", None)
        assert e.value.key == key and len(a.messages) == 1
    with pytest.raises(AssistantError):                         # a key must not travel unencrypted
        OpenAICompatible("http://example.com/v1", "m", "k", ctx.voice).ask("x", "en", None)


def test_settings_and_keys(tmp_path, monkeypatch):
    from knight.settings import DEFAULTS, Settings
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    s = Settings(tmp_path)
    s.update(size=9999, language="xx", position=[5, 6], quick_actions=[{"name": "a"}, {"name": "b", "target": "c"}])
    s.set_api_key("openai", "test-value-123")
    t = Settings(tmp_path)
    assert t["size"] == 160 and t["language"] == "en" and t["position"] == [5, 6] and len(t["quick_actions"]) == 1
    assert t.api_key("openai") == "test-value-123" and all("test-value" not in p.read_text("utf-8") for p in tmp_path.iterdir())
    t.set_api_key("openai", "")
    assert t.api_key("openai") is None
    (tmp_path / "settings.json").write_text("{broken")
    assert Settings(tmp_path).values == DEFAULTS


def test_every_text_has_both_languages(ctx):
    from knight.personality import LINES, TEXT
    assert all(len(v) == 2 and all(v) for v in TEXT.values()) and all(v["en"] and v["ar"] for v in LINES.values())
    import string
    names = lambda s: {f for _, f, _, _ in string.Formatter().parse(s) if f}
    assert [k for k, (e, a) in TEXT.items() if names(e) != names(a)] == []
