"""Second Reader – interfața de adnotare.

Pornire:
    streamlit run app.py

AI-ul propune entități (boli, substanțe chimice); omul le acceptă, le respinge,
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
from second_reader.text import sentences, tokenize  # noqa: E402

DATASET = "bc5cdr"
STUDY_DIR = ROOT / "results" / "study"
N_STUDY_DOCS = 8
LOW_CONFIDENCE = 0.8
TYPES = ["Disease", "Chemical"]
TYPE_LABEL = {"Disease": "boală", "Chemical": "substanță"}
COLORS = {"Disease": "#E24B4A", "Chemical": "#378ADD"}
BG = {"Disease": "rgba(226,75,74,0.18)", "Chemical": "rgba(55,138,221,0.18)"}

st.set_page_config(page_title="Second Reader", page_icon="🖊️", layout="wide")


# ======================================================================= resurse

@st.cache_resource(show_spinner="Se încarcă modelul…")
def load_model():
    path = ROOT / "models" / f"crf_{DATASET}.pkl"
    if not path.exists():
        from second_reader.models.crf import CRFModel
        train = data.load(DATASET, "train") + data.load(DATASET, "devel")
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
    ss.setdefault("mode", "Studiu")
    ss.setdefault("conf_mode", "Automat (pe jumătăți)")
    ss.setdefault("idx", 0)
    ss.setdefault("doc", None)
    ss.setdefault("completed", [])
    ss.setdefault("memory", FeedbackMemory())
    ss.setdefault("memory_pid", None)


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
    preds = load_model().predict(doc)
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
        d["suggestions"].sort(key=lambda s: s["start"])
        entry.update(changes)
    else:
        s = next(x for x in d["suggestions"] if x["id"] == sid)
        entry["before"] = {k: s[k] for k in ("text", "type", "status")}
        s.update(changes)
        entry["after"] = {k: s[k] for k in ("text", "type", "status")}
    d["log"].append(entry)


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
    if ss.mode == "Text liber":
        record["text"] = doc.text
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
        color, bg = COLORS[s["type"]], BG[s["type"]]
        frag = html.escape(text[s["start"]:s["end"]])
        if s["status"] == "rejected":
            style = "text-decoration:line-through;color:#888;"
        elif s["status"] == "pending":
            low = d["show_conf"] and s["score"] is not None and s["score"] < LOW_CONFIDENCE
            border = "dashed" if low else "solid"
            style = f"border:2px {border} {color};border-radius:4px;padding:0 2px;"
        else:
            style = f"background:{bg};border-bottom:3px solid {color};border-radius:4px;padding:0 2px;"
        badge = ""
        if d["show_conf"] and s["score"] is not None and s["status"] == "pending":
            badge = f"<sup style='font-size:0.7em;color:{color}'>{s['score']:.2f}</sup>"
        out.append(f"<span style='{style}' title='{s['type']}'>{frag}</span>{badge}")
        pos = s["end"]
    out.append(html.escape(text[pos:]))
    return f"<div style='font-size:1.08rem;line-height:2.0'>{''.join(out)}</div>"


def legend() -> str:
    items = [f"<span style='border-bottom:3px solid {COLORS[t]};padding:0 4px'>{TYPE_LABEL[t]}</span>"
             for t in TYPES]
    extra = " · contur = propunere nedecisă · fundal = confirmată · tăiat = respinsă"
    if st.session_state.doc and st.session_state.doc["show_conf"]:
        extra += f" · contur punctat = încredere sub {LOW_CONFIDENCE:.0%}"
    return f"<div style='font-size:0.85rem;color:#666'>{' · '.join(items)}{extra}</div>"


def suggestion_row(s: dict, show_conf: bool) -> None:
    status_icon = {"pending": "⬜", "accepted": "✅", "rejected": "❌", "edited": "✏️", "added": "➕"}
    c1, c2, c3, c4 = st.columns([4, 0.8, 0.8, 1.8])
    meta = TYPE_LABEL[s["type"]]
    if show_conf and s["score"] is not None:
        meta += f" · încredere {s['score']:.2f}"
    if s["source"] == "învățat":
        meta += " · învățat din corecturile tale"
    if s["source"] == "om":
        meta += " · adăugat de tine"
    c1.markdown(f"{status_icon[s['status']]} **{html.escape(s['text'])}**  \n"
                f"<span style='color:#888;font-size:0.85em'>{meta}</span>", unsafe_allow_html=True)
    if c2.button("✓", key=f"acc{s['id']}", help="Accept", disabled=s["status"] == "accepted"):
        act("accept", s["id"], status="accepted")
        st.rerun()
    if c3.button("✗", key=f"rej{s['id']}", help="Resping", disabled=s["status"] == "rejected"):
        act("reject", s["id"], status="rejected")
        st.rerun()
    with c4.popover("Editează"):
        new_text = st.text_input("Textul corect", value=s["text"], key=f"et{s['id']}")
        new_type = st.selectbox("Tip", TYPES, index=TYPES.index(s["type"]),
                                format_func=TYPE_LABEL.get, key=f"ty{s['id']}")
        if st.button("Salvează", key=f"sv{s['id']}"):
            span = locate(current_document().text, new_text, s["start"])
            if span is None:
                st.error("Textul nu apare în abstract. Copiază-l exact din text.")
            else:
                text = current_document().text
                act("edit", s["id"], start=span[0], end=span[1], text=text[span[0]:span[1]],
                    type=new_type, status="edited")
                st.rerun()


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
    else:
        if ss.doc is None:
            txt = st.text_area("Lipește un fragment științific (în engleză)", height=180)
            if st.button("Analizează", type="primary") and txt.strip():
                pid = "free-" + hashlib.sha1(txt.encode()).hexdigest()[:10]
                start_document(Document(pid, txt.strip(), ""))
                st.rerun()
            return

    d = ss.doc
    st.markdown(legend(), unsafe_allow_html=True)
    st.markdown(render_text(d), unsafe_allow_html=True)
    st.divider()

    pending = sum(s["status"] == "pending" for s in d["suggestions"])
    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"Propunerile AI-ului ({pending} nedecise)")
        b1, b2, b3 = st.columns(3)
        if b1.button("Acceptă toate nedecisele", disabled=pending == 0):
            for s in d["suggestions"]:
                if s["status"] == "pending":
                    act("accept_all", s["id"], status="accepted")
            st.rerun()
        if b2.button("↶ Anulează", disabled=not d["history"]):
            undo()
            st.rerun()
        if b3.button("Gata ✔", type="primary", disabled=pending > 0,
                     help="Disponibil după ce ai decis toate propunerile"):
            finish_document()
            st.rerun()
        for s in d["suggestions"]:
            suggestion_row(s, d["show_conf"])

    with right:
        st.subheader("Adaugă ce a ratat AI-ul")
        with st.form("add", clear_on_submit=True):
            new_text = st.text_input("Text (copiat exact din abstract)")
            new_type = st.selectbox("Tip", TYPES, format_func=TYPE_LABEL.get)
            if st.form_submit_button("Adaugă"):
                text = current_document().text
                taken = [(s["start"], s["end"]) for s in d["suggestions"] if s["status"] != "rejected"]
                low, n = text.lower(), new_text.lower().strip()
                # prima apariție care nu e deja marcată
                p = low.find(n) if n else -1
                while p != -1 and any(p < b and a < p + len(n) for a, b in taken):
                    p = low.find(n, p + 1)
                if p == -1:
                    st.error("Textul nu apare în abstract sau e deja marcat.")
                else:
                    act("add", start=p, end=p + len(n), text=text[p:p + len(n)], type=new_type)
                    st.rerun()
        mem = ss.memory
        blocked = sum(1 for n in mem.rejected.values() if n >= mem.block_after)
        st.caption(f"Ce a învățat sistemul de la tine: {len(mem.lexicon)} termeni confirmați, "
                   f"{blocked} termeni pe care nu îi mai propune.")
        if d["show_conf"]:
            st.info("Numerele de lângă propuneri arată cât de sigur e AI-ul. "
                    "Propunerile cu contur punctat sunt cele mai nesigure.")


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
            chems = {e.text.lower() for e in inside if e.type == "Chemical"}
            dis = {e.text.lower() for e in inside if e.type == "Disease"}
            for c in chems:
                for x in dis:
                    edges[(c, x)] += 1
    min_w = st.slider("Arată doar legăturile care apar de cel puțin", 1, 5, 1)
    shown = {k: w for k, w in edges.items() if w >= min_w}
    used = {n for pair in shown for n in pair}
    dot = ["graph G {", 'rankdir=LR; node [style=filled, fontname="Helvetica", fontsize=11];']
    for name, t in nodes.items():
        if used and name not in used:
            continue
        fill = "#F7C1C1" if t == "Disease" else "#B5D4F4"
        shape = "ellipse" if t == "Disease" else "box"
        dot.append(f'"{name}" [fillcolor="{fill}", shape={shape}];')
    for (c, x), w in shown.items():
        dot.append(f'"{c}" -- "{x}" [penwidth={1 + w}, label="{w if w > 1 else ""}"];')
    dot.append("}")
    st.caption("Substanțele (dreptunghiuri) sunt legate de bolile (ovale) care apar în aceeași "
               "propoziție, în abstractele confirmate de tine. Grosimea liniei = de câte ori.")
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
    st.markdown(f"""
**Ce face instrumentul.** AI-ul citește un abstract științific și propune bolile și
substanțele chimice din el. Tu decizi: accepți (✓), respingi (✗), corectezi
(Editează) sau adaugi ce lipsește. Nimic nu se salvează fără decizia ta, iar orice
acțiune se poate anula (↶).

**Ce model folosește.** Un model CRF antrenat pe corpusul public BC5CDR (1.000 de
abstracte adnotate de experți). Rulează local: nu trimite textul nicăieri și nu
are cost per utilizare. Pe setul de test găsește corect cam 8 din 10 entități
(F1 strict 0,83), deci **greșește**: verifică propunerile.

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
        pid = st.text_input("ID participant (fără nume, de ex. P01)", value=ss.pid)
        if pid != ss.pid:
            ss.pid = pid.strip()
            ss.idx, ss.doc, ss.completed = 0, None, []
        mode = st.radio("Mod", ["Studiu", "Text liber"], index=0 if ss.mode == "Studiu" else 1)
        if mode != ss.mode:
            ss.mode, ss.idx, ss.doc = mode, 0, None
        with st.expander("Setări experiment (doar pentru cercetători)"):
            ss.conf_mode = st.radio("Încrederea AI-ului", ["Automat (pe jumătăți)", "Afișată", "Ascunsă"],
                                    index=["Automat (pe jumătăți)", "Afișată", "Ascunsă"].index(ss.conf_mode))
            st.caption("Automat: ID par → încrederea afișată în prima jumătate; ID impar → în a doua.")
            if st.button("Reîncepe de la primul abstract"):
                ss.idx, ss.doc, ss.completed = 0, None, []
                st.rerun()

    if not ss.pid:
        st.info("Introdu un ID de participant în bara din stânga ca să începi.")
        page_about()
        return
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
