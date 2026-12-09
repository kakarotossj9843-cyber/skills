"""Pruebas sin red:  python -m unittest discover -s tests   (desde 05-equipo-de-agentes)"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["EQUIPO_CACHE"] = str(Path(tempfile.mkdtemp()) / "web.json")
from equipo import web  # noqa: E402


class WebTests(unittest.TestCase):
    def test_html_limpio(self):
        html = ("<html><head><title>x</title></head><nav>Menú menú menú menú menú menú menú menú menú menú</nav>"
                "<script>var a=1;</script><p>Este es un párrafo largo con información útil para el lector final.</p>"
                "<p>Este es un párrafo largo con información útil para el lector final.</p></html>")
        t = web.html_a_texto(html)
        self.assertIn("información útil", t)
        self.assertNotIn("var a", t)
        self.assertNotIn("Menú", t)
        self.assertEqual(t.count("información útil"), 1)  # sin repetidos

    def test_recorta(self):
        self.assertLessEqual(len(web.html_a_texto("<p>" + "palabra " * 2000 + "</p>", 300)), 301)

    def test_bloquea_red_privada(self):
        for u in ("http://127.0.0.1/", "http://localhost:8004/", "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://x.com"):
            with self.assertRaises(ValueError):
                web._check_url(u)

    def test_parseo_resultados(self):
        html = ('<div class="result"><a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fejemplo.com%2Fa%3Fx%3D1&amp;rut=abc">'
                'Título <b>uno</b></a><a class="result__snippet" href="x">Extracto &amp; datos</a></div>')
        web._get = lambda url, data=None: (html, "text/html")
        r = web.buscar("consulta de prueba")
        self.assertIn("https://ejemplo.com/a?x=1", r)
        self.assertIn("Título uno", r)
        self.assertIn("Extracto & datos", r)

    def test_cache(self):
        self.assertIsNone(web.cache_get("q", "Hola Mundo"))
        web.cache_set("q", "Hola Mundo", "r")
        self.assertEqual(web.cache_get("q", "  hola   mundo "), "r")  # normaliza mayúsculas y espacios

    def test_cache_caduca(self):
        web.cache_set("q", "viejo", "r")
        old, web.CACHE_DIAS = web.CACHE_DIAS, 0
        try:
            self.assertIsNone(web.cache_get("q", "viejo"))
        finally:
            web.CACHE_DIAS = old


if __name__ == "__main__":
    unittest.main()
