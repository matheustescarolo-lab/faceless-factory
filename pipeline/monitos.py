"""Short diario de MONITOS (sin voz, solo musica): una metafora animada con historia (inicio, desarrollo, final;
viaje del heroe cuando aplica) sobre dinero, habitos y mentalidad. Gemini escribe la historia en "beats" para las
plantillas S_beat / S_title del motor 2D (faceless-render/engine2d/stickman.py).

Uso: python pipeline/monitos.py [--id ID]   -> work/monitos_job/job.json + work/monitos/<id>.json (titulo, caption)
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
import shutil
import sys
import unicodedata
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
IMPORTANTE: el motor SOLO sabe dibujar monitos con etiqueta que caminan, corren, suben escaleras o montaña, empujan una
roca, cargan una caja, se sientan en una oficina, duermen, se caen, celebran; props: monedas, grafica que sube, roca, muro,
meta, lluvia de billetes; y escenarios (pista, gym, ciudad, lluvia, cuarto, oficina, escalera, montaña, podio, banco) o
un lugar armado con iconos (tienda, casa, hospital, escuela, playa...). Cada idea se tiene que poder contar SOLO con eso:
nada de construir cosas, bloques, maquinas, transformaciones ni objetos especiales.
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
- "text" de cada beat: max 9 palabras y max 3 renglones de 17 caracteres, español neutro, *palabra* clave entre
  asteriscos (1 por texto). Que se entienda sin voz. Nombra a cada personaje con la palabra de su etiqueta, en
  minusculas y con articulo ("el gastador", nunca "GASTADOR" ni un sinonimo como "el derrochador").
- Lo que dice el texto se tiene que VER: comprar/gastar = "hold": "bag" o una tienda "custom"; ahorrar = "coins",
  alcancia o banco; deuda = carga una caja, empuja una roca o cae; crecer = "chart"; trabajar = office; ganar = celebrate,
  podium o confetti. Si un beat solo tiene a alguien caminando sin objeto, el espectador no entiende nada.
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
    seated = sleeper = None   # el motor tiene UNA silla en la oficina y UNA cama en el cuarto
    for a in P["actors"]:
        for e in a["timeline"]:
            act = e["act"]
            new = act
            if act in ("sit", "type") and sc == "office" and seated not in (None, a["id"]):
                new = "phone" if act == "type" else "idle"
            elif act == "sleep" and sc == "bedroom" and sleeper not in (None, a["id"]):
                new = "sad"
            elif act == "lift" and sc != "gym":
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
            if e["act"] in ("sit", "type") and sc == "office":
                seated = a["id"]
            if e["act"] == "sleep":
                sleeper = a["id"]
    xs = [a["x"] for a in P["actors"]] + [e["to"] for a in P["actors"] for e in a["timeline"] if e.get("to") is not None]
    for pr in P["props"]:   # la grafica (52% del ancho) no tapa a nadie y cabe completa en el cuadro
        if pr["kind"] != "chart":
            continue
        for size in (pr["size"], min(pr["size"], 0.75)):
            half = 0.24 * size
            lo, hi = half + 0.02, 0.98 - half
            cands = [min(hi, max(lo, pr["x"]))] + [lo + (hi - lo) * k / 12 for k in range(13)]
            ok = next((c for c in cands if all(abs(c - x) >= half + 0.06 for x in xs)), None)
            if ok is not None:
                break
        if ok is None:   # no hay hueco: la grafica va del lado contrario y los monitos se recorren al otro lado
            right = sum(xs) / len(xs) < 0.5
            ok = hi if right else lo
            edge = ok - half - 0.06 if right else ok + half + 0.06
            for a in P["actors"]:
                for obj in [a] + [e for e in a["timeline"] if e.get("to") is not None]:
                    k_ = "x" if obj is a else "to"
                    if (right and obj[k_] > edge) or (not right and obj[k_] < edge):
                        obj[k_] = round(edge, 2)
            fixed.append("monitos recorridos para que la grafica no los tape")
        if abs(ok - pr["x"]) > 0.01 or size != pr["size"]:
            fixed.append(f"grafica x{pr['x']:.2f}->x{ok:.2f} tamaño {size:.2f} (tapaba a alguien o se salia)")
            pr["x"], pr["size"] = round(ok, 2), size
    keep = []
    for pr in P["props"]:
        if pr["kind"] == "boulder" and not pushes:
            fixed.append("roca sin nadie que la empuje: fuera"); continue
        if pr["kind"] == "finish" and sc != "track":
            fixed.append("meta fuera de la pista: fuera"); continue
        keep.append(pr)
    P["props"] = keep
    if sc == "podium":
        used = set()
        for a in P["actors"]:
            pl = a.get("place") if a.get("place") in (1, 2, 3) and a.get("place") not in used else min({1, 2, 3} - used)
            if pl != a.get("place"):
                fixed.append(f"{a['label'] or a['id']}: lugar {a.get('place')}->{pl} (repetido)")
            a["place"] = pl; used.add(pl)
    return fixed


# ============================================================ EDITOR DE CORDURA (duro)
# 1) rules(): corrige lo fisico.  2) lint(): el codigo revisa lo que se puede medir (texto, continuidad, que el dibujo
# muestre el verbo del texto).  3) CRITIC: Gemini revisa TODOS los beats con checklist obligatorio, contra una
# descripcion literal de lo que se ve (hecha por el codigo).  4) La nota final la pone el codigo, no Gemini: tope 8 si
# hay algo "debil", tope 6 si queda algo "mal", y descuentos por cada alerta del codigo.
ACT_ES = {"idle": "esta parado", "walk": "camina", "run": "corre", "sprint": "corre a todo", "tired": "va cansado",
          "climb": "sube", "push": "empuja", "carry": "carga algo", "sit": "se sienta", "type": "teclea en la compu",
          "phone": "mira el celular", "sleep": "duerme", "kneel": "cae de rodillas", "crouch": "se agacha",
          "lift": "levanta pesas", "celebrate": "celebra", "jump": "salta", "fall": "se cae", "point": "señala",
          "wave": "saluda", "think": "piensa", "look_up": "mira hacia arriba", "sad": "esta triste"}
PROP_ES = {"coins": "pila de monedas", "chart": "grafica que sube", "boulder": "roca", "wall": "muro",
           "finish": "meta", "money_rain": "lluvia de billetes"}
HOLD_ES = {"phone": "un celular", "box": "una caja", "money": "billetes", "coins": "monedas", "bag": "una bolsa de compras"}
COLOR_ES = {"white": "blanco", "red": "rojo", "orange": "naranja", "green": "verde", "blue": "azul", "gold": "dorado",
            "gray": "gris", "purple": "morado"}
MONEY_IC = {"piggy-bank", "money-bill-wave", "coins", "sack-dollar", "wallet", "building-columns", "landmark", "credit-card"}
SHOP_IC = {"store", "shop", "cart-shopping", "basket-shopping", "bag-shopping", "shirt", "gem", "crown", "car", "car-side",
           "wine-glass", "champagne-glasses", "credit-card", "receipt", "gift", "glasses", "burger", "pizza-slice"}
WORK_IC = {"laptop", "computer", "desktop", "briefcase", "book", "book-open", "school", "graduation-cap", "building", "industry"}


def _plain(s) -> str:
    return unicodedata.normalize("NFKD", str(s).lower()).encode("ascii", "ignore").decode()


def text_lines(s: str) -> int:
    """Renglones que ocupa el texto en pantalla (mismo corte de 17 caracteres que story_text del motor)."""
    toks = []
    for w in str(s).replace("*", " ").split():
        if toks and all(ch in ".,;:!?…)»" for ch in w):
            toks[-1] += w; continue
        toks.append(w)
    n, cur = (1 if toks else 0), 0
    for w in toks:
        if cur and cur + len(w) > 17:
            n += 1; cur = 0
        cur += len(w) + 1
    return n


class _Seen:
    def __init__(self, P):
        self.scene, self.fx = P["scene"], P["fx"]
        self.acts = {e["act"] for a in P["actors"] for e in a["timeline"]}
        self.holds = {a.get("hold") for a in P["actors"]} - {None}
        self.props = {p["kind"] for p in P["props"]}
        self.icons = {o["icon"] for o in (P.get("set") or {}).get("objects", [])}


# palabra del texto -> que se tiene que VER para que el beat cuente lo mismo sin voz
EVIDENCE = [
    ("correr", r"\bcorr|carrera|persig|\bhuy", lambda v: v.acts & {"run", "sprint"} or v.scene == "track"),
    ("caer", r"\bca(e|id|ig|y)|derrumb|colaps|tropiez|\bhund|quiebr|bancarrot",
     lambda v: v.acts & {"fall", "kneel", "sad", "tired"}),
    ("subir", r"\bsub[eio]|escal|\bcima\b|cumbre|ascien", lambda v: "climb" in v.acts or v.scene in ("stairs", "mountain") or "chart" in v.props),
    ("crecer", r"\bcrec|multiplic|dispar|exponenc|duplic", lambda v: v.props & {"chart", "coins", "money_rain"}
     or v.icons & {"chart-line", "chart-column", "arrow-trend-up", "seedling", "tree", "sack-dollar", "coins"}),
    ("ahorrar", r"ahorr|\bguard", lambda v: "coins" in v.props or v.holds & {"money", "coins"} or v.icons & MONEY_IC or v.scene == "bank"),
    ("gastar/comprar", r"\bgast[aeoó]|\bcompr|\blujo|presum|derroch|caprich", lambda v: v.holds & {"bag", "money", "box"}
     or v.icons & SHOP_IC or "money_rain" in v.props),
    ("dormir/madrugar", r"duerm|dormi|despertador|madrug|alarma|\bcama\b", lambda v: v.scene == "bedroom" or "sleep" in v.acts),
    ("trabajar/estudiar", r"trabaj|estudi|oficina|computador|\bchamba", lambda v: v.scene == "office" or v.acts & {"type", "sit"}
     or v.icons & WORK_IC),
    ("ganar/celebrar", r"celebr|victori|triunf|libertad|\blogr|\bgan[oa]\b|\bmeta\b", lambda v: v.acts & {"celebrate", "jump"}
     or v.scene == "podium" or v.fx == "confetti" or v.icons & {"trophy", "medal", "crown", "champagne-glasses", "flag"}
     or "money_rain" in v.props),
    ("lluvia", r"lluvi|tormenta", lambda v: v.scene == "rain" or v.fx == "rain"),
    ("empujar", r"empuj", lambda v: "push" in v.acts),
    ("entrenar", r"entren|pesas|gimnas|\bgym\b", lambda v: v.scene == "gym" or "lift" in v.acts),
    ("deuda", r"\bdeud|prestam|tarjeta", lambda v: v.acts & {"carry", "push", "fall", "kneel", "sad", "tired"} or "boulder" in v.props
     or v.icons & {"credit-card", "receipt", "handcuffs"} or "box" in v.holds),
    ("esperar", r"\besper|pacien", lambda v: v.acts & {"idle", "think", "sit", "look_up"}
     or v.icons & {"hourglass", "clock", "calendar", "seedling"}),
    ("invertir", r"invier|inversi|invirti", lambda v: v.props & {"chart", "coins", "money_rain"} or v.scene in ("bank", "office")
     or v.icons & (MONEY_IC | {"chart-line", "chart-column", "arrow-trend-up", "laptop", "computer"}) or v.acts & {"type", "phone"}),
]


def describe(i: int, b: dict) -> str:
    """Lo que de verdad se ve en el beat, en palabras (para que el editor juzgue el dibujo y no la intencion)."""
    P = b["params"]
    if b["template"] == "S_title":
        return f"beat {i} [cierre S_title] fondo negro con foco; texto: «{P['text']}» / «{P.get('sub', '')}»"
    place = P["scene"]
    if P["scene"] == "custom":
        S = P["set"]
        place = (f"custom ({S['look']}, horizonte {S['skyline']}, luz {S['light']}; iconos: "
                 + ", ".join(o["icon"] for o in S["objects"]) + ")")
    who = []
    for a in P["actors"]:
        steps = []
        for e in a["timeline"]:
            st = ACT_ES.get(e["act"], e["act"])
            if e.get("to") is not None:
                st += f" hasta x{e['to']:.2f}"
            steps.append(st)
        h = f", sostiene {HOLD_ES[a['hold']]}" if a.get("hold") else ""
        pl = f", lugar {a['place']}" if a.get("place") else ""
        who.append(f"{a['label'] or a['id']} ({COLOR_ES.get(a['color'], a['color'])}, x{a['x']:.2f}{h}{pl}): " + " → ".join(steps))
    extra = []
    if P["props"]:
        extra.append("props: " + ", ".join(PROP_ES[p["kind"]] for p in P["props"]))
    if P["fx"] != "none":
        extra.append(f"efecto: {P['fx']}")
    return (f"beat {i} ({b['duration']:.1f}s) · {place} · mood {P['mood']} · texto: «{P['text']}» · "
            + (" | ".join(who) or "SIN PERSONAJES") + (" · " + " · ".join(extra) if extra else ""))


def lint(beats: list[dict]) -> list[tuple[int, str, str]]:
    """Revision del codigo. Devuelve [(beat, 'DURA'|'revisar', motivo)] y unifica etiqueta/color por personaje."""
    out, first, label_of = [], {}, {}
    for b in beats:   # continuidad: cada id conserva la etiqueta y el color con que aparecio
        for a in b["params"].get("actors") or [] if b["template"] == "S_beat" else []:
            if a["id"] in first:
                a["label"], a["color"] = first[a["id"]]
            else:
                first[a["id"]] = (a["label"], a["color"])
    for aid, (lab, _) in first.items():
        if lab and _plain(lab) in label_of and label_of[_plain(lab)] != aid:
            out.append((-1, "DURA", f"dos personajes distintos con la misma etiqueta «{lab}»"))
        label_of[_plain(lab)] = aid
    names = {w for lab, _ in first.values() for w in re.findall(r"[a-z]{4,}", _plain(lab))}
    sb = [(i, b) for i, b in enumerate(beats) if b["template"] == "S_beat"]
    if not any(b["params"]["mood"] == "high" for _, b in sb):
        out.append((-1, "DURA", "ningun beat tiene mood high: falta el climax"))
    if sb and sb[0][1]["params"]["mood"] == "high":
        out.append((sb[0][0], "revisar", "arranca en mood high: no queda a donde subir"))
    total = sum(b["duration"] for b in beats)
    if not (12 <= len(beats) <= 18 and 56 <= total <= 74):
        out.append((-1, "DURA", f"{len(beats)} beats / {total:.0f}s: debe ser 13-17 beats y 58-72 s"))
    prev, run = None, 0
    for i, b in enumerate(beats):
        P = b["params"]
        txt = P.get("text", "")
        words = len(txt.replace("*", " ").split())
        if b["template"] == "S_title":
            if words > 8:
                out.append((i, "DURA", f"moraleja de {words} palabras (max 8)"))
            continue
        if not txt.strip():
            out.append((i, "DURA", "beat sin texto"))
        if words > 9:
            out.append((i, "DURA", f"texto de {words} palabras (max 9)"))
        if text_lines(txt) > 3:
            out.append((i, "DURA", f"el texto ocupa {text_lines(txt)} renglones (max 3 de 17 caracteres): acortalo"))
        if txt.count("*") != 2:
            out.append((i, "revisar", "el texto debe tener exactamente una *palabra* clave"))
        if re.search(r"\b(19|20)\d\d\b", txt):
            out.append((i, "DURA", "el texto tiene un año"))
        if not P["actors"]:
            out.append((i, "DURA", "nadie en pantalla"))
        elif all(e["act"] == "idle" for a in P["actors"] for e in a["timeline"]):
            out.append((i, "revisar", "todos estan parados sin hacer nada"))
        if P["scene"] == "custom" and len(P["set"]["objects"]) < 2:
            out.append((i, "DURA", "escenario custom con menos de 2 objetos: no se entiende donde estamos"))
        roles = {w for w in re.findall(r"[a-z]+", _plain(txt)) if re.search(r"(dor|dora|ista)s?$", w) and len(w) > 5}
        if any(re.search(r"(dor|dora|ista)$", n) for n in names) and roles - names:
            out.append((i, "revisar", f"el texto llama «{', '.join(sorted(roles - names))}» a alguien: usa su etiqueta"))
        v = _Seen(P)
        if "push" in v.acts and not v.props & {"boulder", "wall"}:
            out.append((i, "DURA", "alguien empuja pero no hay roca ni muro: empuja la nada"))
        for a in P["actors"]:
            odd = {e["act"] for e in a["timeline"]} & {"push", "climb", "lift", "type", "sleep", "fall"}
            if a.get("hold") and odd:
                out.append((i, "revisar", f"{a['label'] or a['id']} sostiene {HOLD_ES[a['hold']]} mientras {ACT_ES[min(odd)]}"))
        if P["scene"] == "void" and any(re.search(rx, _plain(txt)) for _, rx, _ in EVIDENCE):
            out.append((i, "revisar", "escena void (fondo vacio) para una accion concreta: no se sabe donde estamos"))
        clean_txt = " ".join(w for w in re.findall(r"[a-z0-9]+", _plain(txt)) if w not in names)
        clean_txt = re.sub(r"\bcompr\w* (su|tu|la) (libertad|paz|tiempo)", "", clean_txt)   # metafora, no compras
        for name, rx, ok in EVIDENCE:
            if re.search(rx, clean_txt) and not ok(v):
                out.append((i, "revisar", f"el texto habla de «{name}» pero el dibujo no lo muestra"))
        look = (P["scene"], tuple(sorted(v.acts)), tuple(sorted(v.props)))
        if look == prev:
            out.append((i, "DURA", "se ve igual que el beat anterior (misma escena, acciones y props)"))
        run = run + 1 if prev and prev[0] == P["scene"] else 1
        if run == 4:
            out.append((i, "revisar", f"4 beats seguidos en {P['scene']}: se siente monotono"))
        prev = look
    return out


CRITIC = """Eres el editor de calidad MAS EXIGENTE de un canal de Shorts animados de monitos SIN VOZ (solo musica y texto en
pantalla). Tu trabajo es ENCONTRAR FALLAS, no aplaudir. El espectador ve cada beat ~4 segundos sin voz: si el dibujo no
cuenta lo mismo que el texto, el video se siente random y lo pasa.

IDEA: {idea}

LO QUE SE VE EN CADA BEAT (lo describe el codigo a partir de lo que el motor dibuja; es la verdad, juzga ESTO):
{seen}

LO QUE EL MOTOR PUEDE DIBUJAR (no pidas otra cosa): escenas {scenes}; acciones {acts}; en la mano {holds};
props {props}; efectos {fx}; "custom" = escenario armado con 2-6 iconos de esta lista: {icons}.

ALERTAS DEL CODIGO (revisa cada una; las [DURA] se arreglan si o si):
{alerts}

Checklist OBLIGATORIO para CADA beat (todos, sin saltarte ninguno, incluido el cierre):
- texto: ¿el dibujo muestra LITERALMENTE lo que dice el texto? (texto "presume ropa y compras" y solo camina por la
  calle = mal; texto "vive con disciplina" y esta parado junto a la cama = debil)
- lugar: ¿el escenario es el lugar logico para esa accion?
- objetos: ¿props, iconos y lo que sostiene apoyan la idea? ¿falta el objeto que la haria obvia? ¿sobra algo raro?
- continuidad: mismos personajes, etiquetas y colores; el texto llama a cada personaje IGUAL que su etiqueta (si la
  etiqueta es GASTADOR, el texto dice "el gastador", no "derrochador" ni "GASTADOR" en mayusculas); sigue logicamente
  del beat anterior.
- ritmo: ¿aporta algo nuevo o repite lo anterior?
Cada campo vale "ok", "debil" (se entiende a medias o es generico) o "mal" (no se entiende o contradice).
Nota de cada beat 0-10: 9-10 solo si es claro, especifico y memorable; generico = 6-7; con un "debil" max 7; con un
"mal" max 4. Nota global: un Short promedio es 6-7; mas de 8 SOLO si todos los campos de todos los beats son "ok".
Si dudas, baja la nota. "porque" debe citar lo que se ve (accion, escena u objeto), no frases genericas.

Para CADA beat con algun "debil" o "mal", o con alerta real, reescribelo COMPLETO (mismo formato JSON del beat, mismos
id/etiquetas/colores; texto max 9 palabras y max 3 renglones de 17 caracteres, una *palabra* clave; usa el objeto, la
accion o el escenario "custom" que haga obvia la idea).
HISTORIA (JSON, "i" = numero de beat): {story}

Devuelve SOLO JSON:
{{"beats": [{{"i": 0, "texto": "ok|debil|mal", "lugar": "ok|debil|mal", "objetos": "ok|debil|mal",
  "continuidad": "ok|debil|mal", "ritmo": "ok|debil|mal", "nota": 0-10, "porque": "..."}}, ...uno por CADA beat...],
 "arco": {{"inicio": "ok|debil|mal", "conflicto": "ok|debil|mal", "final": "ok|debil|mal", "porque": "..."}},
 "score": 0-10,
 "fixed": [{{"i": N, "beat": {{"template": "S_beat", "duration": 4.0, "params": {{...}}}}}}]}}"""

FIELDS = ("texto", "lugar", "objetos", "continuidad", "ritmo")


def grade(r: dict, beats: list[dict], alerts: list[tuple]) -> dict | None:
    """La nota la pone el codigo. None si el editor no reviso todos los beats (revision invalida)."""
    rows = {}
    for x in r.get("beats") or []:
        try:
            rows[int(x.get("i"))] = x
        except Exception:
            pass
    n = len(beats)
    if sum(1 for i in range(n) if i in rows) < n:
        return None
    marks, weak = [], []
    for i in range(n):
        m = [_plain(rows[i].get(f, "")) for f in FIELDS]
        marks += m
        if any(x.strip().startswith(("mal", "debil")) for x in m):
            weak.append(i)
    arco = r.get("arco") or {}
    marks += [_plain(arco.get(k, "")) for k in ("inicio", "conflicto", "final")]
    notes = [_num(rows[i].get("nota"), 0, 10, 5) for i in range(n)]
    s = min(_num(r.get("score"), 0, 10, 5), sum(notes) / n, min(notes) + 3)
    if any(m.strip().startswith("mal") for m in marks):
        s = min(s, 6)
    elif any(m.strip().startswith("debil") for m in marks):
        s = min(s, 8)
    hard = sum(1 for a in alerts if a[1] == "DURA")
    soft = len(alerts) - hard
    s -= min(3.0, 0.7 * hard) + min(1.5, 0.3 * soft)
    return {"score": round(max(0.0, s), 1), "gemini": r.get("score"), "weak": weak, "hard": hard, "soft": soft,
            "beats": [f"{i}: {rows[i].get('nota')} {rows[i].get('porque', '')}"[:160] for i in range(n)],
            "arco": arco.get("porque", "")}


def sanity(story: dict, item: dict, rounds: int = 3) -> dict:
    """Capa de cordura dura: reglas -> lint -> editor con checklist -> arregla -> vuelve a revisar todo.
    Se queda con la version de mejor nota (un arreglo puede empeorar)."""
    for b in story["beats"]:
        ch = rules(b)
        if ch:
            log(STAGE, "reglas: " + "; ".join(ch))
    best, lost = None, []
    for rnd in range(rounds + 1):
        beats = story["beats"]
        alerts = lint(beats) + lost
        seen = "\n".join(describe(i, b) for i, b in enumerate(beats))
        al = "\n".join(f"- [{k}] beat {i}: {m}" if i >= 0 else f"- [{k}] historia: {m}" for i, k, m in alerts) or "- ninguna"
        g, r = None, {}
        for _ in range(2):   # si no revisa todos los beats, se le vuelve a pedir
            try:
                r = parse_json_loose(gemini_generate(CRITIC.format(
                    idea=item["idea"], seen=seen, alerts=al, scenes="|".join(SCENES), acts="|".join(ACTS),
                    holds="|".join(HOLDS), props="|".join(PROPS), fx="|".join(FX), icons=" ".join(sorted(ICONS)),
                    story=json.dumps([{"i": i, **b} for i, b in enumerate(beats)], ensure_ascii=False)), temperature=0.2))
                g = grade(r, beats, alerts)
            except Exception as e:
                log(STAGE, f"cordura sin respuesta: {str(e)[:120]}")
            if g:
                break
            log(STAGE, "cordura: revision incompleta (no reviso todos los beats), repito")
        if not g:
            break
        log(STAGE, f"cordura ronda {rnd + 1}: {g['score']}/10 (Gemini dijo {g['gemini']}), debiles/mal {g['weak']}, "
                   f"alertas {g['hard']} duras + {g['soft']} a revisar")
        for i, k, m in alerts[:8]:
            log(STAGE, f"  [{k}] beat {i}: {m}")
        g["alerts"] = [f"[{k}] {i}: {m}" for i, k, m in alerts][:20]
        g["rounds"] = rnd + 1
        if best is None or g["score"] > best[0]["score"]:
            best = (g, copy.deepcopy(beats))
        if (g["score"] >= 8.5 and not g["hard"]) or rnd == rounds:
            break
        fixed, lost = 0, []
        for f in r.get("fixed") or []:
            try:
                i = int(f.get("i"))
                raw = (f.get("beat") or {}).get("params") or f.get("beat") or {}
                bad = [o.get("icon") for o in ((raw.get("set") or {}).get("objects") or []) if isinstance(o, dict) and o.get("icon") not in ICONS]
                bad += [e.get("act") for a in raw.get("actors") or [] if isinstance(a, dict)
                        for e in a.get("timeline") or [] if isinstance(e, dict) and e.get("act") not in ACTS]
                if raw.get("scene") and raw.get("scene") not in SCENES:
                    bad.append(raw["scene"])
                if bad:
                    lost.append((i, "DURA", f"tu arreglo anterior uso cosas que el motor no tiene y se borraron: {', '.join(map(str, bad))}"))
                fb = f.get("beat") or {}
                if "params" not in fb and ("scene" in fb or "text" in fb):   # a veces lo manda sin "params"
                    fb = {"template": fb.get("template", "S_beat"), "duration": fb.get("duration"), "params": fb}
                if fb.get("duration") is None and 0 <= i < len(beats):
                    fb["duration"] = beats[i]["duration"]
                nb = clean_beat(fb)
                if nb and nb["template"] == "S_beat" and not (nb["params"]["text"].strip() and nb["params"]["actors"]):
                    lost.append((i, "DURA", "tu arreglo anterior llego sin texto o sin personajes y se ignoro"))
                    continue
                if nb and 0 <= i < len(beats) and nb["template"] == beats[i]["template"]:
                    rules(nb)
                    beats[i] = nb; fixed += 1
            except Exception:
                pass
        log(STAGE, f"cordura: {fixed} beats reescritos")
        if not fixed:
            break
    if best:
        story["sanity"], story["beats"] = best[0], best[1]
        lint(story["beats"])   # vuelve a unificar etiquetas/colores en la version elegida
    for b in story["beats"]:   # ultima red: nadie empuja la nada
        if b["template"] == "S_beat" and not {p["kind"] for p in b["params"]["props"]} & {"boulder", "wall"}:
            for a in b["params"]["actors"]:
                for e in a["timeline"]:
                    if e["act"] == "push":
                        e["act"] = "walk"; log(STAGE, f"reglas: {a['label']} empujaba la nada -> walk")
    for b in story["beats"]:   # separa a los que arrancan encimados
        acts = b["params"].get("actors") or [] if b["template"] == "S_beat" else []
        xs = sorted(acts, key=lambda a: a["x"])
        for j in range(1, len(xs)):
            if xs[j]["x"] - xs[j - 1]["x"] < 0.22:
                xs[j]["x"] = min(0.9, xs[j - 1]["x"] + 0.25)
    return story


ACCEPT, FLOOR = 7.5, 6.0


class LowSanity(RuntimeError):
    pass


def best_story(item: dict, stories: int = 2) -> dict:
    """Hasta 2 historias: si la primera no pasa de ACCEPT tras el editor, se escribe otra y gana la mejor.
    Si ninguna llega a FLOOR, falla (auto_retry lo vuelve a intentar) antes que publicar algo sin sentido."""
    best = None
    for k in range(stories):
        st = sanity(write_story(item), item, rounds=3 if k == 0 else 2)
        sc = (st.get("sanity") or {}).get("score")
        log(STAGE, f"historia {k + 1}: nota final {sc}")
        if sc is None:   # sin editor (cuota): no se puede juzgar, sale con las reglas fisicas
            return best[1] if best else st
        if best is None or (bool(st.get("ok")), sc) > (bool(best[1].get("ok")), best[0]):   # primero que dure lo correcto
            best = (sc, st)
        if sc >= ACCEPT:
            break
    if best[0] < FLOOR or not best[1].get("ok"):
        raise LowSanity(f"la mejor historia saco {best[0]}/10 en cordura (duracion ok={bool(best[1].get('ok'))})")
    best[1]["sanity"]["attempts"] = k + 1
    return best[1]


def write_story(item: dict) -> dict:
    hero = ("VIAJE DEL HEROE: mundo normal -> llamado -> prueba y caida (momento mas oscuro, mood low/rain) -> "
            "se levanta -> victoria (high).") if item.get("hero") else ""
    best, note = None, ""
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(STORY.format(
                idea=item["idea"], arc=item.get("arc", ""), hero=hero, scenes="|".join(SCENES), moods="|".join(MOODS),
                cams="|".join(CAMS), fx="|".join(FX), colors="|".join(COLORS), holds="|".join(HOLDS), acts="|".join(ACTS),
                props="|".join(PROPS), looks="|".join(LOOKS), icons=" ".join(sorted(ICONS))) + note, temperature=0.8))
            beats = [b for b in (clean_beat(x) for x in r.get("beats", []) if isinstance(x, dict)) if b]
            total = sum(b["duration"] for b in beats)
            if 12 <= len(beats) <= 18 and total < 60:   # bien contada pero apurada: estira los beats (max 5.5 s)
                f = min(62 / max(total, 1), 5.5 / max(b["duration"] for b in beats))
                for b in beats:
                    b["duration"] = round(b["duration"] * f, 2)
                total = sum(b["duration"] for b in beats)
            note = (f"\n\nATENCION: tu intento anterior tuvo {len(beats)} beats y {total:.0f} s. NECESITO 13 a 17 beats "
                    "(cuentalos) y 58-72 s en total.")
            ok = 12 <= len(beats) <= 18 and 56 <= total <= 74 and beats[-1]["template"] == "S_title" and any(
                b["params"].get("mood") == "high" for b in beats if b["template"] == "S_beat")
            log(STAGE, f"historia intento {k + 1}: {len(beats)} beats, {total:.0f}s, ok={ok}")
            if ok:
                r["beats"] = beats; r["ok"] = True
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
    tried = set()
    for tries in range(3):   # idea 1: hasta 2 historias; si no se puede contar bien, ideas 2 y 3 con 1 historia
        log(STAGE, f"idea: {item['idea']}")
        try:
            story = best_story(item, 2 if tries == 0 else 1)
            break
        except LowSanity as e:
            log(STAGE, f"idea descartada: {e}")
            if want or tries == 2:
                raise
            if "--dry" not in sys.argv:   # no se puede contar bien con el motor: fuera de la cola
                item["status"] = "rejected"; item["reason"] = str(e)[:120]
                save_json(QF, q)
            tried.add(item["id"])
            item = next((i for i in q["items"] if i.get("status") == "pending" and i["id"] not in tried), None)
            if not item:
                raise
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
