"""Revisa work/shots/*.json contra su guion (work/scripts/<id>.json) y el catalogo del motor 3D.
Uso: python scripts/validate_shots.py [id ...]     (sin ids = todos). Sale con 1 si hay errores."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAT = json.loads((ROOT / "pipeline" / "data" / "render_catalog.json").read_text(encoding="utf-8"))
TPL, REG = CAT["templates"], set(CAT.get("regions", []))
PROPS = set(CAT["props"]) | set(CAT.get("groups", {})) | set(CAT.get("lib_keys", []))
OVER = set(CAT["overlays"])
COLORS = {"gold", "cyan", "red", "green", "white", "purple"}


def nums(txt):
    out = set()
    for m in re.findall(r"\d[\d,.]*", txt):
        out.add(re.sub(r"[,.]", "", m).lstrip("0") or "0")
    return out


def check(path: Path) -> list[str]:
    errs = []
    sid = path.stem
    sp = ROOT / "work" / "scripts" / f"{sid}.json"
    if not sp.exists():
        return [f"no existe el guion work/scripts/{sid}.json"]
    script = json.loads(sp.read_text(encoding="utf-8"))
    try:
        shots = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"JSON invalido: {e}"]
    scenes = shots.get("scenes", [])
    if len(scenes) != len(script["scenes"]):
        errs.append(f"{len(scenes)} escenas en shots vs {len(script['scenes'])} en el guion (deben ser iguales, 1 a 1)")
    allowed = nums(json.dumps(script.get("facts", []), ensure_ascii=False) + json.dumps(script["scenes"], ensure_ascii=False))
    for i, sh in enumerate(scenes):
        if not isinstance(sh, dict):
            continue
        t = sh.get("template")
        if t and t not in TPL:
            errs.append(f"escena {i}: plantilla '{t}' no existe")
        p = sh.get("params", {}) or {}
        for k in ("prop", "left", "right", "buried_prop", "point_prop", "animal", "group"):
            if k in p and p[k] not in PROPS and p[k] != "none":
                errs.append(f"escena {i}: objeto '{p[k]}' no existe (ver catalogo o agregar con add-asset)")
        for k in ("props", "items", "vehicles"):
            for x in p.get(k, []) or []:
                if x not in PROPS:
                    errs.append(f"escena {i}: objeto '{x}' no existe")
        if "region" in p and p["region"] not in REG:
            errs.append(f"escena {i}: region '{p['region']}' no existe")
        for v in p.get("values", []) or []:
            if (re.sub(r"[,.]", "", str(v)).rstrip("0").lstrip("0") or "0") not in {a.rstrip("0") or "0" for a in allowed}:
                errs.append(f"escena {i}: valor {v} de la grafica no esta en el guion/facts")
        ovs = sh.get("overlay", [])
        ovs = [o for o in (ovs if isinstance(ovs, list) else [ovs]) if isinstance(o, dict)]
        for o in ovs:
            if o.get("type", "none") not in OVER:
                errs.append(f"escena {i}: overlay '{o.get('type')}' no existe")
            if o.get("color") and o["color"] not in COLORS:
                errs.append(f"escena {i}: color '{o['color']}' no valido")
            bad = nums(" ".join(str(o.get(k, "")) for k in ("text", "label", "big", "small"))) - allowed
            if bad:
                errs.append(f"escena {i}: cifras {sorted(bad)} no estan en facts/narracion (prohibido inventar datos)")
    return errs


def main():
    ids = sys.argv[1:]
    files = [ROOT / "work" / "shots" / f"{i}.json" for i in ids] if ids else sorted((ROOT / "work" / "shots").glob("*.json"))
    total = 0
    for f in files:
        e = check(f)
        total += len(e)
        print(("OK  " if not e else "ERR ") + f.stem)
        for x in e:
            print("    -", x)
    print(f"{len(files)} archivos, {total} errores")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
