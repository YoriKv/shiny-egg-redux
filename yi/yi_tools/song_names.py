"""The stock songs' names.

A song is keyed by the music block whose stream holds it and its song ID
there: ``(block, song)``. A song ID alone is a slot, and each set's blocks
fill it with another song (song ``$01`` is the title in the engine's stream
and Flower Garden in block ``$13``), while a block's songs are the same in
every set that uploads or keeps it. A song two blocks carry, as ``$1C`` and
``$2E`` share their jingles, is named under each.

The names are the soundtrack's track titles; a song the soundtrack has no
track for is named for what plays it. ``docs/yi/engine-core.md`` "The stock
songs" has what ties each name down.
Stdlib-only and Qt-free.
"""

from __future__ import annotations

#: Each stock song's name, by its block and its song ID.
SONG_NAMES: dict[tuple[int, int], str] = {
    # The engine's stream: the title screen and the opening story.
    (0x2B, 0x01): "Title Screen",
    (0x2B, 0x02): "Storybook",
    (0x2B, 0x03): "Title Screen (Final World)",
    # The intro's block, with the jingles it shares with the world map's.
    (0x2E, 0x01): "Yoshi's Start Demo",
    (0x2E, 0x02): "Welcome to Yoshi's Island",
    (0x2E, 0x03): "Level Start",
    (0x2E, 0x04): "Game Over",
    (0x2E, 0x07): "Player Down",
    (0x2E, 0x08): "Mario Kidnapped",
    # The world map's block: the map themes, and the songs a level keeps.
    (0x1C, 0x01): "Map (World 1)",
    (0x1C, 0x02): "Powerful Infant",
    (0x1C, 0x03): "Level Start",
    (0x1C, 0x04): "Game Over",
    (0x1C, 0x05): "Goal",
    (0x1C, 0x06): "Score",
    (0x1C, 0x07): "Player Down",
    (0x1C, 0x08): "Mario Kidnapped",
    (0x1C, 0x09): "Map (World 1)",
    (0x1C, 0x0A): "Map (World 2)",
    (0x1C, 0x0B): "Map (World 3)",
    (0x1C, 0x0C): "Map (World 4)",
    (0x1C, 0x0D): "Map (World 5)",
    (0x1C, 0x0E): "Map (World 6)",
    (0x1C, 0x0F): "Map (World 7)",
    # The level themes.
    (0x13, 0x01): "Flower Garden",
    (0x10, 0x01): "Overworld",
    (0x0D, 0x01): "Underground",
    (0x28, 0x01): "Castle & Fortress",
    (0x04, 0x01): "Athletic",
    (0x07, 0x01): "Bonus Game",
    # The fort bosses' block.
    (0x0A, 0x01): "In Front of the Boss' Room",
    (0x0A, 0x09): "Kamek",
    (0x0A, 0x0A): "Mid-Boss",
    # The castle bosses' block.
    (0x1F, 0x01): "In Front of the Boss' Room",
    (0x1F, 0x05): "Big Boss Clear",
    (0x1F, 0x09): "Kamek",
    (0x1F, 0x0A): "Big Boss",
    (0x1F, 0x0B): "Baby Bowser (Phase Cue)",
    (0x1F, 0x0C): "Big Boss (No Intro)",
    # The final battle's block.
    (0x34, 0x01): "Bowser",
    (0x34, 0x09): "Luigi's Rescue",
    (0x34, 0x0A): "Bowser Clear",
    # The credits' block.
    (0x3A, 0x01): "Ending (Part 1)",
    (0x3A, 0x02): "Ending (Part 2)",
}


def song_name(block: int, song: int) -> str | None:
    """Song ``song`` of block ``block``'s name; ``None`` for a song that is
    not stock, as a project's is."""
    return SONG_NAMES.get((block, song))
