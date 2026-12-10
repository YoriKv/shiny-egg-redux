"""The player as the game draws him standing at a level's start, with Baby
Mario on his back: the picture a test start is drawn with on the canvas.

Captured from the running base level once per ROM, in the canvas's child
(:meth:`shiny_egg.emu.session.Session.open`), and kept in a file beside the
ROM as the boot cache is. ``docs/yi/level-canvas.md`` "The arrival" has where
the game draws him; ``docs/editor/canvas.md`` "The test start" the design.

Runs in the child only.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from shiny_egg.emu import keyed_file
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.sprite_art import PLACED, SpriteArt, pack_placed, unpack_placed
from shiny_egg.sprite_compose import OamPiece, compose
from yi_tools.emu import sprite_capture
from yi_tools.emu.core import MesenCore
from yi_tools.symbols import SymbolTable

#: The file beside the ROM.
PLAYER_CACHE_SUFFIX = ".player-art"
#: The version of what :func:`capture` answers. Raise it with any change to
#: that: a file made by another version is then not used.
PLAYER_VERSION = 1
#: Game frames watched. Standing, he cycles through a few poses of about six
#: frames each, the one he stands in most in about half of them.
FRAMES = 36
_MAGIC = b"shiny-egg player\n"


def capture(core: MesenCore, symbols: SymbolTable) -> SpriteArt:
    """The player's pose he stands in most over :data:`FRAMES` game frames,
    from a running level where he stands idle; its place from his position,
    which is the start cell's top-left pixel at an arrival. Each frame's
    picture is the next NMI's, as a sprite capture's
    (``docs/yi/sprite-capture.md``). Trimmed to its opaque pixels. It carries
    no colors: it is counted by its pixels, and never selected."""
    names = symbols.names
    sprite_capture.game_frame(core, symbols)
    seen: Counter[tuple] = Counter()
    for _ in range(FRAMES):
        x, y = sprite_capture.player_position(core)
        left, top = sprite_capture.camera(core)
        pieces = [
            OamPiece(
                entry.x + left - x,
                entry.y + top - y,
                entry.tile,
                entry.attributes,
                entry.large,
            )
            for entry in sprite_capture.player_entries(core)
        ]
        core.run_to(
            names[sprite_capture.FRAME_START], max_frames=sprite_capture.FRAME_WAIT
        )
        obsel = sprite_capture.object_select(core)
        composed = compose(
            pieces,
            core.dump("vram"),
            core.dump("cgram"),
            obsel.size,
            obsel.low,
            obsel.high,
        )
        if composed is not None:
            art = trimmed(*composed)
            seen[art.x, art.y, art.raster.width, bytes(art.raster.pixels)] += 1
        core.run_to(
            names[sprite_capture.GAME_LOOP], max_frames=sprite_capture.FRAME_WAIT
        )
    if not seen:
        raise RuntimeError(f"the player drew nothing in {FRAMES} frames of play")
    (x, y, width, pixels), _ = seen.most_common(1)[0]
    height = len(pixels) // (width * BYTES_PER_PIXEL)
    return SpriteArt(x, y, Raster(width, height, bytearray(pixels)))


def trimmed(
    x: int,
    y: int,
    raster: Raster,
    colors: frozenset[int] = frozenset(),
    characters: frozenset[tuple[int, int, bytes]] = frozenset(),
) -> SpriteArt:
    """``raster`` at ``x``, ``y`` cut to the box of its opaque pixels, which
    it has, and drawn with the CGRAM entries ``colors`` from ``characters``."""
    width = raster.width
    opaque = [
        (at % width, at // width)
        for at in range(width * raster.height)
        if raster.pixels[at * BYTES_PER_PIXEL + 3]
    ]
    left = min(column for column, _ in opaque)
    right = max(column for column, _ in opaque) + 1
    top = min(row for _, row in opaque)
    bottom = max(row for _, row in opaque) + 1
    cut = bytearray()
    for row in range(top, bottom):
        at = (row * width + left) * BYTES_PER_PIXEL
        cut += raster.pixels[at : at + (right - left) * BYTES_PER_PIXEL]
    return SpriteArt(
        x + left,
        y + top,
        Raster(right - left, bottom - top, cut),
        colors=colors,
        characters=characters,
    )


def read_cache(cache: Path, key: bytes) -> SpriteArt | None:
    """The art a cache file holds, when it is whole and made under ``key``;
    else ``None``, whatever the miss."""
    body, _ = keyed_file.read(cache, _MAGIC, key)
    if body is None or len(body) < PLACED.size:
        return None
    x, y, raster, end = unpack_placed(body, 0)
    if end != len(body):
        return None
    return SpriteArt(x, y, raster)


def write_cache(cache: Path, key: bytes, art: SpriteArt) -> None:
    """Write the cache whole or not at all. A failure costs the next open a
    capture and nothing else."""
    keyed_file.write(cache, _MAGIC, key, pack_placed(art))
