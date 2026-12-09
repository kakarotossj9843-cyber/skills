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

from anthropic import beta_tool

from . import engine
from .job import Cancelado, Job

# Modo económico (EQUIPO_ECONOMICO=true): Haiku para todos, sin razonamiento extra, respuestas cortas y 1 búsqueda web.
ECONOMICO = os.getenv("EQUIPO_ECONOMICO", "false").strip().lower() == "true"
MAX_OUT = 8000 if ECONOMICO else 16000   # un diseño HTML no cabe en menos
# Menos tokens: lo que un agente lee o devuelve entra en el contexto de TODAS las llamadas siguientes.
MAX_READ = 6000 if ECONOMICO else 40000      # caracteres que devuelve leer_archivo
MAX_RESULT = 600 if ECONOMICO else 4000      # caracteres del informe de cada subagente al jefe (el trabajo va en archivos)
SUB_ITERS = 8 if ECONOMICO else 25
ECO_SUB = ("\n\nMODO AHORRO: sé breve. Archivos concisos (lo justo para cumplir el encargo), sin repetir contenido, "
           "no releas archivos innecesariamente y termina con un informe de máximo 3 líneas. Si creas HTML: CSS compacto, sin comentarios y sin repetir estilos.")
ECO_JEFE = ("\n\nMODO AHORRO: usa el MÍNIMO de subagentes y de llamadas. Encargos cortos y concretos. Solo llama a `revisa` si el "
            "encargo es importante o lo pide; no hagas rondas de correcciones. Entrega en cuanto tengas el resultado.")
MAX_ROUNDS = int(os.getenv("EQUIPO_MAX_RONDAS", "6"))
BOSS_ITERS = 6 if ECONOMICO else MAX_ROUNDS * 3

MODEL_JEFE = MODEL_SUB = ""
COMMON: dict = {}


def apply_settings() -> None:
    """Calcula modelos y parámetros según el proveedor. Se llama al importar y cuando se cambia la clave desde la web."""
    global MODEL_JEFE, MODEL_SUB, COMMON
    if engine.PROVIDER == "openai":
        default = os.getenv("EQUIPO_MODELO", "gpt-4o-mini")
    else:
        default = "claude-haiku-5-5" if ECONOMICO else "claude-opus-5-5"
    MODEL_JEFE = os.getenv("EQUIPO_MODELO_JEFE", default)
    MODEL_SUB = os.getenv("EQUIPO_MODELO_SUBAGENTES", default)
    COMMON = {} if engine.PROVIDER == "openai" else dict(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    if engine.PROVIDER == "anthropic":
        if not ECONOMICO:
            COMMON["thinking"] = {"type": "adaptive"}
        if os.getenv("MODO_RAPIDO", "false").strip().lower() == "true":  # «fast mode»: hasta 2,5x más rápido, al doble de precio por token
            COMMON["speed"] = "fast"


apply_settings()


def _effort(level: str) -> dict:
    """Esfuerzo de razonamiento; en modo económico no se envía (menos tokens y menos riesgo de parámetros no soportados)."""
    return {} if ECONOMICO or engine.PROVIDER == "openai" else {"output_config": {"effort": level}}

WEB_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 1 if ECONOMICO else 4},   # menos búsquedas = mucho menos espera
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 1 if ECONOMICO else 2,
     "max_content_tokens": 3000 if ECONOMICO else 12000},
]

SUBAGENTS = {
    "busca": {
        "nombre": "Busca", "effort": "low", "web": True,
        "system": ("Eres «Busca», el investigador del equipo. Buscas en internet información actual y fiable, contrastas "
                   "fuentes y nunca inventas. Guarda tu investigación en un archivo .md (con enlaces a las fuentes) con "
                   "guardar_archivo y termina con un resumen de 3-6 líneas de lo más importante y el nombre del archivo. "
                   "Ve al grano: como mucho 3 búsquedas, y lee una página solo si los resultados no bastan."),
    },
    "escribe": {
        "nombre": "Escribe", "effort": "medium", "web": False,
        "system": ("Eres «Escribe», el redactor del equipo. Escribes textos claros, persuasivos y sin relleno, en el idioma "
                   "y tono que pida el encargo. Lee primero los archivos que te indiquen (investigación, borradores, "
                   "correcciones). Guarda tu trabajo con guardar_archivo (.md) y termina diciendo qué archivo has creado "
                   "y en 2-3 líneas qué contiene."),
    },
    "disena": {
        "nombre": "Diseña", "effort": "medium", "web": False,
        "system": ("Eres «Diseña», el diseñador del equipo. Creas piezas visuales como archivos HTML autocontenidos "
                   "(CSS en <style>, sin JavaScript externo, sin imágenes externas: usa SVG inline, degradados y "
                   "tipografía del sistema). Diseño moderno, con jerarquía clara, buen contraste y que se vea bien en "
                   "móvil. Lee los textos que te indiquen y úsalos tal cual (no inventes otros). Guarda con "
                   "guardar_archivo (.html o .svg) y termina diciendo qué archivo has creado."),
    },
    "revisa": {
        "nombre": "Revisa", "effort": "low", "web": False,
        "system": ("Eres «Revisa», el control de calidad del equipo. Lees los archivos que te indiquen y los compruebas "
                   "contra el encargo original: errores, datos sin fuente, faltas de ortografía, tono, claridad, que el "
                   "diseño use los textos correctos y sea legible. Responde SIEMPRE empezando por «VEREDICTO: APROBADO» o "
                   "«VEREDICTO: CAMBIOS», seguido de una lista corta y concreta de cambios necesarios (archivo y qué "
                   "cambiar). Sé exigente pero justo: no pidas cambios cosméticos menores."),
    },
}

JEFE_SYSTEM = """Eres «El jefe»: diriges un equipo de 4 subagentes para cumplir el encargo del usuario con calidad profesional.

Tu equipo:
- busca: investiga en internet (datos actuales, competencia, referencias) y guarda la investigación en .md
- escribe: redacta textos (copys, artículos, guiones, emails, landing) y los guarda en .md
- disena: crea piezas visuales como HTML/SVG autocontenido (landing, carrusel, infografía, post, presentación)
- revisa: control de calidad; responde VEREDICTO: APROBADO o VEREDICTO: CAMBIOS con la lista de cambios

Cómo trabajas:
1. Divide el encargo en tareas. Usa `delegar` con varias tareas a la vez cuando sean independientes (se ejecutan en paralelo).
   Prioriza la rapidez: en la primera llamada lanza juntos todo lo que no dependa de otra cosa (por ejemplo, Busca y un
   primer borrador de Escribe), y no pidas investigación si el encargo no la necesita.
2. Cada subagente empieza de cero: en cada tarea dale TODO el contexto que necesita (objetivo, público, tono, idioma,
   formato, nombres exactos de archivos a leer y a crear).
3. Antes de entregar, manda SIEMPRE el resultado a `revisa`. Si pide cambios importantes, delega UNA ronda de
   correcciones y entrega sin volver a revisar. Los detalles menores no merecen otra ronda.
4. Termina llamando a `entregar` con un resumen para el usuario y la lista de archivos finales. No hagas tú el trabajo
   de los especialistas: tú planificas, coordinas y decides.
5. Escribe tus mensajes al usuario en español, breves."""


class Tarea(TypedDict):
    subagente: Literal["busca", "escribe", "disena", "revisa"]
    tarea: str


def _file_tools(job: Job, can_write: bool, saved: list | None = None):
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
            t = job.read_file(nombre)
            return t if len(t) <= MAX_READ else t[:MAX_READ] + f"\n[...recortado: el archivo tiene {len(t)} caracteres]"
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
            r = "Guardado: " + job.write_file(nombre, contenido)
            if saved is not None:
                saved.append(nombre)
            return r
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


def _rescatar(job: Job, key: str, texto: str) -> str | None:
    """Si el agente dejó su trabajo en el chat, lo guarda como archivo (HTML/SVG si hay código, si no Markdown)."""
    import re
    texto = (texto or "").strip()
    if len(texto) < 80:
        return None
    m = (re.search(r"```(?:html|svg)?\s*\n([\s\S]*?</(?:html|svg|div|body|style)>[\s\S]*?)```", texto, re.I)
         or re.search(r"(<!doctype html[\s\S]*</html>|<svg[\s\S]*</svg>)", texto, re.I))
    html = (m.group(1) if m and m.lastindex else m.group(0)).strip() if m else None
    ext = (".svg" if html.lower().startswith("<svg") else ".html") if html else ".md"
    base, n, nombre = ("resultado-" if html else "texto-") + key, 2, ("resultado-" if html else "texto-") + key + ext
    while nombre in job.list_files():
        nombre, n = f"{base}-{n}{ext}", n + 1
    return job.write_file(nombre, html or texto)


def run_subagent(job: Job, key: str, tarea: str) -> str:
    spec = SUBAGENTS[key]
    job.set_agent(key, "trabajando", tarea)
    job.event(key, "inicio", tarea)
    try:
        saved: list = []
        tools = _file_tools(job, can_write=key != "revisa", saved=saved)
        system = spec["system"] + f"\n\nEncargo original del usuario (contexto): {job.data['encargo']}" + (ECO_SUB if ECONOMICO else "")
        if spec["web"] and engine.PROVIDER != "anthropic":
            system += ("\n\nIMPORTANTE: en este equipo NO tienes acceso a internet. Trabaja con lo que sabes, di claramente "
                       "que no has podido consultar fuentes actuales y no inventes enlaces ni datos recientes.")
        web = WEB_TOOLS if spec["web"] and engine.PROVIDER == "anthropic" else []
        result = engine.get_loop()(
            job, system=system, user=tarea, tools=tools, web=web, model=MODEL_SUB, max_tokens=MAX_OUT, max_iters=SUB_ITERS,
            extra={**COMMON, **_effort(spec["effort"])}, describe=_describe,
            on_action=lambda d: job.event(key, "accion", d))
        if key != "revisa" and not saved:
            # Muchos modelos escriben el trabajo en el chat en vez de guardarlo: se les insiste una vez y, si no, se guarda su texto.
            job.event(key, "accion", "↻ No guardó ningún archivo: se le pide que lo guarde")
            again = engine.get_loop()(
                job, system=system, tools=tools, web=web, model=MODEL_SUB, max_tokens=MAX_OUT, max_iters=4,
                user=tarea + "\n\nIMPORTANTE: tu intento anterior no guardó ningún archivo y el trabajo se perdió. Guárdalo AHORA con "
                "guardar_archivo (contenido completo y compacto); no lo escribas en el chat.",
                extra={**COMMON, **_effort(spec["effort"])}, describe=_describe, on_action=lambda d: job.event(key, "accion", d))
            result = again or result
        if key != "revisa" and not saved:
            nombre = _rescatar(job, key, result)
            if not nombre:
                raise RuntimeError("No produjo ningún archivo. Prueba con otro modelo o con un encargo más corto.")
            job.event(key, "accion", f"💾 {nombre} (guardado automáticamente a partir de su respuesta)")
            result = f"Trabajo guardado en {nombre}. " + result[:200]
        result = result or "Hecho."
        job.event(key, "resultado", result)
        job.set_agent(key, "hecho")
        if len(result) > MAX_RESULT:  # el jefe no necesita el informe entero: el trabajo está en los archivos
            result = result[:MAX_RESULT] + " [...recortado; lee los archivos para ver el detalle]"
        return result
    except Cancelado as e:
        job.event(key, "error", str(e))
        job.set_agent(key, "libre")
        return f"CANCELADO: {e}"
    except Exception as e:  # noqa: BLE001
        job.event(key, "error", str(e))
        job.set_agent(key, "error")
        return f"ERROR de {spec['nombre']}: {e}"


def run_job(job: Job) -> None:
    """El jefe dirige al equipo hasta entregar."""
    delivered: dict = {}

    @beta_tool
    def delegar(tareas: list[Tarea]) -> str:
        """Encarga tareas a los subagentes. Las tareas de la lista se ejecutan EN PARALELO; si una depende de otra,
        delégala en una llamada posterior. Devuelve el resultado de cada subagente.

        Args:
            tareas: Lista de {subagente, tarea}. La tarea debe ser autosuficiente: objetivo, contexto, formato y
                nombres exactos de archivos a leer/crear.
        """
        job.check_stop()
        validas = [t for t in tareas if t.get("subagente") in SUBAGENTS]
        avisos = [f"AVISO: subagente desconocido «{t.get('subagente')}» (usa busca, escribe, disena o revisa); tarea ignorada."
                  for t in tareas if t.get("subagente") not in SUBAGENTS]
        if len(validas) > 6:
            avisos.append(f"AVISO: máximo 6 tareas por llamada; se ignoran {len(validas) - 6}. Pídelas en otra llamada.")
        tareas = validas[:6]
        if not tareas:
            return "\n".join(avisos) or "No se indicó ninguna tarea."
        for t in tareas:
            job.event("jefe", "delega", f"→ {SUBAGENTS[t['subagente']]['nombre']}: {t['tarea']}")
        with ThreadPoolExecutor(max_workers=1 if engine.PROVIDER == "openai" else 4) as pool:   # IAs gratuitas: de una en una (límite por minuto)
            results = list(pool.map(lambda t: run_subagent(job, t["subagente"], t["tarea"]), tareas))
        return "\n\n".join(avisos + [f"## {SUBAGENTS[t['subagente']]['nombre']}\n{r}" for t, r in zip(tareas, results)])

    @beta_tool
    def entregar(resumen: str, archivos: list[str]) -> str:
        """Entrega el trabajo terminado al usuario. Úsalo solo cuando Revisa lo haya aprobado (o tras 2 rondas).

        Args:
            resumen: Resumen para el usuario (qué se ha hecho, decisiones clave, cómo usarlo). Máx. 8 líneas.
            archivos: Archivos finales a entregar, en orden de importancia.
        """
        existing = set(job.list_files())
        delivered.update(resumen=resumen, archivos=[a for a in archivos if a in existing] or sorted(existing))
        job.event("jefe", "entrega", resumen)
        return "Entregado. Termina aquí."

    job.set_agent("jefe", "trabajando", "Planificando el encargo")
    job.event("jefe", "inicio", job.data["encargo"])
    try:
        engine.get_loop()(
            job, system=JEFE_SYSTEM + (ECO_JEFE if ECONOMICO else ""), user=job.data["encargo"], tools=[delegar, entregar, *_file_tools(job, can_write=False)],
            web=[], model=MODEL_JEFE, max_tokens=MAX_OUT, max_iters=BOSS_ITERS,
            extra={**COMMON, **_effort("medium")}, describe=lambda b: None,
            on_text=lambda t: job.event("jefe", "mensaje", t), done=lambda: bool(delivered))
        job.set_agent("jefe", "hecho")
        if delivered:
            job.finish("hecho", delivered["resumen"], delivered["archivos"])
        else:
            job.finish("hecho", "El equipo terminó sin una entrega formal. Revisa los archivos generados.")
    except Cancelado as e:
        job.event("jefe", "error", str(e))
        job.set_agent("jefe", "libre")
        job.finish("cancelado", f"Trabajo detenido: {e}. Los archivos que ya se habían creado siguen disponibles.")
    except Exception as e:  # noqa: BLE001
        job.event("jefe", "error", str(e))
        job.set_agent("jefe", "error")
        job.finish("error", error=str(e))
