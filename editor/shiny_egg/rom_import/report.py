"""What a person reads of a ROM import: each kind's plan counted in a line
and its items grouped, the changes no kind imports, and what the check of
the build found.

A plan can be long -- a hack changes hundreds of levels, the changes no kind
imports lie at thousands of places -- so it is said as :class:`Section` values of
:class:`Entry` lines, items sharing a detail grouped under one entry, for a
window to show on demand.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from shiny_egg.rom_import.importer import ImportPlan, KindResult, Unclaimed, Verified
from shiny_egg.rom_import.kind import Item
from shiny_egg.wording import plural, quantity
from yi_tools.features import MSU1_MUSIC, feature
from yi_tools.foreign import Holding


@dataclass(frozen=True)
class Entry:
    """A line, and the lines under it."""

    text: str
    lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class Section:
    """A titled list of entries."""

    title: str
    entries: tuple[Entry, ...]
    #: What must not be missed: the project's own files replaced, or why a
    #: kind cannot be imported.
    alarm: bool = False


def grouped(items: Iterable[Item]) -> tuple[Entry, ...]:
    """``items`` by detail, in the order each detail first comes: one item
    is a line, several sharing a detail are one entry over their subjects."""
    by_detail: dict[str, list[str]] = {}
    for item in items:
        by_detail.setdefault(item.detail, []).append(item.subject)
    return tuple(
        Entry(f"{subjects[0]}: {detail}")
        if len(subjects) == 1
        else Entry(f"{detail}: {len(subjects)}", tuple(subjects))
        for detail, subjects in by_detail.items()
    )


def _listed(names: list[str]) -> str:
    return " and ".join(", ".join(names).rsplit(", ", 1))


def built_with(plan: ImportPlan) -> str:
    """The features of this editor the image was built with, in a line, those
    whose data cannot be read apart; ``""`` for an image with none."""
    held, partly = (
        [one.feature.name for one in plan.identified if one.state is state]
        for state in (Holding.HELD, Holding.PARTLY)
    )
    said = []
    if held:
        said.append(f"Built with {_listed(held)}.")
    if partly:
        said.append(
            "Not imported, as another version of the editor built it or only part "
            f"of it is there: {_listed(partly)}."
        )
    return " ".join(said)


def tracks_left(plan: ImportPlan) -> str:
    """The line saying an image built with MSU-1 music keeps its tracks: no
    kind imports a recording; ``""`` for an image without it."""
    if not any(
        one.feature.id == MSU1_MUSIC.id and one.state is not Holding.NONE
        for one in plan.identified
    ):
        return ""
    return (
        f"Not imported: {MSU1_MUSIC.name}'s tracks, the .pcm files beside the "
        "ROM; add each recording in Project > Audio"
    )


#: Under a kind that cannot be imported: what that leaves the project.
LEFT_AS_IT_IS = "Nothing of this kind is imported: the project's own is left as it is."


def skipped_title(count: int) -> str:
    """The title over what a plan skips, which the project holds as the
    cartridge has it."""
    return f"Not imported, kept as in the original game: {count}"


def blocked(result: KindResult) -> str:
    """Why ``result``'s kind cannot be imported; ``""`` when it can."""
    if result.plan is None:
        return result.failure
    return " ".join(result.plan.problems)


def summary(result: KindResult) -> str:
    """``result``'s plan in one line of counts."""
    plan = result.plan
    reason = blocked(result)
    if plan is None or reason:
        return f"cannot be imported: {reason}"
    if plan.empty:
        return "nothing to import"
    parts = []
    if plan.lands:
        parts.append(f"{len(plan.lands)} to import")
    if plan.replaces:
        parts.append(f"replaces {_own(len(plan.replaces))}")
    if plan.features:
        parts.append(f"switches on {_features(plan.features)}")
    if plan.skipped:
        parts.append(f"{len(plan.skipped)} not imported")
    return ", ".join(parts)


def sections(result: KindResult) -> tuple[Section, ...]:
    """``result``'s plan line by line: what it imports, the project's own
    files it replaces, the features it switches on, what it leaves out, and
    its problems."""
    plan = result.plan
    if plan is None:
        return (
            Section(
                "Cannot be imported",
                (Entry(result.failure), Entry(LEFT_AS_IT_IS)),
                alarm=True,
            ),
        )
    found = []
    if plan.lands:
        found.append(Section(f"To import: {len(plan.lands)}", grouped(plan.lands)))
    if plan.replaces:
        found.append(
            Section(
                f"Replaces {_own(len(plan.replaces))}",
                tuple(Entry(path.as_posix()) for path in plan.replaces),
                alarm=True,
            )
        )
    if plan.features:
        found.append(
            Section(
                "Switches on",
                tuple(Entry(feature(one).name) for one in plan.features),
            )
        )
    if plan.skipped:
        found.append(Section(skipped_title(len(plan.skipped)), grouped(plan.skipped)))
    if plan.problems:
        found.append(
            Section(
                "Cannot be imported",
                (*(Entry(one) for one in plan.problems), Entry(LEFT_AS_IT_IS)),
                alarm=True,
            )
        )
    return tuple(found)


def replaced(plan: ImportPlan) -> int:
    """How many of the project's own files the kinds still on replace."""
    return sum(len(result.plan.replaces) for result in plan.applied if result.plan)


def unclaimed_summary(unclaimed: Unclaimed) -> str:
    """The changes no kind imports inside the stock size, counted; ``""``
    for none."""
    if not unclaimed.spans:
        return ""
    runs = len(unclaimed.spans)
    return (
        f"{unclaimed.size:,} {plural(unclaimed.size, 'byte')} in "
        f"{runs:,} {plural(runs, 'run')} at "
        f"{quantity(len(unclaimed.places), 'place')}"
    )


def places(unclaimed: Unclaimed) -> tuple[Entry, ...]:
    """Where those changes are, by the label at or below each run."""
    return tuple(
        Entry(f"{place.subject}: {place.detail}") for place in unclaimed.places
    )


def beyond_summary(unclaimed: Unclaimed) -> str:
    """The changed bytes past the stock cartridge's size, counted; ``""``
    for none."""
    if not unclaimed.beyond:
        return ""
    size = sum(end - start for start, end in unclaimed.beyond)
    runs = len(unclaimed.beyond)
    return (
        f"{size:,} {plural(size, 'byte')} in {runs:,} {plural(runs, 'run')} "
        f"past the original game's size"
    )


def beyond(unclaimed: Unclaimed) -> tuple[Entry, ...]:
    """Each run past the stock size, by image offset."""
    return tuple(
        Entry(f"${start:06X}-${end - 1:06X}: {_bytes(end - start)}")
        for start, end in unclaimed.beyond
    )


def verdict(found: Verified) -> Section:
    """One kind of a build against what the import made the project hold:
    verified, or what differs; then what its plan did not import."""
    title = found.kind.title
    skipped = ()
    if found.skipped:
        skipped = (
            Entry(
                skipped_title(len(found.skipped)),
                tuple(f"{item.subject}: {item.detail}" for item in found.skipped),
            ),
        )
    if found.failure:
        return Section(
            f"{title}: the built cartridge could not be read",
            (Entry(found.failure), *skipped),
            True,
        )
    if found.ok:
        return Section(f"{title}: verified", skipped)
    count = len(found.differences)
    return Section(
        f"{title}: {count} {plural(count, 'difference')} from the import",
        (*(Entry(line) for line in found.differences), *skipped),
        alarm=True,
    )


def _bytes(count: int) -> str:
    return f"{count:,} {plural(count, 'byte')}"


def _own(count: int) -> str:
    return f"{count} of the project's own files"


def _features(ids: Iterable[str]) -> str:
    return " and ".join(feature(one).name for one in ids)
