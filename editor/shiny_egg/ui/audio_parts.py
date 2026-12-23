"""What Project > Audio's tabs share: the words a song's compile and a song
set's build are said in, the fields of a track (:class:`TrackFields`) and
of a song set as a whole (:class:`FitFields`), a tab's list-and-detail page,
and the window's drawings of a sample, of a sound set's audio memory
(:class:`RoomBar`) and of a song set's in its template's
(:class:`RoomStrip`). ``docs/editor/audio.md`` is the design."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPaintEvent, QPalette, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QSplitter,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import audio
from shiny_egg.project_audio import (
    TRACK_TYPE,
    Reading,
    SongTrial,
    Trial,
    Unmeasured,
)
from shiny_egg.ui.scale_bar import ScaleBar
from shiny_egg.ui.settings import load_str_setting
from shiny_egg.ui.theme import error_color, follow_theme, paint_error
from yi_tools.audio import ARAM_SIZE, echo_buffer
from yi_tools.audio_layout import SAMPLE, SONG, Fit
from yi_tools.custom_songs import (
    ADDED_SETTINGS,
    AS_WRITTEN,
    ECHO_DELAYS,
    NO_ECHO,
    SPARE_SETTINGS,
    STOCK_SETTINGS,
    TEMPLATES,
    VOLUMES,
    spelled,
)
from yi_tools.features import CUSTOM_AUDIO, MSU1_MUSIC
from yi_tools.msu_music import RATE

#: What Play is, on an AddmusicK song that can be heard on the Imported Songs
#: tab.
HEARD_ALONE = (
    "Play is the song alone; a slot's Play in the Song Sets tab is how it "
    "sounds in the game."
)
#: On a song set's Lock pause menu items.
DENY_ITEMS_TIP = (
    f"When this song set plays for music ID {spelled(SPARE_SETTINGS[0])}, "
    f"{spelled(SPARE_SETTINGS[1])} or {spelled(ADDED_SETTINGS[0])}-"
    f"{spelled(ADDED_SETTINGS[-1])}, the items in the pause menu cannot be used in "
    "that level. For any other music ID, the game's own rule for that ID applies."
)
#: Echo choices: as written, none, or a cap on the delay.
ECHO_CHOICES = (AS_WRITTEN, NO_ECHO, *ECHO_DELAYS)
_ECHO_START, _ECHO_END = echo_buffer(1, 0xFF)
#: On a slot's Echo.
ECHO_TIP = (
    "Lower the echo to free audio memory: each step of delay takes "
    f"{_ECHO_END - _ECHO_START:,} bytes."
)
LOOP_TIP = f"Where the track repeats from, in samples ({RATE:,} a second)."
VOLUME_TIP = f"From {VOLUMES[0]} (silent) to {VOLUMES[-1]} (full)."
SAMPLES_TIP = "The song's folder in the project has a copy of each sample it plays."
#: Locate Missing Samples...'s tooltip while the song lacks some.
LOCATE_SAMPLES_TIP = (
    "Copy the samples the song lacks from a folder into the song's folder."
)
#: On a song set's Downsample samples to fit.
DOWNSAMPLE_TIP = (
    "When the song set does not fit, lower the quality of its songs' largest "
    "samples until it does. A song set that fits is left as it is."
)

#: Where the SMW samples folder this machine has is remembered: editor-wide,
#: as it is where the pack is, not part of a project.
SMW_KEY = "audio/smw_samples_folder"


def located_smw() -> Path | None:
    """The SMW samples folder located, ``None`` before one is or once it is
    gone."""
    held = load_str_setting(SMW_KEY)
    return Path(held) if held and Path(held).is_dir() else None


KIND_COLORS = {
    audio.ENGINE: QColor(0x7A, 0x7A, 0x86),
    audio.SOUNDS: QColor(0xC8, 0x7A, 0x3D),
    audio.KEPT: QColor(0x3D, 0x9A, 0x6A),
    audio.SAMPLES: QColor(0x8E, 0x5B, 0xC4),
    audio.SEQUENCES: QColor(0x3D, 0x7F, 0xC8),
    audio.ECHO: QColor(0xC8, 0x4B, 0x5B),
}


def offer_templates(combo: QComboBox) -> None:
    """Fill ``combo`` with the templates by name, each item's tooltip what it
    is for (:attr:`~yi_tools.custom_songs.Template.about`), and the combo's
    the chosen one's."""
    for key, template in TEMPLATES.items():
        combo.addItem(template.name, key)
        combo.setItemData(
            combo.count() - 1, template.about, Qt.ItemDataRole.ToolTipRole
        )

    def chosen() -> None:
        combo.setToolTip(TEMPLATES[combo.currentData()].about)

    combo.currentIndexChanged.connect(lambda *_: chosen())
    chosen()


def echo_text(echo: str | int) -> str:
    if echo == AS_WRITTEN:
        return "As written"
    if echo == NO_ECHO:
        return "Off"
    return f"At most delay {echo}"


def size_text(size: int) -> str:
    """A Size column's cell: ``1,234 bytes``."""
    return f"{size:,} bytes"


def song_text(trial: SongTrial) -> str:
    """One line on an AddmusicK song by itself: its size as compiled and the
    echo it is written with, or why it does not compile, the samples nobody
    found by name."""
    if trial.missing:
        few = len(trial.missing) == 1
        return (
            f"Cannot be built: {'a sample is' if few else 'samples are'} missing: "
            f"{', '.join(trial.missing)}. Locate Missing Samples... beside Samples "
            f"copies {'it' if few else 'them'} from the folder you choose."
        )
    if trial.refused is not None:
        return f"Cannot be built: {trial.refused}"
    echo = "no echo" if trial.echo is None else f"echo delay {trial.echo}"
    return (
        f"Ready: {trial.sequence:,} bytes of song data, {trial.samples:,} of "
        f"samples, {echo}."
    )


def samples_text(trial: SongTrial) -> str:
    """The Samples row of an AddmusicK song: whether its own folder has every
    sample it plays, or those it lacks by name."""
    if trial.missing:
        return f"Missing: {', '.join(trial.missing)}"
    if trial.refused is not None:
        return "Not known until the song can be built"
    return "All in the song's folder"


def unheard_text(trial: SongTrial) -> str | None:
    """Why an AddmusicK song that compiles cannot be heard alone;
    ``None`` for one that can, or that does not compile."""
    if trial.misfit is not None:
        return f"It cannot be heard: {trial.misfit}."
    if trial.unmeasured is Unmeasured.UNREADABLE:
        return "It cannot be heard: the last build's audio cannot be read."
    if trial.unmeasured is Unmeasured.NO_CUSTOM_AUDIO:
        return f"Build with {CUSTOM_AUDIO.name} on to hear it."
    return None


def song_report(trial: SongTrial) -> list[str]:
    """Every line the compile and the placing alone say of a song."""
    refused = [one for one in (trial.refused, trial.misfit) if one is not None]
    return [*refused, *trial.compiled]


def trial_text(trial: Trial, built: dict | None) -> str:
    """One line on what a build does with a song set: its status."""
    text = _trial_text(trial, built)
    if trial.track is None or trial.msu_music:
        return text
    return f"{text} Build with {MSU1_MUSIC.name} on to play {trial.track.name}."


def _trial_text(trial: Trial, built: dict | None) -> str:
    """:func:`trial_text` with MSU-1 music on."""
    if built is not None:
        asked, got = built["echo"]
        echo = ""
        if asked is not None:
            echo = f", echo delay {got}"
            if got != asked:
                echo += f" (its songs ask for {asked})"
        return f"Built: {built['used']:,} of {built['room']:,} bytes{echo}."
    if trial.refused is not None:
        return f"Cannot be built: {trial.refused}."
    if trial.alone:
        return (
            f"Ready: {trial.track.name} is an {TRACK_TYPE}, which takes no audio "
            "memory, and the sound chip keeps its stock songs."
        )
    if trial.unmeasured is Unmeasured.UNREADABLE:
        return "Ready. Not checked that it fits: the last build's audio cannot be read."
    if trial.unmeasured is Unmeasured.NO_CUSTOM_AUDIO:
        return f"Ready. Build with {CUSTOM_AUDIO.name} on to check that it fits."
    layout = trial.placed.layout
    return f"Fits: {layout.used:,} of {layout.room:,} bytes. Not built yet."


def report_lines(trial: Trial, built: dict | None) -> list[str]:
    """Every line the build reports of a song set, the built one first; of
    one refused, its status, the reason and its details, then what the compile
    said."""
    if built is not None:
        return list(built["report"])
    if trial.placed is not None:
        return list(trial.placed.report)
    if trial.refused is None:
        return list(trial.compiled)
    lines = ["Status: Cannot be built", f"Reason: {trial.refused}"]
    if trial.details:
        lines += ["Details:", *(f"  - {one}" for one in trial.details)]
    if trial.compiled:
        lines += ["", *trial.compiled]
    return lines


def stock_names(reading: Reading) -> dict[int, str | None] | None:
    """Each stock music setting's entry song where its level's route leaves
    it in the last build (:attr:`~shiny_egg.audio.AudioMap.entries`), ``None``
    for one that starts none; ``None`` with no build to read. A song not
    stock is ``the stock song``."""
    if reading.map is None:
        return None
    entries = reading.map.entries
    return {
        setting: None
        if (entry := entries[setting]) is None
        else entry.name
        if entry.stock
        else "the stock song"
        for setting in STOCK_SETTINGS
    }


def selected(tree: QTreeWidget) -> Any:
    """What the selected row of ``tree`` holds; ``None`` with none selected,
    or one that holds nothing: a group, or a line in place of rows."""
    item = tree.currentItem()
    return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)


def pair(*widgets: QWidget) -> QWidget:
    """``widgets`` in a row, as one form field."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch(1)
    return row


class TrackFields:
    """A track's fields and the rows they take in ``form``: Loop point and
    Volume."""

    def __init__(self, form: QFormLayout) -> None:
        self._form = form
        self.loop = QSpinBox()
        self.loop.setRange(0, 2**31 - 1)
        self.loop.setGroupSeparatorShown(True)
        self.loop.setSuffix(" samples")
        self.loop.setToolTip(LOOP_TIP)
        self.once = QCheckBox("No loop")
        self.once.toggled.connect(lambda once: self.loop.setEnabled(not once))
        self.volume = QSpinBox()
        self.volume.setRange(VOLUMES[0], VOLUMES[-1])
        self.volume.setToolTip(VOLUME_TIP)
        loop = pair(self.loop, self.once)
        self._rows = (loop, self.volume)
        form.addRow("Loop point", loop)
        form.addRow("Volume", self.volume)

    def show_rows(self, shown: bool) -> None:
        """Show the rows, or hide them for a song that is no track."""
        for field in self._rows:
            self._form.setRowVisible(field, shown)

    def loop_point(self) -> int | None:
        """The loop point chosen, ``None`` for No loop."""
        return None if self.once.isChecked() else self.loop.value()


class FitFields:
    """The settings of a song set as a whole and the rows they take in
    ``form``: Lock pause menu items and Downsample samples to fit, shown by
    the template (:meth:`show_template`)."""

    def __init__(self, form: QFormLayout) -> None:
        self.form = form
        self.deny_items = QCheckBox("Lock pause menu items")
        self.deny_items.setToolTip(DENY_ITEMS_TIP)
        self.downsample = QCheckBox("Downsample samples to fit")
        self.downsample.setToolTip(DOWNSAMPLE_TIP)
        form.addRow("", self.deny_items)
        form.addRow("", self.downsample)

    def show_template(self, template: str, alone: bool) -> None:
        """Show what a song set on ``template`` may take: one that serves
        one thing of the game alone plays for no music ID, and one of a
        track ``alone`` has nothing to fit."""
        held = TEMPLATES[template]
        for field, shown in (
            (self.deny_items, not held.bound),
            (self.downsample, not alone),
        ):
            self.form.setRowVisible(field, shown)


#: The width the list of a tab's page starts at, and the space between it
#: and the detail beside it.
LIST_WIDTH = 420
SPLIT_MARGIN = 6


def split_page(left: QWidget, right: QWidget) -> QWidget:
    """A tab's page: ``left``'s list beside ``right``'s detail, which takes
    the stretch, inside the margins the other tabs' pages have."""
    split = QSplitter()
    split.addWidget(left)
    split.addWidget(right)
    split.setStretchFactor(1, 1)
    split.setChildrenCollapsible(False)
    split.setSizes([LIST_WIDTH, LIST_WIDTH])
    page = QWidget()
    QVBoxLayout(page).addWidget(split)
    return page


def fit_columns(tree: QTreeWidget, spare: int | None = None) -> None:
    """Widen ``tree``'s columns to what they hold, all but ``spare``, which
    takes the room left over: the last column unless given."""
    spare = tree.columnCount() - 1 if spare is None else spare
    for column in range(tree.columnCount()):
        if column != spare:
            tree.resizeColumnToContents(column)


def room_title(
    row: audio.RoomRow, owner: str | None = None, replaced: str | None = None
) -> str:
    """The line over a sound set's audio memory: its name, the project's
    song set it is the own row of where ``owner`` names it, those
    that replaced a stock row where ``replaced`` names them, and the bytes a
    song may take there where one can play in it."""
    name = row.set.name if owner is None else f"{row.set.name} ({owner})"
    if replaced is not None:
        name = f"{name}, replaced by {replaced}"
    if row.song_room is None:
        return name
    return (
        f"{name}. {row.song_room:,} bytes free for a song, at most "
        f"{row.largest:,} in one piece."
    )


def template_line(trial: Trial) -> str:
    """The line over the audio memory of ``trial``'s template: the bytes free
    in it."""
    free = [end - start for start, end, kind in trial.template if kind == audio.FREE]
    return (
        f"{TEMPLATES[trial.group.template].name} template: {sum(free):,} bytes free, "
        f"at most {max(free, default=0):,} in one piece."
    )


def fit_line(name: str, fit: Fit) -> str:
    """The line over what song set ``name`` takes of its template's free audio
    memory: the bytes left, or those it needs past the free ones, or what
    fits in no piece of them. The echo buffer is counted apart from the song
    set's own bytes, as its status counts them, and in what is left."""
    if fit.over > 0:
        echo = f" and {fit.echo:,} for echo" if fit.echo else ""
        return (
            f"{name}: {fit.needed:,} bytes{echo}, {fit.over:,} more than the "
            f"{fit.room:,} free."
        )
    if fit.echo_unplaced:
        return f"{name}: its echo buffer ({fit.echo:,} bytes) fits in no free piece."
    if fit.unplaced:
        piece = fit.unplaced[0]
        return f"{name}: {piece.name} ({piece.size:,} bytes) fits in no free piece."
    echo = f"{fit.echo:,} more for echo, " if fit.echo else ""
    return (
        f"{name}: {fit.needed:,} of {fit.room:,} free bytes, {echo}{-fit.over:,} left."
    )


#: How tall each bar of a :class:`RoomStrip` is, which shares its tab's height
#: with a build report.
STRIP_BAR_HEIGHT = 18


class RoomStrip(QWidget):
    """A song set's audio memory across the bottom of a tab: its template's,
    and under it, to the same scale, what the song set takes of that
    (:attr:`~shiny_egg.project_audio.Trial.fit`), what does not fit past the
    end of audio memory. Hidden for a trial with no template to be placed
    in; the template alone for one not measured against it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        self.title = QLabel()
        self.set_title = QLabel()
        self.set_title.setWordWrap(True)
        self.legend = QLabel()
        self.template_bar: TemplateBar | None = None
        self.set_bar: SetBar | None = None
        self._kinds: tuple[str, ...] = ()
        #: Whether something of the song set shown does not fit.
        self._over = False
        for label in (self.title, self.set_title, self.legend):
            column.addWidget(label)
        follow_theme(self, self._paint)
        self.hide()

    def show_trial(self, name: str, trial: Trial | None) -> None:
        """Show the audio memory of ``trial``, of song set ``name``; hidden for
        ``None``."""
        for bar in (self.template_bar, self.set_bar):
            if bar is not None:
                self.layout().removeWidget(bar)
                bar.hide()
                bar.deleteLater()
        self.template_bar = self.set_bar = None
        shown = trial is not None and trial.template is not None
        self.setVisible(shown)
        if not shown:
            return
        fit = trial.fit
        past = 0
        if fit is not None:
            past = fit.echo_unplaced + sum(one.size for one in fit.unplaced)
        self._over = past > 0
        self.title.setText(template_line(trial))
        self.template_bar = TemplateBar(trial.template, past)
        self.layout().insertWidget(1, self.template_bar)
        self.set_title.setVisible(fit is not None)
        used = {kind for _, _, kind in trial.template}
        if fit is not None:
            self.set_title.setText(fit_line(name, fit))
            self.set_bar = SetBar(fit, past)
            self.layout().insertWidget(3, self.set_bar)
            used |= {_PIECE_KINDS[one.kind] for one in fit.placed}
            if fit.echo_buffer is not None:
                used.add(audio.ECHO)
        self._kinds = tuple(kind for kind in KIND_COLORS if kind in used)
        self._paint()

    def _paint(self) -> None:
        """Say the song set's line and the legend in the theme's colors."""
        paint_error(self.set_title, self._over)
        marks = [(KIND_COLORS[kind], "&#9632;", kind) for kind in self._kinds]
        if self._over:
            ink = error_color(self.palette(), QPalette.ColorRole.Window)
            marks.append((ink, "&#9640;", "Does not fit"))
        self.legend.setText(
            "&nbsp; ".join(
                f"<span style='color:{color.name()}'>{mark}</span> {text}"
                for color, mark, text in marks
            )
            + "&nbsp;&nbsp;&nbsp; Blank: free"
        )


class RunsBar(ScaleBar):
    """Audio memory, run by run: ``(start, end, kind)``."""

    def __init__(
        self, runs: Sequence[tuple[int, int, str]], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.runs = runs

    def _extent(self) -> int:
        return ARAM_SIZE

    def _spans(self):
        return (
            (kind, start, end) for start, end, kind in self.runs if kind != audio.FREE
        )

    def _describe(self, at: int) -> str:
        for start, end, kind in self.runs:
            if start <= at < end:
                return f"{kind}: {end - start:,} bytes"
        return ""

    def _paint_run(self, painter: QPainter, run, box, palette: QPalette) -> None:
        painter.fillRect(box, KIND_COLORS[run])


class RoomBar(RunsBar):
    """One sound set's audio memory."""

    def __init__(self, row: audio.RoomRow, parent: QWidget | None = None) -> None:
        super().__init__(row.runs, parent)
        self.row = row


class TemplateBar(RunsBar):
    """A template's audio memory, its free runs open, on a bar that goes on
    ``past`` bytes over its end, as the :class:`SetBar` under it does."""

    def __init__(self, runs: Sequence[tuple[int, int, str]], past: int) -> None:
        super().__init__(runs)
        self._past = past
        self.setFixedHeight(STRIP_BAR_HEIGHT)

    def _extent(self) -> int:
        return ARAM_SIZE + self._past

    def _memory(self) -> int:
        return ARAM_SIZE

    def _spans(self):
        return ((kind, start, end) for start, end, kind in self.runs)

    def _paint_run(self, painter: QPainter, run, box, palette: QPalette) -> None:
        if run == audio.FREE:
            painter.fillRect(box, palette.color(QPalette.ColorRole.Base))
        else:
            super()._paint_run(painter, run, box, palette)


@dataclass(frozen=True)
class SetSpan:
    """A stretch of a :class:`SetBar`: its color's kind, :data:`MISFIT` for
    what does not fit; and its tooltip."""

    kind: str
    tip: str


#: A :class:`SetSpan` past the end of audio memory.
MISFIT = "Does not fit"
#: The color's kind of each kind of piece a song set places.
_PIECE_KINDS = {SONG: audio.SEQUENCES, SAMPLE: audio.SAMPLES}
#: The narrowest a piece is painted with a line between it and the one before.
_DIVIDED_WIDTH = 6


def set_spans(fit: Fit) -> list[tuple[SetSpan, int, int]]:
    """What a song set takes of its template's audio memory, as
    :class:`SetBar` draws it: each placed piece, the echo buffer and what is
    left free, in order, then what does not fit from the end of audio memory
    on."""
    held = [
        (
            SetSpan(_PIECE_KINDS[one.kind], f"{one.name}: {one.size:,} bytes"),
            one.start,
            one.end,
        )
        for one in fit.placed
    ]
    echo = f"Echo buffer, delay {fit.echo_asked}: {fit.echo:,} bytes"
    if fit.echo_buffer is not None:
        held.append((SetSpan(audio.ECHO, echo), *fit.echo_buffer))
    held.sort(key=lambda span: span[1])
    spans = list(held)
    for start, end in fit.free:
        at = start
        inside = [(a, b) for _, a, b in held if start <= a < end]
        for low, high in (*inside, (end, end)):
            if at < low:
                spans.append(
                    (SetSpan(audio.FREE, f"Free: {low - at:,} bytes"), at, low)
                )
            at = high
    spans.sort(key=lambda span: span[1])
    at = ARAM_SIZE
    if fit.echo_unplaced:
        misfits = [(echo, fit.echo_unplaced)]
    else:
        misfits = []
    misfits += [(f"{one.name}: {one.size:,} bytes", one.size) for one in fit.unplaced]
    for tip, size in misfits:
        spans.append((SetSpan(MISFIT, f"{tip}, does not fit"), at, at + size))
        at += size
    return spans


class SetBar(ScaleBar):
    """What a song set takes of its template's audio memory: the free runs open
    in a flat ground, the song set's pieces in them, a line at the end of audio
    memory and the ``past`` bytes that do not fit after it."""

    def __init__(self, fit: Fit, past: int) -> None:
        super().__init__()
        self.spans = set_spans(fit)
        self._past = past
        self.setFixedHeight(STRIP_BAR_HEIGHT)

    def _extent(self) -> int:
        return ARAM_SIZE + self._past

    def _memory(self) -> int:
        return ARAM_SIZE

    def _spans(self):
        return self.spans

    def _describe(self, at: int) -> str:
        for span, start, end in self.spans:
            if start <= at < end:
                return span.tip
        return "Not free in the template"

    def _paint_run(self, painter: QPainter, run, box, palette: QPalette) -> None:
        if run.kind == audio.FREE:
            painter.fillRect(box, palette.color(QPalette.ColorRole.Base))
        elif run.kind == MISFIT:
            ink = error_color(palette, QPalette.ColorRole.Window)
            painter.fillRect(box, QBrush(ink, Qt.BrushStyle.BDiagPattern))
            painter.setPen(ink)
            painter.drawRect(box.adjusted(0, 0, -1, -1))
        else:
            color = KIND_COLORS[run.kind]
            painter.fillRect(box, color)
            if box.width() >= _DIVIDED_WIDTH:
                painter.setPen(color.darker(150))
                painter.drawLine(box.topLeft(), box.bottomLeft())

    def _paint_over(self, painter: QPainter, palette: QPalette) -> None:
        if self._past:
            x = round(ARAM_SIZE * self.width() / self._extent())
            painter.fillRect(
                x - 1, 0, 2, self.height(), palette.color(QPalette.ColorRole.WindowText)
            )


class Waveform(QWidget):
    """A decoded sample, its loop start marked."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(96)
        self._pcm: tuple[int, ...] = ()
        self._loop: int | None = None

    def show_sample(self, pcm: tuple[int, ...], loop: int | None) -> None:
        self._pcm, self._loop = pcm, loop
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        palette = self.palette()
        area = self.rect()
        painter.fillRect(area, palette.color(QPalette.ColorRole.Base))
        if not self._pcm:
            return
        middle = area.height() / 2
        count = len(self._pcm)
        width = max(area.width(), 1)
        points = []
        for x in range(width):
            chunk = self._pcm[
                x * count // width : max(
                    (x + 1) * count // width, x * count // width + 1
                )
            ]
            points.append(QPointF(x, middle - max(chunk) * middle / 32768))
            points.append(QPointF(x, middle - min(chunk) * middle / 32768))
        painter.setPen(palette.color(QPalette.ColorRole.Text))
        painter.drawPolyline(QPolygonF(points))
        if self._loop is not None:
            painter.setPen(QColor(0xC8, 0x4B, 0x5B))
            x = self._loop * width // count
            painter.drawLine(x, 0, x, area.height())
