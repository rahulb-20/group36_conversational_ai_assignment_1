"""Intent classification with a small, locally trained statistical model.

Word and character n-gram TF-IDF features feed a logistic regression classifier
(scikit-learn). It is tiny, CPU-only, trains in well under a second on
data/intents.json and needs no downloads, so every run is reproducible offline.

A small rule layer handles closed-class replies ("yes", "no thanks") where a
lexicon is more reliable than a statistical model trained on little data.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from app import config
from app.nlu.preprocess import normalise

AFFIRM = {"yes", "y", "yeah", "yep", "yup", "ya", "ok", "okay", "sure", "correct", "right", "confirm",
          "confirmed", "go ahead", "please do", "yes please", "sounds good", "that works", "fine",
          "perfect", "do it", "book it", "yes confirm", "yes book it", "that is right", "that is correct"}
DENY = {"no", "n", "nope", "nah", "no thanks", "no thank you", "not really", "negative", "incorrect",
        "wrong", "that is wrong", "do not", "not that"}
_LEADING_NO = re.compile(r"^(no|nope|nah)\b[\s,.!]*")
_LEADING_YES = re.compile(r"^(yes|yeah|yep|yup|ok|okay|sure)\b[\s,.!]*")


@dataclass
class IntentResult:
    label: str
    confidence: float
    source: str = "model"                      # "model" | "rule"
    ranking: List[Tuple[str, float]] = field(default_factory=list)


def rule_intent(clean_text: str) -> Optional[IntentResult]:
    """Closed-class shortcuts. Returns None when the model should decide."""
    stripped = clean_text.strip(" .!,?")
    if stripped in AFFIRM:
        return IntentResult("affirm", 1.0, "rule")
    if stripped in DENY:
        return IntentResult("deny", 1.0, "rule")
    if _LEADING_NO.match(clean_text):          # "no, Hilltop instead" -> deny + entities
        return IntentResult("deny", 0.9, "rule")
    if _LEADING_YES.match(clean_text) and len(stripped.split()) <= 4:
        return IntentResult("affirm", 0.9, "rule")
    return None


def load_training_data(path: Optional[Path] = None) -> Tuple[List[str], List[str]]:
    path = path or (config.DATA_DIR / "intents.json")
    intents = json.loads(Path(path).read_text(encoding="utf-8"))["intents"]
    texts, labels = [], []
    for label, examples in intents.items():
        for ex in examples:
            texts.append(normalise(ex))
            labels.append(label)
    return texts, labels


class IntentClassifier:
    def __init__(self, seed: int = config.SEED):
        self.seed = seed
        self._pipeline: Optional[Pipeline] = None
        self.labels_: List[str] = []

    # ---- training -------------------------------------------------------
    def fit(self, texts: Optional[Sequence[str]] = None, labels: Optional[Sequence[str]] = None):
        if texts is None or labels is None:
            texts, labels = load_training_data()
        texts = [normalise(t) for t in texts]
        features = FeatureUnion([
            # word uni/bigrams capture phrases ("start over"); character n-grams survive typos
            ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ])
        clf = LogisticRegression(C=20.0, max_iter=2000, class_weight="balanced", random_state=self.seed)
        self._pipeline = Pipeline([("features", features), ("clf", clf)])
        self._pipeline.fit(texts, labels)
        self.labels_ = list(self._pipeline.classes_)
        return self

    # ---- inference ------------------------------------------------------
    def predict_proba(self, texts: Sequence[str]) -> np.ndarray:
        return self._pipeline.predict_proba([normalise(t) for t in texts])

    def predict_model(self, text: str) -> IntentResult:
        """Statistical model only (used for evaluation)."""
        proba = self.predict_proba([text])[0]
        order = np.argsort(proba)[::-1]
        ranking = [(self.labels_[i], float(proba[i])) for i in order[:3]]
        return IntentResult(ranking[0][0], ranking[0][1], "model", ranking)

    def predict(self, text: str) -> IntentResult:
        """Rule layer first, then the model."""
        clean = normalise(text)
        return rule_intent(clean) or self.predict_model(clean)
