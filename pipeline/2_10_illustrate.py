"""Ilustraciones low poly a pedido para el estilo 2D.
Lee work/job/job.json; por cada escena 'illustration' genera la imagen con Cloudflare Flux, le quita el fondo
y la guarda en work/job/img/sNN.png (params.image). Si falla, la escena pasa a icon_card con su icono de respaldo.
Prueba suelta: python pipeline/2_10_illustrate.py --test "red Formula 1 race car, side view" salida.png"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, load_json, log, save_json  # noqa: E402

STAGE = "illustrate"
MAX_IMG = int(os.environ.get("ILLUS_MAX", "12") or 12)   # las pruebas en seco usan 0: no gastan cuota de imagenes (§0.18)
STYLE = ("low poly 3D illustration of {s}, faceted polygons, flat shading, vibrant warm colors, soft studio light, "
         "three-quarter view, single object centered and fully visible with margin, isolated on a plain pure white background, "
         "no ground, no shadow, no text, no watermark")


_GV = []


def _gv():
    if not _GV:
        spec = importlib.util.spec_from_file_location("gv", Path(__file__).resolve().parent / "2_5_generate_visuals.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _GV.append(m)
    return _GV[0]


def render_any(prompt: str, seed: int) -> Image.Image:
    """Cloudflare Flux (si hay secrets) -> Gemini/Imagen (GEMINI_API_KEY) -> Pollinations (gratis, sin llave)."""
    gv, errs = _gv(), []
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN"):
        try:
            return gv.cloudflare_render(prompt, seed)[0]
        except Exception as e:
            errs.append(f"cloudflare: {str(e)[:100]}")
    if os.environ.get("GEMINI_API_KEY"):
        try:
            from google import genai
            return gv.gemini_render(genai.Client(api_key=os.environ["GEMINI_API_KEY"]), prompt)[0]
        except Exception as e:
            errs.append(f"gemini: {str(e)[:100]}")
    try:
        return gv.pollinations_render(prompt, seed)
    except Exception as e:
        errs.append(f"pollinations: {str(e)[:100]}")
    raise RuntimeError(" | ".join(errs))


def cutout(img: Image.Image) -> Image.Image | None:
    """Quita el fondo claro conectado a los bordes (flood fill con tolerancia) y suaviza el borde."""
    from scipy import ndimage
    im = img.convert("RGB")
    a = np.asarray(im).astype(np.int16)
    h, w, _ = a.shape
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    dist = np.abs(a - bg).max(axis=2)
    like = dist < 34
    lab, _ = ndimage.label(like)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bgmask = np.isin(lab, list(edge))
    # huecos encerrados del mismo color del fondo (ej. entre las patas de una torre)
    near = dist < 16
    lab2, n2 = ndimage.label(near & ~bgmask)
    if n2:
        sizes = ndimage.sum(np.ones_like(lab2), lab2, range(1, n2 + 1))
        holes = [k + 1 for k, sz in enumerate(sizes) if sz > h * w * 0.0015]
        bgmask |= np.isin(lab2, holes)
    fg = ~bgmask
    frac = fg.mean()
    if not 0.04 < frac < 0.85:
        return None
    fg = ndimage.binary_opening(fg, iterations=2)
    fg = ndimage.binary_erosion(fg, iterations=2)     # sin halo blanco en el borde
    alpha = Image.fromarray((fg * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    bb = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
    if bb:
        pad = 12
        out = out.crop((max(0, bb[0] - pad), max(0, bb[1] - pad), min(w, bb[2] + pad), min(h, bb[3] + pad)))
    return out


def generate(subject: str, seed: int) -> Image.Image | None:
    os.environ["CLOUDFLARE_IMAGE_MODEL"] = os.environ.get("ILLUSTRATION_MODEL", "@cf/black-forest-labs/flux-1-schnell")
    os.environ.setdefault("CLOUDFLARE_IMAGE_STEPS", "8")
    for k in range(2):
        img = render_any(STYLE.format(s=subject), seed + k)
        cut = cutout(img)
        if cut is not None:
            return cut
        log(STAGE, f"recorte dudoso para '{subject}', reintento")
    return None


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--test":
        img = generate(sys.argv[2], 7)
        if img is None:
            return 1
        img.save(sys.argv[3])
        return 0
    jp = WORK / "job" / "job.json"
    job = load_json(jp, {})
    if job.get("style") != "2d":
        return 0
    (WORK / "job" / "img").mkdir(parents=True, exist_ok=True)
    n = 0
    for i, sc in enumerate(job.get("scenes", [])):
        if sc.get("template") != "illustration":
            continue
        P = sc.setdefault("params", {})
        subj = str(P.get("subject", "")).strip()
        img = None
        if subj and n < MAX_IMG:
            try:
                img = generate(subj, 1000 + i)
            except Exception as e:
                log(STAGE, f"escena {i}: fallo '{subj}': {str(e)[:150]}")
        if img is None:
            sc["template"] = "icon_card"
            sc["params"] = {"icons": [P.get("icon", "lightbulb")], "label": P.get("label"), "color": P.get("color"), "_illus": True, "_subject": subj}
            continue
        img.thumbnail((1024, 1024))
        rel = f"img/s{i:02d}.png"
        img.save(WORK / "job" / rel)
        P["image"] = rel
        n += 1
        log(STAGE, f"escena {i}: '{subj}' OK")
    save_json(jp, job)
    log(STAGE, f"{n} ilustraciones generadas")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(STAGE, f"error: {e}")
        sys.exit(0 if "--test" not in sys.argv else 1)
