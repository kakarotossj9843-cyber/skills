import pytest

from precio_peru.core.units import NotComparable, comparable, price_per_base_unit


def test_ejemplo_del_encargo_medio_kilo_sale_mas_caro():
    # 1 kg a S/ 5.00 vs 500 g a S/ 3.00  ->  5.00/kg vs 6.00/kg
    a, _, label = price_per_base_unit(5.00, 1, "kg")
    b, _, _ = price_per_base_unit(3.00, 500, "g")
    assert label == "kg"
    assert a == pytest.approx(5.00)
    assert b == pytest.approx(6.00)


def test_libra_y_tonelada():
    assert price_per_base_unit(4.53592, 1, "lb")[0] == pytest.approx(10.0)
    assert price_per_base_unit(1000, 1, "t")[0] == pytest.approx(1.0)


def test_docena_a_unidad():
    per_und, dim, label = price_per_base_unit(10.0, 1, "docena")
    assert label == "und"
    assert per_und == pytest.approx(10 / 12)


def test_litros_y_mililitros():
    assert price_per_base_unit(6.0, 2, "litros")[0] == pytest.approx(3.0)
    assert price_per_base_unit(1.5, 500, "ml")[0] == pytest.approx(3.0)


def test_presentacion_sin_contenido_no_es_comparable():
    with pytest.raises(NotComparable):
        price_per_base_unit(5.0, 1, "bolsa")


def test_no_se_comparan_masa_con_volumen():
    assert not comparable("kg", "litro")
    assert comparable("kg", "gramo")


@pytest.mark.parametrize("price,amount", [(0, 1), (-1, 1), (1, 0)])
def test_valores_no_validos(price, amount):
    with pytest.raises(ValueError):
        price_per_base_unit(price, amount, "kg")


def test_unidad_desconocida():
    with pytest.raises(NotComparable):
        price_per_base_unit(1, 1, "furlong-raro")
