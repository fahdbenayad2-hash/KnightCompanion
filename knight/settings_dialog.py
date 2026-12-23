"""Settings window. Looks change at once while sliding; Cancel puts them back."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QScrollArea, QSlider, QWidget

from . import winutil
from .settings import DEFAULTS, KEY_ENV
from .theme import Panel, button, label

SLIDERS = (("size", "size", 1), ("speed", "animation_speed", 100), ("frequency", "movement_frequency", 100), ("opacity", "opacity", 100))
CHECKS = (("auto", "autonomous"), ("sounds", "sounds"), ("top", "always_on_top"))


class SettingsDialog(Panel):
    def __init__(self, voice, settings, preview, reset_position):
        super().__init__(voice.text("settings"), 460)
        from .settings import CHOICES, LIMITS
        self.voice, self.settings, self.t = voice, settings, voice.text
        inner = QWidget()
        form = QFormLayout(inner)
        form.setContentsMargins(0, 0, 10, 0)
        form.setVerticalSpacing(11)
        form.setHorizontalSpacing(18)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.sliders, self.checks = {}, {}
        for text, name, scale in SLIDERS:
            s = self.sliders[name] = QSlider(Qt.Horizontal)
            s.setRange(round(LIMITS[name][0] * scale), round(LIMITS[name][1] * scale))
            s.setValue(round(settings[name] * scale))
            s.valueChanged.connect(lambda _: preview(self.looks()))
            form.addRow(self.t(text), s)
        for text, name in CHECKS:
            c = self.checks[name] = QCheckBox(self.t(text))
            c.setChecked(settings[name])
            form.addRow("", c)
        self.startup = QCheckBox(self.t("startup"))
        self.startup.setChecked(winutil.starts_with_windows())
        form.addRow("", self.startup)
        self.language = self._combo(form, "language", (("en", "English"), ("ar", "العربية")))
        self.personality = self._combo(form, "personality", [(p, self.t(p)) for p in CHOICES["personality"]])
        self.address = QLineEdit(settings["address"], placeholderText="my lord / مولاي", maxLength=40)
        form.addRow(self.t("address"), self.address)
        self.spells = {}
        for name in ("summon_spell", "dismiss_spell"):
            self.spells[name] = QLineEdit(settings[name], placeholderText=DEFAULTS[name], maxLength=120)
            form.addRow(self.t(name), self.spells[name])
        self.provider = self._combo(form, "provider", [(p, self.t(p)) for p in CHOICES["provider"]])
        self.model, self.url = QLineEdit(), QLineEdit(settings["openai_url"])
        self.key = QLineEdit(echoMode=QLineEdit.Password)
        self.key_note = label("", "note")
        self.forget = button(self.t("forget"), self._forget)
        note_row = QHBoxLayout()
        note_row.addWidget(self.key_note, 1)
        note_row.addWidget(self.forget)
        self.privacy = label(self.t("privacy"), "note")
        self.privacy.setMinimumHeight(self.privacy.fontMetrics().lineSpacing() * 4)
        form.addRow(self.t("model"), self.model)
        form.addRow(self.t("url"), self.url)
        form.addRow(self.t("key"), self.key)
        form.addRow("", note_row)
        form.addRow("", self.privacy)
        self.form, self.note_row, self.forgotten, self.keys = form, note_row, set(), {}
        self.models = {p: settings[f"{p}_model"] for p in ("anthropic", "openai")}
        self.shown = None
        self.provider.currentIndexChanged.connect(self._provider)
        self._provider()
        area = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        area.setWidget(inner)
        area.setMinimumHeight(430)
        self.box.addWidget(area, 1)
        row = QHBoxLayout()
        row.addWidget(button(self.t("reset"), reset_position))
        row.addStretch(1)
        row.addWidget(button(self.t("save"), self.accept, "main"))
        row.addWidget(button(self.t("cancel"), self.reject))
        self.box.addLayout(row)

    def _combo(self, form, name, items):
        c = QComboBox()
        for value, text in items:
            c.addItem(text, value)
        c.setCurrentIndex(c.findData(self.settings[name]))
        c.wheelEvent = lambda e: e.ignore()               # scrolling the window must not change a choice
        form.addRow(self.t(name), c)
        return c

    def _keep(self):
        if self.shown:
            self.models[self.shown] = self.model.text().strip()
            self.keys[self.shown] = self.key.text().strip()

    def _provider(self):
        import os
        self._keep()
        p = self.provider.currentData()
        online = p != "offline"
        self.shown = p if online else None
        for w in (self.model, self.key, self.note_row, self.privacy):
            self.form.setRowVisible(w, online)
        self.form.setRowVisible(self.url, p == "openai")
        if online:
            self.model.setText(self.models[p])
            self.key.setText(self.keys.get(p, ""))
            env, saved = KEY_ENV[p], p in self.settings._keys() and p not in self.forgotten
            self.key_note.setText(self.t("key_env", name=env) if os.environ.get(env) else self.t("key_saved" if saved else "key_none"))
            self.forget.setVisible(saved)

    def _forget(self):
        self.forgotten.add(self.shown)
        self._provider()

    def looks(self):
        return {n: self.sliders[n].value() if scale == 1 else self.sliders[n].value() / scale for _, n, scale in SLIDERS}

    def save(self):
        """Store everything. Returns an error text, or an empty one."""
        self._keep()
        self.settings.update(**self.looks(), **{n: c.isChecked() for n, c in self.checks.items()}, **{n: w.text().strip() for n, w in self.spells.items()}, language=self.language.currentData(),
                             personality=self.personality.currentData(), address=self.address.text().strip(), provider=self.provider.currentData(),
                             anthropic_model=self.models["anthropic"] or "claude-opus-5-6", openai_model=self.models["openai"], openai_url=self.url.text().strip())
        try:
            for p in self.forgotten:
                self.settings.set_api_key(p, "")
            for p, value in self.keys.items():
                if value:
                    self.settings.set_api_key(p, value)
            if self.startup.isChecked() != winutil.starts_with_windows():
                winutil.set_start_with_windows(self.startup.isChecked())
        except OSError as e:
            return e.strerror or str(e)
        return ""
