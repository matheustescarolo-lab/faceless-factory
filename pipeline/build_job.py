"""Arma work/job/job.json (+ voice.wav) para el motor 3D publico (faceless-render).

Entrada: work/storyboard.json, work/props.json, work/subs.json, work/voice.wav
         work/shots/<queue_id>.json (opcional, escrito por agy) -> plantilla/params/overlay por escena.
Si no hay shots (o una escena viene vacia) se elige plantilla automaticamente por visual_tags/headline.
Las cifras de los overlays SOLO salen de facts/narracion/datos del guion; un overlay con un numero que no
aparezca ahi se descarta.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, WORK, load_json, log, save_json  # noqa: E402

STAGE = "build_job"
CATALOG = load_json(ROOT / "pipeline" / "data" / "render_catalog.json", {}) or {}
TEMPLATES = set(CATALOG.get("templates", {}))
PROPS = set(CATALOG.get("props", [])) | set(CATALOG.get("groups", {})) | set(CATALOG.get("lib_keys", []))


def strip(t: str) -> str:
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()


def fmt(v: float, decimals: int = 0) -> str:
    s = f"{v:,.{decimals}f}"
    return s


def money(data: dict, v: float) -> str:
    dec = int(data.get("decimals", 0) or 0)
    return f"{data.get('prefix', '')}{fmt(v, dec)}{data.get('suffix', '')}".strip()


# ---------------- elegir plantilla por palabras clave ----------------
# (palabras, plantilla, params). Se revisan en orden; gana la primera que coincida con tags/headline.
ANIMALS = {"perro": "dog", "perros": "dog", "gato": "cat", "gatos": "cat", "caballo": "horse", "caballos": "horse", "vaca": "cow", "vacas": "cow",
           "cerdo": "pig", "oveja": "sheep", "gallina": "chicken", "ciervo": "deer", "zorro": "fox", "lobo": "wolf", "lobos": "wolf", "oso": "bear",
           "elefante": "elephant", "elefantes": "elephant", "jirafa": "giraffe", "leon": "lion", "pinguino": "penguin", "pinguinos": "penguin",
           "dinosaurio": "dinosaur", "dinosaurios": "dinosaur", "mono": "monkey", "conejo": "rabbit", "rana": "frog", "serpiente": "snake",
           "abeja": "bee", "abejas": "bee", "hormiga": "spider", "pato": "duck"}
SEA = {"tiburon": "shark", "tiburones": "shark", "ballena": "whale", "ballenas": "whale", "delfin": "dolphin", "pulpo": "octopus",
       "pez": "fish", "peces": "fish", "arrecife": "fish", "coral": "fish"}
RULES: list[tuple[tuple[str, ...], str, dict]] = [
    (tuple(SEA), "underwater", {"animal": "auto_sea", "count": 5}),
    (tuple(ANIMALS), "animal_scene", {"animal": "auto_animal", "count": 3, "action": "walk"}),
    (("granja", "campo", "agricultura", "cosecha"), "animal_scene", {"animal": "cow", "count": 3, "terrain": "farm", "action": "eat"}),
    (("trafico", "calle", "transito", "uber", "transporte"), "traffic", {"vehicles": ["car", "taxi", "bus", "car", "truck"]}),
    (("nave_espacial", "naves", "alienigena", "ovni", "marte"), "space_fleet", {"prop": "spaceship", "count": 3}),
    (("comida", "restaurante", "cocina", "dieta", "nutricion", "hamburguesa", "pizza", "fruta"), "table_spread",
     {"items": ["apple", "bread", "cheese", "coffee"], "setting": "kitchen"}),
    (("hogar", "casa_por_dentro", "familia", "sala", "renta", "departamento"), "interior", {"kind": "living", "people": 2, "action": "talk"}),
    (("oficina", "empleo", "jefe", "empresa", "salario", "productividad"), "interior", {"kind": "office", "people": 1, "action": "talk"}),
    (("estacion_espacial", "iss", "astronauta"), "space_scene", {"prop": "iss", "astronaut": "true"}),
    (("satelite", "orbita", "gps"), "space_scene", {"prop": "satellite"}),
    (("cohete", "apolo", "lanzamiento"), "vehicle_move", {"prop": "rocket", "ground": "space"}),
    (("luna",), "space_scene", {"prop": "moon"}),
    (("espacio", "astronomia", "universo", "estrellas", "galaxia"), "space_scene", {"prop": "planet", "earth_below": "true"}),
    (("pacifico", "soledad", "barco", "naufrago", "marinero"), "ocean_boat", {"action": "look_up"}),
    (("submarino", "abismo", "profundidad", "fondo_marino"), "cross_section", {"layers": ["water", "water", "rock"], "buried_prop": "rock"}),
    (("iceberg", "hielo", "glaciar"), "nature_scene", {"kind": "snow"}),
    (("isla", "roca"), "nature_scene", {"kind": "island"}),
    (("oceano", "mar", "agua", "lago"), "map_disc", {"terrain": "ocean", "points": 3, "point_prop": "island"}),
    (("mapa", "geografia", "mundo", "globo", "global", "planeta", "tierra", "europa", "roma", "egipto", "imperio", "panama"),
     "globe_marker", {"region": "auto"}),
    (("volcan", "geologia", "terremoto"), "nature_scene", {"kind": "volcano"}),
    (("montana", "cima", "everest"), "nature_scene", {"kind": "mountain"}),
    (("miel", "frasco"), "object_showcase", {"prop": "kenney-food/honey"}),
    (("naturaleza", "bosque", "arbol", "semilla", "evolucion"), "nature_scene", {"kind": "forest", "animal": "bird", "count": 3}),
    (("perro", "gato", "animal", "mascota"), "nature_scene", {"kind": "forest", "animal": "dog", "count": 2}),
    (("pulpo", "pez", "peces"), "underwater", {"animal": "fish", "count": 5}),
    (("avion", "aviacion", "vuelo", "aeropuerto", "ala", "caja_negra", "aerodinamica"), "vehicle_move", {"prop": "jet", "ground": "sky"}),
    (("f1", "carreras"), "vehicle_move", {"prop": "f1car", "ground": "road"}),
    (("motos", "moto", "manillar"), "object_showcase", {"prop": "motorcycle", "ground": "pedestal"}),
    (("autos", "coche", "auto", "motor", "rueda", "ruedas", "freno", "combustible"), "vehicle_move", {"prop": "car", "ground": "road"}),
    (("tren", "logistica"), "vehicle_move", {"prop": "train", "ground": "road"}),
    (("ciudad", "bolsa", "mercado", "wall_street", "economia"), "city_scene", {"time": "night", "highlight": "bank"}),
    (("banco",), "city_scene", {"time": "day", "highlight": "bank"}),
    (("laboratorio", "ciencia", "quimica", "biologia", "experimento", "molecula", "celula", "microscopio", "microbioma"),
     "character_scene", {"setting": "lab", "people": 2, "action": "talk"}),
    (("atomo", "fisica", "energia_nuclear"), "abstract_concept", {"prop": "atom"}),
    (("cerebro", "mente", "pensamiento", "memoria", "psicologia", "sesgo", "ego", "atencion", "enfoque"), "abstract_concept", {"prop": "brain"}),
    (("corazon", "salud", "sangre", "cuerpo"), "abstract_concept", {"prop": "heart"}),
    (("ojo", "optica", "vision"), "abstract_concept", {"prop": "eye"}),
    (("sueno", "noche", "ritmo_circadiano", "descanso"), "character_scene", {"setting": "room", "people": 1, "action": "sit"}),
    (("cafe", "supermercado", "carrito", "consumo", "comida"), "character_scene", {"setting": "kitchen", "people": 1, "action": "talk"}),
    (("libros", "sabiduria", "imprenta", "papel", "alejandria", "escuela", "estudio"), "object_showcase", {"prop": "book", "count": 3}),
    (("chip", "procesador", "tecnologia", "codigo", "algoritmo", "red_neuronal", "servidor", "internet", "cables", "fibra"),
     "object_showcase", {"prop": "chip", "glow": "true"}),
    (("celular", "teclado", "telefono", "app"), "object_showcase", {"prop": "phone"}),
    (("rayo", "electricidad", "energia", "chispa", "senal"), "abstract_concept", {"prop": "lightning"}),
    (("idea", "solucion", "luz", "claridad"), "abstract_concept", {"prop": "lightbulb"}),
    (("sol", "calor", "verano"), "abstract_concept", {"prop": "sun"}),
    (("engranajes", "ingenieria", "mecanica", "industria", "maquina"), "abstract_concept", {"prop": "gear"}),
    (("ajedrez", "estrategia", "competencia"), "object_showcase", {"prop": "chess"}),
    (("azar", "probabilidad", "suerte", "apuesta"), "object_showcase", {"prop": "dice"}),
    (("brujula", "rumbo", "direccion", "exploracion"), "object_showcase", {"prop": "compass"}),
    (("balanza", "equilibrio", "comparativa", "eleccion", "decision"), "object_showcase", {"prop": "balance"}),
    (("reloj_de_arena", "paciencia", "espera"), "object_showcase", {"prop": "hourglass"}),
    (("reloj", "tiempo", "calendario", "historia", "futuro", "antiguo"), "abstract_concept", {"prop": "clock"}),
    (("escudo", "proteccion", "seguridad", "defensa"), "object_showcase", {"prop": "shield"}),
    (("candado", "llave", "boveda", "caja_fuerte"), "object_showcase", {"prop": "safe"}),
    (("alcancia", "ahorro"), "object_showcase", {"prop": "piggybank"}),
    (("oro", "lingotes", "metal", "diamante", "cristal"), "object_showcase", {"prop": "gold_bar", "glow": "true"}),
    (("dividendos", "interes_compuesto", "bola_de_nieve", "exponencial", "crecimiento", "inversion"), "object_showcase", {"prop": "coins", "count": 3}),
    (("subida", "recuperacion", "progreso", "exito", "ganador", "valor"), "abstract_concept", {"prop": "arrow_up", "color": "green"}),
    (("caida", "desplome", "crisis", "crash", "volatilidad"), "falling_objects", {"prop": "coin", "count": 7, "into": "land"}),
    (("tormenta", "guerra", "panico", "miedo", "estres"), "crowd", {"count": 8, "action": "surprised"}),
    (("riesgo", "alerta", "error", "trampa", "peligro", "mito"), "abstract_concept", {"prop": "warning"}),
    (("dinero", "moneda", "precio", "comercio", "ventas", "negocios", "marketing", "marca", "trabajo", "equipo"),
     "character_scene", {"setting": "office", "people": 2, "action": "talk"}),
    (("sorpresa", "paradoja", "duda", "verdad", "curiosidades"), "character_scene", {"setting": "street", "people": 1, "action": "surprised"}),
]
REGION_WORDS = {"pacifico": "pacific_south", "atlantico": "atlantic", "europa": "europe", "roma": "europe", "egipto": "middle_east",
                "asia": "asia", "china": "asia", "japon": "asia", "india": "india", "africa": "africa", "mexico": "mexico",
                "estados_unidos": "north_america", "eeuu": "north_america", "panama": "north_america", "america": "north_america",
                "brasil": "south_america", "sudamerica": "south_america", "antartida": "antarctica", "artico": "arctic",
                "australia": "australia", "oriente": "middle_east"}
FALLBACKS = [("abstract_concept", {"prop": "question"}), ("character_scene", {"setting": "street", "people": 2, "action": "talk"}),
             ("object_showcase", {"prop": "lightbulb"})]
SCRIPT_REGION = ["atlantic"]  # region por defecto del guion (se calcula en main con todas sus etiquetas)
FINANCE = {"crisis_historicas", "oro_vs_mercado", "interes_compuesto", "bonos_vs_acciones", "timing_mercado", "ahorro_periodico",
           "errores_inversionistas", "dividendos_reinvertidos", "tasas_e_inflacion_2022", "comparativas_decadas", "finanzas"}


def spread_words(words: list[dict], scenes: list[dict]) -> list[dict]:
    """el alineador a veces amontona palabras en el mismo instante: las reparte por largo dentro del hueco real de la escena."""
    for sc in scenes:
        a = float(sc["start"]); b = a + float(sc["duration"])
        ids = [i for i, w in enumerate(words) if a - 0.05 <= float(w["start"]) < b - 0.05]; k = 0
        while k < len(ids):
            m = k
            while m + 1 < len(ids) and words[ids[m + 1]]["start"] - words[ids[m]]["start"] < 0.06:
                m += 1
            if m - k >= 2:
                t0 = words[ids[k - 1]]["end"] if k else a + 0.12
                t1 = words[ids[m + 1]]["start"] if m + 1 < len(ids) else max(words[ids[m]]["end"], t0 + 0.3 * (m - k + 1))
                if t1 - t0 < 0.08 * (m - k + 1) and m + 1 < len(ids):
                    m = min(len(ids) - 1, m + 2); t1 = words[ids[m + 1]]["start"] if m + 1 < len(ids) else words[ids[m]]["end"]
                ln = [len(words[ids[q]]["text"]) + 2 for q in range(k, m + 1)]; t = t0
                for q, x in zip(range(k, m + 1), ln):
                    d = (t1 - t0) * x / sum(ln); words[ids[q]]["start"], words[ids[q]]["end"] = round(t, 3), round(t + d, 3); t += d
            k = m + 1
    return words


def words_of(sc: dict) -> list[str]:
    toks = [strip(t).replace(" ", "_") for t in sc.get("visual_tags", []) or []]
    toks += re.findall(r"[a-z_]+", strip(sc.get("headline", "")).replace(" ", " "))
    toks += re.findall(r"[a-z_]+", strip(sc.get("narration", "")))
    return toks


ALIASES = CATALOG.get("aliases", {})


def tag_props(sc: dict) -> list[tuple[str, dict]]:
    out = []
    for t in [strip(t).replace(" ", "_") for t in sc.get("visual_tags", []) or []] + words_of(sc):
        p = ALIASES.get(t) or (t if t in PROPS else None)
        if p and ("object_showcase", {"prop": p}) not in out:
            out.append(("object_showcase", {"prop": p}))
    return out


def auto_pick(sc: dict, idx: int, prev: str | None, category: str, used: set | None = None) -> tuple[str, dict]:
    toks = words_of(sc)
    tagset = set(toks)
    cands = []
    # primero visual_tags (mas fiables), luego headline/narracion
    for pool in ([strip(t).replace(" ", "_") for t in sc.get("visual_tags", []) or []], toks):
        for words, tpl, params in RULES:
            if any(w in pool for w in words):
                cands.append((tpl, dict(params)))
        if cands:
            break
    if category in FINANCE and not cands:
        cands.append(("object_showcase", {"prop": "coins", "count": 3}))
    cands += tag_props(sc)
    cands += FALLBACKS[idx % len(FALLBACKS):] + FALLBACKS[: idx % len(FALLBACKS)]
    used = used or set()

    def fill(t, p):
        p = dict(p)
        if p.get("animal") == "auto_sea":
            p["animal"] = next((v for w, v in SEA.items() if w in tagset), "fish")
        if p.get("animal") == "auto_animal":
            p["animal"] = next((v for w, v in ANIMALS.items() if w in tagset), "dog")
        if p.get("region") == "auto":
            p["region"] = next((r for w, r in REGION_WORDS.items() if w in tagset), SCRIPT_REGION[0])
        return t, p
    cands = [fill(t, p) for t, p in cands]
    sig = lambda t, p: t + json.dumps(p, sort_keys=True)
    tpl, params = next(((t, p) for t, p in cands if t != prev and sig(t, p) not in used),
                       next(((t, p) for t, p in cands if t != prev), cands[0]))
    if tpl == "character_scene":
        params.setdefault("action", "talk")
    return tpl, params


def chart_scene(sc: dict) -> tuple[str, dict, list[dict]] | None:
    t, data = sc.get("type"), sc.get("data") or {}
    head = sc.get("headline", "")
    if t == "stat" and "value" in data:
        big = money(data, float(data["value"]))
        tpl, params = auto_pick(sc, 0, None, "")
        if tpl not in ("object_showcase", "abstract_concept") or params.get("prop") in ("question", "lightbulb"):
            unit = f"{data.get('prefix', '')} {data.get('suffix', '')} {data.get('label', '')}".lower()
            pr = ("globe" if "km" in unit or "millas" in unit else "coins" if "$" in unit or "dolar" in unit else
                  "arrow_up" if "%" in unit else "hourglass" if "año" in unit or "hora" in unit or "dia" in unit else "lightbulb")
            tpl, params = "abstract_concept", {"prop": pr}
        return tpl, params, [{"type": "card", "label": head, "big": big, "small": str(data.get("label", "")), "color": "gold", "at": 0.4}]
    if t == "bar_chart" and data.get("bars"):
        bars = data["bars"][:5]
        vals = [float(b["value"]) for b in bars]
        top = max(vals)
        cols = ["gold" if v == top else ("white" if i == 0 and len(bars) > 2 else "cyan") for i, v in enumerate(vals)]
        params = {"values": vals, "colors": cols, "labels": [str(b.get("label", ""))[:14] for b in bars],
                  "texts": [money(data, v) for v in vals]}
        return "compare_bars", params, [{"type": "pill", "text": head, "color": "gold", "at": 0.2}]
    if t == "line_chart" and data.get("series"):
        fi = int(data.get("focus_index") or len(data.get("labels", [])) - 1)
        labels = data.get("labels", [])
        cmap = ["gold", "cyan"]
        series = [{"values": [float(v) for v in s["values"][: fi + 1]], "color": cmap[k % 2]} for k, s in enumerate(data["series"][:2])]
        params = {"series": series, "kind": "line", "labels": [str(labels[0]), str(labels[min(fi, len(labels) - 1)])] if labels else []}
        ov = [{"type": "pill", "text": head, "color": "gold", "at": 0.2}]
        for k, s in enumerate(data["series"][:2]):
            v = float(s["values"][min(fi, len(s["values"]) - 1)])
            ov.append({"type": "label", "text": f"{s.get('name', '')}: {money(data, v)}", "x": 90, "y": 1180 + 100 * k,
                       "color": cmap[k % 2], "at": 1.2 + 0.3 * k})
        return "growth_chart", params, ov
    return None


# ---------------- validacion de cifras ----------------
def allowed_numbers(sb: dict, scenes: list[dict]) -> set[str]:
    txt = json.dumps(sb.get("facts", []), ensure_ascii=False) + " " + " ".join(s.get("narration", "") for s in scenes)
    txt += " " + json.dumps([s.get("data", {}) for s in scenes], ensure_ascii=False)
    nums = set()
    for m in re.findall(r"\d[\d,.]*", txt):
        n = re.sub(r"[,.]", "", m).lstrip("0") or "0"
        nums.add(n)
        try:  # valores de datos con decimales: tambien su version redondeada
            nums.add(str(int(round(float(m.replace(",", ""))))))
        except ValueError:
            pass
    return nums


def overlay_ok(ov, allowed: set[str]) -> bool:
    items = ov if isinstance(ov, list) else [ov]
    for o in items:
        if not isinstance(o, dict):
            return False
        txt = " ".join(str(o.get(k, "")) for k in ("text", "label", "big", "small"))
        for m in re.findall(r"\d[\d,.]*", txt):
            n = re.sub(r"[,.]", "", m).lstrip("0") or "0"
            if n not in allowed:
                return False
    return True


CAT2D = load_json(Path(__file__).resolve().parent / "data" / "render2d_catalog.json", {})
STYLE = os.environ.get("RENDER_STYLE", "2d").lower()
ICON_TAGS = {"dinero": "money-bill-wave", "ahorro": "piggy-bank", "banco": "building-columns", "inversion": "chart-line",
             "bolsa": "chart-line", "casa": "house", "coche": "car", "auto": "car", "telefono": "mobile-screen",
             "celular": "mobile-screen", "tiempo": "hourglass-half", "reloj": "clock", "riesgo": "triangle-exclamation",
             "idea": "lightbulb", "empresa": "building", "trabajo": "briefcase", "escuela": "school", "salud": "heart",
             "comida": "utensils", "viaje": "plane", "mundo": "earth-americas", "familia": "people-roof", "persona": "user",
             "deuda": "credit-card", "impuestos": "file-invoice-dollar", "oro": "coins", "monedas": "coins", "precio": "receipt"}


def build2d(scenes: list, sb: dict, subs: dict, qid: str, allowed: set, fps: int) -> list:
    """Cada escena del guion -> 1 o 2 visuales 2D partidos en el tiempo segun las palabras narradas."""
    shots = (load_json(WORK / "shots" / f"{qid}.2d.json", {}) or {}).get("scenes", [])
    words = subs.get("words", [])
    out, used = [], 0
    s3 = load_json(WORK / "shots3d" / f"{qid}.json", {}) or {}
    if s3.get("scenes"):   # Short modelado en Blender (faceless-render/engine3d/videos/<id>.py): una escena 3D por frase
        for i, sc in enumerate(scenes):
            v = s3.get("cta") if sc.get("cta") else (s3["scenes"][i] if i < len(s3["scenes"]) else None)
            v = v or s3["scenes"][-1]
            out.append({"template": "V_3d", "params": {"mod": s3.get("mod", qid), **v}, "start": float(sc["start"]), "duration": float(sc["duration"]),
                        "overlay": [{"type": "pill", "text": "COMENTA TU RESPUESTA", "color": "gold", "at": 2.0}] if sc.get("cta") else [],
                        "frames": max(12, int(round(float(sc["duration"]) * fps)) + 1), "sfx": sc.get("sfx")})
        log(STAGE, f"3D: {len(out)} escenas modeladas")
        return out
    for i, sc in enumerate(scenes):
        st, du = float(sc["start"]), float(sc["duration"])
        items = [v for v in (shots[i] if i < len(shots) else []) if isinstance(v, dict) and v.get("template") in CAT2D.get("templates", {})
                 and not re.search(r"\{d\d+\.", json.dumps(v, ensure_ascii=False))]
        if sc.get("cta"):   # pregunta final para comentarios
            items = [{"template": "question_card", "params": {"question": sb.get("cta_question") or sc.get("headline", "")}}]
        if items:
            used += 1
        else:
            tags = [strip(t).replace(" ", "_") for t in sc.get("visual_tags", []) or []] + words_of(sc)
            ic = next((ICON_TAGS[t] for t in tags if t in ICON_TAGS), "lightbulb")
            items = [{"template": "icon_card", "params": {"icons": [ic]}, "pill": sc.get("headline", "")}]
        ws = [w for w in words if st - 0.05 <= float(w.get("start", -1)) < st + du]
        cuts = [st]
        for k in range(1, len(items)):
            j = round(len(ws) * k / len(items))
            t = float(ws[j]["start"]) if 0 < j < len(ws) else st + du * k / len(items)
            cuts.append(min(st + du - 0.6, max(cuts[-1] + 0.6, t)))
        cuts.append(st + du)
        for k, v in enumerate(items):
            a, b = cuts[k], cuts[k + 1]
            pill = str(v.get("pill") or "").strip()
            own = ("label", "title", "note", "final", "person_label", "end_label", "sub", "tag", "minutes", "stamp", "headline", "name", "quote")
            if any((v.get("params") or {}).get(x) for x in own):
                pill = ""   # la plantilla ya trae su etiqueta: una sola por toma
            ov = [{"type": "pill", "text": pill, "color": "gold", "at": 0.25}] if pill and overlay_ok([{"type": "pill", "text": pill}], allowed) else []
            out.append({"template": v["template"], "params": v.get("params") or {}, "overlay": ov, "start": a, "duration": b - a,
                        "frames": max(12, int(round((b - a) * fps)) + 1), "sfx": sc.get("sfx") if k == 0 else None})
    log(STAGE, f"2D: {len(out)} visuales para {len(scenes)} escenas (director en {used})")
    return out


def main() -> int:
    sb = load_json(WORK / "storyboard.json", {})
    props = load_json(WORK / "props.json", {})
    subs = load_json(WORK / "subs.json", {})
    topic = load_json(WORK / "topic.json", {})
    qid = topic.get("queue_id") or sb.get("topic_id") or "x"
    scenes = props.get("scenes", [])
    sbs = sb.get("scenes", [])
    if len(sbs) == len(scenes):  # props.json no trae visual_tags; se toman del storyboard
        scenes = [{**{k: v for k, v in a.items() if k in ("visual_tags", "image_prompt", "sfx", "cta")}, **b} for a, b in zip(sbs, scenes)]
    if not scenes:
        log(STAGE, "ERROR: props.json sin escenas")
        return 1
    alltags = {strip(t).replace(" ", "_") for sc in scenes for t in sc.get("visual_tags", []) or []}
    alltags |= set(re.findall(r"[a-z_]+", strip(sb.get("topic", "") + " " + sb.get("title", ""))))
    SCRIPT_REGION[0] = next((r for w, r in REGION_WORDS.items() if w in alltags), "atlantic")
    shots = load_json(WORK / "shots" / f"{qid}.json", {}) or {}
    shot_list = shots.get("scenes", [])
    allowed = allowed_numbers(sb, scenes)
    fps = 24
    out, prev, used_shots, used = [], None, 0, set()
    for i, sc in enumerate(scenes if STYLE != "2d" else []):
        shot = shot_list[i] if i < len(shot_list) and isinstance(shot_list[i], dict) else {}
        tpl, params, overlay = None, {}, None
        if shot.get("template") in TEMPLATES or (shot.get("template") and not TEMPLATES):
            tpl, params = shot["template"], shot.get("params", {}) or {}
            used_shots += 1
        if "overlay" in shot:
            if overlay_ok(shot["overlay"], allowed):
                overlay = shot["overlay"]
            else:
                log(STAGE, f"escena {i}: overlay con cifra no verificada, se descarta: {shot['overlay']}")
        if sc.get("visual_mode") == "full_chart":
            ch = chart_scene(sc)
            if ch:
                if not tpl:
                    tpl, params = ch[0], ch[1]
                if overlay is None:
                    overlay = ch[2]
        if not tpl:
            tpl, params = auto_pick(sc, i, prev, sb.get("category", ""), used)
        if overlay is None:
            od = sc.get("overlay_data") or {}
            text = od.get("text") if sc.get("overlay_type") == "text" else None
            text = text or sc.get("headline", "")
            overlay = [{"type": "pill", "text": text, "color": "cyan" if i % 2 else "gold", "at": 0.3}] if text else []
        frames = max(12, int(round(float(sc["duration"]) * fps)) + 1)
        out.append({"template": tpl, "params": params, "overlay": overlay, "start": float(sc["start"]),
                    "duration": float(sc["duration"]), "frames": frames, "sfx": sc.get("sfx")})
        prev = tpl
        used.add(tpl + json.dumps(params, sort_keys=True))
    if STYLE == "2d":
        out = build2d(scenes, sb, subs, qid, allowed, fps)
    job = {"id": qid, "title": sb.get("title", ""), "fps": fps, "style": STYLE, "cta_question": sb.get("cta_question"), "scenes": out, "words": spread_words(subs.get("words", props.get("words", [])), out),
           "end": "like", "samples": 10, **({"loop": True} if sb.get("format") == "corto" else {})}
    jd = WORK / "job"
    if jd.exists():
        shutil.rmtree(jd)
    jd.mkdir(parents=True)
    save_json(jd / "job.json", job)
    voice = next((p for p in (WORK / "voice.wav", WORK / "voice.mp3") if p.exists()), None)
    if not voice:
        log(STAGE, "ERROR: falta work/voice.wav")
        return 1
    if voice.suffix == ".wav":
        shutil.copy(voice, jd / "voice.wav")
    else:
        import subprocess
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), str(jd / "voice.wav")], check=True)
    log(STAGE, f"OK -> work/job/job.json ({len(out)} escenas, {sum(s['frames'] for s in out)} cuadros, shots de agy: {used_shots})")
    for s in out:
        log(STAGE, f"   {s['template']:18s} {json.dumps(s['params'], ensure_ascii=False)[:90]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
