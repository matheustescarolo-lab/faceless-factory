"""Director 2D (motion graphics estilo historia): Gemini convierte cada frase del guion en 1-2 visuales literales
(celulares, mapas, casas, numeros, comparaciones). Salida: work/shots/<id>.2d.json. Nunca rompe el pipeline."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "director2d"
CAT = load_json(Path(__file__).resolve().parent / "data" / "render2d_catalog.json", {})
FREE_KEYS = {"time", "clock", "date", "day", "weekday", "plate", "month", "values", "lit", "options", "correct"}

RULES = """Eres el director de arte de Shorts verticales en estilo MOTION GRAPHICS 2D de historias (como los videos virales
de "La pijamada"): fondo oscuro calido, celulares con chats y llamadas, mapas desde arriba, casas de noche, coches con faros,
cifras grandes, comparaciones. La regla de oro: CADA VISUAL ILUSTRA LITERALMENTE LA FRASE QUE SE ESTA DICIENDO EN ESE MOMENTO.
Si la frase dice "le llego un mensaje" -> phone_chat o phone_lock con ese mensaje. "La llamo once veces" -> phone_call count 11.
"Estaba a cuarenta minutos" -> map_route minutes "40 min". "Pagaba 5 dolares" -> big_number o receipt con esa cifra.
"Su hermano invirtio a los 25" -> person_card o versus2d. Nunca pongas algo que la frase no menciona.

Reglas:
1. Devuelve SOLO JSON: {{"id": "{id}", "scenes": [ [visual, visual?], ... ]}} con EXACTAMENTE {n} elementos (uno por escena, en orden).
2. Cada elemento es una lista de 1 o 2 visuales. Usa 2 visuales cuando la escena tenga mas de 10 palabras: el primero ilustra
   la primera mitad de la frase y el segundo la segunda mitad. Un visual: {{"template": ..., "params": {{...}}, "pill": "TEXTO"}}.
3. Usa SOLO plantillas e iconos del catalogo. Textos dentro de params en español, cortos y sacados de la narracion.
4. Cifras: SOLO numeros que aparecen textuales en la narracion o en facts. Prohibido inventar cifras, porcentajes o fechas.
   Si una frase no trae cifra, usa visuales sin numeros (icon_card, phone_chat, map_pin, house_night, person_card...).
5. "pill" = 1 a 4 palabras clave en MAYUSCULAS que resumen la frase (como "SU MEJOR AMIGA", "NO CONTESTA", "40 MIN"),
   u omitelo. Maximo una pill por visual.
6. Variedad: no repitas la misma plantilla en visuales consecutivos salvo que la historia siga en el mismo lugar
   (ej. el mismo chat recibiendo un mensaje nuevo). Mantén continuidad: mismos nombres de personas/contactos en todo el video.
7. Temas de dinero/economia: phone_app (saldo/inversion), big_number, bars, line_chart, coin_stacks, receipt, versus2d,
   icon_card (piggy-bank, coins, chart-line, building-columns, hourglass-half...). Temas de ciencia/curiosidades: icon_card,
   big_number, map_pin, versus2d, timeline2d. Historias de personas: phone_*, map_*, street_car, house_night, person_card.
8. icon_card es el ultimo recurso: maximo 1 de cada 4 visuales. Prefiere escenas con accion o datos.
   Historia/noticias/mitos: newspaper (titular + sello), quote_card (lo que alguien dijo o escribio), timeline2d, calendar,
   map_pin (lugares), person_card (personajes). Años (1637, 1990) van en timeline2d, calendar o newspaper, no en big_number.
9. illustration: cuando la frase nombra un objeto, vehiculo, animal, edificio o lugar CONCRETO (un Formula 1, un tulipan,
   el barco Ideal X, la Torre Eiffel, un lingote), pide una ilustracion low poly generada: "subject" en ingles y muy visual
   ("red Formula 1 race car, side view"), "icon" de respaldo y "motion" (drive para vehiculos, drop si cae, float si no).
   Entre 2 y 5 por video; nunca para ideas abstractas, personas especificas ni logos/marcas.
10. La primera escena es el gancho: el visual mas impactante y claro de la historia."""


def norm(x: str) -> str:
    x = x.replace(",", "")
    if "." in x:
        x = x.rstrip("0").rstrip(".")
    return x.lstrip("0") or "0"


def nums(s: str) -> set[str]:
    return {norm(x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", str(s))}


def widen(allowed: set[str]) -> set[str]:
    """'10 mil' == 10,000 == 10K; '1.5 millones' == 1,500,000; 43.8 == 43,8."""
    out = set(allowed)
    for a in allowed:
        try:
            v = float(a)
        except ValueError:
            continue
        for m in (1000, 1_000_000, 1_000_000_000, 0.001, 0.000001):
            w = v * m
            if w >= 1 and abs(w - round(w)) < 1e-6:
                out.add(str(int(round(w))))
            else:
                out.add(norm(f"{w:.6f}"))
        out.add(str(int(v)))
        out.add(str(int(round(v))))
    return out


def bad_numbers(obj, allowed: set[str], key: str = "") -> list[str]:
    if key in FREE_KEYS:
        return []
    if isinstance(obj, dict):
        return [b for k, v in obj.items() for b in bad_numbers(v, allowed, k)]
    if isinstance(obj, list):
        return [b for v in obj for b in bad_numbers(v, allowed, key)]
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        obj = str(obj)
    if isinstance(obj, str):
        return [x for x in nums(obj) if x not in allowed and not (x.isdigit() and int(x) < 10)]
    return []


def check(shots: dict, n: int, allowed: set[str]) -> tuple[list, list[str]]:
    tpls, icons = CAT.get("templates", {}), set(CAT.get("icons", []))
    out, errs = [], []
    sc = shots.get("scenes") or []
    if len(sc) != n:
        errs.append(f"hay {len(sc)} escenas y deben ser {n}")
    for i in range(n):
        items = sc[i] if i < len(sc) else []
        items = items if isinstance(items, list) else [items]
        good = []
        for v in items[:2]:
            if not isinstance(v, dict) or v.get("template") not in tpls:
                errs.append(f"escena {i}: plantilla invalida {v.get('template') if isinstance(v, dict) else v}")
                continue
            p = v.get("params") or {}
            for ic in [p.get("icon")] + list(p.get("icons") or []) + [(p.get(s) or {}).get("icon") for s in ("left", "right") if isinstance(p.get(s), dict)]:
                if ic and ic not in icons:
                    errs.append(f"escena {i}: icono {ic} no existe")
            if re.search(r"\{d\d+\.", json.dumps(v, ensure_ascii=False)):
                errs.append(f"escena {i}: no uses marcadores con llaves {{...}}; escribe la cifra textual de la narracion")
                continue
            b = bad_numbers(p, allowed) + bad_numbers(v.get("pill", ""), allowed)
            if b:
                errs.append(f"escena {i}: cifras inventadas {sorted(set(b))} (no estan en el guion)")
                continue
            good.append(v)
        out.append(good)
    flat = [v["template"] for g in out for v in g]
    if flat and flat.count("icon_card") > max(2, len(flat) // 4):
        errs.append(f"usaste icon_card {flat.count('icon_card')} veces de {len(flat)}; maximo {max(2, len(flat) // 4)}. Cambia varias por plantillas con accion")
    return out, errs


def main() -> int:
    topic = load_json(WORK / "topic.json", {})
    qid = topic.get("queue_id")
    sp, out = WORK / "scripts" / f"{qid}.json", WORK / "shots" / f"{qid}.2d.json"
    if not qid or not sp.exists():
        return 0
    if out.exists():
        log(STAGE, f"{qid}: ya tiene shots 2D")
        return 0
    s = load_json(sp, {})
    scenes = s.get("scenes", [])
    sb = load_json(WORK / "storyboard.json", {})   # narracion con las cifras ya rellenadas (guiones de datos)
    if len(sb.get("scenes", [])) == len(scenes):
        scenes = [{**a, "narration": b.get("narration", a.get("narration", ""))} for a, b in zip(scenes, sb["scenes"])]
    n = len(scenes)
    txt = " ".join(str(x.get("narration", "")) for x in scenes) + " " + json.dumps(s.get("facts", []), ensure_ascii=False)
    txt += " " + json.dumps(sb.get("scenes", []), ensure_ascii=False)
    allowed = widen(nums(txt))
    guion = json.dumps({"title": s.get("title"), "facts": s.get("facts", []),
                        "scenes": [{"i": i, "narration": x.get("narration", ""), "words": len(str(x.get("narration", "")).split())}
                                   for i, x in enumerate(scenes)]}, ensure_ascii=False)
    prompt = (RULES.format(n=n, id=qid) + "\n\nCATALOGO:\n" + json.dumps(CAT, ensure_ascii=False) + "\n\nGUION:\n" + guion)
    out.parent.mkdir(parents=True, exist_ok=True)
    best, errs = None, []
    for attempt in range(3):
        try:
            p = prompt if not errs else prompt + "\n\nCorrige estos errores de tu respuesta anterior:\n- " + "\n- ".join(errs[:25])
            raw = parse_json_loose(gemini_generate(p, temperature=0.6))
            if isinstance(raw, list):
                raw = {"scenes": raw}
            good, errs = check(raw, n, allowed)
            score = sum(map(len, good)) - 2 * sum(v["template"] == "icon_card" for g in good for v in g)
            if best is None or score > best[0]:
                best = (score, good)
            log(STAGE, f"intento {attempt + 1}: {len(errs)} errores " + " | ".join(errs[:4]))
            if not errs:
                break
        except Exception as e:
            log(STAGE, f"intento {attempt + 1} fallo: {str(e)[:150]}")
    best = best[1] if best else None
    if not best or not any(best):
        log(STAGE, "sin shots 2D, build_job usara iconos automaticos")
        return 0
    save_json(out, {"id": qid, "scenes": best})
    flat = [v["template"] for sc in best for v in sc]
    log(STAGE, f"{qid}: {len(flat)} visuales en {n} escenas, {len(set(flat))} plantillas: {', '.join(flat)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(STAGE, f"error: {e}")
        sys.exit(0)
