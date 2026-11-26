"""Etapa 2: idea + guion + storyboard (caso de estudio, 12-15 micro-escenas).

Ahorro de cuota: UNA sola llamada a Gemini devuelve dataset + guion + escenas.
Las cifras nunca las escribe el LLM: usa marcadores {d1.final_a} que Python rellena
con valores calculados sobre datos verificados (pipeline/data/market_annual.json).
Sin GEMINI_API_KEY (o si falla) se usa un storyboard de reserva completo.
Salida: work/storyboard.json
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from common import ROOT, WORK, env, gemini_generate, load_config, load_json, log, parse_json_loose, save_json

STAGE = "2_ideate"
MARKET = load_json(ROOT / "pipeline" / "data" / "market_annual.json", {})
SERIES = MARKET.get("series", {})
CRASHES = MARKET.get("crash_events", {})
LAST_YEAR = max((int(y) for s in SERIES.values() for y in s["returns"]), default=2025)

CHART_TYPES = ["line_chart", "bar_chart", "stat"]
CAMERA = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"]
OVERLAYS = ["none", "stat", "year", "text"]
SFX = ["whoosh", "pop", "ding", "impact", "riser", "none"]
WIN, LOSE, NEUTRAL, CRASH = "#2EE59D", "#FF5A6E", "#7AA2FF", "#FF5A6E"
STYLE = ("Stylized 3D animation frame rendered in Blender Cycles / Octane, expressive minimalist 3D character, "
         "smooth matte clay and glossy materials, dramatic dark studio lighting with amber and emerald rim light, "
         "shallow depth of field, cinematic vertical 9:16 framing, ultra clean. Strictly NO text, NO letters, "
         "NO numbers, NO logos, NO watermark, NO charts.")
BANNED = ["imagina", "descubre", "sabías que", "sabias que", "en el mundo de", "sin duda", "fascinante", "increíble",
          "increible", "sumérgete", "sumergete", "no te lo pierdas", "en resumen", "cabe destacar", "es crucial",
          "en conclusión", "en conclusion", "viaje", "desbloquea"]


# ============================================================== formato (es-MX)
def fmt_num(v: float, decimals: int = 0) -> str:
    return f"{v:,.{decimals}f}"  # 47,293.5 (estilo MX)


def say_money(v: float, cur: str = "$") -> str:
    """Numero pensado para TTS: '47 mil dólares', '1.2 millones de dólares'."""
    word = "dólares" if cur in ("$", "USD") else "pesos" if cur == "MXN" else "euros"
    a = abs(v)
    if a >= 1e6:
        return f"{a / 1e6:.1f}".rstrip("0").rstrip(".") + f" millones de {word}"
    if a >= 10_000:
        return f"{round(a / 1000):,} mil {word}"
    return f"{a:,.0f} {word}"


def say_pct(v: float) -> str:
    return f"{abs(v):.0f}%" if abs(v) >= 10 else f"{abs(v):.1f}%"


# ============================================================== calculo
def series_returns(spec: dict, start: int, end: int) -> tuple[list[float], str, bool]:
    """Devuelve (rendimientos anuales %, etiqueta, verificado)."""
    key = spec.get("series")
    if key in SERIES:
        r = SERIES[key]["returns"]
        return [float(r[str(y)]) for y in range(start, end + 1)], spec.get("label") or SERIES[key]["label"], True
    rate = float(spec.get("annual_rate", 0))
    return [rate] * (end - start + 1), spec.get("label", f"{rate}% anual"), False


def compute_dataset(ds: dict) -> dict:
    kind = ds.get("kind", "compound_compare")
    out = {"id": ds.get("id", "d1"), "kind": kind}
    if kind == "compound_compare":
        start = max(1985, min(int(ds.get("start_year", 1990)), LAST_YEAR - 3))
        end = max(start + 3, min(int(ds.get("end_year", LAST_YEAR)), LAST_YEAR))
        principal = float(ds.get("principal", 10000))
        contrib = {int(c["year"]): float(c["amount"]) for c in ds.get("contributions", []) if start <= int(c.get("year", 0)) <= end}
        contrib[start] = contrib.get(start, 0) + principal
        ra, la, va = series_returns(ds.get("a", {"series": "sp500_tr"}), start, end)
        rb, lb, vb = series_returns(ds.get("b", {"series": "tbill_3m"}), start, end)
        a, b, sa, sb_, inv = 0.0, 0.0, [], [], 0.0
        sa.append(contrib[start]); sb_.append(contrib[start])
        for i, y in enumerate(range(start, end + 1)):
            a += contrib.get(y, 0); b += contrib.get(y, 0); inv += contrib.get(y, 0)
            a *= 1 + ra[i] / 100; b *= 1 + rb[i] / 100
            sa.append(round(a, 2)); sb_.append(round(b, 2))
        labels = [str(start + k) for k in range(len(sa))]
        markers = []
        for key in ds.get("event_markers", []):
            ev = CRASHES.get(key if isinstance(key, str) else key.get("key", ""))
            if not ev:
                continue
            ty = int(ev.get("trough_year", ev["year"]))
            if not start <= ty <= end:
                continue
            idx = ty - start + 1
            markers.append({"key": key, "year": ev["year"], "index": idx, "label": f"{ev['label']} {ev['drawdown_pct']:.0f}%",
                            "drawdown_pct": ev["drawdown_pct"], "value_a": sa[idx], "color": CRASH})
        markers.sort(key=lambda m: m["index"])
        fa, fb = sa[-1], sb_[-1]
        years = end - start + 1
        m = {"final_a": fa, "final_b": fb, "invested": inv, "years": years, "start_year": start, "end_year": end,
             "gain_a_pct": round((fa / inv - 1) * 100, 1), "gain_b_pct": round((fb / inv - 1) * 100, 1),
             "a_vs_b_pct": round((fa / fb - 1) * 100, 1), "diff_abs": round(fa - fb, 2),
             "multiple_a": round(fa / inv, 2), "multiple_b": round(fb / inv, 2), "worst_year_a_pct": min(ra)}
        if len(contrib) == 1:
            m["cagr_a_pct"] = round(((fa / inv) ** (1 / years) - 1) * 100, 2)
            m["cagr_b_pct"] = round(((fb / inv) ** (1 / years) - 1) * 100, 2)
        for k, mk in enumerate(markers, 1):
            m[f"m{k}_value"] = mk["value_a"]
            m[f"m{k}_drop_pct"] = mk["drawdown_pct"]
            m[f"m{k}_year"] = mk["year"]
        out.update({"currency": ds.get("currency", "$"), "labels": labels, "start_year": start, "end_year": end,
                    "contributions": [{"year": y, "amount": v} for y, v in sorted(contrib.items())],
                    "a": {"label": la, "values": sa, "verified": va}, "b": {"label": lb, "values": sb_, "verified": vb},
                    "event_markers": markers, "metrics": m, "verified": va and vb,
                    "source": MARKET.get("source") if (va or vb) else "supuesto del guion"})
    elif kind == "values_compare":
        items = [{"label": str(i.get("label")), "value": float(i.get("value", 0))} for i in ds.get("items", [])][:5]
        if len(items) < 2:
            raise ValueError("values_compare necesita >=2 items")
        vals = sorted((i["value"] for i in items), reverse=True)
        out.update({"unit": ds.get("unit", ""), "items": items, "verified": False, "source": ds.get("source", "guion"),
                    "metrics": {"max": vals[0], "min": vals[-1],
                                "top_vs_last_pct": round((vals[0] / vals[-1] - 1) * 100, 1) if vals[-1] else 0}})
    else:
        raise ValueError(f"dataset desconocido: {kind}")
    return out


# ============================================================== marcadores {d1.metric}
PH = re.compile(r"\{(d\d)\.([a-z0-9_]+)(?:\|(\w+))?\}")


def render_placeholder(ds: dict, key: str, mode: str | None) -> str:
    v = ds["metrics"][key]
    cur = ds.get("currency", "$")
    if key.endswith("_year") or key in ("start_year", "end_year", "years"):
        return f"{int(v)}"
    if key.endswith("_pct"):
        return say_pct(v)
    if key.startswith("multiple"):
        return f"{v:.1f}".rstrip("0").rstrip(".") + " veces"
    if mode == "screen":
        return f"{cur}{fmt_num(v)}"
    return say_money(v, cur)


def fill(text: str, ds_by_id: dict, missing: list) -> str:
    def rep(mt):
        ds = ds_by_id.get(mt.group(1))
        if not ds or mt.group(2) not in ds["metrics"]:
            missing.append(mt.group(0))
            return mt.group(0)
        return render_placeholder(ds, mt.group(2), mt.group(3))
    return PH.sub(rep, text or "")


def metric_keys_help() -> str:
    return ("final_a, final_b (valor final A y B), invested (total aportado), diff_abs (A-B), gain_a_pct, gain_b_pct, "
            "a_vs_b_pct (cuanto mas tiene A que B), multiple_a, multiple_b, years, start_year, end_year, worst_year_a_pct, "
            "cagr_a_pct/cagr_b_pct (solo si no hay aportes extra), m1_value/m1_drop_pct/m1_year ... (valor de A en el "
            "minimo del evento N, caida y año, en orden cronologico)")


# ============================================================== prompt unico
def prompt_all(topic: dict, language: str, feedback: str = "") -> str:
    cat_series = {k: v["desc"] for k, v in SERIES.items()}
    cat_crash = {k: f"{v['label']} ({v['year']}, {v['drawdown_pct']}%)" for k, v in CRASHES.items()}
    return f"""Eres guionista de Reels/Shorts de finanzas en español latino ({language}).
Tema: "{topic['topic']}"
{('Pista: ' + topic['angle_hint']) if topic.get('angle_hint') else ''}

1) Diseña un CASO DE ESTUDIO concreto (protagonista arquetipo, fechas, regla del experimento).
2) Define el dataset. Series VERIFICADAS disponibles (rendimiento anual {min(int(y) for y in SERIES['sp500_tr']['returns'])}-{LAST_YEAR}):
{json.dumps(cat_series, ensure_ascii=False)}
Eventos de caida verificados (usa sus claves): {json.dumps(cat_crash, ensure_ascii=False)}
Si el tema no encaja con esas series, usa "annual_rate" (supuesto) o kind "values_compare".
3) Escribe el guion: 135-155 palabras en total, 12-15 micro-escenas de 2.5-4.5 s (8-14 palabras cada una).
Estructura: 0-3 s gancho con paradoja concreta; setup del personaje y la regla; escalada con 3-4 hitos (cada hito
= una escena full_chart line_chart con "focus_year"); revelacion final vs banco; leccion seca de una frase.
NUNCA escribas cifras de dinero ni porcentajes a mano: usa marcadores {{d1.CLAVE}} (claves: {metric_keys_help()}).
Para cifras en pantalla (overlay/headline) usa {{d1.CLAVE|screen}}. Los *_drop_pct son caidas: escribe "cayó un {{d1.m1_drop_pct}}", nunca "cayó a". Los años sueltos (2008) si puedes escribirlos.
Estilo: frases cortas, directo, tuteo latino, cero relleno. PROHIBIDO: {", ".join(BANNED)}.

Cada escena:
- "visual_mode": "ai_3d_scene" (emocion/narrativa) o "full_chart" (dato). Alterna; nunca 3 iguales seguidas; >=4 full_chart.
- ai_3d_scene: "image_prompt" en INGLES describiendo personaje, accion, entorno, emocion (sin texto en la imagen),
  "camera_motion" uno de {CAMERA}, "overlay_type" uno de {OVERLAYS} y "overlay_data" ({{"text": "..."}} o {{"metric": "d1.CLAVE", "label": "..."}}).
- full_chart: "type" uno de {CHART_TYPES}; line_chart con "focus_year" (año hasta donde se dibuja) ; stat con "metric": "d1.CLAVE" y "label".
- "sfx" uno de {SFX}; "headline": 2-4 palabras MAYUSCULAS; "narration": texto hablado.

Devuelve SOLO JSON:
{{"case_study": "...", "angle": "...",
 "datasets": [{{"id": "d1", "kind": "compound_compare", "principal": 10000, "currency": "$", "start_year": 1990, "end_year": {LAST_YEAR},
   "a": {{"series": "sp500_tr", "label": "S&P 500"}}, "b": {{"series": "tbill_3m", "label": "Banco"}},
   "contributions": [{{"year": 2000, "amount": 10000}}], "event_markers": ["gulf_war_1990", "dotcom_2000"]}}],
 "title": "titulo SEO max 70 caracteres", "caption": "caption con 1-2 emojis y pregunta final",
 "hashtags": ["#finanzas", "#inversion"],
 "scenes": [{{"visual_mode": "ai_3d_scene", "image_prompt": "...", "camera_motion": "zoom_in", "overlay_type": "year",
   "overlay_data": {{"text": "1990"}}, "sfx": "impact", "headline": "EL PEOR INVERSOR", "narration": "..."}},
  {{"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2002, "sfx": "whoosh",
   "headline": "PUNTOCOM", "narration": "... {{d1.m2_value}} ..."}}]}}
{feedback}"""


# ============================================================== storyboard
def stat_data(ds: dict, key: str, label: str) -> dict:
    v = float(ds["metrics"][key])
    cur = ds.get("currency", "$")
    if key.endswith("_pct"):
        d = {"value": v, "prefix": "+" if v > 0 else "", "suffix": "%", "decimals": 0 if abs(v) >= 10 else 1}
    elif key.startswith("multiple"):
        d = {"value": v, "prefix": "x", "suffix": "", "decimals": 1}
    elif key.endswith("year") or key == "years":
        d = {"value": v, "prefix": "", "suffix": " años" if key == "years" else "", "decimals": 0, "raw": True}
    else:
        d = {"value": v, "prefix": cur, "suffix": "", "decimals": 0}
    d.update({"label": label, "metric": f"{ds['id']}.{key}"})
    return d


def resolve_metric(ref: str, ds_by_id: dict) -> tuple[dict, str]:
    ds_id, _, key = str(ref or "").split("|")[0].partition(".")
    ds = ds_by_id.get(ds_id) or next(iter(ds_by_id.values()))
    if key not in ds["metrics"]:
        key = "a_vs_b_pct" if "a_vs_b_pct" in ds["metrics"] else next(iter(ds["metrics"]))
    return ds, key


def chart_data(scene: dict, ds: dict, prev_focus: dict) -> dict:
    t = scene["type"]
    cur = ds.get("currency", "$")
    if ds["kind"] != "compound_compare":
        top = max(i["value"] for i in ds["items"])
        scene["type"] = "bar_chart" if t == "line_chart" else t
        return {"prefix": "", "suffix": f" {ds.get('unit', '')}".rstrip(),
                "bars": [{"label": i["label"], "value": i["value"], "color": WIN if i["value"] == top else NEUTRAL} for i in ds["items"]]}
    m = ds["metrics"]
    ca, cb = (WIN, LOSE) if m["final_a"] >= m["final_b"] else (LOSE, WIN)
    if t == "bar_chart":
        return {"prefix": cur, "suffix": "", "bars": [
            {"label": "Aportado", "value": m["invested"], "color": NEUTRAL},
            {"label": ds["b"]["label"], "value": m["final_b"], "color": cb},
            {"label": ds["a"]["label"], "value": m["final_a"], "color": ca}]}
    n = len(ds["labels"]) - 1
    fy = scene.get("focus_year")
    focus = n if not fy else max(1, min(n, int(fy) - ds["start_year"] + 1))
    start = prev_focus.get(ds["id"], 0)
    if start >= focus:
        start = 0
    prev_focus[ds["id"]] = focus
    return {"labels": ds["labels"], "prefix": cur, "suffix": "",
            "series": [{"name": ds["a"]["label"], "values": ds["a"]["values"], "color": ca},
                       {"name": ds["b"]["label"], "values": ds["b"]["values"], "color": cb}],
            "event_markers": ds["event_markers"], "reveal_from": start, "focus_index": focus,
            "source": "Rend. anual con dividendos · Fuente: NYU Stern (Damodaran)" if ds.get("verified") else "Cifras ilustrativas"}


def normalize(raw: dict, datasets: list[dict], topic: dict, cfg: dict) -> tuple[dict, list[str]]:
    ds_by_id = {d["id"]: d for d in datasets}
    missing: list[str] = []
    scenes, prev_focus = [], {}
    for i, s in enumerate(raw.get("scenes", [])[:15]):
        vm = s.get("visual_mode") if s.get("visual_mode") in ("ai_3d_scene", "full_chart") else "ai_3d_scene"
        narration = fill(str(s.get("narration", "")).strip(), ds_by_id, missing)
        if not narration:
            continue
        sc = {"id": f"s{len(scenes) + 1}", "visual_mode": vm,
              "headline": fill(str(s.get("headline", "")), ds_by_id, missing).upper()[:48],
              "narration": narration,
              "sfx": s.get("sfx") if s.get("sfx") in SFX else ("whoosh" if vm == "full_chart" else "none")}
        if vm == "ai_3d_scene":
            sc["type"] = "scene3d"
            sc["image_prompt"] = str(s.get("image_prompt") or s.get("ai_prompt") or sc["headline"]).strip()
            sc["camera_motion"] = s.get("camera_motion") if s.get("camera_motion") in CAMERA else CAMERA[i % len(CAMERA)]
            ot = s.get("overlay_type") if s.get("overlay_type") in OVERLAYS else "none"
            od = s.get("overlay_data") or {}
            if ot == "stat" and od.get("metric"):
                ds, key = resolve_metric(od["metric"], ds_by_id)
                od = stat_data(ds, key, fill(str(od.get("label", "")), ds_by_id, missing))
            elif ot in ("year", "text"):
                od = {"text": fill(str(od.get("text", "")), ds_by_id, missing)[:28]}
                if not od["text"]:
                    ot = "none"
            sc["overlay_type"], sc["overlay_data"], sc["data"] = ot, od if ot != "none" else {}, {}
        else:
            sc["type"] = s.get("type") if s.get("type") in CHART_TYPES else "line_chart"
            if sc["type"] == "stat":
                ds, key = resolve_metric(s.get("metric"), ds_by_id)
                sc["data"] = stat_data(ds, key, fill(str(s.get("label", "")), ds_by_id, missing))
            else:
                sc["focus_year"] = s.get("focus_year")
                ds = ds_by_id.get(s.get("dataset")) or datasets[0]
                sc["data"] = chart_data(sc, ds, prev_focus)
        scenes.append(sc)
    sb = {"topic": topic["topic"], "language": topic.get("language", "es"),
          "case_study": raw.get("case_study", ""), "angle": raw.get("angle", ""),
          "title": fill(str(raw.get("title") or topic["topic"]), ds_by_id, missing)[:100],
          "caption": fill(raw.get("caption", ""), ds_by_id, missing),
          "hashtags": [h if h.startswith("#") else f"#{h}" for h in raw.get("hashtags", [])][:10],
          "brand_handle": cfg.get("video", {}).get("brand_handle", ""),
          "datasets": datasets, "scenes": scenes}
    return sb, missing


def validate(sb: dict, missing: list[str]) -> list[str]:
    problems = []
    sc = sb["scenes"]
    words = sum(len(s["narration"].split()) for s in sc)
    if not 128 <= words <= 162:
        problems.append(f"{words} palabras (objetivo 135-155)")
    if not 12 <= len(sc) <= 15:
        problems.append(f"{len(sc)} escenas (objetivo 12-15)")
    if sum(s["visual_mode"] == "full_chart" for s in sc) < 4:
        problems.append("menos de 4 escenas full_chart")
    for a, b, c in zip(sc, sc[1:], sc[2:]):
        if a["visual_mode"] == b["visual_mode"] == c["visual_mode"]:
            problems.append(f"3 escenas {a['visual_mode']} seguidas ({a['id']})")
            break
    if missing:
        problems.append(f"marcadores desconocidos: {sorted(set(missing))}")
    text = " ".join(s["narration"].lower() for s in sc)
    hits = [b for b in BANNED if re.search(rf"\b{re.escape(b)}\b", text)]
    if hits:
        problems.append(f"frases prohibidas: {hits}")
    if re.search(r"\d[\d,.]*\s*(%|d[oó]lares|mil)", re.sub(PH, "", " ".join(s.get("_raw", "") for s in sc))):
        problems.append("cifras escritas a mano")
    return problems


# ============================================================== reserva (sin API)
def fallback_raw() -> dict:
    ds = {"id": "d1", "kind": "compound_compare", "principal": 10000, "currency": "$", "start_year": 1990,
          "end_year": LAST_YEAR, "a": {"series": "sp500_tr", "label": "S&P 500"}, "b": {"series": "tbill_3m", "label": "Banco"},
          "contributions": [{"year": 2000, "amount": 10000}, {"year": 2007, "amount": 10000}, {"year": 2020, "amount": 10000}],
          "event_markers": ["gulf_war_1990", "dotcom_2000", "gfc_2008", "covid_2020"]}
    P = "Stylized 3D clay character, a nervous middle-aged office worker in a grey suit, "
    scenes = [
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "clutching a briefcase of cash at the edge of a cliff at night, red storm clouds", "camera_motion": "zoom_in", "overlay_type": "text", "overlay_data": {"text": "EL PEOR TIMING"}, "sfx": "impact", "headline": "EL PEOR INVERSOR", "narration": "Este hombre invirtió justo antes de cada crash. Y aun así le ganó al banco."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "signing papers at a desk under a single lamp, early nineties office", "camera_motion": "pan_right", "overlay_type": "year", "overlay_data": {"text": "1990"}, "sfx": "whoosh", "headline": "LA REGLA", "narration": "Su regla: diez mil dólares al S&P 500 y jamás vender."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 1990, "sfx": "impact", "headline": "GUERRA DEL GOLFO", "narration": "Compra en 1990. Semanas después, la Guerra del Golfo tumba el mercado."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "staring at a glowing monitor, sweating, green light on his face, late nineties office", "camera_motion": "zoom_out", "overlay_type": "year", "overlay_data": {"text": "2000"}, "sfx": "riser", "headline": "OTRA VEZ", "narration": "En 2000 mete otros diez mil, en plena burbuja puntocom."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2002, "sfx": "impact", "headline": "PUNTOCOM", "narration": "El índice cae casi a la mitad. Su cuenta baja a {d1.m2_value}."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "walking past a closed bank with boarded windows, falling autumn leaves, gloomy street", "camera_motion": "pan_left", "overlay_type": "year", "overlay_data": {"text": "2007"}, "sfx": "whoosh", "headline": "TERCERA COMPRA", "narration": "En 2007 compra otra vez, justo antes de la crisis financiera."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2008, "sfx": "impact", "headline": "CRISIS 2008", "narration": "Lehman quiebra y su cartera queda en {d1.m3_value}. No vende."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "wearing a face mask, alone in an empty city square, pigeons flying, eerie calm", "camera_motion": "zoom_in", "overlay_type": "year", "overlay_data": {"text": "2020"}, "sfx": "whoosh", "headline": "PANDEMIA", "narration": "Enero de 2020, cuarta compra. Llega la pandemia."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2020, "sfx": "impact", "headline": "COVID", "narration": "El mercado se desploma un tercio en un mes. Él no toca nada."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "sfx": "riser", "headline": "HOY", "narration": "Aportó {d1.invested} en total. Hoy tiene {d1.final_a}."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "standing in a sleepy bank lobby holding a tiny piggy bank, cold blue light, dusty counters", "camera_motion": "pan_up", "overlay_type": "stat", "overlay_data": {"metric": "d1.final_b|screen", "label": "en el banco"}, "sfx": "pop", "headline": "Y EL BANCO", "narration": "Ese mismo dinero en el banco serían apenas {d1.final_b}."},
        {"visual_mode": "full_chart", "type": "bar_chart", "dataset": "d1", "sfx": "pop", "headline": "MISMO DINERO", "narration": "Mismas fechas, mismo dinero, otra decisión."},
        {"visual_mode": "full_chart", "type": "stat", "metric": "d1.a_vs_b_pct", "label": "más que el banco", "sfx": "ding", "headline": "LA DIFERENCIA", "narration": "Le ganó por {d1.a_vs_b_pct} comprando siempre en el pico."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "now older with grey hair, holding a glowing green seedling growing from a stack of coins, warm rim light", "camera_motion": "zoom_out", "overlay_type": "stat", "overlay_data": {"metric": "d1.multiple_a", "label": "su dinero"}, "sfx": "ding", "headline": "LA LECCIÓN", "narration": "El problema nunca fue cuándo entró. Fue cuánto tiempo se quedó."},
    ]
    return {"case_study": "Inversor que compra el S&P 500 en los picos de 1990, 2000, 2007 y 2020",
            "angle": "El peor timing de la historia y aun así le gana al banco", "datasets": [ds],
            "title": "El peor inversor del mundo le ganó al banco",
            "caption": "Compró justo antes de cada crash y aun así ganó 📈 ¿Tú habrías aguantado sin vender?",
            "hashtags": ["#finanzas", "#inversion", "#sp500", "#bolsa", "#dinero", "#ahorro"], "scenes": scenes}


# ============================================================== main
def build(raw: dict, topic: dict, cfg: dict) -> tuple[dict, list[str]]:
    datasets = [compute_dataset(d) for d in raw.get("datasets", [])[:2]]
    if not datasets:
        raise ValueError("sin datasets")
    for s in raw.get("scenes", []):
        s_raw = str(s.get("narration", ""))
        s["_raw"] = s_raw
    sb, missing = normalize(raw, datasets, topic, cfg)
    for s, r in zip(sb["scenes"], raw.get("scenes", [])):
        s["_raw"] = r.get("_raw", "")
    problems = validate(sb, missing)
    for s in sb["scenes"]:
        s.pop("_raw", None)
    return sb, problems


def main() -> int:
    cfg = load_config()
    topic = load_json(WORK / "topic.json")
    if not topic:
        log(STAGE, "ERROR: falta work/topic.json")
        return 1
    language = topic.get("language", cfg.get("language", "es"))
    cache_dir = WORK / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / f"script_{hashlib.md5(topic['topic'].encode()).hexdigest()[:10]}.json"

    sb, best = None, None
    if cache.exists() and env("FORCE_SCRIPT", "0") != "1":
        log(STAGE, f"usando guion en cache ({cache.name})")
        sb, problems = build(load_json(cache), topic, cfg)
    elif env("GEMINI_API_KEY") or env("GOOGLE_API_KEY"):
        feedback = ""
        for attempt in range(int(env("SCRIPT_ATTEMPTS", "2"))):  # 1 llamada normal, 2 como maximo
            try:
                raw = parse_json_loose(gemini_generate(prompt_all(topic, language, feedback), temperature=0.85))
                cand, problems = build(raw, topic, cfg)
                log(STAGE, f"intento {attempt + 1}: {len(cand['scenes'])} escenas; problemas: {problems or 'ninguno'}")
                if best is None or len(problems) < best[1]:
                    best = (cand, len(problems), raw)
                if not problems:
                    break
                feedback = "CORRIGE el JSON anterior: " + "; ".join(problems)
            except Exception as e:
                log(STAGE, f"Gemini fallo: {str(e)[:200]}")
        if best and best[1] <= 2:
            sb = best[0]
            save_json(cache, best[2])
    else:
        log(STAGE, "sin GEMINI_API_KEY: storyboard de reserva")

    if sb is None:
        sb, problems = build(fallback_raw(), topic, cfg)
        log(STAGE, f"reserva: problemas {problems or 'ninguno'}")
        sb["fallback"] = True
    words = sum(len(s["narration"].split()) for s in sb["scenes"])
    save_json(WORK / "storyboard.json", sb)
    log(STAGE, f"OK -> work/storyboard.json ({len(sb['scenes'])} escenas, {words} palabras)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
