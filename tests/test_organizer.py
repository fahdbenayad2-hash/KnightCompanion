import os
import subprocess

import pytest

from knight import organizer as org
from knight import tools


def tree(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_scan_classifies(ctx, desk):
    s = org.summary(org.scan(desk, ctx.guard))
    assert s == {"Images": 3, "Videos": 1, "Audio": 1, "Word": 1, "Excel": 1, "PDFs": 2, "Archives": 1, "Shortcuts": 1, "Unknown": 1, "Folders": 1}


def test_plan_changes_nothing_then_moves_then_undoes(ctx, desk):
    before = tree(desk)
    plan = org.plan_organize(desk, ctx.guard)
    assert tree(desk) == before and not (desk / "Images").exists()
    out = org.execute(plan, ctx.guard, ctx.journal)
    assert out.done == 12 and not out.problems
    assert (desk / "Documents" / "sheet.xlsx").exists() and (desk / "Other" / "thing.xyz").exists() and (desk / "Projects" / "deep.pdf").exists()
    assert not org.plan_organize(desk, ctx.guard).moves
    back = org.undo(ctx.journal.last_undoable(), ctx.guard, ctx.journal)
    assert back.done == 12 and tree(desk) == before and not (desk / "Images").exists()
    assert ctx.journal.last_undoable() is None


def test_never_overwrites(ctx, desk):
    (desk / "Images").mkdir()
    (desk / "Images" / "a.png").write_text("precious")
    org.execute(org.plan_organize(desk, ctx.guard), ctx.guard, ctx.journal)
    assert (desk / "Images" / "a.png").read_text() == "precious" and (desk / "Images" / "a (2).png").read_bytes() == b"a.png"
    (desk / "a.png").write_text("newer")                       # the old place is taken again
    org.undo(ctx.journal.last_undoable(), ctx.guard, ctx.journal)
    assert (desk / "a.png").read_text() == "newer" and (desk / "a (2).png").read_bytes() == b"a.png"
    assert (desk / "Images" / "a.png").read_text() == "precious"


def test_name_taken_between_preview_and_move(ctx, desk):
    plan = org.plan_organize(desk, ctx.guard)
    (desk / "PDFs").mkdir()
    (desk / "PDFs" / "paper.pdf").write_text("late")
    org.execute(plan, ctx.guard, ctx.journal)
    assert (desk / "PDFs" / "paper.pdf").read_text() == "late" and (desk / "PDFs" / "paper (2).pdf").exists()


def test_changed_and_missing_files_are_skipped(ctx, desk):
    plan = org.plan_organize(desk, ctx.guard)
    (desk / "a.png").write_text("edited since the preview")
    os.remove(desk / "clip.mp4")
    out = org.execute(plan, ctx.guard, ctx.journal)
    assert {n for n, _ in out.problems} == {"a.png", "clip.mp4"} and out.done == 10 and (desk / "a.png").exists()


def test_locked_file_is_reported(ctx, desk):
    with open(desk / "cv.docx", "rb"):
        out = org.execute(org.plan_organize(desk, ctx.guard), ctx.guard, ctx.journal)
    assert [n for n, _ in out.problems] == ["cv.docx"] and (desk / "cv.docx").exists()


def test_crash_in_the_middle_can_be_undone(ctx, desk):
    before = tree(desk)

    def crash(done, total, name):
        if done == 5:
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        org.execute(org.plan_organize(desk, ctx.guard), ctx.guard, ctx.journal, crash)
    tx = ctx.journal.interrupted()[0]
    with open(tx["path"], "a") as f:
        f.write('{"n": 99, "do": "mo')                          # torn line
    assert org.undo(ctx.journal.last_undoable(), ctx.guard, ctx.journal).done == 5
    assert tree(desk) == before and not ctx.journal.interrupted()


def test_undo_keeps_folders_with_new_content(ctx, desk):
    org.execute(org.plan_organize(desk, ctx.guard), ctx.guard, ctx.journal)
    (desk / "Images" / "new.png").write_text("mine")
    org.undo(ctx.journal.last_undoable(), ctx.guard, ctx.journal)
    assert (desk / "Images" / "new.png").read_text() == "mine"


@pytest.mark.parametrize("path", [r"C:\Windows\System32", r"C:\Program Files", r"C:\ProgramData", "C:\\", r"\\server\share", r"\\?\C:\Windows", "relative", "",
                                  r"C:\Users", os.path.expanduser("~"), os.path.expandvars(r"%APPDATA%"), os.path.expanduser(r"~\.ssh"), r"F:\$RECYCLE.BIN"])
def test_protected_paths(path):
    with pytest.raises(org.Refused) as e:
        org.Guard([]).read(path)
    assert not isinstance(e.value, org.NeedsPermission)


def test_escape_with_dots_and_links(ctx, desk, tmp_path):
    outside = tmp_path / "Private"
    outside.mkdir()
    with pytest.raises(org.NeedsPermission):
        ctx.guard.read(desk / ".." / "Private")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(desk / "link"), str(outside)], check=True, capture_output=True)
    with pytest.raises(org.NeedsPermission):
        ctx.guard.read(desk / "link")
    assert "link" not in [i.name for i in org.scan(desk, ctx.guard)]
    for bad in (desk, desk / "..", desk / "x:stream"):
        with pytest.raises(org.Refused):
            ctx.guard.write(bad)


@pytest.mark.parametrize("name", ["..", "a/b", "a\\b", "C:", "con", "NUL.txt", "", "  ", "x" * 200, "a\nb"])
def test_bad_folder_names(name):
    with pytest.raises(org.Refused):
        org.clean_name(name)


def test_hidden_and_half_written_files_are_left_alone(ctx, desk):
    (desk / "movie.mp4.crdownload").write_text("x")
    (desk / "desktop.ini").write_text("x")
    subprocess.run(["attrib", "+h", "+s", str(desk / "desktop.ini")], check=True)
    names = {m.src.name for m in org.plan_organize(desk, ctx.guard).moves}
    assert not names & {"movie.mp4.crdownload", "desktop.ini"}


def test_review_only_lists(ctx, desk):
    (desk / "copy.png").write_bytes(b"a.png")
    (desk / "Empty").mkdir()
    os.utime(desk / "paper.pdf", (1e9, 1e9))
    before = tree(desk)
    why = {i.name: w for i, w, _ in org.review(desk, ctx.guard)}
    assert why["Empty"] == "empty" and why["paper.pdf"] == "old" and "duplicate" in why.values() and tree(desk) == before


def test_tools_need_approval(ctx, desk):
    before = tree(desk)
    ctx.approve = lambda plan: None
    r = tools.run("organize_folder", {"folder": "desktop"}, ctx)
    assert r.data["moved"] == 0 and tree(desk) == before and len(ctx.asked) == 1
    ctx.approve = lambda plan: plan.only({desk / "a.png"})
    assert tools.run("organize_folder", {"folder": "desktop"}, ctx).data["moved"] == 1
    ctx.answer = False
    tools.run("undo_last", {}, ctx)
    assert (desk / "Images" / "a.png").exists()


@pytest.mark.parametrize("name,args", [("run_shell", {"cmd": "del *"}), ("scan_folder", {}), ("scan_folder", {"folder": 3}), ("scan_folder", {"folder": "desktop", "x": 1}),
                                       ("find_files", {"kind": "Secrets"}), ("find_files", {"limit": 9999}), ("find_files", {"limit": True}), ("create_folder", {"name": "../x"}),
                                       ("move_files", {"source": "desktop", "destination": "X"}), ("scan_folder", "desktop"), ("open_path", {"path": r"C:\Windows\System32\cmd.exe"})])
def test_bad_calls_are_refused(ctx, desk, name, args):
    before = tree(desk)
    r = tools.run(name, args, ctx)
    assert not r.ok and "error" in r.data and not ctx.opened and tree(desk) == before


def test_other_folders_need_permission_once(ctx, desk, tmp_path):
    other = tmp_path / "Work"
    other.mkdir()
    ctx.answer = False
    assert not tools.run("scan_folder", {"folder": str(other)}, ctx).ok
    ctx.answer = True
    assert tools.run("scan_folder", {"folder": str(other)}, ctx).ok and tools.run("scan_folder", {"folder": str(other)}, ctx).ok
    assert len(ctx.asked) == 2 and str(other) in ctx.settings["allowed_folders"]


def test_programs_need_confirmation(ctx, desk):
    (desk / "setup.exe").write_text("x")
    ctx.answer = False
    assert not tools.run("open_path", {"path": str(desk / "setup.exe")}, ctx).ok and not ctx.opened
    assert tools.run("open_path", {"path": str(desk / "paper.pdf")}, ctx).ok and len(ctx.opened) == 1


def test_find_and_usage(ctx, desk):
    os.utime(desk / "تقرير.pdf", (2e9, 2e9))
    r = tools.run("find_files", {"kind": "PDFs", "limit": 1}, ctx)
    assert r.files[0][0].name == "تقرير.pdf"
    (desk / "Projects" / "big.bin").write_bytes(b"0" * 5000)
    assert tools.run("largest_items", {"folder": "desktop"}, ctx).files[0][0].name == "Projects"
    assert tools.run("find_files", {"text": "deep"}, ctx).files


def test_empty_bin_asks(ctx, monkeypatch):
    emptied = []
    monkeypatch.setattr(tools.winutil, "recycle_bin", lambda: (3, 1000))
    monkeypatch.setattr(tools.winutil, "empty_recycle_bin", lambda: emptied.append(1))
    ctx.answer = False
    tools.run("empty_recycle_bin", {}, ctx)
    assert ctx.asked and not emptied
    ctx.answer = True
    tools.run("empty_recycle_bin", {}, ctx)
    assert emptied
