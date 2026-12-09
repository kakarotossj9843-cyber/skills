"""Pipeline completo con una API simulada (sin red ni clave):  python -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("ANTHROPIC_API_KEY", "x")
os.environ["TRABAJOS"] = tempfile.mkdtemp()
os.environ["EQUIPO_CACHE"] = str(Path(tempfile.mkdtemp()) / "w.json")
from equipo import team  # noqa: E402
from equipo.job import Job  # noqa: E402

U = N(input_tokens=100, output_tokens=50, cache_read_input_tokens=0)


class Fake:
    def __init__(self, verdict):
        self.calls, self.verdict = [], verdict
        self.beta = N(messages=N(create=self.create, tool_runner=self.runner))

    def _txt(self, t):
        return N(content=[N(type="text", text=t)], usage=U, stop_reason="end_turn")

    def create(self, **kw):
        self.calls.append(kw["system"][:12])
        if kw.get("tool_choice"):
            plan = {"investigar": "tendencias", "escribir": "un post", "disenar": "una infografía"}
            return N(content=[N(type="tool_use", input=plan)], usage=U, stop_reason="tool_use")
        s = kw["system"]
        if s.startswith("Eres «Escribe"):
            return self._txt("# Post\nTexto" + (" CORREGIDO" if "Aplica SOLO" in kw["messages"][0]["content"] else ""))
        if s.startswith("Eres «Diseña"):
            return self._txt("```html\n<!DOCTYPE html><p>hola</p>\n```")
        return self._txt(self.verdict)

    def runner(self, **kw):
        self.calls.append("busca")
        return iter([self._txt("- dato (https://x.com)")])


class PipelineTests(unittest.TestCase):
    def run_job(self, verdict, modo="normal"):
        fake = Fake(verdict)
        team.client = fake
        j = Job("Haz un post y su infografía", modo=modo)
        team.run_job(j)
        return j, fake

    def test_aprobado(self):
        j, f = self.run_job("VEREDICTO: APROBADO")
        self.assertEqual(j.data["estado"], "hecho")
        self.assertEqual(set(j.list_files()), {"investigacion.md", "textos.md", "diseno.html"})
        self.assertTrue(j.read_file("diseno.html").startswith("<!DOCTYPE html>"))  # sin ``` 
        self.assertEqual(len(f.calls), 5)  # plan, busca, escribe, diseña, revisa

    def test_cambios_una_ronda(self):
        j, f = self.run_job("VEREDICTO: CAMBIOS\n[escribe] acorta el título")
        self.assertIn("CORREGIDO", j.read_file("textos.md"))
        self.assertEqual(len(f.calls), 6)  # + una corrección, sin volver a revisar

    def test_mini(self):
        j, f = self.run_job("VEREDICTO: APROBADO", modo="mini")
        self.assertNotIn("investigacion.md", j.list_files())
        self.assertEqual(len(f.calls), 3)  # plan, escribe, diseña

    def test_tope(self):
        team.TOKEN_BUDGET = 10
        try:
            j, _ = self.run_job("VEREDICTO: APROBADO")
            self.assertEqual(j.data["estado"], "error")
        finally:
            team.TOKEN_BUDGET = 120000


if __name__ == "__main__":
    unittest.main()
