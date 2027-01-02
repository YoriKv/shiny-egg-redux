"""What a sprite brings into the level that is not itself: the sprites each
generator spawns, and what each winged cloud pops.

Which records are generators is :func:`is_generator`. A generator draws
nothing, so the canvas draws it by the art of what it spawns
(:func:`pictured`), and a stop by its generator's
(:data:`shiny_egg.sprite_neighbors.STOPS` says which). A winged cloud with a
fixed prize wears it as a badge in the variants' vocabulary
(:data:`PRIZES`), and the clouds whose prize the parity of their cell picks
are :mod:`shiny_egg.sprite_variants`' instead. Every entry is read from the
routine that spawns or pops it: ``docs/yi/sprite-state-engine.md``
"What each generator spawns" and ``docs/yi/sprites/clouds.md`` "Pop
dispatch table" cite them; ``docs/editor/sprites.md`` "Stand-ins" is the
design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from shiny_egg import sprite_catalog
from shiny_egg.glyphs import ENTRANCES
from shiny_egg.sprite_neighbors import STOPS
from shiny_egg.sprite_variants import DOWN, Kind, variant
from shiny_egg.sprites import LevelSprite


@dataclass(frozen=True)
class Spawns:
    """What one generator spawns: the sprite IDs, the first the one it is
    drawn by, and what they are, plural."""

    sprites: tuple[int, ...]
    plural: str


#: Generator ID to what it spawns, each the ID its Main hands
#: ``CODE_spawn_sprite_active`` or ``CODE_spawn_sprite_init``.
GENERATORS: dict[int, Spawns] = {
    0x1D7: Spawns((0x0E6,), "Gustys"),  # CODE_main_gusty_gen
    0x1DC: Spawns((0x13E,), "Flying Fangs"),  # CODE_main_bat_gen_ahead
    0x1DE: Spawns((0x13E,), "Flying Fangs"),  # CODE_main_bat_gen_rl
    0x1E0: Spawns((0x157,), "Wall Lakitus"),  # CODE_main_wall_lakitu_gen
    0x1E5: Spawns((0x152,), "Flutters"),  # CODE_main_flutter_gen
    0x1E7: Spawns((0x165,), "Nipper Spores"),  # CODE_main_spore_gen
    # CODE_main_balloonpokey_gen
    0x1E9: Spawns((0x174,), "Baron Von Zeppelins carrying Needlenoses"),
    # CODE_main_balloonmissile_gen
    0x1EB: Spawns((0x175,), "Baron Von Zeppelins carrying bombs"),
    0x1ED: Spawns((0x052,), "Balloon Platforms"),  # CODE_main_balloon_gen
    # Its Init spawns all four at once, from DATA_03E13A; its Main only
    # removes them once they are all far from the camera.
    0x1EF: Spawns((0x188, 0x187), "four line-guided yellow platforms"),
    0x1F0: Spawns((0x132,), "Lemon Drops"),  # CODE_main_minisalvo_gen
    0x1F4: Spawns((0x129,), "Fuzzies"),  # CODE_main_fuzzy_gen
}


#: Winged cloud ID to what it pops, through its entry of
#: ``DATA_winged_clouds_bubbles_pops``, in words and as a badge: a number
#: for a count, else a letter or two, as the variants' badges are.
#: ``$0C9`` pops nothing (its entry is ``$0000``) and is left out.
PRIZES: dict[int, Kind] = {
    0x0B6: Kind("8 coins", "8\N{CENT SIGN}"),  # CODE_main_8_coin_cloud
    0x0B7: Kind("a bubbled 1-up", "1"),  # CODE_pop_1up_bubbled
    0x0B8: Kind("a flower", "F"),  # CODE_pop_flower
    0x0B9: Kind("a POW: nearby enemies turn to stars", "POW"),  # CODE_pop_pow
    0x0BA: Kind("stairs", "ST"),  # CODE_pop_stairs
    0x0BB: Kind("a platform", "PL"),  # CODE_pop_stairs
    0x0BC: Kind("a Bandit", "B"),  # CODE_pop_bandit
    0x0BD: Kind("a coin", "\N{CENT SIGN}"),  # CODE_main_1_coin_cloud
    0x0BE: Kind("a 1-up", "1"),  # CODE_pop_1up
    0x0BF: Kind("a key", "K"),  # CODE_pop_key
    0x0C0: Kind("3 stars", "3"),  # CODE_pop_3_stars
    0x0C1: Kind("5 stars", "5"),  # CODE_pop_5_stars
    0x0C2: Kind("a door", "D"),  # CODE_pop_door
    0x0C3: Kind("a dig: it lowers the ground under it", DOWN),  # main_ground_eater
    0x0C4: Kind("a watermelon", "W"),  # CODE_pop_watermelon
    0x0C5: Kind("a fire watermelon", "FW"),  # CODE_pop_watermelon
    0x0C6: Kind("an icy watermelon", "IW"),  # CODE_pop_watermelon
    0x0C7: Kind("a 3-leaf sunflower vine", "V3"),  # CODE_pop_flower_vine
    0x0C8: Kind("a 6-leaf sunflower vine", "V6"),  # CODE_pop_flower_vine
    0x0CB: Kind("a coin, a star or a 1-up, at random", "?"),  # pop_random_item
    0x0CC: Kind("a red switch", "S"),  # CODE_pop_switch
}


def is_generator(record: LevelSprite) -> bool:
    """Whether ``record`` spawns other sprites rather than being one: one
    of :data:`GENERATORS`, or a sprite on a cell that picks its generator
    variant (:attr:`shiny_egg.sprite_variants.Kind.generator`). A stop is
    not one, nor a sprite that pours out copies of itself from a pipe
    mouth, which only the terrain says
    (:func:`shiny_egg.sprite_neighbors.generates`)."""
    if sprite_catalog.stock(record.id) in GENERATORS:
        return True
    found = variant(record)
    return found is not None and found.generator


def generators(id: int) -> tuple[int, ...]:
    """The generators sprite ``id`` is: itself for a generator, those it
    stops for a stop, none for any other; a clone is its base's."""
    id = sprite_catalog.stock(id)
    if id in GENERATORS:
        return (id,)
    return STOPS.get(id, ())


def pictured(id: int) -> int | None:
    """The sprite whose art sprite ``id`` is drawn by in place of its glyph:
    what it spawns for a generator, what its generator spawns for a stop;
    ``None`` for any other."""
    found = generators(id)
    return GENERATORS[found[0]].sprites[0] if found else None


def all_pictured(ids: Iterable[int]) -> set[int]:
    """Each sprite whose art any of sprites ``ids`` is drawn by
    (:func:`pictured`)."""
    return {found for id in ids if (found := pictured(id)) is not None}


def said(id: int) -> str:
    """What sprite ``id`` does that its picture stands in for, in a
    sentence for the status line and Properties; ``""`` for none."""
    id = sprite_catalog.stock(id)
    if id in GENERATORS:
        return f"Generates {GENERATORS[id].plural}"
    if id in STOPS:
        names = " and the ".join(sprite_catalog.info(each).name for each in STOPS[id])
        return f"Stops the {names}"
    if id in PRIZES:
        return f"Pops {PRIZES[id].words}"
    if id in ENTRANCES:
        return ENTRANCES[id].words
    return ""
