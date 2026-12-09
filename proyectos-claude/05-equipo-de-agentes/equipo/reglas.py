"""Planificación por REGLAS (palabras clave). No hay ningún modelo de lenguaje: solo expresiones regulares.

Decide qué piezas pide el encargo, de qué tipo, y qué partes NO se pueden hacer sin un LLM.
"""
from __future__ import annotations

import re
import unicodedata

INVESTIGAR = r"investig|\bbusc|tendencia|competencia|fuentes|noticias|mercado|referencias|estadistic|datos actuales"
ESCRIBIR = r"escrib|redact|articulo|\btextos?\b|\bcopys?\b|guion|e-?mail|correo|\bpost\b|blog|\bcarta\b|newsletter|landing|carrusel|infografia|consejos|descripcion"
DISENAR = r"\bdise|landing|carrusel|infografia|\bhtml\b|pagina web|poster|cartel|presentacion|maqueta"

# Qué NO se puede hacer sin un LLM (patrón → explicación al usuario)
NO_COMPATIBLES = [
    (r"traduc", "Traducir textos requiere un modelo de lenguaje."),
    (r"\bresum(e|ir|ime|en de)\b|sintetiz", "Resumir o sintetizar requiere un modelo de lenguaje (la investigación solo lista resultados sin resumir)."),
    (r"analiz|interpret", "Analizar o interpretar datos o textos requiere un modelo de lenguaje."),
    (r"\bprogram|\bcodigo\b|\bscript\b", "Escribir código a medida requiere un modelo de lenguaje."),
    (r"\bimagen|\bimagenes|\bfotos?\b|\blogo|ilustraci|\baudio\b|\bvoz\b|\bmusica", "Generar imágenes, audio o música requiere IA; Diseña solo ofrece plantillas HTML."),
]


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _tipo_texto(t: str) -> str:
    for tipo, pat in (("landing", r"landing|pagina de venta|\bcurso"), ("carrusel", r"carrusel|diapositiva|slides?"),
                      ("email", r"e-?mail|correo|\bcarta\b"), ("guion", r"guion|podcast|\bvideo"),
                      ("articulo", r"articulo|blog|\bpost\b|newsletter")):
        if re.search(pat, t):
            return tipo
    return "generico"


def _tipo_diseno(t: str) -> str:
    for tipo, pat in (("landing", r"landing|pagina de venta|pagina web"), ("carrusel", r"carrusel|diapositiva|slides?"),
                      ("infografia", r"infografia")):
        if re.search(pat, t):
            return tipo
    return "generico"


def _diapositivas(t: str) -> int:
    m = re.search(r"(\d{1,2})\s*(diapositivas?|slides?|laminas?)", t)
    return max(2, min(int(m.group(1)), 10)) if m else 5


_VACIAS = set(normalizar("""investiga busca buscar crea escribe redacta disena haz hazme quiero necesito para por con sin sobre
de del la las el los un una unos unas y o e en a al que mi tu su sus lo le se es son me te nos como mas muy este esta estos
estas escribir disenar investigar crear dame ayudame favor""").split())


def consulta_busqueda(encargo: str) -> str:
    """Consulta de búsqueda determinista: las primeras 8 palabras con contenido del encargo."""
    palabras = [w for w in re.findall(r"[a-z0-9ñ]+", normalizar(encargo)) if w not in _VACIAS and len(w) > 2]
    return " ".join(palabras[:8])


def planificar(encargo: str, mini: bool = False) -> dict:
    t = normalizar(encargo)
    no_compat = [msg for pat, msg in NO_COMPATIBLES if re.search(pat, t)]
    investigar = bool(re.search(INVESTIGAR, t)) and not mini
    disenar = bool(re.search(DISENAR, t))
    escribir = bool(re.search(ESCRIBIR, t)) or disenar  # un diseño necesita textos
    nota = ""
    if not (investigar or escribir or disenar):
        escribir, nota = True, "No se reconoció qué pieza pedías: se ofrece una plantilla genérica."
    return {
        "investigar": investigar, "escribir": escribir, "disenar": disenar,
        "tipo_texto": _tipo_texto(t), "tipo_diseno": _tipo_diseno(t), "diapositivas": _diapositivas(t),
        "consulta": consulta_busqueda(encargo), "no_compatibles": no_compat, "nota": nota,
    }
