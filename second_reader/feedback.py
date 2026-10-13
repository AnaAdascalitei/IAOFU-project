"""Învățarea din corecturile utilizatorului.

Două mecanisme simple și transparente, care funcționează imediat, fără reantrenare:

- termenii acceptați, corectați sau adăugați de om intră într-un lexicon personal:
  la abstractele următoare, dacă modelul îi ratează, sistemul îi propune el
  (cu sursa „învățat din corecturile tale”);
- textele respinse de om de cel puțin `block_after` ori intră pe o listă de
  blocare: sistemul nu le mai propune ca entitate de acel tip.

Corecturile sunt salvate și pot fi folosite ulterior pentru reantrenarea CRF-ului.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .data import Document, Entity
from .text import tokenize


@dataclass
class FeedbackMemory:
    block_after: int = 1
    lexicon: dict[tuple[str, ...], str] = field(default_factory=dict)
    rejected: Counter = field(default_factory=Counter)
    corrected_docs: list[dict] = field(default_factory=list)
    types: list[str] = field(default_factory=list)  # tipuri noi create de utilizator

    # ------------------------------------------------------------ înregistrare
    def learn(self, doc: Document, final: list[Entity], rejected: list[Entity]) -> None:
        for e in final:
            key = tuple(t.text.lower() for t in tokenize(e.text))
            if key:
                self.lexicon[key] = e.type
                self.rejected.pop((e.text.lower(), e.type), None)
        for e in rejected:
            self.rejected[(e.text.lower(), e.type)] += 1
        self.corrected_docs.append({
            "pmid": doc.pmid, "title": doc.title, "abstract": doc.abstract,
            "entities": [{"start": e.start, "end": e.end, "text": e.text, "type": e.type} for e in final],
        })

    def learn_term(self, text: str, ent_type: str) -> None:
        """Învață imediat un termen (când omul adaugă sau corectează o entitate)."""
        key = tuple(t.text.lower() for t in tokenize(text))
        if key:
            self.lexicon[key] = ent_type
            self.rejected.pop((text.lower(), ent_type), None)

    def add_type(self, name: str) -> None:
        if name and name not in self.types:
            self.types.append(name)

    def is_blocked(self, e: Entity) -> bool:
        return self.rejected[(e.text.lower(), e.type)] >= self.block_after

    # ------------------------------------------------------------ aplicare
    def apply(self, doc: Document, predictions: list[Entity]) -> list[tuple[Entity, str]]:
        """Filtrează predicțiile blocate și adaugă potrivirile din lexicon.

        Întoarce perechi (entitate, sursă), unde sursa e "model" sau "învățat".
        """
        kept = [(e, "model") for e in predictions if not self.is_blocked(e)]
        taken = [(e.start, e.end) for e, _ in kept]
        text = doc.text
        tokens = tokenize(text)
        max_len = max((len(k) for k in self.lexicon), default=0)
        i = 0
        while i < len(tokens) and max_len:
            for n in range(min(max_len, len(tokens) - i), 0, -1):
                key = tuple(t.text.lower() for t in tokens[i : i + n])
                if key in self.lexicon:
                    s, e = tokens[i].start, tokens[i + n - 1].end
                    if not any(s < b and a < e for a, b in taken):
                        ent = Entity(s, e, text[s:e], self.lexicon[key])
                        if not self.is_blocked(ent):
                            kept.append((ent, "învățat"))
                            taken.append((s, e))
                    i += n
                    break
            else:
                i += 1
        kept.sort(key=lambda x: x[0].start)
        return kept

    # ------------------------------------------------------------ persistență
    def to_json(self) -> dict:
        return {
            "lexicon": [[list(k), v] for k, v in self.lexicon.items()],
            "rejected": [[k[0], k[1], n] for k, n in self.rejected.items()],
            "corrected_docs": self.corrected_docs,
            "types": self.types,
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "FeedbackMemory":
        mem = cls()
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            mem.lexicon = {tuple(k): v for k, v in raw["lexicon"]}
            mem.rejected = Counter({(t, ty): n for t, ty, n in raw["rejected"]})
            mem.corrected_docs = raw["corrected_docs"]
            mem.types = raw.get("types", [])
        return mem