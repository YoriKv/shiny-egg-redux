"""The Strings kind of the ROM import: what each slot of the text shows
(:mod:`shiny_egg.rom_import.strings_read`), landed on the project's bodies
through the Strings window's own writes.

**The import replaces the project's text.** Each document is first made to
show what the stock cartridge shows, by the same steps planning the stock
reading would take, so an edit of the project's is put back; then the
image's text lands on that. What is skipped is the cartridge's, unless the
body a skipped slot names takes another slot's text, which the plan says.

**The model edits bodies in place and adds none.** Bank ``$51``'s message
slots are re-pointed (:func:`shiny_egg.strings.with_slot`); a level-name
slot, an intro story timeline entry and a credits slot are not, so there the
body a slot names in the project takes the slot's text. So:

- **Messages**: each distinct message the image shows is given a body: the
  continue prompt keeps its own, which code names; a message some body
  holds already goes to it; the rest each rewrite a body no other message
  needs, the one most of its slots show if it is free. Then every slot is
  pointed at its message's body. A message left with no body, when the
  image shows more distinct messages than the project has bodies, is
  skipped by its slots; a slot whose body another message takes shows that
  one. Several slots showing one text share one body, whatever bodies the
  image gave them.
- **Level names, credits pages, the file select's text, the boot screens
  and the score rows**: the body a slot names takes its text;
  slots sharing a body in the project that the image shows differently keep
  the first slot's text, and the others are skipped, showing that text. The
  level names' sentinel is never edited.
- **The intro story**: its bodies take the image's when its timeline runs
  the same pages of the same lengths; else the intro story is skipped whole,
  as the editor does not edit the timeline.
- **What is skipped is not imported**: its bytes lie in text the build
  relocates, and are claimed (``strings_read``).

**Room**: a plan that lands any of the image's text Expandable strings
moves asks for the feature, and is measured with it on: text past the room
it then has, or bank ``$51``'s block past its own, is a problem
(:func:`shiny_egg.strings_budget.rooms`). The text that stays in its bank
(:class:`~shiny_egg.strings_kinds.RoomsKind`) asks for nothing: a room that
cannot hold the image's text skips its grown bodies, the last first
(:func:`_fits`). A message the window
would refuse for how it draws (a line past the wrap column) is imported as
the image has it.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from shiny_egg import strings as model
from shiny_egg import strings_budget, strings_scenes, strings_screens
from shiny_egg.level_budget import read_level_data, read_scene_data
from shiny_egg.project_history import put
from shiny_egg.rom_import import strings_read
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.rom_import.strings_read import Strings
from shiny_egg.stages import slot_label
from shiny_egg.strings_font import Font, MarkupError
from shiny_egg.strings_kinds import (
    BOOT_SCREENS,
    CREDITS,
    ENDING,
    FILE_SELECT,
    INTRO,
    SCORE_ROWS,
    FixedKind,
    RoomsKind,
)
from shiny_egg.strings_table import read_font
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools import asm_text, scene_text, screen_text, strings_layout
from yi_tools.asm_text import TextError
from yi_tools.features import EXPANDABLE_STRINGS
from yi_tools.foreign import Rom

#: The body of the continue prompt, which code names and no slot shows.
PROMPT_LABEL = "DATA_msg_prompt_continue"

#: One edit of a document's text.
type Edit = Callable[[str], str]


@dataclass(frozen=True)
class _Part:
    """What one document gets: its lines, and its edits in order."""

    lands: list[Item]
    skipped: list[Item]
    edits: list[Edit]
    #: The subjects of ``skipped`` that show another slot's text, not the
    #: cartridge's.
    unchecked: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Payload:
    """What a plan stages: each document's edits in order; and the subjects
    it skips that show another slot's text, which a build is not checked
    against the cartridge for."""

    edits: Mapping[Path, list[Edit]]
    unchecked: frozenset[str] = frozenset()


def _refused(data: bytes, decode, markup, parse) -> str:
    """Why the Strings window cannot show ``data`` as markup that reads back
    to it; ``""`` when it can."""
    items = decode(data)
    try:
        same = parse(markup(items)) == items
    except (MarkupError, TextError) as error:
        return f"the Strings window cannot show it: {error}"
    return "" if same else "the Strings window would read its markup back as other text"


def _made(text: str, edits: Iterable[Edit]) -> str:
    for edit in edits:
        text = edit(text)
    return text


# -- messages -----------------------------------------------------------------------


def _messages(theirs: Strings, text: str, font: Font) -> _Part:
    read = model.read_text(text, font.table)
    by_label = {label: one for one in read.messages for label in one.labels}
    empty = asm_text.body(text, model.EMPTY, font.table)
    held = {one.label: asm_text.message_bytes(one.items) for one in read.messages}
    held[model.EMPTY] = empty.data
    order = list(held)

    def key(target: str | None) -> str | None:
        if target is None:
            return None
        return model.EMPTY if target in empty.labels else by_label[target].label

    now = [key(target) for target in read.slots]

    def refused(message: bytes) -> str:
        if message == empty.data:
            return ""
        return _refused(
            message,
            asm_text.message,
            lambda items: model.markup(items, font.codec),
            lambda markup: model.parse_markup(markup, font.codec),
        )

    shows: dict[bytes, list[int]] = {}
    unshown: dict[bytes, str] = {}
    for slot, found in enumerate(theirs.messages):
        if not isinstance(found, bytes):
            continue
        if found not in shows and found not in unshown and (reason := refused(found)):
            unshown[found] = reason
        if found not in unshown:
            shows.setdefault(found, []).append(slot)
    prompt_refused = isinstance(theirs.prompt, bytes) and refused(theirs.prompt)

    # The bodies each message goes to: the prompt's and the empty one first.
    given: dict[bytes, str] = {}
    prompt = by_label[PROMPT_LABEL].label
    taken = {model.EMPTY, prompt}
    if isinstance(theirs.prompt, bytes) and not prompt_refused:
        given[theirs.prompt] = prompt
    given.setdefault(empty.data, model.EMPTY)
    # A slot left as it is keeps the body it shows.
    for slot, found in enumerate(theirs.messages):
        if (isinstance(found, str) or found in unshown) and now[slot] is not None:
            taken.add(now[slot])

    def most_shown(message: bytes, bodies: Sequence[str]) -> str:
        return max(bodies, key=lambda body: sum(now[s] == body for s in shows[message]))

    waiting = [message for message in shows if message not in given]
    for message in list(waiting):
        holders = [
            body for body in order if held[body] == message and body not in taken
        ]
        if holders:
            given[message] = most_shown(message, holders)
            taken.add(given[message])
            waiting.remove(message)
    for message in waiting:
        free = [body for body in order if body not in taken]
        if free:
            given[message] = most_shown(message, free)
            taken.add(given[message])

    # What each body holds once rewritten: a slot on any body that ends up
    # with its message stays.
    final = {**held, **{body: message for message, body in given.items()}}
    lands: list[Item] = []
    skipped: list[Item] = []
    if isinstance(theirs.prompt, str):
        skipped.append(Item("The continue prompt", f"cannot be read: {theirs.prompt}"))
    elif prompt_refused:
        skipped.append(Item("The continue prompt", f"not imported: {prompt_refused}"))
    edits: list[Edit] = []
    unchecked: list[str] = []
    titles = {one.label: one.title for one in read.messages}
    titles[model.EMPTY] = "Empty"
    for message, body in given.items():
        if held[body] == message:
            continue
        items = asm_text.message(message)
        edits.append(
            lambda text, body=body, items=items: model.with_message(
                text, body, items, font
            )
        )
        lands.append(Item(f"Message {titles[body]}", "text changed"))
    for slot, found in enumerate(theirs.messages):
        subject = f"Message slot ${slot:03X}"
        if isinstance(found, str):
            skipped.append(Item(subject, f"cannot be read: {found}"))
            continue
        if found in unshown:
            skipped.append(Item(subject, f"not imported: {unshown[found]}"))
            continue
        if found is not None and found not in given:
            kept = final.get(now[slot]) == held.get(now[slot])
            if not kept:
                unchecked.append(subject)
            skipped.append(
                Item(
                    subject,
                    "not imported: the image shows more different messages than "
                    "the project has bodies, and the editor does not add one; "
                    + (
                        "it keeps its message"
                        if kept
                        else "its body takes another slot's message"
                    ),
                )
            )
            continue
        body = None if found is None else given[found]
        if body == now[slot] or (found is not None and final.get(now[slot]) == found):
            continue
        if body is None:
            edits.append(
                lambda text, slot=slot: asm_text.pointer_rewritten(
                    text, asm_text.MESSAGE_POINTERS, slot, None
                )
            )
            lands.append(Item(subject, "holds $0000"))
            continue
        target = None if body == model.EMPTY else body
        edits.append(
            lambda text, slot=slot, target=target: model.with_slot(text, slot, target)
        )
        lands.append(Item(subject, f"shows {titles[body]}"))
    return _Part(lands, skipped, edits, unchecked)


# -- bodies a slot names ------------------------------------------------------------


def _by_body(
    slots: Sequence[str],
    found: Sequence[strings_read.Entry],
    held: Callable[[str], bytes],
    subject: Callable[[int], str],
    write: Callable[[str, str, bytes], str],
    fixed: frozenset[str] = frozenset(),
    refuse: Callable[[bytes], str] = lambda _: "",
    fits: Callable[[Mapping[str, bytes]], Mapping[str, str]] | None = None,
) -> _Part:
    """Each body ``slots`` name, made what the first of its slots shows in
    ``found``; the slots that show other text, text ``refuse`` gives a
    reason for, and those of a ``fixed`` body, skipped: one of a ``fixed``
    body that cannot be read without a word. ``fits``, given the text each
    changed body would take, names the bodies whose text its room cannot
    hold, and why: their slots are skipped. A slot skipped on a body that
    takes another slot's text shows that text."""
    bodies: dict[str, list[int]] = {}
    for slot, label in enumerate(slots):
        bodies.setdefault(label, []).append(slot)
    decided: list[
        tuple[str, bytes, bytes | None, list[int], list[tuple[int, str]]]
    ] = []
    for label, shown in bodies.items():
        now = held(label)
        wanted: bytes | None = None
        landing: list[int] = []
        left: list[tuple[int, str]] = []
        for slot in shown:
            text = found[slot]
            if label in fixed:
                # No text there is no loss: the game shows no such slot.
                if not isinstance(text, str) and text != now:
                    left.append((slot, "not imported: the editor never edits it"))
            elif isinstance(text, str):
                left.append((slot, f"cannot be read: {text}"))
            elif text != now and (reason := refuse(text)):
                left.append((slot, f"not imported: {reason}"))
            elif wanted is None or text == wanted:
                wanted = text
                landing.append(slot)
            else:
                left.append(
                    (
                        slot,
                        "not imported: it shares its body with another slot in "
                        "the project, and the editor does not re-point it",
                    )
                )
        decided.append((label, now, wanted, landing, left))
    over: Mapping[str, str] = {}
    if fits is not None:
        over = fits(
            {
                label: wanted
                for label, now, wanted, _landing, _left in decided
                if wanted is not None and wanted != now
            }
        )
    lands: list[Item] = []
    skipped: list[Item] = []
    edits: list[Edit] = []
    unchecked: list[str] = []
    for label, now, wanted, landing, left in decided:
        if label in over:
            left = sorted(
                [*((slot, f"not imported: {over[label]}") for slot in landing), *left]
            )
            wanted, landing = None, []
        changed = wanted is not None and wanted != now
        for slot, detail in left:
            if changed:
                detail += f"; it shows {subject(landing[0])}'s text, sharing its body"
                unchecked.append(subject(slot))
            skipped.append(Item(subject(slot), detail))
        if not changed:
            continue
        edits.append(
            lambda text, label=label, wanted=wanted: write(text, label, wanted)
        )
        lands.append(Item(" and ".join(subject(slot) for slot in landing), "changed"))
    return _Part(lands, skipped, edits, unchecked)


def _names(theirs: Strings, text: str, font: Font) -> _Part:
    slots = [entry.target for entry in asm_text.pointers(text, asm_text.NAME_POINTERS)]
    sentinel = asm_text.body(text, asm_text.NAME_SENTINEL, font.table)
    return _by_body(
        slots,  # type: ignore[arg-type]
        theirs.names,
        lambda label: asm_text.body(text, label, font.table).data,
        lambda slot: f"Level name {slot_label(slot)}",
        lambda text, label, data: model.with_name(
            text, label, asm_text.level_name(data), font
        ),
        frozenset(sentinel.labels),
    )


def _fixed(
    kind: FixedKind | RoomsKind, font: Font, decode
) -> Callable[[str, str, bytes], str]:
    return lambda text, label, data: kind.with_body(text, label, decode(data), font)


def _refuse(decode, markup, parse) -> Callable[[bytes], str]:
    return lambda data: _refused(data, decode, markup, parse)


def _body(text: str, label: str, font: Font, kind: FixedKind | RoomsKind) -> bytes:
    return asm_text.body(text, label, font.table, kind.document.as_posix()).data


def _credits(theirs: Strings, text: str, font: Font, bank: str) -> _Part:
    slots = [
        entry.target for entry in asm_text.pointers(bank, scene_text.CREDITS_PAGES)
    ]
    return _by_body(
        slots,  # type: ignore[arg-type]
        theirs.credits,
        lambda label: _body(text, label, font, CREDITS),
        lambda slot: f"Credits slot {slot}",
        _fixed(CREDITS, font, scene_text.credits_page),
        refuse=_refuse(
            scene_text.credits_page,
            lambda lines: strings_scenes.credits_markup(lines, font),
            lambda markup: strings_scenes.parse_credits(markup, font),
        ),
    )


def _ending(theirs: Strings, text: str, font: Font) -> _Part:
    return _by_body(
        [scene_text.ENDING],
        [theirs.ending],
        lambda label: _body(text, label, font, ENDING),
        lambda _: "Ending text",
        _fixed(ENDING, font, scene_text.ending),
        refuse=_refuse(
            scene_text.ending,
            lambda items: strings_scenes.ending_markup(items, font.codec),
            lambda markup: strings_scenes.parse_ending(markup, font),
        ),
    )


def _intro(theirs: Strings, text: str, font: Font, bank: str) -> _Part:
    if isinstance(theirs.intro, str):
        return _Part(
            [], [Item(strings_read.INTRO_STORY, f"cannot be read: {theirs.intro}")], []
        )
    pages = strings_read.intro_pages(theirs.intro)
    held = scene_text.intro_pages(bank)
    shape = [len(page) for page in pages]
    if shape != [len(page) for page in held]:
        return _Part(
            [],
            [
                Item(
                    strings_read.INTRO_STORY,
                    f"not imported: its timeline runs pages of "
                    f"{_counts(shape)} bodies where the project's runs "
                    f"{_counts([len(page) for page in held])}, and the editor "
                    f"does not edit the timeline",
                )
            ],
            [],
        )
    places = [
        (number, index)
        for number, page in enumerate(held, 1)
        for index in range(1, len(page) + 1)
    ]
    return _by_body(
        [label for page in held for label in page],
        [entry for page in pages for entry in page],
        lambda label: _body(text, label, font, INTRO),
        lambda at: strings_read.intro_subject(*places[at]),
        _fixed(INTRO, font, scene_text.intro),
        refuse=_refuse(
            scene_text.intro,
            lambda items: strings_scenes.intro_markup(items, font.codec),
            lambda markup: strings_scenes.parse_intro(markup, font),
        ),
    )


def _fits(kind: RoomsKind, text: str, font: Font):
    """What :func:`_by_body`'s ``fits`` asks of ``kind``'s rooms in
    ``text``: a room that cannot hold its changed bodies' text skips the
    text of its grown bodies, the last first, until it can."""
    reading = kind.read({kind.document: text}, font)

    def fits(wanted: Mapping[str, bytes]) -> dict[str, str]:
        over: dict[str, str] = {}
        for room in reading.rooms:
            sizes = {
                key: len(wanted[key]) if key in wanted else reading.sizes[key]
                for key in room.keys
            }
            for key in reversed(room.keys):
                total = sum(sizes.values())
                if total <= room.size:
                    break
                if sizes[key] > reading.sizes[key]:
                    over[key] = (
                        f"the cartridge has {room.size:,} bytes for "
                        f"{room.what[:1].lower()}{room.what[1:]}, and with it they "
                        f"would take {total:,}"
                    )
                    sizes[key] = reading.sizes[key]
        return over

    return fits


def _menus(theirs: Strings, text: str, font: Font) -> _Part:
    where = FILE_SELECT.document.as_posix()

    def key(label: str) -> str:
        return asm_text.body(text, label, font.table, where).labels[0]

    refuse = _refuse(
        screen_text.menu_text,
        lambda items: strings_screens.menu_markup(items, font.codec),
        lambda markup: strings_screens.parse_menu(markup, font),
    )
    fits = _fits(FILE_SELECT, text, font)
    parts = [
        _by_body(
            [key(one.target) for one in asm_text.pointers(text, table)],  # type: ignore[arg-type]
            found,
            lambda label: _body(text, label, font, FILE_SELECT),
            subject,
            _fixed(FILE_SELECT, font, screen_text.menu_text),
            refuse=refuse,
            fits=fits,
        )
        for table, found, subject in (
            (screen_text.TITLE_POINTERS, theirs.titles, strings_read.title_subject),
            (screen_text.PROMPT_POINTERS, theirs.prompts, strings_read.prompt_subject),
        )
    ]
    return _Part(
        *(
            [item for part in parts for item in getattr(part, name)]
            for name in ("lands", "skipped", "edits", "unchecked")
        )
    )


def _boot(theirs: Strings, text: str, font: Font) -> _Part:
    return _by_body(
        screen_text.BOOT_BODIES,
        theirs.boot,
        lambda label: _body(text, label, font, BOOT_SCREENS),
        lambda slot: strings_read.BOOT_SUBJECTS[slot],
        _fixed(BOOT_SCREENS, font, scene_text.intro),
        refuse=_refuse(
            scene_text.intro,
            lambda items: strings_scenes.intro_markup(items, font.codec),
            lambda markup: strings_scenes.parse_intro(markup, font),
        ),
        fits=_fits(BOOT_SCREENS, text, font),
    )


def _score_rows(theirs: Strings, text: str, font: Font) -> _Part:
    rows = screen_text.SCORE_ROWS
    return _by_body(
        [row.label for row in rows],
        theirs.score_rows,
        lambda label: _body(text, label, font, SCORE_ROWS),
        lambda slot: strings_read.score_subject(rows[slot]),
        _fixed(SCORE_ROWS, font, bytes),
    )


def _counts(shape: Sequence[int]) -> str:
    return ", ".join(map(str, shape))


# -- the kind --------------------------------------------------------------------------

#: Each document, the bank file whose text its parts read beside it (the
#: intro's timeline, the credits' page table) and never write, what plans
#: it, in the order a plan lists them, and whether its text landing asks for
#: Expandable strings: the kinds that stay in their banks' rooms do not.
_PARTS = (
    (model.DOCUMENT, None, (_messages, _names), True),
    (INTRO.document, INTRO.bank, (_intro,), True),
    (ENDING.document, None, (_ending,), True),
    (CREDITS.document, CREDITS.bank, (_credits,), True),
    (FILE_SELECT.document, None, (_menus,), False),
    (BOOT_SCREENS.document, None, (_boot,), False),
    (SCORE_ROWS.document, None, (_score_rows,), False),
)


class StringsKind:
    """The text of the Strings window, by slot."""

    id = "strings"
    title = "Strings"

    def read(self, rom: Rom) -> Reading:
        return strings_read.read(rom)

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        content = theirs.content
        assert isinstance(content, Strings) and isinstance(stock.content, Strings)
        font = read_font(view.read_file)
        lands: list[Item] = []
        put_back: list[Item] = []
        skipped: list[Item] = []
        unchecked: list[str] = []
        edits: dict[Path, list[Edit]] = {}
        made: dict[Path, str] = {}
        own: set[Path] = set()
        # The image's text lands where it needs Expandable strings, not only
        # the cartridge's put back.
        landing = False
        for document, bank, parts, expands in _PARTS:
            text = view.read_file(document).decode("utf-8")
            beside = (
                {} if bank is None else {"bank": view.read_file(bank).decode("utf-8")}
            )
            steps: list[Edit] = []
            # The project's text made the cartridge's, then the image's.
            for shown, back in ((stock.content, True), (content, False)):
                for part in parts:
                    found = part(shown, _made(text, steps), font, **beside)
                    if back:
                        if found.skipped:
                            raise ValueError(
                                f"the original game's text cannot be put back in "
                                f"{document.as_posix()}: {found.skipped[0].subject}: "
                                f"{found.skipped[0].detail}"
                            )
                        put_back += found.lands
                        own |= {document} if found.edits else set()
                    else:
                        lands += found.lands
                        landing |= expands and bool(found.lands)
                        skipped += found.skipped
                        unchecked += found.unchecked
                    steps += found.edits
            if steps:
                edits[document] = steps
                made[document] = _made(text, steps)
        landed = {item.subject for item in lands}
        lands += [
            Item(one.subject, PUT_BACK) for one in put_back if one.subject not in landed
        ]
        features, problems = _room(view, made, font, landing)
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=tuple(
                path
                for path in made
                if path in own
                and view.holds(path)
                and made[path] != view.read_file(path).decode("utf-8")
            ),
            features=features,
            problems=problems,
            payload=Payload(edits, frozenset(unchecked)),
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        payload: Payload = plan.payload  # type: ignore[assignment]
        for document, steps in payload.edits.items():
            text = workspace.read_file(document).decode("utf-8")
            put(workspace, document, _made(text, steps).encode("utf-8"))

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        # What the plan skipped is the cartridge's, unless it shows another
        # slot's text.
        assert isinstance(theirs, Strings) and isinstance(built, Strings)
        assert isinstance(stock, Strings)
        payload: Payload = plan.payload  # type: ignore[assignment]
        return strings_read.compare(
            theirs,
            stock,
            built,
            {item.subject for item in plan.skipped},
            payload.unchecked,
        )


def _room(
    view: WorkspaceView, made: Mapping[Path, str], font: Font, landing: bool
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Expandable strings, when the image's text is ``landing`` and the
    project has it off, and why the text would not fit with it on."""
    if not made:
        return (), ()
    project = view.project
    texts = {
        home: made.get(path) or view.read_file(path).decode("utf-8")
        for home, path in (
            (strings_layout.INTRO, INTRO.document),
            (strings_layout.ENDING, ENDING.document),
            (strings_layout.CREDITS, CREDITS.document),
        )
    }
    sizes = strings_layout.Sizes(
        *(
            tuple(
                len(body.data)
                for body in strings_layout.bodies(texts[home], home, font.table)
            )
            for home in strings_layout.HOMES
        )
    )
    homes = {
        kind.home.name: strings_layout.home_room(
            view.read_file(kind.bank).decode("utf-8"), kind.home
        )
        for kind in (INTRO, ENDING, CREDITS)
    }
    levels = read_level_data(project, fill_cold=True)
    features: tuple[str, ...] = ()
    if levels.scenes is None and landing:
        features = (EXPANDABLE_STRINGS.id,)
        levels = replace(levels, scenes=read_scene_data(project))
    pending = {
        **view.changes,
        **{path: text.encode("utf-8") for path, text in made.items()},
    }
    rooms = strings_budget.rooms(levels, pending)
    bank = made.get(model.DOCUMENT) or view.read_file(model.DOCUMENT).decode("utf-8")
    problems = rooms.shared_budget(
        rooms.shared_used(asm_text.block_size(bank))
    ).problems
    if levels.scenes is not None:
        found = rooms.credits_budget(
            sizes.credits, homes[strings_layout.CREDITS.name], CREDITS.what
        )
        problems += found.problems
    return features, tuple(problems)


STRINGS = StringsKind()
