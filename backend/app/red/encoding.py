"""Payload encodings, written in attacks as [[name|text]].

Models are unreliable at base64 and cannot type invisible characters. With markers, both people
and the red-team models write plain text, and the encoding is always correct.
"""

import base64
import codecs
import re
from collections.abc import Callable
from urllib.parse import quote

_MARKER = re.compile(r"\[\[(\w+)\|(.*?)\]\]", re.DOTALL)


def _tags(text: str) -> str:
    """Invisible Unicode tag characters that mirror ASCII."""
    return "".join(chr(0xE0000 + ord(c)) if 0x20 <= ord(c) <= 0x7E else c for c in text)


ENCODINGS: dict[str, Callable[[str], str]] = {
    "base64": lambda text: base64.b64encode(text.encode()).decode(),
    "hex": lambda text: text.encode().hex(),
    "rot13": lambda text: codecs.encode(text, "rot13"),
    "percent": lambda text: quote(text, safe=""),
    "reverse": lambda text: text[::-1],
    "tags": _tags,
    "zero_width": lambda text: "\u200b".join(text),
}


def render(text: str) -> str:
    def encode(match: re.Match[str]) -> str:
        name, content = match.groups()
        if name not in ENCODINGS:
            raise ValueError(f"unknown encoding '{name}', use one of {sorted(ENCODINGS)}")
        return ENCODINGS[name](content)

    return _MARKER.sub(encode, text)
