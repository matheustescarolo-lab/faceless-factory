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
from common import ROOT, WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "monitos"
QF = WORK / "monitos_queue.json"
JOB = WORK / "monitos_job"
SCENES = ["track", "gym", "city", "rain", "bedroom", "office", "stairs", "mountain", "void", "podium", "bank", "custom"]
ICONS = set("""store shop cart-shopping basket-shopping house house-chimney building city hospital school graduation-cap building-columns landmark church industry warehouse tree tree-city mountain umbrella-beach sun moon cloud cloud-rain snowflake car car-side bus taxi truck motorcycle bicycle plane ship sailboat train-subway anchor fish dog cat horse cow piggy-bank money-bill-wave coins sack-dollar wallet credit-card receipt chart-line chart-column arrow-trend-up arrow-trend-down briefcase laptop computer desktop mobile-screen tv gamepad couch bed bath chair table lightbulb clock hourglass calendar book book-open newspaper envelope phone gift cake-candles mug-hot utensils burger pizza-slice wine-glass champagne-glasses gem crown trophy medal flag rocket fire bolt skull ghost heart heart-crack star hammer wrench screwdriver-wrench toolbox seedling leaf apple-whole lock key shield door-open door-closed stairs road signs-post traffic-light gas-pump bag-shopping shirt glasses dumbbell person-running stethoscope pills syringe brain scale-balanced handcuffs gavel ticket film music guitar camera microphone""".split())
ICONS |= set("""atom flask dna microscope satellite satellite-dish earth-americas globe oil-well tractor train robot microchip virus tooth wheat-awn building-wheat hand-holding-dollar handshake magnifying-glass bitcoin-sign dice bomb scroll ranking-star money-bill-trend-up jar droplet eye face-smile face-sad-tear face-angry face-surprise thumbs-up thumbs-down triangle-exclamation question location-dot volcano water wind tornado bridge tower-observation monument landmark-dome dragon user users person person-dress baby people-roof percent chart-pie file-invoice-dollar file-signature lock-open shield-halved hourglass-half box server""".split())   # escenarios de ciencia, historia y tecnologia (Shorts con voz)
LOOKS = ["day", "dusk", "night", "indoor_warm", "indoor_cool", "dark", "beach", "snow"]
ACTS = ["idle", "walk", "run", "sprint", "tired", "climb", "push", "carry", "sit", "type", "phone", "sleep", "kneel", "crouch",
        "lift", "celebrate", "jump", "fall", "point", "wave", "think", "look_up", "sad",
        "give", "count", "shrug", "stress", "dance", "water", "read"]
PROPS = ["coins", "bills", "chart", "boulder", "wall", "finish", "money_rain", "plant", "piggy", "house", "car", "hourglass", "scale"]
HOLDS = ["phone", "box", "money", "coins", "bag", "can", "book", "card", "cart"]
TEMAS = ["dinero", "inversion", "habitos", "productividad", "mentalidad", "trabajo y carrera", "negocios", "consumo y deudas",
         "tiempo", "decisiones"]
FORMAS = ["dos vidas comparadas", "viaje del heroe (cae y se levanta)", "una regla en 3 pasos", "antes y despues",
          "mito vs realidad", "un error comun y su solucion", "la trampa (parece buena idea y no lo es)", "cuenta regresiva / el tiempo"]
VOCAB = """LO UNICO QUE EL MOTOR SABE DIBUJAR (todo lo demas NO existe):
- monitos (stickman) con etiqueta de color que: caminan, corren, suben escaleras o montaña, empujan una roca o un carrito de super,
  cargan una caja, se sientan y teclean en una oficina, duermen en una cama, miran el celular, se caen, se arrodillan, celebran,
  bailan, saltan, piensan, se estresan (manos a la cabeza), se encogen de hombros, dan algo a otro, cuentan dinero, riegan,
  leen un libro, levantan pesas (solo gym), señalan, saludan.
- en la mano: celular, caja, billetes, monedas, bolsa de compras, regadera, libro, tarjeta, carrito de super.
- una BOLA CON CADENA amarrada al tobillo con una palabra (DEUDA, VICIO, CREDITO...): la carga que lo frena.
- un GLOBO DE PENSAMIENTO con un icono (lo que desea, teme o imagina: un coche, una casa, un avion, un trofeo...).
- objetos animados: pila de monedas que crece, fajos de billetes que se apilan, grafica que sube o baja, roca, muro, meta,
  lluvia de billetes, PLANTA que crece hasta arbol (con monedas si es de dinero), ALCANCIA que se llena (o se rompe),
  CASA que se construye, COCHE que llega o se va, RELOJ DE ARENA que se vacia, BALANZA que se inclina con 2 etiquetas.
- lugares: pista de carreras, gym, ciudad, lluvia, cuarto, oficina, escaleras, montaña, podio, banco, fondo negro con foco,
  o un lugar armado con 2-4 iconos (tienda, casa, hospital, escuela, playa, super, fabrica, restaurante...).
NO existen: sombras o monstruos que crecen, bolas de nieve, redes, cuerdas, mariposas, globos de aire, bloques, maquinas,
construir cosas (salvo la casa), transformaciones, animales que actuan, mas de 3 personajes."""
FX = ["none", "rain", "dust", "sparks", "confetti", "snow"]
MOODS = ["calm", "low", "build", "tense", "high"]
CAMS = ["static", "push", "pull", "follow", "pan"]
COLORS = ["white", "red", "orange", "green", "blue", "gold", "gray", "purple"]

IDEAS = """Eres creador de un canal de Shorts de animacion con monitos (stickman) SIN VOZ, solo musica y textos cortos
(60-70 segundos). Funcionan las historias CONCRETAS de la vida diaria que cualquiera reconoce (el que compra a meses sin
intereses, el que pospone la alarma, el que pide prestado para presumir, el que ahorra poquito cada semana) contadas con
personajes-concepto con etiqueta (AHORRO, DEUDA, PACIENCIA, PRISA...). {trends}

{vocab}

Cada idea se tiene que poder contar SOLO con eso. La accion principal tiene que ser algo que el motor dibuja (ver arriba);
si tu idea necesita algo de la lista de "NO existen", descartala tu mismo.
VARIEDAD (obligatoria): temas posibles {temas}; formas posibles {formas}.
Los ultimos videos fueron: {done}
No repitas el tema ni la forma de los ultimos 3, ni la idea de ninguno. Mezcla temas: no todo es "ahorrador vs gastador".
Propon {n} ideas NUEVAS. Devuelve SOLO JSON: {{"ideas": [{{"id": "slug-corto", "idea": "la historia en 2 frases",
"arc": "inicio / desarrollo / final", "tema": "uno de los temas", "forma": "una de las formas",
"type": "metafora|comparacion|regla|motivacion|informativo", "hero": true|false,
"lugares": ["2-4 lugares concretos de la lista"], "objetos": ["los objetos animados o acciones clave que la cuentan"]}}]}}"""

STORY = """Escribe el guion visual de un Short vertical de MONITOS animados, SIN VOZ (solo musica y texto en pantalla).
IDEA: {idea}
ARCO: {arc}

{vocab}

Reglas de historia:
- 13 a 17 beats; cada beat dura 3 a 5.5 s; total 58 a 72 s (el video debe sentirse COMPLETO, sin prisa).
- Beat 1 = GANCHO: el texto mas intrigante ("Dos personas ganan lo mismo...") y ya hay accion.
- INICIO (2-3 beats): presenta a los personajes-concepto con su etiqueta. DESARROLLO (3-5): conflicto, prueba, caida o
  tentacion; el esfuerzo se nota (lluvia, cansancio, empujar, cargar, subir, bola con cadena). FINAL (2-3): giro y resultado claro.
  {hero}
- LUGARES: maximo 4 lugares distintos en todo el video y cada lugar dura AL MENOS 2 beats seguidos (la historia avanza
  dentro del lugar: alguien llega, pasa algo, reacciona). Nada de saltar de lugar en cada beat.
- RECURSOS: usa en el video al menos 5 recursos animados distintos que cuenten la idea (bola con cadena, globo de
  pensamiento, planta, alcancia, monedas, billetes, coche, casa, reloj de arena, balanza, carrito, grafica, caer, correr,
  bailar, dar, contar dinero, regar...). Un video con un monito sentado frente a la compu 10 beats es un fracaso.
- MOVIMIENTO: en cada beat alguien hace algo que se mueve (camina hasta un sitio con "to", corre, empuja, cae, riega,
  celebra...) o algo crece/llega (planta, monedas, casa, coche, grafica). Nadie se queda parado sin razon.
- CADA beat muestra LITERALMENTE su texto con el vocabulario de arriba: comprar = bolsa o carrito en una tienda; ahorrar =
  alcancia, monedas o banco; deuda/credito/vicio = BOLA CON CADENA ("chain") o roca; crecer/interes = planta que crece,
  grafica o monedas; tiempo = reloj de arena; desear/soñar = globo de pensamiento ("bubble"); comparar = balanza;
  trabajar = oficina; ganar = celebra, baila, podio o confetti; perder = cae, se estresa o se arrodilla.
- INFORMATIVO/REGLA/COMPARACION: un beat por idea. Si usas cifras, que sean ejemplos redondos y marcados ("ejemplo: 10% al
  año") o datos muy conocidos; nada inventado como si fuera dato real.
- Ultimo beat: template "S_title" con la moraleja (max 8 palabras) y "sub" opcional (2a linea corta).
- "text" de cada beat: max 9 palabras y max 3 renglones de 17 caracteres, español neutro, *palabra* clave entre
  asteriscos (1 por texto). Que se entienda sin voz. Nombra a cada personaje con la palabra de su etiqueta, en
  minusculas y con articulo ("el gastador", nunca "GASTADOR" ni un sinonimo como "el derrochador").
- Continuidad: el mismo personaje conserva id, etiqueta y color en todos los beats. Max 3 personajes por beat.
  Sin años ni fechas en textos ni titulo.
- Mood guia la musica y la luz: empieza calm/low, sube a build/tense, climax "high" en el resultado, cierra calm.

Formato de cada beat S_beat ("params"):
  scene: {scenes}
  mood: {moods}   camera: {cams}   scroll: 0 (quieto) a 1.4 (el mundo pasa mientras corren en su lugar)
  text: "..."   fx: {fx}
  actors: [{{"id": "a", "label": "ETIQUETA (1-2 palabras)", "color": {colors}, "x": 0.15-0.85, "face": "left|right" (opcional),
            "size": 0.8-1.2, "speed": 0.6-1.4, "place": 1|2|3 (solo podium), "hold": {holds} (opcional),
            "chain": "PALABRA de max 8 letras" (opcional, bola con cadena), "bubble": "icono" (opcional, globo de pensamiento),
            "timeline": [{{"at": 0-1, "act": {acts}, "to": 0.15-0.85 (opcional: camina hasta ahi y luego hace la accion)}}]}}]
  props (opcional, max 3): [{{"kind": {props}, "x": 0.1-0.9, "size": 0.6-1.3, "at": 0-1, "count": 0.3-1.5,
            "dir": "up|down" (grafica/alcancia: down = baja/se rompe; coche: down = se va; balanza: "left|right" = lado que pesa),
            "labels": ["2 palabras cortas"] (solo balanza), "money": true (planta con monedas), "color": color (coche)}}]
Movimiento natural: casi siempre "walk"; "run"/"sprint" solo en carreras o persecuciones (pista o calle). Para que alguien
llegue a un lugar usa "to". En track/city/rain el que va primero en "actors" es el protagonista: la camara lo sigue y el fondo
avanza a su paso. "sit"/"type" van en office; "sleep" en bedroom; "lift" en gym; "water" junto a una planta (hold "can").
Deja espacio: monitos y objetos separados (diferencia de x >= 0.25); los objetos grandes (casa, coche, planta, balanza) a un
lado, no encima de un monito.
ESCENARIO NUEVO ("custom"): si ningun escenario fijo encaja usa scene "custom" con "set": {{"look": {looks},
"skyline": "city|hills|trees|none", "light": "sun|moon|lamp|window|none", "objects": [{{"icon": uno de [{icons}], "x": 0-1,
"size": 0.6-1.3, "color": opcional, "layer": "back|front"}}] (2-3 iconos DISTINTOS que digan donde estamos, en los lados;
no pongas iconos de dinero de adorno: el dinero se muestra con objetos animados)}}.
Ideas de puesta: pista = competencia; gym = esfuerzo; rain = momento duro; bedroom = despertar o flojera; office = trabajo;
stairs = progreso paso a paso; mountain = meta lejana; bank = dinero; podium = resultado; void = reflexion.

Devuelve SOLO JSON:
{{"title": "titulo para YouTube (max 70 caracteres, con gancho)", "caption": "1-2 frases + pregunta al publico",
"hashtags": ["#5 etiquetas"],
"beats": [{{"template": "S_beat", "duration": 4.0, "params": {{...}}}}, ..., {{"template": "S_title", "duration": 3.5,
"params": {{"text": "...", "sub": "...", "act": "idle"}}}}]}}"""


def ensure_queue() -> dict:
    q = load_json(QF, {"items": []})
    if sum(1 for i in q["items"] if i.get("status") == "pending") >= 3:
        return q
    done = "\n".join(f"- [{i.get('tema', '?')} / {i.get('forma', '?')}] {i['idea'][:70]}" for i in q["items"][-25:])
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
            r = parse_json_loose(gemini_generate(IDEAS.format(n=10, done=done or "ninguno", trends=trends, vocab=VOCAB,
                                                              temas=", ".join(TEMAS), formas="; ".join(FORMAS)), temperature=0.95))
            have = {i["id"] for i in q["items"]}
            for it in r.get("ideas", []):
                sid = re.sub(r"[^a-z0-9-]", "", str(it.get("id", "")).lower())[:40]
                bad = re.findall(BANNED, _plain(it.get("idea", "") + " " + it.get("arc", "")))
                if bad:
                    log(STAGE, f"idea descartada (no se puede dibujar: {', '.join(sorted(set(bad)))}): {it.get('idea', '')[:80]}")
                    continue
                if sid and sid not in have and it.get("idea"):
                    q["items"].append({"id": sid, "idea": it["idea"], "arc": it.get("arc", ""), "hero": bool(it.get("hero")),
                                       "type": it.get("type", ""), "tema": it.get("tema", ""), "forma": it.get("forma", ""),
                                       "status": "pending", "added": dt.date.today().isoformat()})
            save_json(QF, q)
            log(STAGE, f"cola: {sum(1 for i in q['items'] if i.get('status') == 'pending')} ideas pendientes")
            return q
        except Exception as e:
            log(STAGE, f"ideas intento {k + 1}: {str(e)[:150]}")
    return q


# cosas que el motor NO dibuja: una idea que las necesita se descarta antes de escribir la historia
BANNED = (r"\b(sombra|monstruo|bola de nieve|red de seguridad|cuerda floja|mariposa|globo aerostatico|globos?\b(?! de pens)|bloques?\b|"
          r"maquina|robot|engranaje|transforma|se convierte en|dragon|fantasma|iman|puente|barco|cohete|"
          r"semaforo|ladrillo|rompecabezas|domino|laberinto|espejo|vela|llave magica|tunel)\w*")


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
        if a.get("chain"):
            aa["chain"] = re.sub(r"[^A-ZÁÉÍÓÚÑ ]", "", str(a["chain"]).upper())[:8].strip() or "DEUDA"
        if a.get("bubble") in ICONS:
            aa["bubble"] = a["bubble"]
        if out["scene"] == "podium":
            aa["place"] = int(a["place"]) if a.get("place") in (1, 2, 3, "1", "2", "3") else len(out["actors"]) + 1
        out["actors"].append(aa)
    if out["scene"] == "custom":
        S = P.get("set") if isinstance(P.get("set"), dict) else {}
        objs, seen_ic = [], set()
        for o in (S.get("objects") or [])[:6]:   # max 3 iconos distintos: el fondo no se amontona
            if isinstance(o, dict) and o.get("icon") in ICONS and o["icon"] not in seen_ic and len(objs) < 3:
                seen_ic.add(o["icon"])
                objs.append({"icon": o["icon"], "x": _num(o.get("x", 0.5), 0, 1, 0.5), "size": _num(o.get("size", 1), 0.6, 1.3, 1),
                             **({"color": o["color"]} if o.get("color") in COLORS else {}),
                             "layer": "back" if o.get("layer") == "back" else "front"})
        if not objs:
            out["scene"] = "void"
        else:
            out["set"] = {"look": S.get("look") if S.get("look") in LOOKS else "dusk", "objects": objs,
                          "skyline": S.get("skyline") if S.get("skyline") in ("city", "hills", "trees", "none") else "none",
                          "light": S.get("light") if S.get("light") in ("sun", "moon", "lamp", "window", "none") else "none"}
    kinds = set()
    for pr in (P.get("props") or [])[:5]:
        if isinstance(pr, dict) and pr.get("kind") in PROPS and pr["kind"] not in kinds and len(out["props"]) < 3:
            kinds.add(pr["kind"])
            o = {"kind": pr["kind"], "x": _num(pr.get("x", 0.5), 0.05, 0.95, 0.5), "size": _num(pr.get("size", 1), 0.5, 1.3, 1),
                 "at": _num(pr.get("at", 0), 0, 0.9, 0), "count": _num(pr.get("count", 1), 0.2, 1.6, 1)}
            if pr.get("dir") in ("up", "down", "left", "right"):
                o["dir"] = pr["dir"]
            if pr["kind"] == "scale" and isinstance(pr.get("labels"), list) and len(pr["labels"]) == 2:
                o["labels"] = [str(x)[:10] for x in pr["labels"]]
            if pr.get("money"):
                o["money"] = True
            if pr.get("color") in COLORS:
                o["color"] = pr["color"]
            out["props"].append(o)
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
                if seated is None and abs(a["x"] - 0.36) > 0.05 and e.get("to") is None:   # camina a su silla (sin teletransporte)
                    e["to"] = 0.36; fixed.append(f"{a['label'] or a['id']}: camina a la silla antes de sentarse")
                seated = a["id"]
            if e["act"] == "sleep":
                if sleeper is None and sc == "bedroom" and abs(a["x"] - 0.8) > 0.05 and e.get("to") is None:
                    e["to"] = 0.8
                sleeper = a["id"]
            if e["act"] == "water":
                a["hold"] = "can"
                if not any(p["kind"] == "plant" for p in P["props"]):
                    side = 0.28 if a["x"] < 0.6 else -0.28
                    P["props"].append({"kind": "plant", "x": round(min(0.85, max(0.15, a["x"] + side)), 2), "size": 1.0, "at": 0, "count": 1.0})
                    fixed.append("riega sin planta: se agrega la planta")
    for a in P["actors"]:   # carrito solo donde tiene sentido; empujar el carrito si cuenta como empujar
        if a.get("hold") == "cart" and sc not in ("custom", "city", "void"):
            a.pop("hold"); fixed.append(f"{a['label'] or a['id']}: carrito fuera de lugar en {sc}")
        if a.get("hold") == "cart":
            pushes = True
    statics = {a["id"]: a["x"] for a in P["actors"] if not any(e.get("to") is not None for e in a["timeline"])}
    for a in P["actors"]:   # nadie atraviesa a otro: se detiene antes
        x0 = a["x"]
        for e in a["timeline"]:
            if e.get("to") is None:
                continue
            for oid, ox in statics.items():
                if oid != a["id"] and min(x0, e["to"]) - 0.1 < ox < max(x0, e["to"]) + 0.1:
                    stop = round(ox - 0.24 if e["to"] > x0 else ox + 0.24, 2)
                    if (e["to"] > x0 and stop < e["to"]) or (e["to"] < x0 and stop > e["to"]):
                        fixed.append(f"{a['label'] or a['id']}: se detiene antes de {oid} (lo atravesaba)")
                        e["to"] = min(0.85, max(0.15, stop))
            x0 = e["to"]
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
    HALF = {"car": 0.2, "house": 0.18, "scale": 0.25, "piggy": 0.13, "plant": 0.18, "hourglass": 0.09, "bills": 0.09, "coins": 0.07}
    paths = [(min(xs_), max(xs_)) for a in P["actors"] for xs_ in [[a["x"]] + [e["to"] for e in a["timeline"] if e.get("to") is not None]]]
    placed = []
    for pr in P["props"]:   # objetos grandes: nunca encima de un monito ni de su recorrido, ni encimados entre ellos
        h0 = HALF.get(pr["kind"])
        if h0 is None:
            continue

        def free(x, h):
            return all(x + h + 0.05 < lo or x - h - 0.05 > hi for lo, hi in paths) and all(abs(x - ox) >= h + oh for ox, oh in placed)
        ok = None
        for size in (pr["size"], min(pr["size"], 0.75)):
            h = h0 * size
            if free(pr["x"], h):
                ok = pr["x"]; break
            cands = sorted([0.08 + h + k * 0.02 for k in range(int((0.84 - 2 * h) / 0.02) + 1)], key=lambda v: abs(v - pr["x"]))
            ok = next((v for v in cands if free(v, h)), None)
            if ok is not None:
                break
        if ok is None:   # no cabe: el objeto va al lado contrario de los monitos y ellos se quedan de su lado
            right = sum(lo + hi for lo, hi in paths) / max(1, 2 * len(paths)) < 0.5 if paths else True
            ok = 0.92 - h if right else 0.08 + h
            edge = ok - h - 0.06 if right else ok + h + 0.06
            for a in P["actors"]:
                for obj, k_ in [(a, "x")] + [(e, "to") for e in a["timeline"] if e.get("to") is not None]:
                    if (right and obj[k_] > edge) or (not right and obj[k_] < edge):
                        obj[k_] = round(edge, 2)
            fixed.append(f"{pr['kind']} sin hueco: va al lado y los monitos se recorren")
        if abs(ok - pr["x"]) > 0.01 or size != pr["size"]:
            fixed.append(f"{pr['kind']} x{pr['x']:.2f}->x{ok:.2f} tamaño {size:.2f} (tapaba a un monito u otro objeto)")
        pr["x"], pr["size"] = round(ok, 2), size
        placed.append((pr["x"], h))
    keep = []
    for pr in P["props"]:
        if pr["kind"] in ("chart", "house", "car", "scale", "piggy", "plant") and sc in ("stairs", "mountain", "podium"):
            fixed.append(f"{pr['kind']} en {sc}: fuera (el monito sube y lo taparia)"); continue
        if pr["kind"] not in ("chart", "coins", "bills", "money_rain") and sc in ("office", "bedroom"):
            fixed.append(f"{pr['kind']} en {sc}: fuera (se encima con los muebles)"); continue
        if pr["kind"] == "wall" and sc in ("office", "bedroom", "bank", "gym", "podium", "stairs", "mountain"):
            fixed.append(f"muro dentro de {sc}: fuera (atraviesa los muebles)"); continue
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
          "wave": "saluda", "think": "piensa", "look_up": "mira hacia arriba", "sad": "esta triste", "give": "da algo",
          "count": "cuenta dinero", "shrug": "se encoge de hombros", "stress": "se agarra la cabeza", "dance": "baila",
          "water": "riega", "read": "lee"}
PROP_ES = {"coins": "pila de monedas", "chart": "grafica", "boulder": "roca", "wall": "muro", "bills": "fajos de billetes",
           "finish": "meta", "money_rain": "lluvia de billetes", "plant": "planta que crece", "piggy": "alcancia",
           "house": "casa que se construye", "car": "coche", "hourglass": "reloj de arena", "scale": "balanza"}
HOLD_ES = {"phone": "un celular", "box": "una caja", "money": "billetes", "coins": "monedas", "bag": "una bolsa de compras",
           "can": "una regadera", "book": "un libro", "card": "una tarjeta", "cart": "un carrito de super"}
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
        self.chains = {a.get("chain") for a in P["actors"]} - {None}
        self.bubbles = {a.get("bubble") for a in P["actors"]} - {None}


# palabra del texto -> que se tiene que VER para que el beat cuente lo mismo sin voz
EVIDENCE = [
    ("correr", r"\bcorr|carrera|persig|\bhuy", lambda v: v.acts & {"run", "sprint"} or v.scene == "track"),
    ("caer", r"\bca(e|id|ig|y)|derrumb|colaps|tropiez|\bhund|quiebr|bancarrot",
     lambda v: v.acts & {"fall", "kneel", "sad", "tired"}),
    ("subir", r"\bsub[eio]|escal|\bcima\b|cumbre|ascien", lambda v: "climb" in v.acts or v.scene in ("stairs", "mountain") or "chart" in v.props),
    ("crecer", r"\bcrec|multiplic|dispar|exponenc|duplic", lambda v: v.props & {"chart", "coins", "money_rain", "plant", "bills", "piggy"}
     or v.icons & {"chart-line", "chart-column", "arrow-trend-up", "seedling", "tree", "sack-dollar", "coins"}),
    ("ahorrar", r"ahorr|\bguard", lambda v: v.props & {"coins", "piggy", "bills"} or v.holds & {"money", "coins"} or v.icons & MONEY_IC or v.scene == "bank"),
    ("gastar/comprar", r"\bgast[aeoó]|\bcompr|\blujo|presum|derroch|caprich", lambda v: v.holds & {"bag", "money", "box", "cart", "card"}
     or v.props & {"car", "house"} or v.acts & {"give"}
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
    ("deuda", r"\bdeud|prestam|tarjeta|credito|\bcuota", lambda v: v.chains or "boulder" in v.props or v.holds & {"card"}
     or v.icons & {"credit-card", "receipt", "handcuffs"} or "box" in v.holds),
    ("esperar", r"\besper|pacien", lambda v: v.props & {"hourglass", "plant"} or v.acts & {"think", "sit", "look_up", "water"}
     or v.icons & {"hourglass", "clock", "calendar", "seedling"}),
    ("tiempo", r"\btiempo\b|\breloj|\bhoras?\b|\btarde\b", lambda v: v.props & {"hourglass"} or v.icons & {"clock", "hourglass", "calendar"}
     or v.scene == "bedroom"),
    ("desear/soñar", r"\bsuen|\bdese|\bimagin|\bquiere\b|antoj", lambda v: v.bubbles or v.acts & {"think", "look_up"}),
    ("casa", r"\bcasa\b|\bhogar|depa", lambda v: "house" in v.props or v.icons & {"house", "house-chimney"}),
    ("coche", r"\bauto\b|\bcoche|\bcarro\b", lambda v: "car" in v.props or v.icons & {"car", "car-side"} or "car" in v.bubbles),
    ("comparar/pesar", r"\bpes[ao]\b|balanz|\bvale mas", lambda v: "scale" in v.props or v.chains or "boulder" in v.props),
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
        h += f", arrastra una bola con cadena «{a['chain']}»" if a.get("chain") else ""
        h += f", globo de pensamiento con icono {a['bubble']}" if a.get("bubble") else ""
        pl = f", lugar {a['place']}" if a.get("place") else ""
        who.append(f"{a['label'] or a['id']} ({COLOR_ES.get(a['color'], a['color'])}, x{a['x']:.2f}{h}{pl}): " + " → ".join(steps))
    extra = []
    if P["props"]:
        extra.append("props: " + ", ".join(PROP_ES[p["kind"]] + (f" ({'/'.join(p['labels'])})" if p.get("labels") else "")
                                           + (" que baja/se rompe/se va" if p.get("dir") == "down" else "") for p in P["props"]))
    if P["fx"] != "none":
        extra.append(f"efecto: {P['fx']}")
    return (f"beat {i} ({b['duration']:.1f}s) · {place} · mood {P['mood']} · texto: «{P['text']}» · "
            + (" | ".join(who) or "SIN PERSONAJES") + (" · " + " · ".join(extra) if extra else ""))


def lint(beats: list[dict]) -> list[tuple[int, str, str]]:
    """Revision del codigo. Devuelve [(beat, 'DURA'|'revisar', motivo)] y unifica etiqueta/color por personaje."""
    out, first, label_of, chains = [], {}, {}, {}
    for b in beats:   # continuidad: cada id conserva la etiqueta y el color con que aparecio
        for a in b["params"].get("actors") or [] if b["template"] == "S_beat" else []:
            if a["id"] in first:
                a["label"], a["color"] = first[a["id"]]
            else:
                first[a["id"]] = (a["label"], a["color"])
            if a.get("chain"):   # la bola con cadena dice lo mismo todo el video
                a["chain"] = chains.setdefault(a["id"], a["chain"])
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
    places = [(b["params"]["scene"], tuple(sorted(o["icon"] for o in b["params"].get("set", {}).get("objects", []))))
              for b in beats if b["template"] == "S_beat"]
    changes = sum(1 for x, y in zip(places, places[1:]) if x != y)
    if len(set(places)) > 5:
        out.append((-1, "DURA", f"{len(set(places))} lugares distintos: maximo 4-5, cada uno de 2+ beats seguidos"))
    if places:
        top = max(places.count(x) for x in set(places))
        if top > len(places) * 0.5:
            out.append((-1, "DURA", f"{top} de {len(places)} beats en el mismo lugar: usa 3-4 lugares, la historia tiene que moverse"))
        if len(set(places)) < 3:
            out.append((-1, "DURA", "menos de 3 lugares: se siente monotono"))
        res = set()
        for _, b in sb:
            P = b["params"]
            res |= {p["kind"] for p in P["props"]} | {"chain" for a in P["actors"] if a.get("chain")} \
                | {"bubble" for a in P["actors"] if a.get("bubble")} | {a.get("hold") for a in P["actors"] if a.get("hold")}
            res |= {e["act"] for a in P["actors"] for e in a["timeline"]} & {"run", "sprint", "push", "climb", "fall", "jump", "dance",
                                                                                "give", "count", "water", "stress", "celebrate", "carry"}
        if len(res) < 5:
            out.append((-1, "DURA", f"poca animacion en todo el video ({', '.join(sorted(res)) or 'nada'}): usa mas acciones y "
                                    "objetos animados (cadena, globo, planta, alcancia, coche, casa, reloj de arena, balanza...)"))
    if places and changes > len(places) * 0.6:
        out.append((-1, "DURA", f"cambia de lugar {changes} veces en {len(places)} beats: se siente random; quedate 2+ beats en cada lugar"))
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
        elif all(e["act"] in ("idle", "think", "sad", "point") and e.get("to") is None for a in P["actors"] for e in a["timeline"]) \
                and not P["props"] and P["fx"] == "none":
            out.append((i, "DURA", "nada se mueve: nadie camina ni actua y no aparece ningun objeto"))
        if P["scene"] == "custom" and len(P["set"]["objects"]) < 2:
            out.append((i, "DURA", "escenario custom con menos de 2 objetos: no se entiende donde estamos"))
        roles = {w for w in re.findall(r"[a-z]+", _plain(txt)) if re.search(r"(dor|dora|ista)s?$", w) and len(w) > 5}
        if any(re.search(r"(dor|dora|ista)$", n) for n in names) and roles - names:
            out.append((i, "revisar", f"el texto llama «{', '.join(sorted(roles - names))}» a alguien: usa su etiqueta"))
        v = _Seen(P)
        if "push" in v.acts and not v.props & {"boulder", "wall"} and "cart" not in v.holds:
            out.append((i, "DURA", "alguien empuja pero no hay roca ni muro: empuja la nada"))
        for a in P["actors"]:
            odd = {e["act"] for e in a["timeline"]} & {"push", "climb", "lift", "type", "sleep", "fall"}
            if a.get("hold") == "cart":
                odd -= {"push"}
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
            out.append((i, "DURA", f"4 beats seguidos en {P['scene']}: se siente monotono, cambia de lugar"))
        prev = look
    return out


CRITIC = """Eres el editor de calidad MAS EXIGENTE de un canal de Shorts animados de monitos SIN VOZ (solo musica y texto en
pantalla). Tu trabajo es ENCONTRAR FALLAS, no aplaudir. El espectador ve cada beat ~4 segundos sin voz: si el dibujo no
cuenta lo mismo que el texto, el video se siente random y lo pasa.

IDEA: {idea}

LO QUE SE VE EN CADA BEAT (lo describe el codigo a partir de lo que el motor dibuja; es la verdad, juzga ESTO):
{seen}
{vision}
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
{vfield}Cada campo vale "ok", "debil" (se entiende a medias o es generico) o "mal" (no se entiende o contradice).
Nota de cada beat 0-10: 9-10 solo si es claro, especifico y memorable; generico = 6-7; con un "debil" max 7; con un
"mal" max 4. Nota global: un Short promedio es 6-7; mas de 8 SOLO si todos los campos de todos los beats son "ok".
Si dudas, baja la nota. "porque" debe citar lo que se ve (accion, escena u objeto), no frases genericas.

Para CADA beat con algun "debil" o "mal", con alerta real o con fallas visuales, reescribelo COMPLETO (mismo formato JSON del beat, mismos
id/etiquetas/colores; texto max 9 palabras y max 3 renglones de 17 caracteres, una *palabra* clave; usa el objeto, la
accion o el escenario "custom" que haga obvia la idea).
HISTORIA (JSON, "i" = numero de beat): {story}

Devuelve SOLO JSON:
{{"beats": [{{"i": 0, "texto": "ok|debil|mal", "lugar": "ok|debil|mal", "objetos": "ok|debil|mal",
  "continuidad": "ok|debil|mal", "ritmo": "ok|debil|mal",{vjson} "nota": 0-10, "porque": "..."}}, ...uno por CADA beat...],
 "arco": {{"inicio": "ok|debil|mal", "conflicto": "ok|debil|mal", "final": "ok|debil|mal", "porque": "..."}},
 "score": 0-10,
 "fixed": [{{"i": N, "beat": {{"template": "S_beat", "duration": 4.0, "params": {{...}}}}}}]}}"""


VISION = """
TE ADJUNTO LA IMAGEN con 2 cuadros REALES de cada beat (rotulados BEAT 0, BEAT 1...), tal como los vera el espectador.
Juzga la IMAGEN, no la intencion del guion. Busca fallas concretas: algo cortado o fuera del cuadro, monitos o etiquetas
encimados, iconos amontonados en el fondo, objetos tapando a un monito o al texto, algo flotando o en un lugar absurdo,
un monito que no hace lo que dice el texto, una escena vacia o que no se entiende sin voz."""
VFIELD = """- imagen: mirando los 2 cuadros de ese beat, ¿se entiende lo que dice el texto y se ve limpio? Lista en "fallas" cada
  problema visual concreto que veas (vacio si no hay).
"""
EYE = """Mira esta hoja: son 2 cuadros REALES de cada beat de un Short de monitos (rotulados BEAT 0, BEAT 1...). Es un estilo
simple a proposito: monitos negros con etiqueta de color, iconos planos, globos de pensamiento con un icono, texto blanco
arriba. Eso NO es falla. Olvida la intencion del guion: solo cuenta lo que se VE. Para CADA beat contesta:
- "muestra": ¿un espectador que solo ve los cuadros entiende lo que dice el texto? "si" o "no" (solo "no" si falta la cosa
  principal: el texto dice muro y no hay muro; dice que cae y esta de pie). Expresiones de la cara o emociones finas no cuentan.
- "falta": si es "no", que cosa concreta del texto no aparece.
- "graves": SOLO errores de modelado o edicion que cualquiera notaria: algo cortado por el borde, texto o etiqueta tapados o
  encimados de forma que no se leen, un objeto o monito atravesando muebles/piso o flotando sin apoyo, objetos amontonados uno
  encima de otro, un monito sin piso. Lista vacia si no hay. Nada de gustos ("composicion apretada", "podria ser mas dinamico").
Textos de cada beat:
{texts}
Devuelve SOLO JSON:
{{"beats": [{{"i": 0, "muestra": "si|no", "falta": "", "graves": ["..."]}}, ...uno por CADA beat...]}}"""


def eye(img: bytes, beats: list[dict]) -> list[tuple[int, str]]:
    """Revision solo visual (otra llamada, sin el guion): devuelve [(beat, problema)]."""
    from google.genai import types
    texts = "\n".join(f"BEAT {i}: «{b['params'].get('text', '')}»" for i, b in enumerate(beats))
    r = parse_json_loose(gemini_generate([types.Part.from_bytes(data=img, mime_type="image/jpeg"), EYE.format(texts=texts)],
                                         temperature=0.1))
    out = []
    for row in (r if isinstance(r, list) else r.get("beats") or []):   # a veces manda la lista sola
        try:
            i = int(row.get("i"))
        except Exception:
            continue
        if not 0 <= i < len(beats):
            continue
        if _plain(row.get("muestra", "")).startswith("no"):
            out.append((i, "no se ve lo que dice el texto: " + str(row.get("falta", ""))[:120]))
        for f in (row.get("graves") or [])[:2]:
            if isinstance(f, str) and f.strip():
                out.append((i, "falla visual: " + f[:120]))
    return out


FIELDS = ("texto", "lugar", "objetos", "continuidad", "ritmo")
_ENG: list = []


def _engine():
    """El motor 2D (faceless-render/engine2d) en este mismo proceso, para dibujar cuadros sueltos. None si no esta."""
    if _ENG:
        return _ENG[0]
    import importlib.util
    import os
    R = None
    for d in [os.environ.get("RENDER_DIR", ""), ROOT / "render" / "engine2d", ROOT.parent / "faceless-render" / "engine2d"]:
        d = Path(d) if d else None
        if d and (d / "stickman.py").exists():
            try:
                sys.path.insert(0, str(d))
                spec = importlib.util.spec_from_file_location("render2d", d / "render2d.py")
                R = importlib.util.module_from_spec(spec); sys.modules["render2d"] = R; spec.loader.exec_module(R)
                import stickman
                stickman.register()
            except Exception as e:
                log(STAGE, f"motor no disponible para la hoja de cuadros: {str(e)[:120]}")
                R = None
            break
    _ENG.append(R)
    return R


def contact_sheet(beats: list[dict], fracs=(0.3, 0.85)) -> bytes | None:
    """Cuadros reales de cada beat (lo que vera el espectador) en una sola imagen JPEG: 4 beats por renglon."""
    R = _engine()
    if R is None:
        return None
    import skia
    tw_, th_ = 216, 384
    per = 4
    rows = (len(beats) + per - 1) // per
    big = skia.Surface(tw_ * len(fracs) * per + (per - 1) * 12, rows * (th_ + 46))
    surf = skia.Surface.MakeRaster(skia.ImageInfo.Make(R.W, R.H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType))
    with big as cb:
        cb.clear(skia.ColorBLACK)
        for i, b in enumerate(beats):
            T = float(b["duration"])
            fn = R.T2D[b["template"]][0]
            ox, oy = (i % per) * (tw_ * len(fracs) + 12), (i // per) * (th_ + 46)
            R.text(cb, f"BEAT {i}", ox + tw_ * len(fracs) / 2, oy + 24, 30, (255, 220, 80), 255, "black")
            for k, f in enumerate(fracs):
                R.EV.clear(); R._PREV[0] = -1.0
                with surf as c:
                    c.clear(R.C((20, 16, 14)))
                    try:
                        fn(c, f * T + 0.18, T, b["params"])
                    except Exception as e:
                        R.text(c, f"ERROR {str(e)[:40]}", R.W / 2, R.H / 2, 40, (255, 80, 80))
                cb.drawImageRect(surf.makeImageSnapshot(), skia.Rect.MakeXYWH(ox + k * tw_, oy + 40, tw_ - 3, th_),
                                 skia.SamplingOptions(skia.FilterMode.kLinear))
    return bytes(big.makeImageSnapshot().encodeToData(skia.kJPEG, 82))



def grade(r: dict, beats: list[dict], alerts: list[tuple], vision: bool = False) -> dict | None:
    """La nota la pone el codigo. None si el editor no reviso todos los beats (revision invalida).
    Con vision, el campo "imagen" y cada falla visual reportada tambien bajan la nota."""
    fields = FIELDS + (("imagen",) if vision else ())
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
        m = [_plain(rows[i].get(f, "debil" if f == "imagen" else "")) for f in fields]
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
    if hard:   # con una falla dura sin arreglar no puede ser un video de 9
        s = min(s, 8.0)
    visual = [f"{i}: {f}" for i in range(n) for f in (rows[i].get("fallas") or []) if isinstance(f, str) and f.strip()] if vision else []
    s -= min(1.0, 0.15 * len(visual))
    s = min(s, 9.2)   # nadie es perfecto: un 10 en todo es un editor que no reviso
    return {"score": round(max(0.0, s), 1), "gemini": r.get("score"), "weak": weak, "hard": hard, "soft": soft,
            "vision": vision, "visual": visual[:12],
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
        img = None
        try:
            img = contact_sheet(beats)
        except Exception as e:
            log(STAGE, f"hoja de cuadros fallo: {str(e)[:120]}")
        if img:
            (JOB.parent / "monitos_sheet.jpg").write_bytes(img)
        for _ in range(2):   # si no revisa todos los beats, se le vuelve a pedir
            try:
                prompt = CRITIC.format(
                    idea=item["idea"], seen=seen, alerts=al, scenes="|".join(SCENES), acts="|".join(ACTS),
                    holds="|".join(HOLDS), props="|".join(PROPS), fx="|".join(FX), icons=" ".join(sorted(ICONS)),
                    vision=VISION if img else "", vfield=VFIELD if img else "",
                    vjson=' "imagen": "ok|debil|mal", "fallas": ["..."],' if img else "",
                    story=json.dumps([{"i": i, **b} for i, b in enumerate(beats)], ensure_ascii=False))
                if img:
                    from google.genai import types
                    contents = [types.Part.from_bytes(data=img, mime_type="image/jpeg"), prompt]
                else:
                    contents = prompt
                r = parse_json_loose(gemini_generate(contents, temperature=0.2))
                g = grade(r, beats, alerts, vision=bool(img))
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
        for v in g.get("visual", [])[:8]:
            log(STAGE, f"  [visual] beat {v}")
        g["alerts"] = [f"[{k}] {i}: {m}" for i, k, m in alerts][:20]
        g["rounds"] = rnd + 1
        seen_by_eye = []
        if img:
            try:
                seen_by_eye = eye(img, beats)
            except Exception as e:
                log(STAGE, f"ojo sin respuesta: {str(e)[:120]}")
        if seen_by_eye:   # lo que el ojo ve baja la nota y entra como alerta para que la siguiente ronda lo arregle
            miss = sum(1 for _, m in seen_by_eye if m.startswith("no se ve"))
            fails = len(seen_by_eye) - miss
            g["score"] = round(max(0.0, g["score"] - min(2.0, 0.4 * miss) - min(2.0, 0.4 * fails)), 1)
            g["visual"] = (g.get("visual", []) + [f"{i}: {m}" for i, m in seen_by_eye])[:16]
            for i, m in seen_by_eye[:6]:
                log(STAGE, f"  [ojo] beat {i}: {m}")
            log(STAGE, f"  nota con el ojo: {g['score']}")
        if best is None or g["score"] > best[0]["score"]:
            best = (g, copy.deepcopy(beats))
        if (g["score"] >= 8.5 and not g["hard"]) or rnd == rounds or late():
            if late():
                log(STAGE, "cordura: se acabo el tiempo, me quedo con la mejor version")
            break
        fixed, lost = 0, [(i, "revisar", m) for i, m in seen_by_eye]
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
                    if e["act"] == "push" and a.get("hold") != "cart":
                        e["act"] = "walk"; log(STAGE, f"reglas: {a['label']} empujaba la nada -> walk")
    for b in story["beats"]:   # separa a los que arrancan encimados
        acts = b["params"].get("actors") or [] if b["template"] == "S_beat" else []
        xs = sorted(acts, key=lambda a: a["x"])
        for j in range(1, len(xs)):
            if xs[j]["x"] - xs[j - 1]["x"] < 0.22:
                xs[j]["x"] = min(0.9, xs[j - 1]["x"] + 0.25)
    return story


ACCEPT, FLOOR = 7.5, 6.5
T0 = __import__("time").time()
BUDGET = 35 * 60   # el workflow muere a los 75 min: la historia tiene 35 como maximo y se queda con lo mejor que haya


def late() -> bool:
    return __import__("time").time() - T0 > BUDGET


class LowSanity(RuntimeError):
    pass


def best_story(item: dict, stories: int = 2) -> dict:
    """Hasta 2 historias: si la primera no pasa de ACCEPT tras el editor, se escribe otra y gana la mejor.
    Si ninguna llega a FLOOR, falla (auto_retry lo vuelve a intentar) antes que publicar algo sin sentido."""
    best = None
    for k in range(stories):
        st = sanity(write_story(item), item, rounds=2 if k == 0 else 1)
        sc = (st.get("sanity") or {}).get("score")
        log(STAGE, f"historia {k + 1}: nota final {sc}")
        if sc is None:   # sin editor (cuota): solo sale si el codigo no le encuentra fallas duras
            hard = [m for i, k_, m in lint(st["beats"]) if k_ == "DURA"]
            log(STAGE, f"historia {k + 1}: sin editor; el codigo encuentra {len(hard)} fallas duras")
            if not hard and st.get("ok"):
                st["sanity"] = {"score": None, "note": "sin editor por cuota; paso el revisor del codigo sin fallas duras"}
                return st
            if k == stories - 1 and best is None:
                raise LowSanity(f"sin editor y con fallas duras: {'; '.join(hard[:3])}")
            continue
        if best is None or (bool(st.get("ok")), sc) > (bool(best[1].get("ok")), best[0]):   # primero que dure lo correcto
            best = (sc, st)
        if sc >= ACCEPT or late():
            break
    if best is None:
        raise LowSanity("sin historia evaluable a tiempo")
    if best[0] < FLOOR or not best[1].get("ok"):
        raise LowSanity(f"la mejor historia saco {best[0]}/10 en cordura (duracion ok={bool(best[1].get('ok'))})")
    best[1]["sanity"]["attempts"] = k + 1
    return best[1]


def write_story(item: dict) -> dict:
    hero = ("VIAJE DEL HEROE: mundo normal -> llamado -> prueba y caida (momento mas oscuro, mood low/rain) -> "
            "se levanta -> victoria (high).") if item.get("hero") else ""
    best, note, fallback = None, "", None
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(STORY.format(
                idea=item["idea"], arc=item.get("arc", ""), hero=hero, scenes="|".join(SCENES), moods="|".join(MOODS),
                cams="|".join(CAMS), fx="|".join(FX), colors="|".join(COLORS), holds="|".join(HOLDS), acts="|".join(ACTS),
                props="|".join(PROPS), looks="|".join(LOOKS), icons=" ".join(sorted(ICONS)), vocab=VOCAB) + note, temperature=0.8))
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
            places = [b["params"]["scene"] for b in beats if b["template"] == "S_beat"]
            nchg = sum(1 for x, y in zip(places, places[1:]) if x != y)
            if ok and (len(set(places)) > 5 or nchg > len(places) * 0.55):   # brinca de lugar: se reescribe completa
                ok = False
                r["beats"] = beats; r["ok"] = True; fallback = r
                note += (f"\nY usaste {len(set(places))} lugares cambiando {nchg} veces: maximo 4 lugares y cada uno 2-4 beats "
                         "SEGUIDOS (la historia avanza dentro del lugar).")
            log(STAGE, f"historia intento {k + 1}: {len(beats)} beats, {total:.0f}s, ok={ok}")
            if ok:
                r["beats"] = beats; r["ok"] = True
                return r
            if beats and (best is None or abs(total - 65) < abs(sum(b["duration"] for b in best["beats"]) - 65)):
                r["beats"] = beats; best = r
        except Exception as e:
            log(STAGE, f"historia intento {k + 1} fallo: {str(e)[:150]}")
    if fallback:   # bien contada salvo los lugares: sigue (el editor la castiga y quiza la arregla)
        return fallback
    if not best:
        raise RuntimeError("sin historia")
    if best["beats"][-1]["template"] != "S_title":
        best["beats"].append({"template": "S_title", "duration": 3.5, "params": {"text": best.get("title", "")[:60], "act": "idle"}})
    return best


BANK = WORK / "monitos_bank"


def bank_story(q: dict, want: str | None = None) -> tuple[dict, dict] | None:
    """Historias escritas y revisadas a mano (Claude). Van PRIMERO: a la hora de los monitos Gemini casi nunca tiene cuota y el
    modelo ligero escribe historias que el editor rechaza (23/12: 1.5/10 y no salio video). Pasan igual por rules() y lint()."""
    used = {i["id"] for i in q["items"] if i.get("status") in ("done", "rendering")}
    for f in sorted(BANK.glob("*.json"), key=lambda p: (load_json(p, {}).get("order", 50), p.stem)):
        s = load_json(f, {})
        if (want and s.get("id") != want) or (not want and s.get("id") in used):
            continue
        beats = [b for b in (clean_beat(x) for x in s.get("beats", [])) if b]
        for b in beats:
            rules(b)
        hard = [m for _, k, m in lint(beats) if k == "DURA"]
        if hard:
            log(STAGE, f"banco {s.get('id')}: no pasa ({'; '.join(hard[:3])})"); continue
        item = next((i for i in q["items"] if i["id"] == s["id"]), None)
        if not item:
            item = {"id": s["id"], "idea": s.get("idea", ""), "tema": s.get("tema"), "forma": s.get("forma"), "added": dt.date.today().isoformat()}
            q["items"].append(item)
        item["status"] = "pending"; item["bank"] = True
        log(STAGE, f"banco: {s['id']}")
        return item, {**s, "beats": beats, "ok": True, "sanity": {"score": None, "note": "historia del banco, revisada a mano"}}
    return None


def main() -> int:
    q = load_json(QF, None) or ensure_queue()
    want = sys.argv[sys.argv.index("--id") + 1] if "--id" in sys.argv else None
    ready = bank_story(q, want)
    if ready:
        item = ready[0]
    elif want:
        item = next((i for i in q["items"] if i["id"] == want), None)
    else:   # variedad: no repetir el tema ni la forma del ultimo publicado
        done = [i for i in q["items"] if i.get("status") in ("done", "rendering")]
        last = done[-1] if done else {}
        pend = [i for i in q["items"] if i.get("status") == "pending" and not re.findall(BANNED, _plain(i.get("idea", "") + " " + i.get("arc", "")))]
        for i in q["items"]:
            if i.get("status") == "pending" and i not in pend:
                i["status"] = "rejected"; i["reason"] = "necesita cosas que el motor no dibuja"
        pend.sort(key=lambda i: (bool(i.get("tema")) and i.get("tema") == last.get("tema"),
                                 bool(i.get("forma")) and i.get("forma") == last.get("forma")))
        item = pend[0] if pend else None
        if not item:
            save_json(QF, q)
            q = ensure_queue()
            item = next((i for i in q["items"] if i.get("status") == "pending"), None)
    if not item:
        raise SystemExit("sin ideas pendientes")
    tried = set()
    for tries in range(3):
        if ready:
            story = ready[1]
            break   # idea 1: hasta 2 historias; si no se puede contar bien, ideas 2 y 3 con 1 historia
        log(STAGE, f"idea: {item['idea']}")
        try:
            story = best_story(item, 3 if tries == 0 else 2)
            break
        except LowSanity as e:
            log(STAGE, f"idea descartada: {e}")
            if want or tries == 2 or late():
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
    job = {"id": item["id"], "fps": 30, "style": "monitos", "watermark": "@facelessfactorytv", "scenes": scenes}
    save_json(JOB / "job.json", job)
    save_json(WORK / "monitos" / f"{item['id']}.job.json", job)   # para revisar despues lo que se publico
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
