import unittest

import _entorno  # noqa: F401
from equipo import plantillas, validar

TIPOS = ["articulo", "email", "guion", "landing", "carrusel", "generico"]


class PlantillasTests(unittest.TestCase):
    def test_textos_marcados_como_plantilla(self):
        for t in TIPOS:
            md = plantillas.texto_md(t, "encargo de prueba")
            self.assertIn("PLANTILLA EDITABLE", md, t)
            self.assertGreater(validar.pendientes(md), 3, t)
            self.assertEqual(validar.validar_md(md), [], t)

    def test_carrusel_tiene_n_diapositivas(self):
        md = plantillas.texto_md("carrusel", "x", n=7)
        self.assertEqual(md.count("## Diapositiva"), 7)

    def test_no_compatibles_y_fuentes_en_el_texto(self):
        md = plantillas.texto_md("generico", "traduce esto", no_compat=["Traducir textos requiere un modelo de lenguaje."], fuentes=["https://a.com"])
        self.assertIn("no se pueden hacer sin un LLM", md)
        self.assertIn("https://a.com", md)

    def test_html_valido_por_tipo(self):
        for t in ("landing", "carrusel", "infografia", "generico"):
            h = plantillas.diseno_html(t, "encargo", 4)
            self.assertEqual(validar.validar_html(h), [], t)
            self.assertIn("PLANTILLA EDITABLE", h)
            self.assertGreater(validar.pendientes(h), 0)

    def test_html_escapa_el_encargo(self):
        h = plantillas.diseno_html("generico", '<script>alert(1)</script> "x"')
        self.assertNotIn("<script>", h)
        self.assertEqual(validar.validar_html(h), [])

    def test_investigacion_con_y_sin_resultados(self):
        ok = plantillas.investigacion_md("q", [{"titulo": "T", "url": "https://x.com", "extracto": "e"}])
        self.assertIn("sin IA", ok)
        self.assertIn("https://x.com", ok)
        no = plantillas.investigacion_md("q", None, "sin acceso al buscador")
        self.assertIn("Investigación NO disponible", no)
        self.assertIn("No se ha buscado ni inventado nada", no)


class ValidarTests(unittest.TestCase):
    BUENO = ('<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
             "<title>t</title></head><body><p>hola<br></p><img alt=''></body></html>")

    def test_html_bueno(self):
        self.assertEqual(validar.validar_html(self.BUENO), [])

    def test_html_problemas(self):
        casos = {
            "script": self.BUENO.replace("<p>", "<script>1</script><p>"),
            "evento": self.BUENO.replace("<p>", '<p onclick="x()">'),
            "externo": self.BUENO.replace("<img alt=''>", '<img src="https://evil.com/a.png">'),
            "css externo": self.BUENO.replace("<title>", "<style>@import url(http://x.com/a.css)</style><title>"),
            "sin cerrar": self.BUENO.replace("</p>", ""),
            "sin doctype": self.BUENO.replace("<!DOCTYPE html>", ""),
            "sin lang": self.BUENO.replace(' lang="es"', ""),
            "sin viewport": self.BUENO.replace('<meta name="viewport" content="width=device-width">', ""),
            "iframe": self.BUENO.replace("<p>", '<iframe src="#"></iframe><p>'),
        }
        for nombre, html in casos.items():
            self.assertTrue(validar.validar_html(html), nombre)

    def test_markdown(self):
        self.assertTrue(validar.validar_md(""))
        self.assertTrue(validar.validar_md("sin título"))
        self.assertTrue(validar.validar_md("# T\n<script>x</script>"))
        self.assertEqual(validar.validar_md("# T\ntexto"), [])

    def test_veredictos(self):
        self.assertEqual(validar.revisar({"a.md": "# T\nok"})["veredicto"], "ESTRUCTURA OK")
        r = validar.revisar({"a.md": "# T\n[COMPLETAR: algo]"})
        self.assertEqual((r["veredicto"], r["pendientes"]), ("ESTRUCTURA OK · PLANTILLA SIN COMPLETAR", 1))
        self.assertEqual(validar.revisar({"a.md": ""})["veredicto"], "CAMBIOS")


if __name__ == "__main__":
    unittest.main()
