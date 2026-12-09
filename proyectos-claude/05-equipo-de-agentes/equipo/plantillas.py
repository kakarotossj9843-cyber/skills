"""Plantillas deterministas (sin IA). Todo lo que debe escribir una persona queda marcado como [COMPLETAR: …]."""
from __future__ import annotations

import html

AVISO = "PLANTILLA EDITABLE generada sin IA: no contiene contenido redactado. Sustituye cada [COMPLETAR: …]."


def c(que: str) -> str:
    return f"[COMPLETAR: {que}]"


def _una_linea(texto: str, n: int = 300) -> str:
    return " ".join(texto.split())[:n]


def _secciones(tipo: str, n: int) -> list[tuple[str, list[str]]]:
    if tipo == "articulo":
        return [("Título", ["título atractivo"]), ("Gancho", ["2-3 frases que atrapen al lector"]), ("Introducción", ["contexto y promesa"]),
                ("Desarrollo", ["punto 1 con ejemplo", "punto 2 con ejemplo", "punto 3 con ejemplo"]),
                ("Conclusión", ["idea principal para recordar"]), ("Llamada a la acción", ["qué debe hacer el lector"])]
    if tipo == "email":
        return [("Asunto", ["asunto claro, menos de 60 caracteres"]), ("Saludo", ["nombre del destinatario"]), ("Apertura", ["motivo del correo"]),
                ("Cuerpo", ["información principal", "detalle o petición concreta"]), ("Cierre", ["siguiente paso y fecha"]), ("Firma", ["tu nombre y datos"])]
    if tipo == "guion":
        return [("Gancho (0-10 s)", ["frase de apertura"]), ("Problema", ["qué le duele a la audiencia"]), ("Solución", ["qué propones"]),
                ("Prueba", ["ejemplo, dato o caso"]), ("Llamada a la acción", ["qué hacer después"]), ("Notas de imagen y sonido", ["planos, música, textos en pantalla"])]
    if tipo == "landing":
        return [("Titular", ["promesa principal"]), ("Subtitular", ["a quién ayuda y cómo"]),
                ("Beneficios", ["beneficio 1", "beneficio 2", "beneficio 3"]), ("Cómo funciona", ["paso 1", "paso 2", "paso 3"]),
                ("Prueba social", ["testimonio real con nombre"]), ("Oferta y precio", ["qué incluye y cuánto cuesta"]),
                ("Preguntas frecuentes", ["pregunta y respuesta 1", "pregunta y respuesta 2", "pregunta y respuesta 3"]), ("Llamada a la acción", ["texto del botón"])]
    if tipo == "carrusel":
        return ([("Diapositiva 1 (portada)", ["título corto y potente"])]
                + [(f"Diapositiva {i}", ["una idea, máximo 20 palabras"]) for i in range(2, n)]
                + [(f"Diapositiva {n} (cierre)", ["llamada a la acción"])])
    return [("Título", ["título"]), ("Objetivo", ["qué quieres conseguir"]), ("Público", ["a quién va dirigido"]),
            ("Mensaje principal", ["una frase"]), ("Desarrollo", ["puntos clave"]), ("Cierre", ["siguiente paso"])]


def texto_md(tipo: str, encargo: str, n: int = 5, fuentes: list[str] | None = None, no_compat: list[str] | None = None, nota: str = "") -> str:
    out = [f"# {c('título del documento')}", "", f"> ⚠️ {AVISO}", f"> Encargo original: «{_una_linea(encargo)}»", ""]
    if nota:
        out += [f"> ℹ️ {nota}", ""]
    if no_compat:
        out += ["## Tareas que no se pueden hacer sin un LLM", ""] + [f"- {m}" for m in no_compat] + ["", "Hazlas tú o usa otra herramienta; el resto está como plantilla.", ""]
    for titulo, campos in _secciones(tipo, n):
        out += [f"## {titulo}", ""] + [f"- {c(x)}" for x in campos] + [""]
    if fuentes:
        out += ["## Fuentes para consultar (de `investigacion.md`)", ""] + [f"- {u}" for u in fuentes] + [""]
    return "\n".join(out)


def investigacion_md(consulta: str, resultados: list[dict] | None, motivo: str = "") -> str:
    out = ["# Investigación", ""]
    if resultados:
        out += [f"Resultados de una búsqueda web normal (sin IA) para: «{consulta}». **No están resumidos ni verificados:** léelos y anota lo útil.", ""]
        for r in resultados:
            out += [f"- **{r['titulo']}** — {r['url']}", f"  {r['extracto']}" if r["extracto"] else ""]
        out += ["", "## Mis notas", "", f"- {c('dato clave y su fuente')}", f"- {c('dato clave y su fuente')}", ""]
    else:
        out += [f"> ⚠️ **Investigación NO disponible:** {motivo}", "",
                "No se ha buscado ni inventado nada. Rellena tus propias notas:", "",
                f"- {c('dato clave y su fuente')}", f"- {c('dato clave y su fuente')}", f"- {c('dato clave y su fuente')}", ""]
    return "\n".join(x for x in out if x is not None)


# ---------- HTML ----------
CSS = ("*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;color:#1f2430;background:#f6f7fb}"
       ".aviso{background:#fff3cd;color:#664d03;padding:10px 16px;font-size:14px;text-align:center}"
       ".ph{background:#fff3cd;color:#1f2430;border-radius:4px;padding:0 4px}main{max-width:960px;margin:0 auto;padding:24px 16px}"
       "h1{font-size:clamp(28px,6vw,44px);line-height:1.15;margin:0 0 8px}h2{margin:32px 0 12px}"
       ".grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}"
       ".card{background:#fff;border:1px solid #e3e6ef;border-radius:14px;padding:18px}"
       ".hero{background:linear-gradient(135deg,#ffe8d9,#fde1f0);border-radius:18px;padding:36px 24px;margin-bottom:8px}"
       ".btn{display:inline-block;background:#d9531e;color:#fff;border-radius:999px;padding:12px 24px;text-decoration:none;font-weight:600}"
       ".slides{display:flex;gap:14px;overflow-x:auto;padding-bottom:10px}"
       ".slide{flex:0 0 min(78vw,360px);aspect-ratio:4/5;background:#fff;border:1px solid #e3e6ef;border-radius:14px;padding:22px;display:flex;flex-direction:column;justify-content:center}"
       ".big{font-size:40px;font-weight:800;color:#d9531e}.bar{height:14px;border-radius:7px;background:#d9531e;opacity:.35;margin:6px 0 14px}"
       "details{background:#fff;border:1px solid #e3e6ef;border-radius:12px;padding:12px 16px;margin:8px 0}")


def _ph(que: str) -> str:
    return f'<span class="ph">{html.escape(c(que))}</span>'


def _cuerpo(tipo: str, n: int) -> str:
    if tipo == "landing":
        return (f'<section class="hero"><h1>{_ph("titular")}</h1><p>{_ph("subtitular")}</p><a class="btn" href="#oferta">{_ph("botón")}</a></section>'
                '<h2>Beneficios</h2><div class="grid">' + "".join(f'<div class="card"><h3>{_ph(f"beneficio {i}")}</h3><p>{_ph("explicación")}</p></div>' for i in (1, 2, 3)) + "</div>"
                '<h2>Cómo funciona</h2><div class="grid">' + "".join(f'<div class="card"><b>{i}</b><p>{_ph(f"paso {i}")}</p></div>' for i in (1, 2, 3)) + "</div>"
                f'<h2>Prueba social</h2><div class="card"><p>{_ph("testimonio real")}</p></div>'
                f'<h2 id="oferta">Oferta</h2><div class="card"><p>{_ph("qué incluye y precio")}</p><a class="btn" href="#oferta">{_ph("botón")}</a></div>'
                '<h2>Preguntas frecuentes</h2>' + "".join(f'<details><summary>{_ph("pregunta")}</summary><p>{_ph("respuesta")}</p></details>' for _ in range(3)))
    if tipo == "carrusel":
        return ('<div class="slides">' + "".join(f'<div class="slide"><small>{i}/{n}</small><h2>{_ph("idea de la diapositiva")}</h2></div>' for i in range(1, n + 1)) + "</div>")
    if tipo == "infografia":
        return (f'<h1>{_ph("título")}</h1><p>{_ph("introducción de una frase")}</p><div class="grid">'
                + "".join(f'<div class="card"><div class="big">{_ph("dato")}</div><p>{_ph("qué significa")}</p><div class="bar" style="width:{w}%"></div></div>' for w in (90, 70, 50, 30))
                + f'</div><p><small>Fuente: {_ph("fuente de los datos")}</small></p>')
    return f'<h1>{_ph("título")}</h1><p>{_ph("introducción")}</p><div class="card"><p>{_ph("contenido principal")}</p></div>'


def diseno_html(tipo: str, encargo: str, n: int = 5) -> str:
    brief = html.escape(_una_linea(encargo, 200))
    return (f'<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Plantilla de diseño</title><style>{CSS}</style></head><body>"
            f'<div class="aviso">⚠️ {html.escape(AVISO)}<br><small>Encargo: «{brief}»</small></div><main>{_cuerpo(tipo, n)}</main></body></html>\n')
