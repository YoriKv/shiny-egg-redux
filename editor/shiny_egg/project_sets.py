"""A project's song sets, as Project > Audio makes and edits them: the
added songs, one of them an MSU-1 track at most, that load together in one
sound set, each filling a slot of a template
(:class:`yi_tools.custom_songs.SongSet`, ``music/<id>.set.json``).

:func:`shiny_egg.project_audio.listed_sets` reads them and
:func:`~shiny_egg.project_audio.set_trial` places one; here are the rest: a
new set's id and its refusals (:func:`new_set`), a set checked against the
songs and written (:func:`check_set`, :func:`save_set`), the choices a slot
offers (:func:`slot_choices`) and a slot changed (:func:`with_slot`), the
slot a music ID starts (:func:`entry_slot`, :func:`slot_of_track`), where a
song plays (:func:`used_by`, :func:`plays_in`), and the words the window
says them in. Every template comes from
:data:`~yi_tools.custom_songs.TEMPLATES`: nothing here names one.

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from shiny_egg.audio import game_mode, set_id, settings_text
from shiny_egg.project import Project
from shiny_egg.project_audio import (
    TRACK_TYPE,
    built_echo,
    built_total,
    free_id,
    listed_sets,
    songs_by_id,
)
from shiny_egg.wording import and_list
from yi_tools import audio, audio_songs
from yi_tools.audio_layout import breakdown
from yi_tools.custom_songs import (
    KEPT,
    SET_SUFFIX,
    TEMPLATES,
    CustomSong,
    CustomSongError,
    Slot,
    SongSet,
    checked,
    only_track,
    parse_set,
    set_text,
    spelled,
    track_slot,
    write_set,
)
from yi_tools.song_names import song_name

# --- Files ------------------------------------------------------------------------


def check_set(project: Project, group: SongSet) -> None:
    """Refuse by name a ``group`` whose slots name no song of ``project`` or a
    track it cannot play (:func:`yi_tools.custom_songs.checked`)."""
    checked(songs_by_id(project).values(), (group,))


def save_set(project: Project, group: SongSet) -> Path:
    """Write ``group``'s file, refused by name where it could not be read
    back."""
    parse_set(Path(group.filename), set_text(group))
    project.music_dir.mkdir(parents=True, exist_ok=True)
    return write_set(project.music_dir, group)


def remove_set(project: Project, filename: str) -> None:
    """Delete the song set file ``filename``; its songs stay."""
    (project.music_dir / filename).unlink()


def new_set(
    project: Project, name: str, template: str, slots: Mapping[str, str]
) -> SongSet:
    """A song set named ``name`` on ``template`` with ``slots``, for no music
    ID, its id made of its name as a song's is of its file (letters, digits,
    ``-`` and ``_``) and one no set has. Refused by name for an empty name,
    one another song set has, and on a template that serves one thing of
    the game alone (:attr:`~yi_tools.custom_songs.Template.bound`), a second
    set, or one whose setting a level header names and a song set plays for
    already."""
    name = name.strip()
    if not name:
        raise CustomSongError("a song set needs a name")
    held = [row.group for row in listed_sets(project) if row.group is not None]
    if any(group.name == name for group in held):
        raise CustomSongError(f"the project has a song set named {name} already")
    shape = TEMPLATES[template]
    other = next((one for one in held if one.template == template), None)
    if shape.bound and other is not None:
        raise CustomSongError(
            f"the song set {other.name} is on the {shape.name} template already, "
            f"which plays one song set for {shape.serves}"
        )
    holder = next((one for one in held if shape.setting in one.settings), None)
    if shape.bound and holder is not None:
        raise CustomSongError(
            f"{holder.name} plays for music ID {spelled(shape.setting)}, which "
            f"a song set on the {shape.name} template takes: choose something "
            "else for that music ID in the Music IDs tab first"
        )
    files = project.music_dir.glob(f"*{SET_SUFFIX}")
    taken = {path.name[: -len(SET_SUFFIX)] for path in files}
    return SongSet(free_id(name, "set", taken), name, template, (), dict(slots))


# --- Slots --------------------------------------------------------------------------


def slot_value(group: SongSet, slot: Slot) -> str | None:
    """What ``group`` gives ``slot``: a song's id, ``"=<key>"`` or
    :data:`~yi_tools.custom_songs.KEPT`, its template's default where the
    file leaves it out; ``None`` for a required slot left out."""
    return group.slots.get(slot.key, slot.default)


def with_slot(group: SongSet, key: str, value: str) -> SongSet:
    """``group`` with slot ``key`` playing ``value``, left out of the file
    where that is its template's default, the slots in template order; a slot
    that names no song itself has no echo."""
    template = TEMPLATES[group.template]
    slots = dict(group.slots)
    if value == template.slot(key).default:
        slots.pop(key, None)
    else:
        slots[key] = value
    return replace(
        group,
        slots={one.key: slots[one.key] for one in template.slots if one.key in slots},
        echo={k: echo for k, echo in group.echo.items() if names_song(slots.get(k))},
    )


def names_song(value: str | None) -> bool:
    """Whether a slot's ``value`` names a song itself, whose echo the slot
    chooses: no other slot's song, and no stock one."""
    return value is not None and not value.startswith("=") and value != KEPT


@dataclass(frozen=True)
class SlotChoice:
    """One item of a slot's dropdown."""

    #: A song's id, ``"=<key>"``, or :data:`~yi_tools.custom_songs.KEPT`.
    value: str
    text: str
    #: Why it cannot be chosen; ``None`` when it can.
    refused: str | None = None


def song_choices(template: str, songs: Sequence[CustomSong]) -> list[SlotChoice]:
    """Each of ``songs`` by name, as a slot of ``template`` offers it: a track
    said to be one, and refused where the template serves one thing of the
    game alone."""
    shape = TEMPLATES[template]
    refused = (
        f"A song set on the {shape.name} template plays AddmusicK songs alone."
        if shape.bound
        else None
    )
    return [
        SlotChoice(song.id, f"{song.name} ({TRACK_TYPE})", refused)
        if song.track
        else SlotChoice(song.id, song.name)
        for song in sorted(songs, key=lambda one: one.name.casefold())
    ]


def slot_choices(
    group: SongSet, slot: Slot, songs: Sequence[CustomSong], kept: str
) -> list[SlotChoice]:
    """What ``slot`` of ``group`` may play: each of ``songs``
    (:func:`song_choices`); for a slot that is not required, "Same as" each
    other slot, refused where the two would play each other's song, but for
    the default of a slot of a set of a track alone, which is the stock song
    (:func:`yi_tools.custom_songs.only_track`); and for a slot whose default
    keeps the stock song, ``kept``, what plays then (:func:`kept_text`). A
    song the slot names that ``songs`` lacks comes first, said to be
    missing."""
    found = song_choices(group.template, songs)
    alone = only_track(group, {song.id: song for song in songs})
    value = slot_value(group, slot)
    if names_song(value) and value not in {one.value for one in found}:
        found.insert(0, SlotChoice(value, f"{value} (missing)", MISSING_TIP))
    if slot.default is None:
        return found
    for other in TEMPLATES[group.template].slots:
        if other.key == slot.key:
            continue
        alias = f"={other.key}"
        try:
            with_slot(group, slot.key, alias).cast()
        except ValueError:
            refused = f"{other.name} plays the same song as this slot already."
        else:
            refused = None
        stock = alone and alias == slot.default
        text = STOCK_SONG if stock else f"Same as {other.name}"
        found.append(SlotChoice(alias, text, refused))
    if slot.default == KEPT:
        found.append(SlotChoice(KEPT, kept))
    return found


#: On a slot's item for a song the music folder lacks.
MISSING_TIP = "The project has no song by this name: choose another."
#: The default of the slots a set of a track alone leaves out.
STOCK_SONG = "Stock song"


def kept_text(slot: Slot, template: str, tables) -> str:
    """What a slot of ``template`` that keeps its stock song plays: the song
    the template's route leaves at its song ID before its set loads
    (:attr:`~yi_tools.custom_songs.Template.before`), with what sent it, a
    game mode or a music ID; named where ``tables``, the last build's
    (``None`` for none), name it."""
    sent = TEMPLATES[template].before[-1]
    named = None
    if tables is not None:
        aram, uploads = audio.residency(tables, TEMPLATES[template].before)
        block = aram.writer[aram.addresses.song_pointer_at(slot.song_id)]
        if block is not None:
            named = song_name(block, slot.song_id)
            sent = next(
                (one.setting for one in reversed(uploads) if block in one.blocks),
                sent,
            )
    source = game_mode(sent) or f"music ID {spelled(sent)}"
    if named is None:
        return f"Stock: {source}'s song {spelled(slot.song_id)}"
    return f"Stock: {named}, kept from {source}"


def slot_of_track(group: SongSet, songs: Mapping[str, CustomSong]) -> Slot | None:
    """The slot every music ID of a ``group`` of a track alone starts: the
    track's, its songs by id in ``songs``; ``None`` for any other set."""
    if not only_track(group, songs):
        return None
    return TEMPLATES[group.template].slot(track_slot(group, songs))


def entry_slot(group: SongSet, setting: int, entry_songs: bytes) -> Slot:
    """The slot of ``group``, not a set of a track alone
    (:func:`slot_of_track`), that music ID ``setting`` starts
    (:func:`yi_tools.audio_songs.entry_songs_of`), ``entry_songs`` the
    stock ``DATA_01B24B``."""
    cast = audio_songs.casting(group, entry_songs)
    ((_, starts),) = audio_songs.entry_songs_of(
        replace(group, settings=(setting,)), cast, entry_songs
    )
    return next(
        one.slot for one in cast if one.song_id == starts and one.song is not None
    )


# --- Words --------------------------------------------------------------------------


def music_ids_text(group: SongSet) -> str:
    """A song set's Music IDs cell: ``$03, $08``; for one on a template
    that serves one thing of the game alone, what it plays for."""
    template = TEMPLATES[group.template]
    if template.bound:
        return f"For {template.serves}"
    return settings_text(group.settings)


def _slots_naming(group: SongSet, song: CustomSong) -> list[str]:
    """The slots of ``group`` that name ``song``, by name."""
    return [
        one.name
        for one in TEMPLATES[group.template].slots
        if group.slots.get(one.key) == song.id
    ]


def used_by(sets: Sequence[SongSet], song: CustomSong) -> str:
    """The song sets of ``sets`` that play ``song``, with the slots, as a
    list cell: ``Castle (Boss room and Boss fight), Theme``, a template's
    only slot left out; ``""`` for none."""
    found = []
    for group in sets:
        names = _slots_naming(group, song)
        if names:
            only = len(TEMPLATES[group.template].slots) == 1
            found.append(group.name if only else f"{group.name} ({and_list(names)})")
    return ", ".join(found)


def plays_in(sets: Sequence[SongSet], song: CustomSong) -> list[str]:
    """Where ``song`` plays among ``sets``, a line for each that names it:
    ``Plays in the song set Castle as Boss room and Boss fight.``, a set on
    a bound template saying what it is for, a template's only slot left
    out."""
    found = []
    for group in sets:
        names = _slots_naming(group, song)
        if names:
            template = TEMPLATES[group.template]
            slots = "" if len(template.slots) == 1 else f" as {and_list(names)}"
            serves = f", for {template.serves}" if template.bound else ""
            found.append(f"Plays in the song set {group.name}{slots}{serves}.")
    return found


def naming(sets: Sequence[SongSet], song: CustomSong) -> SongSet | None:
    """The first of ``sets`` whose slots name ``song``; ``None`` for none."""
    return next((group for group in sets if song.id in group.slots.values()), None)


def built_set_line(name: str, built: dict, names: Mapping[str, str]) -> str:
    """A built song set's line on the Audio Memory tab, from what its build
    recorded (:func:`shiny_egg.project_audio.built_sets`): the audio memory
    it takes, its echo buffer's too, of what its own sound set leaves free, and
    each song's share, ``names`` naming them by id. A sample two songs play
    counts once in the whole."""
    each = ", ".join(
        f"{names.get(one['id'], one['id'])} "
        f"({breakdown(one['sequence'], one['samples'])})"
        for one in built["songs"]
    )
    song = sum(one["sequence"] for one in built["songs"])
    parts = breakdown(song, built["used"] - song, built_echo(built))
    return (
        f"{name} (song set): {built_total(built):,} bytes of audio memory "
        f"({parts}), of {built['room']:,} free in its sound set, Set ID "
        f"{set_id(built['row'])}. Its songs: {each}."
    )
