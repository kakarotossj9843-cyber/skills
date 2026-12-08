from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from precio_peru.core.models import Base, Freshness, Product, Source, Store, classify_freshness
from precio_peru.services.ingest import RawPrice, ingest
from precio_peru.services import compare

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def test_freshness_tiempo_real_solo_si_fuente_realtime_y_reciente():
    assert classify_freshness(NOW - timedelta(minutes=5), now=NOW, realtime_source=True) is Freshness.TIEMPO_REAL
    assert classify_freshness(NOW - timedelta(minutes=5), now=NOW, realtime_source=False) is Freshness.RECIENTE
    assert classify_freshness(NOW - timedelta(hours=3), now=NOW, realtime_source=True) is Freshness.RECIENTE


def test_freshness_historico_con_fecha():
    assert classify_freshness(NOW - timedelta(days=10), now=NOW) is Freshness.HISTORICO


@pytest.fixture()
def db():
    eng = create_engine("sqlite://", future=True)
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        yield s


def _setup(db, allowed=True, reviewed=True):
    store = Store(name="Tienda X", kind="supermercado")
    src = Source(name="fuente-x", adapter="x", base_url="https://x.example", allowed=allowed, terms_reviewed=reviewed, realtime=False)
    prod = Product(name="Manzana", normalized="manzana", category="frutas", dimension="masa")
    db.add_all([store, src, prod]); db.flush()
    src.store_id = store.id
    db.commit()
    return src, prod


def _raw(**kw):
    base = dict(product_name="Manzana Delicia", price=5.0, quantity=1, unit="kg",
                observed_at=NOW - timedelta(hours=1), source_url="https://x.example/manzana", external_id="m1")
    base.update(kw)
    return RawPrice(**base)


def test_no_se_guarda_sin_fuente_permitida(db):
    src, prod = _setup(db, allowed=False)
    with pytest.raises(PermissionError):
        ingest(db, src, prod, [_raw()])


def test_rechaza_datos_sin_enlace_o_con_precio_cero(db):
    src, prod = _setup(db)
    stats = ingest(db, src, prod, [_raw(source_url=""), _raw(price=0, external_id="m2"), _raw(external_id="m3")])
    assert stats["guardados"] == 1 and stats["rechazados"] == 2


def test_no_duplica(db):
    src, prod = _setup(db)
    ingest(db, src, prod, [_raw()])
    stats = ingest(db, src, prod, [_raw()])
    assert stats["duplicados"] == 1


def test_comparador_ordena_por_precio_normalizado(db):
    src, prod = _setup(db)
    other_store = Store(name="Tienda Y", kind="supermercado"); db.add(other_store); db.flush()
    src2 = Source(name="fuente-y", adapter="y", base_url="https://y.example", allowed=True, terms_reviewed=True, store_id=other_store.id)
    db.add(src2); db.commit()
    ingest(db, src, prod, [_raw(price=5.0, quantity=1, unit="kg", external_id="a")])
    ingest(db, src2, prod, [_raw(price=3.0, quantity=500, unit="g", external_id="b", source_url="https://y.example/m")])
    offers = compare.best_offers(db, prod, now=NOW)
    assert [o.store for o in offers] == ["Tienda X", "Tienda Y"]  # 5/kg y 6/kg
    s = compare.summary(offers)
    assert s["mas_barato"]["store"] == "Tienda X" and s["diferencia"] == pytest.approx(1.0)
