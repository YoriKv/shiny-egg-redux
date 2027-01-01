"""The update check: the newest release asked for, and the person told.

One :class:`UpdateCheck` a window. The frozen app's startup check
(:mod:`shiny_egg.app`) speaks only of a newer release that is ready to
download; Help > Check for Updates always answers. Every answer is a box that
does not wait, and only the newest is up. The model is
:mod:`shiny_egg.updates`, and ``docs/editor/help.md`` "Updates" the design.

Asked through Qt's network access and not a
:class:`~shiny_egg.ui.reader.Reader`: a request is aborted as the window
closes, where a reader's thread would hold the application until it ended.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QCheckBox, QMainWindow, QMessageBox

from shiny_egg import APP_ID, APP_NAME
from shiny_egg.ui.editor_settings_dialog import CHECK_UPDATES_KEY, preferences
from shiny_egg.ui.messages import aside, warn_aside
from shiny_egg.ui.settings import save_bool_setting
from shiny_egg.updates import (
    API_ADDRESS,
    DOWNLOAD_PAGE,
    Release,
    Standing,
    UpdateError,
    archive_name,
    this_version,
    version_text,
)

#: How long the server may send nothing before the check gives up.
TIMEOUT_MS = 10_000

CHECKING = "Checking for updates..."
OPEN_PAGE = "Open Download Page"
LATER = "Later"
SILENCE = "Don't remind me again"
SILENCE_TIP = (
    "Stops the check on startup, for later versions too. Turn it back on in "
    "File > Editor Settings."
)
FAILED = "The update check failed."
UNOPENED = "The download page could not be opened."

_Error = QNetworkReply.NetworkError
_REASONS = {
    _Error.HostNotFoundError: "GitHub could not be reached. Check your internet "
    "connection.",
    _Error.ConnectionRefusedError: "GitHub could not be reached.",
    _Error.SslHandshakeFailedError: "A secure connection to GitHub could not be made.",
    _Error.ProtocolUnknownError: "A secure connection to GitHub could not be made.",
    _Error.TimeoutError: "GitHub took too long to answer.",
    # What a transfer timeout reports; a check aborted here reports nothing.
    _Error.OperationCanceledError: "GitHub took too long to answer.",
}


def _reason(reply: QNetworkReply) -> str:
    """Why ``reply`` failed, in words for the person."""
    status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
    if status in (403, 429):
        return (
            "GitHub is not taking more requests from this network for now. "
            "Try again later."
        )
    if status is not None and status >= 400:
        return f"GitHub answered with error {status}."
    return _REASONS.get(reply.error(), reply.errorString())


class UpdateCheck(QObject):
    """``window``'s update check, one request at a time. ``say`` shows a
    sentence in the window's status bar for some milliseconds, 0 until it is
    cleared."""

    def __init__(self, window: QMainWindow, say: Callable[[str, int], None]) -> None:
        super().__init__(window)
        self._window = window
        self._say = say
        #: Made by the first check.
        self._network: QNetworkAccessManager | None = None
        #: The request running, and whether the person asked for it.
        self._reply: QNetworkReply | None = None
        self._asked = False
        #: The answer on screen.
        self._box: QMessageBox | None = None

    def check_on_startup(self) -> None:
        """Ask unless the person turned it off, and speak only of a newer
        release ready to download."""
        if preferences().check_updates:
            self._start(asked=False)

    def check(self) -> None:
        """Help > Check for Updates: ask and always answer, in place of a
        startup check still running. Asked again while it runs, it goes on."""
        if self._reply is not None and self._asked:
            return
        self._abort()
        self._say(CHECKING, 0)
        self._start(asked=True)

    def stop(self) -> None:
        """The window is closing: abort the request, which reports nothing,
        and close the answer on screen, its checkbox counted."""
        self._abort()
        self._close_box()

    def _start(self, *, asked: bool) -> None:
        request = QNetworkRequest(QUrl(API_ADDRESS))
        request.setTransferTimeout(TIMEOUT_MS)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
        )
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, APP_ID)
        # Left out, Qt fills in the computer's own language.
        request.setRawHeader(b"Accept-Language", b"en")
        self._asked = asked
        self._reply = self._send(request)
        self._reply.finished.connect(self._landed)

    def _send(self, request: QNetworkRequest) -> QNetworkReply:
        """Put ``request`` on the network; a method so the tests refuse it."""
        if self._network is None:
            self._network = QNetworkAccessManager(self)
        return self._network.get(request)

    def _abort(self) -> None:
        reply = self._let_go()
        if reply is not None:
            reply.abort()

    def _let_go(self) -> QNetworkReply | None:
        """The request running, which is no longer: :meth:`_landed` ignores
        it."""
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.deleteLater()
            bar = self._window.statusBar()
            if bar.currentMessage() == CHECKING:
                bar.clearMessage()
        return reply

    def _landed(self) -> None:
        reply = self._let_go()
        if reply is None:
            return
        try:
            if reply.error() is not _Error.NoError:
                raise UpdateError(_reason(reply))
            release = Release.read(reply.readAll().data())
        except UpdateError as error:
            if self._asked:
                icon = QMessageBox.Icon.Warning
                self._show(aside(self._window, icon, FAILED, str(error)))
            return
        self._answer(release)

    def _answer(self, release: Release) -> None:
        current = this_version()
        standing = release.standing(current, archive_name())
        if not self._asked and standing is not Standing.NEWER:
            return
        if standing is Standing.CURRENT:
            box = self._inform(
                f"{APP_NAME} is up to date.", f"Current version: {version_text(current)}."
            )
            self._show(box)
            return
        detail = f"Current version: {version_text(current)}."
        if standing is Standing.NOT_READY:
            detail += (
                " The download for this computer is not there yet: it is added "
                "after the others. Check again later."
            )
        box = self._inform(
            f"{APP_NAME} {version_text(release.version)} is available.", detail
        )
        page = box.addButton(OPEN_PAGE, QMessageBox.ButtonRole.AcceptRole)
        later = box.addButton(LATER, QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(page)
        box.setEscapeButton(later)
        if not self._asked:
            # The box's child from the start: setCheckBox leaves it Python's to
            # delete.
            silence = QCheckBox(SILENCE, box)
            silence.setToolTip(SILENCE_TIP)
            box.setCheckBox(silence)
        box.finished.connect(lambda _result: self._chosen(box, page))
        self._show(box)

    def _inform(self, message: str, detail: str) -> QMessageBox:
        return aside(self._window, QMessageBox.Icon.Information, message, detail)

    def _chosen(self, box: QMessageBox, page: QObject) -> None:
        """``box`` closed, by any way: a checked box counts, then ``page``
        opens the download page."""
        silence = box.checkBox()
        if silence is not None and silence.isChecked():
            save_bool_setting(CHECK_UPDATES_KEY, False)
        if box.clickedButton() is page and not QDesktopServices.openUrl(
            QUrl(DOWNLOAD_PAGE)
        ):
            warn_aside(self._window, UNOPENED, f"Its address is {DOWNLOAD_PAGE}")

    def _show(self, box: QMessageBox) -> None:
        """Put ``box`` up in place of the last answer."""
        self._close_box()
        self._box = box
        box.finished.connect(lambda _result: self._closed(box))
        box.show()

    def _closed(self, box: QMessageBox) -> None:
        if self._box is box:
            self._box = None

    def _close_box(self) -> None:
        if self._box is not None:
            self._box.close()
