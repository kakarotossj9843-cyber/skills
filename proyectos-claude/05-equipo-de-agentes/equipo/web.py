"""Búsqueda web propia y barata: DuckDuckGo + lectura de páginas limpiada a texto corto, con caché en disco.

Así el modelo (Haiku) recibe unos cientos de caracteres útiles en vez de páginas enteras.
"""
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
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = Path(os.getenv("EQUIPO_CACHE", str(ROOT / "cache" / "web.json")))
CACHE_DIAS = float(os.getenv("EQUIPO_CACHE_DIAS", "7"))
PAGE_CHARS = int(os.getenv("EQUIPO_PAGINA_CHARS", "2500"))   # texto que se queda de cada página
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


def cache_get(kind: str, value: str) -> str | None:
    e = _load().get(_key(kind, value))
    if e and time.time() - e["t"] < CACHE_DIAS * 86400:
        return e["v"]
    return None


def cache_set(kind: str, value: str, result: str) -> None:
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


# ---------- HTML → texto ----------
class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "nav", "footer", "header", "form", "aside", "iframe"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_a_texto(html: str, limite: int = PAGE_CHARS) -> str:
    p = _Text()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001  (HTML roto: nos quedamos con lo leído)
        pass
    lines = (re.sub(r"\s+", " ", ln).strip() for ln in "".join(p.out).splitlines())
    lines = [ln for ln in lines if len(ln) > 40]  # fuera menús, botones y frases sueltas
    text = "\n".join(dict.fromkeys(lines))         # sin líneas repetidas
    return text[:limite] + ("…" if len(text) > limite else "")


# ---------- herramientas ----------
_RESULT = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>', re.S)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).replace("&amp;", "&").replace("&quot;", '"').replace("&#x27;", "'").strip()


def buscar(consulta: str, n: int = 5) -> str:
    """Busca en DuckDuckGo; devuelve título, enlace y extracto de cada resultado."""
    consulta = consulta.strip()[:200]
    if not consulta:
        return "Error: consulta vacía"
    hit = cache_get("q", consulta)
    if hit:
        return hit
    try:
        html, _ = _get("https://html.duckduckgo.com/html/", data=urllib.parse.urlencode({"q": consulta}).encode())
    except (urllib.error.URLError, ValueError, OSError) as e:
        return f"Error de búsqueda: {e}"
    items = []
    for href, title, snip in _RESULT.findall(html):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        url = q.get("uddg", [href])[0]
        if url.startswith("http"):
            items.append(f"- {_clean(title)}\n  {url}\n  {_clean(snip)[:300]}")
        if len(items) >= n:
            break
    if not items:
        return "Sin resultados (o el buscador bloqueó la petición). Prueba otra consulta."
    result = "\n".join(items)
    cache_set("q", consulta, result)
    return result


def leer(url: str) -> str:
    """Descarga una página y devuelve solo su texto útil (recortado)."""
    url = url.strip()
    hit = cache_get("u", url)
    if hit:
        return hit
    try:
        body, ctype = _get(url)
    except (urllib.error.URLError, ValueError, OSError) as e:
        return f"Error al leer la página: {e}"
    text = body[:PAGE_CHARS] if ctype in ("text/plain", "application/json") else html_a_texto(body)
    result = text or "La página no tiene texto útil."
    cache_set("u", url, result)
    return result
