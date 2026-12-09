# 👑 Proyecto 5/5 — Equipo de agentes

Un **jefe** y cuatro **subagentes** especialistas. Tú le das un encargo al jefe; él lo divide, lo reparte
(los subagentes trabajan **a la vez**), lo manda a revisión y te entrega el resultado. Es como tener empleados.

| Agente | Qué hace | Herramientas |
|---|---|---|
| 👑 **El jefe** | planifica, delega, decide y entrega | delegar (en paralelo), leer archivos, entregar |
| 🔎 **Busca** | investiga en internet con fuentes | búsqueda web, leer webs, guardar archivos |
| ✍️ **Escribe** | redacta textos (copys, artículos, guiones, emails) | leer/guardar archivos |
| 🎨 **Diseña** | crea piezas visuales en HTML/SVG (landing, carrusel, infografía) | leer/guardar archivos |
| ✅ **Revisa** | control de calidad: «APROBADO» o lista de cambios | leer archivos |

El jefe siempre pasa el trabajo por **Revisa** y, si pide cambios, lo corrige (máx. 2 rondas).

![Equipo de agentes](captura.png)

## Instalación y uso

```bash
cd 05-equipo-de-agentes
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # opcional si ya tienes la clave en proyectos-claude/.env

uvicorn equipo.server:app --port 8004     # web → http://localhost:8004
python -m equipo "Crea una landing para mi curso de IA"   # o desde la terminal
```

En la web ves el organigrama en directo (qué agente trabaja y en qué), el registro de actividad y los
entregables con vista previa. Cada trabajo se guarda en `trabajos/<id>/archivos/`.

Ideas de encargos:
- «Investiga las 5 tendencias de IA de este mes, escribe un artículo de 800 palabras y diseña una infografía.»
- «Landing para mi curso de 97 €: investiga la competencia, escribe los textos y diséñala.»
- «Carrusel de Instagram de 6 diapositivas con consejos para usar Claude en el trabajo.»

**⚡ Modo mini:** marca la casilla en la web (o `python -m equipo --mini "…"`) para encargos simples: solo
trabajan Escribe y Diseña, sin investigación ni revisión y con menos vueltas. Cuesta bastante menos; úsalo
cuando no necesites datos de internet ni segunda opinión.

**Cómo trabaja ahora (v2, por defecto):** los 4 agentes siguen haciendo su parte, pero con un proceso fijo y
barato: el jefe hace un plan en **una** llamada → Busca → Escribe → Diseña → Revisa → una ronda de correcciones
si hace falta → entrega. Cada agente recibe el trabajo del anterior dentro de su encargo (no gasta turnos leyendo
archivos), responde una sola vez (el código guarda su respuesta) y el resumen final lo compone el código.
Si prefieres el jefe que decide libremente con herramientas (más flexible y más caro): `EQUIPO_JEFE=agente`.

## Seguridad

- Los agentes solo pueden leer y escribir dentro de la carpeta de su trabajo, y solo texto (.md, .html, .svg…).
- Las piezas HTML que crean se muestran aisladas (sin JavaScript ni acceso a la aplicación).
- **Modo ahorro (v2):** cada agente usa el modelo más barato que le sirve (Haiku para el jefe, Busca, Escribe y Revisa; Sonnet
  para Diseña), sin razonamiento extendido, con límites de salida por agente, el jefe sin leer
  archivos y los subagentes devolviéndole solo un resumen corto (el contenido va en los archivos). Hay un tope de
  tokens por trabajo (`EQUIPO_MAX_TOKENS`, 120 000 por defecto) y la web/`job.json` muestran el gasto por agente.
  La búsqueda web es propia (`equipo/web.py`): consulta DuckDuckGo, descarga las páginas, las reduce a unos
  2 500 caracteres de texto útil y guarda el resultado en `cache/web.json` durante 7 días, así que repetir un tema
  no vuelve a gastar. Solo accede a webs públicas (bloquea direcciones locales/privadas). Si prefieres las
  herramientas de búsqueda de Anthropic, pon `EQUIPO_BUSQUEDA=claude`. Pruebas: `python -m unittest discover -s tests`.
  Para más calidad, pon `claude-opus-5-5` en los modelos que quieras (ver `.env.example`).

## ¿Y sin servidor propio?

Esta versión corre en tu ordenador con la API de mensajes de Claude. Anthropic también ofrece **Managed Agents**
(beta), que aloja el bucle de los agentes y sus herramientas en la nube con equipos multiagente nativos; es una
alternativa si prefieres no mantener el servidor.
