"""The message boxes the window reports and asks through, and what the
dialogs and panels word, label, scroll and close alike."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPalette,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOption,
    QStyleOptionFocusRect,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.ui.settings import load_bool_setting, save_bool_setting

#: The button a window offers where what was asked needs a feature that is
#: off: its window's ``features_requested``, which opens Project > Features.
FEATURES = "Project > &Features..."
#: What a window beside the level shows while no level is loaded.
NO_LEVEL_LOADED = "No level loaded."
#: The space above a section's header, between it and the rows before it.
SECTION_GAP = 6


class Choice(Enum):
    """What to do with unsaved work that is about to be replaced."""

    SAVE = "save"
    DISCARD = "discard"
    CANCEL = "cancel"


def _box(
    parent: QWidget | None, icon: QMessageBox.Icon, message: str, detail: str
) -> QMessageBox:
    """A message box as each of these asks with, its buttons still to add."""
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(APP_NAME)
    box.setText(message)
    box.setInformativeText(detail)
    return box


def warn(parent: QWidget | None, message: str, detail: str) -> None:
    """Say that something did not work, and wait to be acknowledged."""
    box = _box(parent, QMessageBox.Icon.Warning, message, detail)
    box.exec()


def warn_aside(parent: QWidget, message: str, detail: str) -> QMessageBox:
    """:func:`warn` that does not wait: a window of its own, over the
    others, for what work in the background found."""
    box = aside(parent, QMessageBox.Icon.Warning, message, detail)
    box.show()
    return box


def aside(
    parent: QWidget, icon: QMessageBox.Icon, message: str, detail: str
) -> QMessageBox:
    """A box that does not wait, not shown yet, deleted as it closes."""
    box = _box(parent, icon, message, detail)
    box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    box.setWindowModality(Qt.WindowModality.NonModal)
    return box


def open_file(path: Path) -> bool:
    """Open ``path`` with the desktop's application for it, and say whether
    it could."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def show_folder(folder: Path, noun: str, warn: Callable[[str, str], None]) -> None:
    """Show ``folder`` in the desktop's file browser, made first if missing;
    ``warn`` is told, naming it the ``noun``, if it could not be made or
    shown."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        warn(f"The {noun} could not be created.", str(error))
        return
    if not open_file(folder):
        warn(f"The {noun} could not be shown.", str(folder))


def ask_to_save(parent: QWidget | None, message: str, detail: str) -> Choice:
    """Offer to save work about to be replaced. Save is the default and Cancel
    the escape button, so a reflexive Return or Escape keeps the work; only
    Discard, which has to be aimed at, loses it."""
    box = _box(parent, QMessageBox.Icon.Warning, message, detail)
    buttons = QMessageBox.StandardButton
    box.setStandardButtons(buttons.Save | buttons.Discard | buttons.Cancel)
    box.setDefaultButton(buttons.Save)
    box.setEscapeButton(buttons.Cancel)
    answered = box.exec()
    if answered == buttons.Save:
        return Choice.SAVE
    return Choice.DISCARD if answered == buttons.Discard else Choice.CANCEL


def confirm(parent: QWidget | None, message: str, detail: str, action: str) -> bool:
    """Ask before a change that reads something differently. ``True`` for
    the button ``action``; Cancel is the default and the escape button, so
    a reflexive Return or Escape changes nothing."""
    box = _box(parent, QMessageBox.Icon.Warning, message, detail)
    go = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is go


def offer(
    parent: QWidget | None, message: str, detail: str, action: str, decline: str
) -> bool:
    """Offer a step the person may take now or later. ``True`` for the
    button ``action``, the default; ``decline`` is the escape button and
    changes nothing."""
    box = _box(parent, QMessageBox.Icon.Question, message, detail)
    go = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    later = box.addButton(decline, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(go)
    box.setEscapeButton(later)
    box.exec()
    return box.clickedButton() is go


def choose(
    parent: QWidget | None, message: str, detail: str, actions: Sequence[str]
) -> int | None:
    """Ask which of ``actions`` to take, each a button: the index of the one
    pressed, ``None`` for Cancel, the default and the escape button."""
    box = _box(parent, QMessageBox.Icon.Question, message, detail)
    buttons = [box.addButton(a, QMessageBox.ButtonRole.AcceptRole) for a in actions]
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    pressed = box.clickedButton()
    return next((at for at, b in enumerate(buttons) if b is pressed), None)


#: The answers to :func:`ask_pending`, by their index.
PENDING_ACTIONS = ("Apply", "Discard")
APPLY, DISCARD = range(len(PENDING_ACTIONS))


def ask_pending(parent: QWidget, message: str) -> int | None:
    """Ask ``message`` of changes not applied yet: :data:`APPLY`,
    :data:`DISCARD`, ``None`` for Cancel."""
    return choose(parent, message, "", PENDING_ACTIONS)


def failure_text(
    error: Exception, refusal: type[Exception] | tuple[type[Exception], ...]
) -> str:
    """``error`` in words for the person: a ``refusal``'s own message, which
    is written for them; anything else is a bug, shown with its type."""
    return (
        str(error) if isinstance(error, refusal) else f"{type(error).__name__}: {error}"
    )


def answered[T](dialog: QDialog, answer: Callable[[], T]) -> T | None:
    """Ask ``dialog``, hand back ``answer()`` where it was accepted and
    ``None`` where it was taken back, and let the dialog go: an ask parented
    to a window would otherwise live until that window closed."""
    accepted = dialog.exec() == QDialog.DialogCode.Accepted.value
    held = answer() if accepted else None
    dialog.deleteLater()
    return held


def close_box(dialog: QDialog) -> QDialogButtonBox:
    """A Close button that rejects ``dialog``."""
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    return buttons


def ok_cancel_box(dialog: QDialog, ok_text: str | None = None) -> QDialogButtonBox:
    """OK, worded ``ok_text`` when given, accepting ``dialog``, and Cancel
    rejecting it."""
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    if ok_text is not None:
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(ok_text)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


#: The button of a settings dialog's :meth:`SettingsDialog.reset_all`.
RESET_ALL = "&Reset All"
RESET_QUESTION = "Reset all settings to their defaults?"
RESET_DETAIL = "Nothing changes until you click OK."
RESET_ACTION = "Reset All"


class SettingsDialog(QDialog):
    """A dialog of the person's settings, which edits a copy on screen and
    stores it on OK. Reset All puts every setting's shipped default on
    screen once confirmed; OK stores them and Cancel leaves the store as it
    was."""

    def reset_all(self) -> None:
        """Ask, then put every setting's shipped default on screen."""
        if self._confirm(RESET_QUESTION, RESET_DETAIL, RESET_ACTION):
            self._reset()

    def _reset(self) -> None:
        """Put every setting's shipped default on screen."""
        raise NotImplementedError

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        """Ask before resetting; a method so a test can answer."""
        return confirm(self, message, detail, action)


def settings_box(dialog: SettingsDialog) -> QDialogButtonBox:
    """OK and Cancel, as :func:`ok_cancel_box`, and Reset All, which runs
    ``dialog``'s :meth:`~SettingsDialog.reset_all`."""
    buttons = ok_cancel_box(dialog)
    buttons.addButton(
        push_button(RESET_ALL, dialog.reset_all),
        QDialogButtonBox.ButtonRole.ResetRole,
    )
    return buttons


def push_button(text: str, act: Callable[[], object], tip: str = "") -> QPushButton:
    """A button worded ``text`` that runs ``act``, tipped ``tip``, never a
    dialog's default."""
    button = QPushButton(text)
    button.setAutoDefault(False)
    button.setToolTip(tip)
    button.clicked.connect(lambda _=False: act())
    return button


def remembered_switch(text: str, tip: str, key: str) -> QCheckBox:
    """A switch, off until it is first turned on, remembered under ``key``."""
    switch = QCheckBox(text)
    switch.setToolTip(tip)
    switch.setChecked(load_bool_setting(key, False))
    switch.toggled.connect(lambda on: save_bool_setting(key, on))
    return switch


def button_row(dialog: QDialog | None, buttons: Sequence[QPushButton]) -> QHBoxLayout:
    """A row of ``buttons`` at the left, then, given ``dialog``, Close at the
    right, rejecting it. Close is never the dialog's default, so Return in a
    field commits it and leaves the dialog open."""
    row = QHBoxLayout()
    for button in buttons:
        row.addWidget(button)
    row.addStretch(1)
    if dialog is not None:
        close = close_box(dialog)
        close.button(QDialogButtonBox.StandardButton.Close).setAutoDefault(False)
        row.addWidget(close)
    return row


def note(text: str = "") -> QLabel:
    """A wrapped line in the palette's faint text, under what it explains."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return label


def top_label(text: str = "", margin: int = 0) -> QLabel:
    """A wrapped label that starts at the top left of its room."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    label.setMargin(margin)
    return label


def disclosure(text: str, tip: str, body: QWidget) -> QToolButton:
    """A flat button that shows and hides ``body``, hidden at first: its
    arrow points right while ``body`` is hidden and down while shown."""
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setCheckable(True)
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setAutoRaise(True)
    button.setArrowType(Qt.ArrowType.RightArrow)
    body.hide()

    def toggled(shown: bool) -> None:
        button.setArrowType(
            Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow
        )
        body.setVisible(shown)

    button.toggled.connect(toggled)
    return button


def filter_line(placeholder: str) -> QLineEdit:
    """The words a list is filtered by, with a clear button."""
    line = QLineEdit()
    line.setPlaceholderText(placeholder)
    line.setClearButtonEnabled(True)
    return line


def heading(text: str) -> QLabel:
    """A section's title, in bold."""
    label = QLabel(text)
    font = QFont(label.font())
    font.setBold(True)
    label.setFont(font)
    return label


class SectionHeader(QWidget):
    """A section's title in bold over a rule, which divides a column of
    rows without boxing them."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        rule = QFrame()
        rule.setFrameShape(QFrame.Shape.HLine)
        rule.setFrameShadow(QFrame.Shadow.Sunken)
        self._heading = heading(title)
        layout.addWidget(self._heading)
        layout.addWidget(rule)

    def set_title(self, title: str) -> None:
        """Retitle the section."""
        self.title = title
        self._heading.setText(title)


#: How far a fold's header band leans from the window's color toward its
#: text's: enough to read as a band in the light theme and the dark.
FOLD_BAND = 0.12
#: The space inside a fold's header band, around its arrow and title.
FOLD_PADDING = 4


def _mixed(ground: QColor, ink: QColor, share: float) -> QColor:
    """``ground`` moved ``share`` of the way toward ``ink``."""
    return QColor.fromRgbF(
        ground.redF() + (ink.redF() - ground.redF()) * share,
        ground.greenF() + (ink.greenF() - ground.greenF()) * share,
        ground.blueF() + (ink.blueF() - ground.blueF()) * share,
    )


class FoldHeader(QWidget):
    """A fold's header: a full-width band, its arrow and its title in bold,
    one click target. It takes the keyboard, and Space or Enter toggles
    it, as a click does. The band is the window's color leaned toward its
    text's (:data:`FOLD_BAND`), read from the palette as it paints, so it
    follows the theme."""

    toggled = Signal(bool)

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        self._opened = True
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(title)

    def _font(self) -> QFont:
        font = QFont(self.font())
        font.setBold(True)
        return font

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        metrics = QFontMetrics(self._font())
        height = metrics.height() + 2 * FOLD_PADDING
        return QSize(height + metrics.horizontalAdvance(self.title), height)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def isChecked(self) -> bool:  # noqa: N802 - as QAbstractButton's
        return self._opened

    def setChecked(self, opened: bool) -> None:  # noqa: N802 - as QAbstractButton's
        if opened != self._opened:
            self._opened = opened
            self.update()
            self.toggled.emit(opened)

    def toggle(self) -> None:
        self.setChecked(not self._opened)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.toggle()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.toggle()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        palette = self.palette()
        painter.fillRect(
            self.rect(),
            _mixed(
                palette.color(QPalette.ColorRole.Window),
                palette.color(QPalette.ColorRole.WindowText),
                FOLD_BAND,
            ),
        )
        side = self.height() - 2 * FOLD_PADDING
        option = QStyleOption()
        option.initFrom(self)
        option.rect = QRect(FOLD_PADDING, FOLD_PADDING, side, side)
        arrow = (
            QStyle.PrimitiveElement.PE_IndicatorArrowDown
            if self._opened
            else QStyle.PrimitiveElement.PE_IndicatorArrowRight
        )
        self.style().drawPrimitive(arrow, option, painter, self)
        painter.setFont(self._font())
        painter.setPen(palette.color(QPalette.ColorRole.WindowText))
        text = self.rect().adjusted(side + 2 * FOLD_PADDING, 0, -FOLD_PADDING, 0)
        painter.drawText(
            text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.title
        )
        if self.hasFocus():
            focus = QStyleOptionFocusRect()
            focus.initFrom(self)
            focus.rect = self.rect().adjusted(1, 1, -1, -1)
            self.style().drawPrimitive(
                QStyle.PrimitiveElement.PE_FrameFocusRect, focus, painter, self
            )
        painter.end()


class Fold(QWidget):
    """A section that opens and closes: a header band (:class:`FoldHeader`)
    over :attr:`body`, :data:`SECTION_GAP` above it. Open or closed is
    remembered under ``key``, open at first."""

    def __init__(self, title: str, key: str) -> None:
        super().__init__()
        self._key = key
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, SECTION_GAP, 0, 0)
        layout.setSpacing(4)
        self.toggle = FoldHeader(title)
        self.body = QWidget()
        layout.addWidget(self.toggle)
        layout.addWidget(self.body)
        opened = load_bool_setting(key, True)
        self.toggle.setChecked(opened)
        self.body.setVisible(opened)
        self.toggle.toggled.connect(self._toggled)

    @property
    def opened(self) -> bool:
        return self.toggle.isChecked()

    def _toggled(self, opened: bool) -> None:
        save_bool_setting(self._key, opened)
        self.body.setVisible(opened)


def section(column: QVBoxLayout, title: str) -> QFormLayout:
    """A headed section below what ``column`` holds so far, and the form its
    rows go in."""
    return headed_section(column, title)[1]


def headed_section(
    column: QVBoxLayout, title: str
) -> tuple[SectionHeader, QFormLayout]:
    """:func:`section`, with its header, for a title that changes."""
    if column.count():
        column.addSpacing(SECTION_GAP)
    header = SectionHeader(title)
    column.addWidget(header)
    form = QFormLayout()
    column.addLayout(form)
    return header, form


def scrolled(page: QWidget | None = None, *, frame: bool = True) -> QScrollArea:
    """``page`` in a scroll area that resizes it to fill the view, without
    a border where ``frame`` is off; ``None`` for a page set later."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    if not frame:
        area.setFrameShape(QFrame.Shape.NoFrame)
    if page is not None:
        area.setWidget(page)
    return area


def clear_layout(layout: QLayout) -> None:
    """Take every item out of ``layout``, its widgets deleted."""
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget is not None:
            widget.deleteLater()


def raw_bytes(tip: str) -> QLabel:
    """A record's bytes in the fixed font, to be selected and copied."""
    label = QLabel()
    label.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setToolTip(tip)
    return label


def bring_forward(window: QWidget) -> None:
    """Show ``window`` over the others, with the keyboard."""
    window.show()
    window.raise_()
    window.activateWindow()


def came_forward(window: QWidget, event: QEvent) -> bool:
    """Whether ``event``, a change event of ``window``'s, is the person
    coming back to it. Not once hidden: the activation its showing queued
    can arrive after a close."""
    return (
        event.type() == QEvent.Type.ActivationChange
        and window.isVisible()
        and window.isActiveWindow()
    )
