"""Short "avance" de un video largo: toma el dato mas intrigante del largo, lo cuenta en ~50 s sin revelar todo
y cierra invitando al video completo. Deja el guion en work/scripts/lt-<id>.json y lo pone primero en la cola de Shorts."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "avance"
CATS = ["ciencia", "historia", "tecnologia", "economia", "negocios", "curiosidades", "aviacion", "lugares", "fenomenos"]

PROMPT = """Eres guionista de YouTube Shorts en español neutro (tuteo). Haz el AVANCE de 45-55 segundos de este video largo del canal.
TITULO DEL LARGO: {title}
GUION DEL LARGO:
{scenes}
NOTAS CON FUENTES:
{notes}

Reglas:
- 9 a 11 escenas, cada una 1 frase de 8-18 palabras. Total 110-140 palabras.
- Escena 1: gancho brutal con el momento o dato mas impactante del largo.
- Cuenta lo suficiente para enganchar, pero deja la gran pregunta SIN resolver (curiosidad abierta).
- La ultima escena NO es cierre: termina en suspenso ("y lo que encontraron despues lo cambio todo").
- Usa SOLO hechos y cifras del guion/notas. Cada numero que digas debe estar en "facts" con su fuente (URL de las notas si existe).
- Nada de "en este video", ni pedir like.
Devuelve SOLO JSON:
{{"topic": "tema en una frase", "category": "una de {cats}", "title": "titulo del Short (max 70 caracteres)",
"caption": "1-2 frases con 1-2 emojis", "hashtags": ["#5 etiquetas"],
"facts": [{{"claim": "hecho", "value": "cifra tal cual se narra", "source_url": "https://..."}}],
"scenes": [{{"headline": "2-4 PALABRAS", "narration": "frase", "visual_tags": ["3 etiquetas"]}}]}}"""


def due(history: list) -> bool:
    """De vez en cuando: un avance por cada 2 videos largos."""
    return len(history) % 2 == 1


def make(meta: dict, video_id: str, channel_url: str) -> str | None:
    tid = f"lt-{re.sub(r'[^a-z0-9-]', '', meta['id'])[:36]}"
    if (WORK / "scripts" / f"{tid}.json").exists():
        return None
    raw = None
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(PROMPT.format(
                title=meta.get("title", ""), scenes="\n".join(meta.get("scenes", []))[:9000],
                notes=str(meta.get("notes", ""))[:5000], cats=", ".join(CATS)), temperature=0.8))
            sc = [s for s in (r.get("scenes") or []) if str(s.get("narration", "")).strip()]
            if 8 <= len(sc) <= 12 and r.get("facts"):
                raw = r
                raw["scenes"] = sc
                break
            log(STAGE, f"intento {k + 1}: {len(sc)} escenas, facts={bool(r.get('facts'))}")
        except Exception as e:
            log(STAGE, f"intento {k + 1} fallo: {str(e)[:150]}")
    if not raw:
        return None
    cat = str(raw.get("category", "")).lower()
    scenes = [{"visual_mode": "ai_3d_scene", "headline": str(s.get("headline", "")).upper()[:40],
               "narration": str(s["narration"]).strip(), "_raw": str(s["narration"]).strip(),
               "visual_tags": s.get("visual_tags") or [], "sfx": "impact" if i == 0 else "whoosh_soft",
               "camera_motion": "zoom_in", "image_prompt": f"symbolic visual for {s.get('headline', '')}",
               "overlay_type": "text", "overlay_data": {"text": str(s.get("headline", "")).upper()[:40]}}
              for i, s in enumerate(raw["scenes"])]
    long_url = f"https://youtube.com/watch?v={video_id}"
    script = {"id": tid, "category": cat if cat in CATS else "curiosidades", "script_type": "factual_verified",
              "topic": str(raw.get("topic") or meta.get("title")), "angle_hint": f"Avance del video largo: {meta.get('title', '')}",
              "title": str(raw.get("title") or meta.get("title"))[:70], "caption": str(raw.get("caption", "")),
              "hashtags": raw.get("hashtags") or [], "facts": raw["facts"], "scenes": scenes,
              "long_url": long_url, "channel_url": channel_url, "long_title": meta.get("title", "")}
    save_json(WORK / "scripts" / f"{tid}.json", script)
    qf = WORK / "topics_queue.json"
    q = load_json(qf, {"topics": []})
    if not any(t["id"] == tid for t in q["topics"]):
        q["topics"].append({"id": tid, "topic": script["topic"], "category": script["category"], "angle_hint": script["angle_hint"],
                            "script_type": "factual_verified", "status": "pending", "priority": True,
                            "added_at": dt.date.today().isoformat(), "attempts": 0})
        save_json(qf, q)
    log(STAGE, f"avance listo: {tid} -> {long_url}")
    return tid


if __name__ == "__main__":   # prueba: python pipeline/long_teaser.py <id del largo>
    m = load_json(WORK / "long" / f"{sys.argv[1]}.json", {})
    t = make(m, "TEST123", "https://youtube.com/@prueba")
    print(json.dumps(load_json(WORK / "scripts" / f"{t}.json", {}), ensure_ascii=False, indent=1) if t else "sin avance")
