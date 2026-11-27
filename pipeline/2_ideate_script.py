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
from palettes import pick_palette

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
        mill, rest = int(a // 1e6), round((a % 1e6) / 1000)
        if rest == 1000:
            mill, rest = mill + 1, 0
        head = "un millón" if mill == 1 else f"{mill} millones"
        return f"{head} {rest} mil {word}" if rest else f"{head} de {word}"
    if a >= 10_000:
        return f"{round(a / 1000):,} mil {word}"
    return f"{a:,.0f} {word}"


def round_like_voice(v: float) -> float:
    """Redondeo identico al de la voz, para que pantalla y narracion digan la misma cifra."""
    return round(v / 1000) * 1000 if abs(v) >= 10_000 else round(v)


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


MONTHLY = load_json(ROOT / "pipeline" / "data" / "market_monthly.json", {})
MSERIES = MONTHLY.get("series", {})
LAST_MONTH = MONTHLY.get("last_month", f"{LAST_YEAR}-12")


def month_range(a: str, b: str) -> list[str]:
    y, m = int(a[:4]), int(a[5:7])
    out = []
    while f"{y}-{m:02d}" <= b:
        out.append(f"{y}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def month_returns(spec: dict, months: list[str]) -> tuple[list[float], str, bool]:
    key = spec.get("series")
    if key in MSERIES:
        r = MSERIES[key]["returns"]
        return [float(r.get(mm, 0.0)) for mm in months], spec.get("label") or MSERIES[key]["label"], True
    if key in SERIES:  # serie anual sin version mensual (oro): reparte el año en 12 meses iguales
        r = SERIES[key]["returns"]
        vals = [((1 + float(r.get(mm[:4], 0)) / 100) ** (1 / 12) - 1) * 100 for mm in months]
        return vals, spec.get("label") or SERIES[key]["label"], True
    rate = float(spec.get("annual_rate", 0))
    return [((1 + rate / 100) ** (1 / 12) - 1) * 100] * len(months), spec.get("label", f"{rate}% anual"), False


def contribution_month(c: dict) -> str | None:
    ev = CRASHES.get(str(c.get("event", "")))
    if ev and ev.get("peak_month"):
        return ev["peak_month"]  # compra justo en el mes del pico
    if c.get("month") and len(str(c["month"])) == 7:
        return str(c["month"])
    if c.get("year"):
        return f"{int(c['year'])}-{int(c.get('month_num', 1)):02d}"
    return None


def series_last_month(spec: dict) -> str:
    """Ultimo mes disponible para la serie (evita rellenar 2026 con 0% en series solo anuales como oro)."""
    key = spec.get("series")
    if key in MSERIES and MSERIES[key].get("returns"):
        return max(MSERIES[key]["returns"])
    if key in SERIES and SERIES[key].get("returns"):
        return f"{max(int(y) for y in SERIES[key]['returns'])}-12"
    return LAST_MONTH


def simulate_monthly(ds: dict, crash_color: str = CRASH) -> dict:
    """Simulacion mes a mes (aportes en el mes exacto). La grafica muestra el valor cada enero + el ultimo mes."""
    spec_a = ds.get("a", {"series": "sp500_tr"})
    spec_b = ds.get("b", {"series": "tbill_3m"})
    end_m = min(LAST_MONTH, series_last_month(spec_a), series_last_month(spec_b))
    end_y = int(end_m[:4])
    start = max(1985, min(int(ds.get("start_year", 1990)), min(LAST_YEAR, end_y) - 3))
    principal = float(ds.get("principal", 10000))
    contrib: dict[str, float] = {}
    first = None
    for c in ds.get("contributions", []):
        mm = contribution_month(c)
        if mm and "1985-01" <= mm <= end_m:
            contrib[mm] = contrib.get(mm, 0) + float(c.get("amount", principal))
            first = min(first or mm, mm)
    start_m = first or ds.get("start_month") or f"{start}-01"  # con aportes, la simulacion arranca en el primero
    start = int(start_m[:4])
    if not contrib:
        contrib[start_m] = principal
    months = month_range(start_m, end_m)
    ra, la, va = month_returns(spec_a, months)
    rb, lb, vb = month_returns(spec_b, months)
    a = b = inv = 0.0
    path_a, path_b = {}, {}
    for i, mm in enumerate(months):
        add = contrib.get(mm, 0)
        a += add; b += add; inv += add
        a *= 1 + ra[i] / 100; b *= 1 + rb[i] / 100
        path_a[mm], path_b[mm] = a, b
    # puntos de la grafica: inicio + cada fin de año + ultimo mes
    pts = [start_m] + [f"{y}-12" for y in range(start, end_y) if f"{y}-12" in path_a and f"{y}-12" != start_m]
    if pts[-1] != end_m:
        pts.append(end_m)
    first_contrib = min(contrib)
    labels = [str(start)] + [str(int(p[:4]) + 1) if p.endswith("-12") else p[:4] for p in pts[1:]]
    if len(pts) > 2 and labels[-1] == labels[-2]:  # el ultimo mes cae en el mismo año que el cierre anterior
        del pts[-2], labels[-2]
    sa = [round(path_a[p] if p != start_m else contrib.get(start_m, 0), 2) for p in pts]
    sb_ = [round(path_b[p] if p != start_m else contrib.get(start_m, 0), 2) for p in pts]
    a_key, b_key = spec_a.get("series"), spec_b.get("series")
    markers = []
    # Los event_markers son caidas pico-a-valle del S&P 500 y el renderer los dibuja sobre series[0] ("a").
    # Solo los adjuntamos cuando "a" es sp500_tr para no pintar caidas bursatiles sobre la curva del oro.
    if a_key == "sp500_tr":
        for key in ds.get("event_markers", []):
            ev = CRASHES.get(key if isinstance(key, str) else key.get("key", ""))
            if not ev:
                continue
            tm = ev.get("trough_month") or f"{ev.get('trough_year', ev['year'])}-12"
            if tm not in path_a or tm < first_contrib:
                continue
            idx = min(len(pts) - 1, max(1, next((i for i, p in enumerate(pts) if p >= tm), len(pts) - 1)))
            markers.append({"key": key, "year": ev["year"], "index": idx, "label": f"{ev['label']} {ev['drawdown_pct']:.0f}%",
                            "drawdown_pct": ev["drawdown_pct"], "value_a": round(path_a[tm], 2), "trough_month": tm, "color": crash_color})
        markers.sort(key=lambda m: m["index"])
    fa, fb = path_a[end_m], path_b[end_m]
    years = round(len(months) / 12, 1)
    annual_a = SERIES.get(a_key, SERIES.get("sp500_tr", {})).get("returns", {})
    last_full_year = min(LAST_YEAR, end_y if end_m.endswith("-12") else end_y - 1)
    worst_years = [annual_a.get(str(y), 0) for y in range(start, max(start, last_full_year) + 1)]
    m = {"final_a": round(fa, 2), "final_b": round(fb, 2), "invested": inv, "years": int(round(years)),
         "start_year": start, "end_year": end_y,
         "gain_a_pct": round((fa / inv - 1) * 100, 1), "gain_b_pct": round((fb / inv - 1) * 100, 1),
         "a_vs_b_pct": round((fa / fb - 1) * 100, 1),
         "b_vs_a_pct": round((fb / fa - 1) * 100, 1),
         "winner_vs_loser_pct": round((max(fa, fb) / min(fa, fb) - 1) * 100, 1) if min(fa, fb) > 0 else 0.0,
         "diff_abs": round(abs(fa - fb), 2),
         "multiple_a": round(fa / inv, 2), "multiple_b": round(fb / inv, 2),
         "worst_year_a_pct": min(worst_years) if worst_years else 0}
    if len(contrib) == 1:
        m["cagr_a_pct"] = round(((fa / inv) ** (1 / years) - 1) * 100, 2)
        m["cagr_b_pct"] = round(((fb / inv) ** (1 / years) - 1) * 100, 2)
    for k, mk in enumerate(markers, 1):
        m[f"m{k}_value"] = mk["value_a"]
        m[f"m{k}_drop_pct"] = mk["drawdown_pct"]
        m[f"m{k}_year"] = mk["year"]
    uses_gold = "gold" in (a_key, b_key)
    uses_sp = "sp500_tr" in (a_key, b_key)
    if not (va or vb):
        src = "supuesto del guion"
        chart_src = "Cifras ilustrativas"
    elif uses_gold and uses_sp:
        src = MARKET.get("source") or MONTHLY.get("source")
        chart_src = "Datos históricos (oro anual) · NYU Stern y Shiller (Yale)"
    elif uses_gold:
        src = MARKET.get("source") or MONTHLY.get("source")
        chart_src = "Datos históricos (oro anual) · NYU Stern-Damodaran"
    else:
        src = MONTHLY.get("source")
        chart_src = "Datos mensuales con dividendos · Shiller (Yale) y NYU Stern"
    return {"currency": ds.get("currency", "$"), "labels": labels, "start_year": start, "end_year": end_y,
            "end_month": end_m, "contributions": [{"month": k, "amount": v} for k, v in sorted(contrib.items())],
            "a": {"label": la, "values": sa, "verified": va, "series": a_key},
            "b": {"label": lb, "values": sb_, "verified": vb, "series": b_key},
            "event_markers": markers, "metrics": m, "verified": va and vb,
            "source": src, "chart_source": chart_src}


def compute_dataset(ds: dict, crash_color: str = CRASH) -> dict:
    kind = ds.get("kind", "compound_compare")
    out = {"id": ds.get("id", "d1"), "kind": kind}
    if kind == "compound_compare":
        out.update(simulate_monthly(ds, crash_color=crash_color))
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
        return f"{cur}{fmt_num(round_like_voice(v))}"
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
    return ("final_a, final_b (valor final A y B), invested (total aportado), diff_abs (diferencia positiva |A-B|), "
            "gain_a_pct, gain_b_pct, a_vs_b_pct (cuanto mas tiene A que B; solo usar si A > B), "
            "b_vs_a_pct (cuanto mas tiene B que A), winner_vs_loser_pct (ventaja porcentual positiva del ganador), "
            "multiple_a, multiple_b, years, start_year, end_year, worst_year_a_pct, "
            "cagr_a_pct/cagr_b_pct (solo si no hay aportes extra), m1_value/m1_drop_pct/m1_year ... (valor de A en el "
            "minimo del evento N, caida y año, en orden cronologico; solo disponibles si A es sp500_tr)")


def verified_facts_brief() -> str:
    """Resumen compacto de $10,000 invertidos en ventanas clave para que el LLM conozca al ganador real."""
    if not SERIES:
        return ""
    lines = []
    for y0, y1 in ((1985, LAST_YEAR), (2000, LAST_YEAR), (2011, LAST_YEAR), (2020, LAST_YEAR)):
        parts = []
        for k in ("sp500_tr", "gold", "tbill_3m"):
            r = SERIES.get(k, {}).get("returns", {})
            if all(str(y) in r for y in range(y0, y1 + 1)):
                val = 10000.0
                for y in range(y0, y1 + 1):
                    val *= 1 + float(r[str(y)]) / 100
                parts.append(f"{SERIES[k]['label']}=${round(val):,}")
        if parts:
            lines.append(f"  {y0}-{y1}: " + ", ".join(parts))
    return "\n".join(lines)


# ============================================================== prompt unico
def prompt_all(topic: dict, language: str, feedback: str = "") -> str:
    cat_series = {k: v["desc"] for k, v in SERIES.items()}
    cat_crash = {k: f"{v['label']} ({v['year']}, {v['drawdown_pct']}%)" for k, v in CRASHES.items()}
    facts = verified_facts_brief()
    return f"""Eres guionista de Reels/Shorts de finanzas en español latino ({language}).
Tema: "{topic['topic']}"
{('Pista: ' + topic['angle_hint']) if topic.get('angle_hint') else ''}

1) Diseña un CASO DE ESTUDIO concreto (protagonista arquetipo, fechas, regla del experimento).
2) Define el dataset. Series VERIFICADAS disponibles (rendimiento anual {min(int(y) for y in SERIES['sp500_tr']['returns'])}-{LAST_YEAR}):
{json.dumps(cat_series, ensure_ascii=False)}
Referencia real de $10,000 invertidos (para que NUNCA te equivoques de ganador):
{facts}
Eventos de caida verificados (usa sus claves SOLO si "a" es "sp500_tr"; si "a" es "gold" deja event_markers en [] y no uses m1_*): {json.dumps(cat_crash, ensure_ascii=False)}
Los datos son MENSUALES para sp500_tr y tbill_3m (hasta {LAST_MONTH}) y ANUALES para gold (hasta {LAST_YEAR}): cuando un dataset usa "gold", ambas series se comparan hasta cierre de {LAST_YEAR}. Una compra con {{"event": "clave"}} ocurre en el mes exacto del pico de ese evento;
con {{"year": Y, "month_num": M}} en ese mes. Los años que diga la narración deben ser los del dataset.
Si el tema no encaja con esas series, usa "annual_rate" (supuesto) o kind "values_compare".
IMPORTANTE: Tu historia y titulares SIEMPRE deben reflejar al ganador REAL según los datos anteriores (por ejemplo, entre 2000-{LAST_YEAR} y 2020-{LAST_YEAR} el oro ganó al S&P 500; entre 1985-{LAST_YEAR} el S&P 500 ganó al oro y el oro ganó al banco). Pon al ganador en "a" siempre que no necesites event_markers del S&P 500; si "b" gana, usa b_vs_a_pct o winner_vs_loser_pct (nunca a_vs_b_pct negativo).
3) Escribe el guion: 135-155 palabras en total, 12-15 micro-escenas de 2.5-4.5 s (8-14 palabras cada una).
Estructura: 0-3 s gancho con paradoja concreta; setup del personaje y la regla; escalada con 3-4 hitos (cada hito
= una escena full_chart line_chart con "focus_year"); revelacion final vs banco; leccion seca de una frase.
NUNCA escribas cifras de dinero ni porcentajes a mano: usa marcadores {{d1.CLAVE}} (claves: {metric_keys_help()}).
Para cifras en pantalla (overlay/headline) usa {{d1.CLAVE|screen}}. Los *_drop_pct son caidas: escribe "cayó un {{d1.m1_drop_pct}}", nunca "cayó a". Los años sueltos (2008) si puedes escribirlos.
Estilo: frases cortas, directo, tuteo latino, cero relleno. PROHIBIDO: {", ".join(BANNED)}.
Evita palabras en inglés (la voz es en español): "desplome" o "caída" en vez de "crash", "bolsa" en vez de "stock market";
si un nombre propio es inglés (S&P 500, Wall Street, Lehman), úsalo poco. Puntúa para que la voz respire: comas y puntos cortos.

Cada escena:
- "visual_mode": "ai_3d_scene" (emocion/narrativa) o "full_chart" (dato). Alterna; nunca 3 iguales seguidas; >=4 full_chart.
- ai_3d_scene: "image_prompt" en INGLES describiendo personaje, accion, entorno, emocion (sin texto en la imagen),
  "visual_tags": lista de 4-6 palabras clave en español minúsculas describiendo objetos/emoción/época de la escena (ej. ["oro", "boveda", "refugio", "riqueza"] o ["panico", "crisis", "desplome", "tormenta"]),
  "camera_motion" uno de {CAMERA}, "overlay_type" uno de {OVERLAYS} y "overlay_data" ({{"text": "..."}} o {{"metric": "d1.CLAVE", "label": "..."}}).
- full_chart: "type" uno de {CHART_TYPES}; line_chart con "focus_year" (año hasta donde se dibuja) ; stat con "metric": "d1.CLAVE" y "label".
- "sfx" uno de {SFX}; "headline": 2-4 palabras MAYUSCULAS; "narration": texto hablado.

Devuelve SOLO JSON:
{{"case_study": "...", "angle": "...",
 "datasets": [{{"id": "d1", "kind": "compound_compare", "principal": 10000, "currency": "$", "start_year": 1990, "end_year": {LAST_YEAR},
   "a": {{"series": "sp500_tr", "label": "S&P 500"}}, "b": {{"series": "tbill_3m", "label": "Banco"}},
   "contributions": [{{"event": "dotcom_2000", "amount": 10000}}, {{"year": 2010, "month_num": 6, "amount": 5000}}],
   "event_markers": ["gulf_war_1990", "dotcom_2000"]}}],
 "title": "titulo SEO max 70 caracteres", "caption": "caption con 1-2 emojis y pregunta final",
 "hashtags": ["#finanzas", "#inversion"],
 "scenes": [{{"visual_mode": "ai_3d_scene", "image_prompt": "...", "visual_tags": ["crisis", "panico", "tormenta", "inversionista"], "camera_motion": "zoom_in", "overlay_type": "year",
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
        d = {"value": round_like_voice(v), "prefix": cur, "suffix": "", "decimals": 0}
    d.update({"label": label, "metric": f"{ds['id']}.{key}"})
    return d


METRIC_ALIASES = {"principal": "invested", "initial": "invested", "aporte": "invested", "total_invested": "invested"}


def resolve_metric(ref: str, ds_by_id: dict, missing: list[str] | None = None) -> tuple[dict, str]:
    ds_id, _, key = str(ref or "").split("|")[0].partition(".")
    key = METRIC_ALIASES.get(key, key)
    ds = ds_by_id.get(ds_id) or next(iter(ds_by_id.values()))
    if key not in ds["metrics"]:
        if missing is not None and ref:
            missing.append(f"{{{ref}}}")
        key = "winner_vs_loser_pct" if "winner_vs_loser_pct" in ds["metrics"] else next(iter(ds["metrics"]))
    return ds, key


def chart_data(scene: dict, ds: dict, prev_focus: dict, palette: dict | None = None) -> dict:
    t = scene["type"]
    cur = ds.get("currency", "$")
    c_win = (palette or {}).get("win", WIN)
    c_lose = (palette or {}).get("lose", LOSE)
    c_neutral = (palette or {}).get("neutral", NEUTRAL)
    if ds["kind"] != "compound_compare":
        top = max(i["value"] for i in ds["items"])
        scene["type"] = "bar_chart" if t == "line_chart" else t
        return {"prefix": "", "suffix": f" {ds.get('unit', '')}".rstrip(),
                "bars": [{"label": i["label"], "value": i["value"], "color": c_win if i["value"] == top else c_neutral} for i in ds["items"]]}
    m = ds["metrics"]
    ca, cb = (c_win, c_lose) if m["final_a"] >= m["final_b"] else (c_lose, c_win)
    if t == "bar_chart":
        return {"prefix": cur, "suffix": "", "bars": [
            {"label": "Aportado", "value": round_like_voice(m["invested"]), "color": c_neutral},
            {"label": ds["b"]["label"], "value": round_like_voice(m["final_b"]), "color": cb},
            {"label": ds["a"]["label"], "value": round_like_voice(m["final_a"]), "color": ca}]}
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
            "source": ds.get("chart_source") or ("Datos mensuales con dividendos · Shiller (Yale) y NYU Stern" if ds.get("verified") else "Cifras ilustrativas")}


def normalize(raw: dict, datasets: list[dict], topic: dict, cfg: dict, palette: dict | None = None, topic_id: str = "") -> tuple[dict, list[str]]:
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
            raw_tags = s.get("visual_tags")
            if isinstance(raw_tags, list):
                sc["visual_tags"] = [str(t).strip().lower() for t in raw_tags if str(t).strip()][:8]
            elif isinstance(raw_tags, str) and raw_tags.strip():
                sc["visual_tags"] = [t.strip().lower() for t in re.split(r"[,;]+", raw_tags) if t.strip()][:8]
            sc["camera_motion"] = s.get("camera_motion") if s.get("camera_motion") in CAMERA else CAMERA[i % len(CAMERA)]
            ot = s.get("overlay_type") if s.get("overlay_type") in OVERLAYS else "none"
            od = s.get("overlay_data") or {}
            if ot == "stat" and od.get("metric"):
                ds, key = resolve_metric(od["metric"], ds_by_id, missing)
                od = stat_data(ds, key, fill(str(od.get("label", "")), ds_by_id, missing))
            elif ot in ("year", "text"):
                od = {"text": fill(str(od.get("text", "")), ds_by_id, missing)[:28]}
                if not od["text"]:
                    ot = "none"
            sc["overlay_type"], sc["overlay_data"], sc["data"] = ot, od if ot != "none" else {}, {}
        else:
            sc["type"] = s.get("type") if s.get("type") in CHART_TYPES else "line_chart"
            if sc["type"] == "stat":
                ds, key = resolve_metric(s.get("metric"), ds_by_id, missing)
                sc["data"] = stat_data(ds, key, fill(str(s.get("label", "")), ds_by_id, missing))
            else:
                sc["focus_year"] = s.get("focus_year")
                ds = ds_by_id.get(s.get("dataset")) or datasets[0]
                sc["data"] = chart_data(sc, ds, prev_focus, palette=palette)
        scenes.append(sc)
    sb = {"topic": topic["topic"], "topic_id": topic_id, "language": topic.get("language", "es"),
          "case_study": raw.get("case_study", ""), "angle": raw.get("angle", ""),
          "title": fill(str(raw.get("title") or topic["topic"]), ds_by_id, missing)[:100],
          "caption": fill(raw.get("caption", ""), ds_by_id, missing),
          "hashtags": [h if h.startswith("#") else f"#{h}" for h in raw.get("hashtags", [])][:10],
          "brand_handle": cfg.get("video", {}).get("brand_handle", ""),
          "palette": palette,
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
    allowed = set()
    for d in sb.get("datasets", []):
        m = d.get("metrics", {})
        allowed |= {m.get("start_year"), m.get("end_year")} | {int(c["month"][:4]) for c in d.get("contributions", []) if c.get("month")}
        for mk in d.get("event_markers", []):
            allowed |= {mk.get("year"), int(str(mk.get("trough_month", "0"))[:4] or 0)}
    for e in CRASHES.values():
        y0, y1 = e.get("year"), e.get("trough_year") or e.get("year")
        if y0 and y1:
            allowed |= set(range(int(y0), int(y1) + 1))
        for y in re.findall(r"\b(19[89]\d|20[0-2]\d)\b", str(e.get("label", ""))):
            allowed.add(int(y))
    said = {int(y) for s in sc for y in re.findall(r"\b(19[89]\d|20[0-2]\d)\b", s["narration"])}
    if sb.get("datasets") and sb["datasets"][0].get("kind") == "compound_compare" and said - allowed:
        problems.append(f"años en la narración que no están en los datos: {sorted(said - allowed)}")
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
          "contributions": [{"event": "gulf_war_1990", "amount": 10000}, {"event": "dotcom_2000", "amount": 10000},
                            {"event": "gfc_2008", "amount": 10000}, {"event": "covid_2020", "amount": 10000}],
          "event_markers": ["gulf_war_1990", "dotcom_2000", "gfc_2008", "covid_2020"]}
    P = "Stylized 3D clay character, a nervous middle-aged office worker in a grey suit, "
    scenes = [
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "clutching a briefcase of cash at the edge of a cliff at night, red storm clouds", "visual_tags": ["crisis", "panico", "tormenta", "abismo", "maletin"], "camera_motion": "zoom_in", "overlay_type": "text", "overlay_data": {"text": "EL PEOR TIMING"}, "sfx": "impact", "headline": "EL PEOR INVERSOR", "narration": "Este hombre invirtió justo antes de cada desplome. Y aun así le ganó al banco."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "signing papers at a desk under a single lamp, early nineties office", "visual_tags": ["1990s", "oficina", "lampara", "ahorro", "estrategia"], "camera_motion": "pan_right", "overlay_type": "year", "overlay_data": {"text": "1990"}, "sfx": "whoosh", "headline": "LA REGLA", "narration": "Su regla: diez mil dólares al S&P 500 y jamás vender."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 1990, "sfx": "impact", "headline": "GUERRA DEL GOLFO", "narration": "Julio de 1990: compra en el máximo. Llega la Guerra del Golfo y todo cae."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "staring at a glowing monitor, sweating, green light on his face, late nineties office", "visual_tags": ["2000", "puntocom", "burbuja", "monitor", "nervioso"], "camera_motion": "zoom_out", "overlay_type": "year", "overlay_data": {"text": "2000"}, "sfx": "riser", "headline": "OTRA VEZ", "narration": "Marzo de 2000: otros diez mil, en la cima de la burbuja puntocom."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2002, "sfx": "impact", "headline": "PUNTOCOM", "narration": "El índice cae casi a la mitad. Su cuenta baja a {d1.m2_value}."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "walking past a closed bank with boarded windows, falling autumn leaves, gloomy street", "visual_tags": ["2008", "crisis", "banco", "quiebra", "lluvia"], "camera_motion": "pan_left", "overlay_type": "year", "overlay_data": {"text": "2007"}, "sfx": "whoosh", "headline": "TERCERA COMPRA", "narration": "Octubre de 2007: compra otra vez, justo antes de la crisis financiera."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2009, "sfx": "impact", "headline": "CRISIS 2008", "narration": "Lehman quiebra y su cartera queda en {d1.m3_value}. No vende."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "wearing a face mask, alone in an empty city square, pigeons flying, eerie calm", "visual_tags": ["pandemia", "2020", "covid", "mascarilla", "vacio"], "camera_motion": "zoom_in", "overlay_type": "year", "overlay_data": {"text": "2020"}, "sfx": "whoosh", "headline": "PANDEMIA", "narration": "Febrero de 2020, cuarta compra. Llega la pandemia."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "focus_year": 2020, "sfx": "impact", "headline": "COVID", "narration": "La bolsa se desploma un tercio en un mes. Él no toca nada."},
        {"visual_mode": "full_chart", "type": "line_chart", "dataset": "d1", "sfx": "riser", "headline": "HOY", "narration": "Aportó {d1.invested} en total. Hoy tiene {d1.final_a}."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "standing in a sleepy bank lobby holding a tiny piggy bank, cold blue light, dusty counters", "visual_tags": ["banco", "alcancia", "ahorro", "lento", "aburrido"], "camera_motion": "pan_up", "overlay_type": "stat", "overlay_data": {"metric": "d1.final_b|screen", "label": "en el banco"}, "sfx": "pop", "headline": "Y EL BANCO", "narration": "Ese mismo dinero en el banco serían apenas {d1.final_b}."},
        {"visual_mode": "full_chart", "type": "bar_chart", "dataset": "d1", "sfx": "pop", "headline": "MISMO DINERO", "narration": "Mismas fechas, mismo dinero, otra decisión."},
        {"visual_mode": "full_chart", "type": "stat", "metric": "d1.a_vs_b_pct", "label": "más que el banco", "sfx": "ding", "headline": "LA DIFERENCIA", "narration": "Le ganó por {d1.a_vs_b_pct} comprando siempre en el pico."},
        {"visual_mode": "ai_3d_scene", "image_prompt": P + "now older with grey hair, holding a glowing green seedling growing from a stack of coins, warm rim light", "visual_tags": ["semilla", "interes_compuesto", "mayor", "exito", "monedas", "paciencia"], "camera_motion": "zoom_out", "overlay_type": "stat", "overlay_data": {"metric": "d1.multiple_a", "label": "su dinero"}, "sfx": "ding", "headline": "LA LECCIÓN", "narration": "El problema nunca fue cuándo entró. Fue cuánto tiempo se quedó."},
    ]
    return {"case_study": "Inversor que compra el S&P 500 en los picos de 1990, 2000, 2007 y 2020",
            "angle": "El peor timing de la historia y aun así le gana al banco", "datasets": [ds],
            "title": "El peor inversor del mundo le ganó al banco",
            "caption": "Compró justo antes de cada crash y aun así ganó 📈 ¿Tú habrías aguantado sin vender?",
            "hashtags": ["#finanzas", "#inversion", "#sp500", "#bolsa", "#dinero", "#ahorro"], "scenes": scenes}


# ============================================================== main
def build(raw: dict, topic: dict, cfg: dict) -> tuple[dict, list[str]]:
    topic_id = str(topic.get("queue_id") or topic.get("id") or hashlib.md5(topic["topic"].encode()).hexdigest()[:10])
    palette = pick_palette(topic_id, topic["topic"])
    datasets = [compute_dataset(d, crash_color=palette["crash"]) for d in raw.get("datasets", [])[:2]]
    if not datasets:
        raise ValueError("sin datasets")
    for s in raw.get("scenes", []):
        s_raw = str(s.get("narration", ""))
        s["_raw"] = s_raw
    sb, missing = normalize(raw, datasets, topic, cfg, palette=palette, topic_id=topic_id)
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
