"""El equipo: un jefe que planifica y delega, y cuatro subagentes especialistas.

Jefe ──┬── Busca    (investiga en internet)
       ├── Escribe  (redacta textos)
       ├── Diseña   (crea piezas visuales en HTML/SVG)
       └── Revisa   (control de calidad)
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Literal, TypedDict

import anthropic
from anthropic import beta_tool

from . import web
from .job import Job

# Versión ligera: cada agente usa el modelo más barato que sirve para su trabajo (se pueden cambiar por .env).
MODEL_JEFE = os.getenv("EQUIPO_MODELO_JEFE", "claude-haiku-5-5")
MODELS = {
    "busca": os.getenv("EQUIPO_MODELO_BUSCA", "claude-haiku-5-5"),
    "escribe": os.getenv("EQUIPO_MODELO_ESCRIBE", os.getenv("EQUIPO_MODELO_SUBAGENTES", "claude-haiku-5-5")),
    "disena": os.getenv("EQUIPO_MODELO_DISENA", os.getenv("EQUIPO_MODELO_SUBAGENTES", "claude-sonnet-5-5")),
    "revisa": os.getenv("EQUIPO_MODELO_REVISA", "claude-haiku-5-5"),
}
MAX_ROUNDS = int(os.getenv("EQUIPO_MAX_RONDAS", "4"))          # vueltas máximas del jefe
TOKEN_BUDGET = int(os.getenv("EQUIPO_MAX_TOKENS", "120000"))   # tope por trabajo (entrada + salida); 0 = sin tope
RESULT_CHARS = 700    # lo que el jefe recibe de cada subagente (el contenido va en los archivos, no en el chat)
FILE_CHARS = 20000    # máximo que un agente lee de un archivo de una vez
client = anthropic.Anthropic()

# Sin «thinking»: razonar en voz alta cuesta tokens de salida y estas tareas no lo necesitan.
COMMON = dict(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
if os.getenv("MODO_RAPIDO", "false").strip().lower() == "true":  # «fast mode»: hasta 2,5x más rápido, al doble de precio por token
    COMMON["speed"] = "fast"

# EQUIPO_BUSQUEDA=propia (por defecto): DuckDuckGo + páginas limpiadas a texto corto + caché en disco (casi gratis).
# EQUIPO_BUSQUEDA=claude: herramientas de búsqueda web de Anthropic (más fiables, pero más tokens).
BUSQUEDA = os.getenv("EQUIPO_BUSQUEDA", "propia").strip().lower()
CLAUDE_WEB_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 3},
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 1, "max_content_tokens": 4000},
]


def _web_tools(job: Job) -> list:
    if BUSQUEDA == "claude":
        return CLAUDE_WEB_TOOLS

    @beta_tool
    def buscar_web(consulta: str) -> str:
        """Busca en internet y devuelve hasta 5 resultados (título, enlace, extracto). Usa 1-3 consultas como máximo.

        Args:
            consulta: Lo que quieres buscar.
        """
        job.event("busca", "accion", "🔎 " + consulta)
        return web.buscar(consulta)

    @beta_tool
    def leer_web(url: str) -> str:
        """Lee el texto útil (recortado) de una página. Úsalo solo si los extractos de la búsqueda no bastan.

        Args:
            url: Enlace completo de la página.
        """
        job.event("busca", "accion", "🌐 " + url)
        return web.leer(url)

    return [buscar_web, leer_web]


class BudgetExceeded(RuntimeError):
    pass


def _check_budget(job: Job) -> None:
    u = job.data["uso"]
    if TOKEN_BUDGET and u["entrada"] + u["salida"] > TOKEN_BUDGET:
        raise BudgetExceeded(f"Tope de {TOKEN_BUDGET:,} tokens alcanzado (EQUIPO_MAX_TOKENS)")


def _effort(model: str, level: str) -> dict:
    """«effort» solo en modelos que lo admiten (Haiku no)."""
    return {} if "haiku" in model else {"output_config": {"effort": level}}


_FIN = " Responde al terminar en máximo 3 líneas: archivo creado y qué contiene. Nada de relleno."
SUBAGENTS = {
    "busca": {
        "nombre": "Busca", "effort": "low", "web": True, "max_tokens": 2500,
        "system": ("Eres «Busca», investigador. Busca info actual y fiable, contrasta fuentes, no inventes. "
                   "Máx. 3 búsquedas; lee una web solo si hace falta. Guarda una nota .md breve (datos clave + enlaces, "
                   "sin copiar textos largos) con guardar_archivo." + _FIN),
    },
    "escribe": {
        "nombre": "Escribe", "effort": "low", "web": False, "max_tokens": 4000,
        "system": ("Eres «Escribe», redactor. Textos claros y persuasivos, sin relleno, en el idioma y tono del encargo. "
                   "Lee solo los archivos indicados. Guarda en .md con guardar_archivo, una sola vez." + _FIN),
    },
    "disena": {
        "nombre": "Diseña", "effort": "low", "web": False, "max_tokens": 7000,
        "system": ("Eres «Diseña», diseñador. Crea UN archivo HTML autocontenido (CSS en <style>, sin JS, sin imágenes "
                   "externas: SVG inline y degradados). Moderno, buen contraste, responsive. CSS compacto, sin comentarios "
                   "ni repeticiones. Usa los textos indicados tal cual. Guarda con guardar_archivo una sola vez." + _FIN),
    },
    "revisa": {
        "nombre": "Revisa", "effort": "low", "web": False, "max_tokens": 700,
        "system": ("Eres «Revisa», control de calidad. Lee los archivos indicados y compáralos con el encargo: errores, "
                   "datos sin fuente, ortografía, tono, legibilidad. Empieza SIEMPRE con «VEREDICTO: APROBADO» o "
                   "«VEREDICTO: CAMBIOS» y, si hay cambios, una lista de máx. 5 puntos (archivo y qué cambiar). "
                   "No pidas cambios cosméticos."),
    },
}

JEFE_SYSTEM = """Eres «El jefe»: coordinas 4 subagentes para cumplir el encargo con calidad y gastando pocos recursos.
Equipo: busca (investiga en internet → .md), escribe (textos → .md), disena (HTML/SVG autocontenido), revisa (VEREDICTO: APROBADO o CAMBIOS).

Reglas:
1. Usa `delegar` con varias tareas a la vez si son independientes (van en paralelo). Solo las que el encargo necesite: sin investigación si no hace falta, sin diseño si no lo piden.
2. Cada subagente empieza de cero: da en cada tarea lo imprescindible (objetivo, público, tono, idioma, nombres exactos de archivos a leer y crear). Sé breve.
3. Los subagentes guardan su trabajo en archivos y te devuelven solo un resumen corto. No pidas que te pasen el contenido.
4. Manda a `revisa` el resultado final UNA vez. Si pide cambios importantes, delega una sola ronda de correcciones y entrega sin revisar de nuevo.
5. Termina con `entregar` (resumen de máx. 5 líneas y archivos finales). Tú no haces el trabajo de los especialistas.
Responde en español, sin explicaciones extra."""


MINI_AGENTS = ("escribe", "disena")  # modo mini: sin investigación ni revisión (encargos simples, ~30-40 % menos)
MINI_NOTA = ("\n\nMODO MINI: solo tienes escribe y disena. No hay investigación ni revisión: haz el trabajo en UNA sola "
             "llamada a `delegar` (tareas en paralelo si hay varias) y entrega enseguida con `entregar`.")


class Tarea(TypedDict):
    subagente: Literal["busca", "escribe", "disena", "revisa"]
    tarea: str


def _file_tools(job: Job, can_write: bool):
    @beta_tool
    def listar_archivos() -> str:
        """Lista los archivos del trabajo."""
        return json.dumps(job.list_files(), ensure_ascii=False)

    @beta_tool
    def leer_archivo(nombre: str) -> str:
        """Lee un archivo del trabajo.

        Args:
            nombre: Nombre del archivo (ej. 'investigacion.md').
        """
        try:
            text = job.read_file(nombre)
            return text if len(text) <= FILE_CHARS else text[:FILE_CHARS] + "\n[…recortado]"
        except (ValueError, FileNotFoundError) as e:
            return f"Error: {e}. Archivos: {job.list_files()}"

    @beta_tool
    def guardar_archivo(nombre: str, contenido: str) -> str:
        """Crea o reemplaza un archivo del trabajo (.md, .html, .svg, .txt, .json, .csv, .css).

        Args:
            nombre: Nombre del archivo, ej. 'landing.html' o 'textos/copy.md'.
            contenido: Contenido completo del archivo.
        """
        try:
            return "Guardado: " + job.write_file(nombre, contenido)
        except ValueError as e:
            return f"Error: {e}"

    return [listar_archivos, leer_archivo] + ([guardar_archivo] if can_write else [])


def _describe(block) -> str | None:
    if block.type == "server_tool_use":
        i = block.input or {}
        return ("🔎 " + i.get("query", "")) if block.name == "web_search" else ("🌐 " + i.get("url", ""))
    if block.type == "tool_use":
        i = block.input or {}
        if block.name == "guardar_archivo":
            return "💾 " + str(i.get("nombre", ""))
        if block.name == "leer_archivo":
            return "📖 " + str(i.get("nombre", ""))
    return None


def run_subagent(job: Job, key: str, tarea: str) -> str:
    spec, model = SUBAGENTS[key], MODELS[key]
    job.set_agent(key, "trabajando", tarea)
    job.event(key, "inicio", tarea)
    try:
        _check_budget(job)
        tools = _file_tools(job, can_write=key != "revisa") + (_web_tools(job) if spec["web"] else [])
        runner = client.beta.messages.tool_runner(
            **COMMON, model=model, max_tokens=spec["max_tokens"], **_effort(model, spec["effort"]),
            system=spec["system"] + f"\n\nEncargo original: {job.data['encargo'][:1500]}",
            tools=tools, messages=[{"role": "user", "content": tarea}], max_iterations=10,
        )
        last = None
        for msg in runner:
            last = msg
            job.add_usage(msg.usage, key)
            for b in msg.content:
                d = _describe(b)
                if d:
                    job.event(key, "accion", d)
            _check_budget(job)
        if last is None or last.stop_reason == "refusal":
            raise RuntimeError("no pudo completar la tarea")
        result = "\n".join(b.text for b in last.content if b.type == "text").strip() or "Hecho."
        job.event(key, "resultado", result)
        job.set_agent(key, "hecho")
        return result[:RESULT_CHARS]  # el jefe no necesita más: el trabajo está en los archivos
    except Exception as e:  # noqa: BLE001
        job.event(key, "error", str(e))
        job.set_agent(key, "error")
        return f"ERROR de {spec['nombre']}: {e}"


def run_job_agente(job: Job) -> None:
    """Modo «agente» (EQUIPO_JEFE=agente): el jefe decide libremente con herramientas. Más flexible, más caro."""
    delivered: dict = {}
    mini = job.data.get("modo") == "mini"

    @beta_tool
    def delegar(tareas: list[Tarea]) -> str:
        """Encarga tareas a los subagentes. Las tareas de la lista se ejecutan EN PARALELO; si una depende de otra,
        delégala en una llamada posterior. Devuelve el resultado de cada subagente.

        Args:
            tareas: Lista de {subagente, tarea}. La tarea debe ser autosuficiente: objetivo, contexto, formato y
                nombres exactos de archivos a leer/crear.
        """
        tareas = [t for t in tareas if t["subagente"] in (MINI_AGENTS if mini else SUBAGENTS)][:4]
        if not tareas:
            return "Error: en modo mini solo puedes usar escribe y disena."
        for t in tareas:
            job.event("jefe", "delega", f"→ {SUBAGENTS[t['subagente']]['nombre']}: {t['tarea']}")
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda t: run_subagent(job, t["subagente"], t["tarea"]), tareas))
        return "\n\n".join(f"## {SUBAGENTS[t['subagente']]['nombre']}\n{r}" for t, r in zip(tareas, results))

    @beta_tool
    def entregar(resumen: str, archivos: list[str]) -> str:
        """Entrega el trabajo terminado al usuario. Úsalo cuando Revisa haya aprobado (o tras una ronda de correcciones).

        Args:
            resumen: Resumen para el usuario (qué se ha hecho, decisiones clave, cómo usarlo). Máx. 5 líneas.
            archivos: Archivos finales a entregar, en orden de importancia.
        """
        existing = set(job.list_files())
        delivered.update(resumen=resumen, archivos=[a for a in archivos if a in existing] or sorted(existing))
        job.event("jefe", "entrega", resumen)
        return "Entregado. Termina aquí."

    job.set_agent("jefe", "trabajando", "Planificando el encargo")
    job.event("jefe", "inicio", job.data["encargo"])
    try:
        runner = client.beta.messages.tool_runner(
            **COMMON, model=MODEL_JEFE, max_tokens=1500, **_effort(MODEL_JEFE, "low"),
            system=JEFE_SYSTEM + (MINI_NOTA if mini else ""), tools=[delegar, entregar],  # el jefe no lee archivos: no gasta contexto en ellos
            messages=[{"role": "user", "content": job.data["encargo"]}], max_iterations=min(MAX_ROUNDS, 3) if mini else MAX_ROUNDS,
        )
        for msg in runner:
            job.add_usage(msg.usage, "jefe")
            text = "\n".join(b.text for b in msg.content if b.type == "text").strip()
            if text:
                job.event("jefe", "mensaje", text)
            if delivered:
                break
            _check_budget(job)
        job.set_agent("jefe", "hecho")
        if delivered:
            job.finish("hecho", delivered["resumen"], delivered["archivos"])
        else:
            job.finish("hecho", "El equipo terminó sin una entrega formal. Revisa los archivos generados.")
    except Exception as e:  # noqa: BLE001
        job.event("jefe", "error", str(e))
        job.set_agent("jefe", "error")
        job.finish("error", error=str(e))


# =====================================================================================================
#  PIPELINE LIGERO (por defecto): los 4 agentes trabajan, con el mínimo de llamadas
#  plan (1 llamada barata) → Busca → Escribe → Diseña → Revisa → (1 ronda de correcciones) → entrega
#  · cada agente recibe el trabajo del anterior YA DENTRO de su encargo (nada de turnos leyendo archivos)
#  · cada agente responde UNA vez y el código guarda su respuesta en el archivo (nada de turnos guardando)
#  · el resumen final lo compone el código (sin llamada al jefe)
# =====================================================================================================
FILES = {"busca": "investigacion.md", "escribe": "textos.md", "disena": "diseno.html"}
PIPE = {
    "busca": ("Eres «Busca», investigador. Busca info actual y fiable (máx. 3 búsquedas; lee una web solo si hace falta). "
              "Tu respuesta final ES la nota de investigación: datos clave en viñetas cortas con enlace a la fuente, "
              "máx. 350 palabras, sin introducción ni despedida."),
    "escribe": ("Eres «Escribe», redactor. Textos claros y persuasivos, sin relleno, en el idioma y tono del encargo. "
                "Tu respuesta ES el documento final en Markdown, sin introducción ni comentarios."),
    "disena": ("Eres «Diseña», diseñador. Tu respuesta ES un único archivo HTML autocontenido (CSS en <style>, sin JS, sin "
               "imágenes externas: SVG inline y degradados), moderno, buen contraste, responsive. CSS compacto, sin "
               "comentarios. Usa los textos dados tal cual. Empieza en <!DOCTYPE html>; nada fuera del HTML."),
    "revisa": ("Eres «Revisa», control de calidad. Compara los archivos con el encargo: errores, datos sin fuente, ortografía, "
               "tono, que el diseño use los textos correctos. Primera línea SIEMPRE «VEREDICTO: APROBADO» o «VEREDICTO: CAMBIOS». "
               "Si hay cambios, máx. 5 líneas, cada una con el formato «[escribe] cambio» o «[disena] cambio». Sin cambios cosméticos."),
}
PIPE_TOKENS = {"busca": 1800, "escribe": 3500, "disena": 7000, "revisa": 600}
PLAN_TOOL = {
    "name": "plan", "description": "Plan del trabajo: qué agentes hacen falta y qué debe hacer cada uno.",
    "input_schema": {"type": "object", "properties": {
        "investigar": {"type": "string", "description": "Qué investigar en internet (vacío si el encargo no lo necesita)."},
        "escribir": {"type": "string", "description": "Qué textos redactar: formato, tono, extensión (vacío si no hay que redactar)."},
        "disenar": {"type": "string", "description": "Qué pieza visual crear: tipo, formato, estilo (vacío si no piden diseño)."},
    }, "required": ["investigar", "escribir", "disenar"]},
}


def _call(job: Job, key: str, system: str, user: str, model: str | None = None, tools: list | None = None) -> str:
    """Una llamada de un agente. Con herramientas (solo Busca) usa el bucle de herramientas; sin ellas, una sola respuesta."""
    model = model or MODELS[key]
    kw = dict(**COMMON, model=model, max_tokens=PIPE_TOKENS.get(key, 1000), **_effort(model, "low"),
              system=system, messages=[{"role": "user", "content": user}])
    if tools:
        last = None
        for msg in client.beta.messages.tool_runner(**kw, tools=tools, max_iterations=8):
            last = msg
            job.add_usage(msg.usage, key)
            _check_budget(job)
    else:
        last = client.beta.messages.create(**kw)
        job.add_usage(last.usage, key)
        _check_budget(job)
    if last is None or last.stop_reason == "refusal":
        raise RuntimeError("no pudo completar la tarea")
    if last.stop_reason == "max_tokens":
        job.event(key, "accion", "⚠️ respuesta cortada por el límite de tokens")
    return "\n".join(b.text for b in last.content if b.type == "text").strip()


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


def _agent_step(job: Job, key: str, task: str, user: str, tools: list | None = None, system: str | None = None) -> str:
    job.set_agent(key, "trabajando", task)
    job.event(key, "inicio", task)
    try:
        out = _call(job, key, (system or PIPE[key]) + f"\n\nEncargo original: {job.data['encargo'][:1500]}", user, tools=tools)
        if not out:
            raise RuntimeError("respuesta vacía")
        job.event(key, "resultado", out[:300])
        job.set_agent(key, "hecho")
        return out
    except Exception as e:  # noqa: BLE001
        job.event(key, "error", str(e))
        job.set_agent(key, "error")
        raise


def _save(job: Job, key: str, text: str) -> None:
    text = _strip_fence(text) if key == "disena" else text
    job.event(key, "accion", "💾 " + job.write_file(FILES[key], text))


def run_job_pipeline(job: Job) -> None:
    mini = job.data.get("modo") == "mini"
    job.set_agent("jefe", "trabajando", "Planificando")
    job.event("jefe", "inicio", job.data["encargo"])
    try:
        resp = client.beta.messages.create(
            **COMMON, model=MODEL_JEFE, max_tokens=700, **_effort(MODEL_JEFE, "low"),
            system=("Planificas el trabajo de un equipo: investiga (internet), escribe (textos) y disena (HTML). Rellena SOLO lo que el "
                    "encargo necesita; deja vacío lo que no. Cada tarea: 1-3 frases con lo imprescindible (objetivo, público, tono, idioma, formato)."),
            tools=[PLAN_TOOL], tool_choice={"type": "tool", "name": "plan"},
            messages=[{"role": "user", "content": job.data["encargo"]}])
        job.add_usage(resp.usage, "jefe")
        plan = next((b.input for b in resp.content if b.type == "tool_use"), None)
        if not plan:
            raise RuntimeError("el jefe no pudo planificar")
        t_inv, t_esc, t_dis = (plan.get(k, "").strip() for k in ("investigar", "escribir", "disenar"))
        if mini:
            t_inv = ""
        if not (t_esc or t_dis or t_inv):
            t_esc = job.data["encargo"]
        job.event("jefe", "delega", " · ".join(f"{n}: {t}" for n, t in (("Busca", t_inv), ("Escribe", t_esc), ("Diseña", t_dis)) if t))
        job.set_agent("jefe", "libre")

        notas = ""
        if t_inv:
            try:
                notas = _agent_step(job, "busca", t_inv, t_inv, tools=_web_tools(job))
                _save(job, "busca", notas)
            except BudgetExceeded:
                raise
            except Exception:  # noqa: BLE001  (sin investigación seguimos: Escribe usará lo que sabe)
                notas = ""
        ctx = f"\n\nInvestigación disponible (úsala, cita las fuentes):\n{notas}" if notas else ""
        if t_esc:
            textos = _agent_step(job, "escribe", t_esc, t_esc + ctx)
            _save(job, "escribe", textos)
        else:
            textos = ""
        if t_dis:
            base = f"\n\nTextos a usar tal cual:\n{textos}" if textos else ctx
            _save(job, "disena", _agent_step(job, "disena", t_dis, t_dis + base))

        verdict = ""
        if not mini and (t_esc or t_dis):
            files = {k: job.read_file(FILES[k])[:FILE_CHARS] for k in ("escribe", "disena") if (job.files / FILES[k]).exists()}
            bundle = "\n\n".join(f"=== {FILES[k]} ===\n{v}" for k, v in files.items())
            try:
                verdict = _agent_step(job, "revisa", "Control de calidad", bundle)
            except BudgetExceeded:
                raise
            except Exception:  # noqa: BLE001
                verdict = ""
            if "VEREDICTO: CAMBIOS" in verdict.upper():  # UNA ronda de correcciones y se entrega sin volver a revisar
                for key in ("escribe", "disena"):
                    pts = [ln for ln in verdict.splitlines() if ln.strip().lower().startswith(f"[{key}]")]
                    if key in files and pts:
                        fixed = _agent_step(job, key, "Corrige: " + " ".join(pts)[:150],
                                            "Aplica SOLO estos cambios y devuelve el archivo completo corregido:\n" + "\n".join(pts)
                                            + f"\n\nArchivo actual:\n{files[key]}")
                        _save(job, key, fixed)
        outs = job.list_files()
        estado = ("aprobado por Revisa" if "APROBADO" in verdict.upper() else "corregido tras la revisión") if verdict else "sin revisión"
        job.event("jefe", "entrega", f"Listo ({estado}): " + ", ".join(outs))
        job.set_agent("jefe", "hecho")
        job.finish("hecho", f"Trabajo terminado, {estado}. Archivos: {', '.join(outs)}.", outs)
    except Exception as e:  # noqa: BLE001
        job.event("jefe", "error", str(e))
        job.set_agent("jefe", "error")
        job.finish("error", error=str(e))


def run_job(job: Job) -> None:
    (run_job_agente if os.getenv("EQUIPO_JEFE", "pipeline").strip().lower() == "agente" else run_job_pipeline)(job)
