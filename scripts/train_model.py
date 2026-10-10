"""Antrenează modelul CRF folosit de interfață și îl salvează în models/.

    python scripts/train_model.py                 # BC5CDR (boli + substanțe)
    python scripts/train_model.py --dataset ncbi  # doar boli

Opțional, adaugă la antrenare abstractele corectate de utilizatori în interfață
(„sistemul învață din corecturi”):

    python scripts/train_model.py --add-corrections results/study/feedback_*.json
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402
from second_reader.models.crf import CRFModel  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=list(data.SOURCES), default="bc5cdr")
    ap.add_argument("--add-corrections", nargs="*", type=Path, default=[])
    args = ap.parse_args()

    train = data.load(args.dataset, "train") + data.load(args.dataset, "devel")
    test_ids = {d.pmid for d in data.load(args.dataset, "test")}
    added = 0
    for path in args.add_corrections:
        for rec in json.loads(path.read_text(encoding="utf-8"))["corrected_docs"]:
            if rec["pmid"] in test_ids:
                continue  # nu antrenăm niciodată pe setul de test
            ents = [data.Entity(e["start"], e["end"], e["text"], e["type"]) for e in rec["entities"]]
            train.append(data.Document(rec["pmid"], rec["title"], rec["abstract"], ents))
            added += 1

    t0 = time.time()
    model = CRFModel().fit(train)
    out = ROOT / "models" / f"crf_{args.dataset}.pkl"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(pickle.dumps(model))
    print(f"Antrenat pe {len(train)} abstracte ({added} corectate de utilizatori) "
          f"în {time.time() - t0:.0f} s. Salvat în {out}")


if __name__ == "__main__":
    main()
