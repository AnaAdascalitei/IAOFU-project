"""Simulează bucla „omul corectează, sistemul învață” pe setul de test.

Un adnotator simulat (răspunsurile experților din corpus) parcurge abstractele de test
în ordine și ia, pentru fiecare propunere, decizia corectă:
- propunere identică cu adnotarea experților  -> Accept
- se suprapune cu o entitate reală, dar are altă graniță sau alt tip -> Corectez
- nu corespunde niciunei entități reale       -> Resping
- entitate reală pe care nu a propus-o nimeni -> Adaug

Memoria învață exact ca în aplicație: termenii acceptați, corectați și adăugați intră în
lexicon; cei respinși sunt blocați după `block_after` respingeri.

Comparăm trei variante pe aceleași abstracte, în aceeași ordine:
- fără memorie (modelul singur);
- cu memorie, blocare după 1 respingere (ca în aplicație);
- cu memorie, blocare după 2 respingeri.

Limită: adnotatorul simulat nu greșește și nu obosește, deci măsoară cât ajută
memoria în cel mai bun caz, nu comportamentul unui om real.

    python scripts/simulate_learning.py --dataset bc5cdr --block 100
Rezultatul: results/<dataset>/learning_simulation.json
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402
from second_reader.feedback import FeedbackMemory  # noqa: E402


def overlaps(a, b) -> bool:
    return a.start < b.end and b.start < a.end


def run(docs, preds, memory: FeedbackMemory | None, block: int) -> list[dict]:
    rows, cur = [], None
    for i, doc in enumerate(docs):
        if i % block == 0:
            cur = {"docs": f"{i + 1}-{min(i + block, len(docs))}", "tp": 0, "fp": 0, "fn": 0,
                   "accept": 0, "edit": 0, "reject": 0, "add": 0, "learned_props": 0, "learned_ok": 0}
            rows.append(cur)
        model_preds = preds[doc.pmid]
        if memory is None:
            props = [(e, "model") for e in model_preds]
        else:
            props = memory.apply(doc, model_preds)
        gold = list(doc.entities)
        gold_keys = {e.key for e in gold}
        covered = set()
        for e, src in props:
            if src == "învățat":
                cur["learned_props"] += 1
            if e.key in gold_keys:
                cur["tp"] += 1
                cur["accept"] += 1
                covered.add(e.key)
                if src == "învățat":
                    cur["learned_ok"] += 1
                if memory is not None:
                    memory.learn_term(e.text, e.type)
                continue
            cur["fp"] += 1
            match = next((g for g in gold if overlaps(g, e) and g.key not in covered), None)
            if match is not None:  # graniță sau tip greșit: omul corectează
                cur["edit"] += 1
                covered.add(match.key)
                if memory is not None:  # ca în aplicație: o corectură nu blochează textul vechi
                    memory.learn_term(match.text, match.type)
            else:
                cur["reject"] += 1
                if memory is not None:
                    memory.reject_term(e.text, e.type)
        for g in gold:
            if g.key not in covered and g.key not in {p.key for p, _ in props}:
                cur["add"] += 1
                if memory is not None:
                    memory.learn_term(g.text, g.type)
        cur["fn"] += len(gold_keys - {p.key for p, _ in props})
    for r in rows:
        p = r["tp"] / max(1, r["tp"] + r["fp"])
        rc = r["tp"] / max(1, r["tp"] + r["fn"])
        n = int(r["docs"].split("-")[1]) - int(r["docs"].split("-")[0]) + 1
        r.update(precision=round(p, 4), recall=round(rc, 4), f1=round(2 * p * rc / max(1e-9, p + rc), 4),
                 corrections_per_doc=round((r["edit"] + r["reject"] + r["add"]) / n, 2))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="bc5cdr")
    ap.add_argument("--block", type=int, default=100)
    args = ap.parse_args()

    model = pickle.loads((ROOT / "models" / f"crf_{args.dataset}.pkl").read_bytes())
    docs = data.load(args.dataset, "test")
    print(f"{len(docs)} abstracte de test; prezic o singură dată...")
    preds = {d.pmid: model.predict(d) for d in docs}

    out = {"dataset": args.dataset, "n_docs": len(docs), "variants": {}}
    for name, mem in [("fara_memorie", None), ("memorie_blocare_1", FeedbackMemory(block_after=1)),
                      ("memorie_blocare_2", FeedbackMemory(block_after=2))]:
        rows = run(docs, preds, mem, args.block)
        tot = {k: sum(r[k] for r in rows) for k in ("tp", "fp", "fn", "edit", "reject", "add",
                                                    "learned_props", "learned_ok")}
        p = tot["tp"] / (tot["tp"] + tot["fp"])
        rc = tot["tp"] / (tot["tp"] + tot["fn"])
        tot.update(precision=round(p, 4), recall=round(rc, 4), f1=round(2 * p * rc / (p + rc), 4),
                   corrections_per_doc=round((tot["edit"] + tot["reject"] + tot["add"]) / len(docs), 2))
        out["variants"][name] = {"total": tot, "blocks": rows}
        print(f"{name:20s} F1={tot['f1']:.3f} P={tot['precision']:.3f} R={tot['recall']:.3f} "
              f"corecturi/abstract={tot['corrections_per_doc']}  "
              f"pe blocuri F1: {[r['f1'] for r in rows]}")
    # Scenariul 2: sesiuni pe un singur subiect (ca un cercetător care citește mai multe articole
    # despre aceeași substanță sau boală). Subiectele = cele mai frecvente entități din test;
    # fiecare sesiune pornește cu memoria goală.
    from collections import Counter
    freq = Counter()
    for d in docs:
        for k in {(e.text.lower(), e.type) for e in d.entities}:
            freq[k] += 1
    topics = [k for k, n in freq.most_common(40) if n >= 8][:10]
    sessions = {}
    for text, typ in topics:
        group = [d for d in docs if any(e.text.lower() == text and e.type == typ for e in d.entities)]
        res = {}
        for name, mem in [("fara_memorie", None), ("memorie_blocare_1", FeedbackMemory(block_after=1))]:
            rows = run(group, preds, mem, len(group))
            r = rows[0]
            # „primul” abstract nu poate beneficia de memorie; comparăm restul sesiunii
            rest = run(group[1:], preds, None, len(group)) if mem is None else None
            res[name] = {k: r[k] for k in ("tp", "fp", "fn", "edit", "reject", "add", "learned_props",
                                           "learned_ok", "precision", "recall", "f1", "corrections_per_doc")}
        sessions[f"{text} ({typ})"] = {"n_docs": len(group), **res}
    agg = {}
    for name in ("fara_memorie", "memorie_blocare_1"):
        t = {k: sum(v[name][k] for v in sessions.values()) for k in ("tp", "fp", "fn", "edit", "reject", "add",
                                                                    "learned_props", "learned_ok")}
        n = sum(v["n_docs"] for v in sessions.values())
        p_, r_ = t["tp"] / (t["tp"] + t["fp"]), t["tp"] / (t["tp"] + t["fn"])
        t.update(precision=round(p_, 4), recall=round(r_, 4), f1=round(2 * p_ * r_ / (p_ + r_), 4),
                 corrections_per_doc=round((t["edit"] + t["reject"] + t["add"]) / n, 2), n_docs=n)
        agg[name] = t
        print(f"[subiecte] {name:20s} F1={t['f1']:.3f} P={t['precision']:.3f} R={t['recall']:.3f} "
              f"corecturi/abstract={t['corrections_per_doc']} (n={n})")
    out["topic_sessions"] = {"topics": sessions, "total": agg}

    path = ROOT / "results" / args.dataset / "learning_simulation.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("salvat:", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
