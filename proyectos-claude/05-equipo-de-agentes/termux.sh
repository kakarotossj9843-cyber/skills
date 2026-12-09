#!/data/data/com.termux/files/usr/bin/bash
# Instala y arranca el Equipo de agentes en Termux (Android).
#   cd skills/proyectos-claude/05-equipo-de-agentes && bash termux.sh
# La primera vez tarda (compila algunas librerías). Las siguientes veces arranca al momento.
set -e
cd "$(dirname "$0")"

if [ ! -f .instalado ]; then
  echo "▶ Instalando paquetes de Termux (puede tardar varios minutos)…"
  pkg update -y
  pkg install -y python python-pip rust clang make binutils libffi openssl
  export ANDROID_API_LEVEL="$(getprop ro.build.version.sdk)"   # lo necesita la compilación de pydantic-core
  # uvicorn SIN [standard]: uvloop y httptools no compilan bien en Termux
  pip install fastapi uvicorn python-dotenv anthropic openai
  touch .instalado
fi

# La clave se pega en la web (aviso naranja). Aquí solo se activa el modo económico, para probar gastando poco.
if [ ! -f .env ]; then
  printf 'EQUIPO_ECONOMICO=true\n' > .env
  chmod 600 .env
fi

echo
echo "✅ Listo. Abre en el navegador del móvil:  http://localhost:8004"
echo "   Ahí pegarás tu clave de API en el aviso naranja."
echo "   (Ctrl+C para parar)"
exec python -m uvicorn equipo.server:app --host 127.0.0.1 --port 8004
