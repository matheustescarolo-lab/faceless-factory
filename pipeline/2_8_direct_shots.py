"""Director 3D: si el guion no trae work/shots/<id>.json, Gemini escribe tomas especificas para ESTE video.
Valida con scripts/validate_shots.py; reintenta con los errores; si algo sigue mal, esa escena queda automatica (null).
Nunca rompe el pipeline: ante cualquier fallo sale 0 y build_job usa la eleccion automatica."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from common import WORK, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "director"
CAT = load_json(Path(__file__).resolve().parent / "data" / "render_catalog.json", {})
EXAMPLES = ["rayo01", "nf05", "cr13"]

RULES = """Eres director de arte de Shorts verticales estilo Zack D. Films / @ingeniooculto: 3D low-poly, personajes con cara,
cada escena ilustra LITERALMENTE lo que dice la narracion en ese momento (si habla de miel en un frasco: un frasco de miel;
si habla de Egipto: piramides/desierto o el globo en Egipto; si habla de una persona haciendo algo: un personaje haciendolo).
Reglas:
1. Exactamente {n} escenas, mismo orden que el guion. Devuelve SOLO JSON: {{"id": "{id}", "scenes": [...]}}.
2. Cada escena: {{"template": ..., "params": {{...}}, "overlay": ...}}. Usa SOLO plantillas, params, objetos, grupos,
   modelos (lib_keys) y regiones del catalogo. Para objetos prefiere grupos (car, dog, pizza, tree...) o props del catalogo.
3. Variedad obligatoria: nunca la misma plantilla en dos escenas seguidas; ninguna plantilla mas de 2 veces en el video;
   nunca repitas la misma combinacion plantilla+params. Usa al menos 6 plantillas distintas si hay 10+ escenas.
4. Nada absurdo: animales de tierra/aire nunca bajo el agua ni peces fuera del agua; no metas objetos que la narracion no menciona.
5. Primera escena = gancho visual fuerte (accion, personaje sorprendido, algo cayendo, comparacion impactante).
6. Overlay: maximo 5 palabras, o [] si no aporta. "card" solo para la cifra clave y debe salir TEXTUAL de facts o narracion.
   Prohibido inventar numeros. Escenas con visual_mode full_chart -> null (la fabrica arma la grafica).
7. Colores validos: gold, cyan, red, green, white, purple.
8. PROTAGONISTA: los videos que funcionan cuentan la historia con UN personaje (muñeco con cara). Usa character_scene,
   interior u ocean_boat en al menos 1 de cada 3 escenas, siempre con el mismo color de camisa: "shirts": ["orange"]
   en character_scene y "shirt": "orange" en ocean_boat/lightning. Acciones con emocion: surprised, think, look_up,
   point_up, talk, wave, walk. Escoge el escenario que corresponde (office, bank, kitchen, lab, street, park, room).
9. IDEAS ABSTRACTAS (finanzas, psicologia, economia) -> metaforas concretas, NUNCA escenas al azar:
   - dinero que crece / interes compuesto: growth_chart kind coins, o falling_objects coin into land (monedas apilandose)
   - perder dinero / inflacion / crisis: growth_chart con valores del guion, arrow_down, piggybank, protagonista surprised
   - ahorrar / proteger: piggybank, safe, lock, shield en object_showcase; elegir/decidir: versus o balance
   - tiempo / esperar / largo plazo: hourglass o clock; riesgo / alerta: warning; idea / secreto: lightbulb o brain
   - empresas / bolsa / bancos: city_scene highlight bank, character_scene setting bank u office con computer
   - comercio / paises: globe_marker con la region correcta, vehicle_move boat/train/truck, traffic
   - comparar dos cosas: versus; comparar cifras del guion: compare_bars (valores TEXTUALES del guion)
10. Usa solo si la narracion lo dice literalmente: lightning (rayos/tormentas), cross_section (algo enterrado/hundido),
   nature_scene (naturaleza real), crowd (multitudes/millones de personas), space_scene/space_fleet (espacio),
   underwater (mar/peces), animal_scene (animales). Nunca uses timeline con una sola fecha.
11. Objetos: maximo 2 en "props" de character_scene; en table_spread 2-4 items que la narracion mencione."""


def catalog_text() -> str:
    tpl = {k: {"desc": v.get("desc"), "params": v.get("params")} for k, v in CAT.get("templates", {}).items()}
    return json.dumps({"templates": tpl, "props": sorted(CAT.get("props", [])), "groups": sorted(CAT.get("groups", {})),
                       "regions": CAT.get("regions", []), "overlays": CAT.get("overlays", []),
                       "aliases_es": CAT.get("aliases", {})}, ensure_ascii=False)


def script_text(s: dict) -> str:
    keep = ("headline", "narration", "visual_tags", "visual_mode", "type", "overlay_data")
    return json.dumps({"title": s.get("title"), "facts": s.get("facts", []),
                       "scenes": [{k: sc.get(k) for k in keep if sc.get(k) is not None} for sc in s["scenes"]]},
                      ensure_ascii=False)


def examples() -> str:
    out = []
    for e in EXAMPLES:
        p = WORK / "shots" / f"{e}.json"
        if p.exists():
            out.append(p.read_text(encoding="utf-8")[:2500])
    return "\n".join(out)


def main() -> int:
    topic = load_json(WORK / "topic.json", {})
    qid = topic.get("queue_id")
    sp, out = WORK / "scripts" / f"{qid}.json", WORK / "shots" / f"{qid}.json"
    if not qid or not sp.exists():
        return 0
    if out.exists():
        log(STAGE, f"{qid}: ya tiene shots, se usan")
        return 0
    try:
        import validate_shots
    except Exception as e:
        log(STAGE, f"sin validador: {e}")
        return 0
    script = load_json(sp, {})
    n = len(script.get("scenes", []))
    prompt = (RULES.format(n=n, id=qid) + "\n\nCATALOGO:\n" + catalog_text() + "\n\nEJEMPLOS DE BUENOS SHOTS:\n" + examples()
              + "\n\nGUION:\n" + script_text(script))
    out.parent.mkdir(parents=True, exist_ok=True)
    shots, errs = None, []
    for attempt in range(3):
        try:
            p = prompt if not errs else prompt + "\n\nTu respuesta anterior tuvo estos errores, corrigelos:\n- " + "\n- ".join(errs[:25])
            shots = parse_json_loose(gemini_generate(p, temperature=0.7))
            if isinstance(shots, list):
                shots = {"id": qid, "scenes": shots}
            shots["id"] = qid
            sc = [x if isinstance(x, dict) and x.get("template") else None for x in (shots.get("scenes") or [])[:n]]
            for x in sc:
                if x is not None and not x.get("overlay"):
                    x["overlay"] = []
            shots["scenes"] = sc + [None] * (n - len(sc))
            save_json(out, shots)
            errs = validate_shots.check(out)
            log(STAGE, f"intento {attempt + 1}: {len(errs)} errores")
            if not errs:
                break
        except Exception as e:
            log(STAGE, f"intento {attempt + 1} fallo: {str(e)[:150]}")
    if not shots:
        out.unlink(missing_ok=True)
        log(STAGE, "sin shots, se usa eleccion automatica")
        return 0
    # escenas que siguen con error -> automaticas
    bad = {int(e.split(":")[0].split()[1]) for e in errs if e.startswith("escena ")}
    if any(not e.startswith("escena ") for e in errs):
        out.unlink(missing_ok=True)
        log(STAGE, f"shots invalidos ({errs[:2]}), se usa eleccion automatica")
        return 0
    shots["scenes"] = [None if i in bad else s for i, s in enumerate(shots["scenes"])]
    save_json(out, shots)
    used = [s["template"] for s in shots["scenes"] if isinstance(s, dict) and s.get("template")]
    log(STAGE, f"{qid}: {len(used)}/{n} escenas dirigidas, {len(set(used))} plantillas distintas: {', '.join(used)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # nunca romper la ruta 3D
        log(STAGE, f"error: {e}")
        sys.exit(0)
