"""Control de calidad CON OJOS de los Shorts con voz (estilo 2D): dibuja un cuadro real de cada toma con el motor
(faceless-render/engine2d), Gemini mira la hoja junto con lo que dice la voz en ese momento, y las tomas con fallas
(texto cortado o encimado, algo fuera del cuadro, pantalla vacia, visual que no corresponde a la frase) se cambian por
otra del catalogo, validada con las mismas reglas del director. Nunca rompe el pipeline.
Entrada/salida: work/job/job.json. Deja la hoja en work/qa2d_sheet.jpg."""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "qa2d"
D = importlib.import_module("2_9_direct_2d")

PROMPT = """Eres el editor de calidad MAS EXIGENTE de un canal de Shorts verticales animados (motion graphics 2D con voz).
Te adjunto una hoja con un cuadro REAL de cada toma, rotulado "ESCENA N" (los subtitulos se agregan despues arriba; la zona
de arriba vacia es normal). Esto dice la voz en cada toma:
{lines}

Revisa CADA toma mirando la imagen y marca "mal" si tiene cualquiera de estas fallas:
- texto cortado, encimado con otro texto o con un objeto, ilegible o demasiado largo;
- algo importante fuera del cuadro o cortado en el borde;
- pantalla casi vacia o sin nada que se mueva/entienda (un icono suelto sin relacion clara);
- el visual no tiene que ver con lo que dice la voz en ese momento;
- algo absurdo o feo (objetos flotando sin sentido, elementos amontonados).
Si esta bien, "ok". Se estricto pero concreto: el "motivo" cita lo que ves.

Para cada toma "mal" propon un REEMPLAZO del catalogo que ilustre literalmente la frase, con mas movimiento y textos de max
6 palabras y SIN tarjetas de texto (prefiere phone_chat, phone_call, map_route, map_pin, street_car, house_night, V_sim). Cifras SOLO las que dice la voz.
NO uses "illustration" en el reemplazo. Usa V_sim solo si la frase cuenta un movimiento fisico real (vehiculo, barco, avion,
persona que viaja); nunca para ideas abstractas. Ya se usan estas plantillas: {used}. Maximo 1 V_flow, 1 icon_card y 2 big_number
en todo el video: no los rebases.
CATALOGO: {catalog}

Devuelve SOLO JSON: {{"scenes": [{{"i": 0, "estado": "ok|mal", "motivo": "...",
"reemplazo": {{"template": "...", "params": {{...}}}} (solo si mal)}}, ...una por CADA escena...]}}"""


def engine():
    for d in [os.environ.get("RENDER_DIR", ""), ROOT / "render" / "engine2d", ROOT.parent / "faceless-render" / "engine2d"]:
        d = Path(d) if d else None
        if d and (d / "vertical.py").exists():
            sys.path.insert(0, str(d))
            spec = importlib.util.spec_from_file_location("render2d", d / "render2d.py")
            R = importlib.util.module_from_spec(spec); sys.modules["render2d"] = R; spec.loader.exec_module(R)
            import vertical
            vertical.register()
            return R
    return None


def sheet(R, job, frac=0.65) -> bytes:
    import skia
    R.JOB_DIR[0] = WORK / "job"
    sc = job["scenes"]
    per, tw_, th_ = 6, 200, 356
    rows = (len(sc) + per - 1) // per
    big = skia.Surface(per * (tw_ + 8), rows * (th_ + 44))
    surf = skia.Surface.MakeRaster(skia.ImageInfo.Make(R.W, R.H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType))
    with big as cb:
        cb.clear(skia.ColorBLACK)
        for i, s in enumerate(sc):
            T = float(s.get("duration", 3))
            name = s.get("template", "icon_card")
            fn, foci = R.T2D.get(name, R.T2D["icon_card"])
            P = s.get("params") or {}
            shots = [(0.0, T, (R.W / 2, R.H / 2, 1.0))] if name in R.NOCAM else R.shot_plan(T, foci(P), f"{job.get('id')}:{i}", i == 0)
            R.EV.clear(); R._PREV[0] = -1.0
            with surf as c:
                c.clear(R.C((20, 16, 14)))
                c.save()
                R.cam_apply(c, T * frac, shots)
                try:
                    fn(c, T * frac + 0.18, T, P)
                except Exception as e:
                    R.text(c, f"ERROR {str(e)[:30]}", R.W / 2, R.H / 2, 40, (255, 80, 80))
                c.restore()
            ox, oy = (i % per) * (tw_ + 8), (i // per) * (th_ + 44)
            R.text(cb, f"ESCENA {i}", ox + tw_ / 2, oy + 22, 26, (255, 220, 80), 255, "black")
            cb.drawImageRect(surf.makeImageSnapshot(), skia.Rect.MakeXYWH(ox, oy + 40, tw_, th_), skia.SamplingOptions(skia.FilterMode.kLinear))
    return bytes(big.makeImageSnapshot().encodeToData(skia.kJPEG, 82))


def main() -> int:
    jp = WORK / "job" / "job.json"
    job = load_json(jp, {})
    if job.get("style") != "2d" or not job.get("scenes"):
        return 0
    R = engine()
    if R is None:
        log(STAGE, "sin motor 2D a la mano: se omite el control con ojos")
        return 0
    words = job.get("words") or []
    lines, said = [], []
    for i, s in enumerate(job["scenes"]):
        a, b = float(s["start"]), float(s["start"]) + float(s["duration"])
        txt = " ".join(str(w["text"]) for w in words if a - 0.05 <= float(w.get("start", -1)) < b)
        said.append(txt)
        lines.append(f"ESCENA {i} ({s['template']}): «{txt}»")
    img = sheet(R, job)
    (WORK / "qa2d_sheet.jpg").write_bytes(img)
    sb = load_json(WORK / "storyboard.json", {})
    allowed = D.widen(D.nums(" ".join(said) + " " + json.dumps(sb, ensure_ascii=False)))
    cat = {k: v for k, v in D.CAT.get("templates", {}).items() if k not in ("illustration", "V_anim")}
    from google.genai import types
    try:
        r = parse_json_loose(gemini_generate([types.Part.from_bytes(data=img, mime_type="image/jpeg"),
                                              PROMPT.format(lines="\n".join(lines), used=json.dumps(__import__("collections").Counter(s["template"] for s in job["scenes"])), catalog=json.dumps({"templates": cat, "icons": D.CAT.get("icons", [])},
                                                                                                       ensure_ascii=False))], temperature=0.2))
    except Exception as e:
        log(STAGE, f"sin revision: {str(e)[:150]}")
        return 0
    bad, fixed, report = 0, 0, []
    rows = r if isinstance(r, list) else (r.get("scenes") or [])   # a veces Gemini manda la lista sola: el 22/12 eso tiro la revision
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            i = int(row.get("i"))
        except Exception:
            continue
        if not (0 <= i < len(job["scenes"])) or not str(row.get("estado", "")).startswith("mal"):
            continue
        sc = job["scenes"][i]
        if sc["template"] == "V_lab":
            continue   # ya la aprobo el juez de 2_93_animate viendo 5 cuadros y el movimiento medido
        if (sc.get("params") or {}).get("_illus") and os.environ.get("ILLUS_MAX") == "0":
            continue   # prueba en seco: es el lugar de una ilustracion que en produccion si se genera
        bad += 1
        log(STAGE, f"escena {i} ({sc['template']}) mal: {str(row.get('motivo', ''))[:140]}")
        report.append(f"{i} {sc['template']}: {str(row.get('motivo', ''))[:140]}")
        rep = row.get("reemplazo") or {}
        if sc["template"] == "question_card" or not isinstance(rep, dict) or rep.get("template") in (None, "illustration", "V_anim"):
            continue
        cnt = __import__("collections").Counter(s["template"] for s in job["scenes"])
        cap = {"V_flow": 1, "icon_card": 1, "big_number": 2, "V_icons": 1}
        if rep.get("template") in D.DATA_T and sc["template"] not in D.DATA_T and \
                sum(cnt[k] for k in D.DATA_T) >= max(1, len(job["scenes"]) // 5):
            log(STAGE, f"  reemplazo rechazado: ya hay demasiadas tarjetas de datos ({rep['template']})")
            continue
        if rep.get("template") in cap and cnt[rep["template"]] - (sc["template"] == rep["template"]) >= cap[rep["template"]]:
            log(STAGE, f"  reemplazo rechazado: ya hay {cnt[rep['template']]} {rep['template']}")
            continue
        good, errs = D.check({"scenes": [[rep]]}, 1, allowed)
        if good and good[0] and not any("cifras" in e or "invalida" in e or "largos" in e or "no existe" in e for e in errs):
            v = good[0][0]
            sc["template"], sc["params"], sc["overlay"] = v["template"], v.get("params") or {}, []
            fixed += 1
            log(STAGE, f"  -> reemplazada por {v['template']}")
            report[-1] += f" -> {v['template']}"
        else:
            log(STAGE, f"  reemplazo rechazado: {'; '.join(errs[:2])}")
    job["qa2d"] = {"bad": bad, "fixed": fixed, "notes": report[:20]}   # queda en la rama del job para revisarlo despues
    save_json(jp, job)
    log(STAGE, f"{len(job['scenes'])} tomas revisadas con ojos: {bad} con fallas, {fixed} reemplazadas")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(STAGE, f"error: {e}")
        sys.exit(0)
