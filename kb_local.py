"""Local lesson search (BM25 over data/knowledge.jsonl). Stdlib only, no network.

Replaces the OpenAI-embedding + Supabase lookup when the bot runs on a local
model, so coaching keeps working without any API key. Polish inflection is
handled crudely but effectively: diacritics are folded and words are cut to a
short stem ("nawyków", "nawyki" -> "nawyk"). Titles weigh more than bodies.
"""
import json
import logging
import math
import os
import re
from collections import Counter
from functools import lru_cache

logger = logging.getLogger("momentum_bot.kb_local")

KB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "knowledge.jsonl")

_FOLD = str.maketrans("ąćęłńóśźż", "acelnoszz")
_WORD_RE = re.compile(r"[a-z0-9]+")
_STEM = 5
_TITLE_WEIGHT = 4
_K1, _B = 1.4, 0.6
_STOP = frozenset(
    "a aby ale albo ani az bardzo bez bo byc by byl byla bylo cala caly chce chcesz ci cie "
    "ciebie co cos czy czyli dla do dzis gdy gdzie go i ich ile im inny ja jak jaka jakie jako "
    "je jego jej jesli jest jestem jeszcze juz kazdy kiedy kto ktora ktore ktory ku lub ma mam "
    "mi mialem mnie moc moge moj moja moje mozna mu my na nad nam nas nasz nic nich nie niego "
    "niz no o od on ona one oni oraz po pod przed przez przy sa sam sie soba sobie ta tak taki "
    "takie tam te tego tej ten teraz to tobie tu twoj ty tylko tym u w wam was we wiec wszystko "
    "wy z za zawsze ze zeby zrobic robic momentum prosze coaching coachingu coachingiem pomoz "
    "potrzebuje chcialbym chcialabym mozesz masz pytanie temat".split()
)


def tokens(text: str) -> list[str]:
    folded = (text or "").lower().translate(_FOLD)
    return [w[:_STEM] for w in _WORD_RE.findall(folded) if len(w) > 2 and w not in _STOP]


class LessonIndex:
    def __init__(self, rows: list[dict]):
        self.rows = rows
        self.docs = [
            Counter(tokens(r.get("temat", "")) * _TITLE_WEIGHT + tokens(r.get("tresc", "")))
            for r in rows
        ]
        self.sizes = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.sizes) / len(self.sizes)) if self.sizes else 1.0
        df = Counter(term for d in self.docs for term in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def search(self, query: str, limit: int = 3) -> list[dict]:
        terms = set(tokens(query))
        scored = []
        for i, doc in enumerate(self.docs):
            score = 0.0
            for t in terms:
                tf = doc.get(t, 0)
                if tf:
                    norm = tf + _K1 * (1 - _B + _B * self.sizes[i] / self.avg)
                    score += self.idf[t] * tf * (_K1 + 1) / norm
            if score > 0:
                scored.append((score, i))
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [{**self.rows[i], "score": s} for s, i in scored[:limit]]


@lru_cache(maxsize=1)
def _index() -> LessonIndex:
    with open(KB_PATH, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    logger.info("Lokalna baza lekcji: %d pozycji", len(rows))
    return LessonIndex(rows)


def available() -> bool:
    return os.path.isfile(KB_PATH)


def search(query: str, limit: int = 3) -> list[dict]:
    return _index().search(query, limit)
