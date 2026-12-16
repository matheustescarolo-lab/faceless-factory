"""Recupera los Reels que no llegaron a Instagram (audio a 96 kHz que Instagram rechazaba).
Para cada video del historial con copia en Facebook (desde DESDE): si su texto no esta ya en Instagram, baja la copia de
Facebook, deja el audio en 48 kHz/128k (sin recodificar el video) y lo sube a Instagram con el mismo texto.
Uso: python scripts/ig_recover.py [--dry] [--max N]"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import publishers as P  # noqa: E402

DESDE = "2026-11-30"
DRY = "--dry" in sys.argv
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 8
FF = shutil.which("ffmpeg") or "ffmpeg"


def key(s: str) -> str:
    return " ".join(str(s or "").lower().split())[:70]


def main() -> int:
    uid, tok, fbt = P.env("IG_USER_ID"), P.env("IG_ACCESS_TOKEN"), P.env("FB_PAGE_TOKEN")
    media = requests.get(f"{P.GRAPH}/{uid}/media", params={"fields": "caption,timestamp", "limit": 100, "access_token": tok},
                         timeout=60).json().get("data", [])
    en_ig = {key(m.get("caption", "")) for m in media}
    print(f"[ig-recover] Instagram tiene {len(media)} publicaciones")
    hist = json.loads((ROOT / "data" / "history.json").read_text(encoding="utf-8"))["videos"]
    vistos, faltan = set(), []
    for it in hist:
        up = it.get("upload") or {}
        fb = (up.get("published") or {}).get("facebook") if isinstance(up, dict) else None
        if not fb or it.get("date", "") < DESDE or fb in vistos:
            continue
        vistos.add(fb)
        r = requests.get(f"{P.GRAPH}/{fb}", params={"fields": "description,source", "access_token": fbt}, timeout=60).json()
        cap = r.get("description", "")
        if key(cap) in en_ig:
            continue
        faltan.append((it["title"], cap, r.get("source")))
        print(f"  falta: {it['date'][:10]} {it['title'][:60]}")
    print(f"[ig-recover] faltan {len(faltan)}")
    if DRY:
        return 0
    ok = 0
    for title, cap, src in faltan[:MAX]:
        if not src or not cap:
            print(f"  ! sin copia de Facebook: {title[:50]}")
            continue
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "fb.mp4", Path(d) / "ig.mp4"
            a.write_bytes(requests.get(src, timeout=300).content)
            subprocess.run([FF, "-v", "error", "-y", "-i", str(a), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
                            "-ac", "2", "-movflags", "+faststart", str(b)], check=True)
            info = subprocess.run([FF, "-hide_banner", "-i", str(a)], capture_output=True, text=True).stderr
            print("  copia FB:", " | ".join(l.strip() for l in info.splitlines() if "Stream" in l or "Duration" in l)[:400])
            for intento in range(3):   # archivo, recodificado, recodificado por URL publica
                pu = None
                try:
                    f = b if intento == 0 else P.ig_reencode(a)
                    if intento == 2:
                        pu = P.public_url(f)
                        if not pu:
                            break
                    res = P.instagram_upload(f, cap, pu[0] if pu else None)
                    ok += 1
                    print(f"  OK {title[:50]}: {res} (intento {intento + 1})")
                    break
                except Exception as e:
                    print(f"  ! {title[:50]} (intento {intento + 1}): {str(e)[:250]}")
                finally:
                    P.drop_branch(pu[1] if pu else None)
        time.sleep(20)
    # los pendientes viejos ya no sirven (mismo audio malo): se limpian
    d = P._pending_load()
    d["pending"] = []
    P._pending_save(d)
    print(f"[ig-recover] subidos {ok}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
