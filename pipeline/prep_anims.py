"""Prepara de madrugada (cuando Gemini renueva su cuota, 08:00 UTC) las animaciones de los SIGUIENTES temas de la cola.

Para cada tema: guion -> director -> voz -> job -> 2_93_animate (ANIM_PREP=1). Deja work/shots/<id>.2d.json y work/anims/<id>.json, que
la produccion usa tal cual. No publica, no renderiza y no toca la cola. Uso: python pipeline/prep_anims.py [cuantos] [id ...]"""
from __future__ import annotations

import copy
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, WORK, load_json, log, save_json  # noqa: E402
from run_batch import load_queue, pick_next_pending  # noqa: E402

STAGE = "prep"
AHEAD, TRIES = 6, 3     # cuantos temas adelante mira; intentos (noches) por tema


def upcoming(n: int) -> list[dict]:
    """los siguientes n temas en el orden en que los tomara la produccion."""
    q, res = copy.deepcopy(load_queue()), []
    while len(res) < n:
        t = pick_next_pending(q)
        if not t:
            break
        res.append(copy.deepcopy(t))
        t["status"] = "done"
        q["topics"].remove(t); q["topics"].append(t)
    return res


def ready(qid: str) -> bool:
    r = load_json(WORK / "anims" / f"{qid}.json", None)
    if not r:
        return False
    return r.get("tries", 0) >= TRIES or ("pedidas" in r and r.get("listas", 0) >= r["pedidas"])


def prep(t: dict) -> None:
    qid = t["id"]
    log(STAGE, f"\u25b6 {t['topic']} ({qid})")
    save_json(WORK / "topic.json", {"topic": t["topic"], "angle_hint": t.get("angle_hint", ""), "source": "queue", "queue_id": qid,
                                    "category": t.get("category", ""), "script_type": t.get("script_type", ""), "language": "es",
                                    "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    for f in ("storyboard.json", "props.json", "subs.json"):
        (WORK / f).unlink(missing_ok=True)
    tries = load_json(WORK / "anims" / f"{qid}.json", {}).get("tries", 0)
    lite = os.environ.get("ANIM_LITE") or ("respaldo" if tries >= TRIES - 1 else "0")   # ultima noche: mejor el ligero que nada
    for stage in ("2_ideate_script.py", "2_9_direct_2d.py", "3_tts_subs.py", "build_job.py", "2_93_animate.py"):
        subprocess.run([sys.executable, f"pipeline/{stage}"], cwd=ROOT, check=True, env={**os.environ, "ANIM_PREP": "1", "ANIM_LITE": lite})


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 2
    ids = sys.argv[2:]
    ts = [t for t in load_queue()["topics"] if t["id"] in ids] if ids else upcoming(AHEAD)
    ts = [t for t in ts if (WORK / "scripts" / f"{t['id']}.json").exists() and not t.get("no3d") and (ids or not ready(t["id"]))][:n]
    log(STAGE, "por preparar: " + (", ".join(t["id"] for t in ts) or "nada, todo listo"))
    for t in ts:
        try:
            prep(t)
        except Exception as e:
            log(STAGE, f"{t['id']}: {str(e)[:200]}")
        r = load_json(WORK / "anims" / f"{t['id']}.json", {})
        log(STAGE, f"{t['id']}: {r.get('listas', 0)} de {r.get('pedidas', 0)} animaciones listas")
        if r and not r.get("cuota", True) and not ids:
            log(STAGE, "se acabo la cuota de los modelos buenos: sigo la proxima noche")
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
