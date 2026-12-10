"""The one rule every search box in the editor follows: a text is found when it
holds every word typed, case ignored. Qt-free."""

from __future__ import annotations


def holds_words(text: str, query: str) -> bool:
    """Whether ``text`` holds every whitespace-separated word of ``query``,
    case ignored; a blank ``query`` is held by any text."""
    lowered = text.lower()
    return all(word in lowered for word in query.lower().split())
