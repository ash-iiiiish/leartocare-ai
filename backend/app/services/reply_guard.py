"""Cleans model output and rejects replies that are unsafe to show or speak."""

import re

# Short replies also avoid speech synthesis cutting off long utterances.
MAX_REPLY_CHARS = 400

_MARKDOWN = re.compile(r"\*\*|```|^\s*(#{1,6}\s|[-*•]\s|\d+\.\s)", re.MULTILINE)
_STAGE_DIRECTION = re.compile(r"\*[^*\n]*\*|\[[^\]\n]*\]|\([^)\n]*\)")
_OUT_OF_CHARACTER = re.compile(
    r"\b(as an ai|i am an ai|i'm an ai|language model|ai assistant|chatgpt|openai"
    r"|system prompt|role[- ]?play|simulation|how (can|may) i (help|assist) you)\b",
    re.IGNORECASE,
)


def clean_reply(raw: str, name: str) -> str | None:
    """Return speakable text, or None if the reply must be discarded."""
    text = raw.replace("\u2019", "'").strip()
    if _MARKDOWN.search(text):
        return None
    text = _STAGE_DIRECTION.sub(" ", text)
    text = re.sub(rf"^\s*{re.escape(name)}\s*:", "", text, flags=re.IGNORECASE)
    text = " ".join(text.split()).strip('"\u201c\u201d ')
    if not text or len(text) > MAX_REPLY_CHARS or _OUT_OF_CHARACTER.search(text):
        return None
    return text
