"""Contesta comentarios nuevos de YouTube con Gemini (gratis), como si fuera el canal.
- Solo comentarios principales sin respuesta del canal, de los ultimos 7 dias, maximo MAX_REPLIES por corrida.
- Se salta spam, links, odio y temas delicados (Gemini devuelve "" y no se responde).
- Cuota YouTube: leer = 1 unidad, responder = 50 unidades (limite diario 10,000; cada subida gasta 1,600).
Requiere YT_REFRESH_TOKEN con permiso youtube.force-ssl (scripts/youtube_auth.py).
Uso: python scripts/reply_comments.py [--dry]"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from common import gemini_generate, parse_json_loose  # noqa: E402

API = "https://www.googleapis.com/youtube/v3"
DRY = "--dry" in sys.argv or os.environ.get("DRY_RUN") == "1"
MAX_REPLIES = int(os.environ.get("MAX_REPLIES", "20"))
DAYS = 7

PROMPT = """Eres quien maneja el canal de YouTube "Faceless Factory" (Shorts de curiosidades, historia y dinero, en español).
Contesta cada comentario como una persona real del canal: cercano, con humor ligero, 1 o 2 frases cortas, en el MISMO idioma
del comentario. Objetivo: que la conversacion siga. Reglas:
- Reacciona a lo que dijo la persona (no respuestas genericas tipo "gracias por comentar"). Varia como empiezas.
- En la mitad de las respuestas termina con una pregunta que lo invite a opinar o defender su postura.
- Si opina distinto, valida y reta con respeto ("buen punto, pero ¿y si...?"). Si pregunta algo, responde solo si el dato esta en el
  titulo o es conocimiento general seguro; si no, di que lo investigas para otro video. NO inventes cifras.
- Maximo 1 emoji, sin hashtags, sin links, sin mencionar que eres IA, sin prometer cosas, sin pedir suscripcion.
- Devuelve "" (no contestar) si el comentario es spam, trae links, insulta, es de odio, sexual, politica partidista,
  o habla de autolesion, salud grave o tragedias personales.
Devuelve SOLO JSON: {{"replies": [{{"id": "...", "reply": "..."}}]}}

COMENTARIOS:
{items}"""


def _e(k: str) -> str:
    return os.environ.get(k, "").strip().strip('"').strip("'")


def token() -> str:
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": _e("YT_CLIENT_ID"), "client_secret": _e("YT_CLIENT_SECRET"),
        "refresh_token": _e("YT_REFRESH_TOKEN"), "grant_type": "refresh_token"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def main() -> int:
    H = {"Authorization": f"Bearer {token()}"}
    me = requests.get(f"{API}/channels", params={"part": "id", "mine": "true"}, headers=H, timeout=30)
    if me.status_code == 403 or not me.ok:
        print(f"[comentarios] sin permiso para leer el canal ({me.status_code}): renueva YT_REFRESH_TOKEN con youtube.force-ssl")
        return 0
    cid = me.json()["items"][0]["id"]
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DAYS)
    pend, page = [], None
    for _ in range(4):
        r = requests.get(f"{API}/commentThreads", headers=H, timeout=30, params={
            "part": "snippet,replies", "allThreadsRelatedToChannelId": cid, "maxResults": 50, "order": "time",
            "textFormat": "plainText", **({"pageToken": page} if page else {})})
        if not r.ok:
            print(f"[comentarios] error al leer: {r.status_code} {r.text[:200]}")
            return 0
        d = r.json()
        old = False
        for th in d.get("items", []):
            top = th["snippet"]["topLevelComment"]
            s = top["snippet"]
            when = dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
            if when < since:
                old = True
                continue
            if s.get("authorChannelId", {}).get("value") == cid:
                continue
            replies = (th.get("replies") or {}).get("comments", [])
            if any(c["snippet"].get("authorChannelId", {}).get("value") == cid for c in replies):
                continue
            if th["snippet"].get("totalReplyCount", 0) > len(replies):   # hilo largo: revisar si ya contestamos
                rr = requests.get(f"{API}/comments", headers=H, timeout=30,
                                  params={"part": "snippet", "parentId": top["id"], "maxResults": 100})
                if rr.ok and any(c["snippet"].get("authorChannelId", {}).get("value") == cid for c in rr.json().get("items", [])):
                    continue
            text = s.get("textDisplay", "").strip()
            if not text or re.search(r"https?://|www\.", text):
                continue
            pend.append({"id": top["id"], "video": s.get("videoId"), "author": s.get("authorDisplayName", ""), "text": text[:500]})
        page = d.get("nextPageToken")
        if old or not page:
            break
    pend = list(reversed(pend))[:MAX_REPLIES]     # los mas viejos primero
    print(f"[comentarios] {len(pend)} comentarios por contestar")
    if not pend:
        return 0
    vids = ",".join(sorted({p["video"] for p in pend if p["video"]}))
    titles = {}
    if vids:
        v = requests.get(f"{API}/videos", headers=H, timeout=30, params={"part": "snippet", "id": vids})
        if v.ok:
            titles = {x["id"]: x["snippet"]["title"] for x in v.json().get("items", [])}
    items = "\n".join(json.dumps({"id": p["id"], "video": titles.get(p["video"], ""), "autor": p["author"], "comentario": p["text"]},
                                 ensure_ascii=False) for p in pend)
    out = parse_json_loose(gemini_generate(PROMPT.format(items=items), temperature=0.85))
    replies = {r.get("id"): str(r.get("reply") or "").strip() for r in (out.get("replies", []) if isinstance(out, dict) else [])}
    sent = 0
    for p in pend:
        rep = replies.get(p["id"], "")
        if not rep or re.search(r"https?://", rep) or len(rep) > 400:
            print(f"  - (sin respuesta) {p['text'][:70]!r}")
            continue
        print(f"  - {p['text'][:70]!r}\n    -> {rep}")
        if DRY:
            continue
        r = requests.post(f"{API}/comments", params={"part": "snippet"}, headers=H, timeout=30,
                          json={"snippet": {"parentId": p["id"], "textOriginal": rep}})
        if r.ok:
            sent += 1
        else:
            print(f"    ! error {r.status_code}: {r.text[:200]}")
            if r.status_code in (403, 401):
                break
    print(f"[comentarios] respondidos: {sent}{' (prueba, sin publicar)' if DRY else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
