"""Backstop for a reply that agrees to shower when the rules say she would not.

The model also reports agreement itself. These phrases catch obvious cases where
that report is wrong; they are not a complete test of meaning.
"""

import re

_AGREEMENT = re.compile(
    r"\b(i'll|i will|i can|i'm ready|i am ready|let's|let us|i'd like to|happy to)\b"
    r"[^.?!]{0,30}\b(shower|wash)\b"
    r"|\b(let's do (it|that)|let's get (on with|it over)|help me to the (bathroom|shower))\b",
    re.IGNORECASE,
)
_HEDGE = re.compile(r"\b(not|no|never|if|maybe|perhaps|later|before)\b|n't\b", re.IGNORECASE)


def sounds_like_agreement(text: str) -> bool:
    return any(
        _AGREEMENT.search(sentence) and not _HEDGE.search(sentence)
        for sentence in re.split(r"(?<=[.?!])\s+", text)
    )
