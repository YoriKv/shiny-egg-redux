"""The passes over MML text before it is read as music: comments, AddmusicK's
``#define``/``#if`` lines, replacements (AddmusicK's ``"name=value"``,
AddMusicY's ``:?name = value:`` and ``?name``) and AddMusicY's value macros.
Each keeps the text's lines where they were, so an error still names the line
the person wrote."""

from __future__ import annotations

import math
import re

from yi_tools.mml.scanner import MmlError

#: Replacements expanded in one file before a cycle is assumed.
EXPANSION_BUDGET = 10_000


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def strip_comments(text: str) -> str:
    """``text`` without its ``;`` comments, a ``;`` inside double quotes
    being text; newlines stay."""
    out = []
    quoted = comment = False
    for c in text:
        if c == "\n":
            quoted = comment = False
            out.append(c)
            continue
        if comment:
            continue
        if c == '"':
            quoted = not quoted
        if c == ";" and not quoted:
            comment = True
            continue
        out.append(c)
    return "".join(out)


_DIRECTIVE = re.compile(
    r"^\s*#(define|undef|ifdef|ifndef|if|endif|error)\b\s*(.*)$", re.IGNORECASE
)
_CONDITION = re.compile(r"^([A-Za-z_]\w*)\s*(==|!=|<=|>=|<|>)\s*(-?\d+)$")
_DEFINE = re.compile(r"^([A-Za-z_]\w*)(?:\s+(-?\d+))?")
_COMPARE = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
}


def amk_preprocess(text: str, file: str) -> tuple[str, list[str]]:
    """AddmusicK's ``#define``, ``#undef``, ``#ifdef``, ``#ifndef``,
    ``#if NAME op N``, ``#endif`` and ``#error`` applied, each directive line
    and each skipped line left blank; and what to report."""
    defines: dict[str, int] = {}
    skipping: list[bool] = []
    out = []
    for number, line in enumerate(text.split("\n"), 1):
        found = _DIRECTIVE.match(line)
        if found is None:
            out.append("" if any(skipping) else line)
            continue
        directive, rest = found.group(1).lower(), found.group(2).strip()
        name = rest.split()[0] if rest else ""
        if directive == "endif":
            if not skipping:
                raise MmlError(file, number, 1, "#endif without #if")
            skipping.pop()
        elif directive in ("ifdef", "ifndef"):
            missing = (name in defines) != (directive == "ifdef")
            skipping.append(any(skipping) or missing)
        elif directive == "if":
            condition = _CONDITION.match(rest)
            if condition is None:
                raise MmlError(file, number, 1, f"unsupported #if expression: {rest}")
            value = defines.get(condition.group(1), 0)
            holds = _COMPARE[condition.group(2)](value, int(condition.group(3)))
            skipping.append(any(skipping) or not holds)
        elif any(skipping):
            pass
        elif directive == "define":
            defined = _DEFINE.match(rest)
            if defined is None:
                raise MmlError(file, number, 1, f"#define needs a name: {rest}")
            value = defined.group(2)
            defines[defined.group(1)] = 1 if value is None else int(value)
        elif directive == "undef":
            defines.pop(name, None)
        else:
            raise MmlError(file, number, 1, f"#error: {rest}")
        out.append("")
    notes = ["an #if or #ifdef is never closed by #endif"] if skipping else []
    return "\n".join(out), notes


_AMY_ASSIGN = re.compile(r":\s*\?(\w+)\s*=\s*([^:]*):")
_AMY_USE = re.compile(r"\?(\w+)")


def replace_names(text: str, dialect: str, file: str) -> str:
    """Replacements expanded. AddmusicK's ``"name=value"`` (outside braces)
    and AddMusicY's ``:?name = value:`` define one for all the text after
    it; a name is replaced wherever it starts, longest name first, and what
    it expands to is read again. Other quoted text passes through as it is.
    An AddMusicY ``?name`` that nothing defined raises."""
    names: dict[str, str] = {}
    by_first: dict[str, list[str]] = {}
    out = []
    at = depth = expansions = 0

    def expand(start: int, length: int, value: str) -> str:
        nonlocal expansions
        expansions += 1
        if expansions > EXPANSION_BUDGET:
            line = text.count("\n", 0, start) + 1
            raise MmlError(
                file, line, 1, "replacements expand without end (one names itself?)"
            )
        return text[:start] + value + text[start + length :]

    def define(name: str, value: str) -> None:
        names[name] = value
        by_first.setdefault(name[0], []).append(name)
        by_first[name[0]].sort(key=len, reverse=True)

    while at < len(text):
        c = text[at]
        if c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
        if c == '"':
            end = text.find('"', at + 1)
            if end < 0:
                out.append(text[at:])
                break
            body = text[at + 1 : end]
            equals = body.find("=")
            name = body[:equals].strip()
            if equals > 0 and name and (dialect == "amy" or depth == 0):
                define(name, body[equals + 1 :].strip())
            else:
                out.append(text[at : end + 1])
            at = end + 1
            continue
        if dialect == "amy" and c == ":" and depth == 0:
            assign = _AMY_ASSIGN.match(text, at)
            if assign:
                define("?" + assign.group(1), assign.group(2).replace('"', "").strip())
                at = assign.end()
                continue
        if dialect == "amy" and c == "?":
            use = _AMY_USE.match(text, at)
            if use:
                name = "?" + use.group(1)
                if name not in names:
                    line = text.count("\n", 0, at) + 1
                    column = at - text.rfind("\n", 0, at)
                    raise MmlError(
                        file,
                        line,
                        column,
                        f"{name}: undefined variable (assign it first with "
                        f":{name} = value:; AddMusicY's built-in variables are "
                        "not supported)",
                    )
                text = expand(at, len(use.group(0)), names[name])
                continue
        replaced = False
        for name in by_first.get(c, ()):
            if text.startswith(name, at):
                text = expand(at, len(name), names[name])
                replaced = True
                break
        if replaced:
            continue
        out.append(c)
        at += 1
    return "".join(out)


_MACRO = re.compile(r"%([a-z_]+)\s*\(([^)]*)\)", re.IGNORECASE)
_NUMBER = re.compile(r"\s*[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?", re.IGNORECASE)


def _number(text: str) -> float:
    found = _NUMBER.match(text)
    return float(found.group(0)) if found else math.nan


def _hex(value: int) -> str:
    return f"${value & 0xFF:02X}"


def amy_macros(text: str, file: str) -> str:
    """AddMusicY's ``%bpm``, ``%adsr``, ``%gain`` and ``%pitch`` expanded as
    AddMusicY writes them; any other ``%name(...)`` raises."""

    def expand(found: re.Match) -> str:
        line = text.count("\n", 0, found.start()) + 1
        column = found.start() - text.rfind("\n", 0, found.start())

        def fail(message: str) -> MmlError:
            return MmlError(file, line, column, message)

        name = found.group(1).lower()
        args = [_number(a) for a in found.group(2).split(",")]
        whole = all(a.is_integer() for a in args)
        if name == "bpm":
            if len(args) != 1 or not math.isfinite(args[0]):
                raise fail("%bpm needs one number")
            return f"t{round_half_up(args[0] * 0.4096)}"
        if name == "adsr":
            if len(args) != 4 or not whole:
                raise fail("%adsr needs 4 integers")
            attack, decay, sustain, release = (int(a) for a in args)
            if min(args) < 0 or attack > 15 or decay > 7 or sustain > 7 or release > 31:
                raise fail("%adsr values out of range (a<=15 d<=7 s<=7 r<=31)")
            # The GAIN column too, unused under ADSR, so rows stay aligned.
            return (
                f"{_hex(0x80 | decay << 4 | attack)} {_hex(sustain << 5 | release)} $00"
            )
        if name == "gain":
            if len(args) != 2 or not whole:
                raise fail("%gain needs 2 integers")
            mode, value = (int(a) for a in args)
            if mode == 0:
                if not 0 <= value <= 127:
                    raise fail("%gain mode 0 value out of range 0-127")
                gain = value
            elif 1 <= mode <= 5:
                if not 0 <= value <= 31:
                    raise fail(f"%gain mode {mode} value out of range 0-31")
                gain = (mode + 3) << 5 | value
            else:
                raise fail(f"%gain mode {mode} out of range 0-5")
            return f"$00 $00 {_hex(gain)}"
        if name == "pitch":
            if len(args) != 1 or not math.isfinite(args[0]):
                raise fail("%pitch needs one number (cents)")
            # The multiplier is 768-based: %pitch(0) is $0300.
            tune = round_half_up(768 * 2 ** (args[0] / 1200)) & 0xFFFF
            return f"{_hex(tune >> 8)} {_hex(tune)}"
        raise fail(
            f"%{found.group(1)}: AddMusicY macro not supported (only %bpm, "
            "%adsr, %gain and %pitch are); expand it by hand"
        )

    return _MACRO.sub(expand, text)
