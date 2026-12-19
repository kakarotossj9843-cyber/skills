# day-trader (10 skills, sin ejecución de órdenes)

Origen: https://github.com/Jakeschincariol/day-trader-skill (MIT, commit 2026-10-20, v2.0.0).

Revisión de seguridad: scripts solo con stdlib de Python; solo leen datos públicos
(Yahoo, Stooq, SEC, House/Senate, Nasdaq/NYSE); no piden claves (opcional `SEC_USER_AGENT`);
ningún script envía órdenes. 314/315 tests pasan (el fallo restante requiere red).

**Excluido a propósito:** `trader-broker` (configura Alpaca/IBKR para enviar órdenes).
Las menciones a `trader-broker` dentro de otros SKILL.md quedan sin efecto. Nada de trading real.

Instalar: copiar las carpetas `trader-*` a `~/.claude/skills/` (o `.claude/skills/` del proyecto).
