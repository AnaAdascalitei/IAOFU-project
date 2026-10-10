"""Evaluare la nivel de entitate și analiza erorilor.

- strict  : o predicție e corectă doar dacă are exact aceleași limite și același tip
- lenient : e suficient ca predicția să se suprapună cu o entitate reală de același tip

Erorile sunt împărțite în categorii utile pentru raport:
- boundary : AI-ul a găsit entitatea, dar cu limite greșite ("cancer" vs "colon cancer")
- type     : limite corecte, tip greșit (boală în loc de substanță)
- spurious : AI-ul a marcat ceva ce nu e entitate ("patients")
- missed   : AI-ul a ratat o entitate reală
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .data import Document, Entity


@dataclass
class Scores:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    def as_dict(self) -> dict:
        return {"tp": self.tp, "fp": self.fp, "fn": self.fn,
                "precision": round(self.precision, 4), "recall": round(self.recall, 4),
                "f1": round(self.f1, 4)}


def _overlap(a: Entity, b: Entity) -> bool:
    return a.start < b.end and b.start < a.end


def _match_lenient(gold: list[Entity], pred: list[Entity]) -> tuple[set[int], set[int]]:
    """Potrivire unu-la-unu între entități suprapuse de același tip."""
    used_gold, used_pred = set(), set()
    for pi, p in enumerate(pred):
        for gi, g in enumerate(gold):
            if gi not in used_gold and g.type == p.type and _overlap(g, p):
                used_gold.add(gi)
                used_pred.add(pi)
                break
    return used_gold, used_pred


def evaluate(
    docs: list[Document], predictions: dict[str, list[Entity]], types: list[str] | None = None
) -> dict:
    """Calculează scorurile strict și lenient, total și pe fiecare tip de entitate."""
    strict: dict[str, Scores] = defaultdict(Scores)
    lenient: dict[str, Scores] = defaultdict(Scores)

    for doc in docs:
        gold = [e for e in doc.entities if types is None or e.type in types]
        pred = [e for e in predictions.get(doc.pmid, []) if types is None or e.type in types]

        gold_keys = {e.key for e in gold}
        pred_keys = {e.key for e in pred}
        for k in pred_keys:
            bucket = "tp" if k in gold_keys else "fp"
            for name in ("ALL", k[2]):
                setattr(strict[name], bucket, getattr(strict[name], bucket) + 1)
        for k in gold_keys - pred_keys:
            for name in ("ALL", k[2]):
                strict[name].fn += 1

        g_used, p_used = _match_lenient(gold, pred)
        for i, e in enumerate(pred):
            for name in ("ALL", e.type):
                if i in p_used:
                    lenient[name].tp += 1
                else:
                    lenient[name].fp += 1
        for i, e in enumerate(gold):
            if i not in g_used:
                for name in ("ALL", e.type):
                    lenient[name].fn += 1

    return {
        "strict": {k: v.as_dict() for k, v in sorted(strict.items())},
        "lenient": {k: v.as_dict() for k, v in sorted(lenient.items())},
    }


def error_analysis(
    docs: list[Document], predictions: dict[str, list[Entity]], types: list[str] | None = None
) -> list[dict]:
    """Listează fiecare eroare cu categoria ei și contextul din text."""
    rows = []
    for doc in docs:
        text = doc.text
        gold = [e for e in doc.entities if types is None or e.type in types]
        pred = [e for e in predictions.get(doc.pmid, []) if types is None or e.type in types]
        gold_keys = {e.key for e in gold}
        pred_keys = {e.key for e in pred}

        def context(e: Entity) -> str:
            left = text[max(0, e.start - 40) : e.start]
            right = text[e.end : e.end + 40]
            return f"...{left}[[{text[e.start:e.end]}]]{right}..."

        explained_gold: set[tuple] = set()
        for p in pred:
            if p.key in gold_keys:
                continue
            same_span = [g for g in gold if (g.start, g.end) == (p.start, p.end)]
            overlapping = [g for g in gold if _overlap(g, p) and g.type == p.type]
            if same_span:
                category, g = "type", same_span[0]
            elif overlapping:
                category, g = "boundary", overlapping[0]
            else:
                category, g = "spurious", None
            if g is not None:
                explained_gold.add(g.key)
            rows.append({
                "pmid": doc.pmid, "category": category,
                "predicted": p.text, "predicted_type": p.type, "score": p.score,
                "gold": g.text if g else "", "gold_type": g.type if g else "",
                "context": context(p),
            })
        for g in gold:
            if g.key in pred_keys or g.key in explained_gold:
                continue
            rows.append({
                "pmid": doc.pmid, "category": "missed",
                "predicted": "", "predicted_type": "", "score": None,
                "gold": g.text, "gold_type": g.type, "context": context(g),
            })
    return rows
