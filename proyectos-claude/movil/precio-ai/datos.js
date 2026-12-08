/* PRECIO PERÚ AI (móvil): Claude investiga la web en cada consulta y devuelve precios con enlaces.
 * Reglas de veracidad (mismas que el motor de Python):
 *  - Un precio sólo se acepta si su enlace apareció en la investigación de ESTA consulta.
 *  - El precio por kilo/litro lo calcula la app, no el modelo.
 *  - La fecha de consulta la pone la app. */
(function () {
  const { Store } = window.Movil;

  // ---------- unidades ----------
  const UNITS = { g: ['masa', 1], kg: ['masa', 1000], lb: ['masa', 453.592], t: ['masa', 1e6], ml: ['volumen', 1], l: ['volumen', 1000],
    und: ['cantidad', 1], docena: ['cantidad', 12], m: ['longitud', 1] };
  const LABEL = { masa: 'kg', volumen: 'L', cantidad: 'und', longitud: 'm' };
  const ALIAS = { gramo: 'g', gramos: 'g', kilo: 'kg', kilos: 'kg', kilogramo: 'kg', kilogramos: 'kg', libra: 'lb', libras: 'lb',
    litro: 'l', litros: 'l', mililitro: 'ml', mililitros: 'ml', unidad: 'und', unidades: 'und', docena: 'docena', docenas: 'docena' };
  const fold = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  function canonical(u) { const k = fold(u); return ALIAS[k] || (UNITS[k] ? k : null); }
  function perBase(price, amount, unit) {
    const u = canonical(unit); if (!u || !(price > 0) || !(amount > 0)) return null;
    const [dim, f] = UNITS[u];
    return { value: (price / (amount * f)) * (dim === 'masa' || dim === 'volumen' ? 1000 : 1), label: LABEL[dim] };
  }
  function baseAmount(amount, unit) { const u = canonical(unit); return u ? { value: amount * UNITS[u][1], dim: UNITS[u][0] } : null; }

  // ---------- prompt ----------
  const SYSTEM = `Eres un investigador de precios en Internet para Perú. Usa las herramientas de búsqueda y lectura de páginas en CADA consulta: no respondas de memoria.

Reglas:
- Busca en páginas de supermercados, tiendas, mercados, municipalidades y portales oficiales del Perú.
- Abre la página del producto para leer el precio real. No te quedes con el texto del buscador si no muestra el precio.
- Confirma que el producto corresponde a lo pedido (misma variedad, presentación y cantidad).
- Distingue: precio normal, promoción, precio online, precio en tienda (si la página lo indica).
- Si una página no muestra precio o no puedes leerla, NO la incluyas en "resultados": anótala en "fuentes_sin_precio".
- Nunca inventes precios, tiendas, disponibilidad ni enlaces. Usa sólo enlaces que hayas abierto o visto en la búsqueda.
- Para trámites: busca la página oficial de la entidad. No mezcles trámites distintos.

Responde ÚNICAMENTE con un objeto JSON con esta forma:
{"resultados": [{"establecimiento": "", "producto_en_fuente": "", "precio": 0, "moneda": "PEN", "cantidad": 1, "unidad": "kg",
  "tipo_precio": "normal|promocion|online|tienda|no_confirmado", "disponibilidad": "disponible|agotado|no_informa",
  "cobertura": "", "enlace": "", "nota": ""}], "fuentes_sin_precio": [""], "no_encontrado": null}`;

  const WEB_TOOLS = [
    { type: 'web_search_20260318', name: 'web_search', max_uses: 8 },
    { type: 'web_fetch_20260318', name: 'web_fetch', max_uses: 6 },
  ];

  // ---------- veracidad ----------
  const normUrl = (u) => String(u || '').trim().replace(/\/+$/, '').toLowerCase();
  function urlsSeen(content) {
    const seen = new Set();
    (function walk(node, inResult) {
      if (Array.isArray(node)) return node.forEach((n) => walk(n, inResult));
      if (node && typeof node === 'object') {
        const res = inResult || String(node.type || '').endsWith('tool_result');
        if (res && typeof node.url === 'string') seen.add(normUrl(node.url));
        for (const v of Object.values(node)) walk(v, res);
      }
    })(content, false);
    return seen;
  }
  function verify(payload, seen, consulta) {
    const stamp = new Date().toISOString().slice(0, 16).replace('T', ' ');
    const out = { consulta, consultado_en: stamp, ofertas: [], descartadas: [], fuentes_consultadas: [...seen],
      sin_precio: payload.fuentes_sin_precio || [], no_encontrado: payload.no_encontrado || null };
    for (const it of payload.resultados || []) {
      let motivo = null;
      const precio = Number(it.precio), cantidad = Number(it.cantidad);
      if (!(precio > 0) || !(cantidad > 0)) motivo = 'precio o cantidad no válidos';
      else if (!seen.has(normUrl(it.enlace))) motivo = 'el enlace no apareció en la investigación de esta consulta';
      else if (!String(it.establecimiento || '').trim()) motivo = 'sin establecimiento';
      else if (it.moneda && it.moneda !== 'PEN') motivo = 'moneda distinta de PEN';
      if (motivo) { out.descartadas.push({ motivo, dato: it }); continue; }
      const pb = perBase(precio, cantidad, it.unidad);
      out.ofertas.push({ establecimiento: String(it.establecimiento).trim(), producto: String(it.producto_en_fuente || '').trim(),
        precio, cantidad, unidad: String(it.unidad || ''), tipo: it.tipo_precio || 'no_confirmado', disponibilidad: it.disponibilidad || 'no_informa',
        cobertura: it.cobertura || 'nacional', enlace: it.enlace, nota: it.nota || '', consultado_en: stamp,
        por_unidad: pb ? +pb.value.toFixed(2) : null, base: pb ? pb.label : null });
    }
    out.ofertas.sort((a, b) => (a.por_unidad == null) - (b.por_unidad == null) || (a.por_unidad || 0) - (b.por_unidad || 0) || a.precio - b.precio);
    return out;
  }
  function parseJSON(text) {
    const a = text.indexOf('{'), b = text.lastIndexOf('}');
    if (a < 0 || b <= a) throw new Error('La IA no devolvió datos en el formato esperado. Inténtalo otra vez.');
    return JSON.parse(text.slice(a, b + 1));
  }

  // ---------- estado ----------
  let D = Store.load('ai-datos', null) || { historial: [], lista: [], next: 1 };
  const save = () => { D.historial = D.historial.slice(-30); Store.save('ai-datos', D); };
  const nid = () => D.next++;

  async function investigar(consulta, onStep) {
    let busquedas = 0, paginas = 0;
    const r = await Claude.run({
      system: SYSTEM,
      messages: [{ role: 'user', content: `Consulta: ${consulta}\nInvestiga en Internet ahora y devuelve el JSON.` }],
      tools: WEB_TOOLS, effort: 'medium', max_tokens: 16000, maxTurns: 12,
      onStep: (m) => {
        for (const b of m.content || []) {
          if (b.type === 'server_tool_use' && b.name === 'web_search') { busquedas++; onStep && onStep({ tipo: 'buscar', n: busquedas, texto: (b.input && b.input.query) || '' }); }
          if (b.type === 'server_tool_use' && b.name === 'web_fetch') { paginas++; onStep && onStep({ tipo: 'leer', n: paginas, texto: (b.input && b.input.url) || '' }); }
        }
      },
    });
    if (r.message && r.message.stop_reason === 'refusal') throw new Error('La IA no puede investigar esta consulta.');
    const allContent = (r.messages || []).flatMap((m) => (Array.isArray(m.content) ? m.content : []));
    const seen = urlsSeen(allContent);
    const inv = verify(parseJSON(r.text), seen, consulta);
    D.historial.push({ id: nid(), ...inv }); save();
    return inv;
  }

  function addLista(item) {
    D.lista.push({ id: nid(), nombre: item.nombre, cantidad: +item.cantidad, unidad: item.unidad, oferta: item.oferta, comprado: false }); save();
  }
  function costoItem(it) {
    const o = it.oferta; if (!o || o.por_unidad == null) return null;
    const want = baseAmount(it.cantidad, it.unidad), have = baseAmount(o.cantidad, o.unidad);
    if (!want || !have || want.dim !== have.dim) return null;
    return (o.precio / have.value) * want.value;
  }

  window.PrecioAI = { investigar, verify, urlsSeen, perBase, canonical, costoItem, addLista,
    lista: () => D.lista, historial: () => D.historial.slice().reverse(), removeLista: (id) => { D.lista = D.lista.filter((x) => x.id !== id); save(); },
    toggleLista: (id) => { const x = D.lista.find((y) => y.id === id); if (x) { x.comprado = !x.comprado; save(); } },
    fold };
})();
