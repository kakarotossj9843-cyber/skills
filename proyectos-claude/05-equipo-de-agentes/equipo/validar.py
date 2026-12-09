"""Validaciones locales de archivos y HTML (solo comprueban la ESTRUCTURA; no juzgan la calidad del contenido)."""
from __future__ import annotations

import re
from html.parser import HTMLParser

PENDIENTE = re.compile(r"\[COMPLETAR[^\]]*\]")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
PROHIBIDAS = {"script", "iframe", "object", "embed", "form", "base"}
MAX_BYTES = 300_000


def pendientes(texto: str) -> int:
    return len(PENDIENTE.findall(texto))


class _Html(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errores: list[str] = []
        self.tags: set[str] = set()
        self.meta_viewport = False
        self.lang = False

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        if tag in PROHIBIDAS:
            self.errores.append(f"etiqueta no permitida <{tag}>")
        if tag == "html":
            self.lang = any(k == "lang" and v for k, v in attrs)
        if tag == "meta" and ("name", "viewport") in [(k, (v or "").lower()) for k, v in attrs]:
            self.meta_viewport = True
        for k, v in attrs:
            v = (v or "").strip().lower()
            if k.startswith("on"):
                self.errores.append(f"atributo de evento «{k}»")
            if k in ("src", "href", "action", "poster", "data") and (v.startswith(("http:", "https:", "//", "javascript:", "data:text/html"))):
                self.errores.append(f"recurso externo o peligroso en {k}")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag in self.stack:
            while self.stack and self.stack[-1] != tag:
                self.errores.append(f"<{self.stack.pop()}> sin cerrar")
            self.stack.pop()
        else:
            self.errores.append(f"</{tag}> sin abrir")


def validar_html(texto: str) -> list[str]:
    p: list[str] = []
    if len(texto.encode()) > MAX_BYTES:
        p.append("archivo demasiado grande")
    if not texto.lstrip().lower().startswith("<!doctype html"):
        p.append("falta <!DOCTYPE html>")
    if re.search(r"@import|url\(\s*['\"]?\s*(https?:)?//", texto, re.I):
        p.append("CSS con recursos externos")
    parser = _Html()
    try:
        parser.feed(texto)
        parser.close()
    except Exception as e:  # noqa: BLE001
        p.append(f"HTML ilegible: {e}")
    p += parser.errores + [f"<{t}> sin cerrar" for t in parser.stack]
    for etiqueta in ("title", "body"):
        if etiqueta not in parser.tags:
            p.append(f"falta <{etiqueta}>")
    if not parser.lang:
        p.append("falta lang en <html>")
    if not parser.meta_viewport:
        p.append("falta meta viewport (no sería responsive)")
    return list(dict.fromkeys(p))


def validar_md(texto: str) -> list[str]:
    p: list[str] = []
    if not texto.strip():
        p.append("archivo vacío")
    if not re.search(r"^#\s+\S", texto, re.M):
        p.append("falta un título (# …)")
    if len(texto.encode()) > MAX_BYTES:
        p.append("archivo demasiado grande")
    if re.search(r"<\s*script", texto, re.I):
        p.append("contiene <script>")
    return p


def revisar(archivos: dict[str, str]) -> dict:
    """archivos: {nombre: contenido}. Devuelve {'veredicto', 'problemas': [(archivo, msg)], 'pendientes': n}."""
    problemas, pend = [], 0
    for nombre, texto in archivos.items():
        errs = validar_html(texto) if nombre.endswith(".html") else validar_md(texto)
        problemas += [(nombre, e) for e in errs]
        pend += pendientes(texto)
    if problemas:
        veredicto = "CAMBIOS"
    elif pend:
        veredicto = "ESTRUCTURA OK · PLANTILLA SIN COMPLETAR"
    else:
        veredicto = "ESTRUCTURA OK"
    return {"veredicto": veredicto, "problemas": problemas, "pendientes": pend}
