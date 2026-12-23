"""Reading MML text a character at a time, AddmusicK's replacements expanded
where it expands them, and the error that names where."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

#: A UTF-8 byte order mark and a no-break space count as space: files carry
#: both, and AddmusicK reads past them.
SPACE = frozenset(" \t\r\n﻿\xa0")
DIGITS = frozenset("0123456789")
HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


#: Replacements expanded in one file before a cycle is assumed.
EXPANSION_BUDGET = 10_000


class MmlError(ValueError):
    """MML this compiler cannot compile, at a place in a file."""

    def __init__(self, file: str, line: int, column: int, message: str) -> None:
        super().__init__(f"{file}:{line}:{column}: {message}")
        self.file = file
        self.line = line
        self.column = column
        self.message = message


@dataclass(frozen=True)
class Names:
    """AddmusicK's ``"name=value"`` replacements defined so far."""

    values: dict[str, str] = field(default_factory=dict)
    #: Any of the names, the longest first.
    pattern: re.Pattern[str] | None = None

    def define(self, name: str, value: str) -> Names:
        values = {**self.values, name: value}
        longest = sorted(values, key=len, reverse=True)
        return Names(values, re.compile("|".join(map(re.escape, longest))))


@dataclass(frozen=True)
class Excerpt:
    """Text to read later: where each character came from, and the
    replacements defined where it stands."""

    src: str
    origins: list[int]
    names: Names


class Scanner:
    """A position in ``src``, the text given to :meth:`load` with the
    replacements read so far expanded in it. ``origins`` holds, for each
    character of ``src`` and its end, the offset in the given text it came
    from; expanded text came from the name it replaced."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.names = Names()
        self.expansions = 0
        self.load("")

    def load(self, text: str) -> None:
        self.text = self.src = text
        self.origins = list(range(len(text) + 1))
        self.pos = 0

    def place(self) -> int:
        """The offset in the given text of what is read next."""
        return self.origins[min(self.pos, len(self.src))]

    def fail(self, message: str, at: int | None = None) -> MmlError:
        """The error to raise, at offset ``at`` of the given text or here."""
        at = self.place() if at is None else at
        line = self.text.count("\n", 0, at) + 1
        return MmlError(self.file, line, at - self.text.rfind("\n", 0, at), message)

    # --- Replacements ---------------------------------------------------------

    def expand(self) -> None:
        """Replace the name that starts here, if one does, until none does."""
        while self.names.pattern is not None:
            found = self.names.pattern.match(self.src, self.pos)
            if found is None:
                return
            self.expansions += 1
            if self.expansions > EXPANSION_BUDGET:
                raise self.fail("replacements expand without end (one names itself?)")
            value = self.names.values[found.group()]
            self.origins[self.pos : found.end()] = [self.place()] * len(value)
            self.src = self.src[: self.pos] + value + self.src[found.end() :]

    def skip_to_command(self) -> None:
        """Past space to the next command, a name expanded wherever one
        starts on the way."""
        self.expand()
        while self.peek() in SPACE:
            self.next()
            self.expand()

    def excerpt(self, start: int, end: int) -> Excerpt:
        return Excerpt(self.src[start:end], self.origins[start : end + 1], self.names)

    # --- Characters -----------------------------------------------------------

    def at_end(self) -> bool:
        return self.pos >= len(self.src)

    def peek(self) -> str:
        return self.src[self.pos] if self.pos < len(self.src) else ""

    def next(self) -> str:
        c = self.peek()
        self.pos += 1
        return c

    def back(self, count: int) -> None:
        """Step back over ``count`` characters."""
        self.pos -= count

    def skip_space(self) -> None:
        while self.peek() in SPACE:
            self.next()

    def skip_blanks(self) -> None:
        """Spaces and tabs only, where a newline means something."""
        while self.peek() in (" ", "\t"):
            self.next()

    def word(self, stop: str = "") -> str:
        """Characters up to the next space or one of ``stop``."""
        found = ""
        while (
            not self.at_end() and self.peek() not in SPACE and self.peek() not in stop
        ):
            found += self.next()
        return found

    def try_int(self) -> int | None:
        """The number here, ``None`` when there is none. Only a name right
        here is expanded: after a space, one is a command of its own."""
        self.expand()
        self.skip_space()
        text = ""
        while self.peek() in DIGITS:
            text += self.next()
        return int(text) if text else None

    def read_int(self, what: str, signed: bool = False) -> int:
        self.skip_space()
        self.expand()
        text = ""
        if signed and self.peek() in ("-", "+"):
            text += self.next()
        while self.peek() in DIGITS:
            text += self.next()
        if text in ("", "-", "+"):
            raise self.fail(f"expected a number for {what}")
        return int(text)

    def read_comma_int(self, what: str, signed: bool = False) -> int:
        self.skip_space()
        if self.peek() != ",":
            raise self.fail(f"expected ',' before {what}")
        self.next()
        return self.read_int(what, signed)

    def try_hex_byte(self) -> int | None:
        """``$X`` or ``$XX``; ``None``, having read nothing, when no hex
        follows."""
        self.skip_space()
        if self.peek() != "$":
            return None
        save = self.pos
        self.next()
        digits = self.hex_digits()
        if not digits:
            self.pos = save
            return None
        return int(digits, 16)

    def read_hex_byte(self, what: str) -> int:
        value = self.try_hex_byte()
        if value is None:
            raise self.fail(f"expected a $XX hex byte for {what}")
        return value

    def hex_digits(self) -> str:
        """Up to two hex digits."""
        self.expand()
        found = ""
        while self.peek() in HEX_DIGITS and len(found) < 2:
            found += self.next()
        return found

    def read_quoted(self, what: str) -> str:
        self.skip_space()
        if self.peek() != '"':
            raise self.fail(f"expected a quoted string for {what}")
        self.next()
        text = ""
        while not self.at_end() and self.peek() not in ('"', "\n"):
            text += self.next()
        if self.peek() != '"':
            raise self.fail(f"unterminated quote for {what}")
        self.next()
        return text

    def expect(self, char: str, what: str) -> None:
        self.skip_space()
        if self.peek() != char:
            raise self.fail(f"expected '{char}' {what}")
        self.next()


def to_byte(scanner: Scanner, value: int, what: str) -> int:
    """A signed or unsigned MML parameter, -128 to 255, as a byte."""
    if not -128 <= value <= 255:
        raise scanner.fail(f"{what} out of range: {value}")
    return value & 0xFF
