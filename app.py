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

from second_reader import data, ui  # noqa: E402
from second_reader.data import Document, Entity  # noqa: E402
from second_reader.feedback import FeedbackMemory, ocr_key, ocr_pattern  # noqa: E402
from second_reader.files import (  # noqa: E402
    SUPPORTED, export_annotated_pdf, has_pymupdf, load_file, load_pdf_pages, render_page,
)
from second_reader.text import sentences, tokenize  # noqa: E402

try:  # clic pe pagina PDF; fără componentă, pagina rămâne o imagine simplă
    from streamlit_image_coordinates import streamlit_image_coordinates
except ImportError:  # pragma: no cover
    streamlit_image_coordinates = None
from second_reader.textfix import (apply_rules, derive_rules, join_hyphenated, move_span,  # noqa: E402
                                   offset_map, replace_text)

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
# Paleta Okabe–Ito: sigură pentru daltoniști, standard în figurile științifice
BASE_COLORS = {"Disease": "#D55E00", "Chemical": "#0072B2", "Gene": "#009E73",
               "Species": "#B07A00", "Variant": "#CC79A7", "CellLine": "#3A9AD9"}
EXTRA_COLORS = ["#6B8E23", "#7A5C3E", "#5E4FA2", "#2F6F6F", "#8C2D5A", "#5F6B7A"]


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


st.set_page_config(page_title="Second Reader", page_icon=":material/ink_pen:", layout="wide")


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
    ss.setdefault("focus_mode", False)
    ss.setdefault("auto_repeat", True)
    ss.setdefault("panel_tab", "pending")
    ss.setdefault("auto_fix", True)
    ss.setdefault("page_cache", {})  # paginile vizitate, ca „Pagina anterioară” să le redeschidă cu tot cu decizii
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


def make_suggestion(sid: int, e: Entity, source: str) -> dict:
    """O propunere nouă; un termen deja confirmat de om vine acceptat, oricine l-ar propune."""
    ss = st.session_state
    known = ss.memory.known_type(e.text) if auto_repeat_on() else None
    retyped = known is not None and known != e.type
    auto = auto_repeat_on() and (source == "învățat" or known is not None)
    return {
        "id": sid, "start": e.start, "end": e.end, "text": e.text, "type": known if retyped else e.type,
        "score": e.score, "source": source,
        "status": ("edited" if retyped else "accepted") if auto else "pending",
        "auto": auto, "retyped": retyped,
        "orig": {"start": e.start, "end": e.end, "type": e.type, "text": e.text, "score": e.score},
    }


def start_document(doc: Document) -> None:
    ss = st.session_state
    preds = load_model(active_model()).predict(doc)
    suggestions = [make_suggestion(i, e, source) for i, (e, source) in enumerate(ss.memory.apply(doc, preds))]
    ss.doc = {
        "pmid": doc.pmid, "title": doc.title, "abstract": doc.abstract,
        "suggestions": suggestions, "history": [], "log": [], "original_title": doc.title,
        "t_start": time.time(), "show_conf": show_confidence(), "next_id": len(suggestions),
    }


def saved_page(name: str, idx: int) -> dict | None:
    """Ultima adnotare salvată (butonul „Gata” sau „Termină acum”) pentru pagina idx a fișierului."""
    ss = st.session_state
    path = STUDY_DIR / f"annotations_{ss.pid}.jsonl"
    if not path.exists():
        return None
    found = None
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("mode") == "Fișier" and r.get("file") == name and r.get("position") == idx and "text" in r:
            found = r
    return found


def restore_document(pid: str, r: dict) -> None:
    """Redeschide o pagină exact cum a lăsat-o omul data trecută: textul (cu corecturi) și deciziile."""
    ss = st.session_state
    text = r["text"].rstrip(" ")
    if text != ss.file_chunks[ss.idx]:
        _remap_page(ss.idx, ss.file_chunks[ss.idx], text)  # textul fusese corectat
    sugs = []
    for x in r["suggestions"]:
        x = dict(x)
        for k in ("auto", "retyped", "auto_rejected"):
            x.setdefault(k, False)
        sugs.append(x)
    ss.doc = {
        "pmid": pid, "title": text, "abstract": "", "suggestions": sugs, "history": [], "log": [],
        "original_title": text, "t_start": time.time(), "show_conf": r.get("show_confidence", True),
        "next_id": max((x["id"] for x in sugs), default=-1) + 1,
        "restored_from": r.get("finished_at", ""),
    }
    ss.file_results = [x for x in ss.file_results if x["fragment"] != ss.idx + 1]
    ss.file_results.append({
        "file": ss.file_name, "fragment": ss.idx + 1, "text": text + " ",
        "page": ss.file_pages[ss.idx]["page"] if ss.file_pages else None,
        "entities": [{k: x.get(k) for k in ("start", "end", "text", "type", "status", "source", "score")}
                     for x in sugs if x["status"] in ("accepted", "edited", "added")],
    })
    ss.file_results.sort(key=lambda x: x["fragment"])


def autofix_page() -> tuple[str, list]:
    """Aplică pe pagina curentă corecturile de text învățate, înainte ca AI-ul să o citească.
    Întoarce textul extras inițial (pentru „Revino”) și ce s-a corectat."""
    ss = st.session_state
    raw = ss.file_chunks[ss.idx]
    if not ss.auto_fix or (not ss.memory.text_fixes and not ss.memory.join_hyphens):
        return raw, []
    new, used = apply_rules(raw, ss.memory.text_fixes, ss.memory.join_hyphens)
    if new != raw:
        _remap_page(ss.idx, raw, new)
    return raw, used


def go_to(i: int) -> None:
    """Pleacă de pe pagina curentă (păstrând-o așa cum e) și deschide pagina i; o pagină
    vizitată deja se redeschide cu deciziile ei."""
    ss = st.session_state
    if ss.doc is not None and ss.mode == "Fișier":
        ss.page_cache[ss.idx] = copy.deepcopy(ss.doc)
    ss.idx = i
    ss.doc = copy.deepcopy(ss.page_cache[i]) if ss.mode == "Fișier" and i in ss.page_cache else None


def auto_repeat_on() -> bool:
    """Acceptarea automată a repetărilor; mereu oprită în Studiu, unde măsurăm fiecare decizie."""
    ss = st.session_state
    return ss.mode != "Studiu" and ss.auto_repeat


def accept_same(text: str, ent_type: str, except_id: int | None = None) -> None:
    """Omul a confirmat un termen: celelalte apariții nedecise ale lui (și în variantele de OCR,
    E1A = ElA = EIA) se acceptă; cele propuse cu alt tip primesc tipul ales de om."""
    d = st.session_state.doc
    k = ocr_key(text)
    for x in d["suggestions"]:
        if x["status"] != "pending" or x["id"] == except_id or ocr_key(x["text"]) != k:
            continue
        t = round(time.time() - d["t_start"], 2)
        if x["type"] == ent_type:
            x["status"], x["auto"] = "accepted", True
            d["log"].append({"t": t, "action": "auto_accept", "id": x["id"]})
        else:
            d["log"].append({"t": t, "action": "auto_retype", "id": x["id"], "from": x["type"], "to": ent_type})
            x["type"], x["status"], x["auto"], x["retyped"] = ent_type, "edited", True, True


def _remap_page(i: int, old: str, new: str) -> None:
    """Mută cutiile cuvintelor de pe pagina PDF i după ce textul ei s-a schimbat."""
    ss = st.session_state
    if ss.file_pages and i < len(ss.file_pages):
        m = offset_map(old, new)
        ss.file_pages[i]["words"] = [[*move_span(m, a, b), box] for a, b, box in ss.file_pages[i]["words"]]
        ss.file_pages[i]["text"] = new
    if ss.mode == "Fișier" and i < len(ss.file_chunks):
        ss.file_chunks[i] = new


def set_text(new: str, why: str) -> None:
    """Înlocuiește textul fragmentului curent și mută propunerile pe noile poziții."""
    ss = st.session_state
    d = ss.doc
    old = d["title"]
    if new == old:
        return
    m = offset_map(old, new)
    kept = []
    for s in d["suggestions"]:
        a, b = move_span(m, s["start"], s["end"])
        if b <= a or not new[a:b].strip():
            continue  # textul propunerii a fost șters
        s["start"], s["end"], s["text"] = a, b, new[a:b]
        if s["orig"]:
            s["orig"]["start"], s["orig"]["end"] = move_span(m, s["orig"]["start"], s["orig"]["end"])
        kept.append(s)
    d["suggestions"], d["title"] = kept, new
    d["history"], d["mem_history"] = [], []  # pozițiile vechi nu mai sunt valabile
    d["log"].append({"t": round(time.time() - d["t_start"], 2), "action": "text_edit", "why": why,
                     "len_before": len(old), "len_after": len(new)})
    _remap_page(ss.idx, old, new)


def reanalyze() -> None:
    """Rulează din nou AI-ul pe textul corectat: deciziile rămân, propunerile nedecise se refac."""
    ss = st.session_state
    d = ss.doc
    doc = current_document()
    decided = [s for s in d["suggestions"] if s["status"] != "pending"]
    taken = [(s["start"], s["end"]) for s in decided]
    fresh = []
    for e, source in ss.memory.apply(doc, load_model(active_model()).predict(doc)):
        if any(e.start < b and a < e.end for a, b in taken):
            continue
        fresh.append(make_suggestion(d["next_id"], e, source))
        d["next_id"] += 1
    d["suggestions"] = sorted(decided + fresh, key=lambda s: s["start"])
    d["focus"] = next_pending(d)
    d["log"].append({"t": round(time.time() - d["t_start"], 2), "action": "reanalyze", "new": len(fresh)})


def text_editor(d: dict) -> None:
    """Corectarea textului extras: înlocuiri, editare liberă, reanaliză, revenire la original."""
    ss = st.session_state
    if ss.mode == "Studiu":
        st.caption("În modul Studiu textul nu se poate edita: adnotarea experților depinde de el.")
        return
    t2, t1 = st.tabs(["Editează textul", "Înlocuiește peste tot"])
    with t1:
        with st.form(f"repl_{int(d['t_start'] * 1000)}", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            find = c1.text_input("Caută", placeholder="ElA")
            repl = c2.text_input("Înlocuiește cu", placeholder="E1A")
            later = st.checkbox("Și pe paginile următoare ale fișierului", value=True,
                                disabled=ss.mode != "Fișier")
            if st.form_submit_button("Înlocuiește peste tot") and find.strip():
                ss.memory.add_text_fix(find, repl)
                ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
                new, n = replace_text(d["title"], find.strip(), repl)
                set_text(new, f"înlocuire: {find} → {repl}")
                extra = 0
                if later and ss.mode == "Fișier":
                    for i in range(ss.idx + 1, len(ss.file_chunks)):
                        nt, k = replace_text(ss.file_chunks[i], find.strip(), repl)
                        if k:
                            _remap_page(i, ss.file_chunks[i], nt)
                            extra += k
                st.session_state.text_msg = (f"„{find}” → „{repl}”: {n} pe pagina asta"
                                             + (f", {extra} pe paginile următoare." if later and ss.mode == "Fișier" else "."))
                st.rerun()
        if st.button("Lipește cuvintele despărțite la capăt de rând (dif- fer → differ)"):
            ss.memory.join_hyphens = True
            ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
            new, n = join_hyphenated(d["title"])
            set_text(new, "cuvinte despărțite lipite")
            st.session_state.text_msg = f"{n} cuvinte lipite la loc."
            st.rerun()
    with t2:
        edited = st.text_area("Textul paginii", value=d["title"], height=260, label_visibility="collapsed",
                              key=f"full_{int(d['t_start'] * 1000)}_{len(d['title'])}_{hash(d['title']) % 10**6}")
        if st.button("Salvează textul", type="primary"):
            for wrong, right in derive_rules(d["title"], edited):
                ss.memory.add_text_fix(wrong, right)
            ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
            set_text(edited, "editare liberă")
            st.session_state.text_msg = "Textul a fost salvat, iar propunerile au fost mutate pe noile poziții."
            st.rerun()
    if st.session_state.get("text_msg"):
        st.success(st.session_state.pop("text_msg"))
    c1, c2 = st.columns(2)
    if c1.button("Propune din nou pe textul corectat", width="stretch",
                 help="AI-ul analizează din nou pagina; ce ai decis deja rămâne neschimbat."):
        reanalyze()
        st.rerun()
    if c2.button("Revino la textul extras inițial", width="stretch",
                 disabled=d["title"] == d.get("original_title", d["title"])):
        set_text(d["original_title"], "revenire la original")
        st.rerun()


def current_document() -> Document:
    d = st.session_state.doc
    return Document(d["pmid"], d["title"], d["abstract"])


def act(action: str, sid: int | None = None, **changes) -> None:
    """Aplică o acțiune a utilizatorului, cu posibilitate de anulare și înregistrare."""
    ss = st.session_state
    d = ss.doc
    d["history"].append(copy.deepcopy(d["suggestions"]))
    d.setdefault("mem_history", []).append(ss.memory.snapshot())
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
        if action == "edit":
            # o corectură nu e încă o decizie: propunerea rămâne în „De decis” până la Accept sau Resping
            changes["status"] = "pending"
            s["corrected"] = True
        elif action in ("accept", "accept_all") and s.get("corrected"):
            changes["status"] = "edited"  # acceptată după corectură
        s.update(changes)
        s["auto"] = s["retyped"] = s["auto_rejected"] = False  # acum a decis omul, nu sistemul
        entry["after"] = {k: s[k] for k in ("text", "type", "status")}
        if action in ("accept", "accept_all"):
            learn_now(s["text"], s["type"])  # termenul confirmat e propus și în restul textului
            if auto_repeat_on():
                accept_same(s["text"], s["type"], s["id"])  # o singură confirmare ajunge
        elif action == "reject":
            forget_now(s)  # termenul respins nu mai e propus, nici aici, nici data viitoare
    d["suggestions"].sort(key=lambda s: s["start"])
    d["log"].append(entry)
    if action in ("accept", "reject"):
        d["focus"] = next_pending(d, sid)
    elif action == "edit":
        d["focus"] = sid  # rămâi pe propunerea corectată, ca s-o confirmi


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
    return (f"{pre}{html.escape(left)}<mark>{html.escape(text[start:end])}</mark>"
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
    pattern = ocr_pattern(mention)
    for m in re.finditer(pattern, text, flags=re.IGNORECASE):
        a, b = m.start(), m.end()
        if any(a < y and x < b for x, y in taken):
            continue
        d["suggestions"].append({
            "id": d["next_id"], "start": a, "end": b, "text": text[a:b], "type": ent_type,
            "score": None, "source": "învățat", "status": "accepted" if auto_repeat_on() else "pending",
            "auto": auto_repeat_on(),
            "orig": {"start": a, "end": b, "type": ent_type, "text": text[a:b], "score": None},
        })
        d["next_id"] += 1
        taken.append((a, b))


def forget_now(s: dict) -> None:
    """Omul a respins o propunere: sistemul învață pe loc. Celelalte apariții nedecise ale
    aceluiași termen, cu același tip, dispar din listă, iar memoria se salvează imediat,
    deci termenul nu mai apare nici dacă redeschizi articolul."""
    ss = st.session_state
    orig = s["orig"] or s
    ss.memory.reject_term(orig["text"], orig["type"])
    ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
    if ss.memory.rejected[(orig["text"].lower(), orig["type"])] < ss.memory.block_after:
        return
    for x in ss.doc["suggestions"]:
        if (x["status"] == "pending" and x["id"] != s["id"] and x["type"] == orig["type"]
                and ocr_key(x["text"]) == ocr_key(orig["text"])):
            x["status"], x["auto_rejected"] = "rejected", True
            ss.doc["log"].append({"t": round(time.time() - ss.doc["t_start"], 2),
                                  "action": "auto_reject", "id": x["id"]})


def undo() -> None:
    ss = st.session_state
    d = ss.doc
    if d["history"]:
        d["suggestions"] = d["history"].pop()
        if d.get("mem_history"):
            ss.memory.restore(d["mem_history"].pop())
            ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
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
    final = [Entity(s["start"], s["end"], s["text"], s["type"]) for s in final_s]
    ss.memory.learn(doc, final, [])  # respingerile au fost deja învățate pe loc (forget_now)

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
        ss.file_results = [r for r in ss.file_results if r["fragment"] != ss.idx + 1]
        ss.file_results.append({
            "file": ss.file_name, "fragment": ss.idx + 1, "text": doc.text,
            "page": ss.file_pages[ss.idx]["page"] if ss.file_pages else None,
            "entities": [{"start": s["start"], "end": s["end"], "text": s["text"], "type": s["type"],
                          "status": s["status"], "source": s["source"], "score": s["score"]}
                         for s in final_s],
        })
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    with open(STUDY_DIR / f"annotations_{ss.pid}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")

    ss.completed = [c for c in ss.completed if c["text"] != doc.text]
    ss.completed.append({"text": doc.text, "entities": [vars(e) for e in final]})
    ss.file_results.sort(key=lambda r: r["fragment"])
    go_to(ss.idx + 1)


# ======================================================================= afișare

def render_text(d: dict) -> str:
    """Documentul ca pagină de articol; entitățile sunt marcate după stare:
    contur = nedecisă, contur punctat = încredere mică, fundal = confirmată, tăiat = respinsă."""
    text = Document(d["pmid"], d["title"], d["abstract"]).text
    out, pos = [], 0
    for s in sorted(d["suggestions"], key=lambda x: x["start"]):
        if s["start"] < pos:
            continue
        out.append(html.escape(text[pos:s["start"]]))
        frag = html.escape(text[s["start"]:s["end"]])
        if s["status"] == "rejected":
            cls = "ent ent-rej"
        elif s["status"] == "pending":
            low = d["show_conf"] and s["score"] is not None and s["score"] < LOW_CONFIDENCE
            cls = "ent ent-low" if low else "ent ent-pending"
        else:
            cls = "ent ent-done"
        if s["id"] == d.get("focus"):
            cls += " ent-focus"
        tip = label(s["type"])
        if s["score"] is not None:
            tip += f" · încredere {s['score']:.2f}"
        badge = ""
        if d["show_conf"] and s["score"] is not None and s["status"] == "pending":
            badge = f"<span class='ent-score' style='--c:{color(s['type'])}'>{s['score']:.2f}</span>"
        out.append(f"<span class='{cls}' style='--c:{color(s['type'])}' title='{html.escape(tip)}'>"
                   f"{frag}</span>{badge}")
        pos = s["end"]
    out.append(html.escape(text[pos:]))
    paras = "".join(f"<p>{p}</p>" for p in "".join(out).split("\n\n") if p.strip())
    return f"<div class='sr-doc'>{paras}</div>"


def legend() -> str:
    """Legenda de deasupra documentului: tipurile (culori) și notația (stări)."""
    chips = "".join(ui.chip(label(t), color(t)) for t in all_types())
    c = "#5B6675"
    key = (f"<span class='sr-key'><i style='box-shadow:inset 0 0 0 1.5px {c}'></i>nedecisă</span>"
           f"<span class='sr-key'><i style='background:#E3E6EA;box-shadow:inset 0 -2px 0 {c}'></i>confirmată</span>"
           f"<span class='sr-key'><i style='background:#FFF1A8;box-shadow:0 0 0 1.5px #1B2A41'></i>curentă</span>"
           "<span class='sr-key'><s>respinsă</s></span>")
    if st.session_state.doc and st.session_state.doc["show_conf"]:
        key += (f"<span class='sr-key'><i style='outline:1.5px dashed {c};outline-offset:-1px'></i>"
                f"încredere &lt; {LOW_CONFIDENCE:.0%}</span>")
    return f"<div class='sr-legend'>{chips}<span class='sr-sep'></span>{key}</div>"


STATUS_LABEL = {"pending": "nedecis", "accepted": "acceptat", "rejected": "respins",
                "edited": "corectat", "added": "adăugat"}


def suggestion_row(s: dict, d: dict) -> None:
    """Un card de adnotare: entitatea, tipul, încrederea, contextul și acțiunile."""
    focused = s["id"] == d.get("focus")
    text = current_document().text
    state = "focus" if focused else ("open" if s["status"] == "pending" else "done")
    col = color(s["type"])
    with st.container(key=f"card_{state}_{s['id']}"):
        conf = ""
        if d["show_conf"] and s["score"] is not None:
            conf = ui.confidence(s["score"], LOW_CONFIDENCE)
        status = ("" if s["status"] == "pending"
                  else f"<span class='sr-status {s['status']}'>{STATUS_LABEL[s['status']]}</span>")
        src = ""
        if s.get("corrected") and s["status"] == "pending":
            src = "<div class='sr-src'><b>Corectat de tine.</b> Apasă Accept ca să confirmi sau Resping.</div>"
        elif s.get("auto_rejected"):
            src = "<div class='sr-src'>Respins automat: același termen l-ai respins deja.</div>"
        elif s.get("retyped"):
            src = (f"<div class='sr-src'>Tip corectat automat în „{html.escape(label(s['type']))}”, "
                   f"cum l-ai confirmat deja. AI-ul propusese „{html.escape(label(s['orig']['type']))}”.</div>")
        elif s.get("auto"):
            src = "<div class='sr-src'>Acceptat automat: același termen l-ai confirmat deja.</div>"
        elif s["source"] == "învățat":
            src = "<div class='sr-src'>Propus pentru că l-ai confirmat mai devreme.</div>"
        elif s["source"] == "om":
            src = "<div class='sr-src'>Adăugat de tine.</div>"
        st.markdown(
            f"<div class='sr-card'><div class='sr-card-head'>"
            f"<span class='sr-mention'>{html.escape(s['text'])}</span>{ui.chip(label(s['type']), col)}"
            f"{status}"
            f"{conf}</div><div class='sr-ctx' style='--c:{col}'>{context(text, s['start'], s['end'])}</div>"
            f"{src}</div>", unsafe_allow_html=True)
        c1, c2 = st.columns(2, gap="small")
        c3, c4 = st.columns(2, gap="small")
        if c1.button("Accept", key=f"acc{s['id']}",
                     disabled=s["status"] == "accepted", width="stretch"):
            act("accept", s["id"], status="accepted")
            st.rerun()
        if c2.button("Resping", key=f"rej{s['id']}",
                     disabled=s["status"] == "rejected", width="stretch"):
            act("reject", s["id"], status="rejected")
            st.rerun()
        with c3.popover("Corectez", help="Corectează textul sau tipul",
                        width="stretch"):
            # cheia include documentul și poziția: altfel câmpul păstrează textul unei propuneri
            # cu același număr de pe o pagină anterioară
            wkey = f"{int(d['t_start'] * 1000)}_{s['id']}_{s['start']}_{s['end']}_{s['type']}"
            new_text = st.text_input("Textul corect", value=s["text"], key=f"et{wkey}")
            types = all_types()
            new_type = st.selectbox("Tip", types, index=types.index(s["type"]) if s["type"] in types else 0,
                                    format_func=label, key=f"ty{wkey}")
            if st.button("Salvează", key=f"sv{wkey}", type="primary"):
                span = locate(text, new_text, s["start"])
                if span is None:
                    st.error("Textul nu apare în fragment. Copiază-l exact din text.")
                else:
                    act("edit", s["id"], start=span[0], end=span[1], text=text[span[0]:span[1]],
                        type=new_type, status="edited")
                    st.rerun()
        if c4.button("Arată", key=f"jump{s['id']}",
                     help="Arată unde e în document", disabled=focused, width="stretch"):
            select(s["id"])
            st.rerun()


VIEWS = {"pending": "De decis", "done": "Acceptate", "rejected": "Respinse"}


def view_of(s: dict) -> str:
    """În care filă a panoului stă o propunere."""
    return {"pending": "pending", "rejected": "rejected"}.get(s["status"], "done")


def select(sid: int | None) -> None:
    """Selectează o propunere: o face curentă și deschide fila în care se află."""
    ss = st.session_state
    ss.doc["focus"] = sid
    s = next((x for x in ss.doc["suggestions"] if x["id"] == sid), None)
    if s is not None:
        ss.panel_tab = view_of(s)


def annotation_panel(d: dict) -> None:
    """Panoul din dreapta: contoarele, acțiunile de ansamblu, apoi propunerile pe rând."""
    ss = st.session_state
    sug = d["suggestions"]
    pending = sum(s["status"] == "pending" for s in sug)
    counts = {"pending": pending,
              "ok": sum(s["status"] in ("accepted", "edited") for s in sug),
              "bad": sum(s["status"] == "rejected" for s in sug),
              "add": sum(s["status"] == "added" for s in sug)}
    hint = "" if ss.focus_mode else ("<div class='sr-sub'>Ia-le pe rând: după Accept sau Resping treci "
                                     "automat la următoarea.</div>")
    st.markdown("<div class='sr-h'>Propunerile AI-ului</div>" + hint + ui.tally(counts),
                unsafe_allow_html=True)
    b1, b2, b3 = st.columns(3)
    if b1.button("Acceptă tot", disabled=pending == 0, width="stretch",
                 help="Acceptă toate propunerile nedecise"):
        for s in sug:
            if s["status"] == "pending":
                act("accept_all", s["id"], status="accepted")
        d["focus"] = None
        st.rerun()
    if b2.button("Anulează", disabled=not d["history"], width="stretch"):
        undo()
        d["focus"] = next_pending(d)
        st.rerun()
    if b3.button("Gata", type="primary", disabled=pending > 0, width="stretch",
                 help="Disponibil după ce ai decis toate propunerile"):
        finish_document()
        st.rerun()
    groups = {v: [s for s in sug if view_of(s) == v] for v in VIEWS}
    # fila aleasă e ținută de aplicație (panel_tab), nu de widget: unele versiuni de Streamlit
    # resetează widgetul când se schimbă numerele din etichete, iar fila ar sări la „De decis”
    with st.container(key="panel_view"):
        chosen = st.segmented_control("Propuneri", list(VIEWS), default=ss.panel_tab,
                                      label_visibility="collapsed", width="stretch",
                                      format_func=lambda v: f"{VIEWS[v]} ({len(groups[v])})")
    if chosen and chosen != ss.panel_tab:
        ss.panel_tab = chosen
        st.rerun()
    view = ss.panel_tab
    with st.container(height=720, border=False, key="cardlist"):
        shown = groups[view]
        # propunerea selectată (din pagină sau cu „Arată”) stă prima în listă
        shown = sorted(shown, key=lambda s: s["id"] != d.get("focus"))
        if not sug:
            st.caption("AI-ul nu a găsit nicio entitate în acest fragment. Adaugă manual ce lipsește.")
        elif not shown:
            st.caption({"pending": "Ai decis toate propunerile. Apasă „Gata”.",
                        "done": "Nu ai acceptat încă nimic pe această pagină.",
                        "rejected": "Nu ai respins încă nimic pe această pagină."}[view])
        for s in shown:
            suggestion_row(s, d)
    if st.session_state.get("add_msg"):
        st.success(st.session_state.pop("add_msg"))
    with st.expander("Adaugă ce a ratat AI-ul / tipuri noi"):
        types_manager()
        with st.form("add", clear_on_submit=True):
            new_text = st.text_input("Text din fragment", help="E1A găsește și ElA sau EIA (erori de OCR).")
            new_type = st.selectbox("Tip", all_types(), format_func=label)
            if st.form_submit_button("Adaugă"):
                text = current_document().text
                taken = [(s["start"], s["end"]) for s in d["suggestions"] if s["status"] != "rejected"]
                # prima apariție nemarcată; „E1A” găsește și „ElA” sau „EIA” scrise de OCR
                hit = None
                if new_text.strip():
                    for m in re.finditer(ocr_pattern(new_text), text, flags=re.IGNORECASE):
                        if not any(m.start() < b and a < m.end() for a, b in taken):
                            hit = m
                            break
                if hit is None and new_text.strip():
                    # textul conține un singur marcaj existent (de ex. „adenovirus” în „adenovirus type 2”):
                    # extinde marcajul acela în loc să adauge unul nou peste el
                    marks = [x for x in d["suggestions"] if x["status"] != "rejected"]
                    for m in re.finditer(ocr_pattern(new_text), text, flags=re.IGNORECASE):
                        inside = [x for x in marks if m.start() < x["end"] and x["start"] < m.end()]
                        if len(inside) == 1 and m.start() <= inside[0]["start"] and inside[0]["end"] <= m.end():
                            x, before = inside[0], inside[0]["text"]
                            act("edit", x["id"], start=m.start(), end=m.end(), text=m.group(0), type=new_type)
                            act("accept", x["id"], status="accepted")
                            st.session_state.add_msg = f"„{before}” era deja marcat; l-am extins la „{m.group(0)}”."
                            st.rerun()
                if hit is None:
                    found = new_text.strip() and re.search(ocr_pattern(new_text), text, flags=re.IGNORECASE)
                    st.error("Textul e deja marcat (sau se suprapune cu mai multe marcaje). Folosește Corectez "
                             "pe propunerea existentă." if found else
                             "Textul nu apare în fragment. Verifică textul extras (fila Corectează).")
                else:
                    act("add", start=hit.start(), end=hit.end(), text=hit.group(0), type=new_type)
                    st.rerun()
        mem = ss.memory
        blocked = sum(1 for n in mem.rejected.values() if n >= mem.block_after)
        st.caption(f"Ce a învățat sistemul de la tine: {len(mem.lexicon)} termeni confirmați, "
                   f"{blocked} termeni pe care nu îi mai propune.")


# ======================================================================= pagini

def page_annotate() -> None:
    ss = st.session_state
    if ss.mode == "Studiu":
        docs = study_documents()
        if ss.idx >= len(docs):
            ui.breadcrumb(["Studiu", f"Participant {ss.pid}", "Finalizat"], len(docs), len(docs))
            st.success("Ai terminat toate abstractele. Mulțumim! Completează acum chestionarul din "
                       "tab-ul „Chestionar”.")
            return
        if ss.doc is None:
            raw = docs[ss.idx]
            start_document(Document(raw["pmid"], raw["title"], raw["abstract"]))
        ui.breadcrumb(["Studiu", f"Participant {ss.pid}", f"Abstract {ss.idx + 1} din {len(docs)}",
                       f"PMID {ss.doc['pmid']}"], ss.idx, len(docs))
    elif ss.mode == "Fișier":
        if not ss.file_chunks:
            page_upload()
            return
        n = len(ss.file_chunks)
        unit = "Pagina" if ss.file_pages else "Fragmentul"
        if ss.idx >= n:
            ui.breadcrumb(["Fișier", ss.file_name, "Finalizat"], n, n)
            st.success(f"Ai terminat toate cele {n} fragmente din „{ss.file_name}”.")
            download_buttons()
            if st.button("← Înapoi la ultima pagină"):
                go_to(n - 1)
                st.rerun()
            if st.button("Încarcă alt fișier"):
                ss.page_cache = {}
                ss.file_chunks, ss.file_results, ss.idx, ss.doc = [], [], 0, None
                ss.file_bytes, ss.file_pages, ss.file_name = None, None, None
                st.rerun()
            return
        if ss.doc is None:
            pid = "file-" + hashlib.sha1(f"{ss.file_name}-{ss.idx}".encode()).hexdigest()[:10]
            saved = None if ss.get("fresh_page") == ss.idx else saved_page(ss.file_name, ss.idx)
            ss.pop("fresh_page", None)
            if saved:
                restore_document(pid, saved)
            else:
                raw, used = autofix_page()
                start_document(Document(pid, ss.file_chunks[ss.idx], ""))
                ss.doc["original_title"], ss.doc["auto_fixed"] = raw, used
        where = (f"Pagina {ss.file_pages[ss.idx]['page'] + 1} din PDF" if ss.file_pages
                 else f"Fragmentul {ss.idx + 1} din {n}")
        if ss.doc.get("auto_fixed") and not ss.focus_mode:
            fixes = ", ".join(f"{a} → {b} ({n})" for a, b, n in ss.doc["auto_fixed"][:6])
            more = len(ss.doc["auto_fixed"]) - 6
            st.caption(f"Text corectat automat, cum l-ai corectat data trecută: {fixes}"
                       + (f" și încă {more}" if more > 0 else "")
                       + ". Textul extras inițial îl găsești la „Corectează” → „Revino la textul extras inițial”.")
        if ss.doc.get("restored_from") and not ss.focus_mode:
            ci, cb = st.columns([4, 1.2], vertical_alignment="center")
            ci.info(f"Ai adnotat deja această pagină ({ss.doc['restored_from'][:16].replace('T', ' ')} UTC). "
                    "Vezi exact deciziile tale de atunci; le poți schimba.")
            if cb.button("Începe de la zero", help="Ignoră adnotarea salvată și cere din nou propunerile AI-ului"):
                ss.page_cache.pop(ss.idx, None)
                ss.fresh_page, ss.doc = ss.idx, None
                st.rerun()
        ui.breadcrumb(["Fișier", ss.file_name, where], ss.idx, n)
        if not ss.focus_mode:
            c0, c1, c2, _ = st.columns([1.1, 1, 1, 3])
            if c0.button(f"← {unit} anterioară" if ss.file_pages else "← Fragmentul anterior",
                         disabled=ss.idx == 0, help="Revino pe pagina de dinainte, cu deciziile tale de acolo"):
                go_to(ss.idx - 1)
                st.rerun()
            if c1.button(f"Sari peste ({unit.lower()})",
                         help="Treci la următorul fără să salvezi"):
                go_to(ss.idx + 1)
                st.rerun()
            if c2.button("Termină acum",
                         help="Oprește-te aici și descarcă ce ai adnotat"):
                if any(x["status"] != "pending" for x in ss.doc["suggestions"]):
                    finish_document()  # păstrează deciziile de pe pagina curentă
                go_to(n)
                st.rerun()
    else:
        if ss.doc is None:
            ui.breadcrumb(["Text liber", "Fragment nou"])
            st.markdown("<div class='sr-h'>Lipește un fragment științific</div>"
                        "<div class='sr-sub'>În engleză: un abstract, un paragraf din Metode sau Rezultate.</div>",
                        unsafe_allow_html=True)
            txt = st.text_area("Fragment", height=200, label_visibility="collapsed",
                               placeholder="Cisplatin-induced nephrotoxicity was observed in …")
            if st.button("Analizează", type="primary") and txt.strip():
                pid = "free-" + hashlib.sha1(txt.encode()).hexdigest()[:10]
                raw, used = txt.strip(), []
                fixed = raw
                if ss.auto_fix:
                    fixed, used = apply_rules(raw, ss.memory.text_fixes, ss.memory.join_hyphens)
                start_document(Document(pid, fixed, ""))
                ss.doc["original_title"], ss.doc["auto_fixed"] = raw, used
                st.rerun()
            return
        ui.breadcrumb(["Text liber", "Fragment lipit"])
        if not ss.focus_mode and st.button("Fragment nou"):
            ss.doc = None
            st.rerun()

    d = ss.doc
    if "focus" not in d:
        d["focus"] = next_pending(d)
    left, right = st.columns([7, 5], gap="large")
    with left:  # documentul: pagina PDF sau textul
        if ss.focus_mode:
            st.markdown(legend(), unsafe_allow_html=True)
        else:
            lc, rc = st.columns([4, 1], vertical_alignment="center")
            lc.markdown(legend(), unsafe_allow_html=True)
            rc.button("Mod focus", key="focus_on", width="stretch",
                      on_click=set_focus, args=(True,),
                      help="Doar articolul și propunerile, pe tot ecranul. Ieși cu Esc.")
        if ss.mode == "Fișier" and ss.file_pages:
            with st.container(height=900, key="docpane"):
                clickable_page(d)
            with st.expander("Textul extras din pagină: verifică și corectează"):
                st.caption("Așa a citit aplicația pagina. Dacă OCR-ul a greșit (ElA în loc de E1A, "
                           "1OS în loc de 10S, dif- fer), corectează în fila „Corectează”; "
                           "marcajele de pe pagină rămân la locul lor.")
                tab_view, tab_edit = st.tabs(["Text colorat", "Corectează"])
                with tab_view:
                    st.markdown(render_text(d), unsafe_allow_html=True)
                with tab_edit:
                    text_editor(d)
        else:
            with st.container(height=900, key="docpane"):
                st.markdown(render_text(d), unsafe_allow_html=True)
            if ss.mode != "Studiu":
                with st.expander("Corectează textul"):
                    text_editor(d)
    with right:  # adnotarea, lângă document
        annotation_panel(d)


def types_manager() -> None:
    """Utilizatorul poate crea tipuri noi de entități (de ex. genă, organism, proces)."""
    ss = st.session_state
    with st.expander("Tipuri de entități (adaugă un tip nou)"):
        chips = "".join(ui.chip(label(t), color(t)) for t in all_types())
        st.markdown(f"<div class='sr-legend'>{chips}</div>", unsafe_allow_html=True)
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


PAGE_ZOOM = 1.6


def clickable_page(d: dict) -> None:
    """Pagina PDF; un clic pe o casetă selectează propunerea în panoul din dreapta."""
    ss = st.session_state
    png = page_image(d)
    if streamlit_image_coordinates is None:
        st.info("Clicul pe casete nu funcționează: lipsește componenta streamlit-image-coordinates. "
                "Instaleaz-o cu `python -m pip install streamlit-image-coordinates` și repornește aplicația.")
        st.image(png, width="stretch")
        return
    from io import BytesIO
    from PIL import Image
    img = Image.open(BytesIO(png))
    key = f"pg_{int(d['t_start'] * 1000)}"
    click = streamlit_image_coordinates(img, width="stretch", key=key, cursor="pointer")
    if not click or click == ss.get("last_click"):
        return
    ss.last_click = click
    zoom = PAGE_ZOOM  # imaginea e pagina PDF mărită de PAGE_ZOOM ori
    px, py = click["x"] * img.width / click["width"] / zoom, click["y"] * img.height / click["height"] / zoom
    words = ss.file_pages[ss.idx]["words"]
    hits = []
    for sug in d["suggestions"]:
        for x0, y0, x1, y1 in (box for a, b, box in words if a < sug["end"] and sug["start"] < b):
            if x0 - 2 <= px <= x1 + 2 and y0 - 2 <= py <= y1 + 2:
                hits.append(sug)
                break
    if hits:
        # la suprapuneri, alege propunerea cea mai scurtă (cea mai precisă)
        select(min(hits, key=lambda x: x["end"] - x["start"])["id"])
        st.rerun()


def page_image(d: dict) -> bytes:
    """Pagina PDF cu propunerile desenate: contur = nedecis, fundal = confirmat, galben = curentă."""
    ss = st.session_state
    marks = [{"start": s["start"], "end": s["end"], "color": color(s["type"]),
              "filled": s["status"] != "pending", "focus": s["id"] == d.get("focus")}
             for s in d["suggestions"] if s["status"] != "rejected" or s["id"] == d.get("focus")]
    return render_page(ss.file_bytes, ss.file_pages[ss.idx], marks, zoom=PAGE_ZOOM)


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
    ss.page_cache = {}
    if not ss.pid:
        ss.pid = "local"
    return True


def sidebar_file_picker() -> None:
    """Butoanele din bara laterală: „Adaugă fișier” și „Alege din folder”."""
    ui.section_label("Articol de adnotat")
    tab_up, tab_folder = st.tabs(["Încarcă", "Din folder"])
    with tab_up:
        up = st.file_uploader("Trage fișierul aici sau apasă „Browse files”", type=SUPPORTED,
                              key="sidebar_upload", label_visibility="collapsed")
        if up is not None and st.button("Deschide fișierul", type="primary", key="open_upload", width="stretch"):
            if open_file(up.name, up.getvalue()):
                st.rerun()
    with tab_folder:
        ARTICLES_DIR.mkdir(exist_ok=True)
        files = sorted(f.name for f in ARTICLES_DIR.iterdir()
                       if f.is_file() and f.suffix.lower().lstrip(".") in SUPPORTED)
        if not files:
            st.caption(f"Folderul `articole` e gol. Pune PDF-uri sau fișiere Word în:\n\n`{ARTICLES_DIR}`")
        else:
            choice = st.selectbox(f"Folderul `articole` · {len(files)} fișiere", files, key="folder_choice")
            if st.button("Deschide fișierul", type="primary", key="open_folder", width="stretch"):
                if open_file(choice, (ARTICLES_DIR / choice).read_bytes()):
                    st.rerun()
    if st.session_state.file_name:
        st.caption(f"Deschis acum: **{st.session_state.file_name}**")


def page_upload() -> None:
    ui.breadcrumb(["Fișier", "Niciun articol deschis"])
    st.markdown("<div class='sr-h'>Deschide un articol științific</div>"
                "<div class='sr-sub'>Articolul se împarte în fragmente (la PDF: o pagină = un fragment), "
                "pe care le adnotezi pe rând. Textul rămâne pe calculatorul tău.</div>",
                unsafe_allow_html=True)
    left, right = st.columns([3, 2], gap="large")
    with left:
        up = st.file_uploader("Fișier", type=SUPPORTED, label_visibility="collapsed",
                              help="PDF cu text selectabil (nu scanat), Word, sau text simplu")
        o1, o2 = st.columns(2)
        size = o1.select_slider("Lungimea unui fragment (caractere)", [800, 1200, 1500, 2000, 3000],
                                value=1500, help="Se aplică la Word și text; la PDF fragmentul e pagina.")
        skip_refs = o2.checkbox("Ignoră bibliografia de la final", value=True)
        if up is not None and st.button("Încarcă și începe", type="primary"):
            if open_file(up.name, up.getvalue(), max_chars=size, skip_refs=skip_refs):
                st.rerun()
    with right:
        st.markdown(
            "<div class='sr-facts'><h4>Ce poți deschide</h4><ul>"
            "<li><b>PDF cu text selectabil.</b> Vezi pagina originală, cu propunerile desenate pe ea, "
            "și la final descarci un PDF adnotat.</li>"
            "<li><b>Word (.docx) sau text (.txt, .md).</b> Textul se împarte în fragmente.</li>"
            "<li>PDF-urile scanate sunt imagini, deci nu au text de extras.</li></ul>"
            "<p>Poți alege și un articol din folderul <span class='sr-mono'>articole/</span>, "
            "din bara din stânga.</p></div>", unsafe_allow_html=True)


def download_buttons() -> None:
    ss = st.session_state
    if not ss.file_results:
        st.info("Nu ai salvat niciun fragment.")
        return
    stem = Path(ss.file_name).stem
    c1, c2, c3 = st.columns(3)
    c1.download_button("Adnotări (JSON)", json.dumps(ss.file_results, ensure_ascii=False, indent=1),
                       file_name=f"{stem}_adnotari.json", mime="application/json", width="stretch")
    lines = ["fragment,pagina,start,end,text,tip,origine,incredere_ai"]
    for r in ss.file_results:
        page = "" if r.get("page") is None else r["page"] + 1
        for e in r["entities"]:
            txt = e["text"].replace('"', '""')
            score = "" if e.get("score") is None else f'{e["score"]:.2f}'
            lines.append(f'{r["fragment"]},{page},{e["start"]},{e["end"]},"{txt}",{e["type"]},'
                         f'{e.get("status", "")},{score}')
    c2.download_button("Adnotări (CSV)", "\n".join(lines), width="stretch",
                       file_name=f"{stem}_adnotari.csv", mime="text/csv")
    if ss.file_pages and ss.file_bytes:
        pdf = export_annotated_pdf(ss.file_bytes, ss.file_pages, ss.file_results,
                                   {t: color(t) for t in all_types()}, {t: label(t) for t in all_types()},
                                   ss.file_name)
        c3.download_button("PDF adnotat", pdf, file_name=f"{stem}_adnotat.pdf", mime="application/pdf",
                           type="primary", width="stretch")
        st.caption("PDF-ul începe cu o pagină de legendă. Culoarea arată tipul entității; "
                   "evidențiere = propusă de AI și acceptată, + subliniere = corectată de tine, "
                   "+ chenar = adăugată de tine. Propunerile respinse nu apar.")


def page_map() -> None:
    ss = st.session_state
    done = ss.completed
    if not done:
        st.info("Harta apare după ce termini primul fragment (butonul „Gata”).")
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
    st.markdown("<div class='sr-h'>Hartă semantică</div><div class='sr-sub'>Entitățile confirmate de tine, "
                "legate când apar în aceeași propoziție.</div>", unsafe_allow_html=True)
    min_w = st.slider("Arată doar legăturile care apar de cel puțin (ori)", 1, 5, 1)
    shown = {k: w for k, w in edges.items() if w >= min_w}
    used = {n for pair in shown for n in pair}
    dot = ["graph G {", 'rankdir=LR; bgcolor="transparent"; pad=0.3;',
           'node [style="filled", fontname="Helvetica", fontsize=11, fontcolor="#1B2430", penwidth=1.4];',
           'edge [color="#8A94A3", fontname="Helvetica", fontsize=9, fontcolor="#5B6675"];']
    for name, t in nodes.items():
        if used and name not in used:
            continue
        shape = {"Disease": "ellipse", "Chemical": "box"}.get(t, "hexagon")
        dot.append(f'"{name}" [fillcolor="{color(t)}26", color="{color(t)}", shape={shape}];')
    for (c, x), w in shown.items():
        dot.append(f'"{c}" -- "{x}" [penwidth={0.8 + 0.8 * w}, label="{w if w > 1 else ""}"];')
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
    st.markdown("<div class='sr-h'>Chestionar</div><div class='sr-sub'>Răspunde după ce ai terminat "
                "abstractele. Nu există răspunsuri corecte sau greșite.</div>", unsafe_allow_html=True)
    scale = ["1 (deloc de acord)", "2", "3", "4", "5", "6", "7 (total de acord)"]
    with st.form("q", border=False):
        with st.container(border=True):
            ui.section_label("1. Cât de solicitant a fost (NASA-TLX, de la 0 la 100)")
            c1, c2 = st.columns(2, gap="large")
            tlx = {name: (c1 if i % 2 == 0 else c2).slider(q, 0, 100, 50, step=5, key=f"tlx{i}")
                   for i, (name, q) in enumerate(TLX)}
        with st.container(border=True):
            ui.section_label("2. Încrederea în AI (de la 1 la 7)")
            trust = {q: st.select_slider(q, scale, value="4", key=f"tr{i}") for i, q in enumerate(QUESTIONS_TRUST)}
        with st.container(border=True):
            ui.section_label("3. Cât de util a fost (de la 1 la 7)")
            util = {q: st.select_slider(q, scale, value="4", key=f"ut{i}") for i, q in enumerate(QUESTIONS_UTILITY)}
        comment = st.text_area("Comentarii (opțional): ce te-a ajutat, ce te-a încurcat?")
        if st.form_submit_button("Trimite răspunsurile", type="primary"):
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
    main, side = st.columns([3, 2], gap="large")
    main.markdown(
        "<div class='sr-prose'><div class='sr-h'>Despre Second Reader</div>"
        "<p class='lead'>AI-ul citește un articol biomedical și marchează bolile, substanțele, genele, "
        "organismele, mutațiile și liniile celulare pe care le găsește, fiecare cu cât de sigur e. "
        "Tu decizi pentru fiecare: accepți, respingi, corectezi sau adaugi ce a ratat.</p>"
        "<p>Nimic nu se salvează fără decizia ta, iar orice acțiune se poate anula. Întrebarea "
        "proiectului: dacă vezi încrederea AI-ului, prinzi mai multe greșeli sau accepți mai ușor?</p>"
        "<h4>Cum învață din corecturile tale</h4><ol>"
        "<li><b>Imediat.</b> Un termen pe care l-ai confirmat e propus peste tot unde mai apare. "
        "Unul respins de mai multe ori nu mai e propus.</li>"
        "<li><b>La următoarea folosire.</b> Ce a învățat se salvează pentru ID-ul tău și e folosit din nou.</li>"
        "</ol><p>Poți crea și tipuri noi de entități, de exemplu „proces biologic”.</p>"
        "<h4>Limite</h4><p>Modelele au învățat din abstracte biomedicale în engleză. Pe texte în alte "
        "limbi, pe note clinice sau pe alte domenii greșesc mult mai des.</p></div>",
        unsafe_allow_html=True)
    side.markdown(
        "<div class='sr-facts'><h4>Modelele</h4><ul>"
        "<li><b>BC5CDR</b>: boli și substanțe. CRF antrenat pe 1.000 de abstracte adnotate de experți; "
        "F1 strict <span class='sr-mono'>0,83</span> pe test. Greșește destul de des ca fiecare "
        "propunere să merite verificată.</li>"
        "<li><b>BioRED</b>: și gene/proteine, organisme, mutații, linii celulare (600 de abstracte).</li>"
        "<li><b>Combinat</b>: ambele; BC5CDR decide la boli și substanțe, BioRED la restul.</li>"
        "<li><b>Silver</b>: un singur model, antrenat pe BioRED plus BC5CDR completat automat.</li></ul>"
        "<h4>Date și confidențialitate</h4><p>Modelele rulează pe calculatorul tău: textul nu pleacă "
        "nicăieri și nu costă nimic. Se înregistrează doar ID-ul de participant ales, acțiunile din "
        "interfață și timpul, fără nume.</p>"
        "<h4>Culorile</h4><p>Tipurile folosesc paleta Okabe–Ito, ușor de deosebit și de persoanele cu "
        "daltonism. Starea unei propuneri se vede și din formă: contur, fundal sau tăiat.</p></div>",
        unsafe_allow_html=True)


# ======================================================================= main

MODES = ["Fișier", "Studiu", "Text liber"]


def sidebar() -> None:
    ss = st.session_state
    ui.section_label("Sursa textului")
    mode = st.segmented_control("Sursa", MODES, default=ss.mode, label_visibility="collapsed",
                                width="stretch")
    if mode and mode != ss.mode:
        ss.mode, ss.idx, ss.doc = mode, 0, None
        st.rerun()

    ui.section_label("Model AI")
    if ss.mode != "Studiu":
        choice = st.selectbox("Model AI", list(MODELS), index=list(MODELS).index(ss.model_name),
                              format_func=MODELS.get, label_visibility="collapsed",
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
    else:
        st.caption(f"La studiu se folosește mereu {MODELS[DATASET]}.")
    st.markdown("<div class='sr-legend'>" + "".join(ui.chip(label(t), color(t))
                for t in MODEL_TYPES[active_model()]) + "</div>", unsafe_allow_html=True)

    if ss.mode != "Studiu":
        ss.auto_repeat = st.toggle(
            "Acceptă automat repetările", value=ss.auto_repeat,
            help="Când accepți un termen, celelalte apariții identice (același text și tip) se acceptă "
                 "singure, iar pe paginile următoare vin deja acceptate. Le poți respinge oricând. "
                 "În modul Studiu e oprit, ca fiecare decizie să fie a participantului.")
        ss.auto_fix = st.toggle(
            "Corectează automat textul", value=ss.auto_fix,
            help="Corecturile de text pe care le-ai făcut (de exemplu ElA → E1A) se aplică singure pe "
                 "paginile noi, înainte ca AI-ul să citească textul.")
    if ss.mode == "Fișier":
        sidebar_file_picker()
    elif ss.mode == "Studiu":
        ui.section_label("Participant")
        pid = st.text_input("ID participant", value="" if ss.pid == "local" else ss.pid,
                            placeholder="P01", label_visibility="collapsed",
                            help="Fără nume. ID par / impar decide ordinea condițiilor.")
        if pid.strip() != ss.pid and not (pid == "" and ss.pid == "local"):
            ss.pid = pid.strip()
            ss.idx, ss.doc, ss.completed = 0, None, []
        with st.expander("Setări studiu"):
            options = ["Automat (pe jumătăți)", "Afișată", "Ascunsă"]
            ss.conf_mode = st.radio(
                "Încrederea AI-ului", options, index=options.index(ss.conf_mode),
                format_func=lambda o: o.split(" (")[0],
                help="Automat: ID par → încrederea afișată în prima jumătate; ID impar → în a doua.")
            if st.button("Reîncepe studiul"):
                ss.idx, ss.doc, ss.completed = 0, None, []
                st.rerun()

    mem = ss.memory
    ui.section_label("Ce a învățat de la tine")
    blocked = sum(1 for n in mem.rejected.values() if n >= mem.block_after)
    n_ok, n_bad = len(mem.lexicon), blocked
    fixes = ss.memory.text_fixes
    if fixes or ss.memory.join_hyphens:
        with st.expander(f"Corecturi de text învățate ({len(fixes) + ss.memory.join_hyphens})"):
            if ss.memory.join_hyphens:
                st.caption("dif- fer → differ (cuvinte despărțite la capăt de rând)")
            for i, (wrong, right) in enumerate(fixes):
                c1, c2 = st.columns([4, 1], vertical_alignment="center")
                c1.caption(f"{wrong} → {right}")
                if c2.button("✕", key=f"delfix_{i}_{wrong}", help=f"Uită regula {wrong} → {right}"):
                    ss.memory.text_fixes = [f for f in fixes if f[0] != wrong]
                    ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
                    st.rerun()
            if st.button("Uită toate corecturile de text"):
                ss.memory.text_fixes, ss.memory.join_hyphens = [], False
                ss.memory.save(STUDY_DIR / f"feedback_{ss.pid}.json")
                st.rerun()
    st.caption(f"{n_ok} {'termen confirmat, propus' if n_ok == 1 else 'termeni confirmați, propuși'} de acum "
               f"automat. {n_bad} {'termen respins, care nu mai e propus' if n_bad == 1 else 'termeni respinși, care nu mai sunt propuși'}.")


def set_focus(on: bool) -> None:
    st.session_state.focus_mode = on


def focus_bar() -> None:
    """Bara subțire din modul focus: numele uneltei și ieșirea."""
    left, right = st.columns([7, 1], vertical_alignment="center")
    left.markdown("<div class='sr-focusbar'><b>Second Reader</b><span>Mod focus. Apasă Esc ca să ieși.</span>"
                  "</div>", unsafe_allow_html=True)
    right.button("Ieși din focus", key="focus_off", width="stretch",
                 on_click=set_focus, args=(False,))


def check_versions() -> None:
    """Oprește aplicația cu un mesaj clar dacă un modul din second_reader e dintr-o versiune veche
    (se întâmplă când un fișier nou nu a ajuns în folderul second_reader)."""
    import second_reader.feedback as fb
    import second_reader.files as fl
    stale = []
    if not hasattr(FeedbackMemory, "add_text_fix"):
        stale.append(fb.__file__)
    if not hasattr(fl, "ORIGIN"):
        stale.append(fl.__file__)
    if stale:
        st.error("Aceste fișiere sunt dintr-o versiune veche a proiectului. Înlocuiește-le cu cele din "
                 "second_reader_toate_modificarile.zip, apoi repornește aplicația:\n\n"
                 + "\n".join(f"- `{f}`" for f in stale))
        st.stop()


def main() -> None:
    check_versions()
    init_state()
    with st.container(key="sr_hidden"):  # stil + script, fără spațiu în pagină
        ui.inject()
        ui.fullscreen_hook()
    ss = st.session_state
    if not all(hasattr(ss.memory, a) for a in ("text_fixes", "join_hyphens", "known_type")):
        # memorie creată de o versiune mai veche a codului: o reîncarcă de pe disc, cu formatul nou
        ss.memory = FeedbackMemory.load(STUDY_DIR / f"feedback_{ss.pid or 'local'}.json")
        ss.memory_pid = ss.pid or None
    if ss.pid and ss.memory_pid != ss.pid:
        ss.memory = FeedbackMemory.load(STUDY_DIR / f"feedback_{ss.pid}.json")
        ss.memory_pid = ss.pid
    with st.sidebar:
        sidebar()

    if ss.mode == "Studiu" and ss.pid in ("", "local"):
        ui.appbar([("Rulează local, fără API", "")])
        st.info("Introdu un ID de participant în bara din stânga ca să începi studiul.")
        page_about()
        return
    if not ss.pid:
        ss.pid = "local"
    if ss.memory_pid != ss.pid:
        ss.memory = FeedbackMemory.load(STUDY_DIR / f"feedback_{ss.pid}.json")
        ss.memory_pid = ss.pid

    # focusul rămâne activ de la o pagină la alta; se închide doar dacă nu mai e nimic de adnotat
    has_text = not ((ss.mode == "Text liber" and ss.doc is None) or (ss.mode == "Fișier" and not ss.file_chunks))
    if ss.focus_mode and has_text:
        with st.container(key="sr_hidden_focus"):
            ui.inject_focus()
        focus_bar()
        page_annotate()
        return
    ss.focus_mode = False

    shown_model = MODELS[active_model()].split(" (")[0].split(":")[0]
    state = [("Model", shown_model)]
    if ss.pid and ss.pid != "local":
        state.append(("Participant", ss.pid))
    if ss.doc is not None:
        state.append(("Încrederea AI", "afișată" if ss.doc["show_conf"] else "ascunsă"))
    state.append(("Rulează local, fără API", ""))
    ui.appbar(state)

    tab1, tab2, tab3, tab4 = st.tabs(["Adnotare", "Hartă semantică",
                                      "Chestionar", "Despre"])
    with tab1:
        page_annotate()
    with tab2:
        page_map()
    with tab3:
        page_questionnaire()
    with tab4:
        page_about()


main()