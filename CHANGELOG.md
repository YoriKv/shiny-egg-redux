# Changelog

## v1.0.0 - 2027-01-01

- Added Project > BG Scroll Settings to edit scroll settings including new custom settings
- Sprites: more sprites show their variants correctly
- Sprites: updated sprite descriptions
- Tooltips and hints wording cleaned up
- Better performance while rendering sprites
- Lots of small fixes

## v0.3.1 - 2026-12-31

- Added Help > Check for Updates and an automatic new update check on startup

## v0.3.0 - 2026-12-31

- Added Project > Yoshi: edit Yoshi physics and with Advanced level settings assign different settings per level
- Project > Features: added 64 KB or 128 KB cartridge RAM options
- Advanced level settings: edit Rotating Doors exits per level
- Custom sprites: added the Sprite Graphics Changer, a command sprite that changes the level's sprite graphics files and sprite palette partway through a level
- Custom sprites: edit Sprite Graphics and Tile Graphics changers
- Project > Palettes: added more bosses' palettes
- Project > Palettes: added an improved gradient editor
- Project > Palettes: copy and paste colors with Ctrl+C and Ctrl+V, and export or import a level's palette as a .pal file
- Project > Tilemaps: score screen, pause screen, and some more mini battle tilemaps added
- Building: much faster first builds and better progress bar
- File > Import ROM: faster
- Lots of other small fixes

## v0.2.9 - 2026-12-27

- Advanced level settings: lock or unlock the pause menu items per level instead of per music ID
- Project > Audio: added Pause menu items as editable to the Music IDs tab
- Project > Audio: ui cleanup and improvements

## v0.2.8 - 2026-12-24

- Level: hold Ctrl while dragging a selection to move it along one axis
- Level: added an Autoscrollers button and View submenu (5)
- Level: hold Ctrl while moving an autoscroller to move its whole track
- Pixel & Tilemap View/Editor: Added more color 0 options (original, custom color, transparent)
- Test Options: added pause screen items (POW Block, Magnifying Glass, etc)
- Added editor setting to swap shift & ctrl for object selection and movement
- Autoscroll bug fixes

## v0.2.7 - 2026-12-23

- Project > Audio: adding music split into three steps: Imported Songs, Song Sets and Music IDs
- Project > Audio: song set templates for every stock combination of samples (Level, World Map, etc)
- Project > Audio: MSU-1 track as custom music
- Level > Level Header: 44 more music IDs, $14-$3F, for song sets (needs Advanced level settings and Custom audio)
- Project > Features: cleaned up descriptions
- Audio bug fixes, wording, and layout cleanup

## v0.2.6 - 2026-12-18

- Project > Sprites: added an Edit button next to graphics file dropdowns
- Pixel Editor paste and Import PNG: fixed import and paste matching color 0 as anything other than transparent
- Pixel Editor: added a Replace Color tool
- Some more bug fixes and cleanup

## v0.2.5 - 2026-12-18

- Project > Strings: added file select title and prompt, also supported for import
- Project > World Map: added Icon Palette column

## v0.2.4 - 2026-12-18

- Fixed World Map Revert All bug

## v0.2.3 - 2026-12-18

- Added Project > Title Screen: Full title screen editing support
- Project > World Map added Yoshi preview and standing yoshi color palette selection
- Tilemap Editor: Added Import Image... that can be used with any tilemap
- Tilemap Editor: Added mouseover information about tiles
- Fixed message box strings when using test level
- Reorganized the Project menu

## v0.2.2 - 2026-12-16

- Added Graphic/Palette Changer preview to the level renderer
- Fixed and cleaned up a few things in Import Image
- Added mini-battles' result banners to the Tilemap Editor
- Project > Strings now covers the file select, the pause and score screens, and the console and controller error screens
- Some more removed unused assets
- Wording and layout cleanup, and fixes

## v0.2.1 - 2026-12-16

- Project > Tilemaps > Import Image… turns a picture into a level's Layer 2 or Layer 3 background including cell compression
- Import Image stays responsive while it tests a large picture
- Import Image can make new files instead of replacing the last import's
- Tilemaps, Graphics and Level Graphics list and draw the files an unsaved Import Image added, and the level view says they show once saved and built, in place of an error
- Project > Tilemaps can now add, duplicate, and delete Layer 2 and Layer 3 tilemaps
- Level > Statistics language and formatting fixes
- Panels > Validation: a dock listing Level > Statistics' findings beside the level, a tab behind the Minimap
- Properties shows the object or sprite held in hand about to be placed
- Backups are now split into short and long term
- Separated out extra level IDs into its own feature, now a new project contains no custom ASM
- Migration for older project versions
- Fixed loading SDL3 on macOS
- Lots of fixes and cleanup

## v0.2.0 - 2026-12-14

- Project > Sprites, edit existing sprite properties or create custom sprites in unused slots
- Custom sprites: clone an existing sprite and change its properties or write a fully custom patch for it
- Project > Audio: custom music import
- MSU-1 data and MSU-1 music in Project > Features: greatly expanded space availability through MSU-1 as well as custom music
- Autoscroll track editor
- Level, game-mode and sprite patch types with labels for key functions of each
- Additional level slots
- With Advanced Level Settings on, each middle ring carries its own editable checkpoint data
- Project > Strings can load a character table (.tbl) for a translation
- Test Level reads DirectInput controllers on Windows
- Right click to copy an object now picks the selected object instead of the one on top

## v0.1.4 - 2026-12-11

- UX improvements to level header and level graphics with a help box for level modes
- Test Level and Level Header/Graphics works on levels that can't be rendered
- Reset All button for settings windows to reset back to default

## v0.1.3 - 2026-12-11

- Various mouse wheel settings in File > Editor Settings
- Test > Test Options can mute or pause the test window when it loses focus
- Test > Test Options added Debug free movement
- Test > Test Options added Egg throwing setting, Patient or Hasty
- Added object and sprite thumbnails with a setting for None, Normal, or Large
- Drag placing now resizes objects
- Lots of other small fixes and improvements

## v0.1.2 - 2026-12-11

- Extract from either headered or headerless rom
- Test window buttons for Frame Advance, Egg, Key, Invincible and Stars
- Automatic project backup with settings in File > Backup Settings
- Duplicate level button
- Level Header shows a preview of the selected palettes
- More color palettes
- Test > Test Options added Debugging features including for SuperFX
- Test Controls button icons
- File > Import ROM improvements

## v0.1.1 - 2026-12-10

- Test > Place Test Start menu item, use R to place it under the mouse pointer
- Test > Test Options added Disable tutorial messages
- Patch catalog added Red Coins, Improved SFX and No Crying (from Trisma), and Disable Tutorial Messages
- Fixed the released build

## v0.1.0 - 2026-12-10

- Custom tiles feature: Level > Custom Tiles paints your own tiles from a level's graphics
- Project > Files shows the source files each build step includes beside the project's overlay
- Project > World Map added Edit Level Icons
- Combined the Tilemap Editor and the Pixel Editor into one window
- Advanced level settings, you can now choose a world map entrance's Arrival (jump in from left/right, appear, pipe, etc)
- Project > Graphics added a Description field that's editable for each file

## v0.0.7 - 2026-12-08

- Advanced level settings feature allows picking every file that goes in every level's graphics slot
- Canvas badges and labels for additional object interaction hints, more info in properties
- Mode 7 character sets, palettes and maps are viewed and edited in Project > Graphics, Palettes and Tilemaps
- Edit Level Area and the Tilemap Editor's Edit Pixels paint a layer's graphics as the level draws them
- Project > Graphics file management improvements
- Project > Graphics and Project > Tilemaps add the ability to delete files to make extra room
- View > Collision, Render Only and Camera Preview
- The world map's stage entrances and checkpoints are flags on the level canvas, moved by a drag
- File > Export BPS Patch, Level > Revert Level, and Level > Statistics with a validation report that links each problem
- A nicknamed level's nickname is used everywhere in the editor
- Level > Export as PNG saves the whole level rendered as a PNG
- Project > Sprite Properties editor
- Lots of other improvements and bug fixes

## v0.0.6 - 2026-12-07

- File > Import ROM brings a hack's levels and other content into the open project
- Level > Exits Map lays out a stage's rooms and the warps between them
- Project > Levels has a search box and level nicknames
- Expandable levels reach the free bytes in other banks and after the compressed graphics; Remove unused assets frees more
- Project > Graphics picks the palette row the level draws a file with, and From Selected Object finds the file that draws a selection
- Fixes to the Pixel Editor, the Tilemap Editor, Project > Strings and IPS import

## v0.0.5 - 2026-12-06

- Project > Graphics and the Pixel Editor view, import, export and paint the game's graphics
- Project > Tilemaps and the Tilemap Editor view and edit the world maps' and levels' tilemaps
- Project > World Map edits each world's stages, Yoshi positions, unlocks and colors
- Project > Strings edits the messages, level names, intro, ending and credits, with Expandable strings to grow them
- Project > Patches adds ASM patches, a few built in
- Testing in Mesen or BizHawk, Test World Map and Test Options
- Edited graphics, palettes and tilemaps show in the editor and in a test without a build
- Object and sprite previews on mouse over, and sprites drawn against the level's real tiles

## v0.0.4 - 2026-12-04

- Project > Palettes edits the game's colors, and a selection shows the colors it uses
- A Log button in the status bar shows the message history
- Test Level enters much faster; Test Level Clean trades speed for an accurate load
- Undo improvements

## v0.0.3 - 2026-12-03

- Level > Test Level (Ctrl+R) plays the current level in a window from a placed test start
- A Search dock finds every use of an object or sprite across the levels
- Screen exits and the warps into a level are shown, edited and followed on the canvas, with Level > Back and Forward
- The object and sprite lists share one dock, with filters for what the level can draw and already uses
- View options for the grid, canvas colors and editing modes, keys for the layer switches, and a Panels menu with Reset Layout

## v0.0.2 - 2026-12-03

- Sprites are shown over the level and edited beside the objects, with a searchable Sprite List
- Level > Level Header edits a level's header fields by name
- Expandable levels let a level outgrow its bank; Project > Levels lists each level's size and deletes or restores levels
- Project > Memory Map shows the last build bank by bank
- Level > Reroll Decorations gives a level new random decorations
- File > Close Project returns to the project list, and opening a project builds it when its ROM is out of date
- A level redraws several times faster after an edit

## v0.0.1 - 2026-12-03

- The first run extracts the game data from a USA V1.0 cartridge image; Project > Features switches optional parts of the build, Expandable graphics among them
- Levels open as tabs and show Layers 1 to 3 and the background, with zoom, pan, a screen grid and a minimap
- Layer 1 objects are selected, moved, resized, reordered, added and deleted, with undo, cut, copy, paste and duplicate
- An object list names every object, and a Properties panel edits the selected one
- Light and dark themes, Help > Shortcuts, and a window layout that is remembered
