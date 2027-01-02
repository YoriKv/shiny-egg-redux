"""The title screen's scene as the source holds it: the idle time, the
island's turn steps, the sky's scroll bands, where the stars are stamped and
the logo's color band.

**The documents are source files** as the workspace reads them:
``YI/Tables/TitleScreen/IdleTime.asm``'s, ``Stars.asm``'s and ``Band.asm``'s
defines, which the code loads as immediates, ``TurnSteps.asm`` and
``SkyBands.asm``. An edit answers the texts it changes, as
``shiny_egg.title_tables`` has it; a value a field cannot hold raises,
naming the field and the rule. The game reads them
only as the title loads or runs, so an edit shows after a build, except the
sky bands, which the window's picture follows.

The colors per version are the palette catalog's entries
(``palettes.TITLE_SCREEN``, ``TITLE_ISLAND``, ``TITLE_OBJECTS`` and their
final-world variants), edited in the Palettes window.

``docs/editor/title-screen.md`` is the design and ``docs/yi/title-screen.md``
the game's side. Qt-free.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.title_tables import (
    FOLDER,
    Read,
    Texts,
    assignments,
    fits,
    signed_byte,
    with_defines,
)
from yi_tools import asm_data, asm_lex
from yi_tools.emu import ram
from yi_tools.symbols_memory import evaluate

IDLE_FILE = FOLDER / "IdleTime.asm"
TURNS = FOLDER / "TurnSteps.asm"
BANDS = FOLDER / "SkyBands.asm"
STARS_FILE = FOLDER / "Stars.asm"
BAND_FILE = FOLDER / "Band.asm"
DOCUMENTS = (IDLE_FILE, TURNS, BANDS, STARS_FILE, BAND_FILE)
TURNS_LABEL = "DATA_title_turn_steps"
#: Where BGMODE switches to Mode 7: the first count of ``DATA_178070``.
SPLIT_FILE = Path("YI/Banks/Bank17.asm")
SPLIT_LABEL, SPLIT_END = "DATA_178070", "DATA_178075"

IDLE = "Define_YI_Title_IdleTicks"
STAR_ROW = "Define_YI_Title_StarRow"
STAR_COLUMN = "Define_YI_Title_StarColumn"
STAR_SCORE = "Define_YI_Title_StarScore"
BAND_TOP = "Define_YI_Title_BandTop"
BAND_SPEED = "Define_YI_Title_BandSpeed"
BAND_LINE_STEP = "Define_YI_Title_BandLineStep"

#: The stars' rows: the logo's, rows 18-31 of the nametable (the sky's
#: are 0-17), a star two rows tall. Their columns: six stars two columns
#: wide in a row of 32. A score is 0-100.
STAR_ROWS = (18, 30)
STAR_COLUMNS = (0, 20)
SCORES = (0, 100)
#: The band's top, an HDMA count without bit 7 that is not the table's end,
#: and its 48 lines inside the logo's first ``$70`` lines.
BAND_TOPS = (1, 0x70 - 0x30)
#: The phase is held to ``AND #$07FE``, so a step is even and under $800.
PHASE_MASK = 0x7FE

#: A tick is four frames: the island turns and the idle timer counts once
#: each, at the NTSC frame rate.
FRAMES_PER_TICK = 4
FRAME_RATE = 60.0988

#: The turn steps' entries (``CODE_178A9E``): the idle turn, which is also
#: the step back while the island follows Yoshi; the step forward then; and
#: the turn to Yoshi after Start, back and forward.
IDLE_TURN, FOLLOW_FORWARD, TO_YOSHI_BACK, TO_YOSHI_FORWARD = range(4)
#: Within this many of Yoshi's angle the turn takes the rest in one step and
#: ends (``ADC #$04 : CMP #$09``): a step of more than twice that and one
#: can jump the window both ways and never end.
WINDOW = 4
MOST_TO_YOSHI = 2 * WINDOW + 1

#: The most lines an HDMA entry holds without bit 7, its repeat flag.
MOST_LINES = 0x7F
#: What each band's pointer scrolls with (``CODE_00C33E``), a RAM define
#: and an offset into it: the sky's own Layer 3 X, then the clouds' eight X,
#: Y pairs, half of it plus seven down to one sixteenths, the last half, and
#: the Mode 7 island's Layer 1 X.
type Place = tuple[str, int]
CLOUDS = "RAM_YI_TitleScreen_CloudBandScrolls"
PAIR = 4
SKY: Place = ("RAM_YI_Global_Layer3XPosLo", 0)
HALF: Place = (CLOUDS, PAIR * 7)
FRACTIONS: dict[Place, int] = {(CLOUDS, PAIR * (7 - n)): n for n in range(1, 8)}
ISLAND: Place = ("RAM_YI_Global_Layer1XPosLo", 0)

CHANGE_IDLE = "Change Title Idle Time"
CHANGE_TURN = "Change Title Turn Speed"
CHANGE_BANDS = "Change Title Sky Bands"
CHANGE_STARS = "Change Title Stars"
CHANGE_BAND = "Change Title Color Band"

_BAND = re.compile(r"^(\s*db\s+)(\S+)(\s*:\s*dw\s+)(\S+)(.*)$")
_DEFINE = re.compile(r"!(\w+)")


def address(place: Place) -> int:
    """Where ``place`` is in work RAM, by the source's memory map."""
    return ram.wram(place[0]) + place[1]


def _pointer(written: str) -> int:
    """A band's pointer as written, a number or an expression of RAM
    defines, as an offset into work RAM; one that is neither raises naming
    it."""
    number = asm_lex.number(written)
    if number is not None:
        return number
    try:
        known = {name: ram.wram(name) for name in _DEFINE.findall(written)}
        return evaluate(written, known)
    except (LookupError, ValueError) as error:
        raise ValueError(
            f"{BANDS.as_posix()}: the pointer {written} is not a work RAM address: "
            f"{error}"
        ) from None


@dataclass(frozen=True)
class Band:
    """One entry of the sky's scroll table: its lines, and the work RAM
    offset of the scroll it reads."""

    lines: int
    scroll: int

    @property
    def words(self) -> str:
        """What it scrolls with, in words."""
        if self.scroll == address(SKY):
            return "the sky"
        if self.scroll == address(HALF):
            return "half"
        for place, sixteenths in FRACTIONS.items():
            if self.scroll == address(place):
                return f"clouds, {sixteenths} sixteenths past half"
        if self.scroll == address(ISLAND):
            return "the island"
        return f"${self.scroll:04X}"


@dataclass(frozen=True)
class Stars:
    """Where the stars are stamped, World 1's nametable cell, and the score
    from which a level's star shows."""

    row: int
    column: int
    score: int


@dataclass(frozen=True)
class ColorBand:
    """The logo's color band: the screen line it starts at, its phase's step
    a tick and the step a line down."""

    top: int
    speed: int
    line_step: int


@dataclass(frozen=True)
class Scene:
    idle_ticks: int
    #: The four signed turn steps, by :data:`IDLE_TURN` and the rest.
    turns: tuple[int, ...]
    #: The sky's bands, the island's last.
    bands: tuple[Band, ...]
    #: The line BGMODE switches to Mode 7 at.
    split: int
    stars: Stars
    color_band: ColorBand

    @property
    def sky_bands(self) -> tuple[Band, ...]:
        """The bands above the island, whose lines are edited."""
        return self.bands[:-1]

    @property
    def to_yoshi(self) -> int:
        return self.turns[TO_YOSHI_FORWARD]


def seconds(ticks: int) -> float:
    """``ticks`` of the title in seconds."""
    return ticks * FRAMES_PER_TICK / FRAME_RATE


def _read_defines(read_file: Read, path: Path, names: Sequence[str]) -> list[int]:
    found = assignments(read_file(path).decode("utf-8"))
    for name in names:
        if name not in found:
            raise ValueError(f"{path.as_posix()} does not define !{name}")
    return [found[name] for name in names]


def read_stars(read_file: Read) -> Stars:
    return Stars(
        *_read_defines(read_file, STARS_FILE, (STAR_ROW, STAR_COLUMN, STAR_SCORE))
    )


def read_color_band(read_file: Read) -> ColorBand:
    return ColorBand(
        *_read_defines(read_file, BAND_FILE, (BAND_TOP, BAND_SPEED, BAND_LINE_STEP))
    )


def read_bands(read_file: Read) -> tuple[Band, ...]:
    """``SkyBands.asm``'s entries to its ``db $00``."""
    bands = []
    text = read_file(BANDS).decode("utf-8")
    for line in text.splitlines():
        code = asm_lex.code(line).strip()
        if code.replace(" ", "") in ("db$00", "db0"):
            return tuple(bands)
        found = _BAND.match(code)
        if found is not None:
            bands.append(Band(asm_lex.number(found[2]), _pointer(found[4])))
    raise ValueError(f"{BANDS.as_posix()} has no db $00 ending its bands")


def read_split(read_file: Read) -> int:
    """The line BGMODE switches to Mode 7 at."""
    return asm_data.run(
        read_file(SPLIT_FILE).decode("utf-8"),
        SPLIT_LABEL,
        SPLIT_END,
        SPLIT_FILE.as_posix(),
    ).data[0]


def read(read_file: Read) -> Scene:
    """The scene as the files hold it."""
    turns = asm_data.run(
        read_file(TURNS).decode("utf-8"), TURNS_LABEL, None, TURNS.as_posix()
    ).data
    if len(turns) != 4:
        raise ValueError(f"{TURNS.as_posix()} holds {len(turns)} steps, not 4")
    split = read_split(read_file)
    return Scene(
        _read_defines(read_file, IDLE_FILE, (IDLE,))[0],
        tuple(signed_byte(step) for step in turns),
        read_bands(read_file),
        split,
        read_stars(read_file),
        read_color_band(read_file),
    )


# -- edits ---------------------------------------------------------------------------


def set_idle_ticks(read_file: Read, ticks: int) -> Texts:
    """The ticks the title waits before it fades to the opening."""
    if not 1 <= ticks <= 0xFFFF:
        raise ValueError(f"Idle time is 1 to 65535 ticks, not {ticks}")
    return with_defines(read_file, IDLE_FILE, {IDLE: ("4", ticks)})


def set_stars(read_file: Read, row: int, column: int, score: int) -> Texts:
    """Where the stars are stamped, World 1's row and column, and the score
    a level's star shows from."""
    fits("Star row", row, *STAR_ROWS, "the logo's rows, a star two tall")
    fits("Star column", column, *STAR_COLUMNS, "six stars two wide in 32")
    fits("Star score", score, *SCORES, "a level's score")
    return with_defines(
        read_file,
        STARS_FILE,
        {STAR_ROW: ("", row), STAR_COLUMN: ("", column), STAR_SCORE: ("4", score)},
    )


def set_band(read_file: Read, top: int, speed: int, line_step: int) -> Texts:
    """The color band's top line, its phase's step a tick and a line."""
    fits("Band top", top, *BAND_TOPS, "its 48 lines on the logo's 112")
    for name, step in (("Band speed", speed), ("Band line step", line_step)):
        if step & ~PHASE_MASK or step < 0:
            raise ValueError(
                f"{name} is an even step from 0 to {PHASE_MASK}, which the "
                f"phase's AND #$07FE keeps, not {step}"
            )
    return with_defines(
        read_file,
        BAND_FILE,
        {
            BAND_TOP: ("2", top),
            BAND_SPEED: ("4", speed),
            BAND_LINE_STEP: ("4", line_step),
        },
    )


def cycle(band: ColorBand) -> int:
    """The ticks before the band's phase comes around again."""
    return (PHASE_MASK + 2) // math.gcd(band.speed, PHASE_MASK + 2)


def set_turn_steps(read_file: Read, idle: int, to_yoshi: int) -> Texts:
    """The island's idle turn a tick, signed (it is also the step back while
    the island follows Yoshi), and the turn to Yoshi after Start, a step each
    way."""
    if not -128 <= idle <= 127:
        raise ValueError(f"Idle turn is -128 to 127 a tick, not {idle}")
    if not 1 <= to_yoshi <= MOST_TO_YOSHI:
        raise ValueError(
            f"Turn to Yoshi is 1 to {MOST_TO_YOSHI} a tick, not {to_yoshi}: the "
            f"turn ends once within {WINDOW} of Yoshi, which a longer step can jump"
        )
    text = read_file(TURNS).decode("utf-8")
    steps = {IDLE_TURN: idle, TO_YOSHI_BACK: -to_yoshi, TO_YOSHI_FORWARD: to_yoshi}
    return {
        TURNS: asm_data.rewritten(
            text,
            TURNS_LABEL,
            None,
            {at: step & 0xFF for at, step in steps.items()},
            TURNS.as_posix(),
        )
    }


def set_sky_bands(read_file: Read, counts: Sequence[int]) -> Texts:
    """Each band above the island given its lines: as many bands as there
    are, each 1 to 127, together reaching the line Mode 7 starts at."""
    scene = read(read_file)
    bands = scene.sky_bands
    if len(counts) != len(bands):
        raise ValueError(f"the sky has {len(bands)} bands, not {len(counts)}")
    for number, count in enumerate(counts, 1):
        if not 1 <= count <= MOST_LINES:
            raise ValueError(
                f"Band {number} is 1 to {MOST_LINES} lines, not {count}: "
                "HDMA reads bit 7 as repeat"
            )
    if sum(counts) != scene.split:
        raise ValueError(
            f"The bands are {sum(counts)} lines, not {scene.split}: the island's "
            f"scroll starts where Mode 7 does, at line {scene.split}"
        )
    return {BANDS: _rewritten_bands(read_file, counts)}


def with_band_lines(bands: Sequence[Band], number: int, lines: int) -> list[int]:
    """Each band's lines with band ``number`` given ``lines``: band 0, the
    sky's own, gives or takes the difference, so the sum is kept."""
    counts = [band.lines for band in bands]
    counts[0] -= lines - counts[number]
    counts[number] = lines
    return counts


def _rewritten_bands(read_file: Read, counts: Sequence[int]) -> str:
    lines = read_file(BANDS).decode("utf-8").split("\n")
    left = list(counts)
    for at, line in enumerate(lines):
        if not left:
            break
        found = _BAND.match(line)
        if found is not None:
            lines[at] = f"{found[1]}${left.pop(0):02X}{found[3]}{found[4]}{found[5]}"
    return "\n".join(lines)


def sky_scrolls(layer3_x: int, bands: Sequence[Band], lines: int) -> tuple[int, ...]:
    """BG1's horizontal scroll on each of the first ``lines`` screen lines at
    Layer 3 X ``layer3_x``: ``CODE_00C33E``'s scrolls laid out by
    ``bands``. The sky's is Layer 3 X; then ``h``, half of it, and ``h``
    plus one to seven sixteenths, carries and all."""
    half = layer3_x >> 1
    sixteenth = layer3_x >> 4
    # The last LSR's carry goes into the first ADC.
    carry = layer3_x >> 3 & 1
    scroll: dict[int, int] = {address(SKY): layer3_x, address(HALF): half}
    value = half
    for place, _sixteenths in sorted(FRACTIONS.items(), key=lambda one: one[1]):
        value += sixteenth + carry
        carry, value = value >> 16, value & 0xFFFF
        scroll[address(place)] = value
    out: list[int] = []
    for band in bands:
        if band.scroll not in scroll:
            break
        out += [scroll[band.scroll]] * band.lines
    if len(out) < lines:
        raise ValueError(f"the sky's bands cover {len(out)} lines, not {lines}")
    return tuple(out[:lines])
