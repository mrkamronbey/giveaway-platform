"""Check admin-written texts against the HTML subset Telegram accepts.

Telegram rejects the whole message on a malformed tag, so a typo in a saved
text would silence the bot for every user.
"""
from __future__ import annotations

import re

_TAGS = {
    "b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "code", "pre",
    "a", "blockquote", "tg-spoiler", "tg-emoji", "span",
}
_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)((?:\s+[a-zA-Z-]+(?:=(?:\"[^\"<>]*\"|'[^'<>]*'))?)*)\s*>")
_SPAN_RE = re.compile(r"""\s+class=["']tg-spoiler["']""")
_EMOJI_RE = re.compile(r"""\s+emoji-id=["']\d+["']""")


def html_error(text: str) -> str | None:
    """Human-readable problem, or None when Telegram will accept the text."""
    stack: list[str] = []
    pos = 0
    while (pos := text.find("<", pos)) >= 0:
        match = _TAG_RE.match(text, pos)
        if match is None:
            return f"HTML xato: «{text[pos:pos + 20]}». Oddiy «<» belgisi o'rniga &lt; yozing"
        closing, tag, attrs = match.group(1), match.group(2).lower(), match.group(3)
        if tag not in _TAGS:
            return f"Telegram <{tag}> tegini qo'llamaydi"
        if closing:
            if not stack or stack.pop() != tag:
                return f"</{tag}> tegi noto'g'ri joyda yopilgan"
        elif tag == "span" and not _SPAN_RE.fullmatch(attrs) or tag == "tg-emoji" and not _EMOJI_RE.fullmatch(attrs):
            return f"<{tag}> tegining atributi noto'g'ri"
        else:
            stack.append(tag)
        pos = match.end()
    return f"<{stack[-1]}> tegi yopilmagan" if stack else None


def is_html_message(key: str) -> bool:
    """Button labels, status snippets and the texts people send themselves are plain text."""
    return not key.startswith(("button_", "eligible_")) and key not in ("share_text", "winner_congrats", "winner_claim")
