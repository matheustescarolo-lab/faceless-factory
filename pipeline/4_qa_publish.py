"""Etapa 4: control de calidad + publicacion.

  QA tecnico (ffprobe): h264, 1080x1920, 45-60 s, pista de audio audible.
  QA visual (Gemini Vision): fotogramas clave -> legibilidad, subtitulos, frames vacios.
  Publicacion: Upload-Post (Instagram/TikTok/YouTube) + aviso por Telegram + data/history.json.
  DRY_RUN=1: no publica ni notifica; copia el video a output/.
Salida: work/qa_report.json
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
import sys

import requests

from common import (HISTORY, OUTPUT, WORK, env, ffprobe_json, find_binary, gemini_generate, is_dry_run, load_config,
                    load_json, log, parse_json_loose, save_json)

STAGE = "4_qa"


def technical_qa(video, cfg) -> dict:
    v = cfg.get("video", {})
    min_s, max_s = float(v.get("min_seconds", 45)), float(v.get("max_seconds", 60))
    info = ffprobe_json(video)
    vs = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    duration = float(info["format"]["duration"])
    checks = {
        "video_stream": vs is not None,
        "codec_h264": bool(vs and vs.get("codec_name") == "h264"),
        "resolution_1080x1920": bool(vs and vs.get("width") == v.get("width", 1080) and vs.get("height") == v.get("height", 1920)),
        "duration_45_60": min_s - 0.05 <= duration <= max_s + 0.05,
        "audio_stream": au is not None,
    }
    fps = None
    if vs and vs.get("r_frame_rate"):
        n, d = vs["r_frame_rate"].split("/")
        fps = round(int(n) / int(d), 2)
    # volumen medio (detecta audio mudo)
    mean_db = None
    if au:
        p = subprocess.run([find_binary("ffmpeg"), "-hide_banner", "-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                           capture_output=True, text=True)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", p.stderr)
        mean_db = float(m.group(1)) if m else None
        checks["audio_audible"] = mean_db is not None and mean_db > -40
    return {"passed": all(checks.values()), "checks": checks, "duration": round(duration, 2), "fps": fps,
            "width": vs and vs.get("width"), "height": vs and vs.get("height"), "mean_volume_db": mean_db,
            "size_mb": round(int(info["format"]["size"]) / 1e6, 2)}


def normalize_loudness(video) -> None:
    """Lleva el audio a ~-14 LUFS (estandar de Reels/Shorts/TikTok) sin recodificar el video."""
    target = env("LOUDNESS_TARGET", "-14")
    if target in ("", "0", "off"):
        return
    tmp = video.with_name("final_norm.mp4")
    subprocess.run([find_binary("ffmpeg"), "-y", "-loglevel", "error", "-i", str(video), "-c:v", "copy",
                    "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(video)
    log(STAGE, f"audio normalizado a {target} LUFS")


def extract_frames(video, duration: float, n: int = 4) -> list:
    frames = []
    for i in range(n):
        t = duration * (0.12 + 0.76 * i / max(1, n - 1))
        out = WORK / f"qa_frame_{i}.jpg"
        subprocess.run([find_binary("ffmpeg"), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "4", str(out)], check=True)
        frames.append(out)
    return frames


def vision_qa(frames: list, storyboard: dict) -> dict:
    if not env("GEMINI_API_KEY"):
        return {"skipped": True, "passed": True, "reason": "sin GEMINI_API_KEY"}
    if env("VISION_QA", "1") == "0":
        return {"skipped": True, "passed": True, "reason": "VISION_QA=0"}
    from google.genai import types

    prompt = f"""Eres QA de videos verticales para Instagram Reels. Tema: "{storyboard.get('topic', '')}".
Revisa estos {len(frames)} fotogramas (en orden) y detecta problemas graves:
frames en negro o vacios, texto cortado fuera del encuadre, subtitulos ilegibles o superpuestos con graficos,
graficas rotas, etiquetas o callouts encimados, elementos visuales corruptos, texto o marcas de agua dentro de las
imagenes 3D. Estilo esperado: escenas 3D cinematograficas alternadas con graficas animadas y subtitulos grandes.
Devuelve SOLO JSON: {{"passed": true/false, "score": 1-10, "issues": ["..."], "summary": "..."}}
passed=false solo si hay un problema grave que impida publicar."""
    parts = [types.Part.from_bytes(data=f.read_bytes(), mime_type="image/jpeg") for f in frames]
    try:
        res = parse_json_loose(gemini_generate(parts + [prompt], temperature=0.1))
        res["passed"] = bool(res.get("passed", True)) and float(res.get("score", 10)) >= 5
        return res
    except Exception as e:
        log(STAGE, f"Gemini Vision fallo: {e}")
        return {"skipped": True, "passed": True, "reason": str(e)[:200]}


def caption_text(sb: dict) -> str:
    tags = " ".join(sb.get("hashtags", []))
    return f"{sb.get('caption', '')}\n\n{tags}".strip()


def upload_post(video, sb: dict, cfg: dict) -> dict:
    key, user = env("UPLOAD_POST_API_KEY"), env("UPLOAD_POST_USER")
    if not key or not user:
        raise RuntimeError("UPLOAD_POST_API_KEY / UPLOAD_POST_USER no definidos")
    platforms = [p.strip() for p in env("PUBLISH_PLATFORMS").split(",") if p.strip()] or cfg.get("publish", {}).get("platforms", ["instagram"])
    data = [("user", user), ("title", caption_text(sb)[:2200])]
    data += [("platform[]", p) for p in platforms]
    if "youtube" in platforms:
        data.append(("youtube_title", sb.get("title", "")[:100]))
    with open(video, "rb") as fh:
        r = requests.post("https://api.upload-post.com/api/upload",
                          headers={"Authorization": f"Apikey {key}"},
                          data=data, files={"video": (video.name, fh, "video/mp4")}, timeout=900)
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:500]}
    if r.status_code >= 300:
        raise RuntimeError(f"Upload-Post HTTP {r.status_code}: {body}")
    return body


def telegram(text: str, video=None) -> None:
    token, chat = env("TELEGRAM_BOT_TOKEN"), env("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log(STAGE, "Telegram no configurado")
        return
    base = f"https://api.telegram.org/bot{token}"
    try:
        if video and video.stat().st_size < 49 * 1024 * 1024:
            with open(video, "rb") as fh:
                requests.post(f"{base}/sendVideo", data={"chat_id": chat, "caption": text[:1000]},
                              files={"video": fh}, timeout=300).raise_for_status()
        else:
            requests.post(f"{base}/sendMessage", data={"chat_id": chat, "text": text[:4000]}, timeout=60).raise_for_status()
    except Exception as e:
        log(STAGE, f"Telegram fallo: {e}")


def append_history(sb: dict, topic: dict, report: dict, published: bool, upload: dict | None) -> None:
    hist = load_json(HISTORY, {"videos": []}) or {"videos": []}
    hist.setdefault("videos", []).append({
        "date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "topic": topic.get("topic"), "title": sb.get("title"), "source": topic.get("source"),
        "source_url": topic.get("source_url"), "outlier_score": topic.get("outlier_score"),
        "duration": report["technical"]["duration"], "vision_score": report["vision"].get("score"),
        "published": published, "upload": upload,
    })
    save_json(HISTORY, hist)


def main() -> int:
    cfg = load_config()
    video = WORK / "final.mp4"
    if not video.exists():
        log(STAGE, "ERROR: falta work/final.mp4")
        return 1
    sb = load_json(WORK / "storyboard.json", {}) or {}
    topic = load_json(WORK / "topic.json", {}) or {}

    normalize_loudness(video)
    tech = technical_qa(video, cfg)
    log(STAGE, f"ffprobe: {tech}")
    frames = extract_frames(video, tech["duration"])
    vision = vision_qa(frames, sb)
    log(STAGE, f"Vision: {vision}")
    passed = tech["passed"] and vision.get("passed", True)
    report = {"passed": passed, "technical": tech, "vision": vision, "dry_run": is_dry_run()}
    save_json(WORK / "qa_report.json", report)

    # archivo unico en output/ + ficha con metadatos para publicar a mano o auditar
    OUTPUT.mkdir(exist_ok=True)
    dest = OUTPUT / env("OUTPUT_NAME", "test_video.mp4" if is_dry_run() else f"{dt.datetime.now():%Y%m%d_%H%M}_video.mp4")
    shutil.copyfile(video, dest)
    save_json(dest.with_suffix(".json"), {"title": sb.get("title"), "caption": caption_text(sb), "hashtags": sb.get("hashtags"),
                                          "topic": topic.get("topic"), "qa": report})
    log(STAGE, f"Video -> {dest}")

    if is_dry_run():
        log(STAGE, "DRY_RUN: sin publicar")
        return 0 if tech["passed"] else 2

    if not passed:
        telegram(f"❌ QA fallido: {sb.get('title')}\n{tech['checks']}\n{vision.get('issues')}")
        log(STAGE, "QA fallido: no se publica")
        return 2

    try:
        if env("UPLOAD_POST_API_KEY"):
            upload = upload_post(video, sb, cfg)
            log(STAGE, f"Upload-Post OK: {str(upload)[:300]}")
        else:  # gratis: APIs oficiales de YouTube e Instagram
            from publishers import publish_direct
            upload = publish_direct(video, sb)
            log(STAGE, f"Publicacion directa: {upload}")
        report["published"] = True
        save_json(WORK / "qa_report.json", report)
        append_history(sb, topic, report, True, upload)
        telegram(f"✅ Publicado: {sb.get('title')}\n⏱ {tech['duration']}s · QA {vision.get('score', '-')}/10\n\n{caption_text(sb)[:700]}", video)
        return 0
    except Exception as e:
        log(STAGE, f"Publicacion fallo: {e}")
        append_history(sb, topic, report, False, {"error": str(e)[:300]})
        telegram(f"⚠️ Error publicando '{sb.get('title')}': {str(e)[:500]}", video)
        return 3


if __name__ == "__main__":
    sys.exit(main())
