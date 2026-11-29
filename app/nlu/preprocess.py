"""Input preprocessing shared by the classifier and the entity extractor."""
from __future__ import annotations

import re
import unicodedata

_WS = re.compile(r"\s+")
_CONTRACTIONS = {
    "i'd": "i would", "i'm": "i am", "i've": "i have", "can't": "can not", "cannot": "can not",
    "won't": "will not", "don't": "do not", "doesn't": "does not", "isn't": "is not",
    "that's": "that is", "what's": "what is", "it's": "it is", "let's": "let us",
    "there's": "there is", "didn't": "did not", "aren't": "are not",
}


def normalise(text: str) -> str:
    """Lower-case, unify unicode quotes/dashes, expand common contractions, squeeze spaces."""
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    text = _WS.sub(" ", text).strip().lower()
    words = [_CONTRACTIONS.get(w, w) for w in text.split(" ")]
    return " ".join(words)


def tokens(text: str) -> list:
    return re.findall(r"[a-z0-9]+", text.lower())
