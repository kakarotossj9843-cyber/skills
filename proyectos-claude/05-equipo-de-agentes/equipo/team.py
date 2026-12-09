"""El equipo SIN IA: reglas locales + plantillas deterministas. Ninguna llamada a un LLM ni a servicios de IA.

Jefe (reglas) ──┬── Busca    búsqueda web normal (DuckDuckGo); si no hay acceso lo dice y deja notas para rellenar
                ├── Escribe  plantilla Markdown editable (no redacta)
                ├── Diseña   plantilla HTML editable (no diseña)
                └── Revisa   validaciones locales de estructura (no juzga la calidad del contenido)

Lo único que puede salir a internet es la búsqueda web de `web.py` (desactivable con EQUIPO_BUSQUEDA=off).
"""
from __future__ import annotations

import os

from . import plantillas, reglas, validar, web
from .job import Job

FILES = {"busca": "investigacion.md", "escribe": "textos.md", "disena": "diseno.html"}
BUSQUEDA = os.getenv("EQUIPO_BUSQUEDA", "ddg").strip().lower()  # ddg (por defecto) | off


def _paso(job: Job, key: str, tarea: str, hacer):
    """Ejecuta un paso de un agente actualizando su estado en la web. Si falla, lo registra y relanza."""
    job.set_agent(key, "trabajando", tarea)
    job.event(key, "inicio", tarea)
    try:
        out = hacer()
        job.set_agent(key, "hecho")
        return out
    except Exception as e:  # noqa: BLE001
        job.event(key, "error", str(e))
        job.set_agent(key, "error")
        raise


def _guardar(job: Job, key: str, contenido: str) -> None:
    job.event(key, "accion", "💾 " + job.write_file(FILES[key], contenido))


def _investigar(job: Job, plan: dict) -> list[str]:
    """Devuelve las URLs encontradas. Si la búsqueda no está disponible, lo dice en el archivo y en el registro."""
    consulta = plan["consulta"]
    if BUSQUEDA != "ddg":
        motivo = "la búsqueda web está desactivada (EQUIPO_BUSQUEDA=off)" if BUSQUEDA == "off" else f"valor no válido en EQUIPO_BUSQUEDA («{BUSQUEDA}»); usa ddg u off"
        resultados = None
    else:
        job.event("busca", "accion", "🔎 " + consulta)
        try:
            resultados, motivo = web.buscar(consulta), ""
        except web.BusquedaError as e:
            resultados, motivo = None, str(e)
    if resultados is None or not resultados:
        job.event("busca", "accion", "⚠️ Investigación no disponible: " + motivo)
    _guardar(job, "busca", plantillas.investigacion_md(consulta, resultados, motivo))
    return [r["url"] for r in resultados or []]


def run_job(job: Job) -> None:
    mini = job.data.get("modo") == "mini"
    job.set_agent("jefe", "trabajando", "Planificando con reglas locales")
    job.event("jefe", "inicio", job.data["encargo"])
    try:
        plan = reglas.planificar(job.data["encargo"], mini)
        job.data["no_compatibles"] = plan["no_compatibles"]
        partes = [n for n, k in (("Busca", "investigar"), ("Escribe", "escribir"), ("Diseña", "disenar")) if plan[k]]
        job.event("jefe", "delega", "Modo sin IA (reglas y plantillas). Pasos: " + ", ".join(partes + ([] if mini else ["Revisa"])))
        for msg in plan["no_compatibles"]:
            job.event("jefe", "mensaje", "⚠️ No compatible sin LLM: " + msg)
        if plan["nota"]:
            job.event("jefe", "mensaje", "ℹ️ " + plan["nota"])
        job.set_agent("jefe", "libre")

        fuentes: list[str] = []
        if plan["investigar"]:
            fuentes = _paso(job, "busca", "Búsqueda web normal: " + plan["consulta"], lambda: _investigar(job, plan))
        if plan["escribir"]:
            _paso(job, "escribe", f"Plantilla de texto ({plan['tipo_texto']})", lambda: _guardar(
                job, "escribe", plantillas.texto_md(plan["tipo_texto"], job.data["encargo"], plan["diapositivas"], fuentes, plan["no_compatibles"], plan["nota"])))
        if plan["disenar"]:
            _paso(job, "disena", f"Plantilla HTML ({plan['tipo_diseno']})", lambda: _guardar(
                job, "disena", plantillas.diseno_html(plan["tipo_diseno"], job.data["encargo"], plan["diapositivas"])))

        resultado = None
        if not mini:
            def revisar():
                archivos = {FILES[k]: job.read_file(FILES[k]) for k in FILES if (job.files / FILES[k]).exists()}
                r = validar.revisar(archivos)
                job.event("revisa", "resultado", "VEREDICTO: " + r["veredicto"] + " (solo estructura, no calidad del contenido)")
                for archivo, msg in r["problemas"]:
                    job.event("revisa", "accion", f"❌ {archivo}: {msg}")
                if r["pendientes"]:
                    job.event("revisa", "accion", f"📝 {r['pendientes']} campo(s) [COMPLETAR] por rellenar")
                return r
            resultado = _paso(job, "revisa", "Validación local de archivos y HTML", revisar)

        archivos = job.list_files()
        resumen = ["Modo sin IA: se han creado plantillas editables, no contenido redactado."]
        resumen.append("Archivos: " + (", ".join(archivos) or "ninguno") + ".")
        if resultado:
            resumen.append(f"Validación: {resultado['veredicto']}" + (f" ({resultado['pendientes']} campos por rellenar)." if resultado["pendientes"] else "."))
            if resultado["problemas"]:
                resumen.append(f"{len(resultado['problemas'])} problema(s) de estructura: mira el registro.")
        if plan["no_compatibles"]:
            resumen.append("No compatible sin LLM: " + " ".join(plan["no_compatibles"]))
        texto = " ".join(resumen)
        job.event("jefe", "entrega", texto)
        job.set_agent("jefe", "hecho")
        job.finish("hecho", texto, archivos)
    except Exception as e:  # noqa: BLE001
        job.event("jefe", "error", str(e))
        job.set_agent("jefe", "error")
        job.finish("error", error=str(e))
