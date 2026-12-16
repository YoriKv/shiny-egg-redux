"""The kinds of text Project > Strings lists and edits as bodies: bank
``$51``'s messages, the intro story, the ending and the credits.

Each kind is a document, read once into a :class:`Reading` (its catalogue
and each body's bytes, :meth:`Kind.read`) with any file read beside it (a
fixed kind's bank, :attr:`Kind.sources`), its markup, an edit of one body
worked out per key (:meth:`Kind.edit`: why it is refused, its preview and
its bytes, the kind's by arithmetic), and the document an edit makes, worked
out only as it is kept (:meth:`Kind.made`). The window's body tab
(``ui/strings_tab.py``) shows any kind through these seams alone.

The intro, the ending and the credits each have a **home** of the bytes the
cartridge gives them, which the build fills to its end
(:class:`FixedKind`, :mod:`yi_tools.strings_layout`). What room each kind
has depends on Expandable strings and the level data, and is the window's
to work out (:func:`shiny_egg.strings_budget.rooms`); a kind's reading carries only
its bytes and its home. ``docs/editor/strings.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shiny_egg import strings, strings_scenes
from shiny_egg.raster import Raster
from shiny_egg.strings_font import (
    GLYPHS_GROUP,
    LINES_GROUP,
    OTHERS_GROUP,
    Codec,
    Font,
    MarkupError,
    Token,
)
from shiny_egg.strings_slots import slot_owner
from yi_tools import asm_text, scene_text, strings_layout
from yi_tools.asm_text import TextError
from yi_tools.paths import GAME_FOLDER
from yi_tools.strings_layout import Home


@dataclass(frozen=True)
class Entry:
    """One body as the list shows it."""

    #: The label it is edited by.
    key: str
    #: Its list line, and the line under it.
    title: str
    summary: str
    #: What shows it, over the field.
    detail: str
    markup: str
    #: What a search looks in, besides the list lines.
    search: str = ""


@dataclass(frozen=True)
class Reading:
    """A kind's document as read: worked out once, when the document is."""

    text: str
    entries: tuple[Entry, ...]
    #: Each body's bytes, by its key, in the document's order.
    sizes: Mapping[str, int]
    #: The kind's bytes, and the bytes of its home; ``None`` for a kind
    #: with none.
    used: int
    home: int | None = None

    def used_with(self, key: str, size: int) -> int:
        """The kind's bytes with the body ``key`` of ``size`` bytes."""
        return self.used - self.sizes[key] + size

    def sizes_with(self, key: str, size: int) -> list[int]:
        """Each body's bytes, in order, with the body ``key`` of ``size``."""
        return [size if one == key else held for one, held in self.sizes.items()]


@dataclass(frozen=True)
class Edit:
    """The field's markup, worked out, without making the document."""

    #: What the markup spells; ``None`` when it spells nothing.
    model: Any
    problems: tuple[str, ...]
    picture: Raster | None = None
    #: The body's bytes, and the kind's, as the budget counts them.
    size: int = 0
    used: int = 0


class Kind:
    """A kind of text edited a body at a time."""

    #: The tab's name, and an entry's name in an undo step.
    name = ""
    noun = ""
    document: Path
    #: The kind's own tokens, besides the character table's glyph tokens,
    #: and what a token of the menus puts in when not ``[name]``.
    controls: tuple[Token, ...] = ()
    templates: dict[str, str] = {}

    def tokens(self, codec: Codec) -> tuple[Token, ...]:
        """The tokens the field's menus offer: ``codec``'s glyph tokens and
        the kind's own."""
        return (*codec.tokens, *self.controls)

    @property
    def sources(self) -> tuple[Path, ...]:
        """The files a reading reads: :attr:`document`, then any it reads
        beside it and never writes."""
        return (self.document,)

    def read(self, texts: Mapping[Path, str], font: Font) -> Reading:
        """The reading of ``texts``, each of :attr:`sources`' text by its
        path."""
        raise NotImplementedError

    def entries(self, texts: Mapping[Path, str], font: Font) -> tuple[Entry, ...]:
        return self.read(texts, font).entries

    def edit(self, reading: Reading, key: str, markup: str, font: Font) -> Edit:
        """The body ``key`` made what ``markup`` spells: a key's work, the
        markup's and the body's alone."""
        raise NotImplementedError

    def made(self, reading: Reading, key: str, model: Any, font: Font) -> str:
        """The document with the body ``key`` made ``model``: an edit's
        work as it is kept."""
        raise NotImplementedError


# -- bank $51's messages ----------------------------------------------------------


class MessagesKind(Kind):
    """The message bodies of bank ``$51``."""

    name = "Messages"
    noun = "message"
    document = strings.DOCUMENT
    controls = strings.CONTROLS
    templates = {strings.PICTURE_TOKEN.name: "[picture 00 00 00 80 30 00 10]"}

    def read(self, texts: Mapping[Path, str], font: Font) -> Reading:
        text = texts[self.document]
        read = strings.read_text(text, font.table)
        found = []
        for message in read.messages:
            owners = [
                f"${slot:03X} {slot_owner(slot)}".rstrip() for slot in message.slots
            ]
            slots = ", ".join(f"${slot:03X}" for slot in message.slots)
            found.append(
                Entry(
                    message.label,
                    f"{message.title}  [{slots or 'no slot'}]",
                    strings.first_line(message.items, font.codec),
                    f"{message.title}: shown by "
                    + ("; ".join(owners) if owners else "no message slot"),
                    strings.markup(message.items, font.codec),
                    " ".join(message.labels),
                )
            )
        sizes = {
            message.label: len(asm_text.message_bytes(message.items))
            for message in read.messages
        }
        return Reading(text, tuple(found), sizes, read.size)

    def edit(self, reading: Reading, key: str, markup: str, font: Font) -> Edit:
        try:
            items = strings.parse_markup(markup, font.codec)
            size = len(asm_text.message_bytes(items))
            problems = strings.message_problems(items, font)
        except (MarkupError, TextError) as error:
            return Edit(None, (str(error),))
        return Edit(
            items,
            tuple(problems),
            strings.message_picture(items, font),
            size,
            reading.used_with(key, size),
        )

    def made(self, reading: Reading, key: str, model: Any, font: Font) -> str:
        return strings.with_message(reading.text, key, model, font)


# -- the fixed kinds ----------------------------------------------------------------


class FixedKind(Kind):
    """A kind of text with a home (:attr:`home`): its bodies, its table
    file's, are edited in place; the bank that includes the file closes the
    home with its room and holds what places the bodies, a timeline or a page
    table, which is read and not edited; the build places the bodies and
    fills the home (:mod:`yi_tools.strings_layout`)."""

    home: Home
    #: Its bytes, as the budget line names them.
    what = ""
    encode: Callable[[Any], bytes]

    @property
    def document(self) -> Path:  # type: ignore[override]
        return Path(GAME_FOLDER) / self.home.file

    @property
    def bank(self) -> Path:
        """The bank file that includes :attr:`document`."""
        return Path(GAME_FOLDER) / self.home.bank

    @property
    def sources(self) -> tuple[Path, ...]:
        return (self.document, self.bank)

    def read(self, texts: Mapping[Path, str], font: Font) -> Reading:
        text, bank = texts[self.document], texts[self.bank]
        bodies = strings_layout.bodies(text, self.home, font.table)
        sizes = {body.labels[0]: len(body.data) for body in bodies}
        return Reading(
            text,
            self.entries_of(bank, bodies, font),
            sizes,
            sum(sizes.values()),
            strings_layout.home_room(bank, self.home),
        )

    def entries_of(
        self, bank: str, bodies: Sequence[asm_text.Body], font: Font
    ) -> tuple[Entry, ...]:
        """The list's entries for ``bodies``, :attr:`bank`'s text ``bank``
        placing them."""
        raise NotImplementedError

    def rows(self, model: Any, font: Font) -> list[str]:
        raise NotImplementedError

    def markup(self, model: Any, font: Font) -> str:
        raise NotImplementedError

    def parse(self, markup: str, font: Font) -> Any:
        raise NotImplementedError

    def problems(self, model: Any, font: Font) -> list[str]:
        raise NotImplementedError

    def picture(self, model: Any, font: Font) -> Raster:
        raise NotImplementedError

    def with_body(self, text: str, key: str, model: Any, font: Font) -> str:
        """``text`` with the body ``key`` heads made ``model``; every other
        character stays."""
        body = asm_text.body(text, key, font.table, self.document.as_posix())
        return strings.rewritten(text, body, self.encode(model), self.rows(model, font))

    def edit(self, reading: Reading, key: str, markup: str, font: Font) -> Edit:
        try:
            model = self.parse(markup, font)
            size = len(self.encode(model))
            problems = self.problems(model, font)
        except (MarkupError, TextError) as error:
            return Edit(None, (str(error),))
        used = reading.used_with(key, size)
        return Edit(model, tuple(problems), self.picture(model, font), size, used)

    def made(self, reading: Reading, key: str, model: Any, font: Font) -> str:
        return self.with_body(reading.text, key, model, font)


class IntroKind(FixedKind):
    """The intro story's bodies, by page."""

    name = "Intro Story"
    noun = "intro story"
    what = "Intro story"
    home = strings_layout.INTRO
    encode = staticmethod(scene_text.intro_bytes)
    controls = (
        Token("clear", label="Clear line n (0-3)", group=LINES_GROUP),
        Token("row", label="Draw from row n (0, 8, 16 or 24)", group=LINES_GROUP),
        Token("column", label="Draw from column n (0-127)", group=LINES_GROUP),
        Token("big", label="Draw the rest at twice the size", group=OTHERS_GROUP),
    )
    templates = {"clear": "[clear 0]", "row": "[row 0]", "column": "[column 0]"}

    def entries_of(self, bank, bodies, font):
        where = {
            label: (page, index)
            for page, labels in enumerate(scene_text.intro_pages(bank), 1)
            for index, label in enumerate(labels, 1)
        }
        found = []
        for body in bodies:
            items = scene_text.intro(body.data)
            place = next(
                (where[label] for label in body.labels if label in where), None
            )
            shown = (
                f"page {place[0]}, part {place[1]}"
                if place
                else "not shown in the intro"
            )
            words = " ".join(
                font.codec.plain(run).strip()
                for run in strings_scenes.intro_runs(items)
            )
            found.append(
                Entry(
                    body.labels[0],
                    f"{shown[:1].upper()}{shown[1:]}",
                    words,
                    f"{body.labels[0]}: {shown}",
                    strings_scenes.intro_markup(items, font.codec),
                    " ".join(body.labels),
                )
            )
        return tuple(found)

    def rows(self, model, font):
        return scene_text.intro_rows(model, font.names)

    def parse(self, markup, font):
        return strings_scenes.parse_intro(markup, font)

    def problems(self, model, font):
        return strings_scenes.intro_problems(model, font)

    def picture(self, model, font):
        return strings_scenes.intro_picture(model, font)


class EndingKind(FixedKind):
    """The ending's one body."""

    name = "Ending Text"
    noun = "ending text"
    what = "Ending text"
    home = strings_layout.ENDING
    encode = staticmethod(scene_text.ending_bytes)
    controls = (
        Token("line2", label="Start the page's second line", group=LINES_GROUP),
        Token("page", label="Start the next page", group=LINES_GROUP),
    )
    templates = {"line2": "\n[line2]", "page": "[page]\n"}

    def entries_of(self, bank, bodies, font):
        (body,) = bodies
        items = scene_text.ending(body.data)
        pages = strings_scenes.ending_pages(items)
        first = font.codec.plain(pages[0][0]).strip()
        return (
            Entry(
                body.labels[0],
                "The ending",
                first,
                f"The ending: {len(pages)} pages, drawn after the credits",
                strings_scenes.ending_markup(items, font.codec),
            ),
        )

    def rows(self, model, font):
        return scene_text.ending_rows(model, font.names)

    def parse(self, markup, font):
        return strings_scenes.parse_ending(markup, font)

    def problems(self, model, font):
        return strings_scenes.ending_problems(model, font)

    def picture(self, model, font):
        return strings_scenes.ending_picture(model, font)


class CreditsKind(FixedKind):
    """The staff roll's pages, each with the slots that show it."""

    name = "Credits"
    noun = "credits page"
    what = "Credits"
    home = strings_layout.CREDITS
    encode = staticmethod(scene_text.credits_bytes)
    controls = (
        Token("at", label="Start the line at pixel x y", group=LINES_GROUP),
        Token(
            "gap",
            label="Add n blank pixels after the previous letter",
            group=OTHERS_GROUP,
        ),
    )
    templates = {"at": "[at 128 168]", "gap": "[gap 4]"}

    def entries_of(self, bank, bodies, font):
        slots = asm_text.pointers(bank, scene_text.CREDITS_PAGES)
        found = []
        for body in bodies:
            lines = scene_text.credits_page(body.data)
            shows = [at for at, slot in enumerate(slots) if slot.target in body.labels]
            first = font.codec.plain([one.code for one in lines[0].letters])
            words = " / ".join(
                font.codec.plain([one.code for one in line.letters]) for line in lines
            )
            if len(shows) > 1:
                detail = f"Shown by slots {_listed(shows)}: an edit changes all of them"
            elif shows:
                detail = f"Shown by slot {shows[0]}"
            else:
                detail = "Shown by no slot"
            found.append(
                Entry(
                    body.labels[0],
                    f"Slot {_listed(shows) or '-'}",
                    first.strip() or words,
                    f"{body.labels[0]}: {detail}",
                    strings_scenes.credits_markup(lines, font),
                    words,
                )
            )
        return tuple(found)

    def rows(self, model, font):
        return scene_text.credits_rows(model)

    def parse(self, markup, font):
        return strings_scenes.parse_credits(markup, font)

    def problems(self, model, font):
        return strings_scenes.credits_problems(model, font)

    def picture(self, model, font):
        return strings_scenes.credits_picture(model, font)


def _listed(numbers: Sequence[int]) -> str:
    return " and ".join(", ".join(map(str, numbers)).rsplit(", ", 1))


#: The kinds edited as bodies, in the window's order.
MESSAGES = MessagesKind()
INTRO = IntroKind()
ENDING = EndingKind()
CREDITS = CreditsKind()
SCENES = (INTRO, ENDING, CREDITS)
KINDS = (MESSAGES, *SCENES)
GROUPS = (GLYPHS_GROUP, LINES_GROUP, OTHERS_GROUP)
