# 👑 Proyecto 5/5 — Equipo de agentes (modo sin IA)

> **Esta versión no llama a ningún LLM ni a servicios de IA.** No necesita clave de API, no gasta tokens y funciona
> sin conexión (salvo la búsqueda web normal, que se puede desactivar). No genera contenido inteligente:
> **reparte el encargo con reglas locales y te devuelve plantillas editables**, y te dice con claridad qué no puede hacer.

| Agente | Qué hace en este modo | Qué NO hace |
|---|---|---|
| 👑 **El jefe** | Lee el encargo con reglas (palabras clave) y decide qué pasos hacen falta | No entiende el encargo: detecta palabras como «landing», «email», «investiga»… |
| 🔎 **Busca** | Búsqueda web **normal** en DuckDuckGo y lista los resultados (título, enlace, extracto) | No resume ni verifica. Sin acceso a internet, lo dice y deja notas para rellenar |
| ✍️ **Escribe** | Crea una plantilla Markdown según el tipo (artículo, email, guion, landing, carrusel, genérica) | No redacta nada: cada hueco es `[COMPLETAR: …]` |
| 🎨 **Diseña** | Crea una plantilla HTML válida (landing, carrusel, infografía, genérica), responsive y sin JavaScript | No diseña a medida ni genera imágenes |
| ✅ **Revisa** | Valida estructura: archivos no vacíos, HTML bien cerrado, sin scripts ni recursos externos, `lang`, viewport, campos por rellenar | No juzga calidad, ortografía, tono ni veracidad |

## Instalación y uso

```bash
cd 05-equipo-de-agentes
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # solo fastapi, uvicorn y python-dotenv

uvicorn equipo.server:app --port 8004    # web → http://localhost:8004
python -m equipo "Crea una landing para mi curso de IA"   # o desde la terminal (añade --mini)
```

La web y la terminal son las mismas de siempre. Cada trabajo se guarda en `trabajos/<id>/archivos/` con los mismos
archivos: `investigacion.md`, `textos.md` y `diseno.html` (solo los que el encargo necesite). Abre las plantillas,
sustituye cada `[COMPLETAR: …]` y listo.

## Tareas que no se pueden hacer sin un LLM

Si el encargo pide algo de esto, el equipo **no finge hacerlo**: lo avisa en el registro, en el resumen y en
`textos.md`, y te deja una plantilla para hacerlo a mano.

- Traducir textos · resumir o sintetizar · analizar o interpretar datos o textos
- Escribir código a medida · generar imágenes, logos, audio o música
- Redactar, diseñar a medida o revisar la calidad de lo escrito (el equipo solo da plantillas y valida estructura)

Las reglas son palabras clave (`equipo/reglas.py`): pueden fallar con encargos muy rebuscados. Si no reconocen nada,
ofrecen una plantilla genérica.

## Internet y privacidad

- Lo único que sale a internet es **una búsqueda en `html.duckduckgo.com`** (si el encargo pide investigar). Es una
  búsqueda web normal, sin IA. Se guarda 7 días en `cache/web.json`.
- Para que **nada** salga a internet: `EQUIPO_BUSQUEDA=off` en `.env`. Verás «Investigación NO disponible» y
  notas para rellenar. El modo mini (casilla ⚡) tampoco busca.
- El buscador puede bloquear peticiones automáticas o cambiar su HTML: en ese caso la investigación queda como no disponible.
- Los agentes solo escriben dentro de la carpeta del trabajo (.md, .html…). Las piezas HTML se muestran aisladas (sin JavaScript).
- Este proyecto no lee ni necesita ninguna clave. Si existe un `.env` en `proyectos-claude/` (con claves de otros
  proyectos), se carga como siempre, pero este código no las usa y no se modifica ni se borra.

## Configuración (`.env`, todo opcional)

`EQUIPO_BUSQUEDA` (`ddg` | `off`) · `EQUIPO_CACHE_DIAS` · `EQUIPO_MAX_TRABAJOS` · `EQUIPO_WEB_TOKEN`.
Se eliminaron las variables de modelos, `MAX_TOKENS`, `MODO_RAPIDO` y la dependencia `anthropic`.

## Pruebas

```bash
cd 05-equipo-de-agentes
pip install -r requirements.txt httpx     # httpx lo necesita el cliente de pruebas de FastAPI
python -m unittest discover -s tests -v
```

- `test_reglas.py` — planificación por reglas y tareas no compatibles.
- `test_plantillas_validar.py` — plantillas, escape del encargo y validadores de Markdown/HTML.
- `test_sin_llm.py` — **intercepta DNS y sockets** y comprueba que solo se intenta `html.duckduckgo.com` (y nada con
  `EQUIPO_BUSQUEDA=off` o en modo mini), que no hay SDK ni proveedores de IA en el código, la estructura de los
  trabajos, errores, la API web y la CLI. Las pruebas usan carpetas temporales: no tocan tus trabajos ni tu caché.

## Limitaciones

- Las plantillas no sustituyen al contenido: hay que rellenarlas a mano.
- La app móvil (`../movil/equipo`) es otra implementación en JavaScript, **sigue usando modelos** y no forma parte de este modo.
- `servidor.py`, `iniciar.py` y `render.yaml` (en `proyectos-claude/`) siguen pidiendo `ANTHROPIC_API_KEY` porque los
  proyectos 1-4 la necesitan; el 5 funciona igualmente sin ella.
