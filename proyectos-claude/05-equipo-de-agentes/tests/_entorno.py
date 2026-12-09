"""Se importa primero en cada prueba: carpetas temporales y ruta del proyecto (nunca toca tus trabajos ni tu caché)."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
_tmp = Path(tempfile.mkdtemp(prefix="equipo-test-"))
os.environ.setdefault("TRABAJOS", str(_tmp / "trabajos"))
os.environ.setdefault("EQUIPO_CACHE", str(_tmp / "cache.json"))
os.environ.pop("EQUIPO_WEB_TOKEN", None)
