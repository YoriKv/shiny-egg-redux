"""Which of this editor's features an image was built with: each feature
identifies itself (:func:`yi_tools.features.identification`), and this
module only asks.

A feature's answer (:class:`yi_tools.foreign.Identified`) says whether the
image holds it, partly holds it (and why), or not; what of the image is its
own; and the places a kind reading its data needs. Each feature is asked
once per :class:`~yi_tools.foreign.Rom`. What a held feature owns is claimed
by the framework (:func:`claims`), as the checksum is; a partly held one's
stays in what no kind imports, named by it. Identifying switches nothing on
in a project: the kinds decide that.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass
from weakref import WeakKeyDictionary

from yi_tools.features import FEATURES, Feature, identification
from yi_tools.foreign import CannotLocate, Holding, Identified, Range, Rom


@dataclass(frozen=True)
class Identity:
    """One feature in one image, as it identifies itself."""

    feature: Feature
    found: Identified

    @property
    def state(self) -> Holding:
        return self.found.state

    @property
    def why(self) -> str:
        """Why its data cannot be read from an image that partly holds it: a
        feature's identification knows the code this editor's build has alone."""
        return (
            f"another version of the editor built {self.feature.name}, or only "
            f"part of it is there: {self.found.why}"
        )

    @property
    def hooks(self) -> tuple[Range, ...]:
        return self.found.hooks

    @property
    def ranges(self) -> tuple[Range, ...]:
        return self.found.ranges

    def place(self, name: str) -> int:
        """The bus address of the feature's place ``name``;
        :class:`CannotLocate` saying why where the image does not hold it."""
        if self.state is Holding.NONE:
            raise CannotLocate(f"the image does not hold {self.feature.name}")
        if self.state is Holding.PARTLY:
            raise CannotLocate(self.why)
        return self.found.place(name)

    @property
    def name(self) -> str:
        """The feature's code, as what no kind imports names it."""
        return f"{possessive(self.feature.name)} code, changed"


def possessive(name: str) -> str:
    """``name`` owning something: ``Custom tiles'``."""
    return f"{name}'" if name.endswith("s") else f"{name}'s"


_FOUND: WeakKeyDictionary[Rom, dict[str, Identity]] = WeakKeyDictionary()


def identity(rom: Rom, feature: Feature) -> Identity:
    """``feature`` in ``rom``, asked of the feature the first time. A
    feature that provides no identification is not one a kind asks for."""
    found = _FOUND.setdefault(rom, {})
    if feature.id not in found:
        identify = identification(feature)
        if identify is None:
            raise ValueError(f"{feature.name} provides no identification")
        found[feature.id] = Identity(feature, identify(rom))
    return found[feature.id]


def identities(rom: Rom) -> tuple[Identity, ...]:
    """Every feature that identifies itself, in :data:`FEATURES` order."""
    return tuple(identity(rom, one) for one in FEATURES.values() if identification(one))


def held(rom: Rom, feature: Feature) -> bool:
    """Whether ``rom`` holds ``feature``; :class:`CannotLocate` saying why
    where it holds part of it."""
    found = identity(rom, feature)
    if found.state is Holding.PARTLY:
        raise CannotLocate(found.why)
    return found.state is Holding.HELD


def claims(rom: Rom) -> tuple[Range, ...]:
    """What the features ``rom`` holds own."""
    return tuple(
        one
        for found in identities(rom)
        if found.state is Holding.HELD
        for one in found.ranges
    )
