"""Base de datos y datos iniciales.

Los datos iniciales son sólo el catálogo (establecimientos, fuentes pendientes, trámites pendientes).
NO se siembra ningún precio: los precios sólo entran por adaptadores verificados.
"""
from __future__ import annotations

import os
import unicodedata

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from .core.models import Base, Procedure, Source, Store

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///precio_peru.db")
engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def normalize(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn").lower().strip()


def init_db() -> None:
    Base.metadata.create_all(engine)


STORES = [
    # nombre, tipo, web (sólo como referencia; no se consulta hasta tener una fuente revisada)
    ("Plaza Vea", "supermercado", "https://www.plazavea.com.pe"),
    ("Metro", "supermercado", "https://www.metro.pe"),
    ("Wong", "supermercado", "https://www.wong.pe"),
    ("Tottus", "supermercado", "https://www.tottus.com.pe"),
    ("Makro", "mayorista", "https://www.makro.pe"),
    ("Mass", "supermercado", "https://www.mass.pe"),
    ("Vivanda", "supermercado", "https://www.vivanda.com.pe"),
]


def seed_catalog(session: Session) -> None:
    for name, kind, website in STORES:
        if not session.scalar(select(Store.id).where(Store.name == name)):
            session.add(Store(name=name, kind=kind, website=website))
    # Fuentes: todas empiezan DESACTIVADAS hasta que sus términos estén revisados por una persona
    if not session.scalar(select(Source.id).where(Source.name == "SISAP (MIDAGRI) — mercados mayoristas")):
        session.add(Source(name="SISAP (MIDAGRI) — mercados mayoristas", adapter="sisap", base_url="https://sisap.midagri.gob.pe",
                           realtime=False, allowed=False, terms_reviewed=False, terms_url=None))
    # Trámites: sin precio ni enlace oficial hasta verificarlos en la fuente oficial
    for name, entity in [
        ("Certificado de nacimiento (copia certificada)", "RENIEC"),
        ("DNI (primera vez / duplicado)", "RENIEC"),
        ("Pasaporte", "Ministerio de Relaciones Exteriores / Migraciones"),
        ("Antecedentes policiales", "Policía Nacional del Perú"),
        ("Antecedentes penales", "Poder Judicial / Registro Nacional de Condenas"),
        ("Certificado de matrimonio", "RENIEC"),
        ("Certificado de defunción", "RENIEC"),
        ("Licencia de conducir (emisión o duplicado)", "MTC"),
    ]:
        if not session.scalar(select(Procedure.id).where(Procedure.name == name)):
            session.add(Procedure(name=name, entity=entity))
    session.commit()


def get_session() -> Session:
    return SessionLocal()
