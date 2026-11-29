"""Etapa 2.5: imagenes verticales 9:16 para las escenas "ai_3d_scene".

Prioridad por defecto (IMAGE_PROVIDER=none o library):
  1. Biblioteca local 3D (renderer/public/library/index.json): elige por mejor coincidencia
     de tags (usando "visual_tags" del guion + contexto de escena, sin llamadas extra a Gemini).
     Nunca repite una imagen usada en los ultimos 30 videos (data/used_media.json) ni dentro del mismo video.
  2. Fallback: fondo 3D local con assets actuales (renderer/public/assets/*.png).

Proveedores online soportados:
  - IMAGE_PROVIDER=cloudflare: genera imagenes unicas por escena gratis con Cloudflare Workers AI
    (10,000 neurons/dia gratis; por defecto @cf/black-forest-labs/flux-2-klein-4b en 9:16 con respaldo flux-1-schnell).
  - IMAGE_PROVIDER=pollinations|gemini|auto: conservan soporte (con biblioteca y local como respaldo).
Escribe scene["imagePath"] = "library/<archivo>.webp" o "scenes/<archivo>.jpg".
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from common import ASSETS, RENDERER, ROOT, WORK, env, load_json, log, save_json

STAGE = "2_5_visuals"
SCENE_DIR = WORK / "scenes"
LIBRARY_DIR = RENDERER / "public" / "library"
LIBRARY_INDEX = LIBRARY_DIR / "index.json"
STYLE_REF_FILE = LIBRARY_DIR / "_refs" / "style.txt"
USED_MEDIA = ROOT / "data" / "used_media.json"
NO_REPEAT_WINDOW = 30
MAX_MEDIA_HISTORY = 100

W, H = 1242, 2208  # 9:16 con 15 % de margen para Ken Burns
DEFAULT_STYLE = (
    "Semi-realistic stylized 3D editorial illustration rendered in Blender Cycles, physically believable realistic "
    "real-world proportions and coherent engineering/anatomical details with clean subtle faceted 3D surfaces and "
    "tactile materials (matte paint, brushed metal, rubber, glass) — NEVER surreal mashups, NEVER impossible object "
    "fusions, NEVER cartoon candy colors. Focus on ONE clear, unmistakable hero subject directly representing the "
    "scene concept, vibrant lively colors on the main hero subject set against a calm softly lit realistic studio "
    "or uncluttered environment (NEVER pitch-black dark void, NEVER rainbow pastel clutter), warm directional key "
    "lighting with crisp rim light and realistic soft shadows, vertical 9:16 portrait composition with uncluttered "
    "breathing room in the top third and bottom quarter for safe text zones. "
    "STRICTLY FORBIDDEN: NO written text, NO script words, NO narration sentences, NO captions, NO subtitles, "
    "NO floating letters, NO gibberish typography, NO watermarks, NO UI, NO charts."
)
STYLE = (
    STYLE_REF_FILE.read_text(encoding="utf-8").strip()
    if STYLE_REF_FILE.exists() and STYLE_REF_FILE.read_text(encoding="utf-8").strip()
    else DEFAULT_STYLE
)
STYLE_VERSION = "v6_realistic_3d"

# Mapa ligero ingles -> español para aprovechar tambien image_prompt sin llamadas a LLM
EN_TO_ES: dict[str, tuple[str, ...]] = {
    "gold": ("oro", "lingotes"), "bullion": ("oro", "lingotes"), "vault": ("boveda", "banco"),
    "bank": ("banco", "ahorro"), "piggy": ("alcancia", "ahorro"), "coin": ("monedas", "oro"),
    "coins": ("monedas", "oro"), "cash": ("billetes", "dinero"), "money": ("dinero", "billetes"),
    "bills": ("billetes", "dinero"), "bull": ("toro", "bolsa"), "bear": ("oso", "crisis"),
    "wall": ("wall_street", "bolsa"), "street": ("wall_street", "ciudad"), "crash": ("desplome", "crisis", "caida"),
    "collapse": ("desplome", "crisis"), "crisis": ("crisis", "panico"), "panic": ("panico", "miedo"),
    "fear": ("miedo", "panico"), "storm": ("tormenta", "crisis"), "rain": ("lluvia", "triste"),
    "cliff": ("abismo", "riesgo"), "briefcase": ("maletin", "dinero"), "seedling": ("semilla", "crecimiento"),
    "tree": ("arbol", "crecimiento"), "rocket": ("cohete", "subida"), "bubble": ("burbuja", "puntocom"),
    "mask": ("mascarilla", "pandemia"), "pandemic": ("pandemia", "2020"), "covid": ("pandemia", "2020"),
    "empty": ("vacio", "soledad"), "hourglass": ("reloj_de_arena", "tiempo"), "clock": ("reloj", "tiempo"),
    "calendar": ("calendario", "tiempo"), "house": ("casa", "hogar"), "home": ("casa", "hogar"),
    "cart": ("carrito", "inflacion"), "grocery": ("supermercado", "inflacion"), "inflation": ("inflacion", "precios"),
    "happy": ("feliz", "exito"), "smile": ("feliz", "sonrisa"), "smiling": ("feliz", "sonrisa"),
    "calm": ("calma", "paciencia"), "peace": ("paz", "calma"), "older": ("mayor", "retiro"),
    "sad": ("triste", "arrepentimiento"), "nervous": ("nervioso", "estres"), "sweat": ("estres", "panico"),
    "sweating": ("estres", "panico"), "monitor": ("monitor", "puntocom"), "office": ("oficina", "decadas"),
    "scale": ("balanza", "comparativa"), "rates": ("tasas", "interes"), "interest": ("tasas", "interes"),
    "growth": ("crecimiento", "subida"), "rising": ("subida", "crecimiento"), "falling": ("caida", "desplome"),
    "chart": ("grafica", "bolsa"), "skyline": ("ciudad", "rascacielos"), "tower": ("rascacielos", "ciudad"),
    "sunrise": ("amanecer", "futuro"), "sunset": ("atardecer", "futuro"),
}

TENSE_WORDS = {"crisis", "panico", "desplome", "crash", "caida", "miedo", "perdida", "quiebra", "tormenta", "estres", "arrepentimiento", "triste", "riesgo", "burbuja", "inflacion"}
POSITIVE_WORDS = {"feliz", "exito", "ganancia", "crecimiento", "subida", "riqueza", "amanecer", "paz", "retiro", "triunfo", "semilla", "arbol", "cohete", "oro", "victoria"}


def _norm_token(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9_]+", " ", s).strip()


def _tokenize(text: str) -> list[str]:
    raw = _norm_token(text)
    toks = [t for t in raw.split() if len(t) >= 2]
    expanded = list(toks)
    for t in toks:
        if t in EN_TO_ES:
            expanded.extend(EN_TO_ES[t])
    return expanded


def load_library() -> list[dict]:
    idx = load_json(LIBRARY_INDEX, None)
    if not idx or not isinstance(idx.get("images"), list):
        return []
    valid = []
    for item in idx["images"]:
        fn = item.get("file")
        if fn and (LIBRARY_DIR / fn).exists():
            valid.append(item)
    return valid


def load_used_media() -> dict:
    data = load_json(USED_MEDIA, None) or {"window": NO_REPEAT_WINDOW, "videos": []}
    data.setdefault("window", NO_REPEAT_WINDOW)
    data.setdefault("videos", [])
    return data


def blocked_media_ids(used_data: dict, window: int = NO_REPEAT_WINDOW) -> set[str]:
    recent = used_data.get("videos", [])[-window:]
    blocked: set[str] = set()
    for entry in recent:
        for img_id in entry.get("images", []):
            blocked.add(str(img_id))
    return blocked


def record_used_media(video_id: str, topic: str, palette_id: str | None, image_ids: list[str]) -> None:
    data = load_used_media()
    videos = data.get("videos", [])
    videos.append({
        "video_id": video_id,
        "topic": topic,
        "palette_id": palette_id,
        "date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "images": image_ids,
    })
    data["window"] = NO_REPEAT_WINDOW
    data["videos"] = videos[-MAX_MEDIA_HISTORY:]
    save_json(USED_MEDIA, data)


def select_library_image(
    scene: dict,
    library: list[dict],
    blocked: set[str],
    used_in_video: set[str],
    video_id: str,
) -> dict | None:
    """Elige la mejor imagen de la biblioteca.

    Prioridad 0: coincidencia exacta de script_id + scene_id (imagenes pre-generadas a medida para este guion).
    Prioridad 1: mejor coincidencia de visual_tags + contexto sin repetir en los ultimos 30 videos.
    """
    scene_id = str(scene.get("id") or "").strip()
    if video_id and scene_id:
        for img in library:
            if img.get("id") in used_in_video:
                continue
            if str(img.get("script_id") or "") == video_id and str(img.get("scene_id") or "") == scene_id:
                return img

    candidates = [img for img in library if img.get("id") not in blocked and img.get("id") not in used_in_video]
    if not candidates:
        return None

    vtags_raw = scene.get("visual_tags") or []
    if isinstance(vtags_raw, str):
        vtags_raw = [vtags_raw]
    vtags: set[str] = set()
    for t in vtags_raw:
        nt = _norm_token(t).replace(" ", "_")
        if nt:
            vtags.add(nt)
        for sub in _tokenize(t):
            vtags.add(sub)

    ctx_tokens = set(_tokenize(
        f"{scene.get('headline', '')} {scene.get('image_prompt', '')} {scene.get('narration', '')}"
    ))
    all_q = vtags | ctx_tokens

    want_tense = bool(all_q & TENSE_WORDS)
    want_pos = bool(all_q & POSITIVE_WORDS)
    rng = random.Random(f"{video_id}|{scene.get('id', '')}")

    best_img = None
    best_score = -1.0
    for img in candidates:
        img_tags = {_norm_token(t).replace(" ", "_") for t in img.get("tags", [])}
        img_words = set()
        for t in img.get("tags", []):
            img_words.update(_norm_token(t).split())
        cluster = _norm_token(img.get("cluster", "")).replace(" ", "_")
        mood = _norm_token(img.get("mood", ""))

        score = 0.0
        # Coincidencia directa con visual_tags del guion (peso maximo)
        for vt in vtags:
            if vt in img_tags or vt in img_words:
                score += 4.0
            elif len(vt) >= 4 and any(vt in it or it in vt for it in img_words if len(it) >= 4):
                score += 1.8
            if vt == cluster:
                score += 2.0

        # Coincidencia con headline / image_prompt / narration
        for ct in ctx_tokens:
            if ct in img_tags or ct in img_words:
                score += 1.2
            elif len(ct) >= 5 and any(ct in it or it in ct for it in img_words if len(it) >= 5):
                score += 0.5
            if ct == cluster:
                score += 1.5

        # Afinidad emocional (mood)
        if want_tense and not want_pos and mood in ("tense", "dramatic", "moody"):
            score += 1.2
        elif want_pos and not want_tense and mood in ("vibrant", "warm", "hopeful"):
            score += 1.2

        # Desempate determinista para dar variedad cuando hay puntajes similares
        score += rng.uniform(0.0, 0.35)
        if score > best_score:
            best_score = score
            best_img = img

    return best_img


def choose_video_style(
    library: list[dict],
    blocked: set[str],
    needed: int,
    video_id: str = "",
) -> tuple[str | None, list[dict]]:
    """Elige un UNICO estilo visual por video.

    Si existen imagenes dedicadas pre-generadas para este video_id (script_id), prioriza ese estilo
    (ej. realistic_3d) para que todas las escenas del video sean 100% coherentes.
    """
    if video_id:
        dedicated = [img for img in library if str(img.get("script_id") or "") == video_id]
        if dedicated:
            st = str(dedicated[0].get("style") or "realistic_3d").lower()
            pool = [
                img for img in library
                if str(img.get("style") or "").lower() == st
                and (str(img.get("script_id") or "") == video_id or img.get("id") not in blocked)
            ]
            return st, pool

    by_style: dict[str, list[dict]] = {}
    for img in library:
        if img.get("id") in blocked:
            continue
        st = str(img.get("style") or "pixar").lower()
        by_style.setdefault(st, []).append(img)
    if not by_style:
        return None, []
    # Preferencia editorial: realistic_3d -> low_poly -> mayor disponible
    for pref in ("realistic_3d", "low_poly"):
        if pref in by_style and (len(by_style[pref]) >= needed or len(by_style[pref]) >= 4):
            return pref, by_style[pref]
    best_style = max(by_style, key=lambda k: (len(by_style[k]), 2 if k == "realistic_3d" else 1 if k == "low_poly" else 0))
    return best_style, by_style[best_style]


# ------------------------------------------------------------------ util
def cover(img: Image.Image) -> Image.Image:
    img = img.convert("RGB")
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((l, t, l + W, t + H))


# ------------------------------------------------------------------ proveedor local (fallback)
KEYWORDS = [
    ("bank", ("bank", "piggy", "vault", "lobby", "banco", "alcancia")),
    ("money_stack", ("cash", "coin", "money", "seedling", "briefcase", "dinero", "moneda", "oro", "billete")),
    ("chart_crash", ("crash", "falling", "collapse", "storm", "caida", "desplome", "crisis")),
    ("chart_up", ("growth", "rising", "success", "subida", "crecimiento", "exito")),
    ("character_shocked", ("nervous", "sweat", "shock", "fear", "stress", "panic", "mask", "alone", "panico", "miedo")),
    ("character_happy", ("calm", "smile", "happy", "peace", "older", "proud", "feliz", "calma")),
]


def pick_asset(prompt: str, seed: int) -> str:
    p = prompt.lower()
    for name, kws in KEYWORDS:
        if any(k in p for k in kws) and (ASSETS / f"{name}.png").exists():
            return name
    return random.Random(seed).choice(["character_shocked", "character_happy"])


def local_render(prompt: str, seed: int) -> Image.Image:
    rnd = random.Random(seed)
    warm = any(k in prompt.lower() for k in ("golden", "warm", "amber", "seedling", "calm", "smile", "oro"))
    cold = any(k in prompt.lower() for k in ("blue", "night", "storm", "cold", "gloomy", "mask", "crisis"))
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
    for _ in range(18):
        r = rnd.randint(14, 60)
        x, y = rnd.randint(0, W), rnd.randint(0, int(H * 0.6))
        c = rnd.choice([rim1, rim2, (255, 255, 255)])
        g.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v * rnd.uniform(0.15, 0.35)) for v in c))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = Image.fromarray(np.clip(np.asarray(img, dtype=np.int16) + np.asarray(glow, dtype=np.int16), 0, 255).astype(np.uint8))
    floor = Image.new("L", (W, H), 0)
    ImageDraw.Draw(floor).ellipse([W * 0.12, H * 0.74, W * 0.88, H * 0.84], fill=110)
    img.paste((0, 0, 0), (0, 0), floor.filter(ImageFilter.GaussianBlur(40)))
    asset = Image.open(ASSETS / f"{pick_asset(prompt, seed)}.png").convert("RGBA")
    size = int(W * 0.78)
    asset = asset.resize((size, size), Image.LANCZOS)
    shadow = Image.new("RGBA", asset.size, (0, 0, 0, 0))
    shadow.putalpha(asset.getchannel("A").point(lambda a: int(a * 0.55)))
    pos = ((W - size) // 2, int(H * 0.40))
    img.paste(shadow.filter(ImageFilter.GaussianBlur(30)), (pos[0] + 30, pos[1] + 50), shadow.filter(ImageFilter.GaussianBlur(30)))
    img.paste(asset, pos, asset)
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


# ------------------------------------------------------------------ proveedor Cloudflare Workers AI
CF_DEFAULT_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_FALLBACK_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"


class CloudflareQuotaError(RuntimeError):
    """Indica que se agoto la cuota gratuita diaria de 10,000 neurons en Cloudflare."""


_STOP_ES = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al", "en", "con", "sin", "por", "para",
    "que", "como", "cuando", "donde", "quien", "cual", "pero", "sino", "porque", "entonces", "ningun", "ninguno",
    "ninguna", "nadie", "nada", "todo", "todos", "toda", "todas", "este", "esta", "estos", "estas", "ese", "esa",
    "eso", "su", "sus", "tu", "tus", "mi", "mis", "lo", "le", "les", "se", "si", "no", "mas", "muy", "tan", "ya",
    "aun", "solo", "sobre", "entre", "hasta", "desde", "hacia", "tambien", "ademas", "puede", "pueden", "hace",
    "hacer", "han", "ha", "hay", "son", "es", "era", "fue", "ser", "esta", "estan", "tiene", "tienen", "uno",
}


def _visual_keywords(text: str, limit: int = 8) -> str:
    """Extrae palabras visuales sueltas (sin oraciones habladas que FLUX pueda imprimir como texto)."""
    clean = re.sub(r"[¿?¡!\"'«»():;,.]", " ", str(text or ""))
    words = []
    for w in clean.split():
        wn = _norm_token(w)
        if len(wn) >= 3 and wn not in _STOP_ES and not wn.isdigit():
            if w.lower() not in [x.lower() for x in words]:
                words.append(w.lower())
        if len(words) >= limit:
            break
    return ", ".join(words)


_ES_VISUAL_MAP: dict[str, str] = {
    "f1": "Formula 1 race car", "monoplaza": "Formula 1 race car", "autos": "sports car", "auto": "car",
    "aleron": "rear aerodynamic spoiler wing", "alerones": "aerodynamic wings", "alas": "airplane wing",
    "avion": "commercial jet airplane", "aviones": "commercial airplane", "tunel": "curved concrete highway tunnel",
    "motor": "realistic detailed motorsport V6 engine block with metallic turbo pipes",
    "combustible": "transparent fuel system and oil lubrication lines inside a mechanical engine",
    "aceite": "golden motor oil flowing inside mechanical engine tubing",
    "mecanica": "precision mechanical engine gears and pistons", "ingenieria": "precision engineering machinery",
    "velocidad": "sleek high-speed racing car in dynamic forward perspective",
    "viento": "clean aerodynamic airflow over a sleek vehicle body", "flujo": "smooth aerodynamic wind flow",
    "ventana": "commercial airplane oval cabin window showing sky outside", "globo": "pressurized fuselage cross-section",
    "cerebro": "detailed anatomical 3D human brain with softly glowing neural pathways",
    "corazon": "anatomical 3D human heart", "pulmones": "anatomical 3D human lungs",
    "oro": "stacked realistic gleaming gold bullion bars", "banco": "clean modern bank vault door",
    "alcancia": "ceramic piggy bank with metallic coins", "dinero": "neat stack of crisp banknotes",
    "monedas": "gleaming metallic gold coins", "bolsa": "modern glass stock exchange building",
    "crisis": "cracked marble architectural column under stormy overcast sky",
    "biblioteca": "grand ancient classical library with stone columns and scrolls",
    "piramide": "great Egyptian stone pyramid under warm sunlight",
    "microchip": "detailed silicon computer microchip on a clean circuit board",
    "moto": "sleek modern sport motorcycle", "planeta": "detailed 3D ringed planet in soft space light",
}


def _focused_scene_subject(scene: dict, sb: dict) -> str:
    """Elige UN SOLO sujeto concreto, realista y coherente para escenas con image_prompt generico.

    Evita mezclar objetos contradictorios (ej. fusionar un motor gigante encima de un coche)
    y nunca pasa frases habladas en espanol que FLUX pueda escribir como texto en la imagen.
    """
    head_n = _norm_token(scene.get("headline") or "")
    narr_n = _norm_token(scene.get("narration") or "")
    tags_n = [_norm_token(t) for t in (scene.get("visual_tags") or [])]
    topic_n = _norm_token(sb.get("topic") or "")
    scene_txt = f"{head_n} {narr_n} {' '.join(tags_n)}"

    # Reglas de enfoque de un solo sujeto realista cuando la escena habla de una pieza o concepto especifico
    if any(k in scene_txt for k in ("aceite", "refrigerante", "combustible")):
        return (
            "Isolated standalone realistic 3D motorsport V6 engine unit on a clean neutral studio pedestal, "
            "showing brushed metal pistons, turbo manifold, translucent amber oil lines and fuel rail clearly visible (ONLY the engine, NO car body, NO tunnel)"
        )
    if "tunel" in scene_txt and any(k in scene_txt for k in ("ningun equipo", "probado", "por que no", "real")):
        return (
            "Clean realistic 3D interior perspective of a long empty curved modern concrete highway tunnel with smooth asphalt "
            "and warm overhead tunnel lights fading into the distance (empty tunnel, NO car)"
        )
    if ("aleron" in scene_txt or "alas" in scene_txt) and "avion" in scene_txt:
        return (
            "Clean realistic 3D engineering side-by-side comparison: a sleek white commercial jet airplane wing on top and a sleek red "
            "Formula 1 rear carbon spoiler wing below, on a calm bright studio backdrop"
        )
    if any(k in scene_txt for k in ("boca abajo", "techo")) and any(k in f"{scene_txt} {topic_n}" for k in ("f1", "formula", "monoplaza")):
        return (
            "Realistic sleek red Formula 1 race car driving upside down smoothly gripping the curved concrete ceiling of a brightly lit "
            "modern tunnel, physically coherent car proportions and rubber tires touching the tunnel ceiling"
        )
    if any(k in scene_txt for k in ("duplica", "240", "doble")) and any(k in f"{scene_txt} {topic_n}" for k in ("f1", "formula", "monoplaza")):
        return (
            "Dynamic realistic top-down overhead angle of a sleek red Formula 1 race car speeding along a clean curved concrete tunnel lane, "
            "wide front and rear aerodynamic wings and slick rubber tires in crisp realistic proportions"
        )
    if any(k in scene_txt for k in ("aleron", "empuje", "aplasta", "asfalto")) and any(k in f"{scene_txt} {topic_n}" for k in ("f1", "formula", "monoplaza", "autos")):
        return (
            "Realistic sleek red Formula 1 race car in crisp three-quarter rear angle pressing firmly onto dark grey asphalt track, "
            "prominent rear spoiler wing and wide slick tires clearly visible on a calm bright studio horizon"
        )
    if any(k in scene_txt for k in ("leccion", "gravedad")) and any(k in f"{scene_txt} {topic_n}" for k in ("f1", "formula", "monoplaza", "autos")):
        return (
            "Clean realistic 3D studio profile side-view of a sleek red Formula 1 race car resting calmly on a light grey studio floor "
            "with warm soft sunlight and subtle grounded shadow, crisp unmistakable engineering silhouette"
        )
    if any(k in scene_txt for k in ("aceler", "velocidad", "km")) and any(k in f"{scene_txt} {topic_n}" for k in ("f1", "formula", "monoplaza", "autos")):
        return (
            "Realistic sleek red Formula 1 race car captured in crisp low three-quarter front view on clean grey asphalt, "
            "sharp front wing, halo cockpit, wide rubber tires and rear wing in unmistakable real-world proportions"
        )
    if "motor" in scene_txt and any(k in scene_txt for k in ("limite", "falla", "mecanica", "problema")):
        return (
            "Isolated standalone realistic 3D precision mechanical engine block with brushed metal pistons and gears on a clean studio backdrop "
            "(ONLY the engine, NO car body)"
        )

    # Traduccion limpia de tags concretos a ingles (max 2 conceptos coherentes para evitar collages)
    mapped: list[str] = []
    for t in tags_n:
        for tok in t.split():
            if tok in _ES_VISUAL_MAP and _ES_VISUAL_MAP[tok] not in mapped:
                mapped.append(_ES_VISUAL_MAP[tok])
                break
        if len(mapped) >= 2:
            break
    if mapped:
        return f"Single realistic focused 3D hero subject: {', '.join(mapped)}"

    # Respaldo con palabras clave visuales sueltas (nunca oraciones habladas)
    kw = _visual_keywords(f"{scene.get('headline', '')} {' '.join(tags_n)}", limit=5) or _visual_keywords(sb.get("topic") or "", limit=5)
    return f"Single realistic focused 3D hero object representing {kw or 'modern engineering concept'}"


def build_visual_prompt(scene: dict, sb: dict) -> str:
    """Construye el prompt final con realismo coherente, un solo sujeto protagonista y cero texto del guion."""
    raw = str(scene.get("image_prompt") or "").strip()
    generic = (not raw) or raw.lower().startswith("low poly 3d symbolic visual for") or len(raw) < 35
    subject = _focused_scene_subject(scene, sb) if generic else raw
    return f"{subject}. {STYLE}"


def _cf_decode_image(resp) -> Image.Image:
    ctype = (resp.headers.get("content-type") or "").lower()
    if ctype.startswith("image/"):
        img = Image.open(io.BytesIO(resp.content))
        img.load()
        return img
    data = resp.json()
    b64 = None
    if isinstance(data, dict):
        res = data.get("result")
        if isinstance(res, dict):
            b64 = res.get("image")
        elif isinstance(res, str):
            b64 = res
        b64 = b64 or data.get("image")
    if not b64:
        errs = data.get("errors") if isinstance(data, dict) else None
        raise RuntimeError(f"respuesta sin imagen: {str(errs or data)[:180]}")
    if "," in b64[:60]:
        b64 = b64.split(",", 1)[1]
    img = Image.open(io.BytesIO(base64.b64decode(b64)))
    img.load()
    return img


def cloudflare_render(prompt: str, seed: int) -> tuple[Image.Image, str]:
    import requests

    account_id = env("CLOUDFLARE_ACCOUNT_ID").strip()
    api_token = env("CLOUDFLARE_API_TOKEN").strip()
    if not account_id or not api_token:
        raise RuntimeError("faltan CLOUDFLARE_ACCOUNT_ID o CLOUDFLARE_API_TOKEN en .env / Secrets")

    primary = env("CLOUDFLARE_IMAGE_MODEL", CF_DEFAULT_MODEL).strip() or CF_DEFAULT_MODEL
    steps = max(1, min(8, int(env("CLOUDFLARE_IMAGE_STEPS", "4"))))
    models = list(dict.fromkeys([primary, CF_FALLBACK_MODEL]))
    headers = {"Authorization": f"Bearer {api_token}"}

    last_err: Exception | str = "sin respuesta"
    for model in models:
        url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        for attempt in range(2):
            try:
                if "flux-2" in model:
                    # FLUX.2 en Cloudflare usa multipart/form-data y soporta 9:16 nativo (768x1344)
                    files = {
                        "prompt": (None, prompt[:2000]),
                        "width": (None, "768"),
                        "height": (None, "1344"),
                        "steps": (None, str(steps)),
                    }
                    r = requests.post(url, headers=headers, files=files, timeout=120)
                elif "flux-1-schnell" in model:
                    # flux-1-schnell (12B, ~58 neurons/img -> ~170 imgs/dia gratis) genera 1024x1024;
                    # pedimos sujeto centrado con margen lateral para recorte vertical 9:16 limpio.
                    p_sq = f"{prompt[:1860]} Centered subject with generous clean studio margin on left and right sides for vertical 9:16 framing."
                    payload = {"prompt": p_sq, "steps": steps}
                    r = requests.post(url, headers=headers, json=payload, timeout=120)
                else:
                    payload = {
                        "prompt": prompt[:2000],
                        "width": 768,
                        "height": 1344,
                        "num_steps": int(env("CLOUDFLARE_IMAGE_STEPS", "20")),
                        "seed": seed % 2_000_000_000,
                    }
                    r = requests.post(url, headers=headers, json=payload, timeout=120)

                if r.status_code == 200:
                    img = _cf_decode_image(r)
                    if min(img.size) >= 256:
                        return img, model
                    last_err = f"{model}: imagen muy pequena {img.size}"
                else:
                    body = r.text[:220].replace("\n", " ")
                    last_err = f"{model}: HTTP {r.status_code} ({body})"
                    if r.status_code == 429 and ("daily free allocation" in body.lower() or "10,000 neurons" in body.lower()):
                        raise CloudflareQuotaError(last_err)
                    if r.status_code in (400, 401, 403, 404):
                        break  # error de credenciales/esquema: pasar al siguiente modelo o abortar
            except CloudflareQuotaError:
                raise
            except Exception as e:
                last_err = f"{model}: {str(e)[:180]}"
            if attempt == 0:
                time.sleep(3)
        log(STAGE, f"cloudflare intento fallido -> {last_err}")
    raise RuntimeError(f"cloudflare: {last_err}")


# ------------------------------------------------------------------ proveedor Pollinations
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
        time.sleep(8 * (attempt + 1))
    raise RuntimeError(f"pollinations: {str(last)[:150]}")


# ------------------------------------------------------------------ main
def main() -> int:
    sb = load_json(WORK / "storyboard.json")
    if not sb:
        log(STAGE, "ERROR: falta work/storyboard.json")
        return 1
    provider = env("IMAGE_PROVIDER", "none").lower()
    use_library = provider not in ("local_only",)
    has_cf = bool(env("CLOUDFLARE_ACCOUNT_ID").strip() and env("CLOUDFLARE_API_TOKEN").strip())
    if provider == "cloudflare" and not has_cf:
        log(STAGE, "IMAGE_PROVIDER=cloudflare pero faltan CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN; uso biblioteca/local")
    key = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
    client = None
    if provider in ("gemini", "auto") and key:
        from google import genai
        client = genai.Client(api_key=key)
    elif provider == "gemini":
        log(STAGE, "IMAGE_PROVIDER=gemini pero falta GEMINI_API_KEY; uso biblioteca/local")
    SCENE_DIR.mkdir(parents=True, exist_ok=True)

    library_all = load_library() if use_library else []
    used_data = load_used_media()
    blocked = blocked_media_ids(used_data, NO_REPEAT_WINDOW)
    video_id = str(sb.get("topic_id") or hashlib.md5(sb.get("topic", "").encode()).hexdigest()[:10])
    ai_scene_count = sum(1 for s in sb.get("scenes", []) if s.get("visual_mode") == "ai_3d_scene")
    chosen_style, library = choose_video_style(library_all, blocked, ai_scene_count, video_id=video_id)
    used_in_video: set[str] = set()
    chosen_ids: list[str] = []

    if library_all:
        log(STAGE, f"biblioteca: {len(library_all)} total, estilo={chosen_style or 'none'} ({len(library)} disponibles fuera de los ultimos {NO_REPEAT_WINDOW} videos)")

    made = {"library": 0, "cache": 0, "cloudflare": 0, "gemini": 0, "local": 0}
    cf_quota_exhausted = False
    for scene in sb.get("scenes", []):
        if scene.get("visual_mode") != "ai_3d_scene":
            continue
        prompt = build_visual_prompt(scene, sb)
        h = hashlib.md5(f"{STYLE_VERSION}|{prompt}".encode()).hexdigest()[:14]
        ai_path, local_path = SCENE_DIR / f"ai_{h}.jpg", SCENE_DIR / f"local_{h}.jpg"

        # 1) Modo biblioteca local por defecto (none / library)
        if use_library and provider in ("none", "library", "") and library:
            picked = select_library_image(scene, library, blocked, used_in_video, video_id)
            if picked is not None:
                used_in_video.add(picked["id"])
                chosen_ids.append(picked["id"])
                scene["imagePath"] = f"library/{picked['file']}"
                scene["image_source"] = f"library:{picked['id']}"
                made["library"] += 1
                continue

        # 2) Cache o generacion online si IMAGE_PROVIDER lo pide
        if ai_path.exists() and provider in ("cloudflare", "pollinations", "gemini", "auto"):
            scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", "ai"
            made["cache"] += 1
            continue
        if (provider == "cloudflare" or (provider == "auto" and has_cf)) and has_cf and not cf_quota_exhausted:
            try:
                img, model = cloudflare_render(prompt, int(h[:8], 16) % 1_000_000)
                cover(img).save(ai_path, quality=92)
                scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", f"ai:cf:{model}"
                made["cloudflare"] += 1
                log(STAGE, f"{scene['id']}: imagen IA (cloudflare {model})")
                continue
            except CloudflareQuotaError as e:
                cf_quota_exhausted = True
                log(STAGE, f"cloudflare cuota diaria agotada (se reinicia 00:00 UTC); usando biblioteca/local para el resto ({str(e)[:120]})")
                if env("REQUIRE_AI_IMAGES", "0") == "1" and provider == "cloudflare":
                    return 1
            except Exception as e:
                log(STAGE, f"{scene['id']}: cloudflare fallo ({str(e)[:140]}); respaldo biblioteca/local")
                if env("REQUIRE_AI_IMAGES", "0") == "1" and provider == "cloudflare":
                    return 1
        if provider == "pollinations":
            try:
                cover(pollinations_render(prompt, int(h[:8], 16) % 1_000_000)).save(ai_path, quality=92)
                scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", "ai:pollinations"
                made["gemini"] += 1
                log(STAGE, f"{scene['id']}: imagen IA (pollinations)")
                continue
            except Exception as e:
                log(STAGE, f"{scene['id']}: pollinations fallo ({e}); respaldo biblioteca/local")
        if client is not None:
            try:
                img, model = gemini_render(client, prompt)
                cover(img).save(ai_path, quality=92)
                scene["imagePath"], scene["image_source"] = f"scenes/{ai_path.name}", f"ai:{model}"
                made["gemini"] += 1
                log(STAGE, f"{scene['id']}: imagen IA ({model})")
                continue
            except Exception as e:
                log(STAGE, f"{scene['id']}: IA fallo ({str(e)[:120]}); respaldo biblioteca/local")
                if env("REQUIRE_AI_IMAGES", "0") == "1":
                    return 1

        # 3) Respaldo secundario de biblioteca (si online fallo)
        if use_library and library:
            picked = select_library_image(scene, library, blocked, used_in_video, video_id)
            if picked is not None:
                used_in_video.add(picked["id"])
                chosen_ids.append(picked["id"])
                scene["imagePath"] = f"library/{picked['file']}"
                scene["image_source"] = f"library:{picked['id']}"
                made["library"] += 1
                continue

        # 4) Fallback final: assets locales actuales
        tag_hint = " ".join(scene.get("visual_tags") or [])
        if not local_path.exists():
            local_render(f"{tag_hint} {prompt}", int(h[:8], 16)).save(local_path, quality=90)
        scene["imagePath"], scene["image_source"] = f"scenes/{local_path.name}", "local"
        made["local"] += 1

    palette_id = (sb.get("palette") or {}).get("id")
    record_used_media(video_id, sb.get("topic", ""), palette_id, chosen_ids)
    save_json(WORK / "storyboard.json", sb)
    log(STAGE, f"OK -> {made} (paleta={palette_id}, usados={chosen_ids})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
