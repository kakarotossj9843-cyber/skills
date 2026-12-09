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


# ---- proveedor «compatible con OpenAI» (Gemini, Groq, OpenRouter, Ollama...) con un cliente falso ----
class _Msg:
    def __init__(self, content=None, calls=None):
        self.content, self.tool_calls = content, calls or []


def _call(i, name, args):
    import json
    from types import SimpleNamespace as N
    return N(id=f"c{i}", function=N(name=name, arguments=json.dumps(args)))


class FakeOpenAI:
    """Guion: el jefe delega en «escribe»; «escribe» guarda un archivo; el jefe entrega."""
    def __init__(self):
        from types import SimpleNamespace as N
        self.chat = N(completions=N(create=self.create))
        self.n = 0

    def create(self, model, messages, tools=None, max_tokens=None):
        from types import SimpleNamespace as N
        self.n += 1
        boss = "El jefe" in messages[0]["content"]
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        if boss and not tool_msgs:
            m = _Msg("Voy a delegar", [_call(self.n, "delegar", {"tareas": [{"subagente": "escribe", "tarea": "escribe hola.md"}]})])
        elif boss:
            m = _Msg(None, [_call(self.n, "entregar", {"resumen": "Todo listo", "archivos": ["hola.md"]})])
        elif not tool_msgs:
            m = _Msg(None, [_call(self.n, "guardar_archivo", {"nombre": "hola.md", "contenido": "# Hola"})])
        else:
            m = _Msg("He creado hola.md")
        return N(choices=[N(message=m)], usage=N(prompt_tokens=10, completion_tokens=5))


def test_equipo_completo_con_proveedor_openai(mods, monkeypatch):
    job, team, _ = mods
    from equipo import engine
    fake = FakeOpenAI()
    monkeypatch.setattr(engine, "PROVIDER", "openai")
    monkeypatch.setattr(engine, "_openai_client", lambda: fake)
    j = job.Job("saluda")
    team.run_job(j)
    d = job.Job.load(j.id)
    assert d["estado"] == "hecho" and d["resumen"] == "Todo listo" and d["entregables"] == ["hola.md"]
    assert (j.files / "hola.md").read_text() == "# Hola"
    assert d["uso"]["entrada"] > 0 and any(e["texto"] == "💾 hola.md" for e in d["eventos"])


def test_eleccion_automatica_de_proveedor(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "EQUIPO_PROVIDER", "EQUIPO_API_KEY", "EQUIPO_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    from equipo import engine
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    importlib.reload(engine)
    assert engine.PROVIDER == "openai"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    importlib.reload(engine)
    assert engine.PROVIDER == "anthropic"


def test_estado_y_aviso_sin_clave(mods, monkeypatch):
    from fastapi.testclient import TestClient
    from equipo import engine
    *_, server = mods
    monkeypatch.setattr(engine, "has_key", lambda: False)
    with TestClient(server.app) as c:
        assert c.get("/api/estado").json()["clave"] is False
        r = c.post("/api/trabajos", json={"encargo": "algo que hacer"})
        assert r.status_code == 400 and "clave" in r.json()["detail"]


def test_ahorro_recorta_lecturas_e_informes(mods, monkeypatch):
    job, team, _ = mods
    monkeypatch.setattr(team, "MAX_READ", 50)
    j = job.Job("prueba de recortes")
    j.write_file("grande.md", "x" * 500)
    leer = [t for t in team._file_tools(j, False) if t.name == "leer_archivo"][0]
    out = leer.call({"nombre": "grande.md"})
    assert len(out) < 200 and "recortado" in out


def test_modo_economico_configura_ahorro(monkeypatch):
    monkeypatch.setenv("EQUIPO_ECONOMICO", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("EQUIPO_PROVIDER", raising=False)
    from equipo import engine, job, team
    for m in (engine, job, team):
        importlib.reload(m)
    assert team.SUB_ITERS == 8 and team.MAX_RESULT == 600 and team.MAX_OUT == 8000 and job.MAX_TOKENS == 100000
    monkeypatch.delenv("EQUIPO_ECONOMICO")
    for m in (engine, job, team):
        importlib.reload(m)


def test_clave_desde_la_web(mods, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from equipo import engine
    job, team, server = mods
    monkeypatch.setattr(job, "ROOT", tmp_path)  # el .env de prueba NO toca el del proyecto
    for k in ("EQUIPO_PROVIDER", "EQUIPO_BASE_URL", "EQUIPO_MODELO", "EQUIPO_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(k, "x")      # así monkeypatch los restaura al terminar (configure() escribe en os.environ)
        monkeypatch.delenv(k)
    monkeypatch.setattr(engine, "PROVIDER", "anthropic")
    monkeypatch.setattr(engine, "OPENAI_KEY", "")
    monkeypatch.setattr(engine, "BASE_URL", None)
    with TestClient(server.app) as c:
        assert c.get("/api/estado").json()["clave"] is False
        # claves malas (inyección en el .env, vacías, URL rara) se rechazan
        for body in ({"proveedor": "anthropic", "clave": "abc\nMALO=1xx"}, {"proveedor": "anthropic", "clave": "corta"},
                     {"proveedor": "openai", "clave": "k" * 12, "base_url": "ftp://x", "modelo": "m"},
                     {"proveedor": "openai", "clave": "k" * 12, "modelo": ""}, {"proveedor": "otro", "clave": "k" * 12}):
            assert c.post("/api/clave", json=body).status_code == 400
        r = c.post("/api/clave", json={"proveedor": "openai", "clave": "gsk_1234567890", "base_url": "https://api.groq.com/openai/v1",
                                       "modelo": "llama-3.3-70b-versatile"})
        assert r.json() == {"proveedor": "openai", "clave": True} and "gsk_" not in r.text
        assert team.MODEL_JEFE == "llama-3.3-70b-versatile"
        env = (job.ROOT / ".env").read_text()
        assert "EQUIPO_API_KEY=gsk_1234567890" in env and "EQUIPO_PROVIDER=openai" in env
        assert oct((job.ROOT / ".env").stat().st_mode)[-3:] == "600"
        assert c.get("/api/estado").json()["clave"] is True


def test_respuesta_cortada_se_reintenta(mods, monkeypatch):
    """Si el modelo se queda sin espacio a mitad de un archivo, se le pide una versión más corta (no se pierde en silencio)."""
    from types import SimpleNamespace as N
    job, team, _ = mods
    from equipo import engine
    state = {"n": 0}

    def create(model, messages, tools=None, max_tokens=None):
        state["n"] += 1
        if state["n"] == 1:
            return N(choices=[N(message=_Msg("<div>cortado"), finish_reason="length")], usage=None)
        if state["n"] == 2:
            assert "se cortó" in messages[-1]["content"]
            return N(choices=[N(message=_Msg(None, [_call(2, "guardar_archivo", {"nombre": "a.html", "contenido": "<h1>ok</h1>"})]), finish_reason="tool_calls")], usage=None)
        return N(choices=[N(message=_Msg("listo"), finish_reason="stop")], usage=None)

    monkeypatch.setattr(engine, "PROVIDER", "openai")
    monkeypatch.setattr(engine, "_openai_client", lambda: N(chat=N(completions=N(create=create))))
    j = job.Job("diseña algo grande")
    assert team.run_subagent(j, "disena", "haz a.html") == "listo"
    assert (j.files / "a.html").read_text() == "<h1>ok</h1>"


def test_agente_que_no_guarda_se_rescata(mods, monkeypatch):
    """Un modelo que deja el HTML en el chat: se le insiste y, si sigue sin guardar, se guarda su texto."""
    from types import SimpleNamespace as N
    job, team, _ = mods
    from equipo import engine

    def create(model, messages, tools=None, max_tokens=None):
        html = "```html\n<!DOCTYPE html><html><body><h1>En el chat</h1>" + "x" * 100 + "</body></html>\n```"
        return N(choices=[N(message=_Msg(html), finish_reason="stop")], usage=None)

    monkeypatch.setattr(engine, "PROVIDER", "openai")
    monkeypatch.setattr(engine, "_openai_client", lambda: N(chat=N(completions=N(create=create))))
    j = job.Job("diseña")
    out = team.run_subagent(j, "disena", "haz algo")
    assert "resultado-disena.html" in j.list_files() and "<h1>En el chat</h1>" in (j.files / "resultado-disena.html").read_text()
    assert out.startswith("Trabajo guardado")
    # y si no hay nada aprovechable, falla con un mensaje claro (no «Hecho.» en silencio)
    monkeypatch.setattr(engine, "_openai_client", lambda: N(chat=N(completions=N(
        create=lambda **k: N(choices=[N(message=_Msg("ok"), finish_reason="stop")], usage=None)))))
    assert team.run_subagent(job.Job("otro"), "escribe", "x").startswith("ERROR de Escribe")
