"""Interpreta una búsqueda escrita: «5 kilos de papa», «30 huevos», «1 litro de aceite»...

Devuelve producto, cantidad, unidad y si parece un trámite. Es deliberadamente sencillo:
si no entiende algo, lo dice en vez de adivinar.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..core.units import PRESENTACIONES, NotComparable, canonical_unit

_NUM = r"(?P<qty>\d+(?:[.,]\d+)?)"
_UNIT = r"(?P<unit>kilos?|kilogramos?|kg|gramos?|gr|g|libras?|lb|litros?|lt|l|mililitros?|ml|docenas?|docena|unidades?|und|paquetes?|bolsas?|cajas?|bandejas?|botellas?|latas?)"
_PATTERN = re.compile(rf"^\s*(?:{_NUM}\s*(?:{_UNIT})?\s*(?:de\s+)?)?(?P<name>.+?)\s*$", re.IGNORECASE)
TRAMITE_WORDS = {
    "certificado", "acta", "dni", "pasaporte", "antecedentes", "licencia", "partida", "constancia",
    "duplicado", "reniec", "sunarp", "sunat", "municipal", "registro", "copia", "tramite", "trámite",
}


def _resolve_unit(raw: str) -> str | None:
    """Plural o singular, con alias. Devuelve la unidad canónica o None."""
    low = raw.lower()
    candidates = [low, low[:-1] if low.endswith("s") else low, low[:-2] if low.endswith("es") else low]
    for c in candidates:
        try:
            return canonical_unit(c)
        except NotComparable:
            continue
    return None


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


@dataclass(frozen=True)
class Parsed:
    text: str
    product: str
    quantity: float | None
    unit: str | None         # canónica si se reconoce
    kind: str                # "producto" | "tramite"
    note: str | None = None


def parse(text: str) -> Parsed:
    raw = text.strip()
    if not raw:
        raise ValueError("escribe qué quieres buscar")
    m = _PATTERN.match(raw)
    qty = float(m.group("qty").replace(",", ".")) if m and m.group("qty") else None
    unit_raw = m.group("unit") if m and m.group("unit") else None
    name = (m.group("name") if m else raw).strip()
    unit, note = None, None
    if unit_raw:
        unit = _resolve_unit(unit_raw)
        if unit is None:
            note = f"no entiendo la unidad «{unit_raw}»"
    if unit in PRESENTACIONES:
        note = note or "esta presentación no tiene cantidad neta: indica su contenido para compararla"
    words = set(_fold(name).split())
    kind = "tramite" if words & TRAMITE_WORDS else "producto"
    return Parsed(text=raw, product=name, quantity=qty, unit=unit, kind=kind, note=note)
