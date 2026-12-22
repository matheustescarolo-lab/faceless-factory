"""ANIMADOR AUTONOMO de los Shorts con voz: para cada toma "V_anim" (el director solo describe la idea) Gemini escribe una
RECETA de piezas conectadas y el motor V_lab (faceless-render/engine2d/lab.py) calcula el movimiento.

  1. Gemini escribe las recetas (hasta 3 por llamada) con el manual y ejemplos parecidos.
  2. El CODIGO las corre completas y mide (lab.audit): piezas sueltas, barras que se estiran, cosas quietas, giros tan rapidos que se
     ven al reves, etiquetas con cifras que no estan en el guion... Todo error vuelve a Gemini.
  3. Un JUEZ ve 5 cuadros reales de cada una mas la tabla de movimiento medido, y decide si muestra lo que dice la voz y si es correcto.
  4. Lo que no pasa se convierte en ilustracion normal. Nunca se publica una animacion sin revisar.

  Los modelos buenos de Gemini dan ~20 llamadas al dia cada uno y se renuevan a las 08:00 UTC: a la hora de publicar ya no quedan. Por eso
  pipeline/prep_anims.py corre de madrugada con los siguientes temas (ANIM_PREP=1) y deja las recetas aprobadas en work/anims/<id>.json;
  aqui, al producir, solo se vuelven a medir y se usan.

  --rescue: despues de 2_10_illustrate; las imagenes que no salieron (cuota) se intentan como animacion en vez de quedar en icono.
Nunca rompe el pipeline. Reporte en job.json -> "anim"."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as K  # noqa: E402
from common import ROOT, WORK, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "animate"
D = importlib.import_module("2_9_direct_2d")
Q = importlib.import_module("2_97_qa2d")
PREP = os.environ.get("ANIM_PREP") == "1"
LITE = os.environ.get("ANIM_LITE", "0")   # "1" solo ligeros (para medir) | "respaldo": si no hay modelo bueno (ultima noche de un tema)
ROUNDS, MAX_CALLS, BUDGET = 3, 12 if PREP else 6, (30 if PREP else 6) * 60
WAITS = (0, 60, 150, 300) if PREP else (0, 25, 45)
T0, CALLS, DEAD, USED = time.time(), [0], set(), [""]

MANUAL = """Una receta es un objeto JSON: {"bg": "plano|noche|agua|cielo|espacio|cuerpo|calido", "title": "" (opcional, max 5 palabras),
"vars": {"nombre": "expresion"}, "parts": [piezas en orden: las de atras primero], "checks": ["expresion que siempre debe ser cierta"]}
Para COMPARAR dos casos: {"bg":..., "vars": {compartidas}, "panels": [{"label": "caso A", "parts": [...]}, {"label": "caso B", "parts": [...]}]}.
Mundo: usa un area de unos 1000 x 900 (x a la derecha, y hacia ABAJO). El motor encuadra solo. Angulos en grados; positivo = horario.

EXPRESIONES (en cualquier numero, entre comillas): t (segundos), T (duracion), k (0 a 1), pi, tus vars, y los datos de piezas ANTERIORES
como pieza.x pieza.y pieza.a (angulo). OJO: el angulo es .a, no .angle; spin no es un dato. Funciones: sin cos (radianes) sind cosd (grados) sqrt abs min max floor pow(a,b) exp
clamp(x,a,b) lerp(a,b,k) smooth(x) (0 a 1 suave) ramp(x,a,b) (0 antes de a, 1 despues de b) step(x,a) frac(x) tri(x) pulse(x,d) rnd(i) hypot atan2.
Condicional: "A if t > 2 else B".

PIEZAS (todas aceptan id, color, show [desde,hasta] de 0 a 1, alpha):
MECANICA (el motor calcula el movimiento; tu solo CONECTAS):
- gear {teeth 6-90, m (tamaño del diente, 12-18), x, y, spin (vueltas/s) o angle} | engranado: {teeth, mesh: "otro", dir: grados hacia donde queda} | mismo eje: {teeth, m, shaft: "otro"}
- wheel {r, x, y, spin o angle, style "disc|tire|pulley|planet", letters "ABC.." (rotor con letras)} | con banda: {r, x, y, belt: "otra", cross: true} | rueda en el piso: {roll: true, x: "expresion"} | {shaft}
- rack {mesh: "engrane", dir 90 (abajo) o -90, len}      - piston {x, y (del ciguenal), r, rod, bore, dir -90, spin o shaft, chamber: color}
- link {a: punto, b: punto, w} barra RIGIDA (no puede cambiar de largo)   - joint {a, b, la, lb, side 1|-1} dos barras articuladas
- rope {a, b}, spring {a, b} (si cambian de largo)       - lever {x, y, left, right, loads: [{x, mass, icon}]} se inclina sola por torque
- hoist {x, y, strands 1-6, pull: px jalados, drop, icon} polipasto   - hydraulic {w1 chico, w2 grande, push: px, icon} prensa
- pendulum {x, y, L, amp, period}   - fall {x, y, vx, vy, g, floor, bounce, r, icon} caida real   - orbit {center: punto, a, e 0-0.9, period, r}
FLUIDOS Y PARTICULAS:
- tank {x, y, w, h, level 0-1, color, shape "round", walls} (dato .top = altura del agua: sirve para flotar cosas)
- pipe {path: [[x,y]...], w}   - flow {path: "id de pipe" o [[x,y]...], speed px/s (0 = detenido), gap, size, shape "dot|arrow|icono", color, color2 y split (cambia de color), closed}
- gas {box: [x0,y0,x1,y1], n, speed 0.3-3 (temperatura)}   - walk {x, y, r, n, draw, exit} camino al azar dentro de un circulo
FORMAS (para armar lo que no tiene pieza: organos, edificios, moleculas, electrodos, llaves):
- shape {kind "rect|circle|ring|ellipse|arc|poly|line|icon|text", x, y, w, h, r, pts [[x,y]..] (relativos), icon, size, text, rot, scale, opacity, edge, line, round, glow, parent: "id" (se pega a esa pieza y gira con ella), repeat: n (usa i en las expresiones)}
- curve {x: "expresion de u", y: "expresion de u y t", fill_to: y, draw: 0-1, w} u va de 0 a 1: olas, señales, terrenos, trayectorias
- grid {x, y, rows, cols, gap, size, shape "rect|circle|icono", count (cuantas aparecen), on (cuantas de color), on_color, shake (vibracion)}
- arrow {from: punto, to: punto o vec: [dx,dy], w}   - ground {y}   - gauge {at: [x,y], label, value 0-1}
- label {of: "id", text (max 5 palabras), color} (el motor la acomoda; max 4)
PUNTO = [x, y] | "id" | {"on": "id", "r": px, "deg": grados} (punto pegado a una rueda: gira con ella) | {"on": "id", "dx":, "dy":}
COLORES: steel dark brass copper water ice fire wood stone blood bluish air yellow pink black green purple sand earth teal red orange blue white gray cream none"""

WRITE = """Eres ingeniero y animador: conviertes una frase narrada en una animacion que ENSEÑA de verdad como funciona algo.
No escribes codigo: escribes una RECETA de piezas conectadas y el motor calcula la fisica.

{manual}

REGLAS
1. Lo que se mueve tiene que ser LO QUE DICE LA VOZ, en el mismo orden y en el segundo en que lo dice (te doy los tiempos). Si la voz
   explica una causa y un efecto, se ven los dos: primero la causa, luego el efecto.
2. CONECTA: si dos piezas se tocan o una empuja a la otra, usa mesh, belt, shaft, joint, piston, parent o una expresion con los datos de
   la otra (barco.y = "camara.top-60"). Un solo motor por mecanismo: SOLO una pieza lleva spin; las demas se mueven porque la primera
   las mueve. Ejemplo rotores/contadores: b.angle = "36*floor(a.a/360)" (b avanza un paso por vuelta de a). Jamas dos movimientos inventados por separado que deberian ir juntos.
3. Fisica y hechos correctos: sentidos de giro, que va mas rapido, que sube cuando otro baja, proporciones logicas. Si el tema es real
   (organo, maquina, fenomeno), respeta su orden y estructura reales, simplificados.
4. El movimiento dura TODA la toma (ciclos o avance continuo). Velocidades que el ojo pueda seguir: spin 0.1 a 0.5; flow 80 a 250.
5. Dibujo sencillo y claro, piezas GRANDES que llenen el area en ancho Y alto (nada de tiras de circulos chicos), 4 a 14 piezas. Que se reconozca el objeto (usa formas o iconos).
   Moleculas o particulas en grid: size = 0.8 del gap mas chico, para que se vean separadas; para que se acomoden distinto cambia gap y shake.
   Si el cambio real es pequeño (9 %), deja fijo un contorno del tamaño de antes (shape edge, color none) y una flecha, para que se note.
6. Textos: solo label/title/gauge en español, max 4 etiquetas de 1 a 5 palabras, que nombren piezas o digan que pasa. Cifras SOLO si la voz las dice.
7. En "checks" escribe 1 a 3 comprobaciones fisicas que comparen datos de piezas (conservacion, limites, "no atraviesa"), no "t >= 0".
ICONOS disponibles: {icons}

EJEMPLOS APROBADOS (mira como conectan las piezas). Si uno YA muestra justo lo que explica la voz, no lo reinventes: devuelve
{{"n": numero, "usar": "nombre entre corchetes"}} en vez de "receta". Si se parece, parte de el y cambia lo necesario:
{examples}

ANIMACIONES QUE NECESITO:
{jobs}
{fix}
Devuelve SOLO JSON: {{"anims": [{{"n": numero, "receta": {{...}}}}, ...una por cada animacion pedida]}}"""

JUDGE = """Eres un profesor de fisica y editor MUY exigente. Te adjunto una hoja: cada renglon es UNA animacion (rotulada ANIM n) con 5 cuadros
en orden, de izquierda a derecha. Los subtitulos van aparte: la zona vacia de arriba y abajo es normal. El estilo es simple a proposito.
Como los cuadros son fijos, te doy tambien el MOVIMIENTO MEDIDO por el codigo: confia en esas medidas para saber que gira, hacia donde y cuanto.

{jobs}

Tu trabajo es ENCONTRAR lo que esta mal: aprobar una animacion falsa es peor que rechazar una buena. Para CADA animacion contesta, en orden:
- "veo": que objeto se reconoce y que pasa del primer al ultimo cuadro, SOLO con lo que se ve (sin repetir la idea).
- "real": como funciona esto en la realidad: que pieza mueve a cual, en que sentido y en que orden.
- "diferencias": en que contradice la animacion a esa realidad (mira CONEXIONES y los giros medidos). Simplificar esta bien; contradecir no.
- "muestra": ¿alguien que oye la frase y ve esto entiende mejor lo que se explica? "si" o "no".
- "correcto": ¿lo que se mueve es fisica y factualmente correcto (sentido, orden, causa y efecto, quien mueve a quien, que va mas rapido)? "si" o "no".
- "graves": errores que cualquiera notaria: piezas que deberian moverse juntas y no lo hacen, algo que atraviesa a otro, flotando sin sentido,
  texto tapado o cortado, objeto irreconocible, escena casi vacia. Lista vacia si no hay. Nada de gustos.
- "claridad": del 1 al 10, que tan bien se entiende sin leer la idea (menos de 7 = no se publica).
- "arreglo": si algo esta mal, que cambiar exactamente (pieza y como).
Devuelve SOLO JSON: {{"anims": [{{"n": 0, "veo": "...", "real": "...", "diferencias": ["..."], "claridad": 0, "muestra": "si|no", "correcto": "si|no", "porque": "...", "graves": ["..."], "arreglo": "..."}}]}}"""


def think(contents, temp: float) -> str:
    """Gemini SIN los modelos 'lite': el 22/12 con todo saturado el lite escribio y aprobo mecanismos falsos. Si no hay modelo bueno
    a tiempo, la toma se queda como ilustracion."""
    from google import genai
    from google.genai import types
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY no definido")
    last = None
    pick = lambda ms, lite: [x for x in ms if ("lite" in x) == lite][:4]
    for wait in WAITS:
        left = BUDGET - (time.time() - T0) - wait
        if left < 30:
            break
        if last is not None and wait:
            log(STAGE, f"modelos ocupados; reintento en {wait}s")
            time.sleep(wait)
        cl = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=int(min(150, left) * 1000)))
        every = K.discover_flash_models(cl)
        ms = pick(every, True) if LITE == "1" else pick(every, False) + (pick(every, True) if LITE == "respaldo" else [])
        if ms and all(m in DEAD for m in ms):
            break
        for m in ms:
            if m in DEAD:
                continue
            if time.time() - T0 > BUDGET:
                break
            try:
                r = cl.models.generate_content(model=m, contents=contents, config=types.GenerateContentConfig(temperature=temp, response_mime_type="application/json"))
                if r.text:
                    log(STAGE, f"modelo {m}")
                    USED[0] = m
                    return r.text
            except Exception as e:
                last = e
                day = "PerDay" in str(e)   # sin cuota hasta las 08:00 UTC: insistir solo gasta tiempo
                if day:
                    DEAD.add(m)
                log(STAGE, f"{m}: {str(e)[:60]}" + (" (cuota del DIA agotada)" if day else ""))
    raise RuntimeError(f"sin modelo bueno disponible: {str(last)[:120]}")


def ask(contents, temp):
    if CALLS[0] >= MAX_CALLS or time.time() - T0 > BUDGET:
        raise RuntimeError("se acabo el presupuesto de llamadas o de tiempo")
    CALLS[0] += 1
    r = parse_json_loose(think(contents, temp))
    return r.get("anims") or [] if isinstance(r, dict) else r


def words_of(s: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-záéíóúñ]{4,}", str(s).lower())}


def library() -> dict:
    """recetas ya aprobadas: las de fabrica y las de otros videos."""
    pool = dict(load_json(ROOT / "pipeline" / "data" / "anim_examples.json", {}))
    for f in sorted((WORK / "anims").glob("*.json"))[-60:]:
        for k, v in (load_json(f, {}).get("anims") or {}).items():
            pool[f"{f.stem}_{k}"] = v
    return pool


def examples(jobs: list[dict], n: int = 4) -> str:
    """las mas parecidas a lo que se pide."""
    pool = library()
    want = words_of(" ".join(j["idea"] + " " + j["voz"] for j in jobs))
    rank = sorted(pool.items(), key=lambda kv: -len(want & words_of(kv[1].get("frase", "") + " " + json.dumps(kv[1].get("receta", {}), ensure_ascii=False))))
    return "\n".join(f"- [{k}] «{v.get('frase')}» ({v.get('T')} s): {json.dumps(v.get('receta'), ensure_ascii=False)}" for k, v in rank[:n] if v.get("receta"))


def texts(rc: dict) -> list[str]:
    out = [str(rc.get("title") or "")]
    for q in rc.get("panels") or [rc]:
        if isinstance(q, dict):
            out.append(str(q.get("label") or "") if rc.get("panels") else "")
            for p in q.get("parts") or []:
                if isinstance(p, dict):
                    out += [str(p.get("text") or ""), str(p.get("label") or "")]
    return [x for x in out if x]


def review(L, rc, job, allowed) -> tuple[list[str], list[str]]:
    """(errores, tabla de movimiento) de una receta."""
    if not isinstance(rc, dict):
        return ["la receta no es un objeto"], []
    err, warn, tab = L.audit(rc, job["T"])
    tx = texts(rc)
    b = D.bad_numbers(tx, allowed)
    if b:
        err.append(f"cifras que la voz no dice en las etiquetas: {', '.join(sorted(set(b)))}")
    lg = [x for x in tx if len(x.split()) > 6]
    if lg:
        err.append(f"etiqueta demasiado larga: «{lg[0]}» (max 5 palabras)")
    return err + warn, tab


def strip(R, L, items: list[tuple[int, dict, float]]) -> bytes:
    """un renglon por animacion, 5 cuadros reales cada una."""
    import skia
    fr, tw_, th_ = (0.06, 0.28, 0.5, 0.72, 0.95), 300, 316
    big = skia.Surface(len(fr) * (tw_ + 6), len(items) * (th_ + 44))
    surf = skia.Surface.MakeRaster(skia.ImageInfo.Make(R.W, R.H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType))
    with big as cb:
        cb.clear(skia.ColorBLACK)
        for r, (n, rc, T) in enumerate(items):
            y = r * (th_ + 44)
            R.text(cb, f"ANIM {n}", 70, y + 20, 26, (255, 220, 80), 255, "black")
            for k, f in enumerate(fr):
                R.EV.clear(); R._PREV[0] = -1.0
                with surf as c:
                    c.clear(R.C((20, 16, 14)))
                    L.V_lab(c, f * T, T, rc)
                cb.drawImageRect(surf.makeImageSnapshot(), skia.Rect.MakeLTRB(0, 420, 1080, 1557), skia.Rect.MakeXYWH(k * (tw_ + 6), y + 40, tw_, th_),
                                 skia.SamplingOptions(skia.FilterMode.kLinear))
                R.text(cb, f"{f * T:.1f}s", k * (tw_ + 6) + 34, y + th_ + 24, 20, (255, 220, 80), 255, "bold")
    return bytes(big.makeImageSnapshot().encodeToData(skia.kJPEG, 86))


def solve(R, L, jobs: list[dict], allowed) -> list[dict]:
    """llena job["receta"] en las que pasan todo; las demas quedan sin receta y con el motivo."""
    from google.genai import types
    pend = list(jobs)
    icons = " ".join(sorted(set(D.CAT.get("icons", [])) & set(R.ICONS)))
    for rnd in range(ROUNDS):
        if not pend:
            break
        desc = "\n".join(f"ANIM {j['n']} (dura {j['T']:.1f} s): idea: {j['idea']}\n   VOZ con tiempos: {j['voz']}\n   contexto del video: {j['ctx']}" for j in pend)
        fix = "".join(f"\nTu version anterior de ANIM {j['n']} NO paso. Problemas:\n- " + "\n- ".join(j["bad"][:7]) + f"\nReceta anterior: {json.dumps(j.get('last'), ensure_ascii=False)[:5000]}"
                      for j in pend if j.get("bad"))
        try:
            rows = ask(WRITE.format(manual=MANUAL, icons=icons, examples=examples(pend), jobs=desc, fix="\nCORRIGE:" + fix if fix else ""), 0.4 if fix else 0.7)
        except ValueError as e:   # JSON roto: otra ronda
            log(STAGE, f"ronda {rnd + 1}: JSON invalido: {str(e)[:90]}")
            continue
        except Exception as e:
            log(STAGE, f"ronda {rnd + 1}: sin receta: {str(e)[:140]}")
            for j in pend:
                j.setdefault("bad", []).append("sin respuesta de Gemini")
            break
        got = {}
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and str(r.get("n", "")).strip().isdigit():
                u = library().get(str(r.get("usar") or "").strip("[] "))
                got[int(r["n"])] = r.get("receta") or r.get("recipe") or (u or {}).get("receta")
        ok = []
        for j in pend:
            rc = got.get(j["n"])
            if rc is None:
                j["bad"] = ["no la devolviste"]
                continue
            j["last"] = rc
            j["bad"], j["tab"] = review(L, rc, j, allowed)
            log(STAGE, f"ronda {rnd + 1} ANIM {j['n']}: " + (f"{len(j['bad'])} errores del codigo: {' | '.join(j['bad'][:3])}" if j["bad"] else "la fisica pasa"))
            if not j["bad"]:
                ok.append(j)
        if not ok:
            continue
        try:
            img = strip(R, L, [(j["n"], j["last"], j["T"]) for j in ok])
            (WORK / f"anim_sheet_{rnd + 1}.jpg").write_bytes(img)
            info = "\n".join(f"ANIM {j['n']} (dura {j['T']:.1f} s)\n  VOZ: {j['voz']}\n  IDEA: {j['idea']}\n  MOVIMIENTO MEDIDO:\n    " + "\n    ".join(j["tab"][:26]) for j in ok)
            ver = ask([types.Part.from_bytes(data=img, mime_type="image/jpeg"), JUDGE.format(jobs=info)], 0.1)
        except Exception as e:   # sin juez no se publica
            log(STAGE, f"ronda {rnd + 1}: sin juez: {str(e)[:140]}")
            for j in ok:
                j["bad"] = ["sin juez"]
            break
        ver = {int(v["n"]): v for v in ver if isinstance(v, dict) and str(v.get("n", "")).strip().isdigit()}
        for j in ok:
            v = ver.get(j["n"])
            if v is None:
                j["bad"] = ["el juez no la reviso"]
                continue
            gr = [str(x) for x in (v.get("graves") or []) if str(x).strip()]
            si = lambda k: str(v.get(k, "")).lower().strip().startswith("s")
            try:
                nota = float(str(v.get("claridad", 0)).split("/")[0])
            except ValueError:
                nota = 0.0
            if si("muestra") and si("correcto") and not gr and nota >= (9 if "lite" in USED[0] else 7):   # el ligero regala puntos
                j["receta"], j["rondas"] = j["last"], rnd + 1
                log(STAGE, f"ANIM {j['n']} APROBADA en la ronda {rnd + 1} ({nota:.0f}/10): {str(v.get('veo', ''))[:160]}")
            else:
                j["bad"] = [x for x in [("" if si("muestra") else "no se entiende: ") + ("" if si("correcto") else "INCORRECTO: ") + f"(claridad {nota:.0f}/10) " + str(v.get("porque", ""))]
                                      + ([] if si("correcto") else [str(x) for x in (v.get("diferencias") or [])][:3]) + gr + [f"arreglo: {v.get('arreglo', '')}"] if x.strip()]
                log(STAGE, f"ANIM {j['n']} rechazada: {' | '.join(j['bad'])[:260]}")
        pend = [j for j in pend if not j.get("receta")]
    return jobs


def groups(job: dict, rescue: bool) -> list[dict]:
    """tomas que piden animacion; las seguidas con 'continue' son UNA sola animacion con reloj comun."""
    sc, words, out = job["scenes"], job.get("words") or [], []
    for i, s in enumerate(sc):
        P = s.get("params") or {}
        if rescue:
            if not (P.get("_illus") and P.get("_subject")):
                continue
        elif s.get("template") != "V_anim":
            continue
        end = float(s["start"]) + float(s["duration"])
        g = out[-1] if out else None
        if not rescue and P.get("continue") and g and g["idx"][-1] == i - 1 and end - g["a"] <= 13:
            g["idx"].append(i); g["b"] = end
            if P.get("idea"):
                g["idea"] += " Despues: " + str(P["idea"])
            continue
        out.append({"idx": [i], "a": float(s["start"]), "b": end, "subject": P.get("subject") or P.get("_subject"), "icon": P.get("icon"),
                    "idea": str(P.get("idea") or f"muestra en movimiento lo que explica la frase (se iba a ilustrar con: {P.get('_subject')})")})
    for n, g in enumerate(out):
        g["n"], g["T"] = n, max(1.5, g["b"] - g["a"])
        ws = [w for w in words if g["a"] - 0.05 <= float(w.get("start", -1)) < g["b"]]
        bits = []
        for k in range(0, len(ws), 4):
            bits.append(f"[{max(0.0, float(ws[k]['start']) - g['a']):.1f}s] " + " ".join(str(w["text"]) for w in ws[k:k + 4]))
        g["voz"] = " ".join(bits)
        near = [w for w in words if g["a"] - 9 <= float(w.get("start", -1)) < g["b"] + 5]
        g["ctx"] = " ".join(str(w["text"]) for w in near)[:420]
    return out


def key(g: dict) -> str:
    return hashlib.md5(re.sub(r"\W+", " ", g["idea"].lower()).encode()).hexdigest()[:10]


def main() -> int:
    rescue = "--rescue" in sys.argv
    jp = WORK / "job" / "job.json"
    job = load_json(jp, {})
    if job.get("style") != "2d" or not job.get("scenes"):
        return 0
    if rescue and os.environ.get("ILLUS_MAX") == "0":
        return 0   # prueba en seco: las ilustraciones faltan a proposito
    gs = groups(job, rescue)[:4 if rescue else 5]
    rp = WORK / "anims" / f"{job.get('id', 'x')}.json"
    rec = load_json(rp, None) or {"id": job.get("id"), "anims": {}}
    try:
        R = Q.engine() if gs else None
        if gs and R is not None and "V_lab" in R.T2D:
            import lab as L
            sb = load_json(WORK / "storyboard.json", {})
            allowed = D.widen(D.nums(" ".join(str(w.get("text", "")) for w in job.get("words") or []) + " " + json.dumps(sb, ensure_ascii=False)))
            for g in gs:   # preparadas de madrugada: se miden otra vez con la duracion real de la voz
                s = (rec.get("anims") or {}).get(key(g))
                if s:
                    bad, _ = review(L, s["receta"], g, allowed)
                    if not bad:
                        g["receta"], g["rondas"] = s["receta"], s.get("rondas")
                    log(STAGE, f"escena {g['idx'][0]}: animacion preparada " + (f"ya no pasa: {bad[0]}" if bad else "lista"))
            left = [g for g in gs if not g.get("receta")]
            for k in range(0, len(left), 3):   # hasta 3 por llamada
                solve(R, L, left[k:k + 3], allowed)
        elif gs:
            log(STAGE, "sin motor V_lab a la mano")
    except Exception as e:
        log(STAGE, f"error: {str(e)[:200]}")
    rep = []
    for g in gs:
        if g.get("receta"):
            off = 0.0
            for i in g["idx"]:
                s = job["scenes"][i]
                s["template"], s["overlay"] = "V_lab", []
                s["params"] = {**g["receta"], "_t0": round(off, 3), "_T": round(g["T"], 3), "_idea": g["idea"][:300]}
                off += float(s["duration"])
            rec["anims"][key(g)] = {"frase": re.sub(r"\[[\d.]+s\] ", "", g["voz"]), "idea": g["idea"][:400], "T": round(g["T"], 1), "rondas": g.get("rondas"), "receta": g["receta"]}
        rep.append({"escenas": g["idx"], "idea": g["idea"][:200], "ok": bool(g.get("receta")), "rondas": g.get("rondas"), "motivo": [] if g.get("receta") else (g.get("bad") or [])[:4],
                    **({} if g.get("receta") else {"last": g.get("last")})})
    if PREP:
        rec.update(tries=int(rec.get("tries", 0)) + (0 if DEAD else 1),   # una noche sin cuota no cuenta como intento
                    pedidas=len(gs), listas=sum(r["ok"] for r in rep), cuota=not DEAD)
    if gs or PREP:
        save_json(rp, rec)
    if not rescue:   # las que no salieron vuelven a ser ilustraciones
        for i, s in enumerate(job["scenes"]):
            if s.get("template") == "V_anim":
                P = s.get("params") or {}
                s["template"], s["params"] = "illustration", {"subject": P.get("subject") or "", "icon": P.get("icon") or "gears", "motion": "zoom"}
    job.setdefault("anim", []).extend(rep)
    save_json(jp, job)
    log(STAGE, f"{sum(r['ok'] for r in rep)} de {len(rep)} animaciones aprobadas, {CALLS[0]} llamadas, {time.time() - T0:.0f} s")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(STAGE, f"error: {e}")
        sys.exit(0)
