"""A Strings tab of bodies of one kind (:class:`shiny_egg.strings_kinds.Kind`):
a search where there is more than one body, the list, and beside it in a
scroll area the selected body's markup, a row of token menus (searchable
combos that read their group's name), its size and its preview.

The tab knows its kind through :class:`~shiny_egg.strings_kinds.Kind`'s
seams alone; the window gives it the document and the font, and is told of
what is typed (:attr:`TextTab.typed`) and what is to be kept
(:attr:`TextTab.kept`). A key works out the field's markup against the
document as read (:attr:`TextTab.reading`); the document is made only when
the field is left.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.raster import Raster
from shiny_egg.strings_font import Font, Token, glyph_picture
from shiny_egg.strings_kinds import GROUPS, Edit, Entry, Kind, Reading
from shiny_egg.text_search import holds_words
from shiny_egg.ui.messages import filter_line, heading
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.searchable_combo import StillComboBox

#: What a refused edit's marker step is called, before what it is in.
TYPING = "Typing in"
#: How much larger than the game a preview is drawn, and a glyph in its
#: token's menu, whose rows draw it down to the style's small icon size.
PREVIEW_SCALE = 2
TOKEN_SCALE = 2
#: The lines of markup the field shows at the least.
FIELD_LINES = 4
#: The narrowest the list and the editing side go.
LIST_WIDTH = 120
SIDE_WIDTH = 240


def pixmap(raster: Raster, scale: int = PREVIEW_SCALE) -> QPixmap:
    image = raster_to_image(raster)
    return QPixmap.fromImage(image.scaled(raster.width * scale, raster.height * scale))


def scrolled(widget: QWidget) -> QScrollArea:
    """``widget`` in a frameless scroll area that resizes it: it scrolls
    rather than holding the window open."""
    area = QScrollArea()
    area.setWidget(widget)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setMinimumWidth(SIDE_WIDTH)
    return area


class TokenStrip(QWidget):
    """The token menus in one row: a combo a group, named ``group_<name>``,
    that always reads the group's name and whose searchable popup lists its
    tokens, a glyph drawn beside its name. A pick emits :attr:`picked` with
    the token's markup. The combos never take the keyboard."""

    #: The markup of the token picked.
    picked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.addStretch(1)

    def fill(self, groups: list[tuple[str, list[tuple[Token, str, QIcon]]]]) -> None:
        """Show a combo for each of ``groups``: its name and its tokens, each
        with the markup it writes and its icon, a null one for none."""
        while self.row.count() > 1:
            item = self.row.takeAt(0)
            item.widget().deleteLater()
        for at, (name, tokens) in enumerate(groups):
            combo = StillComboBox(name)
            combo.label = name
            combo.setObjectName(f"group_{name}")
            combo.setToolTip(f"Insert a token from {name} at the cursor")
            combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            for token, written, icon in tokens:
                combo.addItem(icon, f"[{token.name}]  {token.label}", written)
                combo.setItemData(
                    combo.count() - 1,
                    f"[{token.name}]: {token.label}",
                    Qt.ItemDataRole.ToolTipRole,
                )
            # The first item added to a combo becomes current.
            combo.setCurrentIndex(-1)
            combo.activated.connect(
                lambda row, combo=combo: self.picked.emit(combo.itemData(row))
            )
            self.row.insertWidget(at, combo)


class MarkupField(QPlainTextEdit):
    """A body's markup: :attr:`left` as the keyboard leaves it, other than
    for a popup, which gives it back: a token menu's pick goes in at the
    caret, in text not yet kept."""

    left = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFont(QFont("monospace"))
        self.setMinimumHeight(self.fontMetrics().lineSpacing() * FIELD_LINES + 12)

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self.left.emit()


class TextTab(QSplitter):
    """The bodies of :attr:`kind`."""

    #: What the field spells, as it is typed.
    typed = Signal(object)
    #: The document an edit makes, and its undo step's name.
    kept = Signal(str, str)
    #: The field left with a problem, its text not what the document holds:
    #: the name of the step that marks it.
    refused = Signal(str)
    #: A body shown afresh in the field: what was typed before is gone.
    shown = Signal()

    def __init__(self, kind: Kind, over: Callable[[Edit], list[str]]) -> None:
        super().__init__()
        self.kind = kind
        #: The budget's problems for an edit of the body shown: the
        #: window's, which knows the room.
        self._over = over
        #: The document as last read, and what the field is worked out
        #: against.
        self.reading: Reading | None = None
        self._font: Font | None = None
        self.entries: tuple[Entry, ...] = ()
        self.key: str | None = None
        self._filling = False

        left = QWidget()
        column = QVBoxLayout(left)
        self.search = filter_line("Search")
        self.search.textChanged.connect(self._filter)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._selected)
        column.addWidget(self.search)
        column.addWidget(self.list, 1)
        left.setMinimumWidth(LIST_WIDTH)
        self.list.setMinimumWidth(LIST_WIDTH - 20)
        self.addWidget(left)

        right = QWidget()
        column = QVBoxLayout(right)
        self.title = heading("")
        self.title.setWordWrap(True)
        self.field = MarkupField()
        self.field.textChanged.connect(self._typed)
        self.field.left.connect(self.keep)
        self.tokens = TokenStrip()
        self.tokens.picked.connect(self._put)
        self.size_label = QLabel()
        self.preview = QLabel()
        self.preview.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        for widget, stretch in (
            (self.title, 0),
            (self.field, 1),
            (self.tokens, 0),
            (self.size_label, 0),
            (self.preview, 0),
        ):
            column.addWidget(widget, stretch)
        self.side = scrolled(right)
        self.addWidget(self.side)
        self.setStretchFactor(1, 1)
        self.setChildrenCollapsible(False)

    # -- filling ------------------------------------------------------------------

    def set_font(self, font: Font) -> None:
        """Offer the tokens of ``font``'s character table and the kind's, and
        draw their glyphs with ``font``."""
        self._font = font
        groups = []
        offered = self.kind.tokens(font.codec)
        for group in GROUPS:
            tokens = [token for token in offered if token.group == group]
            if tokens:
                groups.append((group, [self._token(token) for token in tokens]))
        self.tokens.fill(groups)

    def _token(self, token: Token) -> tuple[Token, str, QIcon]:
        """``token``, the markup it writes and its glyph as an icon."""
        written = self.kind.templates.get(token.name, f"[{token.name}]")
        if not token.glyphs:
            return token, written, QIcon()
        picture = glyph_picture(token.glyphs, self._font)
        return token, written, QIcon(pixmap(picture, TOKEN_SCALE))

    def _put(self, written: str) -> None:
        """Put a token's markup in at the caret and the keyboard in the
        field: its own Undo takes the token back, and leaving it keeps it."""
        self.field.insertPlainText(written)
        self.field.setFocus(Qt.FocusReason.OtherFocusReason)

    def fill(self, texts: Mapping[Path, str]) -> None:
        """Show the bodies of ``texts``, the kind's sources' texts by path,
        the one selected kept selected."""
        self.reading = self.kind.read(texts, self._font)
        self.entries = self.reading.entries
        self.search.setVisible(len(self.entries) > 1)
        self._filling = True
        self.list.blockSignals(True)
        self.list.clear()
        for entry in self.entries:
            item = QListWidgetItem(f"{entry.title}\n    {entry.summary}")
            item.setData(Qt.ItemDataRole.UserRole, entry.key)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self._filter()
        keys = [entry.key for entry in self.entries]
        self.list.setCurrentRow(keys.index(self.key) if self.key in keys else 0)
        self._filling = False
        self._show(self.list.currentItem().data(Qt.ItemDataRole.UserRole))

    def _entry(self, key: str) -> Entry:
        return next(entry for entry in self.entries if entry.key == key)

    def _filter(self) -> None:
        query = self.search.text()
        for row in range(self.list.count()):
            item = self.list.item(row)
            entry = self._entry(item.data(Qt.ItemDataRole.UserRole))
            haystack = " ".join((item.text(), entry.search, entry.markup))
            item.setHidden(not holds_words(haystack, query))

    def select(self, key: str) -> None:
        """Select the body ``key`` names."""
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) == key:
                self.list.setCurrentRow(row)
                return
        raise KeyError(key)

    def show_body(self, key: str) -> None:
        """Select the body ``key`` names, clearing a search that hides it,
        scroll it into view and put the focus in its field."""
        self.select(key)
        item = self.list.currentItem()
        if item.isHidden():
            self.search.clear()
        self.list.scrollToItem(item)
        self.field.setFocus(Qt.FocusReason.OtherFocusReason)

    def _selected(self, current: QListWidgetItem | None, _previous) -> None:
        if self._filling:
            return
        self.keep()
        if current is not None:
            self._show(current.data(Qt.ItemDataRole.UserRole))

    def _show(self, key: str) -> None:
        entry = self._entry(key)
        self.key = key
        self.title.setText(entry.detail)
        self._filling = True
        self.field.setPlainText(entry.markup)
        self._filling = False
        self.shown.emit()
        self._typed()

    @property
    def as_read(self) -> bool:
        """Whether the field holds the body's markup as the document has it."""
        return self.field.toPlainText() == self._entry(self.key).markup

    def revert(self) -> None:
        """Put the field back to what the document holds."""
        self._show(self.key)

    # -- editing ------------------------------------------------------------------

    def edit(self) -> Edit:
        """The field's markup worked out, the budget's problems with its
        own. The preview draws it whenever it spells something, a problem or
        not, and keeps the last picture when it does not."""
        found = self.kind.edit(
            self.reading, self.key, self.field.toPlainText(), self._font
        )
        if found.picture is not None:
            self.preview.setPixmap(pixmap(found.picture))
            self.size_label.setText(f"{found.size} bytes")
        if found.model is None:
            return found
        return Edit(
            found.model,
            (*found.problems, *self._over(found)),
            found.picture,
            found.size,
            found.used,
        )

    def _typed(self) -> None:
        if self._filling:
            return
        self.typed.emit(self.edit())

    def keep(self) -> None:
        """Have the field's body kept, one step, unless it has a problem or
        is as it was shown, which a character table need not read back to
        the body's bytes."""
        if self._filling or self.as_read:
            return
        found = self.edit()
        title = self._entry(self.key).title.split("  [")[0]
        if found.model is None or found.problems:
            if not self.as_read:
                self.refused.emit(f"{TYPING} {self.kind.noun} {title}")
            return
        made = self.kind.made(self.reading, self.key, found.model, self._font)
        self.kept.emit(made, f"Edit {self.kind.noun} {title}")
