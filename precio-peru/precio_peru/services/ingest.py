"""Entrada de precios: la única puerta por la que entra un precio a la base de datos.

Cada adaptador devuelve RawPrice. Aquí se valida, se normaliza y se guarda.
Un dato que no cumple las reglas se rechaza (y se cuenta), nunca se corrige a ojo.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.models import Product, PriceObservation, Source, classify_freshness
from ..core.units import NotComparable, canonical_unit, price_per_base_unit


@dataclass(frozen=True)
class RawPrice:
    """Lo que un adaptador ha leído de la fuente. Sin normalizar."""
    product_name: str        # nombre tal como aparece en la fuente
    price: float
    quantity: float
    unit: str
    observed_at: datetime    # cuándo lo publicó / lo consultó la fuente
    source_url: str          # enlace directo al producto o página de origen
    external_id: str | None = None
    available: bool | None = None
    coverage: str = "nacional"


class RejectedPrice(ValueError):
    pass


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def validate(raw: RawPrice) -> None:
    if not raw.product_name.strip():
        raise RejectedPrice("sin nombre de producto")
    if not raw.source_url.startswith(("https://", "http://")):
        raise RejectedPrice("sin enlace a la fuente")
    if raw.price <= 0 or raw.quantity <= 0:
        raise RejectedPrice("precio o cantidad no válidos")
    if _as_utc(raw.observed_at) > datetime.now(timezone.utc):
        raise RejectedPrice("fecha de observación en el futuro")


def ingest(session: Session, source: Source, product: Product, raw_items: list[RawPrice]) -> dict:
    """Guarda observaciones de una fuente activa. Devuelve un resumen del trabajo."""
    if not source.allowed or not source.terms_reviewed:
        raise PermissionError(f"la fuente '{source.name}' no está permitida o sus términos no están revisados")
    stats = {"guardados": 0, "duplicados": 0, "rechazados": 0, "motivos": []}
    now = datetime.now(timezone.utc)
    for raw in raw_items:
        try:
            validate(raw)
            unit = canonical_unit(raw.unit)
            per_base, dim, label = (None, None, None)
            try:
                per_base, dim, label = price_per_base_unit(raw.price, raw.quantity, unit)
            except NotComparable:
                pass  # presentación sin contenido neto: se guarda, pero no se compara
        except (RejectedPrice, NotComparable, ValueError) as e:
            stats["rechazados"] += 1
            stats["motivos"].append(str(e))
            continue
        observed = _as_utc(raw.observed_at)
        exists = session.scalar(
            select(PriceObservation.id).where(
                PriceObservation.source_id == source.id,
                PriceObservation.external_id == raw.external_id,
                PriceObservation.observed_at == observed,
            )
        ) if raw.external_id else None
        if exists:
            stats["duplicados"] += 1
            continue
        session.add(PriceObservation(
            product_id=product.id,
            store_id=source.store_id,
            source_id=source.id,
            external_id=raw.external_id,
            product_label=raw.product_name.strip(),
            price=raw.price,
            currency="PEN",
            quantity=raw.quantity,
            unit=unit,
            price_per_base=per_base,
            base_label=label,
            coverage=raw.coverage,
            available=raw.available,
            observed_at=observed,
            collected_at=now,
            source_url=raw.source_url,
        ))
        stats["guardados"] += 1
    source.last_success_at = now if stats["guardados"] or stats["duplicados"] else source.last_success_at
    session.commit()
    return stats


def freshness_of(obs: PriceObservation, now: datetime | None = None):
    return classify_freshness(_as_utc(obs.observed_at), now=now, realtime_source=obs.source.realtime)
