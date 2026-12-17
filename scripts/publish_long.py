"""Sube el video largo a YouTube (no Short): titulo, descripcion con capitulos y pregunta, etiquetas y miniatura.
Uso: python scripts/publish_long.py <final.mp4> <thumb.jpg> <queue_id>"""
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from common import WORK, load_json, save_json  # noqa: E402
from publishers import env  # noqa: E402

video, thumb, qid = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
meta = load_json(WORK / "long" / f"{qid}.json", {})


def ts(s: float) -> str:
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


chap = [c for c in meta.get("chapters", []) if c and len(c) == 2]
chap_txt = "\n".join(f"{ts(a)} {b}" for a, b in chap) if len(chap) >= 3 else ""
desc = "\n\n".join(x for x in [meta.get("question", ""), meta.get("description", ""), ("Capítulos:\n" + chap_txt) if chap_txt else "",
                              "Contenido creado con ayuda de IA y revisado con fuentes públicas.", meta.get("credits", "")] if x)
tok = requests.post("https://oauth2.googleapis.com/token", data={
    "client_id": env("YT_CLIENT_ID"), "client_secret": env("YT_CLIENT_SECRET"),
    "refresh_token": env("YT_REFRESH_TOKEN"), "grant_type": "refresh_token"}, timeout=60)
tok.raise_for_status()
H = {"Authorization": f"Bearer {tok.json()['access_token']}"}
body = {"snippet": {"title": str(meta.get("title", qid))[:100], "description": desc[:4900],
                    "tags": [str(t).lstrip("#") for t in meta.get("tags", [])][:15], "categoryId": "27",
                    "defaultLanguage": "es", "defaultAudioLanguage": "es"},
        "status": {"privacyStatus": env("YT_PRIVACY", "public"), "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
init = requests.post("https://www.googleapis.com/upload/youtube/v3/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                     headers={**H, "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(video.stat().st_size)},
                     json=body, timeout=60)
init.raise_for_status()
with open(video, "rb") as fh:
    up = requests.put(init.headers["Location"], headers={**H, "Content-Type": "video/mp4"}, data=fh, timeout=3600)
up.raise_for_status()
vid = up.json()["id"]
print(f"[largo] YouTube OK: https://youtube.com/watch?v={vid}")
if thumb.exists():
    time.sleep(5)
    t = requests.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": vid},
                      headers={**H, "Content-Type": "image/jpeg"}, data=thumb.read_bytes(), timeout=120)
    print(f"[largo] miniatura: {'OK' if t.ok else t.text[:200]}")
q = load_json(WORK / "long_queue.json", {"items": []})
for it in q["items"]:
    if it["id"] == qid:
        it["status"] = "done"
        it["youtube"] = vid
save_json(WORK / "long_queue.json", q)
h = load_json(ROOT / "data" / "long_history.json", {"videos": []})
h["videos"].append({"id": qid, "title": meta.get("title"), "youtube": vid, "minutes": meta.get("minutes"), "at": int(time.time())})
save_json(ROOT / "data" / "long_history.json", h)

# avance en Shorts (de vez en cuando) que manda al video completo
try:
    sys.path.insert(0, str(ROOT / "pipeline"))
    import long_teaser
    if long_teaser.due(h["videos"]):
        ch = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                          headers=H, timeout=30).json().get("items", [{}])[0]
        handle = ch.get("snippet", {}).get("customUrl", "")
        ch_url = f"https://youtube.com/{handle}" if handle else (f"https://youtube.com/channel/{ch['id']}" if ch.get("id") else "")
        print(f"[largo] avance: {long_teaser.make(meta, vid, ch_url)}")
except Exception as e:
    print(f"[largo] avance omitido: {str(e)[:200]}")
