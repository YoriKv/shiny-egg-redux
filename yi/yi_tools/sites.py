"""What a reader of a foreign image names and what a feature's identification
answers, apart from :mod:`yi_tools.foreign`, which reads the image, so that
the modules that define a feature can import them without that module's
imports.

A :class:`Site` is an instruction of the stock build a reader trusts while
its opcode is stock's; a :class:`Step` is one in a routine a build of this
editor adds. A feature's ``identify(rom)`` (:data:`yi_tools.features.IDENTIFIED_BY`)
answers an :class:`Identified`: whether the image holds the feature, what of
the image is its own, and the places a reader of its data needs.
:func:`hooked` is the check every hooking feature starts with, and
:func:`hook_ranges` its hooks' image ranges.

Standard library only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: An image range, ``(start, end)``.
type Range = tuple[int, int]


class CannotLocate(ValueError):
    """Data the game reaches through a site that cannot be found in this
    image: the site's code differs from stock's, or what it points at is not
    in the image."""


@dataclass(frozen=True)
class Site:
    """An instruction that reads data, at ``offset`` bytes into the stock
    build's ``label``: its opcode byte there, its operand of ``width`` bytes
    after it. A 16-bit operand is an address in a bank: the low byte of
    ``bank``'s operand, an immediate the code puts in the data bank, or with
    none the bank of the code itself, which the stock code reads its own
    bank's tables in."""

    label: str
    offset: int
    width: int = 3
    bank: Site | None = None

    def __str__(self) -> str:
        return f"{self.label}+${self.offset:X}" if self.offset else self.label


@dataclass(frozen=True)
class Step:
    """An instruction ``offset`` bytes into a routine that is at no stock
    label: code a build of this editor adds, reached through a hook's
    operand. ``opcode`` is the one the build assembles there, which the image
    must hold, as a :class:`Site` must hold stock's; ``routine`` names the
    routine in a message."""

    routine: str
    offset: int
    opcode: int
    width: int = 3

    def __str__(self) -> str:
        return f"{self.routine}+${self.offset:X}" if self.offset else self.routine


#: The ``JSL`` opcode a hook is assembled to, and the ``JML`` of a hook
#: whose routine jumps back.
JSL = 0x22
JML = 0x5C
#: ``LDA.l`` with X, and ``LDA.l``.
LDA_LONG_X = 0xBF
LDA_LONG = 0xAF


class Holding(Enum):
    """Whether an image holds a feature."""

    HELD = "held"
    PARTLY = "partly"
    NONE = "none"


@dataclass(frozen=True)
class Identified:
    """A feature in an image, as its own identification finds it: whether
    the image holds it, and why where it holds part of it."""

    state: Holding
    why: str = ""
    #: The image ranges of its hook sites, whatever the image holds there.
    hooks: tuple[Range, ...] = ()
    #: The image ranges that are the feature's own: its hooks, its routines
    #: and the data its build lays that no reader claims.
    ranges: tuple[Range, ...] = ()
    #: The places a reader of its data needs, by name: bus addresses.
    places: Mapping[str, int] = field(default_factory=dict)

    def place(self, name: str) -> int:
        """The bus address of the place ``name`` in a held image;
        :class:`CannotLocate` saying why otherwise."""
        if self.state is Holding.PARTLY:
            raise CannotLocate(self.why)
        if self.state is Holding.NONE:
            raise CannotLocate("the image does not hold the feature")
        return self.places[name]


@dataclass(frozen=True)
class Hook:
    """Where a build of this editor puts a ``JSL`` to a feature's routine
    in stock code, or the ``opcode`` given: at ``site``, in place of
    ``displaced`` bytes of stock's."""

    site: Site
    displaced: int
    opcode: int = JSL


def hook_ranges(rom: Rom, hooks: Iterable[Hook]) -> tuple[Range, ...]:
    """The image range of each of ``hooks``' sites in ``rom``: its
    ``displaced`` bytes."""
    return tuple(
        (at, at + hook.displaced)
        for hook in hooks
        for at in (rom.site_offset(hook.site),)
    )


def hooked(rom: Rom, hooks: Iterable[Hook], name: str) -> Identified | None:
    """``None`` where every one of ``hooks`` holds its opcode in ``rom``;
    otherwise the feature ``name`` identified from them alone: not held
    where every site holds stock's bytes, partly held, said why, where some
    do and others hold their opcode or a site holds neither."""
    hooks = tuple(hooks)
    sites = hook_ranges(rom, hooks)
    stock: list[str] = []
    jsl: list[str] = []
    for hook, (start, end) in zip(hooks, sites, strict=True):
        if rom.image[start:end] == rom.stock_image[start:end]:
            stock.append(str(hook.site))
        elif rom.image[start] == hook.opcode:
            jsl.append(str(hook.site))
        else:
            return Identified(
                Holding.PARTLY,
                f"the code at {hook.site} is neither the stock cartridge's nor "
                f"{_possessive(name)} hook: its opcode is ${rom.image[start]:02X}",
                sites,
                sites,
            )
    if not jsl:
        return Identified(Holding.NONE, hooks=sites)
    if stock:
        return Identified(
            Holding.PARTLY,
            f"{_possessive(name)} hooks are at {', '.join(jsl)} "
            f"but not at {', '.join(stock)}",
            sites,
            sites,
        )
    return None


def _possessive(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def listed(found: Iterable[tuple[int, str]]) -> dict[int, list[str]]:
    """``found``, pairs of an address and a reader of it, as :func:`agreed`
    takes them: each address's readers, in order."""
    out: dict[int, list[str]] = {}
    for address, where in found:
        out.setdefault(address, []).append(where)
    return out


def agreed(
    found: Mapping[int, list[str]],
    name: str,
    spelled: Callable[[int], str] = "${:06X}".format,
) -> int:
    """The one address of ``name`` its readers found, each listed under the
    address it found; :class:`CannotLocate` naming them where they disagree,
    each address ``spelled``."""
    if len(found) > 1:
        said = "; ".join(
            f"{', '.join(where)} at {spelled(at)}" for at, where in found.items()
        )
        raise CannotLocate(f"the readers of {name} disagree: {said}")
    return next(iter(found))
