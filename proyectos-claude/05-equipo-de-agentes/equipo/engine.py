"""Motores de modelo: Anthropic (por defecto) o cualquier API compatible con OpenAI.

Los dos exponen la misma función `loop(...)`, así que el equipo (team.py) no sabe qué proveedor hay debajo.
Compatible con OpenAI y con quien copie su formato: Gemini, Groq, OpenRouter, Together, Ollama (local), LM Studio...
"""
from __future__ import annotations

import json
import os
from typing import Callable

from .job import Job

# EQUIPO_PROVIDER = anthropic | openai.  Si no se indica, se elige según las claves que haya.
_explicit = os.getenv("EQUIPO_PROVIDER", "").strip().lower()
OPENAI_KEY = os.getenv("EQUIPO_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
BASE_URL = os.getenv("EQUIPO_BASE_URL", "").strip() or None
if _explicit in ("anthropic", "openai"):
    PROVIDER = _explicit
else:
    PROVIDER = "openai" if (not os.getenv("ANTHROPIC_API_KEY") and (OPENAI_KEY or BASE_URL)) else "anthropic"

Loop = Callable[..., str]


def _anthropic_client():
    import anthropic
    return anthropic.Anthropic()


def _openai_client():
    from openai import OpenAI
    # Ollama y LM Studio no piden clave, pero el SDK exige una cualquiera.
    return OpenAI(api_key=OPENAI_KEY or "sin-clave", base_url=BASE_URL, max_retries=3)


def loop_anthropic(job: Job, *, system: str, user: str, tools: list, web: list, model: str, max_tokens: int,
                   max_iters: int, extra: dict, describe, on_text=None, on_action=None, done=lambda: False) -> str:
    runner = _anthropic_client().beta.messages.tool_runner(
        **extra, model=model, max_tokens=max_tokens, system=system, tools=[*tools, *web],
        messages=[{"role": "user", "content": user}], max_iterations=max_iters)
    last = None
    for msg in runner:
        last = msg
        job.add_usage(msg.usage)
        text = "\n".join(b.text for b in msg.content if b.type == "text").strip()
        if on_text and text:
            on_text(text)
        if on_action:
            for b in msg.content:
                d = describe(b)
                if d:
                    on_action(d)
        if done():
            break
        job.check_stop()
    if last is None or last.stop_reason == "refusal":
        raise RuntimeError("el modelo no pudo completar la tarea")
    return "\n".join(b.text for b in last.content if b.type == "text").strip()


def loop_openai(job: Job, *, system: str, user: str, tools: list, web: list, model: str, max_tokens: int,
                max_iters: int, extra: dict, describe, on_text=None, on_action=None, done=lambda: False) -> str:
    """Bucle de herramientas con la API de chat «compatible con OpenAI». Las herramientas web de Anthropic no se usan."""
    client = _openai_client()
    by_name = {t.name: t for t in tools}
    specs = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                               "parameters": t.input_schema}} for t in tools]
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    text = ""
    for _ in range(max_iters):
        r = client.chat.completions.create(model=model, messages=msgs, tools=specs or None, max_tokens=max_tokens)
        if r.usage:
            job.data["uso"]["entrada"] += r.usage.prompt_tokens or 0
            job.data["uso"]["salida"] += r.usage.completion_tokens or 0
            job.save()
        m = r.choices[0].message
        text = (m.content or "").strip()
        if on_text and text:
            on_text(text)
        calls = m.tool_calls or []
        if not calls:
            return text
        msgs.append({"role": "assistant", "content": m.content or "",
                     "tool_calls": [{"id": c.id, "type": "function",
                                     "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls]})
        for c in calls:
            try:
                args = json.loads(c.function.arguments or "{}")
                d = describe_call(c.function.name, args)
                if on_action and d:
                    on_action(d)
                tool = by_name.get(c.function.name)
                out = tool.call(args) if tool else f"Error: no existe la herramienta {c.function.name}"
            except Exception as e:  # noqa: BLE001  (el modelo ve el error y puede corregirse)
                out = f"Error: {e}"
            msgs.append({"role": "tool", "tool_call_id": c.id, "content": str(out)[:20000]})
        if done():
            return text
        job.check_stop()
    return text or "Hecho."


def describe_call(name: str, args: dict) -> str | None:
    if name == "guardar_archivo":
        return "💾 " + str(args.get("nombre", ""))
    if name == "leer_archivo":
        return "📖 " + str(args.get("nombre", ""))
    return None


def has_key() -> bool:
    """¿Hay con qué conectar? (Ollama y LM Studio no piden clave: basta con indicar su dirección.)"""
    if PROVIDER == "openai":
        return bool(OPENAI_KEY or BASE_URL)
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def get_loop() -> Loop:
    return loop_openai if PROVIDER == "openai" else loop_anthropic
