"""Comparador: la última observación de cada establecimiento para un producto, ordenada por precio normalizado."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..core.models import PriceObservation, Product, Freshness
from .ingest import freshness_of


@dataclass
class Offer:
    store: str
    product_label: str
    price: float
    quantity: float
    unit: str
    price_per_base: float | None
    base_label: str | None
    coverage: str
    available: bool | None
    observed_at: datetime
    source_url: str
    source_name: str
    freshness: Freshness


def best_offers(session: Session, product: Product, coverage: str | None = None,
                store: str | None = None, now: datetime | None = None) -> list[Offer]:
    q = (
        select(PriceObservation)
        .options(joinedload(PriceObservation.store), joinedload(PriceObservation.source))
        .where(PriceObservation.product_id == product.id)
        .order_by(PriceObservation.observed_at.desc())
    )
    if coverage:
        q = q.where(PriceObservation.coverage == coverage)
    if store:
        q = q.join(PriceObservation.store).where(PriceObservation.store.has(name=store))
    latest: dict[tuple[int, str], PriceObservation] = {}
    for obs in session.scalars(q):
        latest.setdefault((obs.store_id, obs.coverage), obs)  # la más reciente por tienda y zona
    offers = [
        Offer(
            store=o.store.name, product_label=o.product_label, price=o.price, quantity=o.quantity, unit=o.unit,
            price_per_base=o.price_per_base, base_label=o.base_label, coverage=o.coverage, available=o.available,
            observed_at=o.observed_at, source_url=o.source_url, source_name=o.source.name,
            freshness=freshness_of(o, now=now),
        )
        for o in latest.values()
    ]
    # Comparables primero (por precio por unidad base); los no comparables al final, sin ordenar por precio
    offers.sort(key=lambda x: (x.price_per_base is None, x.price_per_base or 0, x.price))
    return offers


def summary(offers: list[Offer]) -> dict:
    comparables = [o for o in offers if o.price_per_base is not None]
    if not comparables:
        return {"mas_barato": None, "mas_caro": None, "diferencia": None, "nota": "sin precios comparables todavía"}
    lo, hi = comparables[0], comparables[-1]
    return {
        "mas_barato": {"store": lo.store, "por_unidad": round(lo.price_per_base, 2), "base": lo.base_label},
        "mas_caro": {"store": hi.store, "por_unidad": round(hi.price_per_base, 2), "base": hi.base_label},
        "diferencia": round(hi.price_per_base - lo.price_per_base, 2),
        "nota": None,
    }
