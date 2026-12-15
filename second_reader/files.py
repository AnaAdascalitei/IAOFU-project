"""Citirea fișierelor încărcate de utilizator și împărțirea lor în fragmente.

Formate acceptate: .txt, .md, .pdf (cu text selectabil, nu scanat), .docx.
La Word și text, textul e împărțit în fragmente de ~1.500 de caractere.
La PDF (cu pymupdf), fiecare pagină e un fragment și păstrăm poziția fiecărui
cuvânt, ca să desenăm adnotările pe pagină și să exportăm un PDF adnotat.
"""
from __future__ import annotations

import io
import re

SUPPORTED = ["txt", "md", "pdf", "docx"]


def extract_text(name: str, content: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower()
    if ext in ("txt", "md"):
        for enc in ("utf-8", "utf-8-sig", "cp1250", "latin-1"):
            try:
                return content.decode(enc)
            except UnicodeDecodeError:
                continue
    if ext == "pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("Pentru PDF instalați pachetul: pip install pypdf") from exc
        reader = PdfReader(io.BytesIO(content))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    if ext == "docx":
        try:
            import docx
        except ImportError as exc:
            raise RuntimeError("Pentru Word instalați pachetul: pip install python-docx") from exc
        document = docx.Document(io.BytesIO(content))
        return "\n\n".join(p.text for p in document.paragraphs)
    raise ValueError(f"Format neacceptat: .{ext}. Acceptate: {', '.join(SUPPORTED)}")


def clean_text(text: str) -> str:
    """Repară ruperile de rând tipice din PDF-uri și normalizează spațiile."""
    text = text.replace("\r", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)          # cuvinte despărțite în silabe
    text = re.sub(r"\n{2,}", "\n\n", text)                  # paragrafe
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)            # rânduri din același paragraf
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return text.strip()


def drop_references(text: str) -> str:
    """Elimină bibliografia de la final (titlurile de articole ar umple adnotarea)."""
    m = list(re.finditer(r"\n\s*(References|REFERENCES|Bibliography|BIBLIOGRAPHY)\s*\n", text))
    return text[: m[-1].start()] if m else text


def chunk_text(text: str, max_chars: int = 1500) -> list[str]:
    """Împarte textul în fragmente de cel mult `max_chars`, fără a tăia propoziții."""
    chunks: list[str] = []
    current = ""
    for para in [p.strip() for p in text.split("\n\n") if p.strip()]:
        pieces = [para] if len(para) <= max_chars else re.split(r"(?<=[.!?])\s+(?=[A-Z])", para)
        for piece in pieces:
            if current and len(current) + len(piece) + 1 > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = f"{current} {piece}".strip() if current else piece
    if current:
        chunks.append(current)
    return [c for c in chunks if len(c) > 40]  # sare peste titluri izolate, numere de pagină


def load_file(name: str, content: bytes, max_chars: int = 1500, skip_references: bool = True) -> list[str]:
    text = extract_text(name, content).replace("\r", "")
    if skip_references:
        text = drop_references(text)  # înainte de curățare, cât titlul e încă pe rând separat
    return chunk_text(clean_text(text), max_chars)


# ====================================================================== PDF pe pagini

_REF_TITLES = {"references", "bibliography", "literature cited", "referințe", "bibliografie"}


def has_pymupdf() -> bool:
    try:
        import pymupdf  # noqa: F401
        return True
    except ImportError:
        return False


def load_pdf_pages(content: bytes, skip_references: bool = True) -> list[dict]:
    """Un fragment = o pagină. Pentru fiecare cuvânt păstrăm (start, end, dreptunghi)."""
    import pymupdf

    pages = []
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        stop = False
        for pno, page in enumerate(pdf):
            words = page.get_text("words")  # x0, y0, x1, y1, cuvânt, bloc, rând, nr
            if skip_references:
                blocks: dict[int, list[str]] = {}
                for w in words:
                    blocks.setdefault(w[5], []).append(w[4])
                ref_block = next((b for b, ws in blocks.items()
                                  if " ".join(ws).strip(" :.").lower() in _REF_TITLES), None)
                if ref_block is not None:
                    words = [w for w in words if w[5] < ref_block]
                    stop = True
            parts, spans, pos, prev_block = [], [], 0, None
            for x0, y0, x1, y1, word, block, _line, _n in words:
                if parts:
                    sep = "\n\n" if block != prev_block else " "
                    parts.append(sep)
                    pos += len(sep)
                parts.append(word)
                spans.append([pos, pos + len(word), [x0, y0, x1, y1]])
                pos += len(word)
                prev_block = block
            text = "".join(parts)
            if len(text.strip()) > 40:
                pages.append({"page": pno, "text": text, "words": spans})
            if stop:
                break
    return pages


def _rects_for(span_start: int, span_end: int, words: list) -> list[list[float]]:
    return [bbox for s, e, bbox in words if s < span_end and span_start < e]


def _rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def render_page(content: bytes, page_info: dict, marks: list[dict], zoom: float = 1.6) -> bytes:
    """Imaginea paginii cu adnotările desenate peste.

    marks: [{"start", "end", "color", "filled", "focus"}]. Neconfirmatele au doar contur,
    cele confirmate sunt colorate pe fundal, iar cea curentă are chenar galben.
    """
    import pymupdf

    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        page = pdf[page_info["page"]]
        for m in marks:
            rgb = _rgb(m["color"])
            for x0, y0, x1, y1 in _rects_for(m["start"], m["end"], page_info["words"]):
                rect = pymupdf.Rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1)
                if m["filled"]:
                    page.draw_rect(rect, color=rgb, fill=rgb, width=0.8, fill_opacity=0.28)
                else:
                    page.draw_rect(rect, color=rgb, width=1.2)
                if m.get("focus"):  # propunerea la care lucrează omul acum: chenar galben gros
                    halo = pymupdf.Rect(x0 - 4, y0 - 4, x1 + 4, y1 + 4)
                    page.draw_rect(halo, color=_rgb("#1B2A41"), fill=_rgb("#FFF1A8"),
                                   width=2.5, fill_opacity=0.35)
        return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    
# Cum se vede fiecare origine în PDF-ul exportat (culoarea arată tipul entității).
ORIGIN = {
    "accepted": ("propusă de AI, acceptată de tine", "evidențiere"),
    "edited": ("propusă de AI, corectată de tine", "evidențiere + subliniere"),
    "added": ("adăugată de tine (AI-ul a ratat-o)", "evidențiere + chenar"),
}


SHORT = {"accepted": "acceptată", "edited": "corectată de tine", "added": "adăugată de tine"}


def _legend_pdf(file_name: str, rows: list[dict], colors: dict, labels: dict):
    """Pagina (sau paginile) de la începutul PDF-ului: legenda, totalurile și lista adnotărilor."""
    import pymupdf
    from collections import Counter
    from html import escape

    by_type = Counter(r["type"] for r in rows)
    by_origin = Counter(r["status"] for r in rows)
    swatch = "<span style='background-color:{c};color:{c}'>__</span>"
    types_html = "".join(
        f"<tr><td>{swatch.format(c=colors.get(t, '#888888'))}</td><td><b>{escape(labels.get(t, t))}</b></td>"
        f"<td>{n}</td></tr>" for t, n in by_type.most_common())
    origin_html = "".join(
        f"<tr><td><b>{escape(how)}</b></td><td>{escape(what)}</td><td>{by_origin.get(k, 0)}</td></tr>"
        for k, (what, how) in ORIGIN.items())
    list_html = "".join(
        f"<tr><td>{r['page']}</td><td>{swatch.format(c=colors.get(r['type'], '#888888'))} "
        f"{escape(labels.get(r['type'], r['type']))}</td><td>{escape(r['text'])}</td>"
        f"<td>{SHORT[r['status']]}</td></tr>"
        for r in sorted(rows, key=lambda r: (r["page"], r["type"], r["text"].lower())))
    html = f"""
    <h1>Adnotări: {escape(file_name)}</h1>
    <p>Exportat din Second Reader. Fiecare entitate confirmată e marcată pe pagina ei; culoarea
    arată tipul, iar forma marcajului arată de unde vine. La click pe un marcaj apare o notă cu
    tipul, originea și încrederea AI-ului. Propunerile respinse nu apar.</p>
    <h2>Tipuri ({len(rows)} entități)</h2>
    <table>{types_html}</table>
    <h2>Origine</h2>
    <table><tr><th>Marcaj</th><th>Înseamnă</th><th>Nr.</th></tr>{origin_html}</table>
    <h2>Toate adnotările</h2>
    <table><tr><th>Pag.</th><th>Tip</th><th>Text</th><th>Origine</th></tr>{list_html}</table>
    """
    css = """
    * {font-family: sans-serif; font-size: 10pt; color: #1B2430;}
    h1 {font-size: 16pt; color: #1F3A5F; margin-bottom: 6pt;}
    h2 {font-size: 12pt; color: #1F3A5F; margin-top: 14pt; margin-bottom: 4pt;}
    p {line-height: 1.4;}
    td, th {padding: 2pt 8pt 2pt 0; text-align: left; vertical-align: top;}
    th {font-weight: bold; color: #4F5968;}
    """
    story = pymupdf.Story(html=html, user_css=css)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    box = pymupdf.paper_rect("a4")
    more = 1
    while more:
        dev = writer.begin_page(box)
        more, _ = story.place(box + (48, 48, -48, -48))
        story.draw(dev)
        writer.end_page()
    writer.close()
    return pymupdf.open("pdf", buf.getvalue())


def export_annotated_pdf(content: bytes, pages: list[dict], results: list[dict], colors: dict,
                         labels: dict | None = None, file_name: str = "") -> bytes:
    """PDF-ul original cu adnotările confirmate desenate ca adnotări PDF reale.

    - culoarea = tipul entității (aceleași culori ca în aplicație);
    - evidențiere = propunere AI acceptată; + subliniere = corectată de om;
      + chenar = adăugată de om (ratată de AI);
    - la click pe un marcaj apare o notă: tipul, originea și încrederea AI-ului;
    - la început se adaugă o pagină cu legenda, totalurile și lista tuturor adnotărilor.
    Se deschide în orice cititor de PDF (Acrobat, Edge, Chrome, Zotero).
    """
    import pymupdf

    labels = labels or {}
    by_page = {p["page"]: p for p in pages}
    rows = []
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        for r in results:
            info = by_page.get(r.get("page"))
            if info is None:
                continue
            page = pdf[info["page"]]
            for e in r["entities"]:
                rects = [pymupdf.Rect(*b) for b in _rects_for(e["start"], e["end"], info["words"])]
                if not rects:
                    continue
                status = e.get("status", "accepted")
                status = status if status in ORIGIN else "accepted"
                col = _rgb(colors.get(e["type"], "#888780"))
                note = f"{labels.get(e['type'], e['type'])}: {e['text']}\n{ORIGIN[status][0]}"
                if e.get("score") is not None:
                    note += f"\nîncrederea AI-ului: {e['score']:.2f}"
                annot = page.add_highlight_annot(rects)
                annot.set_colors(stroke=col)
                annot.set_opacity(0.55)
                annot.set_info(title="Second Reader", content=note)
                annot.update()
                if status == "edited":
                    u = page.add_underline_annot(rects)
                    u.set_colors(stroke=col)
                    u.update()
                elif status == "added":
                    frame = rects[0]
                    for rc in rects[1:]:
                        frame |= rc
                    box = page.add_rect_annot(frame + (-1.5, -1.5, 1.5, 1.5))
                    box.set_colors(stroke=col)
                    box.set_border(width=1.4)
                    box.set_info(title="Second Reader", content=note)
                    box.update()
                rows.append({"page": info["page"] + 1, "type": e["type"], "text": e["text"], "status": status})
        if rows:
            with _legend_pdf(file_name, rows, colors, labels) as legend:
                pdf.insert_pdf(legend, start_at=0)
        return pdf.tobytes()