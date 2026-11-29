"""Rule-based entity extraction: referral code, specialty, location, date, time, slot choice.

Design: regular expressions for structured values, a gazetteer (built from
data/clinics.json) for closed vocabularies, and RapidFuzz edit-distance matching
as a typo-tolerant fallback. Every value is normalised to a canonical key so the
dialogue manager never deals with surface forms.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz, process

from app import config
from app.nlu import dates
from app.nlu.preprocess import normalise, tokens

REF_VALID = re.compile(r"\bref[\s\-_]*(\d{4})[\s\-_]*(\d{4})\b")
REF_LIKE = re.compile(r"\br+e?f+[a-z]*[\s\-_#:]*[a-z0-9\-_]*\d[a-z0-9\-_]*")   # looks like an attempt
CODE_TOKEN = re.compile(r"\b[a-z]*\d[a-z0-9\-_]{2,}\b")
NEGATORS = ("not", "instead of", "rather than", "except", "other than", "from")
ORDINALS = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3, "three": 3}
ANY_LOCATION = re.compile(r"\b(any ?where|any (location|clinic|branch|place|of them)|nearest)\b")
# Generic "don't mind" answers only make sense for the slot that was just asked for.
GENERIC_ANY = re.compile(r"\b(no preference|does not matter|do not mind|whichever|either|up to you|"
                         r"any|anything|whatever)\b")
FUZZY_CUTOFF = 84


class EntityExtractor:
    def __init__(self, clinics_path=None):
        path = clinics_path or (config.DATA_DIR / "clinics.json")
        data = json.loads(open(path, encoding="utf-8").read())
        self.specialty_terms = self._terms(data["specialties"])
        self.location_terms = self._terms(data["locations"])
        self.unsupported = sorted(data.get("unsupported_specialties", []), key=len, reverse=True)

    @staticmethod
    def _terms(section: dict) -> List[Tuple[str, str]]:
        """[(surface form, canonical key)] longest first so 'city centre hospital' beats 'city centre'."""
        pairs = [(syn.lower(), key) for key, spec in section.items() for syn in spec["synonyms"]]
        return sorted(pairs, key=lambda p: len(p[0]), reverse=True)

    # ---- gazetteer matching ---------------------------------------------
    @staticmethod
    def _negated(text: str, start: int) -> bool:
        before = text[max(0, start - 16):start].rstrip()
        return any(before.endswith(neg) for neg in NEGATORS)

    def _gazetteer(self, text: str, terms: List[Tuple[str, str]]) -> Optional[str]:
        hits, taken = [], []
        for surface, key in terms:
            for m in re.finditer(r"\b%s\b" % re.escape(surface), text):
                if any(m.start() < e and m.end() > s for s, e in taken):
                    continue                       # inside a longer match already found
                taken.append((m.start(), m.end()))
                hits.append((m.start(), key, self._negated(text, m.start())))
        positive = sorted(h for h in hits if not h[2])
        if positive:
            return positive[-1][1]                 # last non-negated mention wins ("from X to Y")
        if hits:
            return None                            # only negated mentions: nothing to set
        return self._fuzzy(text, terms)

    @staticmethod
    def _fuzzy(text: str, terms: List[Tuple[str, str]]) -> Optional[str]:
        """Typo-tolerant fallback. Single tokens are compared with single-word surface forms
        and bigrams with two-word forms, so generic words ("a specialist") cannot match
        a longer synonym ("ent specialist") by accident."""
        generic = {"specialist", "doctor", "clinic", "hospital", "medical", "centre", "center"}
        toks = tokens(text)
        best = None
        for n in (1, 2):
            grams = [" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)]
            grams = [g for g in grams if len(g) >= 5 and g not in generic]
            choices = {s: k for s, k in terms
                       if len(s.split()) == n and len(s) >= 5 and not (set(s.split()) & generic)}
            if not choices:
                continue
            for gram in grams:
                match = process.extractOne(gram, list(choices), scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
                if match and (best is None or match[1] > best[1]):
                    best = (choices[match[0]], match[1])
        return best[0] if best else None

    # ---- public API -----------------------------------------------------
    def extract(self, text: str, today: dt.date, expected: Optional[str] = None,
                offering: bool = False) -> Dict[str, object]:
        """Return a dict of entities found in ``text``.

        ``expected`` is the slot the assistant just asked for; it lets short
        answers ("any", "0001x") be interpreted in context.
        """
        t = normalise(text)
        ents: Dict[str, object] = {}

        # 1. referral code (removed from the text afterwards so its digits are not read as a date)
        m = REF_VALID.search(t)
        if m:
            ents["referral_code"] = "REF-%s-%s" % (m.group(1), m.group(2))
            rest = t[:m.start()] + " " + t[m.end():]
        else:
            rest = t
            bad = REF_LIKE.search(t)
            if bad:
                ents["referral_code_invalid"] = bad.group(0).strip()
                rest = t[:bad.start()] + " " + t[bad.end():]
            elif expected == "referral_code":
                tok = CODE_TOKEN.search(t)
                if tok:
                    ents["referral_code_invalid"] = tok.group(0)
                    rest = t[:tok.start()] + " " + t[tok.end():]

        # 2. specialty
        spec = self._gazetteer(rest, self.specialty_terms)
        if spec:
            ents["specialty"] = spec
        else:
            for term in self.unsupported:
                if re.search(r"\b%s\b" % re.escape(term), rest):
                    ents["specialty_unsupported"] = term
                    break

        # 3. location
        generic = bool(GENERIC_ANY.search(rest))
        if ANY_LOCATION.search(rest):
            ents["location"] = "any"
        else:
            loc = self._gazetteer(rest, self.location_terms)
            if loc:
                ents["location"] = loc

        # 4. slot choice (only meaningful while options are on screen)
        if offering:
            choice = self._choice(rest)
            if choice is not None:
                ents["choice"] = choice
            exact = dates.parse_exact_time(rest)
            if exact:
                ents["exact_time"] = exact

        # 5. date and time-of-day preference
        if generic and expected == "location" and "location" not in ents:
            ents["location"] = "any"
        date_text = rest
        if "choice" in ents and re.fullmatch(r"\s*\d\s*", rest):
            date_res = None                        # a bare "2" is a choice, not a date
        else:
            date_res = dates.parse_date(date_text, today)
        if date_res is not None:
            if date_res.error:
                ents["date_error"] = {"code": date_res.error, "label": date_res.label}
            else:
                ents["date"] = date_res.to_slot()
        if generic and expected == "date" and "date" not in ents and "date_error" not in ents:
            ents["date"] = dates.parse_date("earliest", today).to_slot()
        pref = dates.parse_time_pref(rest)
        if pref:
            ents["time_pref"] = pref
        return ents

    @staticmethod
    def _choice(text: str) -> Optional[int]:
        t = text.strip(" .!")
        if re.fullmatch(r"\d", t):
            return int(t)
        m = re.search(r"\b(?:option|slot|number|no\.?|choice)\s*#?\s*(\d)\b", t)
        if m:
            return int(m.group(1))
        if re.search(r"\b(last)\b( one| option| slot)?", t) and "last" in t.split():
            return -1
        if re.search(r"\b(earliest|first available|soonest)\b", t):
            return 1
        m = re.search(r"\b(first|1st|second|2nd|third|3rd)\b", t)
        if m:
            return ORDINALS[m.group(1)]
        m = re.search(r"\b(?:the|take|pick|choose)\s+(one|two|three)\b", t)
        if m:
            return ORDINALS[m.group(1)]
        return None
