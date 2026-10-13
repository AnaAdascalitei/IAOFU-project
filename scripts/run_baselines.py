"""Antrenează și evaluează modelele pe setul de test.

Exemple:
    python scripts/run_baselines.py --dataset ncbi
    python scripts/run_baselines.py --dataset bc5cdr --models dictionary crf scispacy

Rezultatele ajung în results/<dataset>/:
    metrics.json            scorurile strict și lenient, pe tipuri de entități
    errors_<model>.csv      fiecare eroare, cu categoria și contextul ei
    predictions_<model>.jsonl  predicțiile (folosite mai târziu de interfață)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402
from second_reader.evaluate import error_analysis, evaluate  # noqa: E402


def train_crf(dataset: str, exclude: set[str]):
    """CRF antrenat pe train+devel dintr-un corpus, fără documentele din `exclude`."""
    from second_reader.models.crf import CRFModel
    docs = data.load(dataset, "train") + data.load(dataset, "devel")
    kept = [d for d in docs if d.pmid not in exclude]
    if len(kept) < len(docs):
        print(f"  ({dataset}: am exclus {len(docs) - len(kept)} abstracte care apar și în setul de test)")
    return CRFModel().fit(kept)

class _Pretrained:
    """Învelitoare pentru un model deja antrenat (ca `.fit()` să nu-l reantreneze)."""

    def __init__(self, model):
        self.model = model

    def fit(self, docs):
        return self

    def predict(self, doc):
        return self.model.predict(doc)
    
def build_model(name: str, types: list[str], test_ids: set[str] | None = None):
    if name == "dictionary":
        from second_reader.models.dictionary import DictionaryModel
        return DictionaryModel()
    if name == "crf":
        from second_reader.models.crf import CRFModel
        return CRFModel()
    if name == "combined":
        # BioRED a preluat o parte din abstractele BC5CDR, deci excludem din antrenarea
        # ambelor modele orice abstract care apare în setul de test evaluat (fără „scurgeri”).
        from second_reader.models.combined import DEFAULT_PREFER, CombinedModel
        excl = test_ids or set()
        return CombinedModel({"bc5cdr": train_crf("bc5cdr", excl), "biored": train_crf("biored", excl)},
                             DEFAULT_PREFER)
    if name == "silver":
        # 1) modelul BioRED  2) completează BC5CDR  3) un singur model pe tot
        from second_reader.models.crf import CRFModel
        from second_reader.silver import build_silver_training_set
        excl = test_ids or set()
        teacher = train_crf("biored", excl)
        return _Pretrained(CRFModel().fit(build_silver_training_set(teacher, excl)))
    
    if name == "scispacy":
        from second_reader.models.scispacy_model import ScispacyModel
        return ScispacyModel(keep_types=set(types))
    raise ValueError(f"Model necunoscut: {name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", choices=list(data.SOURCES), default="ncbi")
    ap.add_argument("--models", nargs="+", default=["dictionary", "crf"],
                    choices=["dictionary", "crf", "scispacy", "combined", "silver"])    
    ap.add_argument("--train-on", choices=["train", "train+devel"], default="train+devel",
                    help="Pe ce se antrenează. Setul de test nu e folosit niciodată la antrenare.")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    args = ap.parse_args()

    train = data.load(args.dataset, "train")
    if args.train_on == "train+devel":
        train += data.load(args.dataset, "devel")
    test = data.load(args.dataset, "test")
    types = data.entity_types(test)

    n_train = Counter(e.type for d in train for e in d.entities)
    n_test = Counter(e.type for d in test for e in d.entities)
    print(f"Corpus: {args.dataset} | tipuri: {', '.join(types)}")
    print(f"Antrenare: {len(train)} abstracte, {dict(n_train)}")
    print(f"Test:      {len(test)} abstracte, {dict(n_test)}\n")

    out_dir = args.out / args.dataset
    out_dir.mkdir(parents=True, exist_ok=True)
    all_metrics = {}

    for name in args.models:
        t0 = time.time()
        model = build_model(name, types, {d.pmid for d in test}).fit(train)
        t_fit = time.time() - t0
        preds = {doc.pmid: model.predict(doc) for doc in test}
        metrics = evaluate(test, preds)
        metrics["fit_seconds"] = round(t_fit, 1)
        all_metrics[name] = metrics

        errors = error_analysis(test, preds)
        with open(out_dir / f"errors_{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(errors[0].keys()) if errors else ["pmid"])
            w.writeheader()
            w.writerows(errors)
        with open(out_dir / f"predictions_{name}.jsonl", "w", encoding="utf-8") as f:
            for doc in test:
                f.write(json.dumps({
                    "pmid": doc.pmid,
                    "entities": [vars(e) for e in preds[doc.pmid]],
                }) + "\n")
        metrics["errors_by_category"] = dict(Counter(r["category"] for r in errors))

    (out_dir / "metrics.json").write_text(json.dumps(all_metrics, indent=2), encoding="utf-8")

    # Tabel rezumat
    header = f"{'model':<12}{'tip':<10}{'P strict':>9}{'R strict':>9}{'F1 strict':>10}{'F1 lenient':>11}"
    print(header)
    print("-" * len(header))
    for name, m in all_metrics.items():
        for t in ["ALL"] + types:
            s, l = m["strict"].get(t), m["lenient"].get(t)
            if s:
                print(f"{name:<12}{t:<10}{s['precision']:>9.3f}{s['recall']:>9.3f}"
                      f"{s['f1']:>10.3f}{l['f1']:>11.3f}")
    print("\nErori pe categorii:")
    for name, m in all_metrics.items():
        print(f"  {name}: {m['errors_by_category']}")
    print(f"\nRezultate salvate în {out_dir}")


if __name__ == "__main__":
    main()
