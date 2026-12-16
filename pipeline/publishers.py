"""Publicacion directa y gratis (sin Upload-Post): YouTube Shorts + Instagram Reels por sus APIs oficiales.

YouTube  (YouTube Data API v3): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN  -> scripts/youtube_auth.py los genera.
Instagram (Graph API, cuenta Profesional ligada a una Pagina de Facebook): IG_USER_ID, IG_ACCESS_TOKEN (token de Pagina).
Facebook  (Reels de Pagina): FB_PAGE_TOKEN (token de Pagina con pages_manage_posts); FB_PAGE_ID opcional.
TikTok: su API solo publica en privado hasta que TikTok audita tu app; por eso aqui no se incluye.
"""
from __future__ import annotations

import json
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
        # Antes se seguia si el contenedor decia IN_PROGRESS, pero esos acaban en ERROR 2207076 (la subida si fallo).
        # Ahora: se espera 40 s; si no llega a FINISHED, la subida cuenta como fallida y quien llama crea otro contenedor.
        log(STAGE, f"Instagram: la subida respondio {up.status_code}: {up.text[:300]}")
        st = {}
        for _ in range(4):
            time.sleep(10)
            st = _ig_status(cid, token)
            if st.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
                break
        if st.get("status_code") != "FINISHED":
            raise RuntimeError(f"Instagram (subir video) {up.status_code}; contenedor {st.get('status_code')}")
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


# ---------------- Instagram en diferido (no gasta minutos esperando a Meta) ----------------
IG_PENDING = Path(__file__).resolve().parent.parent / "data" / "ig_pending.json"


def _pending_load() -> dict:
    try:
        d = json.loads(IG_PENDING.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {"pending": d, "done": []}
    except Exception:
        return {"pending": [], "done": []}


def _pending_save(d: dict) -> None:
    d["done"] = d.get("done", [])[-60:]
    IG_PENDING.parent.mkdir(parents=True, exist_ok=True)
    IG_PENDING.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _ig_publish_cid(uid: str, token: str, cid: str) -> str | None:
    pub = requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    return pub.json().get("id") if pub.ok else None


def _ffmpeg() -> str:
    import shutil
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def fb_copy_file(fb_vid: str) -> Path | None:
    """Baja la copia de Facebook y deja el audio en 48 kHz estereo (sin recodificar el video), como ig_recover."""
    import subprocess
    import tempfile
    url = facebook_source(fb_vid)
    if not url:
        return None
    d = Path(tempfile.mkdtemp())
    a, b = d / "fb.mp4", d / "ig.mp4"
    a.write_bytes(requests.get(url, timeout=300).content)
    r = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(a), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                        "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(b)])
    return b if r.returncode == 0 and b.exists() else a


def ig_reencode(src: Path) -> Path:
    """Ultimo recurso cuando Instagram rechaza el archivo (ProcessingFailedError): lo recodifica completo a la
    especificacion de Reels (H.264 High 4.1, 1080x1920, 30 fps constantes, yuv420p, <=8 Mbps, AAC 48 kHz estereo)."""
    import subprocess
    out = src.with_name(src.stem + "_ig.mp4")
    r = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(src),
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
                        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1", "-preset", "veryfast", "-crf", "20",
                        "-maxrate", "8M", "-bufsize", "16M", "-g", "60", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                        "-movflags", "+faststart", str(out)])
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("no se pudo recodificar para Instagram")
    log(STAGE, f"Instagram: archivo recodificado ({out.stat().st_size // 1024} KB)")
    return out


def public_url(video: Path) -> tuple[str, str] | None:
    """Sube el mp4 a una rama temporal del repo (publico) y da su URL raw: Instagram lo descarga por video_url y no
    pasa por la subida resumable, que a veces responde 400 ProcessingFailedError. Devuelve (url, rama)."""
    import os
    import subprocess
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return None
    try:
        g = lambda *a, **k: subprocess.run(["git", *a], capture_output=True, text=True, check=True, **k).stdout.strip()
        blob = g("hash-object", "-w", str(video))
        tree = g("mktree", input=f"100644 blob {blob}\tv.mp4\n")
        commit = g("-c", "user.name=faceless-bot", "-c", "user.email=bot@users.noreply.github.com", "commit-tree", tree, "-m", "ig tmp")
        br = f"ig-tmp-{int(time.time())}"
        g("push", "-q", "origin", f"{commit}:refs/heads/{br}")
        return f"https://raw.githubusercontent.com/{repo}/{br}/v.mp4", br
    except Exception as e:
        log(STAGE, f"Instagram: no se pudo crear la URL publica: {str(e)[:200]}")
        return None


def drop_branch(br: str | None) -> None:
    import subprocess
    if br:
        subprocess.run(["git", "push", "-q", "origin", "--delete", br], capture_output=True)


def _ig_wait_publish(uid: str, token: str, cids: list[str], wait_s: int) -> str | None:
    """Espera a que algun contenedor termine y lo publica. Sale antes si todos fallaron."""
    t0 = time.time()
    while time.time() - t0 < wait_s:
        sts = {cid: _ig_status(cid, token).get("status_code") for cid in cids}
        for cid, stc in sts.items():
            if stc == "FINISHED":
                for k in range(5):   # 9007 = aun no esta listo para publicar
                    mid = _ig_publish_cid(uid, token, cid)
                    if mid:
                        return mid
                    time.sleep(20 + 20 * k)
        if all(stc in ("ERROR", "EXPIRED") for stc in sts.values()):
            log(STAGE, f"Instagram: todos los contenedores fallaron: {sts}")
            return None
        time.sleep(15)
    return None


def instagram_queue(video: Path | None, caption: str, title: str = "", video_url: str | None = None,
                    fb_vid: str | None = None, wait_s: int = 480) -> dict:
    """Publica el Reel en la misma corrida (minutos ilimitados): archivo + copia de Facebook, hasta 2 rondas.
    Si aun asi no queda, lo deja en data/ig_pending.json (lo reintentan las corridas de publicacion)."""
    uid, token = env("IG_USER_ID"), env("IG_ACCESS_TOKEN")
    cids = []
    for ronda in range(3):
        if ronda == 2:   # 3a ronda: sin subida resumable, Instagram baja el archivo de una URL publica
            pu = public_url(video) if video else None
            if not pu:
                break
            video_url, video = pu[0], None

        if ronda == 1 and video:   # la 2a ronda va con el archivo recodificado (por si Instagram rechaza el original)
            try:
                video = ig_reencode(video)
            except Exception as e:
                log(STAGE, f"Instagram: {e}")
        if not video_url and fb_vid:   # Facebook tarda en tener lista su copia
            for _ in range(12):
                video_url = facebook_source(fb_vid)
                if video_url:
                    break
                time.sleep(15)
        nuevos = []
        for src in ([video_url] if video_url else []) + ([None] if video else []):
            for intento in range(2):
                try:
                    nuevos.append(_ig_container(uid, token, caption, video, src))
                    break
                except Exception as e:
                    log(STAGE, f"Instagram: contenedor ({'url' if src else 'archivo'}) fallo, intento {intento + 1}: {str(e)[:200]}")
                    time.sleep(20)
        cids += nuevos
        if nuevos:
            mid = _ig_wait_publish(uid, token, nuevos, wait_s if ronda == 0 else 300)
            if ronda == 2:
                drop_branch(pu[1])
            if mid:
                log(STAGE, f"Instagram OK: media {mid}")
                return {"instagram": mid}
        log(STAGE, f"Instagram: ronda {ronda + 1} sin publicar")
    if not cids:
        raise RuntimeError("Instagram: no se pudo crear ningun contenedor")
    d = _pending_load()
    d["pending"].append({"title": title, "caption": caption, "cids": cids[-2:], "fb_vid": fb_vid,
                         "created": int(time.time()), "retries": 0})
    _pending_save(d)
    log(STAGE, f"Instagram: queda pendiente para la siguiente corrida ({title[:50]})")
    return {"instagram_pending": cids[-1]}


def ig_publish_pending() -> None:
    """Publica los Reels pendientes que Meta ya termino de procesar. Tarda segundos."""
    if not instagram_ready():
        return
    uid, token = env("IG_USER_ID"), env("IG_ACCESS_TOKEN")
    d = _pending_load()
    quedan = []
    for it in d.get("pending", []):
        full = {cid: _ig_status(cid, token) for cid in it["cids"]}
        estados = {cid: st.get("status_code") for cid, st in full.items()}
        print(f"[ig-pendiente] {it['title'][:50]}: {full}", flush=True)
        mid = None
        for cid, stc in estados.items():
            if stc == "FINISHED":
                mid = _ig_publish_cid(uid, token, cid)
                if mid:
                    break
        if mid:
            log(STAGE, f"Instagram OK (pendiente): media {mid} - {it['title'][:50]}")
            d.setdefault("done", []).append({"title": it["title"], "media": mid, "at": int(time.time())})
            continue
        vivos = [c for c, stc in estados.items() if stc in ("IN_PROGRESS", "FINISHED")]
        viejo = time.time() - it["created"] > 22 * 3600
        if (not vivos or viejo) and it.get("fb_vid") and it.get("retries", 0) < 5:
            try:   # contenedor nuevo: se baja la copia de Facebook y se sube como archivo (la url de FB da 2207076)
                f = fb_copy_file(it["fb_vid"])
                pu = None
                if f and it.get("retries", 0) % 2 == 1:   # reintentos impares: recodificado y por URL publica
                    pu = public_url(ig_reencode(f))
                if pu:
                    it["cids"] = [_ig_container(uid, token, it["caption"], None, pu[0])]
                else:
                    it["cids"] = [_ig_container(uid, token, it["caption"], f, None)] if f else it["cids"]
                it["created"], it["retries"] = int(time.time()), it.get("retries", 0) + 1
                log(STAGE, f"Instagram: contenedor nuevo para '{it['title'][:40]}' (reintento {it['retries']})")
                mid = _ig_wait_publish(uid, token, it["cids"], 360)
                drop_branch(pu[1] if pu else None)
                if mid:
                    log(STAGE, f"Instagram OK (pendiente): media {mid} - {it['title'][:50]}")
                    d.setdefault("done", []).append({"title": it["title"], "media": mid, "at": int(time.time())})
                    continue
            except Exception as e:
                log(STAGE, f"Instagram: no se pudo recrear '{it['title'][:40]}': {str(e)[:200]}")
        elif not vivos or viejo:
            log(STAGE, f"Instagram: se descarta '{it['title'][:40]}' tras {it.get('retries', 0)} reintentos")
            continue
        quedan.append(it)
    d["pending"] = quedan
    _pending_save(d)


def publish_direct(video: Path, sb: dict) -> dict:
    """Publica en las plataformas configuradas; falla solo si TODAS fallan."""
    tags = sb.get("hashtags", [])
    # disclaimer condicional (finanzas / salud / ninguno) que pone 2_ideate_script.disclaimer_for
    disclaimer = sb.get("disclaimer", DISCLAIMER) or ""
    parts = [sb.get("caption", ""), disclaimer, " ".join(tags)]
    caption = "\n\n".join(x.strip() for x in parts if x and x.strip())
    cap_yt = cap_fb = cap_ig = caption
    if sb.get("long_url"):   # avance de un video largo
        cap_yt = f"🎬 Video completo: {sb['long_url']}\n\n{caption}"
        cap_fb = f"🎬 Mira el video completo en nuestro canal de YouTube: {sb['long_url']}\n\n{caption}"
        ch = sb.get("channel_url") or "búscanos como Faceless Factory"
        cap_ig = f"🎬 El video completo está en nuestro canal de YouTube (link en la bio): {ch}\n\n{caption}"
    results, errors = {}, {}
    if youtube_ready():
        try:
            results.update(youtube_upload(video, sb.get("title", ""), cap_yt, tags))
        except Exception as e:
            errors["youtube"] = str(e)[:300]
    fb_url = None
    if facebook_ready():  # Facebook primero: su copia del video le sirve a Instagram como video_url
        try:
            results.update(facebook_upload(video, cap_fb))
            fb_url = facebook_source(results["facebook"])
        except Exception as e:
            errors["facebook"] = str(e)[:300]
    if instagram_ready():
        try:
            results.update(instagram_queue(video, cap_ig, title=sb.get("title", ""), video_url=fb_url,
                                           fb_vid=results.get("facebook")))
        except Exception as e:
            errors["instagram"] = str(e)[:300]
    if not results:
        raise RuntimeError(f"ninguna plataforma publico: {errors or 'sin credenciales'}")
    return {"published": results, "errors": errors}
