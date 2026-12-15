"""Utilidades compartidas por todas las etapas del pipeline."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
OUTPUT = ROOT / "output"
CONFIG = ROOT / "config" / "channels.json"
HISTORY = ROOT / "data" / "history.json"
RENDERER = ROOT / "renderer"
ASSETS = RENDERER / "public" / "assets"

WORK.mkdir(exist_ok=True)

try:  # .env local (en GitHub Actions las variables llegan como secrets)
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig")
except Exception:  # pragma: no cover
    pass

# Consola Windows: forzar UTF-8 para tildes y emojis
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def is_dry_run() -> bool:
    return env("DRY_RUN", "0").lower() in ("1", "true", "yes")


def log(stage: str, msg: str) -> None:
    print(f"[{stage}] {msg}", flush=True)


def load_json(path: Path, default=None):
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_config() -> dict:
    return load_json(CONFIG, {})


def find_binary(name: str) -> str:
    """Localiza ffmpeg/ffprobe/node incluso si el PATH de la sesion no se refresco (winget)."""
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        candidates = [
            local / "Microsoft" / "WinGet" / "Links" / f"{name}.exe",
            Path(r"C:\Program Files\nodejs") / f"{name}.exe",
            Path(r"C:\Program Files\nodejs") / f"{name}.cmd",
        ]
        candidates += list((local / "Microsoft" / "WinGet" / "Packages").glob(f"*/*/bin/{name}.exe"))
        for c in candidates:
            if c.exists():
                return str(c)
    raise FileNotFoundError(f"No se encontro '{name}' en PATH")


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    kw.setdefault("check", True)
    return subprocess.run(cmd, **kw)


def ffprobe_json(path: Path) -> dict:
    out = subprocess.run(
        [find_binary("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(out.stdout)


def media_duration(path: Path) -> float:
    return float(ffprobe_json(path)["format"]["duration"])


GEMINI_FALLBACK_MODELS = ["gemini-flash-latest", "gemini-2.5-flash"]
_DISCOVERED: list[str] | None = None
_WORKING_MODEL: str | None = None


def discover_flash_models(client) -> list[str]:
    """Lista los modelos 'gemini-X.Y-flash' disponibles para la clave, del mas nuevo al mas viejo.
    Google retira modelos con frecuencia; descubrirlos evita nombres hardcodeados caducos."""
    global _DISCOVERED
    if _DISCOVERED is not None:
        return _DISCOVERED
    found = []
    try:
        for m in client.models.list():
            name = (m.name or "").removeprefix("models/")
            if "generateContent" not in (m.supported_actions or []):
                continue
            mt = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash(-lite)?", name)
            if mt:  # flash primero; flash-lite como respaldo (cuota gratis separada)
                found.append((0 if mt.group(2) else 1, float(mt.group(1)), name))
    except Exception as e:
        log("gemini", f"no se pudo listar modelos: {str(e)[:120]}")
    _DISCOVERED = [n for *_, n in sorted(found, reverse=True)]
    return _DISCOVERED


def gemini_generate(contents, *, json_mode: bool = True, temperature: float = 0.8) -> str:
    """Llama a Gemini con google-genai probando varios modelos. Devuelve texto."""
    global _WORKING_MODEL
    from google import genai
    from google.genai import types

    key = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY no definido")
    # timeout por llamada: el 15/12 una llamada se colgo 35 min sin respuesta y el largo murio por el limite de 40 min
    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=180_000))
    models = [_WORKING_MODEL, env("GEMINI_MODEL")] + discover_flash_models(client) + GEMINI_FALLBACK_MODELS
    candidates = list(dict.fromkeys(m for m in models if m))
    cfg = types.GenerateContentConfig(
        temperature=temperature,
        response_mime_type="application/json" if json_mode else "text/plain",
    )
    last_err = None
    for round_ in range(4):  # 503/429 son transitorios: reintentar con espera creciente
        if round_:
            wait = 10 * round_
            log("gemini", f"todos los modelos ocupados; reintento en {wait}s")
            time.sleep(wait)
        for model in list(candidates):
            try:
                resp = client.models.generate_content(model=model, contents=contents, config=cfg)
                if resp.text:
                    if model != _WORKING_MODEL:
                        log("gemini", f"usando modelo {model}")
                    _WORKING_MODEL = model
                    return resp.text
            except Exception as e:
                last_err = e
                msg = str(e)
                log("gemini", f"modelo {model} fallo: {msg[:110]}")
                if re.search(r"(400|403|404)", msg[:20]) or "NOT_FOUND" in msg[:200]:
                    candidates.remove(model)  # no existe / no permitido: no reintentar
        if not candidates:
            break
    raise RuntimeError(f"Gemini no respondio: {str(last_err)[:300]}")


def parse_json_loose(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("\n") + 1:] if "\n" in text else text
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start:end + 1])
