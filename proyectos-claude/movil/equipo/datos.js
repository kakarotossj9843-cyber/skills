/* Equipo de agentes — versión móvil: el jefe y sus 4 subagentes trabajan desde el teléfono.
 * Reproduce la API del servidor (equipo/server.py + team.py + job.py). */
(function () {
  const { Store } = window.Movil;
  const AGENTS = ['jefe', 'busca', 'escribe', 'disena', 'revisa'];
  const EXT = ['.md', '.txt', '.html', '.svg', '.css', '.json', '.csv'];
  let JOBS = Store.load('equipo-trabajos', {});
  const active = new Set();
  const CANCEL = new Set();
  class Cancelado extends Error {}
  // Modo ahorro (activado por defecto): Menos tokens = menos gasto y menos esperas en los planes gratuitos.
  const eco = () => Store.load('equipo-eco', true) !== false;
  const setEco = (v) => Store.save('equipo-eco', !!v);
  const WEB_ECO = [{ type: 'web_search_20260209', name: 'web_search', max_uses: 1 },
                   { type: 'web_fetch_20260209', name: 'web_fetch', max_uses: 1, max_content_tokens: 3000 }];
  const cfgNow = () => eco()
    ? { eco: true, maxOut: 8000, maxRead: 6000, maxResult: 600, subTurns: 8, bossTurns: 6, effort: 'low', cap: 100000, web: WEB_ECO }
    : { eco: false, maxOut: 16000, maxRead: 40000, maxResult: 4000, subTurns: 20, bossTurns: 18, effort: null, cap: 0, web: Claude.WEB_TOOLS };
  const ECO_SUB = '\n\nMODO AHORRO: sé breve. Archivos concisos (lo justo para cumplir el encargo), sin repetir contenido, no releas archivos innecesariamente y termina con un informe de máximo 3 líneas. Si creas HTML: CSS compacto, sin comentarios y sin repetir estilos.';
  const ECO_JEFE = '\n\nMODO AHORRO: usa el MÍNIMO de subagentes y de llamadas. Encargos cortos y concretos. Solo llama a `revisa` si el encargo es importante o lo pide; no hagas rondas de correcciones. Entrega en cuanto tengas el resultado.';
  /** Se llama entre pasos: corta el trabajo si lo han cancelado o se pasó del tope de tokens. */
  function check(j, cfg) {
    if (!CANCEL.has(j.id) && cfg.cap && j.uso.entrada + j.uso.salida >= cfg.cap) { CANCEL.add(j.id); j._razon = `Tope de ${cfg.cap / 1000}K tokens alcanzado (modo ahorro)`; }
    if (CANCEL.has(j.id)) throw new Cancelado(j._razon || 'Cancelado por el usuario');
  }
  let saveTimer = null;
  const flush = () => {
    clearTimeout(saveTimer); saveTimer = null;
    const ids = Object.keys(JOBS).sort().reverse();
    for (const id of ids.slice(8)) delete JOBS[id];       // guarda los 8 últimos (el almacenamiento del móvil es limitado)
    Store.save('equipo-trabajos', JOBS);
  };
  const save = () => { if (!saveTimer) saveTimer = setTimeout(flush, 400); };   // agrupa escrituras: antes se reescribía todo en cada evento
  addEventListener('pagehide', flush);
  // Trabajos que quedaron a medias al cerrar la app
  for (const j of Object.values(JOBS)) if (j.estado === 'trabajando') {
    j.estado = 'error'; j.error = 'Se interrumpió (se cerró la app mientras trabajaba)';
    for (const a of Object.values(j.agentes)) if (a.estado === 'trabajando') a.estado = 'libre';
  }
  save();

  const SUB = {
    busca: { nombre: 'Busca', web: true, system: 'Eres «Busca», el investigador del equipo. Buscas en internet información actual y fiable, contrastas fuentes y nunca inventas. ' +
      'Guarda tu investigación en un archivo .md (con enlaces) con guardar_archivo y termina con un resumen de 3-6 líneas y el nombre del archivo.' },
    escribe: { nombre: 'Escribe', web: false, system: 'Eres «Escribe», el redactor del equipo. Escribes textos claros, persuasivos y sin relleno, en el idioma y tono del encargo. ' +
      'Lee primero los archivos que te indiquen. Guarda tu trabajo con guardar_archivo (.md) y termina diciendo qué archivo has creado y qué contiene.' },
    disena: { nombre: 'Diseña', web: false, system: 'Eres «Diseña», el diseñador del equipo. Creas piezas visuales como archivos HTML autocontenidos (CSS en <style>, SIN JavaScript, ' +
      'sin imágenes externas: usa SVG inline, degradados y tipografía del sistema). Diseño moderno, buen contraste y pensado para verse en el móvil. ' +
      'Usa los textos que te indiquen tal cual. Guarda con guardar_archivo (.html o .svg) y termina diciendo qué archivo has creado.' },
    revisa: { nombre: 'Revisa', web: false, system: 'Eres «Revisa», el control de calidad. Lees los archivos indicados y los compruebas contra el encargo: errores, datos sin fuente, ' +
      'ortografía, tono, claridad, que el diseño use los textos correctos y sea legible. Responde SIEMPRE empezando por «VEREDICTO: APROBADO» o «VEREDICTO: CAMBIOS», ' +
      'seguido de una lista corta y concreta de cambios (archivo y qué cambiar). Exigente pero justo.' },
  };
  const JEFE = `Eres «El jefe»: diriges un equipo de 4 subagentes para cumplir el encargo del usuario con calidad profesional.

Tu equipo:
- busca: investiga en internet y guarda la investigación en .md
- escribe: redacta textos y los guarda en .md
- disena: crea piezas visuales como HTML/SVG autocontenido (landing, carrusel, infografía, post)
- revisa: control de calidad; responde VEREDICTO: APROBADO o VEREDICTO: CAMBIOS

Cómo trabajas:
1. Divide el encargo en tareas. Usa \`delegar\` con varias tareas a la vez cuando sean independientes (van en paralelo).
2. Cada subagente empieza de cero: dale TODO el contexto (objetivo, público, tono, idioma, formato, nombres exactos de archivos a leer y crear).
3. Antes de entregar, manda SIEMPRE el resultado a \`revisa\`. Si pide cambios, delega las correcciones y vuelve a revisar (máximo 2 rondas).
4. Termina llamando a \`entregar\` con un resumen y la lista de archivos finales. Tú planificas y decides; no hagas el trabajo de los especialistas.
5. Mensajes al usuario en español y breves.`;

  function newJob(encargo) {
    const d = new Date(), id = d.toISOString().replace(/[-:T]/g, '').slice(0, 14) + '-' + Math.random().toString(16).slice(2, 6);
    JOBS[id] = { id, encargo, estado: 'trabajando', creado: d.toISOString(), fin: null, resumen: null, entregables: [], error: null,
      agentes: Object.fromEntries(AGENTS.map((a) => [a, { estado: 'libre', tarea: '', trabajos: 0 }])), eventos: [], uso: { entrada: 0, salida: 0 }, archivos: {} };
    save(); return JOBS[id];
  }
  const ev = (j, agente, tipo, texto) => { j.eventos.push({ t: Date.now() / 1000, agente, tipo, texto: String(texto).slice(0, 600) }); save(); };
  function setAgent(j, a, estado, tarea) { const x = j.agentes[a]; x.estado = estado; if (tarea) x.tarea = tarea.slice(0, 200); if (estado === 'trabajando') x.trabajos++; save(); }
  const usage = (j, m) => { if (m.usage) { j.uso.entrada += (m.usage.input_tokens || 0) + (m.usage.cache_read_input_tokens || 0); j.uso.salida += m.usage.output_tokens || 0; } };
  function checkName(n) {
    n = String(n || '').trim().replace(/^[/\\]+/, '');
    if (!n || n.split('/').some((x) => x === '..')) throw new Error('Nombre no permitido');
    if (!EXT.some((e) => n.toLowerCase().endsWith(e))) throw new Error('Extensión no permitida. Usa: ' + EXT.join(', '));
    return n;
  }
  function fileTools(j, canWrite, cfg) {
    const tools = [
      { name: 'listar_archivos', description: 'Lista los archivos del trabajo.', input_schema: { type: 'object', properties: {} } },
      { name: 'leer_archivo', description: 'Lee un archivo del trabajo.', input_schema: { type: 'object', properties: { nombre: { type: 'string' } }, required: ['nombre'] } },
    ];
    const handlers = {
      listar_archivos: () => Object.keys(j.archivos).sort(),
      leer_archivo: (i) => { const n = checkName(i.nombre); if (!(n in j.archivos)) return 'No existe. Archivos: ' + Object.keys(j.archivos).join(', '); const t = j.archivos[n]; return t.length <= cfg.maxRead ? t : t.slice(0, cfg.maxRead) + `\n[...recortado: el archivo tiene ${t.length} caracteres]`; },
    };
    if (canWrite) {
      tools.push({ name: 'guardar_archivo', description: 'Crea o reemplaza un archivo del trabajo (.md, .html, .svg, .txt, .json, .csv, .css).',
        input_schema: { type: 'object', properties: { nombre: { type: 'string' }, contenido: { type: 'string' } }, required: ['nombre', 'contenido'] } });
      handlers.guardar_archivo = (i) => {
        const nombre = i.nombre ?? i.name ?? i.archivo ?? i.filename ?? i.file, cont = i.contenido ?? i.content ?? i.texto ?? i.html ?? i.text ?? i.code;
        if (typeof cont !== 'string' || !cont.trim()) throw new Error('Falta el parámetro «contenido» (texto completo del archivo). Llama de nuevo a guardar_archivo con nombre y contenido.');
        const n = checkName(nombre); j.archivos[n] = cont; save(); return 'Guardado: ' + n;
      };
    }
    return { tools, handlers };
  }
  function describe(b) {
    const i = b.input || {};
    if (b.type === 'server_tool_use') return b.name === 'web_search' ? '🔎 ' + (i.query || '') : '🌐 ' + (i.url || '');
    if (b.type === 'tool_use' && b.name === 'guardar_archivo') return '💾 ' + (i.nombre ?? i.name ?? i.archivo ?? i.filename ?? i.file ?? '(sin nombre)');
    if (b.type === 'tool_use' && b.name === 'leer_archivo') return '📖 ' + i.nombre;
    return null;
  }

  /** Si el agente dejó su trabajo en el chat, lo guarda como archivo (HTML si hay código HTML, si no Markdown). */
  function rescatar(j, key, texto) {
    texto = String(texto || '').trim();
    if (texto.length < 80) return null;
    const m = texto.match(/```(?:html|svg)?\s*\n([\s\S]*?<\/(?:html|svg|div|body|style)>[\s\S]*?)```/i) || texto.match(/(<!doctype html[\s\S]*<\/html>|<svg[\s\S]*<\/svg>)/i);
    const html = m ? (m[1] || m[0]).trim() : null;
    let nombre = (html ? 'resultado-' : 'texto-') + key + (html ? (/^<svg/i.test(html) ? '.svg' : '.html') : '.md'), n = 2;
    while (nombre in j.archivos) nombre = nombre.replace(/(-\d+)?(\.\w+)$/, '-' + n++ + '$2');
    j.archivos[nombre] = html || texto; save();
    return nombre;
  }

  async function runSub(j, key, tarea, cfg) {
    const spec = SUB[key];
    setAgent(j, key, 'trabajando', tarea); ev(j, key, 'inicio', tarea);
    try {
      const ft = fileTools(j, key !== 'revisa', cfg);
      let saved = 0;
      if (ft.handlers.guardar_archivo) { const orig = ft.handlers.guardar_archivo; ft.handlers.guardar_archivo = (i) => { const r = orig(i); saved++; return r; }; }
      const sys = spec.system + '\n\nEncargo original del usuario (contexto): ' + j.encargo + (cfg.eco ? ECO_SUB : '');
      const base = { effort: cfg.effort || 'medium', max_tokens: cfg.maxOut, check: () => check(j, cfg), tools: ft.tools.concat(spec.web ? cfg.web : []), handlers: ft.handlers,
        onStep: (m) => { usage(j, m); for (const b of m.content || []) { const d = describe(b); if (d) ev(j, key, 'accion', d); } } };
      let r = await Claude.run(Object.assign({}, base, { system: sys, maxTurns: cfg.subTurns, messages: [{ role: 'user', content: tarea }] }));
      let texto = r.text;
      if (key !== 'revisa' && !saved) {
        // Muchos modelos escriben el trabajo en el chat en vez de guardarlo: se les insiste una vez y, si no, se guarda su texto.
        ev(j, key, 'accion', '↻ No guardó ningún archivo: se le pide que lo guarde');
        r = await Claude.run(Object.assign({}, base, { system: sys, maxTurns: 4, messages: r.messages.concat([{ role: 'user',
          content: 'NO has guardado ningún archivo, así que tu trabajo se pierde. Guárdalo AHORA llamando a la herramienta guardar_archivo (contenido completo y compacto, no lo escribas en el chat).' }]) }));
        texto = r.text || texto;
      }
      if (key !== 'revisa' && !saved) {
        const rescatado = rescatar(j, key, texto);
        if (!rescatado) throw new Error('No produjo ningún archivo. Prueba con otro modelo (✳ IA) o con un encargo más corto.');
        ev(j, key, 'accion', '💾 ' + rescatado + ' (guardado automáticamente a partir de su respuesta)');
        texto = 'Trabajo guardado en ' + rescatado + '. ' + (texto || '').slice(0, 200);
      }
      const out = texto || 'Hecho.';
      ev(j, key, 'resultado', out); setAgent(j, key, 'hecho');
      return out.length > cfg.maxResult ? out.slice(0, cfg.maxResult) + ' [...recortado; lee los archivos para ver el detalle]' : out;
    } catch (e) {
      if (e instanceof Cancelado) { ev(j, key, 'error', e.message); setAgent(j, key, 'libre'); return 'CANCELADO: ' + e.message; }
      ev(j, key, 'error', e.message); setAgent(j, key, 'error');
      return 'ERROR de ' + spec.nombre + ': ' + e.message;
    }
  }

  async function runJob(j) {
    active.add(j.id);
    const cfg = cfgNow();
    let delivered = null;
    const ft = fileTools(j, false, cfg);
    const tools = [
      { name: 'delegar', description: 'Encarga tareas a los subagentes. Las de la lista se ejecutan EN PARALELO; si una depende de otra, delégala después. Devuelve el resultado de cada uno.',
        input_schema: { type: 'object', required: ['tareas'], properties: { tareas: { type: 'array', items: { type: 'object', required: ['subagente', 'tarea'],
          properties: { subagente: { type: 'string', enum: ['busca', 'escribe', 'disena', 'revisa'] }, tarea: { type: 'string', description: 'autosuficiente: objetivo, contexto, formato y nombres de archivos' } } } } } } },
      { name: 'entregar', description: 'Entrega el trabajo terminado. Solo cuando Revisa lo haya aprobado (o tras 2 rondas).',
        input_schema: { type: 'object', required: ['resumen', 'archivos'], properties: { resumen: { type: 'string', description: 'máx. 8 líneas' }, archivos: { type: 'array', items: { type: 'string' } } } } },
      ...ft.tools,
    ];
    const handlers = Object.assign({}, ft.handlers, {
      delegar: async (i) => {
        check(j, cfg);
        const validas = (i.tareas || []).filter((t) => SUB[t.subagente]);
        const avisos = (i.tareas || []).filter((t) => !SUB[t.subagente]).map((t) => `AVISO: subagente desconocido «${t.subagente}» (usa busca, escribe, disena o revisa); tarea ignorada.`);
        if (validas.length > 6) avisos.push(`AVISO: máximo 6 tareas por llamada; se ignoran ${validas.length - 6}. Pídelas en otra llamada.`);
        const tareas = validas.slice(0, 6);
        if (!tareas.length) return avisos.join('\n') || 'No se indicó ninguna tarea.';
        tareas.forEach((t) => ev(j, 'jefe', 'delega', `→ ${SUB[t.subagente].nombre}: ${t.tarea}`));
        let res;
        if (Claude.isFree()) { res = []; for (const t of tareas) res.push(await runSub(j, t.subagente, t.tarea, cfg)); }   // IAs gratuitas: de una en una, o se pasan del límite por minuto
        else res = await Promise.all(tareas.map((t) => runSub(j, t.subagente, t.tarea, cfg)));
        return avisos.concat(tareas.map((t, k) => `## ${SUB[t.subagente].nombre}\n${res[k]}`)).join('\n\n');
      },
      entregar: (i) => {
        const files = (i.archivos || []).filter((f) => f in j.archivos);
        delivered = { resumen: i.resumen, archivos: files.length ? files : Object.keys(j.archivos).sort() };
        ev(j, 'jefe', 'entrega', i.resumen); return 'Entregado. Termina aquí con una frase.';
      },
    });
    setAgent(j, 'jefe', 'trabajando', 'Planificando el encargo'); ev(j, 'jefe', 'inicio', j.encargo);
    try {
      await Claude.run({ system: JEFE + (cfg.eco ? ECO_JEFE : ''), effort: cfg.effort || 'high', maxTurns: cfg.bossTurns, max_tokens: cfg.maxOut, check: () => check(j, cfg), done: () => !!delivered, tools, handlers, messages: [{ role: 'user', content: j.encargo }],
        onStep: (m) => { usage(j, m); const t = Claude.textOf(m); if (t) ev(j, 'jefe', 'mensaje', t); } });
      setAgent(j, 'jefe', 'hecho');
      Object.assign(j, { estado: 'hecho', fin: new Date().toISOString(),
        resumen: delivered ? delivered.resumen : 'El equipo terminó sin una entrega formal. Revisa los archivos.',
        entregables: delivered ? delivered.archivos : Object.keys(j.archivos).sort() });
    } catch (e) {
      if (e instanceof Cancelado) {
        ev(j, 'jefe', 'error', e.message); setAgent(j, 'jefe', 'libre');
        Object.assign(j, { estado: 'cancelado', fin: new Date().toISOString(), resumen: `Trabajo detenido: ${e.message}. Los archivos que ya se habían creado siguen disponibles.`, entregables: Object.keys(j.archivos).sort() });
        return;
      }
      ev(j, 'jefe', 'error', e.message); setAgent(j, 'jefe', 'error');
      Object.assign(j, { estado: 'error', error: e.message, fin: new Date().toISOString(), entregables: Object.keys(j.archivos).sort() });
    } finally {
      for (const a of Object.values(j.agentes)) if (a.estado === 'trabajando') a.estado = 'libre';
      flush(); active.delete(j.id); CANCEL.delete(j.id); delete j._razon;
    }
  }

  async function handle(path, opts = {}) {
    const method = (opts.method || 'GET').toUpperCase();
    const [route, query] = path.replace(/^api\//, '').split('?');
    const p = route.split('/');
    if (p[0] === 'trabajos' && !p[1] && method === 'POST') {
      const enc = String(JSON.parse(opts.body).encargo || '').trim();
      if (enc.length < 5) throw new Error('Describe un poco más el encargo');
      if (active.size >= 1) throw new Error('El equipo ya está con un trabajo; espera a que termine');
      const j = newJob(enc); runJob(j); return { id: j.id };
    }
    if (p[0] === 'trabajos' && !p[1]) return Object.values(JOBS).sort((a, b) => b.id.localeCompare(a.id)).map((j) => ({ id: j.id, encargo: j.encargo, estado: j.estado, creado: j.creado }));
    if (p[0] === 'trabajos' && p[1] && p[2] === 'cancelar' && method === 'POST') {
      if (!active.has(p[1])) throw new Error('Ese trabajo no está en marcha');
      CANCEL.add(p[1]); return { ok: true };
    }
    if (p[0] === 'trabajos' && p[1] && !p[2]) {
      const j = JOBS[p[1]]; if (!j) throw new Error('No existe');
      const desde = +(new URLSearchParams(query || '').get('desde') || 0);
      return Object.assign({}, j, { total_eventos: j.eventos.length, eventos: j.eventos.slice(desde), archivos: Object.keys(j.archivos).sort() });
    }
    if (p[0] === 'trabajos' && p[2] === 'archivos') {
      const j = JOBS[p[1]], n = decodeURIComponent(p.slice(3).join('/'));
      if (!j || !(n in j.archivos)) throw new Error('No existe');
      return j.archivos[n];
    }
    throw new Error('Ruta desconocida: ' + path);
  }
  window.EquipoLocal = { handle, eco, setEco };
})();
