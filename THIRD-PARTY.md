# Third-party components in Shiny Egg

Shiny Egg is GPL-3.0-only. Its own source, including the scripts that build
every binary below, is the repository this release was published from; the
release workflow stamps the exact URL and tag at the bottom of this file.

This file is the "clear directions" GPLv3 section 6d asks for: it says, next to
the object code, where the corresponding source for each bundled component is.
It ships inside the released application beside `LICENSE`.

It covers the **editor release**. The disassembly under `yi/src/` ships inside
it as data, never as a binary: the editor assembles a cartridge from it, on the
machine it runs on, out of data extracted from a cartridge the person owns.
It is listed below, as is the assembler that does it.

*This is a record of what we ship and where its source is, written by the
maintainers. It is not legal advice.*

## MesenCore

The SNES emulation core the editor drives to make the game load a level.
Bundled as a shared library for the release's platform, under
`mesen-cores/<os>-<arch>/` in the application's bundled data.

| | |
|---|---|
| Upstream | [MesenCE](https://github.com/nesdev-org/MesenCE), the community-maintained continuation of [SourMesen/Mesen2](https://github.com/SourMesen/Mesen2) |
| Licence | GPL-3.0-or-later |
| Version | see `packaging/mesen-pin.json` |
| Exact commit | see `provenance.json` beside the library, and the pin file |
| Modified | yes: the patches in `packaging/mesen-patches/`, listed in `provenance.json` |

**Modified, and here is what was changed.** The bundled core is the pinned
commit with every patch in `packaging/mesen-patches/` applied. Each patch is a
readable diff with its reasoning in the file, and `provenance.json` beside the
library names the ones that went into it. That directory is the notice of
modification GPL-3.0 section 5(a) asks for.

**Corresponding source, attached to this release.** Every release carries
`mesen-core-source-<version>-<commit>-patched.tar.gz`: the exact commit the
library was built from, with the patches applied and also included in the
tree, on the same release page as the application.

The scripts that control its compilation are `packaging/build_mesen_core.py`
and `.github/workflows/mesen-core.yml`, both in this repository. To reproduce
the library from a MesenCE checkout at the pinned commit:

```bash
uv run python packaging/build_mesen_core.py --source <checkout>
```

## asar

The 65816 and SuperFX assembler the editor runs to build a project's cartridge.
Bundled at the root of the application's bundled data, one binary for the
release's platform: `asar.exe` (Windows), `asar` (Linux), `asar-macos`
(universal Mach-O, x86_64 and arm64).

| | |
|---|---|
| Upstream | [RPGHacker/asar](https://github.com/RPGHacker/asar) |
| Licence | LGPL-3.0-or-later, with a permissive summary in `asar-licenses/LICENSE` |
| Version | 1.91 |
| Modified | no |

Its licence texts travel with it in `asar-licenses/`, which the release bundles
beside the binary. asar runs as a separate program, so it can be replaced with
another build of the same version.

## The Yoshi's Island disassembly

The source the editor assembles a project's cartridge from. Bundled as data at
`src/` in the application's bundled data: the `yi/src/` tree of this
repository, `Global/` and `YI/` together.

| | |
|---|---|
| Upstream | Yoshifanatic's [SNES-ROM-Framework](https://github.com/Yoshifanatic1/SNES-ROM-Framework) and [Yoshi's Island disassembly](https://github.com/Yoshifanatic1/Yoshi-s-Island-Disassembly), reached through the original Shiny Egg's fork of both |
| Licence | GPL-3.0 *(unverified for the disassembly repository; the framework's is)* |
| Version | the tree as committed at the tag stamped at the bottom of this file |
| Modified | yes: the commentary, labels, file splits and define-guarded features are this repository's |

Every change to the tree is gated on the assembled cartridge matching the
shipped USA V1.0 release byte for byte. The tree carries none of the game's
copyrighted data: graphics, music and levels are extracted from a cartridge the
person owns, on their machine, and never ship. Corresponding source is this
repository itself.

## Material Symbols

The icon set the interface is drawn with. Bundled as one font file inside the
package, `shiny_egg/resources/fonts/material-symbols-subset.ttf`.

| | |
|---|---|
| Upstream | [google/material-design-icons](https://github.com/google/material-design-icons), the `variablefont/` outlined face |
| Licence | Apache-2.0, in `shiny_egg/resources/fonts/material-symbols-license.txt` |
| Modified | subset only: the glyph set is cut down, no outline is touched |

`packaging/subset_icon_font.py` cuts the upstream variable font to the
codepoints in `shiny_egg.ui.icons.Icon` and drops the layout features; the
outlines, variable axes and the font's own metadata come through unchanged.
To regenerate it from the upstream face:

```bash
uv run --with fonttools packaging/subset_icon_font.py <the upstream .ttf>
```

The licence ships beside the font, and Help > About names the set.

## PromptFont

The controller marks Test > Edit Test Controls draws its twelve SNES buttons
with. Bundled as one font file inside the package,
`shiny_egg/resources/fonts/promptfont-subset.otf`.

| | |
|---|---|
| Upstream | [PromptFont](https://github.com/Shinmera/promptfont) by Yukari Hafner |
| Licence | SIL OFL 1.1, in `shiny_egg/resources/fonts/promptfont-license.txt` |
| Version | 1.0 |
| Modified | subset only: twelve glyphs, no outline is touched |

**Compiled from upstream's own source, not cut from a built face.** PromptFont
ships as a FontForge `.sfd`. `packaging/subset_prompt_font.py` reads it and
writes the glyphs named in `shiny_egg.ui.icons.PadIcon` as a CFF font, the
format upstream releases; each is a plain cubic outline with no references, so
the outlines come through unchanged. To regenerate it from the upstream
repository's `promptfont.sfd`:

```bash
uv run --with fonttools packaging/subset_prompt_font.py <promptfont.sfd>
```

The OFL lets the font be bundled with a program under another licence, as a
separate work, so long as the font is not sold by itself and travels with its
licence. The subset ships inside the editor under the family name
`PromptFont Subset`, with the licence beside it, and Help > About names the
set.

## The AppImage runtime

The small executable at the front of the Linux AppImage
(`shiny-egg-x86_64.AppImage`), which mounts the image's SquashFS payload and
starts the editor inside it. `appimagetool` puts it there when it packs the
image; no other release asset contains it.

| | |
|---|---|
| Upstream | [AppImage/type2-runtime](https://github.com/AppImage/type2-runtime) |
| Licence | MIT, for the runtime's own code; it is a static executable and carries the libraries it links (among them libfuse, LGPL-2.1, and squashfuse) under their own terms |
| Version | the runtime the `appimagetool` release `.github/workflows/release.yml` pins puts in place |
| Modified | no |

## Qt, via PySide6

The GUI toolkit. Bundled by PyInstaller as part of the application.

| | |
|---|---|
| Upstream | <https://download.qt.io/official_releases/QtForPython/> |
| Licence | LGPL-3.0 |
| Version | pinned in `uv.lock` |

Unmodified; the released application links the upstream wheels, whose source
is available from the upstream above at the version `uv.lock` records.

## System libraries

PyInstaller bundles the shared libraries Qt and the Mesen core link that are
not part of the base system, among them SDL2 (zlib licence) and the X11 and
XCB client libraries (MIT) on Linux. On macOS, SDL2 is sdl2-compat, and the
build adds the SDL3 it loads; both are under the zlib license. They are
unmodified copies of the build machine's distribution packages.

## CPython

The interpreter, bundled by PyInstaller.

| | |
|---|---|
| Upstream | <https://www.python.org/downloads/> |
| Licence | PSF License Agreement |
| Version | 3.12 (`.python-version`) |

## Keeping this file true

`packaging/mesen-pin.json` is the single source of truth for which Mesen
revision a release bundles. When a bundled component is added, removed or
replaced, it changes here in the same commit.
