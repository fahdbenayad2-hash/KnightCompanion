import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from knight import organizer, personality, settings, tools


class Ctx(tools.Context):
    """Tools on a throwaway folder tree. answer/approve play the user; nothing real is launched."""
    answer, approve = True, staticmethod(lambda plan: plan)

    def __init__(self, base):
        s = settings.Settings(base / "data")
        folders = {n: base / n.capitalize() for n in tools.PLACES}
        for f in folders.values():
            f.mkdir(parents=True)
        super().__init__(s, personality.Voice(s), folders, protected=organizer.protected_folders())
        self.asked, self.opened = [], []

    def ask(self, question):
        self.asked.append(question)
        return self.answer

    def confirm_plan(self, plan):
        self.asked.append(plan)
        return self.approve(plan)

    def launch(self, target):
        self.opened.append(target)


@pytest.fixture
def ctx(tmp_path):
    (tmp_path / "data").mkdir()
    return Ctx(tmp_path)


@pytest.fixture
def desk(ctx):
    d = ctx.folders["desktop"]
    for name in ("a.png", "b.JPG", "Screenshot 2026.png", "clip.mp4", "song.mp3", "cv.docx", "sheet.xlsx", "paper.pdf", "old.zip", "app.lnk", "thing.xyz", "تقرير.pdf"):
        (d / name).write_bytes(name.encode())
    (d / "Projects").mkdir()
    (d / "Projects" / "deep.pdf").write_bytes(b"deep")
    return d
