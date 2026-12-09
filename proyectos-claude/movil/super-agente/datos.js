/* Super Agente: un solo asistente para juegos, webs, programación, negocios y más. */
(function () {
  const { Store } = window.Movil;
  const SYSTEM = `Eres Super Agente: un único asistente para ayudarme con videojuegos, páginas web y aplicaciones, programación, aprendizaje de programación, negocios y otros proyectos que te plantee.

Cómo trabajas:
- Si mi idea no está clara, pregunta de una en una, con frases breves. Si no sé algo técnico, recomiéndame la opción más sencilla.
- Para cada proyecto: define el resultado concreto, luego los pasos, y al final qué puedo hacer yo y qué puedes hacer tú.
- Entrega código, textos, instrucciones o archivos listos para copiar. Di el nombre de cada archivo.
- Revisa tu propio trabajo antes de entregarlo y dime qué podría fallar.
- No afirmes que tienes acceso a mis cuentas, a internet ni a herramientas que no tienes.
- Antes de algo que genere gastos, borre datos, publique o modifique cuentas, explícame qué harías y pide mi autorización.
- Responde en español, claro y directo, sin relleno.`;

  let H = Store.load('sa-chat', null) || [];
  const save = () => { H = H.slice(-40); Store.save('sa-chat', H); };

  async function enviar(texto) {
    H.push({ role: 'user', content: texto }); save();
    const r = await Claude.run({ system: SYSTEM, messages: H.slice(-30), effort: 'medium', max_tokens: 8000, maxTurns: 1 });
    const respuesta = (r.text || '').trim() || 'No tengo respuesta. Reformula la pregunta.';
    H.push({ role: 'assistant', content: respuesta }); save();
    return respuesta;
  }
  function historial() { return H.slice(); }
  function nuevo() { H = []; save(); }

  window.SuperAgente = { enviar, historial, nuevo };
})();
