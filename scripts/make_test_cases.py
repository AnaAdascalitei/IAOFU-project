"""Alege 5 cazuri de test din setul de test, pentru pasul de fezabilitate (săpt. 4).

Cazurile sunt alese astfel încât să acopere tipuri diferite de dificultate:
abrevieri, limite greșite, marcaje false, entități ratate și un caz „ușor”.
Rezultatul este un fișier Markdown cu textul abstractului, adnotarea oficială
și ce a propus fiecare model, util pentru discuția cu profesorul și pentru
pilotul studiului cu utilizatori.

Rulați întâi run_baselines.py, apoi:
    python scripts/make_test_cases.py --dataset ncbi
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402


def highlight(text: str, entities: list[dict]) -> str:
    """Pune fiecare entitate între [[ ]] și adaugă tipul și, dacă există, încrederea."""
    out, pos = [], 0
    for e in sorted(entities, key=lambda x: x["start"]):
        if e["start"] < pos:
            continue
        tag = e["type"]
        if e.get("score") is not None:
            tag += f" {e['score']:.2f}"
        out.append(text[pos : e["start"]])
        out.append(f"**[[{text[e['start']:e['end']]}]]**<sub>{tag}</sub>")
        pos = e["end"]
    out.append(text[pos:])
    return "".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=list(data.SOURCES), default="ncbi")
    ap.add_argument("--models", nargs="+", default=["dictionary", "crf"])
    ap.add_argument("--n", type=int, default=5)
    args = ap.parse_args()

    res = ROOT / "results" / args.dataset
    test = {d.pmid: d for d in data.load(args.dataset, "test")}

    preds: dict[str, dict[str, list[dict]]] = {}
    for m in args.models:
        preds[m] = {}
        for line in (res / f"predictions_{m}.jsonl").read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            preds[m][rec["pmid"]] = rec["entities"]

    # Erorile celui mai bun model (ultimul din listă), pe document și categorie
    main_model = args.models[-1]
    per_doc: dict[str, Counter] = defaultdict(Counter)
    with open(res / f"errors_{main_model}.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            per_doc[r["pmid"]][r["category"]] += 1

    # Câte un abstract scurt reprezentativ pentru fiecare categorie de eroare + unul fără erori
    by_len = sorted(test.values(), key=lambda d: len(d.text))
    chosen: list[tuple[str, str]] = []
    for cat, why in [("boundary", "limite greșite"), ("spurious", "marcaj fals"),
                     ("missed", "entitate ratată"), ("type", "tip greșit")]:
        for d in by_len:
            if per_doc[d.pmid][cat] and d.pmid not in {p for p, _ in chosen}:
                chosen.append((d.pmid, why))
                break
    for d in by_len:
        if not per_doc[d.pmid] and d.entities and d.pmid not in {p for p, _ in chosen}:
            chosen.append((d.pmid, "fără erori (caz ușor)"))
            break
    for d in by_len:  # completează până la n
        if len(chosen) >= args.n:
            break
        if d.pmid not in {p for p, _ in chosen}:
            chosen.append((d.pmid, "completare"))
    chosen = chosen[: args.n]

    lines = [f"# Cazuri de test – {args.dataset}", "",
             f"Modele comparate: {', '.join(args.models)}. "
             "Entitățile sunt marcate cu **[[ ]]**, urmate de tip și încredere.", ""]
    for i, (pmid, why) in enumerate(chosen, 1):
        doc = test[pmid]
        gold = [{"start": e.start, "end": e.end, "type": e.type} for e in doc.entities]
        errs = dict(per_doc[pmid]) or "niciuna"
        lines += [f"## Cazul {i} – PMID {pmid} ({why})", "",
                  f"Erori {main_model}: {errs}", "",
                  "**Adnotarea oficială**", "", highlight(doc.text, gold), ""]
        for m in args.models:
            lines += [f"**{m}**", "", highlight(doc.text, preds[m].get(pmid, [])), ""]
        lines.append("---")

    out = res / "test_cases.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(chosen)} cazuri salvate în {out}")
    for pmid, why in chosen:
        print(f"  PMID {pmid}: {why}")


if __name__ == "__main__":
    main()
