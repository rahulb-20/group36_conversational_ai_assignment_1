"""Retrieval over the mock clinic policy guide (TF-IDF + cosine similarity).

Answers are returned verbatim from data/faq.json with their id, so every answer
is grounded and citable - nothing is generated.
"""
from __future__ import annotations

import json
from typing import Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app import config
from app.nlu.preprocess import normalise


class FaqRetriever:
    def __init__(self, path=None):
        path = path or (config.DATA_DIR / "faq.json")
        self.entries = json.loads(open(path, encoding="utf-8").read())["entries"]
        docs = [normalise("%s %s" % (e["question"], e["keywords"])) for e in self.entries]
        self.vectorizer = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self.matrix = self.vectorizer.fit_transform(docs)

    def search(self, query: str) -> Tuple[Optional[dict], float]:
        vec = self.vectorizer.transform([normalise(query)])
        scores = cosine_similarity(vec, self.matrix)[0]
        best = int(scores.argmax())
        score = float(scores[best])
        return (self.entries[best] if score >= config.FAQ_THRESHOLD else None), score
