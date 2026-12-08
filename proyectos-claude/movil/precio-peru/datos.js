/* PRECIO PERÚ (app móvil, fase 1).
 * Sólo guarda lo que tú anotas: precios que tú ves, trámites que tú verificas.
 * No hay precios de supermercados inventados: la base empieza vacía. */
(function () {
  const { Store } = window.Movil;

  // ---------- unidades (mismo criterio que precio_peru/core/units.py) ----------
  const UNITS = { g: ['masa', 1], kg: ['masa', 1000], lb: ['masa', 453.592], t: ['masa', 1e6],
    ml: ['volumen', 1], l: ['volumen', 1000], und: ['cantidad', 1], docena: ['cantidad', 12], m: ['longitud', 1] };
  const LABEL = { masa: 'kg', volumen: 'L', cantidad: 'und', longitud: 'm' };
  const PRESENTACIONES = ['paquete', 'bolsa', 'caja', 'bandeja', 'botella', 'lata', 'sobre', 'frasco', 'otros'];
  const ALIAS = { gramo: 'g', gramos: 'g', gr: 'g', kilo: 'kg', kilos: 'kg', kilogramo: 'kg', kilogramos: 'kg',
    libra: 'lb', libras: 'lb', tonelada: 't', toneladas: 't', mililitro: 'ml', mililitros: 'ml', litro: 'l', litros: 'l',
    lt: 'l', unidad: 'und', unidades: 'und', un: 'und', u: 'und', pieza: 'und', piezas: 'und', docenas: 'docena', doc: 'docena' };
  const fold = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();

  function canonical(u) {
    const k = fold(u).replace(/\.$/, '');
    if (ALIAS[k]) return ALIAS[k];
    if (UNITS[k] || PRESENTACIONES.includes(k)) return k;
    for (const c of [k.replace(/es$/, ''), k.replace(/s$/, '')]) {
      if (ALIAS[c]) return ALIAS[c];
      if (UNITS[c] || PRESENTACIONES.includes(c)) return c;
    }
    return null;
  }
  // Precio por unidad base (kg, L, und, m) o null si no es comparable
  function perBase(price, amount, unit) {
    const u = canonical(unit);
    if (!u || !UNITS[u] || !(price > 0) || !(amount > 0)) return null;
    const [dim, factor] = UNITS[u];
    return { value: (price / (amount * factor)) * (dim === 'masa' || dim === 'volumen' ? 1000 : 1), dim, label: LABEL[dim] };
  }
  function baseAmount(amount, unit) {
    const u = canonical(unit);
    if (!u || !UNITS[u]) return null;
    return { value: amount * UNITS[u][1], dim: UNITS[u][0] };
  }

  // ---------- búsqueda escrita: «5 kilos de papa» ----------
  const TRAMITE_WORDS = ['certificado', 'acta', 'dni', 'pasaporte', 'antecedentes', 'licencia', 'partida', 'duplicado', 'copia', 'tramite', 'trámite'];
  function parse(text) {
    const raw = String(text || '').trim();
    const m = raw.match(/^\s*(?:(\d+(?:[.,]\d+)?)\s*([a-zA-Záéíóúñ.]+)?\s*(?:de\s+)?)?(.+?)\s*$/i);
    let qty = null, unit = null, name = raw;
    if (m) {
      if (m[1]) qty = parseFloat(m[1].replace(',', '.'));
      if (m[2] && canonical(m[2])) unit = canonical(m[2]);
      else if (m[2] && !canonical(m[2])) name = (m[3] ? m[3] : raw) ; // «5 cosas de papa»: la palabra no es unidad
      name = m[3] || raw;
    }
    const kind = fold(name).split(/\s+/).some((w) => TRAMITE_WORDS.includes(w)) ? 'tramite' : 'producto';
    return { text: raw, nombre: name.trim(), cantidad: qty, unidad: unit, tipo: kind };
  }

  // ---------- datos ----------
  const TRAMITES_BASE = [
    ['Certificado de nacimiento (copia certificada)', 'RENIEC'],
    ['DNI (primera vez / duplicado)', 'RENIEC'],
    ['Pasaporte', 'Migraciones / Cancillería'],
    ['Antecedentes policiales', 'Policía Nacional del Perú'],
    ['Antecedentes penales', 'Poder Judicial / Registro de Condenas'],
    ['Certificado de matrimonio', 'RENIEC'],
    ['Certificado de defunción', 'RENIEC'],
    ['Licencia de conducir (emisión o duplicado)', 'MTC'],
  ];
  let D = Store.load('pp-datos', null);
  if (!D) D = { obs: [], lista: [], tramites: {}, next: 1 };
  D.obs = D.obs || []; D.lista = D.lista || []; D.tramites = D.tramites || {};
  const save = () => Store.save('pp-datos', D);
  const nid = () => D.next++;
  const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

  function annotate(o) {
    const pb = perBase(o.precio, o.cantidad, o.unidad);
    const obs = { id: nid(), producto: o.producto.trim(), precio: +o.precio, cantidad: +o.cantidad, unidad: canonical(o.unidad) || o.unidad,
      tienda: (o.tienda || 'Sin tienda').trim(), fecha: o.fecha || today(), enlace: /^https?:\/\//.test(o.enlace || '') ? o.enlace : '',
      por_unidad: pb ? +pb.value.toFixed(4) : null, base: pb ? pb.label : null };
    D.obs.push(obs); save(); return obs;
  }
  // Mejor observación por tienda para un producto, ordenadas: comparables primero, de menor a mayor precio por unidad
  function offersFor(nombre, unidadBase) {
    const key = fold(nombre);
    const hits = D.obs.filter((o) => fold(o.producto) === key || (key.length > 2 && fold(o.producto).includes(key)));
    const best = {};
    for (const o of hits.sort((a, b) => b.fecha.localeCompare(a.fecha) || b.id - a.id)) { const k = fold(o.tienda); if (!best[k]) best[k] = o; }
    return Object.values(best).sort((a, b) => (a.por_unidad == null) - (b.por_unidad == null) || (a.por_unidad || 0) - (b.por_unidad || 0) || a.precio - b.precio);
  }
  // Coste de una cantidad usando la oferta más barata comparable
  function costOf(nombre, qty, unit) {
    const want = baseAmount(qty, unit);
    const offers = offersFor(nombre).filter((o) => o.por_unidad != null);
    if (!want || !offers.length) return { cost: null, offer: null, nota: offers.length ? 'unidad no comparable' : 'sin precio anotado' };
    const pick = offers.find((o) => { const ob = baseAmount(o.cantidad, o.unidad); return ob && ob.dim === want.dim; });
    if (!pick) return { cost: null, offer: null, nota: 'sin precio en la misma magnitud (kg, L, unidades)' };
    const ob = baseAmount(pick.cantidad, pick.unidad);
    return { cost: (pick.precio / ob.value) * want.value, offer: pick, nota: null };
  }

  function seedTramites() {
    for (const [nombre, entidad] of TRAMITES_BASE) if (!D.tramites[nombre]) D.tramites[nombre] = { entidad, costo: null, enlace: '', verificado_en: null, nota: '', en_lista: false };
    save();
  }
  seedTramites();

  window.PrecioLocal = { D: () => D, save, annotate, offersFor, costOf, parse, perBase, canonical, fold, today, nid, UNITS, PRESENTACIONES, seedTramites,
    lista: { add(i) { D.lista.push({ id: nid(), nombre: i.nombre.trim(), cantidad: +i.cantidad, unidad: canonical(i.unidad) || i.unidad, comprado: false }); save(); },
      remove(id) { D.lista = D.lista.filter((x) => x.id !== id); save(); }, toggle(id) { const x = D.lista.find((y) => y.id === id); if (x) { x.comprado = !x.comprado; save(); } } },
  };
})();
