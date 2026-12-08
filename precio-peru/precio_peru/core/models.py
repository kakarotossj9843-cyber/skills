"""Modelo de datos.

Regla central: un precio sólo se puede guardar si tiene fuente, URL, fecha de
observación y cantidad/unidad. No existe forma de guardar un precio "a secas".
"""
from __future__ import annotations

import enum
from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    CheckConstraint, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Boolean,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Freshness(str, enum.Enum):
    TIEMPO_REAL = "tiempo_real"          # la fuente se consultó en los últimos minutos
    RECIENTE = "reciente"                # observado en las últimas 48 h
    HISTORICO = "historico"              # más antiguo: se muestra con su fecha
    NO_DISPONIBLE = "no_disponible"      # sin precio verificable


REALTIME_WINDOW = timedelta(minutes=30)
RECENT_WINDOW = timedelta(hours=48)


def classify_freshness(observed_at: datetime, now: datetime | None = None, realtime_source: bool = False) -> Freshness:
    """Clasifica un precio. Nunca llama 'tiempo real' a algo no verificado en la ventana."""
    now = now or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=timezone.utc)
    age = now - observed_at
    if age < timedelta(0):
        raise ValueError("la fecha de observación está en el futuro")
    if realtime_source and age <= REALTIME_WINDOW:
        return Freshness.TIEMPO_REAL
    if age <= RECENT_WINDOW:
        return Freshness.RECIENTE
    return Freshness.HISTORICO


class Store(Base):
    """Establecimiento: supermercado, mercado mayorista, entidad pública..."""
    __tablename__ = "stores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(40))  # supermercado | mayorista | minorista | oficial
    website: Mapped[str | None] = mapped_column(String(300))


class Source(Base):
    """Fuente de datos. Una fuente sólo se usa si está marcada como permitida y revisada."""
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id"))
    adapter: Mapped[str] = mapped_column(String(80))         # nombre del adaptador de código
    base_url: Mapped[str] = mapped_column(String(300))
    realtime: Mapped[bool] = mapped_column(Boolean, default=False)
    terms_reviewed: Mapped[bool] = mapped_column(Boolean, default=False)  # términos de uso revisados por una persona
    terms_url: Mapped[str | None] = mapped_column(String(300))
    allowed: Mapped[bool] = mapped_column(Boolean, default=False)         # activa sólo si está permitida
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    normalized: Mapped[str] = mapped_column(String(200), unique=True)  # minúsculas, sin tildes
    category: Mapped[str] = mapped_column(String(80))
    dimension: Mapped[str] = mapped_column(String(20))  # masa | volumen | cantidad | longitud


class PriceObservation(Base):
    __tablename__ = "price_observations"
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_price_positive"),
        CheckConstraint("quantity > 0", name="ck_quantity_positive"),
        UniqueConstraint("source_id", "external_id", "observed_at", name="uq_observation_once"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    external_id: Mapped[str | None] = mapped_column(String(200))
    product_label: Mapped[str] = mapped_column(String(300))  # nombre tal como aparece en la fuente
    price: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="PEN")
    quantity: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))
    price_per_base: Mapped[float | None] = mapped_column(Float)     # precio por kg / L / und / m
    base_label: Mapped[str | None] = mapped_column(String(10))
    coverage: Mapped[str] = mapped_column(String(160))              # ciudad, región o "nacional"
    available: Mapped[bool | None] = mapped_column(Boolean)         # None = la fuente no lo indica
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source_url: Mapped[str] = mapped_column(String(500))            # enlace directo a la fuente

    store: Mapped[Store] = relationship()
    source: Mapped[Source] = relationship()
    product: Mapped[Product] = relationship()


class Procedure(Base):
    """Trámite oficial. El precio sólo se muestra si se ha verificado en la fuente oficial."""
    __tablename__ = "procedures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    entity: Mapped[str | None] = mapped_column(String(160))         # entidad responsable
    requirements: Mapped[str | None] = mapped_column(Text)
    fee_amount: Mapped[float | None] = mapped_column(Float)         # None = no verificado
    fee_note: Mapped[str | None] = mapped_column(Text)
    official_url: Mapped[str | None] = mapped_column(String(500))   # None = no verificado todavía
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def status(self) -> str:
        return "verificado" if self.verified_at and self.official_url else "pendiente de verificar"
