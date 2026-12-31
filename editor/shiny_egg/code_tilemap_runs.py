"""The runs of tilemaps in code the editor holds
(:class:`shiny_egg.code_tilemaps.Declared`), :data:`DECLARED`: the
mini-battles' result banners, the score screen's board, frame and lines (one
of them the pause screen's too), the world map's level panel, closed level
boxes, controls screen tabs and mini-battles menu, and the hidden cards and
score lines of the bonus game Scratch and Match.

What the game draws from tables but writes piece by piece -- a digit, a
letter, a tile it computes -- is not here: ``docs/editor/tilemaps.md``
"Tilemaps in code" says which. Qt-free.
"""

from __future__ import annotations

from shiny_egg import preview
from shiny_egg.code_tilemaps import (
    Declared,
    Entry,
    OffsetTable,
    Part,
    Pointers,
    QueueEntry,
    Readers,
)
from yi_tools.sites import Site

#: The mini-battles' result banners, which ``CODE_119305`` queues by
#: ``DATA_mini_battle_banner_offsets``.
MINI_BATTLE_BANNERS = Declared(
    "Mini-battle result banners",
    preview.MINI_BATTLE_BANNERS,
    (
        Entry(
            "DATA_mini_battle_banner_you_win",
            "Banner: YOU WIN !",
            "the banner a mini-battle shows when Yoshi wins",
        ),
        Entry(
            "DATA_mini_battle_banner_you_lose",
            "Banner: YOU LOSE !",
            "the banner a mini-battle shows when the Bandit wins",
        ),
        Entry(
            "DATA_mini_battle_banner_player_1_wins",
            "Banner: PLAYER 1 WINS !",
            "the banner a two-player mini-battle shows when player 1 wins",
        ),
        Entry(
            "DATA_mini_battle_banner_player_2_wins",
            "Banner: PLAYER 2 WINS !",
            "the banner a two-player mini-battle shows when player 2 wins",
        ),
    ),
    "Mini-battles",
    3,
    0x3400,
    # The battles' init sets BG mode $09, BG3 in 8x8 tiles, over the load's
    # row's $41.
    8,
    OffsetTable(
        Site("CODE_119305", 0x19, 2),
        Site("CODE_119305", 0x15, 2),
        (
            "DATA_mini_battle_banner_you_win",
            "DATA_mini_battle_banner_you_lose",
            None,
            "DATA_mini_battle_banner_player_1_wins",
            "DATA_mini_battle_banner_player_2_wins",
        ),
    ),
    # That mode $09 is mode 1 with BG3's priority bit: the banners' words
    # set theirs, so they show over the field.
    bg3_on_top=True,
)

SCORE_AND_PAUSE = "Score and pause screens"

#: The stage clear score screen's board and its frame, BG1.
SCORE_BOARD = Declared(
    "Score screen board",
    preview.SCORE_BOARD,
    (
        Entry(
            "DATA_score_screen_board",
            "Score screen: board",
            "the board the score screen shows after a level, and the blank "
            "tile around it; one tile fills each area",
        ),
    ),
    SCORE_AND_PAUSE,
    1,
    0x6800,
    8,
    QueueEntry(0x0C),
)
SCORE_FRAME = Declared(
    "Score screen frame",
    preview.SCORE_FRAME,
    (
        Entry(
            "DATA_score_screen_board_frame",
            "Score screen: frame",
            "the frame around the score screen's board; one tile fills each side",
        ),
    ),
    SCORE_AND_PAUSE,
    1,
    0x6800,
    8,
    QueueEntry(0x0F),
)
#: The lines between the score screen's rows, BG3.
SCORE_LINES = Declared(
    "Score screen lines",
    preview.SCORE_LINES,
    (
        Entry(
            "DATA_score_screen_sep_tiles",
            "Score screen: upper line",
            "the line under HIGH SCORE on the score screen",
            (Part("DATA_score_screen_sep_tiles", 24, ((4, 7),)),),
        ),
        Entry(
            "DATA_points_separator_tiles",
            "Score and pause screens: lower line",
            "the line over the total on the score screen, and the pause screen's",
            (Part("DATA_points_separator_tiles", 24, ((4, 18),)),),
        ),
    ),
    SCORE_AND_PAUSE,
    3,
    0x3400,
    8,
    Readers(
        (
            (Site("CODE_01B606", 0x00, 2), "DATA_score_screen_sep_tiles"),
            (Site("CODE_01B606", 0x07, 2), "DATA_points_separator_tiles"),
            (Site("CODE_01CFA3", 0x04, 3), "DATA_points_separator_tiles"),
        )
    ),
    # CODE_01B9BA and the pause screen's setup: mode $09.
    bg3_on_top=True,
)

WORLD_MAP = "World map"
#: The level panel's tilemap: the map's register row's BG1, the panel's band.
PANEL = 0x1C00
#: World 1's, World 3's and World 4's rows of ``DATA_17C9EA``, the palette the
#: code ORs into the panel's words. Bits 10-12: palettes 3, 5 and 0.
WORLD_1, WORLD_3, WORLD_4 = 0x0C00, 0x1400, 0x0000
_P = "DATA_map_panel_"


def _sides(name: str, *cells: tuple[int, int]) -> tuple[Part, Part]:
    """A five-word row beside a fort's or castle's picture, which covers the
    three words between, from each of ``cells``."""
    return (
        Part(name, 1, cells, added=WORLD_1),
        Part(
            name, 1, tuple((column + 4, row) for column, row in cells), 4, added=WORLD_1
        ),
    )


def _numbered(name: str, cell: tuple[int, int]) -> tuple[Part, Part]:
    """The five-word row under a fort's or castle's picture, whose second
    word the world's number is written over."""
    column, row = cell
    return (
        Part(name, 1, (cell,), added=WORLD_1),
        Part(name, 3, ((column + 2, row),), 2, added=WORLD_1),
    )


def _top(world: int) -> Entry:
    """A world's panel top. The fort's frame covers its words 15-19."""
    label = f"{_P}top_world_{world}"
    return Entry(
        label,
        f"Level panel: top edge, World {world}",
        f"the level panel's top edge on World {world}'s map, under the tabs",
        (Part(label, 15, ((0, 3),)), Part(label, 12, ((20, 3),), 20)),
    )


#: The level panel, as ``CODE_17D8CD`` to ``CODE_17DA65`` lay it. Its frame is
#: shown as World 1's, the palette of which the code ORs in there.
LEVEL_PANEL = Declared(
    "World map level panel",
    preview.LEVEL_PANEL,
    (
        Entry(
            _P + "world_tabs",
            "Level panel: world tabs",
            "the tabs over the world map's level panel, each world's four tiles "
            "shown once it is open",
            (Part(_P + "world_tabs", 24, ((4, 2),)),),
        ),
        Entry(
            _P + "middle_row",
            "Level panel: frame",
            "the world map's level panel under its top edge, with the frames of "
            "the fort, the castle, Extra, Bonus, Score and the controls; every "
            "world's, each in its own palette, and the controls screen's and the "
            "mini-battles menu's panel",
            (
                Part(
                    _P + "middle_row",
                    32,
                    tuple((0, row) for row in range(4, 13)),
                    added=WORLD_1,
                ),
                Part(_P + "bottom_row", 32, ((0, 13),), added=WORLD_1),
                Part(_P + "score_box_top", 9, ((20, 8),)),
                # The Score and controls pictures cover the words between.
                *(
                    Part(
                        _P + "score_box_middle",
                        1,
                        tuple((20 + word, row) for row in (9, 10, 11)),
                        word,
                    )
                    for word in (0, 4, 8)
                ),
                Part(_P + "score_box_bottom", 9, ((20, 12),)),
                Part(_P + "fort_top", 5, ((15, 3),), added=WORLD_1),
                Part(_P + "castle_top", 5, ((7, 8),), added=WORLD_1),
                *_sides(_P + "fort_and_castle_row_1", (15, 4), (7, 9)),
                *_sides(_P + "fort_row_2", (15, 5)),
                *_sides(_P + "castle_row_2", (7, 10)),
                *_sides(_P + "fort_and_castle_row_3", (15, 6), (7, 11)),
                *_numbered(_P + "fort_bottom", (15, 7)),
                *_numbered(_P + "castle_bottom", (7, 12)),
                Part(_P + "small_box_top", 3, ((12, 9), (16, 9)), added=WORLD_1),
                Part(_P + "small_box_middle", 3, ((12, 10), (16, 10)), added=WORLD_1),
                Part(_P + "small_box_bottom", 3, ((12, 11), (16, 11)), added=WORLD_1),
            ),
        ),
        *(_top(world) for world in range(1, 7)),
        Entry(
            _P + "fort_top_world_3",
            "Level panel: fort top, World 3",
            "the top of the fort's frame on World 3's level panel; the other "
            "worlds but World 4 have the panel frame's",
            (Part(_P + "fort_top_world_3", 5, ((15, 3),), added=WORLD_3),),
        ),
        Entry(
            _P + "fort_top_world_4",
            "Level panel: fort top, World 4",
            "the top of the fort's frame on World 4's level panel; the other "
            "worlds but World 3 have the panel frame's",
            (Part(_P + "fort_top_world_4", 5, ((15, 3),), added=WORLD_4),),
        ),
    ),
    WORLD_MAP,
    1,
    PANEL,
    8,
    Readers(
        (
            (Site("CODE_17D8CD", 0x0B, 2), _P + "world_tabs"),
            (Site("CODE_17D926", 0x05, 2), _P + "bottom_row"),
            (Site("CODE_17D944", 0x00, 2), _P + "middle_row"),
            (Site("CODE_17D95E", 0x00, 2), _P + "score_box_top"),
            (Site("CODE_17D95E", 0x06, 2), _P + "score_box_middle"),
            (Site("CODE_17D95E", 0x12, 2), _P + "score_box_bottom"),
            (Site("CODE_17D9E9", 0x0D, 2), _P + "fort_top"),
            (Site("CODE_17D9FB", 0x00, 2), _P + "fort_top_world_3"),
            (Site("CODE_17DA00", 0x00, 2), _P + "fort_top_world_4"),
            (Site("CODE_17DA03", 0x05, 2), _P + "castle_top"),
            (Site("CODE_17DA03", 0x0D, 2), _P + "fort_and_castle_row_1"),
            (Site("CODE_17DA03", 0x18, 2), _P + "fort_row_2"),
            (Site("CODE_17DA03", 0x20, 2), _P + "castle_row_2"),
            (Site("CODE_17DA03", 0x28, 2), _P + "fort_and_castle_row_3"),
            (Site("CODE_17DA03", 0x33, 2), _P + "fort_bottom"),
            (Site("CODE_17DA03", 0x3B, 2), _P + "castle_bottom"),
            (Site("CODE_17DA65", 0x00, 2), _P + "small_box_top"),
            (Site("CODE_17DA65", 0x0B, 2), _P + "small_box_middle"),
            (Site("CODE_17DA65", 0x16, 2), _P + "small_box_bottom"),
        )
    ),
)

_C = "DATA_map_closed_"
#: The boxes the panel draws for a level not yet open, each at one of the
#: places ``CODE_17C962`` draws it.
CLOSED_BOXES = Declared(
    "World map closed level boxes",
    preview.CLOSED_LEVEL_BOXES,
    tuple(
        Entry(
            f"{_C}{kind}_box_top",
            f"Level panel: closed {said}",
            f"the box the world map's level panel shows in place of a closed "
            f"{said}'s picture; every world's, each in its own palette",
            tuple(
                Part(f"{_C}{kind}_box_{part}", 3, ((column, 4 + row),), added=WORLD_1)
                for row, part in enumerate(("top", "middle", "bottom"))
            ),
        )
        for kind, said, column in (
            ("level", "level", 4),
            ("castle", "fort or castle", 16),
        )
    ),
    WORLD_MAP,
    1,
    PANEL,
    8,
    Readers(
        (
            (Site("CODE_17C962", 0x00, 2), _C + "level_box_top"),
            (Site("CODE_17C962", 0x05, 2), _C + "level_box_middle"),
            (Site("CODE_17C962", 0x0A, 2), _C + "level_box_bottom"),
            (Site("CODE_17C996", 0x00, 2), _C + "castle_box_top"),
            (Site("CODE_17C996", 0x05, 2), _C + "castle_box_middle"),
            (Site("CODE_17C996", 0x0A, 2), _C + "castle_box_bottom"),
        )
    ),
)

#: The controls screen's two tabs, which ``CODE_17E89F`` lays.
CONTROLS_TABS = Declared(
    "Controls screen tabs",
    preview.CONTROLS_TABS,
    (
        Entry(
            "DATA_map_controls_tab_1",
            "Controls screen: tabs",
            "the two tabs of the world map's controls screen",
            (
                Part("DATA_map_controls_tab_1", 9, ((4, 2),)),
                Part("DATA_map_controls_tab_2", 9, ((13, 2),)),
            ),
        ),
    ),
    WORLD_MAP,
    1,
    PANEL,
    8,
    Readers(
        (
            (Site("CODE_17E89F", 0x00, 2), "DATA_map_controls_tab_1"),
            (Site("CODE_17E89F", 0x06, 2), "DATA_map_controls_tab_2"),
        )
    ),
)

_M = "DATA_mini_battle_menu_"
#: The mini-battles menu, as ``CODE_17EF54`` lays it.
MINI_BATTLE_MENU = Declared(
    "Mini-battles menu",
    preview.MINI_BATTLE_MENU,
    (
        Entry(
            _M + "tab",
            "Mini-battles menu",
            "the menu of mini-battles the world map's level panel becomes with "
            "the button code held on Select: its tab, top edge, names, the line "
            "over the two-player ones and the MAP box",
            (
                Part(_M + "tab", 11, ((4, 2),)),
                Part(_M + "top", 32, ((0, 3),)),
                *(
                    Part(f"{_M}name_{number}", 5, (cell,))
                    for number, cell in enumerate(
                        (
                            (4, 7),
                            (10, 7),
                            (16, 7),
                            (22, 7),
                            (4, 12),
                            (10, 12),
                            (16, 12),
                        ),
                        1,
                    )
                ),
                Part(_M + "two_player_line", 15, ((8, 8),)),
                Part(_M + "map_box_top", 5, ((23, 8),)),
                # The MAP picture covers the words between.
                *(
                    Part(
                        _M + "map_box_middle",
                        1,
                        tuple((23 + word, row) for row in (9, 10, 11)),
                        word,
                    )
                    for word in (0, 4)
                ),
                Part(_M + "map_box_bottom", 5, ((23, 12),)),
            ),
        ),
    ),
    WORLD_MAP,
    1,
    PANEL,
    8,
    Readers(
        (
            (Site("CODE_17EF7C", 0x00, 2), _M + "tab"),
            (Site("CODE_17EF90", 0x00, 2), _M + "top"),
            *(
                (Site("CODE_17EFCE", 6 * at, 2), f"{_M}name_{at + 1}")
                for at in range(7)
            ),
            (Site("CODE_17F006", 0x00, 2), _M + "two_player_line"),
            (Site("CODE_17F046", 0x00, 2), _M + "map_box_top"),
            (Site("CODE_17F046", 0x06, 2), _M + "map_box_middle"),
            (Site("CODE_17F046", 0x12, 2), _M + "map_box_bottom"),
        )
    ),
)

BONUS = "Bonus games"


def _card(label: str) -> tuple[Part, ...]:
    """A card of three rows of three words, at column 7, row 12, one of
    the cells its game lays it at."""
    return tuple(Part(label, 3, ((7, 12 + at),), 3 * at) for at in range(3))


_S = "DATA_scratch_and_match_"
SCRATCH_CARDS = Declared(
    "Scratch and Match's cards",
    preview.SCRATCH_CARDS,
    tuple(
        Entry(
            f"{_S}card_{number}",
            f"Scratch and Match: {said}",
            f"what a card of the bonus game Scratch and Match hides: {what}",
            _card(f"{_S}card_{number}"),
        )
        for number, said, what in (
            (1, "Fly Guy card", "a Fly Guy"),
            (2, "Baby Mario card", "Baby Mario"),
        )
    ),
    BONUS,
    2,
    0x3800,
    8,
    Pointers(Site("CODE_10B7AA", 0x10, 2), 3, (_S + "card_1", _S + "card_2")),
)
SCRATCH_SCORES = Declared(
    "Scratch and Match's score lines",
    preview.SCRATCH_SCORES,
    tuple(
        Entry(
            f"{_S}score_{matches}",
            f"Scratch and Match: score line {matches}",
            f"the SCORE box's line for {matches} in the bonus game Scratch and "
            f"Match, drawn as it flashes over the same line of the screen's "
            f"tilemap",
            (
                Part(f"{_S}score_{matches}", 7, ((18, row),)),
                Part(f"{_S}score_{matches}", 7, ((18, row + 1),), 7),
            ),
        )
        for matches, row in ((3, 14), (2, 17), (1, 20))
    ),
    BONUS,
    2,
    0x3800,
    8,
    Pointers(
        Site("CODE_10BCDD", 0x05, 2),
        2,
        (_S + "score_1", _S + "score_2", _S + "score_3"),
    ),
)

#: Every run of tilemaps in code.
DECLARED: tuple[Declared, ...] = (
    MINI_BATTLE_BANNERS,
    SCORE_BOARD,
    SCORE_FRAME,
    SCORE_LINES,
    LEVEL_PANEL,
    CLOSED_BOXES,
    CONTROLS_TABS,
    MINI_BATTLE_MENU,
    SCRATCH_CARDS,
    SCRATCH_SCORES,
)
