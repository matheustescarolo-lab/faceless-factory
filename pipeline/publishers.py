"""Publicacion directa y gratis (sin Upload-Post): YouTube Shorts + Instagram Reels por sus APIs oficiales.

YouTube  (YouTube Data API v3): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN  -> scripts/youtube_auth.py los genera.
Instagram (Graph API, cuenta Profesional ligada a una Pagina de Facebook): IG_USER_ID, IG_ACCESS_TOKEN (token de Pagina).
Facebook  (Reels de Pagina): FB_PAGE_TOKEN (token de Pagina con pages_manage_posts); FB_PAGE_ID opcional.
TikTok: su API solo publica en privado hasta que TikTok audita tu app; por eso aqui no se incluye.
"""
from __future__ import annotations

import time
from pathlib import Path

import requests

from common import env as _env, log


def env(name: str, default: str = "") -> str:
    return (_env(name, default) or "").strip().strip("\"'").strip()  # secrets pegados con espacios o comillas

STAGE = "publish"
GRAPH = "https://graph.facebook.com/v23.0"
DISCLAIMER = "Contenido educativo, no es recomendación de inversión."


def youtube_ready() -> bool:
    return all(env(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def instagram_ready() -> bool:
    return all(env(k) for k in ("IG_USER_ID", "IG_ACCESS_TOKEN"))


def facebook_ready() -> bool:
    return bool(env("FB_PAGE_TOKEN"))


def youtube_upload(video: Path, title: str, description: str, tags: list[str]) -> dict:
    tok = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": env("YT_CLIENT_ID"), "client_secret": env("YT_CLIENT_SECRET"),
        "refresh_token": env("YT_REFRESH_TOKEN"), "grant_type": "refresh_token"}, timeout=60)
    tok.raise_for_status()
    headers = {"Authorization": f"Bearer {tok.json()['access_token']}"}
    meta = {
        "snippet": {"title": title[:95] + " #Shorts", "description": description[:4900],
                    "tags": [t.lstrip("#") for t in tags][:15], "categoryId": "27", "defaultLanguage": "es",
                    "defaultAudioLanguage": "es"},
        "status": {"privacyStatus": env("YT_PRIVACY", "public"), "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    init = requests.post("https://www.googleapis.com/upload/youtube/v3/videos",
                         params={"uploadType": "resumable", "part": "snippet,status"},
                         headers={**headers, "X-Upload-Content-Type": "video/mp4",
                                  "X-Upload-Content-Length": str(video.stat().st_size)}, json=meta, timeout=60)
    init.raise_for_status()
    with open(video, "rb") as fh:
        up = requests.put(init.headers["Location"], headers={**headers, "Content-Type": "video/mp4"}, data=fh, timeout=900)
    up.raise_for_status()
    vid = up.json()["id"]
    log(STAGE, f"YouTube OK: https://youtube.com/shorts/{vid}")
    return {"youtube": vid}


def _ig_check(r, paso: str) -> None:
    """Como raise_for_status, pero incluye el mensaje de error de Meta (sin el token)."""
    if not r.ok:
        raise RuntimeError(f"Instagram ({paso}) {r.status_code}: {r.text[:500]}")


def instagram_upload(video: Path, caption: str) -> dict:
    uid, token = env("IG_USER_ID"), env("IG_ACCESS_TOKEN")
    c = requests.post(f"{GRAPH}/{uid}/media", data={"media_type": "REELS", "upload_type": "resumable",
                                                    "caption": caption[:2200], "share_to_feed": "true",
                                                    "access_token": token}, timeout=60)
    _ig_check(c, "crear contenedor")
    cid = c.json()["id"]
    data = video.read_bytes()
    for intento in range(3):  # el contenedor a veces no acepta la subida en los primeros segundos
        time.sleep(5 + 10 * intento)
        up = requests.post(f"https://rupload.facebook.com/ig-api-upload/v23.0/{cid}",
                           headers={"Authorization": f"OAuth {token}", "offset": "0",
                                    "file_size": str(len(data)),
                                    "Content-Type": "application/octet-stream"}, data=data, timeout=900)
        if up.ok:
            break
        log(STAGE, f"Instagram subida intento {intento + 1} fallo: {up.status_code} {up.text[:400]}")
        # Si Meta ya recibio el video en un intento anterior, el contenedor deja de aceptar subidas:
        # en ese caso no es error, solo hay que esperar a que termine de procesarse.
        st = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code,status", "access_token": token},
                          timeout=60).json()
        if "not in the status to upload" in up.text or st.get("status_code") in ("IN_PROGRESS", "FINISHED"):
            log(STAGE, f"Instagram: el video ya estaba subido (estado {st.get('status_code')}), sigo")
            break
    else:
        _ig_check(up, "subir video")
    st = {}
    for _ in range(120):  # procesamiento en Instagram (hasta ~20 min)
        st = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code,status", "access_token": token}, timeout=60).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram proceso con error: {st}")
        time.sleep(10)
    print(f"[instagram] estado del contenedor: {st}", flush=True)
    for intento in range(10):  # 9007 = "aun no esta listo": esperar y reintentar (hasta ~15 min)
        pub = requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
        if pub.ok or "9007" not in pub.text:
            break
        time.sleep(60 + 30 * min(intento, 4))
    _ig_check(pub, "publicar")
    log(STAGE, f"Instagram OK: media {pub.json()['id']}")
    return {"instagram": pub.json()["id"]}


def _fb_check(r, paso: str) -> None:
    if not r.ok:
        raise RuntimeError(f"Facebook ({paso}) {r.status_code}: {r.text[:500]}")


def facebook_upload(video: Path, description: str) -> dict:
    """Reel en la Pagina de Facebook: start -> subida a rupload -> finish (PUBLISHED) -> esperar estado."""
    token = env("FB_PAGE_TOKEN")
    page = env("FB_PAGE_ID")
    if not page:
        me = requests.get(f"{GRAPH}/me", params={"fields": "id", "access_token": token}, timeout=60)
        _fb_check(me, "leer pagina")
        page = me.json()["id"]
    st = requests.post(f"{GRAPH}/{page}/video_reels", data={"upload_phase": "start", "access_token": token}, timeout=60)
    _fb_check(st, "iniciar")
    vid = st.json()["video_id"]
    data = video.read_bytes()
    for intento in range(3):
        up = requests.post(f"https://rupload.facebook.com/video-upload/v23.0/{vid}",
                           headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))},
                           data=data, timeout=900)
        if up.ok:
            break
        log(STAGE, f"Facebook subida intento {intento + 1} fallo: {up.status_code} {up.text[:300]}")
        time.sleep(10 + 10 * intento)
    else:
        _fb_check(up, "subir video")
    fin = requests.post(f"{GRAPH}/{page}/video_reels",
                        data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                              "description": description[:2200], "access_token": token}, timeout=120)
    _fb_check(fin, "publicar")
    status = {}
    for _ in range(60):  # procesamiento (hasta ~10 min); si tarda mas, Facebook lo publica solo al terminar
        status = requests.get(f"{GRAPH}/{vid}", params={"fields": "status", "access_token": token},
                              timeout=60).json().get("status", {})
        if status.get("video_status") in ("ready", "published") or status.get("publishing_phase", {}).get("status") == "complete":
            break
        if status.get("video_status") == "error" or status.get("processing_phase", {}).get("status") == "error":
            raise RuntimeError(f"Facebook proceso con error: {status}")
        time.sleep(10)
    print(f"[facebook] estado: {status}", flush=True)
    log(STAGE, f"Facebook OK: https://www.facebook.com/reel/{vid}")
    return {"facebook": vid}


def publish_direct(video: Path, sb: dict) -> dict:
    """Publica en las plataformas configuradas; falla solo si TODAS fallan."""
    tags = sb.get("hashtags", [])
    # disclaimer condicional (finanzas / salud / ninguno) que pone 2_ideate_script.disclaimer_for
    disclaimer = sb.get("disclaimer", DISCLAIMER) or ""
    parts = [sb.get("caption", ""), disclaimer, " ".join(tags)]
    caption = "\n\n".join(x.strip() for x in parts if x and x.strip())
    results, errors = {}, {}
    if youtube_ready():
        try:
            results.update(youtube_upload(video, sb.get("title", ""), caption, tags))
        except Exception as e:
            errors["youtube"] = str(e)[:300]
    if instagram_ready():
        try:
            results.update(instagram_upload(video, caption))
        except Exception as e:
            errors["instagram"] = str(e)[:300]
    if facebook_ready():
        try:
            results.update(facebook_upload(video, caption))
        except Exception as e:
            errors["facebook"] = str(e)[:300]
    if not results:
        raise RuntimeError(f"ninguna plataforma publico: {errors or 'sin credenciales'}")
    return {"published": results, "errors": errors}
