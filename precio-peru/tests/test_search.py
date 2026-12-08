from precio_peru.services.search import parse


def test_cantidad_y_producto():
    p = parse("5 kilos de papa")
    assert (p.quantity, p.unit, p.product, p.kind) == (5.0, "kg", "papa", "producto")


def test_huevos_por_unidad():
    p = parse("30 huevos")
    assert p.product == "huevos" and p.quantity == 30 and p.unit is None


def test_decimal_con_coma():
    p = parse("1,5 litros de leche")
    assert p.quantity == 1.5 and p.unit == "l"


def test_tramite_reconocido():
    p = parse("Certificado de nacimiento")
    assert p.kind == "tramite"


def test_presentacion_avisa():
    p = parse("2 bolsas de arroz")
    assert p.unit == "bolsa" and p.note
