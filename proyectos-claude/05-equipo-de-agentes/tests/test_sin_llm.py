"""Demuestra que el flujo NO contacta con proveedores de IA: intercepta DNS y sockets y registra cada host pedido."""
import re
import socket
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import _entorno  # noqa: F401
from equipo import team, web
from equipo.job import Job

RAIZ = Path(__file__).resolve().parent.parent
PROVEEDORES = re.compile(r"anthropic|openai|generativelanguage|googleapis|groq|openrouter|nvidia|cohere|mistral|huggingface|together\.ai|perplexity", re.I)
DDG = "html.duckduckgo.com"
HTML_DDG = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fejemplo.com%2Fa&amp;rut=1">Resultado <b>uno</b></a>'
            '<a class="result__snippet" href="x">Extracto &amp; datos</a>')


class Red:
    """Registra todos los hosts a los que se intenta llegar y bloquea la conexión."""
    def __enter__(self):
        self.hosts: list[str] = []
        def gai(host, *a, **k):
            self.hosts.append(str(host)); raise socket.gaierror("bloqueado por la prueba")
        def conn(sock, addr):
            self.hosts.append(str(addr)); raise OSError("bloqueado por la prueba")
        self._p = [mock.patch.object(socket, "getaddrinfo", gai), mock.patch.object(socket.socket, "connect", conn)]
        for p in self._p:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self._p:
            p.stop()


def ejecutar(encargo, modo="normal", busqueda="ddg"):
    with mock.patch.object(team, "BUSQUEDA", busqueda):
        j = Job(encargo, modo=modo)
        team.run_job(j)
    return j


class SinLlmTests(unittest.TestCase):
    def setUp(self):
        web.CACHE_FILE.unlink(missing_ok=True)

    def test_no_hay_sdk_ni_referencias_a_proveedores(self):
        self.assertNotIn("anthropic", sys.modules)
        for f in list((RAIZ / "equipo").rglob("*.py")) + [RAIZ / "requirements.txt", RAIZ / ".env.example"]:
            self.assertIsNone(PROVEEDORES.search(f.read_text(encoding="utf-8")), f"{f.name} menciona un proveedor de IA")
        txt = "".join(p.read_text(encoding="utf-8") for p in (RAIZ / "equipo").glob("*.py"))
        for palabra in ("tool_runner", "beta_tool", "max_tokens", "api_key", "ANTHROPIC"):
            self.assertNotIn(palabra, txt)

    def test_busqueda_off_no_toca_la_red(self):
        with Red() as r:
            j = ejecutar("Investiga las tendencias, escribe un artículo y diséñalo", busqueda="off")
        self.assertEqual(r.hosts, [])
        self.assertEqual(j.data["estado"], "hecho")

    def test_mini_no_toca_la_red(self):
        with Red() as r:
            ejecutar("Investiga tendencias y escribe un post", modo="mini")
        self.assertEqual(r.hosts, [])

    def test_solo_se_pide_el_buscador_normal(self):
        with Red() as r:
            j = ejecutar("Investiga las tendencias de IA y escribe un artículo")
        self.assertEqual(set(r.hosts), {DDG})
        self.assertFalse([h for h in r.hosts if PROVEEDORES.search(h)])
        self.assertEqual(j.data["estado"], "hecho")  # sin acceso: el trabajo termina igual

    def test_busqueda_con_resultados_pide_solo_ddg(self):
        pedidas = []
        def falso(url, data=None):
            pedidas.append(url); return HTML_DDG, "text/html"
        with mock.patch.object(web, "_get", falso):
            j = ejecutar("Investiga las tendencias de IA y escribe un artículo")
        self.assertEqual(pedidas, ["https://html.duckduckgo.com/html/"])
        self.assertIn("https://ejemplo.com/a", j.read_file("investigacion.md"))
        self.assertIn("https://ejemplo.com/a", j.read_file("textos.md"))


class FlujoTests(unittest.TestCase):
    def test_estructura_de_trabajo_y_archivos(self):
        j = ejecutar("Landing para mi curso: investiga la competencia, escribe los textos y diséñala", busqueda="off")
        self.assertEqual(set(j.list_files()), {"investigacion.md", "textos.md", "diseno.html"})
        self.assertTrue((j.dir / "job.json").exists())
        self.assertEqual(j.data["entregables"], j.list_files())
        self.assertTrue(j.data["sin_llm"])
        self.assertEqual(j.data["uso"], {"entrada": 0, "salida": 0})
        self.assertIn("plantillas editables", j.data["resumen"])
        self.assertIn("PLANTILLA SIN COMPLETAR", j.data["resumen"])

    def test_sin_acceso_lo_dice_claramente(self):
        j = ejecutar("Investiga las tendencias y escribe un artículo", busqueda="off")
        self.assertIn("Investigación NO disponible", j.read_file("investigacion.md"))
        self.assertTrue(any("Investigación no disponible" in e["texto"] for e in j.data["eventos"]))

    def test_valor_de_busqueda_invalido_se_trata_como_no_disponible(self):
        j = ejecutar("Investiga tendencias y escribe un post", busqueda="claude")
        self.assertIn("no válido", j.read_file("investigacion.md"))

    def test_tarea_no_compatible_informa_y_ofrece_plantilla(self):
        j = ejecutar("Traduce este texto al inglés", busqueda="off")
        self.assertEqual(j.data["estado"], "hecho")
        self.assertEqual(j.list_files(), ["textos.md"])
        self.assertIn("Traducir", j.read_file("textos.md"))
        self.assertIn("No compatible sin LLM", j.data["resumen"])
        self.assertTrue(j.data["no_compatibles"])
        self.assertTrue(any("No compatible sin LLM" in e["texto"] for e in j.data["eventos"]))

    def test_mini_no_revisa_ni_investiga(self):
        j = ejecutar("Investiga y escribe un email", modo="mini", busqueda="off")
        self.assertNotIn("investigacion.md", j.list_files())
        self.assertEqual(j.data["agentes"]["revisa"]["trabajos"], 0)

    def test_revisa_detecta_un_archivo_roto(self):
        orig = team.plantillas.diseno_html
        with mock.patch.object(team.plantillas, "diseno_html", lambda *a, **k: orig(*a, **k).replace("</main>", "")):
            j = ejecutar("Diseña una landing", busqueda="off")
        self.assertIn("CAMBIOS", j.data["resumen"])
        self.assertTrue(any("sin cerrar" in e["texto"] for e in j.data["eventos"] if e["agente"] == "revisa"))

    def test_error_inesperado_se_informa(self):
        with mock.patch.object(team.reglas, "planificar", side_effect=RuntimeError("boom")):
            j = ejecutar("hola mundo de prueba", busqueda="off")
        self.assertEqual((j.data["estado"], j.data["error"]), ("error", "boom"))


class WebTests(unittest.TestCase):
    def setUp(self):
        web.CACHE_FILE.unlink(missing_ok=True)

    def test_parseo_y_cache(self):
        n = []
        def falso(url, data=None):
            n.append(1); return HTML_DDG, "text/html"
        with mock.patch.object(web, "_get", falso):
            r = web.buscar("consulta de prueba")
            web.buscar("  Consulta   DE prueba ")
        self.assertEqual(r[0], {"titulo": "Resultado uno", "url": "https://ejemplo.com/a", "extracto": "Extracto & datos"})
        self.assertEqual(len(n), 1)  # la segunda sale de la caché

    def test_errores(self):
        with mock.patch.object(web, "_get", lambda *a, **k: ("<html></html>", "text/html")):
            with self.assertRaises(web.BusquedaError):
                web.buscar("sin resultados")
        with self.assertRaises(web.BusquedaError):
            web.buscar("   ")

    def test_bloquea_red_privada(self):
        for u in ("http://127.0.0.1/", "http://localhost:8004/", "http://169.254.169.254/x", "file:///etc/passwd", "ftp://x.com"):
            with self.assertRaises(ValueError):
                web._check_url(u)

    def test_cache_caduca(self):
        web.cache_set("q", "viejo", ["r"])
        antes, web.CACHE_DIAS = web.CACHE_DIAS, 0
        try:
            self.assertIsNone(web.cache_get("q", "viejo"))
        finally:
            web.CACHE_DIAS = antes


class ServidorTests(unittest.TestCase):
    def test_api_y_cli(self):
        from fastapi.testclient import TestClient
        from equipo import server
        with mock.patch.object(team, "BUSQUEDA", "off"):
            c = TestClient(server.app)
            self.assertEqual(c.post("/api/trabajos", json={"encargo": "Escribe un email de prueba", "modo": "x"}).status_code, 422)
            self.assertEqual(c.post("/api/trabajos", json={"encargo": "hi"}).status_code, 422)
            jid = c.post("/api/trabajos", json={"encargo": "Escribe un email de prueba y diséñalo", "modo": "normal"}).json()["id"]
            for _ in range(100):
                d = c.get(f"/api/trabajos/{jid}").json()
                if d["estado"] != "trabajando":
                    break
                time.sleep(0.05)
        self.assertEqual(d["estado"], "hecho")
        self.assertTrue(d["sin_llm"])
        f = c.get(f"/api/trabajos/{jid}/archivos/diseno.html")
        self.assertEqual(f.status_code, 200)
        self.assertIn("sandbox", f.headers["content-security-policy"])
        self.assertEqual(c.get(f"/api/trabajos/{jid}/archivos/../job.json").status_code, 404)
        self.assertNotIn("anthropic", sys.modules)

    def test_cli(self):
        from equipo import __main__ as cli
        with mock.patch.object(team, "BUSQUEDA", "off"), mock.patch.object(sys, "argv", ["equipo", "--mini", "Escribe un email de prueba"]), \
                mock.patch("builtins.print") as pr:
            cli.main()
        salida = "\n".join(str(a[0][0]) for a in pr.call_args_list if a[0])
        self.assertIn("textos.md", salida)


if __name__ == "__main__":
    unittest.main()
