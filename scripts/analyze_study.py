"""Analiza studiului cu utilizatori.

Citește ce au salvat participanții în results/study/ și compară cele două
condiții: încrederea AI-ului afișată vs. ascunsă.

Pentru fiecare abstract adnotat calculează:
- timpul;
- F1 strict al adnotării finale față de adnotarea oficială (cât de bine a lucrat omul cu AI-ul);
- câte propuneri greșite ale AI-ului au fost acceptate fără modificare (automation bias);
- câte propuneri corecte au fost respinse (neîncredere excesivă).

Cu 4–6 participanți, rezultatele sunt exploratorii: raportați valorile și
exemplele, nu concluzii statistice ferme.

    python scripts/analyze_study.py
"""
from __future__ import annotations

import csv
import json
import statistics as stats
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402

STUDY = ROOT / "results" / "study"
LOW = 0.8


def f1(pred: set, gold: set) -> float:
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def main() -> None:
    gold_docs = {d.pmid: {e.key for e in d.entities} for d in data.load("bc5cdr", "test")}
    rows = []
    for path in sorted(STUDY.glob("annotations_*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec["mode"] != "Studiu" or rec["pmid"] not in gold_docs:
                continue
            gold = gold_docs[rec["pmid"]]
            final = {(s["start"], s["end"], s["type"]) for s in rec["suggestions"]
                     if s["status"] in ("accepted", "edited", "added")}
            ai = [s for s in rec["suggestions"] if s["orig"] is not None]
            wrong = [s for s in ai if (s["orig"]["start"], s["orig"]["end"], s["orig"]["type"]) not in gold]
            right = [s for s in ai if s not in wrong]
            wrong_low = [s for s in wrong if s["orig"]["score"] is not None and s["orig"]["score"] < LOW]
            rows.append({
                "participant": rec["participant"], "pmid": rec["pmid"], "position": rec["position"],
                "show_confidence": rec["show_confidence"], "seconds": rec["seconds"],
                "f1_ai_alone": round(f1({(s["orig"]["start"], s["orig"]["end"], s["orig"]["type"]) for s in ai}, gold), 3),
                "f1_final": round(f1(final, gold), 3),
                "ai_wrong": len(wrong),
                "ai_wrong_accepted": sum(s["status"] == "accepted" for s in wrong),
                "ai_wrong_low_conf": len(wrong_low),
                "ai_wrong_low_conf_accepted": sum(s["status"] == "accepted" for s in wrong_low),
                "ai_right": len(right),
                "ai_right_rejected": sum(s["status"] == "rejected" for s in right),
                "added_by_human": sum(s["status"] == "added" for s in rec["suggestions"]),
                "undo_count": sum(e["action"] == "undo" for e in rec["log"]),
                "used_accept_all": any(e["action"] == "accept_all" for e in rec["log"]),
            })

    if not rows:
        print("Nu există încă adnotări în modul Studiu în results/study/.")
        return

    out = STUDY / "analysis_per_document.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    def ratio(a: str, b: str, group: list[dict]) -> str:
        num, den = sum(r[a] for r in group), sum(r[b] for r in group)
        return f"{num}/{den} ({num / den:.0%})" if den else "–"

    print(f"Participanți: {len({r['participant'] for r in rows})} | abstracte adnotate: {len(rows)}\n")
    groups = defaultdict(list)
    for r in rows:
        groups["afișată" if r["show_confidence"] else "ascunsă"].append(r)
    print(f"{'încredere':<11}{'n':>4}{'timp (s)':>10}{'F1 AI':>8}{'F1 om+AI':>10}"
          f"{'greșite acceptate':>20}{'corecte respinse':>19}")
    for name, g in sorted(groups.items()):
        print(f"{name:<11}{len(g):>4}{stats.median(r['seconds'] for r in g):>10.0f}"
              f"{stats.mean(r['f1_ai_alone'] for r in g):>8.3f}{stats.mean(r['f1_final'] for r in g):>10.3f}"
              f"{ratio('ai_wrong_accepted', 'ai_wrong', g):>20}{ratio('ai_right_rejected', 'ai_right', g):>19}")
    print("\nPropuneri greșite cu încredere sub 0,8, acceptate fără modificare:")
    for name, g in sorted(groups.items()):
        print(f"  {name}: {ratio('ai_wrong_low_conf_accepted', 'ai_wrong_low_conf', g)}")
    print(f"\n„Acceptă toate” folosit în {sum(r['used_accept_all'] for r in rows)} din {len(rows)} abstracte.")

    q = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(STUDY.glob("questionnaire_*.json"))]
    if q:
        print(f"\nChestionare: {len(q)}")
        print(f"  NASA-TLX (0–100, mai mic = mai ușor): {stats.mean(x['nasa_tlx_raw_mean'] for x in q):.1f}")
        print(f"  Încredere (1–7): {stats.mean(stats.mean(x['trust'].values()) for x in q):.2f}")
        print(f"  Utilitate (1–7): {stats.mean(stats.mean(x['utility'].values()) for x in q):.2f}")
    print(f"\nDetalii pe abstract: {out}")


if __name__ == "__main__":
    main()
