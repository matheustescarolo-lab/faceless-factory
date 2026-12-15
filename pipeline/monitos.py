"""Short diario de MONITOS (sin voz, solo musica): una metafora animada con historia (inicio, desarrollo, final;
viaje del heroe cuando aplica) sobre dinero, habitos y mentalidad. Gemini escribe la historia en "beats" para las
plantillas S_beat / S_title del motor 2D (faceless-render/engine2d/stickman.py).

Uso: python pipeline/monitos.py [--id ID]   -> work/monitos_job/job.json + work/monitos/<id>.json (titulo, caption)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "monitos"
QF = WORK / "monitos_queue.json"
JOB = WORK / "monitos_job"
SCENES = ["track", "gym", "city", "rain", "bedroom", "office", "stairs", "mountain", "void", "podium", "bank", "custom"]
ICONS = set("""store shop cart-shopping basket-shopping house house-chimney building city hospital school graduation-cap building-columns landmark church industry warehouse tree tree-city mountain umbrella-beach sun moon cloud cloud-rain snowflake car car-side bus taxi truck motorcycle bicycle plane ship sailboat train-subway anchor fish dog cat horse cow piggy-bank money-bill-wave coins sack-dollar wallet credit-card receipt chart-line chart-column arrow-trend-up arrow-trend-down briefcase laptop computer desktop mobile-screen tv gamepad couch bed bath chair table lightbulb clock hourglass calendar book book-open newspaper envelope phone gift cake-candles mug-hot utensils burger pizza-slice wine-glass champagne-glasses gem crown trophy medal flag rocket fire bolt skull ghost heart heart-crack star hammer wrench screwdriver-wrench toolbox seedling leaf apple-whole lock key shield door-open door-closed stairs road signs-post traffic-light gas-pump bag-shopping shirt glasses dumbbell person-running stethoscope pills syringe brain scale-balanced handcuffs gavel ticket film music guitar camera microphone""".split())
LOOKS = ["day", "dusk", "night", "indoor_warm", "indoor_cool", "dark", "beach", "snow"]
ACTS = ["idle", "walk", "run", "sprint", "tired", "climb", "push", "carry", "sit", "type", "phone", "sleep", "kneel", "crouch",
        "lift", "celebrate", "jump", "fall", "point", "wave", "think", "look_up", "sad"]
PROPS = ["coins", "chart", "boulder", "wall", "finish", "money_rain"]
HOLDS = ["phone", "box", "money", "coins", "bag"]
FX = ["none", "rain", "dust", "sparks", "confetti", "snow"]
MOODS = ["calm", "low", "build", "tense", "high"]
CAMS = ["static", "push", "pull", "follow", "pan"]
COLORS = ["white", "red", "orange", "green", "blue", "gold", "gray", "purple"]

IDEAS = """Eres creador de un canal de Shorts de animacion con monitos (stickman) SIN VOZ, solo musica y textos cortos
(60-70 segundos). Los formatos que mas retienen en este estilo son: METAFORAS con personajes-concepto con etiqueta
("INTERES COMPUESTO" vs "AHORRO EN EL COLCHON", "DEUDA" que jala al heroe, "PACIENCIA" vs "PRISA"), COMPARACIONES de dos
vidas ("el que invierte su salario" vs "el que lo gasta", "TU YO DE 20" vs "TU YO DE 60"), REGLAS explicadas con una historia
(regla del 50/30/20, pagate primero, fondo de emergencia, la regla del 72), MOTIVACION (disciplina vs talento, empezar de
cero, levantarse despues de caer) e INFORMATIVOS simples (como funciona la bolsa, que es la inflacion, por que suben las
acciones, que es un ETF). {trends}
Mezcla los 5 tipos. Historias originales, contadas a nuestra manera (no copies escenas de otros canales).
Ya hechos: {done}
Propon {n} ideas NUEVAS y variadas. Devuelve SOLO JSON: {{"ideas": [{{"id": "slug-corto", "idea": "la historia en 2 frases",
"arc": "inicio / desarrollo / final", "type": "metafora|comparacion|regla|motivacion|informativo", "hero": true|false}}]}}"""

STORY = """Escribe el guion visual de un Short vertical de MONITOS animados, SIN VOZ (solo musica y texto en pantalla).
IDEA: {idea}
ARCO: {arc}

Reglas de historia:
- 13 a 17 beats; cada beat dura 3 a 5.5 s; total 58 a 72 s (el video debe sentirse COMPLETO, sin prisa).
- Beat 1 = GANCHO: el texto mas intrigante ("Dos personas ganan lo mismo...") y ya hay accion.
- INICIO (2-3 beats): presenta a los personajes-concepto con su etiqueta. DESARROLLO (3-5): conflicto, prueba, caida o
  tentacion; el esfuerzo se nota (lluvia, cansancio, empujar, levantar, subir). FINAL (2-3): giro y resultado claro.
  {hero}
- INFORMATIVO/REGLA/COMPARACION: explica con la historia (un beat por idea) y usa props "chart" (crece), "coins" o
  "money_rain" para mostrar dinero. Si usas cifras, que sean ejemplos redondos y marcados ("ejemplo: 10% al año") o datos muy
  conocidos; nada inventado como si fuera dato real.
- Ultimo beat: template "S_title" con la moraleja (max 8 palabras) y "sub" opcional (2a linea corta).
- "text" de cada beat: max 9 palabras, español neutro, *palabra* clave entre asteriscos (1 por texto). Que se entienda sin voz.
- Continuidad: el mismo personaje conserva id, etiqueta y color en todos los beats. Max 3 personajes por beat.
- Cada beat MUESTRA literalmente lo que dice su texto (si dice "colapsa", algo cae; si dice "sube", alguien sube).
  Los objetos tienen sentido con la escena (nada de pesas en una montaña). Sin años ni fechas en textos ni titulo.
- Mood guia la musica y la luz: empieza calm/low, sube a build/tense, climax "high" en el resultado, cierra calm.

Formato de cada beat S_beat ("params"):
  scene: {scenes}
  mood: {moods}   camera: {cams}   scroll: 0 (quieto) a 1.4 (el mundo pasa mientras corren en su lugar)
  text: "..."   fx: {fx}
  actors: [{{"id": "a", "label": "ETIQUETA (1-2 palabras)", "color": {colors}, "x": 0.1-0.9, "face": "left|right" (opcional),
            "size": 0.8-1.2, "speed": 0.6-1.4, "place": 1|2|3 (solo podium), "hold": {holds} (opcional),
            "timeline": [{{"at": 0-1, "act": {acts}, "to": 0.1-0.9 (opcional, se mueve hasta ahi)}}]}}]
  props (opcional): [{{"kind": {props}, "x": 0-1, "size": 0.6-1.4, "at": 0-1, "count": 0.3-1.5}}]
Movimiento natural: casi siempre "walk"; "run"/"sprint" solo en carreras o persecuciones (pista o calle). Para que alguien
llegue a un lugar usa "to" (camina hasta ahi). En track/city/rain el que va primero en "actors" es el protagonista: la camara
lo sigue y el fondo avanza a su paso. "sit"/"type" van en office (se sienta en su silla frente a la computadora).
ESCENARIO NUEVO ("custom"): si ningun escenario fijo encaja (supermercado, hospital, escuela, playa, casa, banco de
la calle, fabrica, parque...), usa scene "custom" con "set": {{"look": {looks}, "skyline": "city|hills|trees|none",
"light": "sun|moon|lamp|window|none", "objects": [{{"icon": uno de [{icons}], "x": 0-1, "size": 0.5-2,
"color": opcional, "layer": "back|front"}}] (2-6 objetos que digan claramente DONDE estamos)}}.
Ideas de puesta: pista = competencia; gym = esfuerzo en soledad; rain = momento duro; bedroom = despertar temprano o flojera;
office = trabajo/estudio de noche; stairs = progreso paso a paso; mountain = meta lejana; bank = dinero; podium = resultado;
void = reflexion. Con scroll>0 los que corren se quedan en su lugar y el mundo pasa.

Devuelve SOLO JSON:
{{"title": "titulo para YouTube (max 70 caracteres, con gancho)", "caption": "1-2 frases + pregunta al publico",
"hashtags": ["#5 etiquetas"],
"beats": [{{"template": "S_beat", "duration": 4.0, "params": {{...}}}}, ..., {{"template": "S_title", "duration": 3.5,
"params": {{"text": "...", "sub": "...", "act": "idle"}}}}]}}"""


def ensure_queue() -> dict:
    q = load_json(QF, {"items": []})
    if sum(1 for i in q["items"] if i.get("status") == "pending") >= 3:
        return q
    done = ", ".join(i["idea"][:60] for i in q["items"][-25:])
    trends = ""
    try:   # que Gemini vea que metaforas y comparaciones animadas funcionan hoy (si hay cuota de busqueda)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import long_video
        trends = long_video.gemini_grounded(
            "Busca que temas y metaforas usan hoy los Shorts virales de animacion con monitos (stickman) sin voz sobre dinero, "
            "inversion, habitos y motivacion (p. ej. canales de 'motion habits', 'stickman finance'). Resume en 8 viñetas los "
            "TEMAS y RECURSOS que mas funcionan (no copies videos concretos).")[:2500]
        if trends:
            trends = "Lo que funciona hoy en este estilo (inspiracion, no copiar):\n" + trends
    except Exception as e:
        log(STAGE, f"sin tendencias: {str(e)[:100]}")
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(IDEAS.format(n=10, done=done or "ninguno", trends=trends), temperature=0.95))
            have = {i["id"] for i in q["items"]}
            for it in r.get("ideas", []):
                sid = re.sub(r"[^a-z0-9-]", "", str(it.get("id", "")).lower())[:40]
                if sid and sid not in have and it.get("idea"):
                    q["items"].append({"id": sid, "idea": it["idea"], "arc": it.get("arc", ""), "hero": bool(it.get("hero")),
                                       "type": it.get("type", ""),
                                       "status": "pending", "added": dt.date.today().isoformat()})
            save_json(QF, q)
            log(STAGE, f"cola: {sum(1 for i in q['items'] if i.get('status') == 'pending')} ideas pendientes")
            return q
        except Exception as e:
            log(STAGE, f"ideas intento {k + 1}: {str(e)[:150]}")
    return q


def _num(v, lo, hi, d):
    try:
        return max(lo, min(hi, float(v)))
    except Exception:
        return d


def clean_beat(b: dict) -> dict | None:
    tpl = b.get("template", "S_beat")
    P = b.get("params") or {}
    du = _num(b.get("duration"), 2.6, 6.0, 4.0)
    if tpl == "S_title":
        if not P.get("text"):
            return None
        return {"template": "S_title", "duration": du, "params": {"text": str(P["text"])[:80], "sub": str(P.get("sub", ""))[:70],
                                                                  "act": P.get("act") if P.get("act") in ACTS else "idle"}}
    out = {"scene": P.get("scene") if P.get("scene") in SCENES else "void", "mood": P.get("mood") if P.get("mood") in MOODS else "calm",
           "camera": P.get("camera") if P.get("camera") in CAMS else "push", "scroll": _num(P.get("scroll", 0), 0, 1.6, 0),
           "text": str(P.get("text", ""))[:90], "fx": P.get("fx") if P.get("fx") in FX else "none", "actors": [], "props": []}
    for a in (P.get("actors") or [])[:3]:
        if not isinstance(a, dict):
            continue
        tl = []
        for e in (a.get("timeline") or [])[:5]:
            if isinstance(e, dict) and e.get("act") in ACTS:
                x = {"at": _num(e.get("at", 0), 0, 0.95, 0), "act": e["act"]}
                if e.get("to") is not None:
                    x["to"] = _num(e["to"], 0.05, 0.95, 0.5)
                tl.append(x)
        aa = {"id": str(a.get("id", "a"))[:12], "label": str(a.get("label", ""))[:16], "x": _num(a.get("x", 0.5), 0.05, 0.95, 0.5),
              "color": a.get("color") if a.get("color") in COLORS else "white", "size": _num(a.get("size", 1), 0.6, 1.3, 1),
              "speed": _num(a.get("speed", 1), 0.5, 1.5, 1), "timeline": tl or [{"at": 0, "act": "idle"}]}
        if a.get("face") in ("left", "right"):
            aa["face"] = a["face"]
        if a.get("hold") in HOLDS:
            aa["hold"] = a["hold"]
        if out["scene"] == "podium":
            aa["place"] = int(a["place"]) if a.get("place") in (1, 2, 3, "1", "2", "3") else len(out["actors"]) + 1
        out["actors"].append(aa)
    if out["scene"] == "custom":
        S = P.get("set") if isinstance(P.get("set"), dict) else {}
        objs = [{"icon": o["icon"], "x": _num(o.get("x", 0.5), 0, 1, 0.5), "size": _num(o.get("size", 1), 0.4, 2.2, 1),
                 **({"color": o["color"]} if o.get("color") in COLORS else {}),
                 "layer": "back" if o.get("layer") == "back" else "front"}
                for o in (S.get("objects") or [])[:6] if isinstance(o, dict) and o.get("icon") in ICONS]
        if not objs:
            out["scene"] = "void"
        else:
            out["set"] = {"look": S.get("look") if S.get("look") in LOOKS else "dusk", "objects": objs,
                          "skyline": S.get("skyline") if S.get("skyline") in ("city", "hills", "trees", "none") else "none",
                          "light": S.get("light") if S.get("light") in ("sun", "moon", "lamp", "window", "none") else "none"}
    for pr in (P.get("props") or [])[:4]:
        if isinstance(pr, dict) and pr.get("kind") in PROPS:
            out["props"].append({"kind": pr["kind"], "x": _num(pr.get("x", 0.5), 0, 1, 0.5), "size": _num(pr.get("size", 1), 0.5, 1.5, 1),
                                 "at": _num(pr.get("at", 0), 0, 0.9, 0), "count": _num(pr.get("count", 1), 0.2, 1.6, 1)})
    return {"template": "S_beat", "duration": du, "params": out}


OUTDOOR = {"track", "city", "rain", "mountain", "custom"}


def rules(beat: dict) -> list[str]:
    """Corrige lo que no tiene sentido fisico. Devuelve lo que cambio (para el registro)."""
    if beat["template"] != "S_beat":
        return []
    P, fixed = beat["params"], []
    sc = P["scene"]
    pushes = False
    for a in P["actors"]:
        for e in a["timeline"]:
            act = e["act"]
            new = act
            if act == "lift" and sc != "gym":
                new = "idle"
            elif act in ("type", "sit") and sc not in ("office", "bedroom", "custom", "void"):
                new = "idle"
            elif act == "type" and sc != "office":
                new = "phone"
            elif act == "sleep" and sc != "bedroom":
                new = "sad"
            elif act in ("run", "sprint") and sc not in OUTDOOR:
                new = "walk"
            elif act == "climb" and sc not in ("stairs", "mountain"):
                new = "walk"
            if new != act:
                fixed.append(f"{a['label'] or a['id']}: {act}->{new} en {sc}")
                e["act"] = new
            pushes |= e["act"] == "push"
    keep = []
    for pr in P["props"]:
        if pr["kind"] == "boulder" and not pushes:
            fixed.append("roca sin nadie que la empuje: fuera"); continue
        if pr["kind"] == "finish" and sc != "track":
            fixed.append("meta fuera de la pista: fuera"); continue
        keep.append(pr)
    P["props"] = keep
    if sc == "podium":
        for k, a in enumerate(P["actors"]):
            a.setdefault("place", k + 1)
    return fixed


CRITIC = """Eres el editor de calidad (la "cordura") de un Short animado de monitos SIN VOZ. Revisa la historia beat por beat.
IDEA: {idea}
HISTORIA (JSON): {story}

Busca SOLO problemas reales:
1. La escena/accion no muestra lo que dice el texto (ej.: el texto habla de ahorrar y el monito levanta pesas).
2. Acciones sin sentido para ese personaje o lugar (levantar pesas fuera del gym, correr dentro de una oficina, objetos que no
   tienen que ver).
3. Continuidad: un personaje cambia de etiqueta/color, aparece sin explicacion, o la historia salta sin logica.
4. El arco no se entiende sin voz (falta inicio claro, conflicto o final con resultado).
5. Personajes que se enciman (mismo x) o mas de 3 en un beat.
Para cada beat con problema, reescribe ese beat COMPLETO (mismo formato) usando escenarios fijos o "custom".
Devuelve SOLO JSON: {{"score": 0-10 (sentido general), "problems": ["beat N: ..."], "fixed": [{{"i": N, "beat": {{...}}}}]}}"""


def sanity(story: dict, item: dict) -> dict:
    """Capa de cordura: reglas fisicas + un editor (Gemini) que revisa que cada escena tenga sentido y la corrige."""
    for b in story["beats"]:
        ch = rules(b)
        if ch:
            log(STAGE, "reglas: " + "; ".join(ch))
    for rnd in range(2):
        try:
            r = parse_json_loose(gemini_generate(CRITIC.format(idea=item["idea"], story=json.dumps(
                [{"i": i, **b} for i, b in enumerate(story["beats"])], ensure_ascii=False)), temperature=0.2))
        except Exception as e:
            log(STAGE, f"cordura sin respuesta: {str(e)[:120]}")
            break
        probs = r.get("problems") or []
        log(STAGE, f"cordura ronda {rnd + 1}: {r.get('score')}/10, {len(probs)} problemas {probs[:3]}")
        story["sanity"] = {"score": r.get("score"), "problems": probs}
        if not probs:
            break
        for f in r.get("fixed") or []:
            try:
                i = int(f.get("i"))
                nb = clean_beat(f.get("beat") or {})
                if nb and 0 <= i < len(story["beats"]) and nb["template"] == story["beats"][i]["template"]:
                    rules(nb)
                    story["beats"][i] = nb
            except Exception:
                pass
    # separa a los que arrancan encimados
    for b in story["beats"]:
        acts = b["params"].get("actors") or [] if b["template"] == "S_beat" else []
        xs = sorted(acts, key=lambda a: a["x"])
        for j in range(1, len(xs)):
            if xs[j]["x"] - xs[j - 1]["x"] < 0.22:
                xs[j]["x"] = min(0.9, xs[j - 1]["x"] + 0.25)
    return story


def write_story(item: dict) -> dict:
    hero = ("VIAJE DEL HEROE: mundo normal -> llamado -> prueba y caida (momento mas oscuro, mood low/rain) -> "
            "se levanta -> victoria (high).") if item.get("hero") else ""
    best = None
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(STORY.format(
                idea=item["idea"], arc=item.get("arc", ""), hero=hero, scenes="|".join(SCENES), moods="|".join(MOODS),
                cams="|".join(CAMS), fx="|".join(FX), colors="|".join(COLORS), holds="|".join(HOLDS), acts="|".join(ACTS),
                props="|".join(PROPS), looks="|".join(LOOKS), icons=" ".join(sorted(ICONS))), temperature=0.8))
            beats = [b for b in (clean_beat(x) for x in r.get("beats", []) if isinstance(x, dict)) if b]
            total = sum(b["duration"] for b in beats)
            ok = 12 <= len(beats) <= 18 and 56 <= total <= 74 and beats[-1]["template"] == "S_title" and any(
                b["params"].get("mood") == "high" for b in beats if b["template"] == "S_beat")
            log(STAGE, f"historia intento {k + 1}: {len(beats)} beats, {total:.0f}s, ok={ok}")
            if ok:
                r["beats"] = beats
                return r
            if beats and (best is None or abs(total - 65) < abs(sum(b["duration"] for b in best["beats"]) - 65)):
                r["beats"] = beats; best = r
        except Exception as e:
            log(STAGE, f"historia intento {k + 1} fallo: {str(e)[:150]}")
    if not best:
        raise RuntimeError("sin historia")
    if best["beats"][-1]["template"] != "S_title":
        best["beats"].append({"template": "S_title", "duration": 3.5, "params": {"text": best.get("title", "")[:60], "act": "idle"}})
    return best


def main() -> int:
    q = ensure_queue()
    want = sys.argv[sys.argv.index("--id") + 1] if "--id" in sys.argv else None
    item = next((i for i in q["items"] if (i["id"] == want if want else i.get("status") == "pending")), None)
    if not item:
        raise SystemExit("sin ideas pendientes")
    log(STAGE, f"idea: {item['idea']}")
    story = sanity(write_story(item), item)
    scenes, t = [], 0.0
    for b in story["beats"]:
        scenes.append({"template": b["template"], "params": b["params"], "start": round(t, 3), "duration": b["duration"]})
        t += b["duration"]
    shutil.rmtree(JOB, ignore_errors=True); JOB.mkdir(parents=True)
    save_json(JOB / "job.json", {"id": item["id"], "fps": 30, "style": "monitos", "watermark": "@facelessfactorytv", "scenes": scenes})
    title = re.sub(r"\s*(en|de|para)?\s*20\d\d\b", "", str(story.get("title") or item["idea"])).strip()
    meta = {"id": item["id"], "title": title[:95], "caption": story.get("caption", ""),
            "hashtags": [h if str(h).startswith("#") else f"#{h}" for h in (story.get("hashtags") or [])][:6] + ["#shorts"],
            "seconds": round(t, 1), "beats": len(scenes), "sanity": story.get("sanity")}
    save_json(WORK / "monitos" / f"{item['id']}.json", meta)
    if "--dry" not in sys.argv:
        item["status"] = "rendering"
        save_json(QF, q)
    print(f"id={item['id']}")
    import os
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"id={item['id']}\n")
    log(STAGE, f"listo: {meta['title']} ({t:.0f}s, {len(scenes)} beats)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
