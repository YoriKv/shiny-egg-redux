"""The colors each boss's own code loads, a :class:`Boss` a fight in the
order the worlds meet them, with Kamek's own first: which runs of the
palette blob each palette is, and where in CGRAM each lands.

Read once from the routines each :class:`BossPalette` names and kept here as
data, as the animation palettes' cycles are
(:data:`shiny_egg.palette_map.CYCLES`): the routines blend, step or index
them in ways no one reader follows. The copies that are plain loops are read
from the source instead (:data:`shiny_egg.palette_map.MODE7_COPIES`,
:data:`~shiny_egg.palette_map.OWN_COPIES`), and
:func:`shiny_egg.palettes.catalogue` puts both in the boss's family.
``docs/yi/scene-palettes.md`` has the fights' palettes as the game loads
them, ``docs/editor/palettes.md`` the design.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Run:
    """``colors`` colors from ``skip`` bytes past the blob's label
    ``label``, loaded to CGRAM entry ``entry`` on; ``None`` for colors
    that go to no CGRAM entry of their own."""

    label: str
    entry: int | None
    colors: int
    skip: int = 0


@dataclass(frozen=True)
class BossPalette:
    """A palette: its title, what loads it, its rows, the routines, as
    ``Bank: label``, that name its labels, and whether its one row is a
    gradient's keyframes."""

    title: str
    selected_by: str
    runs: tuple[Run, ...]
    readers: tuple[str, ...]
    is_gradient: bool = False


@dataclass(frozen=True)
class Boss:
    name: str
    palettes: tuple[BossPalette, ...]


def _two_rows(label: str, skip: int = 0) -> tuple[Run, ...]:
    """The 31 colors a boss's loop copies to CGRAM ``$61`` on, as palettes 6
    and 7: the sixteenth lands on ``$70``, a color 0, which nothing
    shows."""
    return Run(label, 0x61, 15, skip), Run(label, 0x71, 15, skip + 0x20)


#: The colors every hit flash shares.
_FLASH = "DATA_5FA570"
#: The label the loops that count down to X 2 name, a color before it.
_FLASH_BEFORE = "DATA_5FA56E"
_AFTER_KAMEK = "Bank0C: DATA_0CE569"
_RAPHAEL_ROWS = "Bank0F: DATA_0FB21B"

KAMEK = "Kamek"
BURT = "Burt the Bashful"
SALVO = "Salvo the Slime"
BIGGER_BOO = "Bigger Boo"
ROGER = "Roger the Potted Ghost"
FROGGY = "Prince Froggy"
NAVAL_PIRANHA = "Naval Piranha"
MILDE = "Marching Milde"
HOOKBILL = "Hookbill the Koopa"
SLUGGY = "Sluggy the Unshaven"
RAPHAEL = "Raphael the Raven"
TAP_TAP = "Tap-Tap the Red Nose"
BABY_BOWSER = "Baby Bowser"

#: The giant Baby Bowser's gradient, the one a boss has.
BOWSER_SKY = "Giant Baby Bowser's sky"

BOSSES: tuple[Boss, ...] = (
    Boss(
        KAMEK,
        (
            BossPalette(
                "Kamek's spell, the boss's cycling colors",
                "Kamek's spell on a boss, a color a step through sprite palette 14",
                (Run("DATA_5FE9A8", None, 16),),
                ("Bank0C: CODE_0CE526",),
            ),
            BossPalette(
                "Kamek at the ending",
                "Kamek in the ending, after Baby Bowser's fight",
                (Run("DATA_5FF556", 0xE1, 15),),
                ("Bank03: CODE_kamek_ending_phaseA_present",),
            ),
        ),
    ),
    Boss(
        BURT,
        (
            BossPalette(
                f"{BURT}'s body",
                "Burt's fight",
                _two_rows("DATA_5FE640"),
                ("Bank06: CODE_069BD6",),
            ),
            BossPalette(
                f"{BURT}'s sprite colors",
                "Burt's fight, once Kamek has left",
                (Run("DATA_5FA5CA", 0xE1, 15),),
                (_AFTER_KAMEK,),
            ),
            BossPalette(
                f"{BURT}'s last hit",
                "the hit that beats Burt, which fades him to it",
                (
                    Run("DATA_5FE7A6", 0x61, 14),
                    Run("DATA_5FE7DA", 0xE8, 4),
                    Run("DATA_5FE7FA", 0xF8, 4),
                ),
                (
                    "Bank06: DATA_0699B8",
                    "Bank06: DATA_0699C4",
                    "Bank06: DATA_0699D0",
                ),
            ),
            BossPalette(
                f"{BURT}'s hit flash",
                "a hit on Burt, on palettes 6, 7, 14 and 15 in turn",
                (Run(_FLASH, 0x61, 15),),
                ("Bank06: DATA_06A948",),
            ),
        ),
    ),
    Boss(
        SALVO,
        (
            BossPalette(
                f"{SALVO}'s body",
                "Salvo's fight",
                (
                    Run("DATA_5FE9C6", 0x61, 14, 2),
                    Run("DATA_5FE9E2", 0x71, 14, 2),
                ),
                ("Bank06: CODE_068605",),
            ),
            BossPalette(
                "Slime Block, turning into a slime",
                "a Slime Block, which runs Salvo's code, as it turns into a "
                "slime: a row a step, the last the slime's own",
                tuple(Run("DATA_5FA1A8", 0x0C, 4, 8 * step) for step in range(4)),
                ("Bank06: CODE_0690D2",),
            ),
            BossPalette(
                f"{SALVO}'s hit flash",
                "a hit on Salvo, on palettes 6 and 7",
                (Run(_FLASH_BEFORE, 0x61, 14, 2),),
                ("Bank06: CODE_0685F2",),
            ),
        ),
    ),
    Boss(
        BIGGER_BOO,
        (
            BossPalette(
                f"{BIGGER_BOO}'s body",
                "Bigger Boo's fight",
                (
                    Run("DATA_5FE83E", 0x61, 14, 2),
                    Run("DATA_5FE85A", 0x71, 14, 2),
                ),
                ("Bank04: CODE_04BA3D",),
            ),
            BossPalette(
                f"{BIGGER_BOO}, faded",
                "Bigger Boo's fight, which fades him toward it",
                (Run("DATA_5FE878", 0x61, 14), Run("DATA_5FE894", 0x71, 14)),
                ("Bank04: CODE_04B970",),
            ),
            BossPalette(
                f"{BIGGER_BOO}'s hit flash",
                "a hit on Bigger Boo, on palettes 6 and 7",
                (Run(_FLASH_BEFORE, 0x61, 14, 2),),
                ("Bank04: CODE_04BA56",),
            ),
            BossPalette(
                f"{BIGGER_BOO} on Layer 3, faded",
                "Bigger Boo where the room's BG2 Tileset is not $16, as no stock "
                "room of his is, fading between the two",
                (Run("DATA_5FDFF4", 0x05, 2), Run("DATA_5FDFF8", 0x05, 2)),
                ("Bank04: CODE_04B4A1", "Bank04: CODE_04B942"),
            ),
        ),
    ),
    Boss(
        ROGER,
        (
            BossPalette(
                f"{ROGER}'s body",
                "Roger's fight",
                _two_rows("DATA_5FE67E"),
                ("Bank02: CODE_0284CE",),
            ),
        ),
    ),
    Boss(
        FROGGY,
        (
            BossPalette(
                f"{FROGGY}'s stomach",
                "the fight inside Prince Froggy",
                _two_rows("DATA_5FE802"),
                ("Bank02: CODE_02C8C4",),
            ),
            BossPalette(
                f"{FROGGY}'s stomach, beaten",
                "his defeat, three rows for each of the four steps it cycles "
                "through; each hit before it fades the stomach further toward "
                "the first",
                tuple(
                    run
                    for frame in range(4)
                    for run in (
                        Run("DATA_5FD94C", 0x01, 7, 14 * frame),
                        *_two_rows("DATA_5FE8B0", 62 * frame),
                    )
                ),
                ("Bank02: CODE_02CC88",),
            ),
        ),
    ),
    Boss(
        NAVAL_PIRANHA,
        (
            BossPalette(
                f"{NAVAL_PIRANHA}'s defeat",
                "Naval Piranha's defeat, a row a step",
                tuple(
                    Run(label, 0xE2, 14)
                    for label in (
                        "DATA_5FE48A",
                        "DATA_5FE4A6",
                        "DATA_5FE4C2",
                        "DATA_5FE4DE",
                        "DATA_5FE4FA",
                        "DATA_5FE516",
                        "DATA_5FE532",
                    )
                ),
                ("Bank02: DATA_naval_pir_defeat_palette_rows",),
            ),
        ),
    ),
    Boss(
        MILDE,
        (
            BossPalette(
                f"{MILDE}'s body",
                "Marching Milde's fight",
                (Run("DATA_5FE6BC", 0x71, 15),),
                ("Bank06: CODE_06ABB1",),
            ),
            BossPalette(
                f"{MILDE}'s sprite colors",
                "Marching Milde's fight, once Kamek has left",
                (Run("DATA_5FA606", 0xE1, 15),),
                (_AFTER_KAMEK,),
            ),
        ),
    ),
    Boss(
        HOOKBILL,
        (
            BossPalette(
                f"{HOOKBILL}'s hit flash",
                "a hit on the giant Hookbill, row 1 also on palettes 14 and 15",
                (Run(_FLASH, 0x01, 11), Run("DATA_5FA586", 0x0C, 4)),
                ("Bank01: CODE_01924D",),
            ),
        ),
    ),
    Boss(
        SLUGGY,
        (
            BossPalette(
                f"{SLUGGY}'s body",
                "Sluggy's fight",
                _two_rows("DATA_5FE54E"),
                ("Bank02: CODE_02D16A",),
            ),
        ),
    ),
    Boss(
        RAPHAEL,
        (
            BossPalette(
                f"{RAPHAEL}, far away",
                "Raphael as he flies up to the moon, before he lands on it",
                (Run("DATA_5FE58C", 0xE1, 15),),
                (_RAPHAEL_ROWS,),
            ),
            BossPalette(
                f"{RAPHAEL}'s body",
                "Raphael's fight: row 1 until a hit, row 2 after one, row 3 after two",
                (
                    Run("DATA_5FE6DA", 0xE1, 15),
                    Run("DATA_5FE716", 0xE1, 15),
                    Run("DATA_5FE734", 0xE1, 15),
                ),
                (_RAPHAEL_ROWS,),
            ),
            BossPalette(
                f"{RAPHAEL}'s defeat",
                "Raphael's defeat: falling, as a twinkle, as a star",
                (
                    Run("DATA_5FE5AA", 0xE1, 15),
                    Run("DATA_5FE5C8", 0xE1, 15),
                    Run("DATA_5FE622", 0xE1, 15),
                ),
                (_RAPHAEL_ROWS,),
            ),
            BossPalette(
                f"{RAPHAEL}'s sprite colors",
                "Raphael's room, once Kamek has left",
                (Run("DATA_5FA58E", 0xE1, 15),),
                (_AFTER_KAMEK,),
            ),
        ),
    ),
    Boss(
        TAP_TAP,
        (
            BossPalette(
                f"{TAP_TAP}'s sprite colors",
                "Tap-Tap's fight, once Kamek has left",
                (Run("DATA_5FA642", 0xE1, 15),),
                (_AFTER_KAMEK,),
            ),
        ),
    ),
    Boss(
        BABY_BOWSER,
        (
            BossPalette(
                f"{BABY_BOWSER}'s hit flash",
                "a hit on the small Baby Bowser",
                (Run(_FLASH_BEFORE, 0xE1, 14, 2),),
                ("Bank0D: CODE_0DCB3D",),
            ),
            BossPalette(
                f"{BABY_BOWSER}'s falling rubble",
                "Baby Bowser's ground pound; in the giant's fight, on palette 15",
                (Run("DATA_5FF4A0", 0xE1, 15),),
                ("Bank0D: CODE_0DF682",),
            ),
            BossPalette(
                f"{BABY_BOWSER}'s fur as he grows",
                "Kamek's spell on Baby Bowser, which fades his fur to it",
                (Run("DATA_5FF5B0", 0xE1, 15),),
                ("Bank0D: CODE_0DEC97",),
            ),
            BossPalette(
                "Giant Baby Bowser, second shade",
                "the giant Baby Bowser, faded to it by his distance",
                (Run("DATA_5FF4FA", 0x01, 15),),
                ("Bank0D: CODE_0DDF54",),
            ),
            BossPalette(
                "Giant Baby Bowser's hit flash",
                "a hit on the giant Baby Bowser",
                (Run("DATA_5FF538", 0x01, 15),),
                ("Bank0D: CODE_0DD929",),
            ),
            BossPalette(
                "Giant Baby Bowser's fight, sprite palette 15",
                "the giant Baby Bowser's fight",
                (Run("DATA_5FF4BE", 0xF1, 15),),
                ("Bank0D: CODE_0DD375",),
            ),
            BossPalette(
                "Giant Baby Bowser's rocks",
                "the rocks the giant Baby Bowser's fight throws",
                (Run("DATA_5FF4DC", 0xE1, 15),),
                ("Bank0D: CODE_0DF7CC",),
            ),
            BossPalette(
                BOWSER_SKY,
                "the giant Baby Bowser's fight, top first",
                (Run("DATA_5FF518", None, 16),),
                ("Bank0D: CODE_0DD375",),
                is_gradient=True,
            ),
            BossPalette(
                "Ending, after Baby Bowser's fight",
                "the ending in Baby Bowser's room",
                (Run("DATA_5FF592", 0xE1, 15),),
                ("Bank0D: CODE_0DF3A4",),
            ),
        ),
    ),
)
