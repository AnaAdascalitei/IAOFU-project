"""Descărcarea și citirea corpusurilor biomedicale în format PubTator.

Corpusuri suportate:
- ncbi    : NCBI Disease Corpus (Doğan et al., 2014) - doar boli
- bc5cdr  : BioCreative V CDR (Li et al., 2016) - boli, substanțe chimice și relații
- biored  : BioRED (Luo et al., 2022) - gene/proteine, boli, substanțe, organisme,
            mutații, linii celulare (600 de abstracte)

Formatul PubTator:
    PMID|t|titlu
    PMID|a|abstract
    PMID<TAB>start<TAB>end<TAB>mențiune<TAB>tip<TAB>ID_MeSH
    PMID<TAB>CID<TAB>ID_substanță<TAB>ID_boală      (doar BC5CDR: relații)

Pozițiile (start, end) sunt calculate pe textul "titlu + spațiu + abstract".
"""
from __future__ import annotations

import io
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_NCBI_BASE = "https://raw.githubusercontent.com/spyysalo/ncbi-disease/master/original-data"
_BC5CDR_ZIP = "https://raw.githubusercontent.com/JHnlp/BioCreative-V-CDR-Corpus/master/CDR_Data.zip"
_BC5CDR_DIR = "CDR_Data/CDR.Corpus.v010516"
_BIORED_ZIP = "https://ftp.ncbi.nlm.nih.gov/pub/lu/BioRED/BIORED.zip"

SOURCES = {
    "ncbi": {
        "train": f"{_NCBI_BASE}/train/NCBItrainset_corpus.txt",
        "devel": f"{_NCBI_BASE}/devel/NCBIdevelopset_corpus.txt",
        "test": f"{_NCBI_BASE}/test/NCBItestset_corpus.txt",
    },
    "bc5cdr": {
        "train": f"{_BC5CDR_DIR}/CDR_TrainingSet.PubTator.txt",
        "devel": f"{_BC5CDR_DIR}/CDR_DevelopmentSet.PubTator.txt",
        "test": f"{_BC5CDR_DIR}/CDR_TestSet.PubTator.txt",
    },
    # În arhiva BioRED fișierele se numesc Train / Dev / Test .PubTator
    "biored": {"train": "train.pubtator", "devel": "dev.pubtator", "test": "test.pubtator"},
}
SPLITS = ("train", "devel", "test")

# NCBI Disease are 4 subtipuri de boală; le unificăm într-un singur tip.
_TYPE_MAP = {
    "SpecificDisease": "Disease",
    "DiseaseClass": "Disease",
    "Modifier": "Disease",
    "CompositeMention": "Disease",
    "Disease": "Disease",
    "Chemical": "Chemical",
    # BioRED
    "GeneOrGeneProduct": "Gene",
    "DiseaseOrPhenotypicFeature": "Disease",
    "ChemicalEntity": "Chemical",
    "OrganismTaxon": "Species",
    "SequenceVariant": "Variant",
    "CellLine": "CellLine",
}


@dataclass(frozen=True)
class Entity:
    """O mențiune adnotată sau prezisă în text."""

    start: int
    end: int
    text: str
    type: str
    db_id: str = ""
    score: float | None = None  # încrederea modelului (doar la predicții)

    @property
    def key(self) -> tuple[int, int, str]:
        return (self.start, self.end, self.type)


@dataclass(frozen=True)
class Relation:
    """Relație substanță chimică -> boală (Chemical-Induced Disease, doar BC5CDR)."""

    type: str
    chemical_id: str
    disease_id: str


@dataclass
class Document:
    pmid: str
    title: str
    abstract: str
    entities: list[Entity] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)

    @property
    def text(self) -> str:
        return f"{self.title} {self.abstract}"


# ---------------------------------------------------------------- descărcare

def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as resp:
        return resp.read()


def download(dataset: str, data_dir: Path = DATA_DIR) -> Path:
    """Descarcă un corpus în data/<dataset>/ (o singură dată)."""
    if dataset not in SOURCES:
        raise ValueError(f"Corpus necunoscut: {dataset}. Opțiuni: {list(SOURCES)}")
    out = data_dir / dataset
    out.mkdir(parents=True, exist_ok=True)
    if all((out / f"{s}.txt").exists() for s in SPLITS):
        return out

    if dataset == "ncbi":
        for split, url in SOURCES["ncbi"].items():
            (out / f"{split}.txt").write_bytes(_fetch(url))
    elif dataset == "biored":
        local_zip = out / "BIORED.zip"
        if not local_zip.exists():
            try:
                local_zip.write_bytes(_fetch(_BIORED_ZIP))
            except Exception as exc:
                raise RuntimeError(
                    f"Nu am putut descărca BioRED ({exc}). Descarcă manual {_BIORED_ZIP} "
                    f"și pune fișierul BIORED.zip în {out}"
                ) from exc
        archive = zipfile.ZipFile(local_zip)
        names = {n.rsplit("/", 1)[-1].lower(): n for n in archive.namelist() if not n.startswith("__MACOSX")}
        for split, wanted in SOURCES["biored"].items():
            if wanted not in names:
                raise RuntimeError(f"Nu găsesc {wanted} în BIORED.zip. Conține: {sorted(names)[:10]}")
            (out / f"{split}.txt").write_bytes(archive.read(names[wanted]))
    else:
        archive = zipfile.ZipFile(io.BytesIO(_fetch(_BC5CDR_ZIP)))
        for split, member in SOURCES["bc5cdr"].items():
            (out / f"{split}.txt").write_bytes(archive.read(member))
    return out


# ---------------------------------------------------------------- citire

def parse_pubtator(raw: str) -> list[Document]:
    """Transformă textul PubTator într-o listă de documente.

    Documentele duplicate (același PMID) sunt păstrate o singură dată.
    """
    docs: dict[str, Document] = {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        if "|t|" in line[:20]:
            pmid, _, title = line.split("|", 2)
            # Un PMID repetat (duplicat cunoscut în NCBI: 8528200) suprascrie
            # documentul anterior, deci fiecare articol apare o singură dată.
            docs[pmid] = Document(pmid, title, "")
            continue
        if "|a|" in line[:20]:
            pmid, _, abstract = line.split("|", 2)
            docs[pmid].abstract = abstract
            continue

        cols = line.split("\t")
        doc = docs[cols[0]]
        if len(cols) >= 4 and cols[1] == "CID":
            doc.relations.append(Relation("CID", cols[2], cols[3]))
        elif len(cols) >= 6:
            start, end = int(cols[1]), int(cols[2])
            ent_type = _TYPE_MAP.get(cols[4], cols[4])
            ent = Entity(start, end, cols[3], ent_type, cols[5])
            if ent not in doc.entities:
                doc.entities.append(ent)

    for doc in docs.values():
        doc.entities.sort(key=lambda e: (e.start, e.end))
    return list(docs.values())


def load(dataset: str, split: str, data_dir: Path = DATA_DIR) -> list[Document]:
    """Încarcă un split (train / devel / test), descărcând corpusul dacă lipsește."""
    if split not in SPLITS:
        raise ValueError(f"Split necunoscut: {split}. Opțiuni: {SPLITS}")
    folder = download(dataset, data_dir)
    return parse_pubtator((folder / f"{split}.txt").read_text(encoding="utf-8"))


def entity_types(docs: list[Document]) -> list[str]:
    return sorted({e.type for d in docs for e in d.entities})