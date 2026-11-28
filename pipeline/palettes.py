"""Paletas y estilos deterministas por tema/categoría (nunca dos videos seguidos iguales)."""
from __future__ import annotations

import hashlib

from common import ROOT, load_json

PALETTES_PATH = ROOT / "config" / "palettes.json"
USED_MEDIA_PATH = ROOT / "data" / "used_media.json"

DEFAULT_PALETTE = {
    "id": "dark_tech_emerald",
    "name": "Dark Tech Emerald",
    "bgTop": "#0B0F19",
    "bgBottom": "#131B2E",
    "surface": "#131B2E",
    "gridColor": "rgba(16,185,129,0.26)",
    "glowColor": "rgba(59,130,246,0.20)",
    "cubeColors": ["#10B981", "#3B82F6", "#34D399", "#60A5FA"],
    "accent": "#3B82F6",
    "win": "#10B981",
    "lose": "#EF4444",
    "neutral": "#3B82F6",
    "crash": "#EF4444",
    "white": "#FFFFFF",
    "muted": "#94A3B8",
    "ink": "#060911",
    "subtitleActive": "#FFFFFF",
    "subtitleKeyword": "#10B981",
    "subtitleBg": "rgba(11,15,25,0.62)",
    "subtitleStyle": "pill",
    "transition": "fade_scale",
}

# Afinidad semántica de paletas por categoría (incluye las 4 editoriales + variedad de las 12 base)
CATEGORY_PALETTES: dict[str, list[str]] = {
    # Finanzas
    "interes_compuesto": ["dark_tech_emerald", "forest_jade", "midnight_emerald", "velvet_teal"],
    "dividendos_reinvertidos": ["dark_tech_emerald", "forest_jade", "arctic_cobalt", "deep_ocean"],
    "ahorro_periodico": ["dark_tech_emerald", "velvet_teal", "midnight_emerald", "arctic_cobalt"],
    "crisis_historicas": ["crisis_crimson_slate", "crimson_slate", "copper_dusk", "plum_coral"],
    "errores_inversionistas": ["crisis_crimson_slate", "crimson_slate", "indigo_sunset", "plum_coral"],
    "tasas_e_inflacion_2022": ["crisis_crimson_slate", "copper_dusk", "gold_horizon_obsidian", "crimson_slate"],
    "oro_vs_mercado": ["gold_horizon_obsidian", "obsidian_gold", "copper_dusk", "indigo_sunset"],
    "comparativas_decadas": ["gold_horizon_obsidian", "obsidian_gold", "royal_violet", "dark_tech_emerald"],
    "bonos_vs_acciones": ["arctic_cobalt", "dark_tech_emerald", "deep_ocean", "gold_horizon_obsidian"],
    "timing_mercado": ["crisis_crimson_slate", "gold_horizon_obsidian", "dark_tech_emerald", "royal_violet"],
    # Multi-tema no financiero
    "ciencia": ["neon_midnight_cyan", "deep_ocean", "graphite_cyan", "arctic_cobalt"],
    "tecnologia": ["neon_midnight_cyan", "dark_tech_emerald", "graphite_cyan", "royal_violet"],
    "psicologia": ["royal_violet", "indigo_sunset", "crisis_crimson_slate", "plum_coral"],
    "historia": ["gold_horizon_obsidian", "obsidian_gold", "copper_dusk", "crimson_slate"],
    "economia": ["gold_horizon_obsidian", "dark_tech_emerald", "copper_dusk", "arctic_cobalt"],
    "salud": ["forest_jade", "velvet_teal", "neon_midnight_cyan", "dark_tech_emerald"],
    "negocios": ["dark_tech_emerald", "gold_horizon_obsidian", "midnight_emerald", "graphite_cyan"],
    "curiosidades": ["neon_midnight_cyan", "royal_violet", "indigo_sunset", "velvet_teal"],
    "autos": ["crisis_crimson_slate", "gold_horizon_obsidian", "neon_midnight_cyan", "copper_dusk"],
    "aviacion": ["arctic_cobalt", "neon_midnight_cyan", "deep_ocean", "graphite_cyan"],
    "motos": ["crimson_slate", "copper_dusk", "crisis_crimson_slate", "indigo_sunset"],
    "lugares": ["forest_jade", "gold_horizon_obsidian", "deep_ocean", "velvet_teal"],
    "fenomenos": ["royal_violet", "neon_midnight_cyan", "indigo_sunset", "arctic_cobalt"],
}


def load_palettes() -> list[dict]:
    data = load_json(PALETTES_PATH, None)
    if isinstance(data, list) and data:
        return data
    return [DEFAULT_PALETTE]


def _hash_int(key: str) -> int:
    digest = hashlib.sha256((key or "default").strip().lower().encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def base_palette_index(topic_key: str, n: int) -> int:
    return _hash_int(topic_key) % max(1, n)


def _infer_category(topic_text: str) -> str:
    t = (topic_text or "").lower()
    if any(k in t for k in ("oro", "gold", "lingote")):
        return "oro_vs_mercado"
    if any(k in t for k in ("crisis", "crash", "desplome", "panico", "pánico", "2008", "puntocom")):
        return "crisis_historicas"
    if any(k in t for k in ("cerebro", "sesgo", "psicolog", "memoria", "sueño", "dopamina")):
        return "psicologia"
    if any(k in t for k in ("salud", "cuerpo", "corazon", "corazón", "dormir", "cafeina", "cafeína")):
        return "salud"
    if any(k in t for k in ("historia", "imperio", "guerra", "siglo", "antiguo", "roma")):
        return "historia"
    if any(k in t for k in ("algoritmo", "internet", "chip", "satelite", "satélite", "ia ", "inteligencia artificial", "gps")):
        return "tecnologia"
    if any(k in t for k in ("espacio", "luz", "atomo", "átomo", "oceano", "océano", "planeta", "fisica", "física")):
        return "ciencia"
    return ""


def last_used_palette_id(exclude_video_id: str | None = None) -> str | None:
    um = load_json(USED_MEDIA_PATH, None) or {}
    for entry in reversed(um.get("videos", [])):
        if exclude_video_id and entry.get("video_id") == exclude_video_id:
            continue
        pid = entry.get("palette_id")
        if pid:
            return str(pid)
    return None


def pick_palette(
    topic_id: str,
    topic_text: str = "",
    prev_palette_id: str | None = None,
    category: str = "",
) -> dict:
    """Elige una paleta determinista por topic_id y categoría; nunca repite la del video anterior."""
    palettes = load_palettes()
    by_id = {p["id"]: p for p in palettes}
    key = (topic_id or topic_text or "default").strip()
    cat = (category or _infer_category(topic_text)).strip().lower()
    preferred = [by_id[pid] for pid in CATEGORY_PALETTES.get(cat, []) if pid in by_id]
    pool = preferred if preferred else palettes

    idx = _hash_int(key) % len(pool)
    chosen = pool[idx]
    prev = prev_palette_id if prev_palette_id is not None else last_used_palette_id(exclude_video_id=topic_id or None)
    if prev and chosen["id"] == prev:
        if len(pool) > 1:
            chosen = pool[(idx + 1) % len(pool)]
        elif len(palettes) > 1:
            all_idx = next((i for i, p in enumerate(palettes) if p["id"] == chosen["id"]), 0)
            chosen = palettes[(all_idx + 1) % len(palettes)]
    return dict(chosen)
