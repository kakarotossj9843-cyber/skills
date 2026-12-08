"""Motor de investigación: Claude busca en Internet en cada consulta y devuelve precios con enlaces.

Principios:
  * La búsqueda es en vivo (herramientas web_search y web_fetch que ejecuta Anthropic).
  * Cada precio aceptado debe tener un enlace que ha aparecido en la investigación de ESTA consulta.
    Si el modelo inventa un enlace o no aparece en lo consultado, el precio se descarta.
  * El precio por kilo/litro lo calcula el código, no el modelo.
  * La fecha de consulta la pone el servidor, no el modelo.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..core.units import NotComparable, canonical_unit, price_per_base_unit

MODEL = "claude-opus-5-5"
WEB_TOOLS = [
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 8},
    {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 6},
]

SYSTEM = """Eres un investigador de precios en Internet para Perú. Usa las herramientas de búsqueda y lectura de páginas
en CADA consulta: no respondas de memoria.

Reglas:
- Busca en páginas de supermercados, tiendas, mercados, municipalidades y portales oficiales del Perú.
- Abre la página del producto para leer el precio real; no te quedes con el texto del buscador si no muestra el precio.
- Confirma que el producto corresponde a lo pedido (misma variedad, presentación y cantidad).
- Distingue: precio normal, promoción/oferta, precio online, precio en tienda (si la página lo indica).
- Si una página no muestra precio, o no puedes leerla, NO lo incluyas: anótalo en "fuentes_sin_precio".
- Nunca inventes precios, tiendas, disponibilidad ni enlaces. Usa sólo enlaces que hayas abierto o visto en la búsqueda.
- Para trámites: busca la página oficial de la entidad. No mezcles trámites distintos.

Responde ÚNICAMENTE con un objeto JSON con esta forma:
{"resultados": [{"establecimiento": str, "producto_en_fuente": str, "precio": number, "moneda": "PEN",
  "cantidad": number, "unidad": str, "tipo_precio": "normal|promocion|online|tienda|no_confirmado",
  "disponibilidad": "disponible|agotado|no_informa", "cobertura": str, "enlace": str, "nota": str}],
 "fuentes_sin_precio": [str], "no_encontrado": str|null}"""


@dataclass
class Offer:
    establecimiento: str
    producto_en_fuente: str
    precio: float
    moneda: str
    cantidad: float
    unidad: str
    tipo_precio: str
    disponibilidad: str
    cobertura: str
    enlace: str
    nota: str
    consultado_en: str
    precio_por_unidad: float | None = None
    base: str | None = None
    comparable_nota: str | None = None


@dataclass
class Investigation:
    consulta: str
    consultado_en: str
    ofertas: list[Offer] = field(default_factory=list)
    descartadas: list[dict] = field(default_factory=list)
    fuentes_consultadas: list[str] = field(default_factory=list)
    fuentes_sin_precio: list[str] = field(default_factory=list)
    no_encontrado: str | None = None


def _norm_url(u: str) -> str:
    return u.strip().rstrip("/").lower()


def urls_seen(content: list[Any]) -> set[str]:
    """Todos los enlaces que aparecen en los resultados de búsqueda y lectura de esta consulta."""
    seen: set[str] = set()

    def walk(node: Any, in_result: bool) -> None:
        if isinstance(node, dict):
            t = str(node.get("type", ""))
            res = in_result or t.endswith("tool_result")
            if res and isinstance(node.get("url"), str):
                seen.add(_norm_url(node["url"]))
            for v in node.values():
                walk(v, res)
        elif isinstance(node, list):
            for v in node:
                walk(v, in_result)

    walk(content, False)
    return seen


def _text_of(content: list[Any]) -> str:
    parts = []
    for b in content:
        t = b.get("type") if isinstance(b, dict) else getattr(b, "type", None)
        if t == "text":
            parts.append(b.get("text") if isinstance(b, dict) else b.text)
    return "\n".join(parts).strip()


def _blocks_to_dicts(content: list[Any]) -> list[Any]:
    out = []
    for b in content:
        if isinstance(b, dict):
            out.append(b)
        elif hasattr(b, "model_dump"):
            out.append(b.model_dump())
        else:
            out.append(vars(b))
    return out


def verify(payload: dict, seen: set[str], consulta: str, now: datetime | None = None) -> Investigation:
    """Aplica las reglas de veracidad a la respuesta del modelo. Pura: se puede probar sin red."""
    now = now or datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    inv = Investigation(consulta=consulta, consultado_en=stamp,
                        fuentes_consultadas=sorted(seen), fuentes_sin_precio=list(payload.get("fuentes_sin_precio") or []),
                        no_encontrado=payload.get("no_encontrado"))
    for item in payload.get("resultados") or []:
        motivo = None
        try:
            precio = float(item.get("precio"))
            cantidad = float(item.get("cantidad"))
        except (TypeError, ValueError):
            motivo = "precio o cantidad no numéricos"
        url = str(item.get("enlace") or "")
        if motivo is None and _norm_url(url) not in seen:
            motivo = "el enlace no apareció en la investigación de esta consulta"
        if motivo is None and not (precio > 0 and cantidad > 0):
            motivo = "precio o cantidad no válidos"
        if motivo is None and not str(item.get("establecimiento") or "").strip():
            motivo = "sin establecimiento"
        if motivo is None and item.get("moneda", "PEN") != "PEN":
            motivo = "moneda distinta de PEN"
        if motivo:
            inv.descartadas.append({"motivo": motivo, "dato": item})
            continue
        offer = Offer(
            establecimiento=str(item["establecimiento"]).strip(), producto_en_fuente=str(item.get("producto_en_fuente", "")).strip(),
            precio=precio, moneda="PEN", cantidad=cantidad, unidad=str(item.get("unidad", "")), tipo_precio=str(item.get("tipo_precio", "no_confirmado")),
            disponibilidad=str(item.get("disponibilidad", "no_informa")), cobertura=str(item.get("cobertura", "nacional")),
            enlace=url, nota=str(item.get("nota", "")), consultado_en=stamp,
        )
        try:
            per, dim, label = price_per_base_unit(precio, cantidad, canonical_unit(offer.unidad))
            offer.precio_por_unidad, offer.base = round(per, 2), label
        except NotComparable as e:
            offer.comparable_nota = f"no comparable: {e}"
        inv.ofertas.append(offer)
    inv.ofertas.sort(key=lambda o: (o.precio_por_unidad is None, o.precio_por_unidad or 0, o.precio))
    return inv


def _json_from_text(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("la respuesta no contiene JSON")
    return json.loads(text[a:b + 1])


def investigate(consulta: str, client=None, now: datetime | None = None) -> Investigation:
    """Ejecuta una investigación en vivo en Internet. Requiere ANTHROPIC_API_KEY (o cliente inyectado)."""
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    messages = [{"role": "user", "content": f"Consulta: {consulta}\nInvestiga en Internet ahora y devuelve el JSON."}]
    seen: set[str] = set()
    last = None
    for _ in range(12):  # rondas de herramientas, con tope
        resp = client.beta.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=WEB_TOOLS,
                                           output_config={"effort": "medium"}, messages=messages)
        content = _blocks_to_dicts(resp.content)
        seen |= urls_seen(content)
        last = resp
        if resp.stop_reason == "refusal":
            raise RuntimeError("la IA no puede investigar esta consulta")
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": content})
            continue
        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": content})
            continue
        break
    payload = _json_from_text(_text_of(_blocks_to_dicts(last.content)))
    return verify(payload, seen, consulta, now=now)
