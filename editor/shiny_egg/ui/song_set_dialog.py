"""New Set... on Project > Audio's Song Sets tab: a song set's name, its
template (one of :data:`yi_tools.custom_songs.TEMPLATES`) and a song for
each slot that template requires; the other slots take their defaults until
the tab changes them. ``docs/editor/audio.md`` is the design."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.project_sets import song_choices
from shiny_egg.ui.audio_parts import offer_templates
from shiny_egg.ui.messages import note, ok_cancel_box, warn
from yi_tools.custom_songs import (
    TEMPLATES,
    CustomSong,
    CustomSongError,
    SongSet,
)

#: Said while the project has no song to fill a slot with, and while it has
#: only tracks, on a template that takes none.
NO_SONGS = "Add a song first: each slot a template requires plays one."
TRACKS_ONLY = (
    "Add an AddmusicK song first: each slot this template requires plays one, "
    "and it takes no MSU-1 track."
)


class NewSetDialog(QDialog):
    """The new set's fields. ``make`` turns a name, a template and its
    slots into the set, or refuses it by name, which the dialog says and
    stays open; :attr:`group` is the set once accepted."""

    def __init__(
        self,
        songs: Sequence[CustomSong],
        make: Callable[[str, str, Mapping[str, str]], SongSet],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - New Song Set")
        self._make = make
        self._songs = songs
        self.group: SongSet | None = None
        self.name = QLineEdit()
        self.template = QComboBox()
        offer_templates(self.template)
        self.form = QFormLayout()
        self.form.addRow("Name", self.name)
        self.form.addRow("Template", self.template)
        #: A dropdown for each slot the template requires, by key.
        self.slot_combos: dict[str, QComboBox] = {}
        self.template.currentIndexChanged.connect(lambda *_: self._show_slots())
        self.buttons = ok_cancel_box(self, "Add")
        column = QVBoxLayout(self)
        column.addLayout(self.form)
        self.empty = note()
        column.addWidget(self.empty)
        column.addWidget(self.buttons)
        self._show_slots()

    def _show_slots(self) -> None:
        """A row per slot the template chosen requires, each offering the
        songs of the project it takes."""
        template = self.template.currentData()
        offered = [
            one for one in song_choices(template, self._songs) if one.refused is None
        ]
        for combo in self.slot_combos.values():
            self.form.removeRow(combo)
        self.slot_combos = {}
        for slot in TEMPLATES[template].slots:
            if slot.default is not None:
                continue
            combo = QComboBox()
            for one in offered:
                combo.addItem(one.text, one.value)
            self.form.addRow(slot.name, combo)
            self.slot_combos[slot.key] = combo
        ok = bool(offered)
        self.empty.setText(TRACKS_ONLY if self._songs else NO_SONGS)
        self.empty.setVisible(not ok)
        self.buttons.button(self.buttons.StandardButton.Ok).setEnabled(ok)

    def slots(self) -> dict[str, str]:
        """Each required slot's song, by key."""
        return {key: combo.currentData() for key, combo in self.slot_combos.items()}

    def accept(self) -> None:
        """Make the set, or say why it cannot be made and stay open."""
        try:
            self.group = self._make(
                self.name.text(), self.template.currentData(), self.slots()
            )
        except CustomSongError as error:
            warn(self, "The song set was not added.", str(error))
            return
        super().accept()
