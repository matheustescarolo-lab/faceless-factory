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


def _ig_status(cid: str, token: str) -> dict:
    return requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code,status", "access_token": token}, timeout=60).json()


def _ig_container(uid: str, token: str, caption: str, video: Path, video_url: str | None) -> str:
    """Crea un contenedor de Reel. Con video_url Instagram descarga el video; si no, subida resumable (un solo envio)."""
    base = {"media_type": "REELS", "caption": caption[:2200], "share_to_feed": "true", "access_token": token}
    if video_url:
        c = requests.post(f"{GRAPH}/{uid}/media", data={**base, "video_url": video_url}, timeout=60)
        _ig_check(c, "crear contenedor (url)")
        return c.json()["id"]
    c = requests.post(f"{GRAPH}/{uid}/media", data={**base, "upload_type": "resumable"}, timeout=60)
    _ig_check(c, "crear contenedor")
    cid = c.json()["id"]
    data = video.read_bytes()
    time.sleep(8)
    up = requests.post(f"https://rupload.facebook.com/ig-api-upload/v23.0/{cid}",
                       headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data)),
                                "Content-Type": "application/octet-stream"}, data=data, timeout=900)
    if not up.ok:
        st = _ig_status(cid, token)
        # a veces Meta responde error aunque si recibio el video: solo seguir si ya esta procesando/listo
        if st.get("status_code") not in ("IN_PROGRESS", "FINISHED"):
            _ig_check(up, "subir video")
        log(STAGE, f"Instagram: respuesta de subida {up.status_code}, pero el contenedor esta {st.get('status_code')}; sigo")
    return cid


def instagram_upload(video: Path, caption: str, video_url: str | None = None) -> dict:
    """Publica un Reel. Si un contenedor se atora (IN_PROGRESS sin fin), lo descarta y crea otro (max 3)."""
    uid, token = env("IG_USER_ID"), env("IG_ACCESS_TOKEN")
    fuentes = ([video_url] if video_url else []) + [None, None]
    ultimo = ""
    for n, url in enumerate(fuentes[:3], 1):
        try:
            cid = _ig_container(uid, token, caption, video, url)
        except Exception as e:
            ultimo = str(e)[:300]
            log(STAGE, f"Instagram intento {n} ({'url' if url else 'archivo'}) no creo contenedor: {ultimo}")
            continue
        st = {}
        for _ in range(48):  # hasta ~8 min de procesamiento por contenedor
            st = _ig_status(cid, token)
            if st.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
                break
            time.sleep(10)
        print(f"[instagram] intento {n} ({'url' if url else 'archivo'}) estado: {st}", flush=True)
        if st.get("status_code") != "FINISHED":
            ultimo = f"contenedor {st.get('status_code')}: {st.get('status')}"
            continue  # contenedor atorado o con error: crear uno nuevo
        for intento in range(5):  # 9007 = "aun no esta listo"
            pub = requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
            if pub.ok or "9007" not in pub.text:
                break
            time.sleep(30 + 30 * intento)
        if pub.ok:
            log(STAGE, f"Instagram OK: media {pub.json()['id']}")
            return {"instagram": pub.json()["id"]}
        ultimo = f"publicar {pub.status_code}: {pub.text[:300]}"
    raise RuntimeError(f"Instagram no publico tras {min(len(fuentes), 3)} intentos: {ultimo}")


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


def facebook_source(vid: str) -> str | None:
    """URL publica (CDN) del mp4 de un video de la Pagina; sirve como video_url para Instagram."""
    try:
        r = requests.get(f"{GRAPH}/{vid}", params={"fields": "source", "access_token": env("FB_PAGE_TOKEN")}, timeout=60)
        return r.json().get("source") if r.ok else None
    except Exception:
        return None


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
    fb_url = None
    if facebook_ready():  # Facebook primero: su copia del video le sirve a Instagram como video_url
        try:
            results.update(facebook_upload(video, caption))
            fb_url = facebook_source(results["facebook"])
        except Exception as e:
            errors["facebook"] = str(e)[:300]
    if instagram_ready():
        try:
            results.update(instagram_upload(video, caption, video_url=fb_url))
        except Exception as e:
            errors["instagram"] = str(e)[:300]
    if not results:
        raise RuntimeError(f"ninguna plataforma publico: {errors or 'sin credenciales'}")
    return {"published": results, "errors": errors}
