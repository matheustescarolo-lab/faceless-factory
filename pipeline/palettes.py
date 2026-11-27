"""Paletas y estilos deterministas por tema (nunca dos videos seguidos iguales)."""
from __future__ import annotations

import hashlib
from pathlib import Path

from common import ROOT, load_json

PALETTES_PATH = ROOT / "config" / "palettes.json"
USED_MEDIA_PATH = ROOT / "data" / "used_media.json"

DEFAULT_PALETTE = {
    "id": "midnight_emerald",
    "name": "Midnight Emerald",
    "bgTop": "#12124a",
    "bgBottom": "#3b1a6b",
    "gridColor": "rgba(122,162,255,0.35)",
    "glowColor": "rgba(255,210,63,0.18)",
    "cubeColors": ["#FFD23F", "#2EE59D", "#FF5A6E", "#7AA2FF"],
    "accent": "#FFD23F",
    "win": "#2EE59D",
    "lose": "#FF5A6E",
    "neutral": "#7AA2FF",
    "crash": "#FF5A6E",
    "white": "#FFFFFF",
    "ink": "#0b0b1e",
    "subtitleActive": "#FFD23F",
    "subtitleKeyword": "#2EE59D",
    "subtitleBg": "rgba(5,5,12,0.42)",
    "subtitleStyle": "pill",
    "transition": "slide",
}


def load_palettes() -> list[dict]:
    data = load_json(PALETTES_PATH, None)
    if isinstance(data, list) and data:
        return data
    return [DEFAULT_PALETTE]


def base_palette_index(topic_key: str, n: int) -> int:
    digest = hashlib.sha256((topic_key or "default").strip().lower().encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % max(1, n)


def last_used_palette_id(exclude_video_id: str | None = None) -> str | None:
    um = load_json(USED_MEDIA_PATH, None) or {}
    for entry in reversed(um.get("videos", [])):
        if exclude_video_id and entry.get("video_id") == exclude_video_id:
            continue
        pid = entry.get("palette_id")
        if pid:
            return str(pid)
    return None


def pick_palette(topic_id: str, topic_text: str = "", prev_palette_id: str | None = None) -> dict:
    """Elige una paleta determinista por topic_id; si coincide con la del video anterior, avanza 1."""
    palettes = load_palettes()
    key = (topic_id or topic_text or "default").strip()
    idx = base_palette_index(key, len(palettes))
    prev = prev_palette_id if prev_palette_id is not None else last_used_palette_id(exclude_video_id=topic_id or None)
    if prev and len(palettes) > 1 and palettes[idx]["id"] == prev:
        idx = (idx + 1) % len(palettes)
    return dict(palettes[idx])
