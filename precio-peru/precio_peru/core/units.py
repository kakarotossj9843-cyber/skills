"""Normalización de unidades de medida.

Todo se convierte a una base por dimensión:
  masa -> gramos, volumen -> mililitros, cantidad -> unidades, longitud -> metros.

Las presentaciones que no tienen cantidad neta (bolsa, caja, paquete...) NO se
convierten solas: hace falta indicar su contenido. Si no se indica, el precio
no es comparable y se devuelve como tal, en vez de inventar una equivalencia.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Dimension(str, Enum):
    MASA = "masa"
    VOLUMEN = "volumen"
    CANTIDAD = "cantidad"
    LONGITUD = "longitud"


class NotComparable(ValueError):
    """La unidad no se puede llevar a una base común sin más datos."""


# unidad canónica -> (dimensión, factor a la base de la dimensión)
_UNITS: dict[str, tuple[Dimension, float]] = {
    "g": (Dimension.MASA, 1.0),
    "kg": (Dimension.MASA, 1000.0),
    "lb": (Dimension.MASA, 453.592),
    "t": (Dimension.MASA, 1_000_000.0),
    "ml": (Dimension.VOLUMEN, 1.0),
    "l": (Dimension.VOLUMEN, 1000.0),
    "und": (Dimension.CANTIDAD, 1.0),
    "docena": (Dimension.CANTIDAD, 12.0),
    "m": (Dimension.LONGITUD, 1.0),
}

# Alias escritos por personas -> unidad canónica
_ALIASES: dict[str, str] = {
    "gramo": "g", "gramos": "g", "gr": "g", "grs": "g",
    "kilo": "kg", "kilos": "kg", "kilogramo": "kg", "kilogramos": "kg",
    "libra": "lb", "libras": "lb", "lbs": "lb",
    "tonelada": "t", "toneladas": "t", "ton": "t",
    "mililitro": "ml", "mililitros": "ml", "mls": "ml", "cc": "ml",
    "litro": "l", "litros": "l", "lt": "l", "lts": "l",
    "unidad": "und", "unidades": "und", "un": "und", "u": "und", "pieza": "und", "piezas": "und",
    "docena": "docena", "docenas": "docena", "doc": "docena",
    "metro": "m", "metros": "m", "mt": "m",
}

# Presentaciones: sólo son comparables si se indica su contenido neto.
PRESENTACIONES = {"paquete", "bolsa", "caja", "bandeja", "botella", "lata", "sobre", "frasco", "otros"}


def canonical_unit(unit: str) -> str:
    u = unit.strip().lower().rstrip(".")
    u = _ALIASES.get(u, u)
    if u not in _UNITS and u not in PRESENTACIONES:
        raise NotComparable(f"unidad desconocida: {unit!r}")
    return u


@dataclass(frozen=True)
class Quantity:
    amount: float
    unit: str  # canónica

    def to_base(self) -> tuple[float, Dimension]:
        """Cantidad expresada en la base de su dimensión (g, ml, und, m)."""
        if self.unit in PRESENTACIONES:
            raise NotComparable(f"'{self.unit}' no tiene cantidad neta: indica su contenido")
        dim, factor = _UNITS[self.unit]
        return self.amount * factor, dim


def price_per_base_unit(price: float, amount: float, unit: str) -> tuple[float, Dimension, str]:
    """Precio por unidad base comparable.

    Devuelve (precio, dimensión, etiqueta). Ejemplos:
      S/ 3.00 por 500 g  -> 6.00 por kg  (etiqueta "kg")
      S/ 5.00 por 1 kg   -> 5.00 por kg
      S/ 10.00 por 1 docena -> 0.833 por unidad
    """
    if price <= 0:
        raise ValueError("el precio debe ser mayor que cero")
    if amount <= 0:
        raise ValueError("la cantidad debe ser mayor que cero")
    base_amount, dim = Quantity(amount, canonical_unit(unit)).to_base()
    per_base = price / base_amount  # precio por gramo / ml / unidad / metro
    label = {Dimension.MASA: "kg", Dimension.VOLUMEN: "L", Dimension.CANTIDAD: "und", Dimension.LONGITUD: "m"}[dim]
    factor = {Dimension.MASA: 1000.0, Dimension.VOLUMEN: 1000.0, Dimension.CANTIDAD: 1.0, Dimension.LONGITUD: 1.0}[dim]
    return per_base * factor, dim, label


def comparable(unit_a: str, unit_b: str) -> bool:
    """¿Se pueden comparar dos precios? (misma dimensión y ninguna es presentación)."""
    try:
        da = Quantity(1, canonical_unit(unit_a)).to_base()[1]
        db = Quantity(1, canonical_unit(unit_b)).to_base()[1]
    except NotComparable:
        return False
    return da == db
