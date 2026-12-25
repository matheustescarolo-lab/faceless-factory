"""Pregunta final para comentarios: Gemini escribe una pregunta que toca el ego/la curiosidad y pide opinar.
Se agrega como ULTIMA escena narrada del storyboard (la voz la dice) y encabeza la descripcion de YT/FB/IG.
Nunca rompe el pipeline: si Gemini falla usa una pregunta de respaldo."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "pregunta"
FALLBACK = ["Sé honesto: ¿tú lo sabías o te acabas de enterar? Te leo en los comentarios.",
            "¿Tú qué habrías hecho en su lugar? Dímelo en los comentarios.",
            "¿De qué lado estás tú? Comenta y defiende tu respuesta.",
            "¿Crees que eres de los pocos que lo habrían visto venir? Comenta."]

PROMPT = """Escribe la PREGUNTA FINAL de un Short en español (Mexico/LatAm, tuteo) para provocar comentarios.
Debe tocar el ego o la curiosidad y hacer que la gente OPINE y DISCUTA, no que responda un dato. Tecnicas:
- ponerlo en la situacion: "¿Tú habrías...?", "¿Qué harías tú si...?"
- retarlo: "Sé honesto: ...", "¿Te crees capaz de...?", "El 90% falla en esto..." (sin cifras inventadas)
- elegir bando: "¿Equipo A o equipo B?", "¿Quién tuvo la culpa: X o Y?"
- opinion polemica pero segura (sin politica partidista, religion, odio ni temas sensibles).
Reglas: maximo 16 palabras de pregunta + un remate corto para comentar ("Te leo en los comentarios", "Comenta 👇" NO, sin emojis
en la parte narrada). Nada de datos nuevos ni numeros que no esten en el guion. Que suene natural dicho en voz alta.
Devuelve SOLO JSON: {{"question": "<pregunta + remate, se narra>", "screen": "<la pregunta sola, max 10 palabras, para pantalla>",
"caption_hook": "<1 linea para la descripcion que invite a comentar, puede llevar 1 emoji>"}}

TITULO: {title}
GUION:
{narr}"""


def main() -> int:
    sp = WORK / "storyboard.json"
    sb = load_json(sp, {})
    scenes = sb.get("scenes") or []
    if not scenes or sb.get("cta_question"):
        return 0
    if str(sb.get("format", "")) == "corto":   # el final empata con el inicio: la pregunta va en la descripcion, no se narra
        q = (load_json(WORK / "shots3d" / f"{load_json(WORK / 'topic.json', {}).get('queue_id')}.json", {}) or {}).get("question") or {}
        sb["caption"] = "\n\n".join(x for x in (q.get("caption_hook"), sb.get("caption", "")) if x)
        save_json(sp, sb)
        log(STAGE, "formato corto: pregunta solo en la descripcion")
        return 0
    if sb.get("long_url"):   # avance de un video largo
        scenes.append({"narration": "Si te interesó, la historia completa está en nuestro canal. Te dejo el video completo.",
                       "headline": "VIDEO COMPLETO EN EL CANAL", "visual_tags": ["video completo"], "cta": True, "sfx": "ding",
                       "image_prompt": "a glowing play button on a dark cinematic background, dramatic light"})
        sb["scenes"] = scenes
        sb["cta_question"] = "Video completo en el canal"
        save_json(sp, sb)
        log(STAGE, "avance: cierre con invitacion al video largo")
        return 0
    narr = "\n".join(str(s.get("narration", "")) for s in scenes)
    q = (load_json(WORK / "shots3d" / f"{load_json(WORK / 'topic.json', {}).get('queue_id')}.json", {}) or {}).get("question")
    try:
        r = q or parse_json_loose(gemini_generate(PROMPT.format(title=sb.get("title", ""), narr=narr), temperature=0.9))
        q = r if isinstance(r, dict) and r.get("question") and len(str(r["question"]).split()) <= 26 else None
    except Exception as e:
        log(STAGE, f"gemini fallo: {str(e)[:120]}")
    if not q:
        k = int(hashlib.md5(str(sb.get("title", "")).encode()).hexdigest(), 16) % len(FALLBACK)
        q = {"question": FALLBACK[k], "screen": FALLBACK[k].split("?")[0] + "?", "caption_hook": "👇 Te leo en los comentarios"}
    question = str(q["question"]).strip()
    screen = str(q.get("screen") or question.split("?")[0] + "?").strip()
    scenes.append({"narration": question, "headline": screen, "visual_tags": ["pregunta"], "cta": True, "sfx": "ding",
                   "image_prompt": "a giant glowing orange question mark floating in a dark moody room, cinematic, dramatic light"})
    sb["scenes"] = scenes
    sb["cta_question"] = screen
    hook = str(q.get("caption_hook") or "").strip()
    sb["caption"] = "\n\n".join(x for x in (screen, hook, sb.get("caption", "")) if x)
    save_json(sp, sb)
    log(STAGE, f"pregunta: {question}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(STAGE, f"error: {e}")
        sys.exit(0)
