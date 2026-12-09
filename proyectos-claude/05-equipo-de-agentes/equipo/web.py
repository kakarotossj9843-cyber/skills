"""Búsqueda web normal (DuckDuckGo, sin IA) con caché en disco. Es lo único del proyecto que sale a internet."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = Path(os.getenv("EQUIPO_CACHE", str(ROOT / "cache" / "web.json")))
CACHE_DIAS = float(os.getenv("EQUIPO_CACHE_DIAS", "7"))
MAX_BYTES = 400_000
UA = "Mozilla/5.0 (compatible; EquipoDeAgentes/2.0)"


# ---------- caché ----------
def _key(kind: str, value: str) -> str:
    return hashlib.sha256(f"{kind}|{' '.join(value.lower().split())}".encode()).hexdigest()[:24]


def _load() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def cache_get(kind: str, value: str):
    e = _load().get(_key(kind, value))
    if e and time.time() - e["t"] < CACHE_DIAS * 86400:
        return e["v"]
    return None


def cache_set(kind: str, value: str, result) -> None:
    data = _load()
    now = time.time()
    data = {k: v for k, v in data.items() if now - v["t"] < CACHE_DIAS * 86400}  # limpia lo caducado
    data[_key(kind, value)] = {"t": now, "v": result}
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE_FILE)


# ---------- red (solo http/https a IPs públicas) ----------
def _check_url(url: str) -> None:
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Solo se admiten enlaces http/https")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise ValueError(f"No se encuentra el sitio: {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError("Dirección no permitida (red privada o local)")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SafeRedirect)


def _get(url: str, data: bytes | None = None) -> tuple[str, str]:
    _check_url(url)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Language": "es,en;q=0.8"})
    with _opener.open(req, timeout=12) as r:
        ctype = r.headers.get_content_type()
        if not (ctype.startswith("text/") or ctype in ("application/xhtml+xml", "application/json")):
            raise ValueError(f"Tipo de contenido no admitido ({ctype})")
        raw = r.read(MAX_BYTES)
        charset = r.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace"), ctype


# ---------- búsqueda ----------
class BusquedaError(RuntimeError):
    """La búsqueda no está disponible (sin red, bloqueada, sin resultados…)."""


_RESULT = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>', re.S)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).replace("&amp;", "&").replace("&quot;", '"').replace("&#x27;", "'").strip()


def buscar(consulta: str, n: int = 5) -> list[dict]:
    """Búsqueda web NORMAL en DuckDuckGo (HTML, sin IA). Devuelve [{titulo, url, extracto}] o lanza BusquedaError."""
    consulta = consulta.strip()[:200]
    if not consulta:
        raise BusquedaError("consulta vacía")
    hit = cache_get("q", consulta)
    if hit:
        return hit
    try:
        html, _ = _get("https://html.duckduckgo.com/html/", data=urllib.parse.urlencode({"q": consulta}).encode())
    except (urllib.error.URLError, ValueError, OSError) as e:
        raise BusquedaError(f"sin acceso al buscador ({e})") from e
    items = []
    for href, title, snip in _RESULT.findall(html):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        url = q.get("uddg", [href])[0]
        if url.startswith("http"):
            items.append({"titulo": _clean(title), "url": url, "extracto": _clean(snip)[:300]})
        if len(items) >= n:
            break
    if not items:
        raise BusquedaError("el buscador no devolvió resultados (o bloqueó la petición)")
    cache_set("q", consulta, items)
    return items
