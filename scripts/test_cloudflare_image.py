"""Prueba rapida de generacion de 1 imagen vertical 9:16 con Cloudflare Workers AI.

Uso:
  .venv\\Scripts\\python scripts\\test_cloudflare_image.py
  .venv\\Scripts\\python scripts\\test_cloudflare_image.py "A cheerful low poly red Formula 1 race car zooming upside down inside a sunny turquoise tunnel"

Guarda la imagen en work/qa/cloudflare_test.jpg para revisarla antes de activar IMAGE_PROVIDER=cloudflare.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

spec = importlib.util.spec_from_file_location("visuals_stage", ROOT / "pipeline" / "2_5_generate_visuals.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def main() -> int:
    subject = " ".join(sys.argv[1:]).strip() or (
        "Full three-quarter side view of a sleek red low poly 3D Formula 1 race car with big black rubber tires, "
        "front wing and prominent rear spoiler wing, sitting on a clean grey asphalt strip in a bright studio, "
        "clearly recognizable Formula 1 car silhouette"
    )
    prompt = f"{subject}. {mod.STYLE}"
    print("[cloudflare] probando generacion de imagen vertical 9:16...")
    img, model = mod.cloudflare_render(prompt, seed=42)
    out = ROOT / "work" / "qa" / "cloudflare_test.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    mod.cover(img).save(out, quality=92)
    print(f"[cloudflare] OK ✅ modelo={model} | tamano_original={img.size} | guardada en: {out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[cloudflare] ERROR ❌ {exc}")
        sys.exit(1)
