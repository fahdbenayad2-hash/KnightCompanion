"""Confirmation, preview, clean-up, search, application and quick-task windows."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QTreeWidget, QTreeWidgetItem

from .organizer import KINDS, size_text
from .theme import Panel, button, label, ltr
from .tools import _plain


class Confirm(Panel):
    """Cancel has the focus, so pressing Enter by accident changes nothing."""

    def __init__(self, voice, question):
        super().__init__(voice.text("app"), 340)
        self.setMaximumWidth(460)
        self.box.addWidget(label(question))
        no = button(voice.text("cancel"), self.reject)
        self.actions(button(voice.text("yes"), self.accept, "main"), no)
        no.setFocus()


class Preview(Panel):
    """Every planned move, grouped by destination. Returns only what stays ticked."""

    def __init__(self, voice, plan, question):
        super().__init__(f"{voice.text('preview')}: {plan.title}", 560)
        self.voice, self.plan = voice, plan
        self.box.addWidget(label(question))
        self.box.addWidget(label(voice.text("preview_note"), "note"))
        self.tree = QTreeWidget(headerHidden=True, columnCount=2, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        self.tree.setAccessibleName(voice.text("preview"))
        groups = {}
        for m in plan.moves:
            folder = m.dst.parent
            if folder not in groups:
                g = groups[folder] = QTreeWidgetItem(self.tree, [folder.name, ""])
                g.setFlags(g.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
                g.setToolTip(0, str(folder))
            text = m.src.name if m.src.name == m.dst.name else f"{m.src.name}  →  {m.dst.name}"
            item = QTreeWidgetItem(groups[folder], [text, ltr(size_text(m.size)) if m.size else ""])
            item.setCheckState(0, Qt.Checked)
            item.setData(0, Qt.UserRole, str(m.src))
            item.setToolTip(0, f"{m.src}\n→ {m.dst}")
        for g in groups.values():
            g.setText(1, str(g.childCount()))
            g.setExpanded(g.childCount() <= 8 or len(groups) == 1)
        self.tree.setColumnWidth(0, 410)
        self.tree.setMinimumHeight(280)
        self.box.addWidget(self.tree, 1)
        self.go, no = button("", self.accept, "main"), button(voice.text("cancel"), self.reject)
        self.actions(self.go, no)
        self.tree.itemChanged.connect(lambda *_: QTimer.singleShot(0, self._count))
        self._count()
        no.setFocus()

    def chosen(self):
        out = set()
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            out |= {Path(g.child(j).data(0, Qt.UserRole)) for j in range(g.childCount()) if g.child(j).checkState(0) == Qt.Checked}
        return out

    def _count(self):
        n = len(self.chosen())
        self.go.setText(self.voice.text("move_n", n=n))
        self.go.setEnabled(n > 0)

    def result_plan(self):
        return self.plan.only(self.chosen())


class Cleanup(Panel):
    """A list to look through. Nothing is ticked at first; ticked items go to the Recycle Bin."""

    def __init__(self, voice, found):
        super().__init__(voice.text("cleanup"), 560)
        self.box.addWidget(label(voice.text("cleanup_note"), "note"))
        self.tree = QTreeWidget(headerHidden=True, columnCount=3, rootIsDecorated=False, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        for item, why, x in found:
            row = QTreeWidgetItem(self.tree, [item.name, ltr(size_text(item.size)) if item.size else "", voice.text("why_" + why, x=x)])
            row.setCheckState(0, Qt.Unchecked)
            row.setData(0, Qt.UserRole, (str(item.path), item.size))
            row.setToolTip(0, str(item.path))
        for i, w in enumerate((250, 80)):
            self.tree.setColumnWidth(i, w)
        self.tree.setMinimumHeight(280)
        self.box.addWidget(self.tree, 1)
        go = button(voice.text("trash_btn"), self.accept, "main")
        go.setEnabled(False)
        self.tree.itemChanged.connect(lambda *_: go.setEnabled(bool(self.chosen())))
        self.actions(go, button(voice.text("close"), self.reject))

    def chosen(self):
        rows = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        return [r.data(0, Qt.UserRole) for r in rows if r.checkState(0) == Qt.Checked]


class Find(Panel):
    def __init__(self, voice, search, open_path, reveal):
        super().__init__(voice.text("find"), 500)
        self.voice, self.search = voice, search
        self.text = QLineEdit(placeholderText=voice.text("search_hint"))
        self.kind, self.place = QComboBox(), QComboBox()
        self.kind.addItem(voice.text("all_kinds"), "")
        for k in KINDS:
            self.kind.addItem(voice.text(k).capitalize(), k)
        self.place.addItem(" + ".join(voice.text(p) for p in ("desktop", "downloads", "documents")), "")
        for p in ("desktop", "downloads", "documents", "pictures", "music", "videos"):
            self.place.addItem(voice.text(p), p)
        self.go = button(voice.text("search"), self._search, "main")
        self.text.returnPressed.connect(self._search)
        row = QHBoxLayout()
        row.addWidget(self.text, 1)
        row.addWidget(self.go)
        self.box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.kind, 1)
        row.addWidget(self.place, 1)
        self.box.addLayout(row)
        self.list, self.note = QListWidget(horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff), label("", "note")
        self.list.setMinimumHeight(240)
        self.box.addWidget(self.list, 1)
        self.box.addWidget(self.note)
        path = lambda: self.list.currentItem() and self.list.currentItem().data(Qt.UserRole)
        self.list.itemActivated.connect(lambda i: open_path(i.data(Qt.UserRole)))
        self.actions(button(voice.text("show"), lambda: path() and reveal(path())), button(voice.text("open"), lambda: path() and open_path(path())))

    def _search(self):
        args = {k: v for k, v in (("text", self.text.text().strip()), ("kind", self.kind.currentData()), ("folder", self.place.currentData())) if v}
        if self.go.isEnabled() and self.search({**args, "limit": 50}, self.show_result):
            self.go.setEnabled(False)
            self.note.setText("...")

    def show_result(self, result):
        self.go.setEnabled(True)
        self.note.setText(result.text.rstrip(":"))
        self.list.clear()
        for path, size in result.files:
            i = QListWidgetItem(f"{path.name}   {ltr(size_text(size))}\n{path.parent}")
            i.setData(Qt.UserRole, str(path))
            self.list.addItem(i)


class Apps(Panel):
    def __init__(self, voice, names, launch):
        super().__init__(voice.text("open_app"), 340)
        self.launch = launch
        self.text = QLineEdit(placeholderText=voice.text("app_hint"))
        self.list = QListWidget(horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        self.list.setMinimumHeight(260)
        self.list.addItems(sorted(names, key=str.lower))
        self.text.textChanged.connect(self._filter)
        self.text.returnPressed.connect(self._go)
        self.list.itemActivated.connect(self._go)
        self.box.addWidget(self.text)
        self.box.addWidget(self.list, 1)
        self.actions(button(voice.text("open"), self._go, "main"))
        self._filter("")

    def _filter(self, text):
        want, first = _plain(text), None
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(want not in _plain(item.text()))
            if first is None and not item.isHidden():
                first = i
        self.list.setCurrentRow(-1 if first is None else first)

    def _go(self, *_):
        item = self.list.currentItem()
        name = item.text() if item and not item.isHidden() else self.text.text().strip()
        if name:
            self.close()
            self.launch(name)


class Quick(Panel):
    ITEMS = (("notepad", "\ue70b"), ("calculator", "\ue8ef"), ("explorer", "\uec50"), ("browser", "\ue774"), ("new_folder", "\ue8f4"), ("screenshot", "\ue722"),
             ("downloads", "\ue896"), ("recent", "\ue81c"), ("find", "\ue721"), ("empty_bin", "\ue74d"), ("undo", "\ue7a7"))

    def __init__(self, voice, settings, act, run_custom):
        super().__init__(voice.text("quick"), 420)
        self.voice, self.settings, self.run_custom = voice, settings, run_custom
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, (key, glyph) in enumerate(self.ITEMS):
            b = button("", lambda k=key: (self.close(), act(k)))
            row = QHBoxLayout(b)
            row.setContentsMargins(11, 0, 8, 0)
            for w in (label(glyph, "icon", False), label(voice.text(key), wrap=False)):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
                row.addWidget(w)
            row.addStretch(1)
            b.setMinimumSize(184, 38)
            b.setAccessibleName(voice.text(key))
            grid.addWidget(b, i // 2, i % 2)
        self.box.addLayout(grid)
        self.list = QListWidget()
        self.list.setMaximumHeight(110)
        self.list.itemActivated.connect(lambda i: self._run(i.data(Qt.UserRole)))
        self.box.addWidget(self.list)
        self.actions(button(voice.text("remove_action"), self._remove), button(voice.text("add_action"), self._add))
        self._fill()

    def _fill(self):
        self.list.clear()
        for a in self.settings["quick_actions"]:
            i = QListWidgetItem(a["name"])
            i.setData(Qt.UserRole, a)
            i.setToolTip(a["target"])
            self.list.addItem(i)
        self.list.setVisible(bool(self.settings["quick_actions"]))
        self.adjustSize()

    def _run(self, action):
        self.close()
        self.run_custom(action)

    def _add(self):
        d = AddAction(self.voice)
        if d.exec():
            self.settings.update(quick_actions=[*self.settings["quick_actions"], {"name": d.name.text().strip(), "target": d.target.text().strip()}])
            self._fill()

    def _remove(self):
        row = self.list.currentRow()
        if row >= 0:
            self.settings.update(quick_actions=[a for i, a in enumerate(self.settings["quick_actions"]) if i != row])
            self._fill()


class AddAction(Panel):
    def __init__(self, voice):
        super().__init__(voice.text("add_action"), 400)
        self.name, self.target, self.note = QLineEdit(maxLength=60), QLineEdit(), label("", "note")
        self.box.addWidget(label(voice.text("action_name")))
        self.box.addWidget(self.name)
        self.box.addWidget(label(voice.text("action_target")))
        row = QHBoxLayout()
        row.addWidget(self.target, 1)
        row.addWidget(button(voice.text("browse"), self._browse))
        self.box.addLayout(row)
        self.save = button(voice.text("save"), self.accept, "main")
        self.actions(self.save, button(voice.text("cancel"), self.reject))
        for field in (self.name, self.target):
            field.textChanged.connect(self._check)
        self._check()

    def _browse(self):
        path = QFileDialog.getOpenFileName(self)[0]
        if path:
            self.target.setText(str(Path(path)))
            if not self.name.text():
                self.name.setText(Path(path).stem)

    def _check(self):
        self.save.setEnabled(bool(self.name.text().strip()) and valid_target(self.target.text().strip()))


def valid_target(text):
    """What a custom action may open: an existing local file or folder, or an https page."""
    if text.lower().startswith("https://"):
        return len(text) > 10 and " " not in text
    return Path(text).is_absolute() and not text.startswith(("\\\\", "//")) and Path(text).exists()


def ask_name(voice):
    d = QInputDialog(None, Qt.WindowStaysOnTopHint)
    d.setStyleSheet("QInputDialog { background: #1c2333; }")
    d.setWindowTitle(voice.text("new_folder"))
    d.setLabelText(voice.text("folder_name"))
    d.setOkButtonText(voice.text("save"))
    d.setCancelButtonText(voice.text("cancel"))
    return d.textValue().strip() if d.exec() else ""
