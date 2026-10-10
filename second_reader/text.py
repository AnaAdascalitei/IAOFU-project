"""Tokenizare simplă cu poziții și conversia entități <-> etichete BIO."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .data import Entity

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")


@dataclass(frozen=True)
class Token:
    text: str
    start: int
    end: int


def tokenize(text: str) -> list[Token]:
    """Împarte textul în cuvinte și semne de punctuație, păstrând pozițiile."""
    return [Token(m.group(), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]


def sentences(tokens: list[Token]) -> list[list[Token]]:
    """Împarte tokenii în propoziții: un punct urmat de o literă mare încheie propoziția."""
    out: list[list[Token]] = []
    current: list[Token] = []
    for i, tok in enumerate(tokens):
        current.append(tok)
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if tok.text in {".", "?", "!"} and (nxt is None or nxt.text[:1].isupper()):
            out.append(current)
            current = []
    if current:
        out.append(current)
    return out


def bio_tags(tokens: list[Token], entities: list[Entity]) -> list[str]:
    """Etichete BIO: un token aparține unei entități dacă e complet în interiorul ei."""
    tags = ["O"] * len(tokens)
    for ent in entities:
        inside = [i for i, t in enumerate(tokens) if t.start >= ent.start and t.end <= ent.end]
        for n, i in enumerate(inside):
            tags[i] = ("B-" if n == 0 else "I-") + ent.type
    return tags


def spans_from_bio(
    tokens: list[Token], tags: list[str], text: str, scores: list[float] | None = None
) -> list[Entity]:
    """Transformă etichetele BIO înapoi în entități (cu încredere medie, dacă există)."""
    entities: list[Entity] = []
    start_i, ent_type = None, None

    def close(end_i: int) -> None:
        if start_i is None:
            return
        s, e = tokens[start_i].start, tokens[end_i].end
        score = None
        if scores is not None:
            part = scores[start_i : end_i + 1]
            score = round(sum(part) / len(part), 3)
        entities.append(Entity(s, e, text[s:e], ent_type, score=score))

    for i, tag in enumerate(tags):
        if tag.startswith("B-") or (tag.startswith("I-") and tag[2:] != ent_type):
            close(i - 1)
            start_i, ent_type = i, tag[2:]
        elif tag == "O":
            close(i - 1)
            start_i, ent_type = None, None
    close(len(tags) - 1)
    return entities
