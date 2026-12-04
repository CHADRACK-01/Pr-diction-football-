"""Masquage déterministe des identifiants usuels dans du texte libre."""

from __future__ import annotations

import re
from collections.abc import Iterable

_REDACTIONS = (
    (re.compile(r"(?i)(user(?:_id)?\s*[:=]\s*|user\s+)\d{4,}"), r"\1[ID_MASQUÉ]"),
    (re.compile(r"(?i)(admin(?:_id)?\s*[:=]\s*)\d{4,}"), r"\1[ID_MASQUÉ]"),
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_MASQUÉ]"),
    (re.compile(r"(?<!\w)@[A-Za-z0-9_]{4,}"), "[IDENTIFIANT_MASQUÉ]"),
    (re.compile(r"(?<!\w)(?:\+243[ -]?(?:0?[1-9]\d{8,9})|0\d{8,10})(?!\w)"), "[NUMÉRO_MASQUÉ]"),
)


def masquer_texte(texte: str, identifiants: Iterable[str | int] = ()) -> str:
    """Masque les motifs courants et les identifiants exacts fournis (min. 4 chars)."""
    if not isinstance(texte, str):
        return ""
    resultat = texte
    for motif, remplacement in _REDACTIONS:
        resultat = motif.sub(remplacement, resultat)
    for identifiant in identifiants:
        valeur = str(identifiant).strip()
        if 4 <= len(valeur) <= 256:
            resultat = resultat.replace(valeur, "[IDENTIFIANT_MASQUÉ]")
    return resultat
