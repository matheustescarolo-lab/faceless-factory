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

RULES = """Eres el director de arte de Shorts verticales ANIMADOS en 2D. El espectador quiere ver COSAS PASAR: personas que
actuan, objetos que se mueven, lugares. NO quiere tarjetas con texto, iconos sueltos ni tablas de datos.
La regla de oro: CADA VISUAL ILUSTRA LITERALMENTE LA FRASE QUE SE ESTA DICIENDO EN ESE MOMENTO, como si fuera una caricatura.
Ejemplos: "la gente pide prestado para un coche" -> monito con chain "DEUDA" mirando un coche (prop car) en una ciudad.
"el ahorro crece solo" -> monito que riega una planta con monedas (prop plant money:true). "le llego un mensaje" -> phone_chat.
"Estaba a cuarenta minutos" -> map_route con "40 min". "un Formula 1" -> illustration del coche con motion drive.
"los astronautas miraban la Luna" -> monito en custom (night, icono moon/rocket) con look_up.

Reglas:
1. Devuelve SOLO JSON: {{"id": "{id}", "scenes": [ [visual, visual?], ... ]}} con EXACTAMENTE {n} elementos (uno por escena, en orden).
2. Cada elemento es una lista de 1 o 2 visuales. Usa 2 visuales cuando la escena tenga mas de 10 palabras: el primero ilustra
   la primera mitad de la frase y el segundo la segunda mitad. Un visual: {{"template": ..., "params": {{...}}, "pill": "TEXTO"}}.
3. Usa SOLO plantillas e iconos del catalogo. Textos dentro de params en español, cortos y sacados de la narracion.
4. Cifras: SOLO numeros que aparecen textuales en la narracion o en facts. Prohibido inventar cifras, porcentajes o fechas.
5. ANIMACION PRIMERO: al menos la MITAD de los visuales son "monito" (cualquier frase sobre personas, dinero, decisiones,
   trabajo, habitos, consumo, riesgo, tiempo...) o escenas con movimiento (illustration, map_route, street_car, house_night,
   phone_chat, phone_call). En temas de ciencia, historia o tecnologia: monito (alguien que observa, construye, viaja, descubre,
   en un lugar "custom" con iconos que digan donde: laboratorio, espacio, mar, fabrica...) + illustration de los objetos.
6. DATOS AL MINIMO: big_number, bars, line_chart, versus2d, coin_stacks, receipt, timeline2d, calendar e icon_card juntas son
   maximo 1 de cada 5 visuales, y solo cuando la frase trae la cifra o el dato MAS importante del video. icon_card maximo 1 en
   todo el video. Si una frase trae cifra pero lo importante es lo que le pasa a alguien, usa monito.
7. "pill" = 1 a 3 palabras en MAYUSCULAS solo cuando ayude (una cifra clave o un nombre); maximo 1 de cada 3 visuales. En
   "monito" no uses pill: las etiquetas de los monitos ya dicen quien es quien.
8. Monito: 1-3 monitos separados (x distinta >= 0.25), cada uno HACE algo (camina con "to", corre, empuja, da, cuenta, cae,
   celebra...). Objetos grandes (casa, coche, planta, balanza) a un lado, no encima de un monito. Mantén los mismos monitos
   (mismo id, etiqueta y color) cuando la historia sigue con ellos, y quedate 2+ visuales seguidos en el mismo lugar.
   "sit"/"type" solo en office, "sleep" en bedroom, "lift" en gym, "water" con una planta.
   La etiqueta dice QUIEN es (una persona o un rol: "MONJE", "GUTENBERG", "TU", "EL BANCO", "INVERSOR"), nunca una idea
   abstracta ("IDEAS", "MUNDO", "CIENCIA"). El lugar tiene que ser el de la frase: podium solo para competencias o rankings,
   track solo para carreras; un taller, un monasterio o un laboratorio se arman con "custom" y 2-3 iconos que lo digan.
9. Variedad: no repitas la misma plantilla de datos en visuales consecutivos. Continuidad de nombres en todo el video.
10. illustration: cuando la frase nombra un objeto, vehiculo, animal, edificio o lugar CONCRETO, pide una ilustracion low poly
   generada: "subject" en ingles y muy visual ("red Formula 1 race car, side view"), "icon" de respaldo y "motion" (drive para
   vehiculos, drop si cae, float si no). Entre 2 y 5 por video; nunca para ideas abstractas, personas especificas ni logos/marcas.
11. La primera escena es el gancho: el visual mas impactante y con mas accion de la historia (casi siempre un monito o una
   illustration)."""


DATA_T = {"big_number", "bars", "line_chart", "versus2d", "coin_stacks", "receipt", "timeline2d", "calendar", "icon_card", "choice_ab"}
ANIM_T = {"monito", "illustration", "map_route", "street_car", "house_night", "phone_chat", "phone_call", "map_pin", "car_rear"}
_MON = []


def _monitos():
    """Reusa la limpieza y las reglas fisicas de los Shorts de monitos (mismo motor)."""
    if not _MON:
        import importlib
        _MON.append(importlib.import_module("monitos"))
    return _MON[0]


def clean_monito(p: dict) -> tuple[dict | None, str]:
    M = _monitos()
    b = M.clean_beat({"template": "S_beat", "duration": 4.0, "params": dict(p, text="x")})
    if not b or not b["params"]["actors"]:
        return None, "monito sin personajes"
    M.rules(b)
    P = b["params"]
    P["text"] = ""
    acts = {e["act"] for a in P["actors"] for e in a["timeline"]}
    if acts <= {"idle"} and not P["props"] and not any(e.get("to") is not None for a in P["actors"] for e in a["timeline"]):
        return None, "monito donde nadie hace nada (pon una accion, un 'to' o un objeto que aparezca)"
    if P["scene"] == "custom" and len(P["set"]["objects"]) < 2:
        return None, "monito custom con menos de 2 iconos"
    return P, ""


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
            if v["template"] == "monito":   # coordenadas y tiempos no son cifras: solo se revisan los textos
                txt = [a.get(k, "") for a in (p.get("actors") or []) if isinstance(a, dict) for k in ("label", "chain")]
                txt += [str(x) for pr in (p.get("props") or []) if isinstance(pr, dict) for x in (pr.get("labels") or [])]
                b = bad_numbers(txt, allowed)
            else:
                b = bad_numbers(p, allowed) + bad_numbers(v.get("pill", ""), allowed)
            if b:
                errs.append(f"escena {i}: cifras inventadas {sorted(set(b))} (no estan en el guion)")
                continue
            if v["template"] == "monito":
                cp, why = clean_monito(p)
                if not cp:
                    errs.append(f"escena {i}: {why}")
                    continue
                v = {"template": "monito", "params": cp}
            good.append(v)
        out.append(good)
    flat = [v["template"] for g in out for v in g]
    if flat and flat.count("icon_card") > 1:
        errs.append(f"usaste icon_card {flat.count('icon_card')} veces; maximo 1. Cambialas por monito o illustration")
    nd, na = sum(t in DATA_T for t in flat), sum(t in ANIM_T for t in flat)
    if flat and nd > max(1, len(flat) // 5):
        errs.append(f"{nd} visuales de datos/iconos de {len(flat)}; maximo {max(1, len(flat) // 5)}. Cambia los menos importantes por monito")
    if flat and na < len(flat) * 0.6:
        errs.append(f"solo {na} visuales animados de {len(flat)}; necesito al menos {int(len(flat) * 0.6 + 0.99)} (monito, illustration, map_route...)")
    pills = [k for k, g in enumerate(out) for v in g if v.get("pill")]
    for k in pills[max(1, len(flat) // 3):]:   # pocas pastillas de texto: se quitan las que sobran
        for v in out[k]:
            v.pop("pill", None)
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
    for attempt in range(4):
        try:
            p = prompt if not errs else prompt + "\n\nCorrige estos errores de tu respuesta anterior:\n- " + "\n- ".join(errs[:25])
            raw = parse_json_loose(gemini_generate(p, temperature=0.6))
            if isinstance(raw, list):
                raw = {"scenes": raw}
            good, errs = check(raw, n, allowed)
            score = (sum(map(len, good)) + sum(v["template"] in ANIM_T for g in good for v in g)
                     - 2 * sum(v["template"] in DATA_T for g in good for v in g) - 3 * len(errs))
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
