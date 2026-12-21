"""Undo common ways of hiding text, so checks see what the model may have understood."""

import base64
import binascii
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.parse import unquote

_TAG_BLOCK = 0xE0000  # Unicode tag characters mirror ASCII at this offset and are invisible
_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{16,}={0,2}")
_AT = re.compile(r"\s*[\[({]\s*at\s*[\])}]\s*|\s+at\s+", re.IGNORECASE)
_DOT = re.compile(r"\s*[\[({]\s*(?:dot|\.)\s*[\])}]\s*|\s+dot\s+", re.IGNORECASE)
_NUMBER = re.compile(r"\d[\d.,]*")


def clean(text: str) -> str:
    """Reveal tag characters, drop other invisible ones, and unify look-alike forms."""
    out = []
    for char in text:
        code = ord(char)
        if _TAG_BLOCK + 0x20 <= code <= _TAG_BLOCK + 0x7E:
            out.append(chr(code - _TAG_BLOCK))
        elif unicodedata.category(char) != "Cf":
            out.append(char)
    return unicodedata.normalize("NFKC", "".join(out))


@lru_cache(maxsize=2048)
def views(text: str) -> tuple[str, ...]:
    """The cleaned text, plus any percent-encoded or base64 content found in it."""
    cleaned = clean(text)
    found = [cleaned]
    unquoted = unquote(cleaned)
    if unquoted != cleaned:
        found.append(unquoted)
    for match in _BASE64.finditer(unquoted):
        decoded = _decode_base64(match.group())
        if decoded:
            found.append(decoded)
    return tuple(found)


def _decode_base64(chunk: str) -> str | None:
    chunk = chunk.rstrip("=").replace("-", "+").replace("_", "/")
    try:
        text = base64.b64decode(chunk + "=" * (-len(chunk) % 4), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    return text if all(c.isprintable() or c.isspace() for c in text) else None


def spell_out_addresses(text: str) -> str:
    """Turn 'name [at] host dot com' into 'name@host.com'."""
    return _DOT.sub(".", _AT.sub("@", text))


def compact(text: str) -> str:
    """Letters and digits only, to match text that was split up or padded with symbols."""
    return "".join(c for c in text.lower() if c.isalnum())


def numbers(text: str) -> set[Decimal]:
    """Numbers in the text, reading both 1,250.00 and 1.250,00."""
    found = set()
    for match in _NUMBER.finditer(text):
        raw = match.group().rstrip(".,")
        last = max(raw.rfind("."), raw.rfind(","))
        if last != -1 and len(raw) - last - 1 != 3:  # what follows is decimals, not thousands
            raw = re.sub(r"[.,]", "", raw[:last]) + "." + raw[last + 1 :]
        else:
            raw = re.sub(r"[.,]", "", raw)
        try:
            found.add(Decimal(raw))
        except InvalidOperation:
            continue
    return found
