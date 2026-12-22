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
recreaciones animadas, procesos, cifras. El espectador quiere ver COSAS MOVERSE Y PASAR, no tarjetas con texto ni iconos
sueltos. La regla de oro: CADA VISUAL ILUSTRA LITERALMENTE LA FRASE QUE SE ESTA DICIENDO EN ESE MOMENTO.
Si la frase dice "le llego un mensaje" -> phone_chat. "La llamo once veces" -> phone_call count 11. "Estaba a cuarenta
minutos" -> map_route "40 min". "El barco choco con el iceberg" -> V_sim (sea) con el barco, el iceberg y explode/vanish.
"El taxi la siguio por la ciudad" -> V_sim (street) con dos actores. "Asi se fabrica" -> V_flow. "1 de cada 10" -> V_icons.
"Un Formula 1" -> illustration con motion drive.
EXPLICAR = ANIMAR: cuando una frase dice COMO FUNCIONA algo, POR QUE pasa o QUE CAMBIA, no pongas una imagen quieta: pide "V_anim" y
describe en "idea", en ESPAÑOL, que se ve, que mueve a que y que provoca. Sirve para CUALQUIER tema. Ejemplos de idea: "tres rotores con letras: cada
tecla gira el primero una letra; al dar la vuelta empuja al segundo"; "la camara de la esclusa se llena con agua del lago y el barco sube
flotando hasta su nivel"; "la cafeina se mete en el receptor y la adenosina llega, choca y se va". Entre 2 y 4 por video si el tema
explica algo (si es pura historia o biografia, 0 o 1). Una V_anim va SOLA en su escena, para que dure toda la frase; si la explicacion
sigue en la frase siguiente, usa otra V_anim con "continue": true.
Ya hay tres mecanismos listos, usalos cuando sean exactamente eso:
cadena, piñon, corona, kit de arrastre, relacion -> V_chain; engranes, caja de cambios, reduccion -> V_gears; motor, pistones,
cilindros, explosion en el motor -> V_engine. Si la frase dice que pasa al cambiar los dientes, usa 2 drives/trains para que se
VEA la diferencia (ej. corona 42 vs 46: la rueda gira mas lento con 46). Combina: illustration de la moto completa -> V_chain
del kit funcionando -> illustration de la pieza gastada.
Las ilustraciones SIGUEN la explicacion paso a paso, una pieza distinta por frase. Ejemplo "como funciona el kit de arrastre
de una moto": "sport motorcycle side view" -> "motorcycle front sprocket gear" -> "motorcycle rear sprocket with teeth" ->
"metal roller chain links close-up" -> "worn chain and sprocket set". Nunca la misma imagen (ni casi la misma) dos veces.

Reglas:
1. Devuelve SOLO JSON: {{"id": "{id}", "scenes": [ [visual, visual?], ... ]}} con EXACTAMENTE {n} elementos (uno por escena, en orden).
2. Cada elemento es una lista de 1 o 2 visuales. Usa 2 visuales cuando la escena tenga mas de 10 palabras: el primero ilustra
   la primera mitad de la frase y el segundo la segunda mitad. Un visual: {{"template": ..., "params": {{...}}, "pill": "TEXTO"}}.
3. Usa SOLO plantillas e iconos del catalogo. Textos dentro de params en español, cortos y sacados de la narracion.
4. Cifras: SOLO numeros que aparecen textuales en la narracion o en facts. Prohibido inventar cifras, porcentajes, fechas u horas.
5. IMAGENES Y ANIMACION PRIMERO: al menos 6 de cada 10 visuales son cosas que se VEN y se mueven: V_anim (para
   explicar), illustration (lo mas visual: pide muchas), V_sim, map_route, street_car, house_night, phone_chat, phone_call, phone_app, map_pin, car_rear.
6. TEXTO Y DATOS AL MINIMO: big_number, bars, line_chart, versus2d, coin_stacks, receipt, timeline2d, calendar, choice_ab,
   V_icons, V_flow e icon_card (tarjetas con texto e iconos) juntas son maximo 1 de cada 5 visuales, y solo para la cifra o el
   dato MAS importante del video. icon_card y V_flow maximo 1 cada una. Años en timeline2d, calendar o newspaper.
7. "pill" = 1 a 3 palabras en MAYUSCULAS solo cuando ayude (una cifra clave o un nombre); maximo 1 de cada 3 visuales y nunca
   en plantillas que ya traen su propio texto.
8. Textos cortos: ningun texto dentro de params pasa de 6 palabras (salvo mensajes de chat y quote, max 14). Pantallas limpias.
9. Variedad: no repitas la misma plantilla en visuales consecutivos salvo que la historia siga en el mismo lugar (el mismo chat
   recibiendo otro mensaje, el mismo V_sim con el siguiente tramo). Continuidad: mismos nombres de personas en todo el video.
10. illustration: ilustracion low poly generada de un objeto, vehiculo, animal, edificio, herramienta o lugar CONCRETO de la
   frase; si la frase es abstracta, elige el objeto concreto que la representa (precio que cae -> "old leather books stacked
   on a wooden table"; conocimiento -> "medieval printing press with paper sheets"). "subject" en ingles y muy visual, "icon" de
   respaldo y "motion" (drive vehiculos, drop si cae, spin, zoom, float). Entre 7 y 12 por video, objetos distintos; nunca
   personas especificas, caras, texto ni logos/marcas.
11. La primera escena es el gancho: el visual mas impactante y con mas movimiento de la historia (V_sim, illustration o phone)."""


DATA_T = {"big_number", "bars", "line_chart", "versus2d", "coin_stacks", "receipt", "timeline2d", "calendar", "icon_card",
          "choice_ab", "V_icons", "V_flow"}
ANIM_T = {"V_anim", "V_lab", "V_sim", "V_chain", "V_gears", "V_engine", "illustration", "map_route", "street_car", "house_night", "phone_chat", "phone_call", "phone_app",
          "map_pin", "car_rear"}


def long_texts(p, key=""):
    """textos de mas de 6 palabras dentro de params (los chats y citas pueden ser mas largos)."""
    if key in ("messages", "quote", "subject", "question", "idea"):
        return []
    if isinstance(p, dict):
        return [x for k, v in p.items() for x in long_texts(v, k)]
    if isinstance(p, list):
        return [x for v in p for x in long_texts(v, key)]
    return [p] if isinstance(p, str) and len(p.split()) > 6 else []


def font_icons() -> set[str]:
    """todos los iconos que el motor si puede dibujar (la fuente tiene muchos mas que el catalogo): evita reintentos en vano."""
    for d in (Path(__file__).resolve().parent.parent / "render" / "engine2d", Path(__file__).resolve().parent.parent.parent / "faceless-render" / "engine2d"):
        f = d / "fonts" / "fa_icons.json"
        if f.exists():
            return set(load_json(f, {}))
    return set()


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
    tpls, icons = CAT.get("templates", {}), set(CAT.get("icons", [])) | font_icons()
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
            if v["template"] == "V_anim":   # la idea no sale en pantalla; las etiquetas de la receta se revisan en 2_93_animate
                if len(str(p.get("idea", "")).split()) < 8 and not p.get("continue"):
                    errs.append(f"escena {i}: V_anim necesita una 'idea' concreta (que piezas, que mueve a que, que provoca)")
                    continue
                b = []
            elif v["template"] in ("V_chain", "V_gears", "V_engine"):   # dientes: solo se revisan si se muestran en pantalla
                txt = [p.get("title", "")] + [d.get(k, "") for d in (p.get("drives") or p.get("trains") or []) if isinstance(d, dict)
                                              for k in ("label", "note")]
                if p.get("show_numbers"):
                    txt += [str(x) for d in (p.get("drives") or []) if isinstance(d, dict) for x in (d.get("front"), d.get("rear"))]
                    txt += [str(x) for d in (p.get("trains") or []) if isinstance(d, dict) for x in (d.get("teeth") or [])]
                b = bad_numbers(txt, allowed) + bad_numbers(v.get("pill", ""), allowed)
            elif v["template"] == "V_sim":   # coordenadas y tiempos no son cifras: solo se revisan los textos
                txt = [a.get("label", "") for a in (p.get("actors") or []) if isinstance(a, dict)]
                txt += [e.get("text", "") for e in (p.get("events") or []) if isinstance(e, dict)]
                txt += [q.get("label", "") for q in (p.get("places") or []) if isinstance(q, dict)] + [p.get("clock") or ""]
                b = bad_numbers(txt, allowed) + bad_numbers(v.get("pill", ""), allowed)
            else:
                b = bad_numbers(p, allowed) + bad_numbers(v.get("pill", ""), allowed)
            if b:
                errs.append(f"escena {i}: cifras inventadas {sorted(set(b))} (no estan en el guion)")
                continue
            lt = long_texts(p)
            if lt:
                errs.append(f"escena {i}: textos demasiado largos en pantalla ({'; '.join(map(str, lt[:2]))}); max 6 palabras")
                continue
            good.append(v)
        if len(good) > 1 and any(v["template"] == "V_anim" for v in good):
            good = [next(v for v in good if v["template"] == "V_anim")]   # sola: necesita toda la frase para entenderse
        out.append(good)
    subs = []   # ilustraciones repetidas: la misma pieza dos veces no cuenta nada nuevo
    STOP = {"a", "an", "the", "of", "with", "and", "on", "in", "view", "side", "front", "close", "up", "low", "poly", "3d", "isolated"}
    for i, g in enumerate(out):
        for v in g:
            if v["template"] != "illustration":
                continue
            w = {x for x in re.findall(r"[a-z]+", str((v.get("params") or {}).get("subject", "")).lower()) if x not in STOP}
            for j, w2 in subs:
                if w and w2 and len(w & w2) / len(w | w2) >= 0.6:
                    errs.append(f"escena {i}: la ilustracion repite la de la escena {j}; usa otra pieza u objeto distinto del tema")
                    break
            subs.append((i, w))
    flat = [v["template"] for g in out for v in g]
    if flat and flat.count("icon_card") > 1:
        errs.append(f"usaste icon_card {flat.count('icon_card')} veces; maximo 1. Cambialas por V_sim, V_flow o illustration")
    na_ = flat.count("V_anim")
    if na_ > 6:
        errs.append(f"{na_} V_anim; maximo 6 contando las que continuan")
    if flat and flat.count("illustration") < min(7 - min(3, na_), len(flat) // 3):
        errs.append(f"solo {flat.count('illustration')} illustration; pide entre 7 y 10 (objetos concretos distintos de las frases)")
    if flat.count("illustration") > 12:
        errs.append(f"{flat.count('illustration')} illustration; maximo 12 (solo se generan 12). Cambia las de menos peso por phone_*, map_*, house_night, street_car o V_sim")
    for tp, mx in (("V_flow", 1), ("V_icons", 1), ("big_number", 2)):
        if flat.count(tp) > mx:
            errs.append(f"usaste {tp} {flat.count(tp)} veces; maximo {mx}. Cambia las de menos peso por V_sim, phone_*, map_* o illustration")
    nd, na = sum(t in DATA_T for t in flat), sum(t in ANIM_T for t in flat)
    if flat and nd > max(1, len(flat) // 5):
        errs.append(f"{nd} visuales de datos/iconos de {len(flat)}; maximo {max(1, len(flat) // 5)}. Cambia los menos importantes por visuales con movimiento")
    if flat and na < len(flat) * 0.6:
        errs.append(f"solo {na} visuales animados de {len(flat)}; necesito al menos {int(len(flat) * 0.6 + 0.99)} (illustration, V_sim, phone_*, map_route...)")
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
    if best:   # tope duro: solo se generan 12 imagenes; las que sobran (repartidas) se vuelven la plantilla animada mas cercana
        ill = [(i, k) for i, g in enumerate(best) for k, v in enumerate(g) if v["template"] == "illustration"]
        for i, k in ill[12:]:
            v = best[i][k]
            best[i][k] = {"template": "icon_card", "params": {"icons": [v.get("params", {}).get("icon") or "lightbulb"]}}
        if len(ill) > 12:
            log(STAGE, f"{len(ill)} ilustraciones pedidas: se quedan 12")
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
