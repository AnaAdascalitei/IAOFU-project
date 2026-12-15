"""Corectarea textului extras din PDF (erori de OCR, cuvinte despărțite la capăt de rând).

Când omul schimbă textul, pozițiile propunerilor și ale cuvintelor de pe pagina PDF se mută.
`offset_map` aliniază textul vechi cu cel nou (difflib) și spune, pentru fiecare poziție din
textul vechi, unde a ajuns în textul nou; cu ea se mută propunerile și cutiile cuvintelor,
ca marcajele să rămână pe locul lor în pagină.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher


def offset_map(old: str, new: str) -> list[int]:
    """m[i] = poziția din `new` a caracterului i din `old` (m[len(old)] = len(new)).

    Caracterele păstrate se mapează exact; cele înlocuite se întind proporțional peste
    textul care le-a luat locul; cele șterse ajung la locul ștergerii.
    """
    m = [0] * (len(old) + 1)
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        for k in range(i2 - i1):
            if tag == "equal":
                m[i1 + k] = j1 + k
            elif tag == "replace":
                m[i1 + k] = j1 + (k * (j2 - j1)) // (i2 - i1)
            else:  # delete
                m[i1 + k] = j1
        m[i2] = j2
    m[len(old)] = len(new)
    return m


def move_span(m: list[int], start: int, end: int) -> tuple[int, int]:
    """Noua poziție a unui interval [start, end) după corectare."""
    a = m[start]
    b = m[end - 1] + 1 if end > start else a
    return a, max(a, b)


def replace_text(text: str, find: str, repl: str, whole_word: bool = True) -> tuple[str, int]:
    """Înlocuiește toate aparițiile, ca cuvânt întreg și ținând cont de literele mari și mici
    (erorile de OCR sunt exacte: „IS” → „11S” nu trebuie să atingă cuvântul „is”)."""
    if not find:
        return text, 0
    pat = re.escape(find)
    if whole_word:
        pat = r"(?<!\w)" + pat + r"(?!\w)"
    return re.subn(pat, lambda _: repl, text)


def join_hyphenated(text: str) -> tuple[str, int]:
    """Lipește cuvintele despărțite la capăt de rând: „dif- fer” → „differ”, „transcrip- tional” →
    „transcriptional”. Cratima urmată de spațiu, între două litere mici, e semnul despărțirii."""
    return re.subn(r"(?<=[a-z])- (?=[a-z])", "", text)


_EDGE = "()[]{}.,;:!?\"'„”“"


def derive_rules(old: str, new: str) -> list[tuple[str, str]]:
    """Din editarea liberă a omului, cuvintele schimbate unul câte unul („1OS” → „10S”).

    Se păstrează doar schimbările dintr-un cuvânt în alt cuvânt (fără spații), fără semnele
    de punctuație din jur; restul editării (fraze rescrise, cuvinte adăugate) nu devine regulă.
    """
    a, b = old.split(), new.split()
    rules = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "replace" or i2 - i1 != j2 - j1:
            continue
        for x, y in zip(a[i1:i2], b[j1:j2]):
            x, y = x.strip(_EDGE), y.strip(_EDGE)
            if x and y and x != y and "-" not in x[-1:] and (x, y) not in rules:
                rules.append((x, y))
    return rules


def apply_rules(text: str, rules: list, join: bool) -> tuple[str, list[tuple[str, str, int]]]:
    """Aplică regulile învățate; întoarce textul nou și ce s-a schimbat (regulă, de câte ori)."""
    used = []
    if join:
        text, n = join_hyphenated(text)
        if n:
            used.append(("dif- fer", "differ", n))
    for find, repl in rules:
        text, n = replace_text(text, find, repl)
        if n:
            used.append((find, repl, n))
    return text, used
