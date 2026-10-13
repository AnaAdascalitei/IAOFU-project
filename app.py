"""Second Reader – interfața de adnotare.

Pornire:
    streamlit run app.py

AI-ul propune entități (boli, substanțe chimice etc.); omul le acceptă, le respinge,
le corectează sau adaugă ce lipsește. Sistemul învață din corecturi, iar harta
semantică arată legăturile dintre entitățile confirmate. Toate acțiunile sunt
înregistrate anonim în results/study/ pentru studiul cu utilizatori.
"""
from __future__ import annotations

import copy
import hashlib
import html
import json
import pickle
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from second_reader import data  # noqa: E402
from second_reader.data import Document, Entity  # noqa: E402
from second_reader.feedback import FeedbackMemory  # noqa: E402
from second_reader.files import (  # noqa: E402
    SUPPORTED, export_annotated_pdf, has_pymupdf, load_file, load_pdf_pages, render_page,
)
from second_reader.text import sentences, tokenize  # noqa: E402

DATASET = "bc5cdr"
STUDY_DIR = ROOT / "results" / "study"
ARTICLES_DIR = ROOT / "articole"  # pune aici PDF-urile / documentele Word de adnotat
N_STUDY_DOCS = 8
LOW_CONFIDENCE = 0.8
# Modelele disponibile: pe ce corpus a fost antrenat și ce tipuri recunoaște
MODELS = {
    "bc5cdr": "Boli + substanțe (BC5CDR)",
    "biored": "Multi-tip: gene, organisme, mutații… (BioRED)",
    "combined": "Combinat: BC5CDR + BioRED",
    "silver": "Un singur model: BioRED + BC5CDR completat",
}
MODEL_TYPES = {
    "bc5cdr": ["Disease", "Chemical"],
    "biored": ["Gene", "Disease", "Chemical", "Species", "Variant", "CellLine"],
    "combined": ["Gene", "Disease", "Chemical", "Species", "Variant", "CellLine"],
    "silver": ["Gene", "Disease", "Chemical", "Species", "Variant", "CellLine"],
}
TYPE_LABEL = {"Disease": "boală", "Chemical": "substanță", "Gene": "genă / proteină",
              "Species": "organism", "Variant": "mutație", "CellLine": "linie celulară"}
BASE_COLORS = {"Disease": "#E24B4A", "Chemical": "#378ADD", "Gene": "#1D9E75",
               "Species": "#BA7517", "Variant": "#7F77DD", "CellLine": "#D4537E"}
EXTRA_COLORS = ["#639922", "#5F5E5A", "#993C1D", "#0F6E56", "#3C3489", "#72243E"]


def active_model() -> str:
    """La studiu folosim mereu BC5CDR (avem adnotări oficiale pentru comparație)."""
    ss = st.session_state
    return DATASET if ss.mode == "Studiu" else ss.model_name


def all_types() -> list[str]:
    base = MODEL_TYPES[active_model()]
    return base + [t for t in st.session_state.memory.types if t not in base]


def color(t: str) -> str:
    if t in BASE_COLORS:
        return BASE_COLORS[t]
    extra = [x for x in all_types() if x not in BASE_COLORS]
    return EXTRA_COLORS[extra.index(t) % len(EXTRA_COLORS)] if t in extra else "#888780"


def label(t: str) -> str:
    return TYPE_LABEL.get(t, t)


st.set_page_config(page_title="Second Reader", page_icon="🖊️", layout="wide")


# ======================================================================= resurse

@st.cache_resource(show_spinner="Se încarcă modelul (prima dată se și antrenează, ≈ 1 minut)…")
def load_model(name: str = DATASET):
    if name == "combined":
        # cele două modele rulează împreună; la suprapuneri câștigă „specialistul” tipului
        from second_reader.models.combined import DEFAULT_PREFER, CombinedModel
        return CombinedModel({"bc5cdr": load_model("bc5cdr"), "biored": load_model("biored")},
                             DEFAULT_PREFER)
    path = ROOT / "models" / f"crf_{name}.pkl"
    if not path.exists():
        from second_reader.models.crf import CRFModel
        if name == "silver":  # BC5CDR completat de modelul BioRED, apoi un singur model
            from second_reader.silver import build_silver_training_set
            train = build_silver_training_set(load_model("biored"), verbose=False)
        else:
            train = data.load(name, "train") + data.load(name, "devel")
        model = CRFModel().fit(train)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(pickle.dumps(model))
    return pickle.loads(path.read_bytes())


@st.cache_data(show_spinner=False)
def study_documents() -> list[dict]:
    """Abstracte scurte din setul de test (nevăzute la antrenare), cu 5–15 entități."""
    docs = sorted(data.load(DATASET, "test"), key=lambda d: len(d.text))
    chosen = [d for d in docs if 5 <= len(d.entities) <= 15 and len(d.text) > 500][:N_STUDY_DOCS]
    return [{"pmid": d.pmid, "title": d.title, "abstract": d.abstract} for d in chosen]


# ======================================================================= stare

def init_state() -> None:
    ss = st.session_state
    ss.setdefault("pid", "")
    ss.setdefault("mode", "Fișier")
    ss.setdefault("conf_mode", "Automat (pe jumătăți)")
    ss.setdefault("model_name", DATASET)
    ss.setdefault("idx", 0)
    ss.setdefault("doc", None)
    ss.setdefault("completed", [])
    ss.setdefault("memory", FeedbackMemory())
    ss.setdefault("memory_pid", None)
    ss.setdefault("file_name", None)
    ss.setdefault("file_chunks", [])
    ss.setdefault("file_results", [])
    ss.setdefault("file_bytes", None)
    ss.setdefault("file_pages", None)  # pentru PDF: pozițiile cuvintelor pe fiecare pagină


def show_confidence() -> bool:
    ss = st.session_state
    if ss.conf_mode == "Afișată":
        return True
    if ss.conf_mode == "Ascunsă":
        return False
    # Automat: participanții cu ID par văd încrederea în prima jumătate,
    # cei cu ID impar în a doua jumătate (ordine contrabalansată).
    digits = "".join(c for c in ss.pid if c.isdigit())
    first_half = ss.idx < N_STUDY_DOCS // 2
    even = int(digits or 0) % 2 == 0
    return first_half == even


def start_document(doc: Document) -> None:
    ss = st.session_state
    preds = load_model(active_model()).predict(doc)
    suggestions = []
    for i, (e, source) in enumerate(ss.memory.apply(doc, preds)):
        suggestions.append({
            "id": i, "start": e.start, "end": e.end, "text": e.text, "type": e.type,
            "score": e.score, "source": source, "status": "pending",
            "orig": {"start": e.start, "end": e.end, "type": e.type, "text": e.text, "score": e.score},
        })
    ss.doc = {
        "pmid": doc.pmid, "title": doc.title, "abstract": doc.abstract,
        "suggestions": suggestions, "history": [], "log": [],
        "t_start": time.time(), "show_conf": show_confidence(), "next_id": len(suggestions),
    }


def current_document() -> Document:
    d = st.session_state.doc
    return Document(d["pmid"], d["title"], d["abstract"])


def act(action: str, sid: int | None = None, **changes) -> None:
    """Aplică o acțiune a utilizatorului, cu posibilitate de anulare și înregistrare."""
    d = st.session_state.doc
    d["history"].append(copy.deepcopy(d["suggestions"]))
    entry = {"t": round(time.time() - d["t_start"], 2), "action": action, "id": sid}
    if action == "add":
        new = {"id": d["next_id"], "status": "added", "source": "om", "score": None, "orig": None, **changes}
        d["next_id"] += 1
        d["suggestions"].append(new)
        entry.update(changes)
        learn_now(changes["text"], changes["type"])
    else:
        s = next(x for x in d["suggestions"] if x["id"] == sid)
        entry["before"] = {k: s[k] for k in ("text", "type", "status")}
        s.update(changes)
        entry["after"] = {k: s[k] for k in ("text", "type", "status")}
        if action == "edit":
            learn_now(s["text"], s["type"])
    d["suggestions"].sort(key=lambda s: s["start"])
    d["log"].append(entry)
    if action in ("accept", "reject", "edit"):
        d["focus"] = next_pending(d, sid)


def next_pending(d: dict, after_id: int | None = None) -> int | None:
    """Următoarea propunere nedecisă (după cea curentă), ca omul să le ia pe rând."""
    pending = [s for s in d["suggestions"] if s["status"] == "pending"]
    if not pending:
        return None
    if after_id is not None:
        cur = next((s for s in d["suggestions"] if s["id"] == after_id), None)
        if cur is not None:
            later = [s for s in pending if s["start"] > cur["start"]]
            if later:
                return later[0]["id"]
    return pending[0]["id"]


def context(text: str, start: int, end: int, width: int = 70) -> str:
    """Fragmentul din jurul entității, ca omul să verifice fără să caute în pagină."""
    left = text[max(0, start - width):start].replace("\n", " ")
    right = text[end:end + width].replace("\n", " ")
    pre = "…" if start > width else ""
    post = "…" if end + width < len(text) else ""
    return (f"{pre}{html.escape(left)}<b><u>{html.escape(text[start:end])}</u></b>"
            f"{html.escape(right)}{post}")


def learn_now(mention: str, ent_type: str) -> None:
    """Omul a adăugat sau corectat o entitate: sistemul învață termenul pe loc și
    propune singur celelalte apariții din textul curent (sursa „învățat”)."""
    ss = st.session_state
    ss.memory.learn_term(mention, ent_type)
    if ss.pid:
        ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
    d = ss.doc
    text = current_document().text
    taken = [(x["start"], x["end"]) for x in d["suggestions"] if x["status"] != "rejected"]
    pattern = r"(?<!\w)" + re.escape(mention.strip()) + r"(?!\w)"
    for m in re.finditer(pattern, text, flags=re.IGNORECASE):
        a, b = m.start(), m.end()
        if any(a < y and x < b for x, y in taken):
            continue
        d["suggestions"].append({
            "id": d["next_id"], "start": a, "end": b, "text": text[a:b], "type": ent_type,
            "score": None, "source": "învățat", "status": "pending",
            "orig": {"start": a, "end": b, "type": ent_type, "text": text[a:b], "score": None},
        })
        d["next_id"] += 1
        taken.append((a, b))


def undo() -> None:
    d = st.session_state.doc
    if d["history"]:
        d["suggestions"] = d["history"].pop()
        d["log"].append({"t": round(time.time() - d["t_start"], 2), "action": "undo"})


def locate(text: str, needle: str, near: int) -> tuple[int, int] | None:
    """Găsește `needle` în text, cât mai aproape de poziția `near`."""
    hits = []
    low, n = text.lower(), needle.lower().strip()
    if not n:
        return None
    pos = low.find(n)
    while pos != -1:
        hits.append(pos)
        pos = low.find(n, pos + 1)
    if not hits:
        return None
    best = min(hits, key=lambda p: abs(p - near))
    return best, best + len(n)


def finish_document() -> None:
    ss = st.session_state
    d = ss.doc
    doc = current_document()
    final_s = [s for s in d["suggestions"] if s["status"] in ("accepted", "edited", "added")]
    rejected_s = [s for s in d["suggestions"] if s["status"] == "rejected"]
    final = [Entity(s["start"], s["end"], s["text"], s["type"]) for s in final_s]
    rejected = [Entity(s["orig"]["start"], s["orig"]["end"], s["orig"]["text"], s["orig"]["type"])
                for s in rejected_s if s["orig"]]
    ss.memory.learn(doc, final, rejected)

    record = {
        "participant": ss.pid, "mode": ss.mode, "pmid": d["pmid"], "position": ss.idx,
        "show_confidence": d["show_conf"],
        "seconds": round(time.time() - d["t_start"], 1),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "suggestions": [{k: s[k] for k in ("id", "start", "end", "text", "type", "score",
                                            "source", "status", "orig")} for s in d["suggestions"]],
        "log": d["log"],
    }
    if ss.mode != "Studiu":
        record["text"] = doc.text
    if ss.mode == "Fișier":
        record["file"] = ss.file_name
        ss.file_results.append({
            "file": ss.file_name, "fragment": ss.idx + 1, "text": doc.text,
            "page": ss.file_pages[ss.idx]["page"] if ss.file_pages else None,
            "entities": [{"start": e.start, "end": e.end, "text": e.text, "type": e.type} for e in final],
        })
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    with open(STUDY_DIR / f"annotations_{ss.pid}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")

    ss.completed.append({"text": doc.text, "entities": [vars(e) for e in final]})
    ss.idx += 1
    ss.doc = None


# ======================================================================= afișare

def render_text(d: dict) -> str:
    text = Document(d["pmid"], d["title"], d["abstract"]).text
    out, pos = [], 0
    for s in sorted(d["suggestions"], key=lambda x: x["start"]):
        if s["start"] < pos:
            continue
        out.append(html.escape(text[pos:s["start"]]))
        col = color(s["type"])
        bg = col + "2E"  # aceeași culoare, transparentă
        frag = html.escape(text[s["start"]:s["end"]])
        if s["status"] == "rejected":
            style = "text-decoration:line-through;color:#888;"
        elif s["status"] == "pending":
            low = d["show_conf"] and s["score"] is not None and s["score"] < LOW_CONFIDENCE
            border = "dashed" if low else "solid"
            style = f"border:2px {border} {col};border-radius:4px;padding:0 2px;"
        else:
            style = f"background:{bg};border-bottom:3px solid {col};border-radius:4px;padding:0 2px;"
        badge = ""
        if d["show_conf"] and s["score"] is not None and s["status"] == "pending":
            badge = f"<sup style='font-size:0.7em;color:{col}'>{s['score']:.2f}</sup>"
        if s["id"] == d.get("focus"):
            style += "box-shadow:0 0 0 3px #EF9F27;"
        out.append(f"<span style='{style}' title='{s['type']}'>{frag}</span>{badge}")
        pos = s["end"]
    out.append(html.escape(text[pos:]))
    body = "".join(out).replace("\n\n", "<br><br>")
    return f"<div style='font-size:1.08rem;line-height:2.0'>{body}</div>"


def legend() -> str:
    items = [f"<span style='border-bottom:3px solid {color(t)};padding:0 4px'>{label(t)}</span>"
             for t in all_types()]
    extra = " · contur = propunere nedecisă · fundal = confirmată · tăiat = respinsă"
    if st.session_state.doc and st.session_state.doc["show_conf"]:
        extra += f" · contur punctat = încredere sub {LOW_CONFIDENCE:.0%}"
    return f"<div style='font-size:0.85rem;color:#666'>{' · '.join(items)}{extra}</div>"


def suggestion_row(s: dict, d: dict) -> None:
    status_icon = {"pending": "⬜", "accepted": "✅", "rejected": "❌", "edited": "✏️", "added": "➕"}
    focused = s["id"] == d.get("focus")
    text = current_document().text
    with st.container(border=focused):
        meta = label(s["type"])
        if d["show_conf"] and s["score"] is not None:
            meta += f" · încredere {s['score']:.2f}"
        if s["source"] == "învățat":
            meta += " · învățat din corecturile tale"
        if s["source"] == "om":
            meta += " · adăugat de tine"
        col = color(s["type"])
        st.markdown(
            f"{status_icon[s['status']]} <span style='border-bottom:3px solid {col}'>"
            f"<b>{html.escape(s['text'])}</b></span> "
            f"<span style='color:#888;font-size:0.82em'>{meta}</span><br>"
            f"<span style='color:#666;font-size:0.85em'>{context(text, s['start'], s['end'])}</span>",
            unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns([1, 1, 0.6, 1])
        if c1.button("✓ Accept", key=f"acc{s['id']}", disabled=s["status"] == "accepted",
                     width="stretch"):
            act("accept", s["id"], status="accepted")
            st.rerun()
        if c2.button("✗ Resping", key=f"rej{s['id']}", disabled=s["status"] == "rejected",
                     width="stretch"):
            act("reject", s["id"], status="rejected")
            st.rerun()
        with c3.popover("✏️", help="Corectează textul sau tipul", width="stretch"):
            new_text = st.text_input("Textul corect", value=s["text"], key=f"et{s['id']}")
            types = all_types()
            new_type = st.selectbox("Tip", types, index=types.index(s["type"]) if s["type"] in types else 0,
                                    format_func=label, key=f"ty{s['id']}")
            if st.button("Salvează", key=f"sv{s['id']}"):
                span = locate(text, new_text, s["start"])
                if span is None:
                    st.error("Textul nu apare în fragment. Copiază-l exact din text.")
                else:
                    act("edit", s["id"], start=span[0], end=span[1], text=text[span[0]:span[1]],
                        type=new_type, status="edited")
                    st.rerun()
        if c4.button("📍 Arată", key=f"foc{s['id']}", help="Arată unde e în document",
                     type="primary" if focused else "secondary", width="stretch"):
            d["focus"] = s["id"]
            st.rerun()


def annotation_panel(d: dict) -> None:
    """Panoul din dreapta: propunerile, pe rând, cu contextul lor, plus adăugare."""
    ss = st.session_state
    pending = sum(s["status"] == "pending" for s in d["suggestions"])
    st.markdown(f"**Propunerile AI-ului** · {pending} nedecise din {len(d['suggestions'])}")
    b1, b2, b3 = st.columns(3)
    if b1.button("Acceptă restul", disabled=pending == 0, help="Acceptă toate propunerile nedecise"):
        for s in d["suggestions"]:
            if s["status"] == "pending":
                act("accept_all", s["id"], status="accepted")
        d["focus"] = None
        st.rerun()
    if b2.button("↶ Anulează", disabled=not d["history"]):
        undo()
        d["focus"] = next_pending(d)
        st.rerun()
    if b3.button("Gata ✔", type="primary", disabled=pending > 0,
                 help="Disponibil după ce ai decis toate propunerile"):
        finish_document()
        st.rerun()
    st.caption("📍 = arată în document · chenarul galben = propunerea curentă · "
               "după ✓ sau ✗ treci automat la următoarea")
    with st.container(height=760):
        for s in d["suggestions"]:
            suggestion_row(s, d)
    with st.expander("➕ Adaugă ce a ratat AI-ul / tipuri noi"):
        types_manager()
        with st.form("add", clear_on_submit=True):
            new_text = st.text_input("Text (copiat exact din fragment)")
            new_type = st.selectbox("Tip", all_types(), format_func=label)
            if st.form_submit_button("Adaugă"):
                text = current_document().text
                taken = [(s["start"], s["end"]) for s in d["suggestions"] if s["status"] != "rejected"]
                low, n = text.lower(), new_text.lower().strip()
                p = low.find(n) if n else -1  # prima apariție care nu e deja marcată
                while p != -1 and any(p < b and a < p + len(n) for a, b in taken):
                    p = low.find(n, p + 1)
                if p == -1:
                    st.error("Textul nu apare în fragment sau e deja marcat.")
                else:
                    act("add", start=p, end=p + len(n), text=text[p:p + len(n)], type=new_type)
                    st.rerun()
        mem = ss.memory
        blocked = sum(1 for n in mem.rejected.values() if n >= mem.block_after)
        st.caption(f"Ce a învățat sistemul de la tine: {len(mem.lexicon)} termeni confirmați, "
                   f"{blocked} termeni pe care nu îi mai propune.")
    if d["show_conf"]:
        st.caption("Numerele arată cât de sigur e AI-ul; contur punctat = încredere sub 80%.")


# ======================================================================= pagini

def page_annotate() -> None:
    ss = st.session_state
    if ss.mode == "Studiu":
        docs = study_documents()
        if ss.idx >= len(docs):
            st.success("Ai terminat toate abstractele. Mulțumim! Completează acum chestionarul din tab-ul „Chestionar”.")
            return
        if ss.doc is None:
            raw = docs[ss.idx]
            start_document(Document(raw["pmid"], raw["title"], raw["abstract"]))
        st.progress(ss.idx / len(docs), text=f"Abstractul {ss.idx + 1} din {len(docs)}")
    elif ss.mode == "Fișier":
        if not ss.file_chunks:
            page_upload()
            return
        n = len(ss.file_chunks)
        if ss.idx >= n:
            st.success(f"Ai terminat toate cele {n} fragmente din „{ss.file_name}”.")
            download_buttons()
            if st.button("Încarcă alt fișier"):
                ss.file_chunks, ss.file_results, ss.idx, ss.doc = [], [], 0, None
                ss.file_bytes, ss.file_pages, ss.file_name = None, None, None
                st.rerun()
            return
        if ss.doc is None:
            pid = "file-" + hashlib.sha1(f"{ss.file_name}-{ss.idx}".encode()).hexdigest()[:10]
            start_document(Document(pid, ss.file_chunks[ss.idx], ""))
        st.progress(ss.idx / n, text=f"„{ss.file_name}” · fragmentul {ss.idx + 1} din {n}")
        c1, c2, c3 = st.columns([1, 1, 3])
        if c1.button("Sari peste fragment", help="Treci la următorul fără să salvezi"):
            ss.idx, ss.doc = ss.idx + 1, None
            st.rerun()
        if c2.button("Termină acum", help="Oprește-te aici și descarcă ce ai adnotat"):
            ss.idx, ss.doc = n, None
            st.rerun()
    else:
        if ss.doc is None:
            txt = st.text_area("Lipește un fragment științific (în engleză)", height=180)
            if st.button("Analizează", type="primary") and txt.strip():
                pid = "free-" + hashlib.sha1(txt.encode()).hexdigest()[:10]
                start_document(Document(pid, txt.strip(), ""))
                st.rerun()
            return

    d = ss.doc
    if "focus" not in d:
        d["focus"] = next_pending(d)
    left, right = st.columns([7, 5], gap="medium")
    with left:  # documentul: pagina PDF sau textul
        if ss.mode == "Fișier" and ss.file_pages:
            with st.container(height=900):
                st.image(page_image(d), width="stretch",
                         caption=f"Pagina {ss.file_pages[ss.idx]['page'] + 1} din PDF")
            with st.expander("Textul extras din pagină (colorat)"):
                st.markdown(legend(), unsafe_allow_html=True)
                st.markdown(render_text(d), unsafe_allow_html=True)
        else:
            st.markdown(legend(), unsafe_allow_html=True)
            with st.container(height=900):
                st.markdown(render_text(d), unsafe_allow_html=True)
    with right:  # adnotarea, lângă document
        annotation_panel(d)


def types_manager() -> None:
    """Utilizatorul poate crea tipuri noi de entități (de ex. genă, organism, proces)."""
    ss = st.session_state
    with st.expander("Tipuri de entități (adaugă un tip nou)"):
        chips = " ".join(
            f"<span style='border:2px solid {color(t)};border-radius:10px;padding:1px 8px;"
            f"margin-right:4px;display:inline-block'>{html.escape(label(t))}</span>" for t in all_types())
        st.markdown(chips, unsafe_allow_html=True)
        known = ", ".join(label(t) for t in MODEL_TYPES[active_model()])
        st.caption(f"Modelul ales recunoaște singur: {known}. Tipurile noi le învață "
                   "din exemplele tale: după ce marchezi un termen, îl propune peste tot unde apare.")
        with st.form("new_type", clear_on_submit=True):
            name = st.text_input("Nume tip nou", placeholder="genă, organism, proces biologic…")
            if st.form_submit_button("Creează tipul"):
                name = name.strip()
                existing = {t.lower() for t in all_types()} | {label(t).lower() for t in all_types()}
                if not name:
                    st.error("Scrie un nume.")
                elif name.lower() in existing:
                    st.error("Tipul există deja.")
                else:
                    ss.memory.add_type(name)
                    if ss.pid:
                        ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
                    st.rerun()


def page_image(d: dict) -> bytes:
    """Pagina PDF cu propunerile desenate: contur = nedecis, fundal = confirmat, galben = curentă."""
    ss = st.session_state
    marks = [{"start": s["start"], "end": s["end"], "color": color(s["type"]),
              "filled": s["status"] != "pending", "focus": s["id"] == d.get("focus")}
             for s in d["suggestions"] if s["status"] != "rejected" or s["id"] == d.get("focus")]
    return render_page(ss.file_bytes, ss.file_pages[ss.idx], marks)


def open_file(name: str, content: bytes, max_chars: int = 1500, skip_refs: bool = True) -> bool:
    """Citește fișierul, îl împarte în fragmente și trece aplicația în modul „Fișier”."""
    ss = st.session_state
    pages = None
    try:
        if name.lower().endswith(".pdf") and has_pymupdf():
            pages = load_pdf_pages(content, skip_references=skip_refs)  # un fragment = o pagină
            chunks = [p["text"] for p in pages]
        else:
            chunks = load_file(name, content, max_chars=max_chars, skip_references=skip_refs)
    except Exception as exc:  # fișier corupt, format greșit, pachet lipsă
        st.sidebar.error(f"Nu am putut citi fișierul: {exc}")
        return False
    if not chunks:
        st.sidebar.error("Nu am găsit text. Dacă e un PDF scanat (imagine), textul nu poate fi extras.")
        return False
    ss.file_name, ss.file_chunks, ss.file_results = name, chunks, []
    ss.file_bytes, ss.file_pages = content, pages
    ss.mode, ss.idx, ss.doc = "Fișier", 0, None
    if not ss.pid:
        ss.pid = "local"
    return True


def sidebar_file_picker() -> None:
    """Butoanele din bara laterală: „Adaugă fișier” și „Alege din folder”."""
    st.subheader("📄 Articol de adnotat")
    tab_up, tab_folder = st.tabs(["Adaugă fișier", "Alege din folder"])
    with tab_up:
        up = st.file_uploader("Trage fișierul aici sau apasă „Browse files”", type=SUPPORTED,
                              key="sidebar_upload")
        if up is not None and st.button("Deschide fișierul", type="primary", key="open_upload"):
            if open_file(up.name, up.getvalue()):
                st.rerun()
    with tab_folder:
        ARTICLES_DIR.mkdir(exist_ok=True)
        files = sorted(f.name for f in ARTICLES_DIR.iterdir()
                       if f.is_file() and f.suffix.lower().lstrip(".") in SUPPORTED)
        if not files:
            st.caption(f"Folderul `articole` e gol. Pune PDF-uri sau fișiere Word în:\n\n`{ARTICLES_DIR}`")
        else:
            choice = st.selectbox("Fișiere din folderul `articole`", files, key="folder_choice")
            if st.button("Deschide fișierul", type="primary", key="open_folder"):
                if open_file(choice, (ARTICLES_DIR / choice).read_bytes()):
                    st.rerun()
    if st.session_state.file_name:
        st.caption(f"Deschis acum: **{st.session_state.file_name}**")
    st.divider()


def page_upload() -> None:
    ss = st.session_state
    st.write("Încarcă un articol științific în engleză. Textul e împărțit în fragmente "
             "scurte, pe care le adnotezi pe rând, la fel ca abstractele.")
    up = st.file_uploader("Fișier", type=SUPPORTED, help="PDF cu text selectabil (nu scanat), Word, sau text simplu")
    size = st.select_slider("Lungimea unui fragment (caractere)", [800, 1200, 1500, 2000, 3000], value=1500)
    skip_refs = st.checkbox("Ignoră bibliografia de la final", value=True)
    st.caption("La PDF, fiecare pagină devine un fragment și vezi pagina originală lângă text "
               "(necesită pachetul pymupdf). Lungimea de mai sus se aplică la Word și text.")
    if up is not None and st.button("Încarcă și începe", type="primary"):
        if open_file(up.name, up.getvalue(), max_chars=size, skip_refs=skip_refs):
            st.rerun()


def download_buttons() -> None:
    ss = st.session_state
    if not ss.file_results:
        st.info("Nu ai salvat niciun fragment.")
        return
    stem = Path(ss.file_name).stem
    st.download_button("Descarcă adnotările (JSON)", json.dumps(ss.file_results, ensure_ascii=False, indent=1),
                       file_name=f"{stem}_adnotari.json", mime="application/json")
    lines = ["fragment,start,end,text,type"]
    for r in ss.file_results:
        for e in r["entities"]:
            txt = e["text"].replace('"', '""')
            lines.append(f'{r["fragment"]},{e["start"]},{e["end"]},"{txt}",{e["type"]}')
    st.download_button("Descarcă adnotările (CSV)", "\n".join(lines),
                       file_name=f"{stem}_adnotari.csv", mime="text/csv")
    if ss.file_pages and ss.file_bytes:
        pdf = export_annotated_pdf(ss.file_bytes, ss.file_pages, ss.file_results,
                                   {t: color(t) for t in all_types()})
        st.download_button("Descarcă PDF-ul adnotat", pdf, file_name=f"{stem}_adnotat.pdf",
                           mime="application/pdf", type="primary")


def page_map() -> None:
    ss = st.session_state
    done = ss.completed
    if not done:
        st.info("Harta apare după ce termini primul abstract.")
        return
    nodes: dict[str, str] = {}
    edges: Counter = Counter()
    for rec in done:
        text = rec["text"]
        ents = [Entity(**e) for e in rec["entities"]]
        for sent in sentences(tokenize(text)):
            lo, hi = sent[0].start, sent[-1].end
            inside = [e for e in ents if lo <= e.start < hi]
            for e in inside:
                nodes[e.text.lower()] = e.type
            # legătură între oricare două entități de tipuri diferite din aceeași propoziție
            uniq = sorted({(e.text.lower(), e.type) for e in inside})
            for i, (a, ta) in enumerate(uniq):
                for b, tb in uniq[i + 1:]:
                    if ta != tb:
                        edges[(a, b)] += 1
    min_w = st.slider("Arată doar legăturile care apar de cel puțin", 1, 5, 1)
    shown = {k: w for k, w in edges.items() if w >= min_w}
    used = {n for pair in shown for n in pair}
    dot = ["graph G {", 'rankdir=LR; node [style=filled, fontname="Helvetica", fontsize=11];']
    for name, t in nodes.items():
        if used and name not in used:
            continue
        shape = {"Disease": "ellipse", "Chemical": "box"}.get(t, "hexagon")
        dot.append(f'"{name}" [fillcolor="{color(t)}55", color="{color(t)}", shape={shape}];')
    for (c, x), w in shown.items():
        dot.append(f'"{c}" -- "{x}" [penwidth={1 + w}, label="{w if w > 1 else ""}"];')
    dot.append("}")
    legend_txt = " · ".join(f"{label(t)} ({ {'Disease': 'oval', 'Chemical': 'dreptunghi'}.get(t, 'hexagon') })"
                            for t in all_types())
    st.caption(f"{legend_txt}. Două entități de tipuri diferite sunt legate dacă apar în aceeași "
               "propoziție, în textele confirmate de tine. Grosimea liniei = de câte ori.")
    st.graphviz_chart("\n".join(dot), width="stretch")


QUESTIONS_TRUST = [
    "Am încredere în propunerile AI-ului.",
    "Propunerile AI-ului sunt corecte de cele mai multe ori.",
    "Am verificat propunerile înainte să le accept.",
    "Știam când să nu am încredere în AI.",
    "Aș folosi AI-ul fără să verific propunerile.",
]
QUESTIONS_UTILITY = [
    "AI-ul m-a ajutat să lucrez mai repede.",
    "AI-ul m-a ajutat să găsesc entități pe care le-aș fi ratat.",
    "Aș folosi un astfel de instrument pentru a citi articole științifice.",
]
TLX = [
    ("Solicitare mentală", "Cât de solicitant mental a fost?"),
    ("Solicitare fizică", "Cât de solicitant fizic a fost?"),
    ("Presiunea timpului", "Cât de grăbit te-ai simțit?"),
    ("Performanță", "Cât de reușită ți s-a părut munca ta? (0 = perfect, 100 = eșec)"),
    ("Efort", "Cât de mult a trebuit să muncești?"),
    ("Frustrare", "Cât de frustrat sau iritat te-ai simțit?"),
]


def page_questionnaire() -> None:
    ss = st.session_state
    st.write("Răspunde după ce ai terminat abstractele. Nu există răspunsuri corecte sau greșite.")
    with st.form("q"):
        st.subheader("Încărcarea cognitivă (NASA-TLX)")
        tlx = {name: st.slider(q, 0, 100, 50, step=5, key=f"tlx{i}") for i, (name, q) in enumerate(TLX)}
        st.subheader("Încrederea")
        scale = ["1 – deloc de acord", "2", "3", "4", "5", "6", "7 – total de acord"]
        trust = {q: st.select_slider(q, scale, value="4", key=f"tr{i}") for i, q in enumerate(QUESTIONS_TRUST)}
        st.subheader("Utilitatea")
        util = {q: st.select_slider(q, scale, value="4", key=f"ut{i}") for i, q in enumerate(QUESTIONS_UTILITY)}
        comment = st.text_area("Comentarii (opțional): ce te-a ajutat, ce te-a încurcat?")
        if st.form_submit_button("Trimite", type="primary"):
            to_num = lambda v: int(v.split()[0])  # noqa: E731
            record = {
                "participant": ss.pid,
                "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "nasa_tlx": tlx, "nasa_tlx_raw_mean": round(sum(tlx.values()) / len(tlx), 1),
                "trust": {q: to_num(v) for q, v in trust.items()},
                "utility": {q: to_num(v) for q, v in util.items()},
                "comment": comment,
            }
            STUDY_DIR.mkdir(parents=True, exist_ok=True)
            (STUDY_DIR / f"questionnaire_{ss.pid}.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
            st.success("Mulțumim! Răspunsurile au fost salvate.")


def page_about() -> None:
    st.markdown("""
**Ce face instrumentul.** AI-ul citește un abstract științific și propune bolile și
substanțele chimice din el. Tu decizi: accepți (✓), respingi (✗), corectezi
(✏️) sau adaugi ce lipsește. Nimic nu se salvează fără decizia ta, iar orice
acțiune se poate anula (↶).

**Ce model folosește.** Un model CRF antrenat pe corpusul public BC5CDR (1.000 de
abstracte adnotate de experți). Rulează local: nu trimite textul nicăieri și nu
are cost per utilizare. Pe setul de test găsește corect cam 8 din 10 entități
(F1 strict 0,83), deci **greșește**: verifică propunerile.

**Al doilea model.** Pentru articole de biologie moleculară poți alege în bara din
stânga modelul **BioRED**, antrenat pe 600 de abstracte, care recunoaște și gene/proteine,
organisme, mutații și linii celulare.

**Modelul combinat.** Rulează ambele modele și le unește propunerile: la boli și
substanțe decide BC5CDR (antrenat pe mai multe date), la gene, organisme, mutații și
linii celulare decide BioRED.

**Modelul „silver”.** Un singur model antrenat pe BioRED plus abstractele BC5CDR
completate automat de modelul BioRED cu gene, organisme și mutații (fără aminoacizi,
după regulile BioRED).

**Cum învață.** Termenii pe care îi confirmi sunt propuși automat în abstractele
următoare; termenii pe care îi respingi nu mai sunt propuși.

**Ce se înregistrează.** Doar ID-ul de participant pe care îl alegi, acțiunile din
interfață și timpul. Nu se înregistrează nume sau alte date personale.

**Limite.** Modelul a învățat din abstracte biomedicale în engleză. Pe alte tipuri
de text (alte limbi, texte clinice, rețete) va greși mult mai des.
""")


# ======================================================================= main

def main() -> None:
    init_state()
    ss = st.session_state
    with st.sidebar:
        st.title("🖊️ Second Reader")
        st.caption("AI-ul scrie cu creionul, tu confirmi cu pixul.")
        modes = ["Fișier", "Studiu", "Text liber"]
        mode = st.radio("Mod", modes, index=modes.index(ss.mode), horizontal=True,
                        label_visibility="collapsed")
        if mode != ss.mode:
            ss.mode, ss.idx, ss.doc = mode, 0, None
            st.rerun()

        if ss.mode != "Studiu":
            choice = st.selectbox("Model AI", list(MODELS), index=list(MODELS).index(ss.model_name),
                                  format_func=MODELS.get,
                                  help="BC5CDR: boli și substanțe. BioRED: și gene/proteine, organisme, "
                                       "mutații, linii celulare. Combinat: ambele modele împreună (BC5CDR "
                                       "decide la boli și substanțe, BioRED la restul). Silver: un singur "
                                       "model antrenat pe BioRED + BC5CDR completat. Prima folosire "
                                       "antrenează modelul (1–5 minute).")
            if choice != ss.model_name:
                try:
                    load_model(choice)
                    ss.model_name, ss.doc = choice, None  # propunerile se refac cu noul model
                    st.rerun()
                except Exception as exc:
                    st.error(f"Modelul nu a putut fi pregătit: {exc}")
        if ss.mode == "Fișier":
            sidebar_file_picker()
        elif ss.mode == "Studiu":
            pid = st.text_input("ID participant", value="" if ss.pid == "local" else ss.pid,
                                placeholder="P01", help="Fără nume. ID par / impar decide ordinea condițiilor.")
            if pid.strip() != ss.pid and not (pid == "" and ss.pid == "local"):
                ss.pid = pid.strip()
                ss.idx, ss.doc, ss.completed = 0, None, []
            with st.expander("⚙️ Setări studiu"):
                options = ["Automat (pe jumătăți)", "Afișată", "Ascunsă"]
                ss.conf_mode = st.radio(
                    "Încrederea AI-ului", options, index=options.index(ss.conf_mode),
                    format_func=lambda o: o.split(" (")[0],
                    help="Automat: ID par → încrederea afișată în prima jumătate; ID impar → în a doua.")
                if st.button("Reîncepe studiul"):
                    ss.idx, ss.doc, ss.completed = 0, None, []
                    st.rerun()

    if ss.mode == "Studiu" and ss.pid in ("", "local"):
        st.info("Introdu un ID de participant în bara din stânga ca să începi studiul.")
        page_about()
        return
    if not ss.pid:
        ss.pid = "local"
    if ss.memory_pid != ss.pid:
        ss.memory = FeedbackMemory.load(STUDY_DIR / f"feedback_{ss.pid}.json")
        ss.memory_pid = ss.pid

    tab1, tab2, tab3, tab4 = st.tabs(["Adnotare", "Hartă semantică", "Chestionar", "Despre"])
    with tab1:
        page_annotate()
    with tab2:
        page_map()
    with tab3:
        page_questionnaire()
    with tab4:
        page_about()


main()