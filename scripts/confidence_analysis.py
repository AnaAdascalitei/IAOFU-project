"""Verifică dacă încrederea modelului CRF are sens (calibrare).

Pentru experimentul „cu / fără încredere afișată” trebuie ca încrederea să fie
informativă: predicțiile cu încredere mare ar trebui să fie corecte mai des
decât cele cu încredere mică. Scriptul grupează predicțiile pe intervale de
încredere și calculează precizia (strictă) în fiecare interval.

Rulați întâi run_baselines.py, apoi:
    python scripts/confidence_analysis.py --dataset ncbi
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402

BINS = [(0.0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 0.95), (0.95, 1.01)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=list(data.SOURCES), default="ncbi")
    ap.add_argument("--model", default="crf")
    args = ap.parse_args()

    test = {d.pmid: d for d in data.load(args.dataset, "test")}
    path = ROOT / "results" / args.dataset / f"predictions_{args.model}.jsonl"
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        gold = {e.key for e in test[rec["pmid"]].entities}
        for e in rec["entities"]:
            correct = (e["start"], e["end"], e["type"]) in gold
            rows.append((e["score"], correct))

    print(f"{'încredere':<14}{'predicții':>10}{'corecte':>10}{'precizie':>10}")
    print("-" * 44)
    summary = []
    for lo, hi in BINS:
        inside = [c for s, c in rows if s is not None and lo <= s < hi]
        if inside:
            prec = sum(inside) / len(inside)
            label = f"{lo:.2f}–{min(hi, 1.0):.2f}"
            print(f"{label:<14}{len(inside):>10}{sum(inside):>10}{prec:>10.3f}")
            summary.append({"bin": label, "n": len(inside), "precision": round(prec, 4)})

    out = ROOT / "results" / args.dataset / f"confidence_{args.model}.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nSalvat în {out}")


if __name__ == "__main__":
    main()
