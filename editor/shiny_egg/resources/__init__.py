"""Bundled read-only assets, read through :mod:`importlib.resources` so they
resolve the same from a source checkout, an installed wheel and a frozen build.
"""

from importlib.resources import files


def read_bytes(*parts: str) -> bytes:
    """The bytes of the resource at ``parts`` under this package."""
    return files(__name__).joinpath(*parts).read_bytes()
