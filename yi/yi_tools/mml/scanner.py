"""Reading MML text a character at a time, and the error that names where."""

from __future__ import annotations

#: A UTF-8 byte order mark and a no-break space count as space: files carry
#: both, and AddmusicK reads past them.
SPACE = frozenset(" \t\r\n﻿\xa0")
DIGITS = frozenset("0123456789")
HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


class MmlError(ValueError):
    """MML this compiler cannot compile, at a place in a file."""

    def __init__(self, file: str, line: int, column: int, message: str) -> None:
        super().__init__(f"{file}:{line}:{column}: {message}")
        self.file = file
        self.line = line
        self.column = column
        self.message = message


class Scanner:
    """A position in ``src``, with its line and column."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.src = ""
        self.pos = 0
        self.line = 1
        self.line_start = 0

    def fail(self, message: str) -> MmlError:
        return MmlError(self.file, self.line, self.pos - self.line_start + 1, message)

    def at_end(self) -> bool:
        return self.pos >= len(self.src)

    def peek(self) -> str:
        return self.src[self.pos] if self.pos < len(self.src) else ""

    def next(self) -> str:
        c = self.peek()
        self.pos += 1
        if c == "\n":
            self.line += 1
            self.line_start = self.pos
        return c

    def back(self, count: int) -> None:
        """Step back over ``count`` characters of the current line."""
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

    def read_int(self, what: str, signed: bool = False) -> int:
        self.skip_space()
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
        digits = ""
        while self.peek() in HEX_DIGITS and len(digits) < 2:
            digits += self.next()
        if not digits:
            self.pos = save
            return None
        return int(digits, 16)

    def read_hex_byte(self, what: str) -> int:
        value = self.try_hex_byte()
        if value is None:
            raise self.fail(f"expected a $XX hex byte for {what}")
        return value

    def hex_digits(self, limit: int | None = None) -> str:
        found = ""
        while self.peek() in HEX_DIGITS:
            if limit is not None and len(found) == limit:
                break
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
