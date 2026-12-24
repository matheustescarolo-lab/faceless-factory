"""Publica el Short de monitos en YT/FB/IG y lo registra. Uso: python scripts/publish_monitos.py <final.mp4> <id>"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))
from publishers import publish_direct  # noqa: E402
from ya_publicado import ya_publicado  # noqa: E402

video, mid = Path(sys.argv[1]), sys.argv[2]
meta = json.loads((ROOT / "work" / "monitos" / f"{mid}.json").read_text(encoding="utf-8"))
qf = ROOT / "work" / "monitos_queue.json"
q = json.loads(qf.read_text(encoding="utf-8"))
item = next((i for i in q["items"] if i["id"] == mid), None)
if not item:   # historia del banco publicada desde una vista previa: aun no estaba en la cola
    bank = ROOT / "work" / "monitos_bank" / f"{mid}.json"
    b = json.loads(bank.read_text(encoding="utf-8")) if bank.exists() else {}
    item = {"id": mid, "idea": b.get("idea") or meta["title"], "tema": b.get("tema"), "forma": b.get("forma"), "status": "rendering", "bank": True}
    q["items"].append(item)
if item.get("status") == "done" or ya_publicado(mid, "work/monitos_queue.json", meta["title"]):
    print(f"{mid} ya estaba publicado; no se vuelve a subir")
    sys.exit(0)
sb = {"title": meta["title"], "caption": meta.get("caption", ""), "hashtags": meta.get("hashtags", []), "disclaimer": ""}
upload = publish_direct(video, sb)
print("upload:", upload, flush=True)
now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
item.update(status="done", published_at=now, upload=upload)
try:   # la cancion que uso (compose_monitos.py la dejo en job.json): los siguientes videos no la repiten
    item["music"] = json.loads((ROOT / "work" / "monitos_job" / "job.json").read_text(encoding="utf-8"))["music"]
except Exception as e:  # noqa: BLE001
    print("sin registro de musica:", e)
qf.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")
hf = ROOT / "data" / "history.json"
hist = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() else {"videos": []}
hist.setdefault("videos", []).append({"date": now, "topic": item.get("idea"), "title": meta["title"], "source": "monitos",
                                      "style": "monitos", "published": True, "upload": upload})
hf.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
