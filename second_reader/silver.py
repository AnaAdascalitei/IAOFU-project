"""Antrenare cu etichete „de argint” (silver labels): BC5CDR completat de modelul BioRED.

Problema: BC5CDR (1.000 de abstracte) are doar boli și substanțe adnotate, iar BioRED
(500 de abstracte) are 6 tipuri. Dacă le punem direct împreună, genele nemarcate din
BC5CDR îl învață pe model că genele NU sunt entități (adnotare parțială).

Soluția (aceeași idee ca la construirea BioRED, care a pornit de la abstracte BC5CDR
pre-adnotate automat cu PubTator):
  1. antrenăm modelul BioRED;
  2. îl lăsăm să marcheze în abstractele BC5CDR doar tipurile care lipsesc acolo
     (gene, organisme, mutații, linii celulare) = etichete „de argint”;
  3. păstrăm bolile și substanțele originale (adnotate de experți = „de aur”),
     armonizate cu regulile BioRED (fără aminoacizi; proteinele-medicament devin gene);
  4. antrenăm UN singur model pe BioRED + BC5CDR completat (~1.500 de abstracte).
"""
from __future__ import annotations

from . import data
from .data import Document, Entity

SILVER_TYPES = {"Gene", "Species", "Variant", "CellLine"}  # ce lipsește din BC5CDR

# Ghidul BioRED: „DO NOT annotate the amino acids to chemicals” și nici termeni generali.
NOT_CHEMICAL_IN_BIORED = {
    "amino acid", "amino acids", "nucleotide", "nucleotides",
    "alanine", "arginine", "asparagine", "aspartate", "aspartic acid", "cysteine",
    "glutamine", "glycine", "histidine", "isoleucine", "leucine", "lysine",
    "methionine", "phenylalanine", "proline", "serine", "threonine", "tryptophan",
    "tyrosine", "valine",
}


def _overlaps(e: Entity, others: list[Entity]) -> bool:
    return any(e.start < o.end and o.start < e.end for o in others)


def complete_document(doc: Document, biored_model, relabel_threshold: float = 0.9) -> tuple[Document, dict]:
    """Un abstract BC5CDR completat cu etichete de argint + statistici despre ce s-a schimbat."""
    stats = {"removed_amino": 0, "relabeled_gene": 0, "silver_added": 0}
    preds = biored_model.predict(doc)
    gene_spans = {(p.start, p.end): p for p in preds
                  if p.type == "Gene" and (p.score or 0) >= relabel_threshold}

    gold: list[Entity] = []
    for e in doc.entities:
        if e.type == "Chemical" and e.text.lower() in NOT_CHEMICAL_IN_BIORED:
            stats["removed_amino"] += 1
            continue
        if e.type == "Chemical" and (e.start, e.end) in gene_spans:
            # ex. „interferon”: BC5CDR îl vede ca medicament, BioRED ca proteină
            e = Entity(e.start, e.end, e.text, "Gene", e.db_id)
            stats["relabeled_gene"] += 1
        gold.append(e)

    silver = [p for p in preds if p.type in SILVER_TYPES and not _overlaps(p, gold)]
    stats["silver_added"] = len(silver)
    merged = sorted(gold + [Entity(p.start, p.end, p.text, p.type) for p in silver],
                    key=lambda e: (e.start, e.end))
    return Document(doc.pmid, doc.title, doc.abstract, merged), stats


def build_silver_training_set(biored_model, exclude: set[str] = frozenset(), verbose: bool = True) -> list[Document]:
    """BioRED (aur, toate tipurile) + BC5CDR completat (aur pentru boli/substanțe, argint pentru rest)."""
    biored = [d for d in data.load("biored", "train") + data.load("biored", "devel") if d.pmid not in exclude]
    biored_ids = {d.pmid for d in biored}
    # abstractele BC5CDR care sunt deja în BioRED le luăm din BioRED (acolo sunt adnotate complet)
    bc = [d for d in data.load("bc5cdr", "train") + data.load("bc5cdr", "devel")
          if d.pmid not in exclude and d.pmid not in biored_ids]
    totals = {"removed_amino": 0, "relabeled_gene": 0, "silver_added": 0}
    completed = []
    for d in bc:
        new, st = complete_document(d, biored_model)
        completed.append(new)
        for k in totals:
            totals[k] += st[k]
    if verbose:
        print(f"  (argint: {len(biored)} abstracte BioRED + {len(completed)} BC5CDR completate; "
              f"{totals['silver_added']} entități adăugate de modelul BioRED, "
              f"{totals['relabeled_gene']} substanțe reclasificate ca gene, "
              f"{totals['removed_amino']} aminoacizi scoși)")
    return biored + completed