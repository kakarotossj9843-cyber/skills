import unittest

import _entorno  # noqa: F401
from equipo import reglas


class ReglasTests(unittest.TestCase):
    def test_landing_completa(self):
        p = reglas.planificar("Crea una landing para mi curso de IA: investiga la competencia, escribe los textos y diséñala")
        self.assertTrue(p["investigar"] and p["escribir"] and p["disenar"])
        self.assertEqual((p["tipo_texto"], p["tipo_diseno"]), ("landing", "landing"))

    def test_solo_texto(self):
        p = reglas.planificar("Escribe un email para pedir una reunión")
        self.assertEqual((p["investigar"], p["escribir"], p["disenar"], p["tipo_texto"]), (False, True, False, "email"))

    def test_carrusel_cuenta_diapositivas(self):
        p = reglas.planificar("Carrusel de Instagram de 6 diapositivas con consejos")
        self.assertEqual((p["tipo_diseno"], p["diapositivas"]), ("carrusel", 6))
        self.assertEqual(reglas.planificar("carrusel de 40 diapositivas")["diapositivas"], 10)  # tope

    def test_diseno_implica_textos(self):
        p = reglas.planificar("Diseña una infografía")
        self.assertTrue(p["disenar"] and p["escribir"])
        self.assertEqual(p["tipo_diseno"], "infografia")

    def test_mini_no_investiga(self):
        self.assertFalse(reglas.planificar("Investiga las tendencias y escribe un post", mini=True)["investigar"])

    def test_no_compatibles(self):
        casos = {"Traduce este texto al inglés": "Traducir", "Resume este artículo": "Resumir",
                 "Analiza mis ventas": "Analizar", "Programa un script en Python": "código",
                 "Hazme un logo": "imágenes"}
        for encargo, palabra in casos.items():
            p = reglas.planificar(encargo)
            self.assertTrue(any(palabra in m for m in p["no_compatibles"]), encargo)
            self.assertTrue(p["escribir"], "siempre se ofrece una plantilla")

    def test_encargo_irreconocible_da_plantilla_generica(self):
        p = reglas.planificar("xyz qwerty")
        self.assertTrue(p["escribir"] and p["nota"])
        self.assertEqual(p["tipo_texto"], "generico")

    def test_acentos_y_mayusculas(self):
        self.assertTrue(reglas.planificar("DISEÑA UNA PRESENTACIÓN")["disenar"])

    def test_consulta_determinista(self):
        q = reglas.consulta_busqueda("Investiga las tendencias de inteligencia artificial para pequeños negocios en 2026")
        self.assertEqual(q, reglas.consulta_busqueda("Investiga las tendencias de inteligencia artificial para pequeños negocios en 2026"))
        self.assertNotIn("investiga", q)
        self.assertLessEqual(len(q.split()), 8)


if __name__ == "__main__":
    unittest.main()
