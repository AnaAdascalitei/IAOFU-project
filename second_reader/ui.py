"""Aspectul aplicației: stilul (din style.css) și bucățile de HTML refolosite în interfață.

Direcția vizuală: o unealtă de laborator, nu o pagină de prezentare.
- documentul arată ca o pagină de articol (font serif, ca în reviste);
- culorile vin din slogan: creionul (grafit) propune, pixul (cerneală albastră) confirmă;
- tipurile de entități folosesc paleta Okabe–Ito, ușor de deosebit și de persoanele cu daltonism;
- numerele (încredere, contoare) sunt în font monospace, ca să se citească exact;
- o singură scară de spațiere (4, 8, 16, 24, 32, 48 px), fără iconițe decorative.
Nu se încarcă fonturi sau resurse de pe internet: aplicația rămâne complet locală.
"""
from __future__ import annotations

import html
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

CSS = "<style>" + (Path(__file__).with_name("style.css")).read_text(encoding="utf-8") + "</style>"


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape(str(x))


def appbar(state: list[tuple[str, str]]) -> None:
    """Antetul: numele, sloganul și starea curentă, scrisă ca text simplu."""
    parts = " · ".join(f"{esc(k)} <b>{esc(v)}</b>" if v else esc(k) for k, v in state)
    st.markdown("<div class='sr-top'><div><div class='sr-name'>Second Reader</div>"
                "<div class='sr-slogan'>AI-ul scrie cu creionul, omul confirmă cu pixul.</div></div>"
                f"<div class='sr-state'>{parts}</div></div>", unsafe_allow_html=True)


def breadcrumb(parts: list[str], done: int | None = None, total: int | None = None) -> None:
    """Navigarea pe niveluri: sursă / document / fragment, plus progresul."""
    items = "".join(f"<li>{esc(p)}</li>" for p in parts)
    num, bar = "", ""
    if total:
        num = f"<span class='num'>{done}/{total} · {done / total:.0%}</span>"
        bar = f"<div class='sr-bar'><span style='width:{100 * done / total:.1f}%'></span></div>"
    st.markdown(f"<nav class='sr-crumbs' aria-label='Navigare'><ol>{items}</ol>{num}</nav>{bar}",
                unsafe_allow_html=True)


def section_label(text: str) -> None:
    st.markdown(f"<div class='sr-label'>{esc(text)}</div>", unsafe_allow_html=True)


def chip(text: str, col: str) -> str:
    return f"<span class='sr-chip' style='--c:{col}'>{esc(text)}</span>"


def tally(counts: dict[str, int]) -> str:
    """Contoarele ca propoziție: 12 nedecise · 3 acceptate · 1 respinsă · 0 adăugate."""
    words = {"pending": ("nedecisă", "nedecise"), "ok": ("acceptată", "acceptate"),
             "bad": ("respinsă", "respinse"), "add": ("adăugată", "adăugate")}
    parts = [f"<span class='{k}'><b>{counts.get(k, 0)}</b> {w[0] if counts.get(k, 0) == 1 else w[1]}</span>"
             for k, w in words.items()]
    return "<div class='sr-tally'>" + " · ".join(parts) + "</div>"


def confidence(score: float, low: float) -> str:
    cls = "sr-conf low" if score < low else "sr-conf"
    return (f"<span class='{cls}' title='încrederea modelului'><span class='track'>"
            f"<span class='fill' style='width:{score * 100:.0f}%'></span></span>{score:.2f}</span>")


# ----------------------------------------------------------------------------- modul focus
FOCUS_CSS = """
<style>
/* Mod focus: doar articolul și propunerile, pe toată fereastra. Fără caracterul „mai mare” aici. */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"],
header[data-testid="stHeader"]{display:none!important;}
[data-testid="stMainBlockContainer"], .block-container{padding:var(--s3) var(--s4) 0!important;max-width:none!important;}
[data-testid="stAppViewContainer"]{background:#EEF1F5;}
.st-key-docpane{height:calc(100vh - 150px)!important;}
.st-key-cardlist{height:calc(100vh - 300px)!important;}
.sr-doc{font-size:19px;max-width:50rem;}
.sr-focusbar{display:flex;align-items:baseline;gap:var(--s3);font-size:14px;color:var(--muted);}
.sr-focusbar b{font-family:var(--serif);font-size:20px;color:var(--ink);}
</style>
"""

# Scriptul rulează în pagina aplicației (prin iframe-ul componentei) și leagă butoanele
# Streamlit de ecranul complet al browserului:
#  - clic pe „Mod focus”  -> ecran complet (clicul real al omului permite asta);
#  - clic pe „Ieși din focus” -> iese din ecranul complet;
#  - Esc (sau ieșirea din ecranul complet) -> apasă „Ieși din focus”.
# Se instalează o singură dată pe pagină.
FULLSCREEN_JS = """
<script>
(function () {
  const w = window.parent, d = w.document;
  if (w.__srFocusHook) return;
  w.__srFocusHook = true;
  const exitBtn = () => d.querySelector('.st-key-focus_off button');
  d.addEventListener('click', (e) => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.closest('.st-key-focus_on') && !d.fullscreenElement && d.documentElement.requestFullscreen) {
      d.documentElement.requestFullscreen().catch(() => {});
    }
    if (t.closest('.st-key-focus_off') && d.fullscreenElement) {
      d.exitFullscreen().catch(() => {});
    }
  }, true);
  d.addEventListener('fullscreenchange', () => {
    if (!d.fullscreenElement && exitBtn()) exitBtn().click();
  });
  d.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !d.fullscreenElement && exitBtn()) exitBtn().click();
  });
})();
</script>
"""


def inject_focus() -> None:
    st.markdown(FOCUS_CSS, unsafe_allow_html=True)


def fullscreen_hook() -> None:
    """Componentă invizibilă (înălțime 0) care instalează scriptul de mai sus."""
    components.html(FULLSCREEN_JS, height=0)
