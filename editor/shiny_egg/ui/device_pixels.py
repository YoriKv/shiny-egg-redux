"""A zoom made whole in the screen's own pixels.

On a display scaled to 125% or 150% a logical pixel is 1.25 or 1.5 physical
ones, so a whole logical zoom is not a whole physical one, and a
nearest-neighbour blit lands its columns unevenly: 2, 1, 2, 1 wide. A
:class:`Magnification` is what a requested zoom lands on instead: a whole
ratio of physical pixels to picture pixels, ``across`` physical pixels for
every ``per`` picture pixels, one of the two always 1. Enlarged, every picture
pixel covers as many physical pixels as the next; shrunk, every physical pixel
shows as many picture pixels as the next. The picture is drawn at that, and
every hit-test is the inverse of that draw, through :meth:`pixel`.

Plain numbers, so it is tested over the ratios with no screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor

#: What a logical position that is an exact physical one may be off by in
#: floating point: ``4 / 3 * 1.5`` is physical pixel 2.
_SLACK = 1e-6


@dataclass(frozen=True)
class Magnification:
    """``across`` physical pixels for every ``per`` picture pixels, on a
    screen of ``ratio`` physical pixels a logical one. One of ``across`` and
    ``per`` is 1."""

    across: int
    per: int
    ratio: float

    @classmethod
    def of(cls, zoom: float, ratio: float) -> Magnification:
        """``zoom`` as it lands on a screen of ``ratio``, rounded half up as
        the blit rounds its own edges: enlarged, to whole physical pixels a
        picture pixel; shrunk, to whole picture pixels a physical pixel."""
        scaled = zoom * ratio
        if scaled >= 1:
            return cls(floor(scaled + 0.5), 1, ratio)
        return cls(1, max(1, floor(1 / scaled + 0.5)), ratio)

    @property
    def logical(self) -> float:
        """Logical pixels a picture pixel: what a scroll anchor measures by."""
        return self.across / self.per / self.ratio

    def extent(self, pixels: int) -> int:
        """The logical pixels ``pixels`` of the picture need: every one the
        last physical pixel reaches into."""
        return ceil(self.end(pixels) / self.ratio - _SLACK)

    def physical(self, logical: float) -> int:
        """The physical pixel under a logical position."""
        return floor(logical * self.ratio + _SLACK)

    def physical_end(self, logical: float) -> int:
        """The first physical pixel at or after a logical position: the far
        side of an exposed rectangle."""
        return ceil(logical * self.ratio - _SLACK)

    def start(self, pixel: int) -> int:
        """The first physical pixel picture ``pixel`` is drawn on, counted
        from the picture's corner."""
        return pixel * self.across // self.per

    def last(self, pixel: int) -> int:
        """The last physical pixel picture ``pixel`` is drawn on: the
        ``start`` again when shrunk."""
        return ((pixel + 1) * self.across - 1) // self.per

    def span(self, first: int, count: int) -> tuple[int, int]:
        """The first physical pixel ``count`` picture pixels from ``first``
        are drawn on, and how many physical pixels they cover."""
        start = self.start(first)
        return start, self.last(first + count - 1) + 1 - start

    def end(self, pixels: int) -> int:
        """The physical pixels ``pixels`` of the picture reach across: every
        one that shows any part of them."""
        return -(-pixels * self.across // self.per)

    def of_physical(self, physical: int) -> int:
        """The picture pixel drawn at ``physical``, counted from the
        picture's corner: the first of the ``per`` there when shrunk."""
        return physical * self.per // self.across

    def pixel(self, logical: float, origin: int = 0) -> int:
        """The picture pixel drawn under a logical position, on an axis whose
        picture corner is physical pixel ``origin``. Floored, so a position
        before the picture is negative, not its first column."""
        return self.of_physical(self.physical(logical) - origin)
