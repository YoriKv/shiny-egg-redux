"""A level's nickname where the editor shows one: the person's own name for
it, kept in ``project.json`` (:meth:`~shiny_egg.project.Project.set_nickname`),
over the stage map's name.

The tab's name and tooltip read it (:func:`short_name`, :func:`long_name`),
as do the window's title, the Test window's title and its external run's
messages, the Palettes window's level, the Search rows, Level > Revert
Level's question, a duplicate's target picker and question, an undo step
refused for a level changed since, Level > Statistics' level, the Exits
Map's titles and heading, and the current level offered as a color source
(:func:`shiny_egg.ui.level_current.level_current`); so
does every sentence and label that names an exit's destination or a warp's source
(:class:`LevelNames`): the canvas's exit labels, arrival markers and status
bar, the Exits Map's hover, Properties' exit, arrival and landmark rows, and
an undo step's landing; the level picker's rows and search
(:func:`id_label`, :func:`nicknamed`), Project > Patches' level targets
(:func:`id_label`) and the World Map window's level combos
(:func:`with_nickname`), and Level > Statistics' levels of a stage
(:func:`level_name`). Everything else names a level as the stage map does: the
Levels window's Stage column, beside its own Nickname column, among them.
Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from shiny_egg.levels import label
from shiny_egg.stages import Stage, StageMap
from shiny_egg.text_search import holds_words

#: Each nicknamed level's nickname, by level.
type Nicknames = Mapping[int, str]


def short_name(stage_map: StageMap, nicknames: Nicknames, level: int) -> str:
    """``level``'s nickname, or its short name in ``stage_map``."""
    return nicknames.get(level) or stage_map.short_name(level)


def level_name(stage: Stage, nicknames: Nicknames, level: int) -> str:
    """``level``'s nickname, or its name as a level of ``stage``
    (:meth:`Stage.level_name`): Level > Statistics' name for a level in a
    stage's section."""
    return nicknames.get(level) or stage.level_name(level)


def long_name(stage_map: StageMap, nicknames: Nicknames, level: int) -> str:
    """``level``'s long name in ``stage_map``, its nickname before it when
    it has one."""
    return nickname_before(nicknames, level, stage_map.long_name(level))


def heading(stage_map: StageMap, nicknames: Nicknames, level: int) -> str:
    """A window's heading for ``level`` (:meth:`StageMap.heading`), its
    nickname before it when it has one."""
    return nickname_before(nicknames, level, stage_map.heading(level))


def nickname_before(nicknames: Nicknames, id: int, name: str) -> str:
    """``name`` with the nickname of ``id``, a level or a BG scroll setting,
    before it, when it has one: ``Ice cave - 1-1 #2``."""
    held = nicknames.get(id)
    return f"{held} - {name}" if held else name


@dataclass(frozen=True)
class LevelNames:
    """A level's names as the editor shows them: ``stage_map``'s, with the
    ``nicknames`` over them. Equal to another of the same map and
    nicknames, so a holder sees a change by comparing."""

    stage_map: StageMap = StageMap()
    nicknames: Nicknames = field(default_factory=dict)

    def short(self, level: int) -> str:
        """As :func:`short_name` names ``level``."""
        return short_name(self.stage_map, self.nicknames, level)

    def brief(self, level: int) -> str:
        """:meth:`StageMap.brief_name`: a label with too little room for a
        name has none for a nickname either."""
        return self.stage_map.brief_name(level)


def with_nickname(text: str, nicknames: Nicknames, level: int) -> str:
    """``text``, which names ``level``, with its nickname after it when it
    has one: ``1-1 #2 $3A  Ice cave``."""
    held = nicknames.get(level)
    return f"{text}  {held}" if held else text


def id_label(nicknames: Nicknames, level: int) -> str:
    """``level``'s ID, its nickname after it when it has one: ``$3A  Ice
    cave``."""
    return with_nickname(label(level), nicknames, level)


def nicknamed(nicknames: Nicknames, text: str) -> list[int]:
    """The levels whose nickname holds every word of ``text``, case ignored,
    in level order; none for a blank ``text``."""
    if not text.split():
        return []
    return sorted(level for level, name in nicknames.items() if holds_words(name, text))
