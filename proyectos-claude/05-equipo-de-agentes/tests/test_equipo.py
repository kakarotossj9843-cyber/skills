"""Pruebas sin red ni clave de API:  pytest 05-equipo-de-agentes/tests"""
import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def mods(tmp_path, monkeypatch):
    monkeypatch.setenv("TRABAJOS", str(tmp_path / "trabajos"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.delenv("EQUIPO_WEB_TOKEN", raising=False)
    from equipo import job, server, team
    for m in (job, team, server):
        importlib.reload(m)
    return job, team, server


def test_rutas_fuera_de_la_carpeta_se_rechazan(mods):
    job, *_ = mods
    j = job.Job("encargo de prueba")
    for malo in ("../fuera.md", "a/../../x.md", "script.py", "sin_extension"):
        with pytest.raises(ValueError):
            j.write_file(malo, "x")
    assert j.write_file("/etc/passwd.md", "x") == "etc/passwd.md"  # la barra inicial se ignora: queda dentro
    assert j.write_file("textos/copy.md", "hola") == "textos/copy.md"
    assert j.read_file("textos/copy.md") == "hola"


def test_huerfanos_se_marcan_como_error(mods):
    job, *_ = mods
    j = job.Job("se quedó a medias")
    j.set_agent("busca", "trabajando", "x")
    assert job.Job.recover_orphans() == 1
    d = job.Job.load(j.id)
    assert d["estado"] == "error" and d["agentes"]["busca"]["estado"] == "libre"
    assert job.Job.recover_orphans() == 0


def test_cancelar_y_tope_de_tokens(mods, monkeypatch):
    job, *_ = mods
    j = job.Job("cancelable")
    j.check_stop()
    j.cancel()
    with pytest.raises(job.Cancelado):
        j.check_stop()
    monkeypatch.setattr(job, "MAX_TOKENS", 1000)
    k = job.Job("caro")
    k.data["uso"]["salida"] = 1000
    with pytest.raises(job.Cancelado, match="Tope"):
        k.check_stop()


def test_lista_ignora_json_danado(mods):
    job, *_ = mods
    job.Job("bueno")
    bad = job.JOBS_DIR / "roto"
    bad.mkdir(parents=True)
    (bad / "job.json").write_text("{no es json")
    assert len(job.Job.all()) == 1


def test_api_crear_cancelar_y_archivos(mods, monkeypatch):
    from fastapi.testclient import TestClient
    job, team, server = mods

    def falso(j):  # el «equipo» crea un archivo y espera a que lo cancelen
        j.write_file("a.html", "<h1>hola</h1>")
        try:
            while True:
                j.check_stop()
                __import__("time").sleep(0.01)
        except job.Cancelado as e:
            j.finish("cancelado", str(e))

    monkeypatch.setattr(team, "run_job", falso)
    with TestClient(server.app) as c:
        jid = c.post("/api/trabajos", json={"encargo": "haz algo útil"}).json()["id"]
        assert c.post("/api/trabajos/zzz/cancelar").status_code == 404
        assert c.post(f"/api/trabajos/{jid}/cancelar").json() == {"ok": True}
        for _ in range(100):
            if c.get(f"/api/trabajos/{jid}").json()["estado"] == "cancelado":
                break
            __import__("time").sleep(0.05)
        d = c.get(f"/api/trabajos/{jid}").json()
        assert d["estado"] == "cancelado" and d["archivos"] == ["a.html"]
        r = c.get(f"/api/trabajos/{jid}/archivos/a.html")
        assert r.status_code == 200 and "sandbox" in r.headers["content-security-policy"]
        assert c.get(f"/api/trabajos/{jid}/archivos/../job.json").status_code == 404
