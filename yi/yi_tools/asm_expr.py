"""asar's integer expressions, read as asar reads them or not at all.

Numbers are ``$`` hex, ``%`` binary, decimal and ``'c'``; names are
``!defines`` and labels, which a caller's resolver gives values; the
operators are C's arithmetic, bitwise, comparison and logical ones and
parentheses; the functions ``defined``, ``not`` and ``stringsequal``.

asar reads arithmetic left to right by default, but a source written for C's
precedence reads the same either way, so an expression is read both ways and
ruled on only when the two agree. :func:`evaluate` answers ``None`` for
anything it cannot rule on, or with ``strict`` raises :class:`ExpressionError`
naming why.

Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Callable

type Resolver = Callable[[str], int | None]


class ExpressionError(ValueError):
    """An expression that cannot be ruled on: one this does not read, one
    naming something unresolved, or one whose value depends on the reading."""


_TOKEN = re.compile(
    r"""\s*(?:
      (?P<hex>\$[0-9A-Fa-f]+)
    | (?P<dec>[0-9]+)
    | (?P<char>'.')
    | (?P<string>"[^"]*")
    | (?P<define>![A-Za-z_]\w*)
    | (?P<name>[A-Za-z_][\w.]*)
    | (?P<op>&&|\|\||==|!=|<=|>=|<<|>>|\*\*|[-+*/%&|^~()<>=,])
    )""",
    re.VERBOSE,
)
_BINARY = re.compile(r"%[01]+")

#: Arithmetic operators by precedence, loosest first, as C has them.
_LEVELS = (("|",), ("^",), ("&",), ("<<", ">>"), ("+", "-"), ("*", "/", "%"))
_ARITHMETIC = frozenset(operator for level in _LEVELS for operator in level) | {"**"}
_COMPARISONS = ("==", "!=", "<=", ">=", "<", ">", "=")


class _Unparsed(Exception):
    """An expression this does not read."""


def _unknown(_name: str) -> None:
    return None


def evaluate(
    text: str,
    resolve: Resolver = _unknown,
    defined: Resolver = _unknown,
    *,
    strict: bool = False,
) -> int | None:
    """The integer ``text`` comes to; ``None`` where it cannot be ruled on.

    ``resolve`` gives a name's value, a ``!define`` with its ``!``, or
    ``None`` for unknown; ``defined`` answers ``defined("name")``: 1, 0, or
    ``None``. ``strict`` raises :class:`ExpressionError` where the answer
    would be ``None``."""
    name = _strictly(resolve) if strict else resolve
    try:
        tokens = _tokens(text)
        if not tokens:
            raise _Unparsed
        readings = {
            _Parser(tokens, ordered, name, defined).whole() for ordered in (True, False)
        }
    except (_Unparsed, OverflowError, ValueError) as error:
        if strict:
            if isinstance(error, ExpressionError):
                raise
            raise ExpressionError(f"cannot read {text!r}") from error
        return None
    if len(readings) != 1:
        if strict:
            raise ExpressionError(f"{text!r} depends on the reading")
        return None
    value = readings.pop()
    if value is None and strict:
        raise ExpressionError(f"cannot rule on {text!r}")
    return value


def _strictly(resolve: Resolver) -> Resolver:
    def resolved(name: str) -> int:
        value = resolve(name)
        if value is None:
            raise ExpressionError(f"{name} is not set")
        return value

    return resolved


def _tokens(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    at = 0
    while at < len(text):
        if text[at:].strip() == "":
            break
        operand_next = not found or (found[-1][0] == "op" and found[-1][1] != ")")
        stripped = len(text) - len(text[at:].lstrip())
        if operand_next and (binary := _BINARY.match(text, stripped)):
            found.append(("num", str(int(binary[0][1:], 2))))
            at = binary.end()
            continue
        match = _TOKEN.match(text, at)
        if match is None or match.end() == at:
            raise _Unparsed(text)
        kind = match.lastgroup
        value = match[kind]
        if kind == "hex":
            found.append(("num", str(int(value[1:], 16))))
        elif kind == "dec":
            found.append(("num", value))
        elif kind == "char":
            found.append(("num", str(ord(value[1]))))
        else:
            found.append((kind, value))
        at = match.end()
    return found


class _Parser:
    """One reading of an expression's tokens: ``ordered`` reads arithmetic
    left to right, as asar does by default, and otherwise by C's
    precedence; comparisons and the logical operators are looser in both."""

    def __init__(
        self,
        tokens: list[tuple[str, str]],
        ordered: bool,
        resolve: Resolver,
        defined: Resolver,
    ) -> None:
        self._tokens = tokens
        self._at = 0
        self._ordered = ordered
        self._resolve = resolve
        self._defined = defined

    def whole(self) -> int | None:
        value = self._or()
        if self._at != len(self._tokens):
            raise _Unparsed
        return value

    def _peek(self) -> str | None:
        if self._at < len(self._tokens):
            return self._tokens[self._at][1]
        return None

    def _take(self) -> tuple[str, str]:
        if self._at >= len(self._tokens):
            raise _Unparsed
        self._at += 1
        return self._tokens[self._at - 1]

    def _or(self) -> int | None:
        value = self._and()
        while self._peek() == "||":
            self._take()
            right = self._and()
            if value or right:
                value = 1
            elif value is None or right is None:
                value = None
        return value

    def _and(self) -> int | None:
        value = self._comparison()
        while self._peek() == "&&":
            self._take()
            right = self._comparison()
            if value == 0 or right == 0:
                value = 0
            elif value is None or right is None:
                value = None
            else:
                value = 1
        return value

    def _comparison(self) -> int | None:
        left = self._arithmetic()
        operator = self._peek()
        if operator not in _COMPARISONS:
            return left
        self._take()
        right = self._arithmetic()
        if left is None or right is None:
            return None
        return int(
            {
                "==": left == right,
                "=": left == right,
                "!=": left != right,
                "<=": left <= right,
                ">=": left >= right,
                "<": left < right,
                ">": left > right,
            }[operator]
        )

    def _arithmetic(self) -> int | None:
        if not self._ordered:
            return self._level(0)
        value = self._unary()
        while (operator := self._peek()) in _ARITHMETIC:
            self._take()
            value = _apply(operator, value, self._unary())
        return value

    def _level(self, level: int) -> int | None:
        if level == len(_LEVELS):
            return self._unary()
        value = self._level(level + 1)
        while (operator := self._peek()) in _LEVELS[level]:
            self._take()
            value = _apply(operator, value, self._level(level + 1))
        return value

    def _unary(self) -> int | None:
        operator = self._peek()
        if operator in ("-", "~", "+"):
            self._take()
            value = self._unary()
            if value is None:
                return None
            return {"-": -value, "~": ~value, "+": value}[operator]
        return self._primary()

    def _primary(self) -> int | None:
        kind, value = self._take()
        if kind == "num":
            return int(value)
        if value == "(" and kind == "op":
            inner = self._or()
            if self._take() != ("op", ")"):
                raise _Unparsed
            return inner
        if kind == "name" and self._peek() == "(":
            return self._call(value.lower())
        if kind in ("name", "define"):
            return self._resolve(value)
        raise _Unparsed

    def _call(self, function: str) -> int | None:
        self._take()
        arguments: list[tuple[str, int | str | None]] = []
        while self._peek() != ")":
            kind, text = (
                self._tokens[self._at] if self._at < len(self._tokens) else ("", "")
            )
            if kind == "string":
                self._take()
                arguments.append(("string", text[1:-1]))
            else:
                arguments.append(("value", self._or()))
            if self._peek() == ",":
                self._take()
            elif self._peek() != ")":
                raise _Unparsed
        self._take()
        strings = [value for kind, value in arguments if kind == "string"]
        if function == "defined" and len(arguments) == 1 and strings:
            return self._defined(strings[0])
        if function == "not" and len(arguments) == 1 and not strings:
            value = arguments[0][1]
            return None if value is None else int(value == 0)
        if function == "stringsequal" and len(strings) == 2 == len(arguments):
            return int(strings[0] == strings[1])
        return None


def _apply(operator: str, left: int | None, right: int | None) -> int | None:
    if left is None or right is None:
        return None
    if operator in ("/", "%") and right == 0:
        return None
    if operator in ("<<", ">>", "**") and right < 0:
        return None
    return {
        "|": lambda: left | right,
        "^": lambda: left ^ right,
        "&": lambda: left & right,
        "<<": lambda: left << right,
        ">>": lambda: left >> right,
        "+": lambda: left + right,
        "-": lambda: left - right,
        "*": lambda: left * right,
        "/": lambda: int(left / right),
        "%": lambda: left % right,
        "**": lambda: left**right,
    }[operator]()
