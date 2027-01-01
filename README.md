# Shiny Egg Redux

**Shiny Egg Redux** is a cross-platform Yoshi's Island romhack editor.

Edit every aspect of Yoshi's Island with built in tools for graphics and tilemap editing as well as automatic memory management for graphics, levels, strings, etc.

This editor is a version 2, built from the ground up, significantly improved version of my
earlier project [Shiny Egg](https://github.com/YoriKv/shiny-egg). I learned a lot while working
on [celPix](https://github.com/YoriKv/celpix/) and [Shiny Mushroom](https://github.com/YoriKv/shiny-mushroom/) 
and this project is a culmination of that learning.

If you run into issues or have questions. Submit a github issue or reach out to me (Epi)
on Discord through the https://romhack.ing/ Discord server.

Shiny Egg is built on Python + Qt (PySide6) and runs on Windows, macOS, and Linux.

| | | |
|:-:|:-:|:-:|
| [![Level editing](screenshots/yi-01.png)](screenshots/yi-01.png) | [![Playtesting](screenshots/yi-02.png)](screenshots/yi-02.png) | [![World map editing](screenshots/yi-03.png)](screenshots/yi-03.png) |
| Level editing | Playtesting | World map editing |
| [![Tilemap editor](screenshots/yi-04.png)](screenshots/yi-04.png) | [![Graphics and memory map](screenshots/yi-05.png)](screenshots/yi-05.png) | [![Enable/disable features and patches](screenshots/yi-06.png)](screenshots/yi-06.png) |
| Tilemap editor | Graphics and memory map | Enable/disable features and patches |

## Features

- **Built from source** - ROMs are built from ASM source and binary files which
  can be overridden via each project's individual overlay. Level, ASM, graphics, etc
  changes are all stored as overridden or additional files local to the project.
- **Rendered via emulator** - The editor runs an emulator under the hood for all
  rendering. Changes in the editor are immediately applied and previewed.
- **Level editing** - Full support for object, sprite, and screen exit editing.
- **Level metadata** - Level header, per-level graphics, and level statistics
  with a validation report.
- **World map** - Which level each slot plays, entrances, checkpoints, unlocks,
  Yoshi colors, map positions, and level icons.
- **Graphics, tilemaps and palettes** - Built-in Pixel Editor, Tilemap Editor, palette editor.
- **Custom tiles** - Paint new tiles from a level's or custom graphics with your choice of behavior.
- **Strings** - Edit messages, level names, the intro story, the ending, and the credits.
- **ASM Features** - Expandable levels, graphics, and strings can be enabled to automatically manage
  their memory. Advanced level settings, custom tiles and 22 additional level IDs ($EA-$FF)
  can be enabled per project.
- **Patches** - Write/import custom patches and store them in a list that gets automatically
  applied on build. Patches can use symbols instead of raw memory locations.
- **MSU-1 Support** - Additional ROM storage and custom music via the MSU-1 chip.
- **Import a ROM** - Import the contents of an existing Yoshi's Island romhack into a project.
- **Playtesting** - Instant in-editor level and world map testing, or launch the same
  test in Mesen or BizHawk.

## Getting Started

### Install

Grab the build for your platform from the [Releases page](https://github.com/YoriKv/shiny-egg-redux/releases), unpack and run, no installer.
On Linux, `shiny-egg-x86_64.AppImage` is a single file instead: mark it
executable (`chmod +x shiny-egg-x86_64.AppImage`) and run it.

The editor tells you on startup when a newer release is out.

### First steps

1. **Supply a cartridge** - once, on first run. Graphics, levels and other game
   data are extracted and stored locally. The cartridge must be USA V1.0.
2. **Create a new project** - a folder is created to store all of your modified files.
3. **Edit a level** - `Ctrl+L` opens a level. Click to select, drag to move, and use
   the Objects and Sprites panel to place objects and sprites.
4. **Test it** - `Ctrl+R` plays the level with your edits in it. Optionally, press R to
   place the test level spawn point where your mouse is on the level and start testing from there.
5. **Save** - `Ctrl+S` writes the level into the project. `Ctrl+B` builds the
   project's ROM.

Help -> Shortcuts (`F1`) to view a list of keyboard shortcuts.

## Thank You

Shiny Egg is my attempt to give back to a community that I've gotten so much joy
from over many years. It's also built on the work of many others and without that
work this tool couldn't exist. So thank you to these folks and many more.

- **Thoss** - the Shiny Egg Logo.
- **[Yoshifanatic](https://github.com/Yoshifanatic1)** - the
  [SNES ROM Framework](https://github.com/Yoshifanatic1/SNES-ROM-Framework) and
  [YI disassembly](https://github.com/Yoshifanatic1/Yoshi-s-Island-Disassembly)
  this editor is built on.
- **[Raidenthequick](https://github.com/Raidenthequick/yoshisisland-disassembly) &
  [brunovalads](https://github.com/brunovalads/yoshisisland-disassembly)** - the
  YI disassembly and brunovalads' BizHawk debugging script.
- **Romi** - the GoldenEgg editor and the tile metadata therein.
- **SMW Central** - the Yoshi's Island offsets thread and community memory map.
- **The Yoshi's Island hacking wiki** - ROM, RAM, and Super FX maps plus sprite
  & level lists.
- **The Cutting Room Floor** - unused-content and debug documentation.
- **Blumiere (Count Bleck) & Yoshis Fan** - sprite-set compatibility lists.
- **[Advynia](https://github.com/KarisaAdvynia/Advynia)** (KarisaAdvynia) - the
  GBA Yoshi's Island editor
- **[asar](https://github.com/RPGHacker/asar)**,
  **[BizHawk](https://github.com/TASEmulators/BizHawk)**,
  **[MesenCE](https://github.com/nesdev-org/MesenCE)**, and **Lunar Compress** -
  the assembler, emulators, and compression reference behind the build, testing,
  and graphics decoding.
- **[AddmusicK](https://github.com/HertzDevil/AddmusicK)** (Kipernal and its
  [community maintainers](https://github.com/KungFuFurby/AddMusicKFF/)) - the MML song format
  for the music importer, and the documented instrument/percussion tables
  that make translating SMW ports to Yoshi's Island's sound driver possible.
- **[AddMusicY](https://github.com/jimmy-dsi/AddMusicY)** (Jimmy) - the MML importer dialect, documentation, song
  transcriptions used for references, and the included community sample library.

## AI Use Disclaimer

This tool was created with the help of an AI coding agent. All of the code and
some of the tooltips are AI generated, but the design and other aspects of this
project are my own.
