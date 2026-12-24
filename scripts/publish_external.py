"""Publica un video hecho fuera del pipeline (p. ej. 3D) en YT/FB/IG, lo anota en el historial y marca el tema como hecho.
Uso: python scripts/publish_external.py <video.mp4> <storyboard.json> <queue_id>"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))
from publishers import publish_direct  # noqa: E402
from ya_publicado import ya_publicado  # noqa: E402

video, sb_path, qid = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sb = json.loads(sb_path.read_text(encoding="utf-8"))
qf = ROOT / "work" / "topics_queue.json"
q = json.loads(qf.read_text(encoding="utf-8"))
items = q["topics"] if isinstance(q, dict) else q
item = next(t for t in items if t["id"] == qid)
if item.get("status") == "done" or ya_publicado(qid, "work/topics_queue.json", sb.get("title")):
    print(f"{qid} ya estaba publicado; no se vuelve a subir")
    sys.exit(0)
item["status"] = "running"
qf.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")

upload = publish_direct(video, sb)
print("upload:", upload, flush=True)
now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
item.update(status="done", finished_at=now, error=None, title=sb.get("title"), published=True, style="3d")
qf.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")
hf = ROOT / "data" / "history.json"
hist = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() else {"videos": []}
hist.setdefault("videos", []).append({"date": now, "topic": item.get("topic"), "title": sb.get("title"), "source": "queue",
                                      "style": "3d", "published": True, "upload": upload})
hf.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
