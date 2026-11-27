"""Etapa 1: encontrar el tema del video.

Prioridad:
  1. CUSTOM_TOPIC (variable de entorno)
  2. Apify (instagram-scraper): posts outlier (vistas >= outlier_threshold x mediana del canal)
  3. Temas de reserva en config/channels.json que no esten en history.json
Salida: work/topic.json
"""
from __future__ import annotations

import datetime as dt
import random
import statistics
import sys

import requests

from common import HISTORY, WORK, env, load_config, load_json, log, save_json

STAGE = "1_scout"
APIFY_ACTOR = "apify~instagram-scraper"
QUEUE = WORK / "topics_queue.json"


def _queue_match(topic_text: str) -> dict | None:
    q = load_json(QUEUE, None) or {}
    t_low = topic_text.strip().lower()
    for item in q.get("topics", []):
        if str(item.get("topic", "")).strip().lower() == t_low:
            return item
    return None


def used_topics() -> set[str]:
    hist = load_json(HISTORY, {"videos": []}) or {"videos": []}
    out = set()
    for v in hist.get("videos", []):
        for k in ("topic", "source_url"):
            if v.get(k):
                out.add(v[k].strip().lower())
    return out


def scout_apify(cfg: dict, token: str) -> dict | None:
    channels = [c["username"] for c in cfg.get("reference_channels", []) if c.get("platform") == "instagram"]
    if not channels:
        return None
    payload = {
        "directUrls": [f"https://www.instagram.com/{u}/" for u in channels],
        "resultsType": "posts",
        "resultsLimit": int(cfg.get("posts_per_channel", 20)),
        "addParentData": False,
    }
    url = f"https://api.apify.com/v2/acts/{APIFY_ACTOR}/run-sync-get-dataset-items"
    log(STAGE, f"Apify: analizando {len(channels)} canales...")
    r = requests.post(url, params={"token": token}, json=payload, timeout=600)
    r.raise_for_status()
    items = r.json()
    log(STAGE, f"Apify devolvio {len(items)} posts")

    max_age = dt.timedelta(days=int(cfg.get("max_post_age_days", 45)))
    now = dt.datetime.now(dt.timezone.utc)
    by_channel: dict[str, list[dict]] = {}
    for it in items:
        views = it.get("videoPlayCount") or it.get("videoViewCount") or 0
        likes = it.get("likesCount") or 0
        metric = views if views else likes * 30  # carruseles/fotos: aproximar por likes
        if not metric:
            continue
        owner = (it.get("ownerUsername") or "?").lower()
        ts = it.get("timestamp")
        age_ok = True
        if ts:
            try:
                age_ok = now - dt.datetime.fromisoformat(ts.replace("Z", "+00:00")) <= max_age
            except ValueError:
                pass
        by_channel.setdefault(owner, []).append({**it, "_metric": metric, "_recent": age_ok})

    threshold = float(cfg.get("outlier_threshold", 2.5))
    used = used_topics()
    candidates = []
    for owner, posts in by_channel.items():
        if len(posts) < 3:
            continue
        median = statistics.median(p["_metric"] for p in posts) or 1
        for p in posts:
            score = p["_metric"] / median
            caption = (p.get("caption") or "").strip()
            url_ = p.get("url") or ""
            if score < threshold or not p["_recent"] or not caption:
                continue
            if url_.lower() in used or caption.lower()[:120] in used:
                continue
            candidates.append({"score": round(score, 2), "owner": owner, "caption": caption, "url": url_,
                               "views": p["_metric"]})
    if not candidates:
        log(STAGE, "Sin outliers que superen el umbral")
        return None
    best = max(candidates, key=lambda c: c["score"])
    log(STAGE, f"Outlier: @{best['owner']} x{best['score']} ({best['views']} vistas)")
    first_line = best["caption"].split("\n")[0][:200]
    return {
        "topic": first_line,
        "source": "apify",
        "source_url": best["url"],
        "source_channel": best["owner"],
        "outlier_score": best["score"],
        "reference_caption": best["caption"][:1500],
        "candidates": sorted(candidates, key=lambda c: -c["score"])[:5],
    }


def main() -> int:
    cfg = load_config()
    language = cfg.get("language", "es")
    topic = None

    custom = env("CUSTOM_TOPIC")
    if custom:
        log(STAGE, f"CUSTOM_TOPIC: {custom}")
        topic = {"topic": custom, "source": "custom"}
        qhit = _queue_match(custom)
        if qhit:
            topic["queue_id"] = qhit["id"]
            if qhit.get("category"):
                topic["category"] = qhit["category"]
            if qhit.get("angle_hint"):
                topic["angle_hint"] = qhit["angle_hint"]
            if qhit.get("script_type"):
                topic["script_type"] = qhit["script_type"]
    elif env("APIFY_TOKEN"):
        try:
            topic = scout_apify(cfg, env("APIFY_TOKEN"))
        except Exception as e:
            log(STAGE, f"Apify fallo: {e}")

    if topic is None:
        used = used_topics()
        pool = [t for t in cfg.get("fallback_topics", []) if t.lower() not in used] or cfg.get("fallback_topics", [])
        if not pool:
            log(STAGE, "ERROR: no hay tema disponible")
            return 1
        topic = {"topic": random.choice(pool), "source": "fallback"}
        log(STAGE, f"Tema de reserva: {topic['topic']}")

    topic["language"] = language
    topic["created_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save_json(WORK / "topic.json", topic)
    log(STAGE, "OK -> work/topic.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
