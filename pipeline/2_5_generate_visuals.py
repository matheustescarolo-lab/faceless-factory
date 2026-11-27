"""Etapa 2.5: imagenes verticales 9:16 para las escenas "ai_3d_scene".

IMAGE_PROVIDER (variable de entorno):
  pollinations     -> imagenes IA gratis sin clave (image.pollinations.ai, modelo flux); si falla, fondo local.
  none   (defecto) -> fondo 3D local gratis (estudio oscuro + personaje voxel del canal). Cero API.
  gemini           -> google-genai (Imagen o gemini-*-image); autodetecta el modelo. Requiere facturacion.
  auto             -> gemini si hay GEMINI_API_KEY, si falla cae a local.
IMAGE_MODEL fuerza un modelo concreto. Cache global por hash del prompt en work/scenes/ (se reutiliza entre videos).
Escribe scene["imagePath"] = "scenes/<archivo>.jpg" (relativo a work/; render.mjs lo copia a public/).
"""
from __future__ import annotations

import hashlib
import io
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from common import ASSETS, WORK, env, load_json, log, save_json

STAGE = "2_5_visuals"
SCENE_DIR = WORK / "scenes"
W, H = 1242, 2208  # 9:16 con 15 % de margen para Ken Burns
STYLE = ("Stylized 3D animation frame rendered in Blender Cycles / Octane, expressive minimalist 3D character, smooth matte "
         "clay and glossy materials, dramatic dark studio lighting with amber and emerald rim light, shallow depth of field, "
         "cinematic vertical 9:16 composition with empty space in the top third, ultra clean. Strictly NO text, NO letters, "
         "NO numbers, NO logos, NO watermark, NO charts, NO UI.")
STYLE_VERSION = "v2"


# ------------------------------------------------------------------ util
def cover(img: Image.Image) -> Image.Image:
    img = img.convert("RGB")
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((l, t, l + W, t + H))


# ------------------------------------------------------------------ proveedor local (gratis)
KEYWORDS = [
    ("bank", ("bank", "piggy", "vault", "lobby")), ("money_stack", ("cash", "coin", "money", "seedling", "briefcase")),
    ("chart_crash", ("crash", "falling", "collapse", "storm")), ("chart_up", ("growth", "rising", "success")),
    ("character_shocked", ("nervous", "sweat", "shock", "fear", "stress", "panic", "mask", "alone")),
    ("character_happy", ("calm", "smile", "happy", "peace", "older", "proud")),
]


def pick_asset(prompt: str, seed: int) -> str:
    p = prompt.lower()
    for name, kws in KEYWORDS:
        if any(k in p for k in kws) and (ASSETS / f"{name}.png").exists():
            return name
    return random.Random(seed).choice(["character_shocked", "character_happy"])


def local_render(prompt: str, seed: int) -> Image.Image:
    rnd = random.Random(seed)
    warm = any(k in prompt.lower() for k in ("golden", "warm", "amber", "seedling", "calm", "smile"))
    cold = any(k in prompt.lower() for k in ("blue", "night", "storm", "cold", "gloomy", "mask"))
    top = (14, 12, 34) if not cold else (8, 14, 36)
    bot = (36, 18, 58) if not warm else (52, 30, 22)
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    rim1 = (255, 170, 60) if not cold else (90, 140, 255)
    rim2 = (46, 229, 157)
    g.ellipse([W * 0.05, H * 0.30, W * 0.95, H * 0.85], fill=tuple(int(c * 0.30) for c in rim1))
    g.ellipse([W * 0.55, H * 0.10, W * 1.30, H * 0.55], fill=tuple(int(c * 0.22) for c in rim2))
    for _ in range(18):  # bokeh
        r = rnd.randint(14, 60)
        x, y = rnd.randint(0, W), rnd.randint(0, int(H * 0.6))
        c = rnd.choice([rim1, rim2, (255, 255, 255)])
        g.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v * rnd.uniform(0.15, 0.35)) for v in c))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = Image.fromarray(np.clip(np.asarray(img, dtype=np.int16) + np.asarray(glow, dtype=np.int16), 0, 255).astype(np.uint8))
    # suelo con reflejo
    floor = Image.new("L", (W, H), 0)
    ImageDraw.Draw(floor).ellipse([W * 0.12, H * 0.74, W * 0.88, H * 0.84], fill=110)
    img.paste((0, 0, 0), (0, 0), floor.filter(ImageFilter.GaussianBlur(40)))
    # personaje / objeto voxel del canal
    asset = Image.open(ASSETS / f"{pick_asset(prompt, seed)}.png").convert("RGBA")
    size = int(W * 0.78)
    asset = asset.resize((size, size), Image.LANCZOS)
    shadow = Image.new("RGBA", asset.size, (0, 0, 0, 0))
    shadow.putalpha(asset.getchannel("A").point(lambda a: int(a * 0.55)))
    pos = ((W - size) // 2, int(H * 0.40))
    img.paste(shadow.filter(ImageFilter.GaussianBlur(30)), (pos[0] + 30, pos[1] + 50), shadow.filter(ImageFilter.GaussianBlur(30)))
    img.paste(asset, pos, asset)
    # profundidad de campo + vineta
    vign = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vign).ellipse([-W * 0.25, -H * 0.05, W * 1.25, H * 1.05], fill=255)
    vign = vign.filter(ImageFilter.GaussianBlur(220))
    img = Image.composite(img, Image.new("RGB", (W, H), (4, 4, 10)), vign)
    return img


# ------------------------------------------------------------------ proveedor Gemini
_MODEL: list[str] | None = None


def image_models(client) -> list[str]:
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    forced = env("IMAGE_MODEL")
    names = []
    try:
        for m in client.models.list():
            n = (m.name or "").removeprefix("models/")
            acts = m.supported_actions or []
            if n.startswith("imagen") and ("predict" in acts or not acts):
                names.append(n)
            elif n.startswith("gemini") and "image" in n and "generateContent" in acts:
                names.append(n)
    except Exception as e:
        log(STAGE, f"no se pudo listar modelos: {str(e)[:120]}")

    def rank(n: str):
        return (0 if n.startswith("imagen-4") else 1 if "image" in n and n.startswith("gemini") else 2,
                "fast" in n, "ultra" in n, n)
    _MODEL = list(dict.fromkeys(([forced] if forced else []) + sorted(names, key=rank) +
                                ["imagen-4.0-generate-001", "gemini-2.5-flash-image"]))
    return _MODEL


def gemini_render(client, prompt: str) -> tuple[Image.Image, str]:
    from google.genai import types

    last = None
    for model in image_models(client):
        try:
            if model.startswith("imagen"):
                r = client.models.generate_images(model=model, prompt=prompt, config=types.GenerateImagesConfig(
                    number_of_images=1, aspect_ratio="9:16"))
                data = r.generated_images[0].image.image_bytes
            else:
                r = client.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="9:16")))
                data = next(p.inline_data.data for p in r.candidates[0].content.parts if getattr(p, "inline_data", None))
            return Image.open(io.BytesIO(data)), model
        except Exception as e:
            last = e
            log(STAGE, f"{model} fallo: {str(e)[:140]}")
            if any(c in str(e)[:40] for c in ("404", "NOT_FOUND", "400")):
                _MODEL.remove(model)
    raise RuntimeError(f"sin modelo de imagen util: {str(last)[:200]}")


# ------------------------------------------------------------------ proveedor Pollinations (gratis, sin clave)
def pollinations_render(prompt: str, seed: int) -> Image.Image:
    import urllib.parse

    import requests

    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900])
    params = {"width": 1080, "height": 1920, "model": env("POLLINATIONS_MODEL", "flux"), "seed": seed, "nologo": "true",
              "private": "true", "enhance": "false"}
    last = None
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=120)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                img = Image.open(io.BytesIO(r.content))
                img.load()
                if min(img.size) >= 512:
                    return img
            last = f"HTTP {r.status_code}"
        except Exception as e:
            last = e
        import time
        time.sleep(8 * (attempt + 1))
    raise RuntimeError(f"pollinations: {str(last)[:150]}")


# ------------------------------------------------------------------ main
def main() -> int:
    sb = load_json(WORK / "storyboard.json")
    if not sb:
        log(STAGE, "ERROR: falta work/storyboard.json")
        return 1
    provider = env("IMAGE_PROVIDER", "none").lower()
    key = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
    client = None
    if provider in ("gemini", "auto") and key:
        from google import genai
        client = genai.Client(api_key=key)
    elif provider == "gemini":
        log(STAGE, "IMAGE_PROVIDER=gemini pero falta GEMINI_API_KEY; uso local")
    SCENE_DIR.mkdir(parents=True, exist_ok=True)

    made = {"cache": 0, "gemini": 0, "local": 0}  # "gemini" = cualquier IA
    for scene in sb.get("scenes", []):
        if scene.get("visual_mode") != "ai_3d_scene":
            continue
        prompt = f"{scene.get('image_prompt') or scene.get('headline', '')}. {STYLE}"
        h = hashlib.md5(f"{STYLE_VERSION}|{prompt}".encode()).hexdigest()[:14]
        ai_path, local_path = SCENE_DIR / f"ai_{h}.jpg", SCENE_DIR / f"local_{h}.jpg"
        if ai_path.exists():
            scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", "ai"
            made["cache"] += 1
            continue
        if provider == "pollinations":
            try:
                cover(pollinations_render(prompt, int(h[:8], 16) % 1_000_000)).save(ai_path, quality=92)
                scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", "ai:pollinations"
                made["gemini"] += 1
                log(STAGE, f"{scene['id']}: imagen IA (pollinations)")
                continue
            except Exception as e:
                log(STAGE, f"{scene['id']}: pollinations fallo ({e}); fondo local")
        if client is not None:
            try:
                img, model = gemini_render(client, prompt)
                cover(img).save(ai_path, quality=92)
                scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", f"ai:{model}"
                made["gemini"] += 1
                log(STAGE, f"{scene['id']}: imagen IA ({model})")
                continue
            except Exception as e:
                log(STAGE, f"{scene['id']}: IA fallo ({str(e)[:120]}); fondo local")
                if env("REQUIRE_AI_IMAGES", "0") == "1":
                    return 1
        if not local_path.exists():
            local_render(prompt, int(h[:8], 16)).save(local_path, quality=90)
        scene["imagePath"], scene["image_source"] = f"scenes/{local_path.name}", "local"
        made["local"] += 1

    save_json(WORK / "storyboard.json", sb)
    log(STAGE, f"OK -> {made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
