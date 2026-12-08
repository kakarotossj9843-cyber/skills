"""API REST de PRECIO PERÚ.   uvicorn precio_peru.api.main:app --port 8010"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from sqlalchemy import select

from ..core.models import PriceObservation, Procedure, Product, Source
from ..db import get_session, init_db, seed_catalog, normalize
from ..services import compare, search

app = FastAPI(title="PRECIO PERÚ", version="0.1.0")


@app.on_event("startup")
def _startup() -> None:
    init_db()
    with get_session() as s:
        seed_catalog(s)


def _offer_json(o: compare.Offer) -> dict:
    return {
        "establecimiento": o.store,
        "producto_en_fuente": o.product_label,
        "precio": o.price,
        "moneda": "PEN",
        "cantidad": o.quantity,
        "unidad": o.unit,
        "precio_por_unidad_base": None if o.price_per_base is None else round(o.price_per_base, 2),
        "base": o.base_label,
        "cobertura": o.coverage,
        "disponible": o.available,
        "observado_en": o.observed_at.isoformat(),
        "estado": o.freshness.value,
        "fuente": o.source_name,
        "enlace": o.source_url,
    }


@app.get("/api/salud")
def salud():
    with get_session() as s:
        obs = s.scalar(select(PriceObservation.id).limit(1))
        return {
            "ok": True,
            "precios_guardados": s.query(PriceObservation).count() if obs else 0,
            "fuentes_activas": s.query(Source).filter(Source.allowed.is_(True)).count(),
            "hora": datetime.now(timezone.utc).isoformat(),
        }


@app.get("/api/buscar")
def buscar(q: str):
    try:
        p = search.parse(q)
    except ValueError as e:
        raise HTTPException(400, str(e))
    with get_session() as s:
        product = s.scalar(select(Product).where(Product.normalized == normalize(p.product)))
        if p.kind == "tramite":
            tramites = s.scalars(select(Procedure).where(Procedure.name.ilike(f"%{p.product}%"))).all()
            return {"interpretacion": p.__dict__, "tramites": [_tramite(t) for t in tramites]}
        if not product:
            return {"interpretacion": p.__dict__, "resultados": [],
                    "mensaje": "Todavía no hay precios verificados para este producto. "
                               "Aparecerán cuando una fuente revisada los publique."}
        offers = compare.best_offers(s, product)
        return {"interpretacion": p.__dict__, "producto": product.name,
                "resumen": compare.summary(offers), "resultados": [_offer_json(o) for o in offers]}


def _tramite(t: Procedure) -> dict:
    return {
        "nombre": t.name,
        "entidad": t.entity,
        "requisitos": t.requirements,
        "costo": t.fee_amount,
        "nota_costo": t.fee_note,
        "enlace_oficial": t.official_url,
        "verificado_en": t.verified_at.isoformat() if t.verified_at else None,
        "estado": t.status,
    }


@app.get("/api/tramites")
def tramites():
    with get_session() as s:
        return [_tramite(t) for t in s.scalars(select(Procedure).order_by(Procedure.name))]


@app.get("/api/fuentes")
def fuentes():
    with get_session() as s:
        return [
            {"nombre": f.name, "adaptador": f.adapter, "activa": f.allowed, "terminos_revisados": f.terms_reviewed,
             "ultima_correcta": f.last_success_at.isoformat() if f.last_success_at else None,
             "ultimo_error": f.last_error}
            for f in s.scalars(select(Source).order_by(Source.name))
        ]
