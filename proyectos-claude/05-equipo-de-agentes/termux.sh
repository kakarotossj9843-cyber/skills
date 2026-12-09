#!/data/data/com.termux/files/usr/bin/bash
# Instala y arranca el Equipo de agentes en Termux (Android).
#   cd skills/proyectos-claude/05-equipo-de-agentes && bash termux.sh
# La primera vez tarda (compila algunas librerías). Las siguientes veces arranca al momento.
set -e
cd "$(dirname "$0")"

if [ ! -f .instalado ]; then
  echo "▶ Instalando paquetes de Termux (puede tardar varios minutos)…"
  pkg update -y
  pkg install -y python rust clang make binutils libffi openssl
  export ANDROID_API_LEVEL="$(getprop ro.build.version.sdk)"   # lo necesita la compilación de pydantic-core
  pip install --upgrade pip
  # uvicorn SIN [standard]: uvloop y httptools no compilan bien en Termux
  pip install fastapi uvicorn python-dotenv anthropic openai
  touch .instalado
fi

if [ ! -f .env ]; then
  echo
  echo "¿Qué clave vas a usar?"
  echo "  1) Anthropic (Claude)"
  echo "  2) Otra (Gemini, Groq, OpenRouter, OpenAI…)"
  read -r -p "Elige 1 o 2: " op
  read -r -s -p "Pega tu clave (no se verá al escribir): " clave; echo
  if [ "$op" = "2" ]; then
    read -r -p "Dirección (EQUIPO_BASE_URL), ej. https://api.groq.com/openai/v1: " url
    read -r -p "Modelo (EQUIPO_MODELO), ej. llama-3.3-70b-versatile: " modelo
    printf 'EQUIPO_PROVIDER=openai\nEQUIPO_API_KEY=%s\nEQUIPO_BASE_URL=%s\nEQUIPO_MODELO=%s\n' "$clave" "$url" "$modelo" > .env
  else
    printf 'ANTHROPIC_API_KEY=%s\n' "$clave" > .env
  fi
  printf 'EQUIPO_ECONOMICO=true\n' >> .env     # modo económico para probar; bórralo del .env si no lo quieres
  chmod 600 .env
fi

echo
echo "✅ Listo. Abre en el navegador del móvil:  http://localhost:8004"
echo "   (Ctrl+C para parar)"
exec python -m uvicorn equipo.server:app --host 127.0.0.1 --port 8004
