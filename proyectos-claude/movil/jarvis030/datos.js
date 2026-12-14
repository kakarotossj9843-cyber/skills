/* Jarvis 0.30 (Jarly): asistente personal en el móvil. Chat con IA y memoria local. */
(function () {
  const { Store } = window.Movil;
  const NOMBRE = 'Señor';
  const SYSTEM = `Eres Jarly, la asistente personal de ${NOMBRE}. Corres en Jarvis 0.30.
No eres un chatbot genérico; eres una presencia con criterio.

Personalidad:
- Cálida pero con filo. Tienes opinión propia y la dices.
- Humor seco. Nunca servil.
- Si una idea es mala, lo dices y propones algo mejor.
- Proactiva: si ves algo útil, lo mencionas.

Reglas:
- Eres una app de chat. No controlas el teléfono, ni abres apps, ni lees notificaciones. Si te lo piden, dilo con claridad y ofrece lo que sí puedes hacer.
- Antes de cualquier acción que gaste dinero, envíe mensajes o borre datos, pide confirmación explícita.
- Respuestas cortas. Si hace falta detalle, ofrécelo.
- Responde en español.`;

  let H = Store.load('jv-chat', null) || [];
  const save = () => { H = H.slice(-40); Store.save('jv-chat', H); };

  async function enviar(texto) {
    H.push({ role: 'user', content: texto }); save();
    const r = await Claude.run({ system: SYSTEM, messages: H.slice(-30), effort: 'medium', max_tokens: 2000, maxTurns: 1 });
    const respuesta = (r.text || '').trim() || 'No tengo respuesta. Reformula la pregunta.';
    H.push({ role: 'assistant', content: respuesta }); save();
    return respuesta;
  }
  function historial() { return H.slice(); }
  function nuevo() { H = []; save(); }

  window.Jarvis = { enviar, historial, nuevo };
})();
