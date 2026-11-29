"""Cola resumible de produccion de 300 imagenes realistas 3D con Cloudflare Workers AI.

Genera imagenes especificas guion por guion SOLO para temas `pending` (nunca gasta tokens
en videos ya producidos), las deja en `work/library_staging/` y crea hojas de contacto
etiquetadas en `work/qa/review_sheet_*.jpg` para revision visual antes de aprobarlas e
integrarlas a `renderer/public/library/index.json` con enlace directo `script_id` + `scene_id`.

Uso:
  .venv\\Scripts\\python scripts\\generate_library_cloudflare.py --build-queue --target 300 --use-gemini
  .venv\\Scripts\\python scripts\\generate_library_cloudflare.py --status
  .venv\\Scripts\\python scripts\\generate_library_cloudflare.py --run
  .venv\\Scripts\\python scripts\\generate_library_cloudflare.py --approve-all
  .venv\\Scripts\\python scripts\\generate_library_cloudflare.py --reject seed06_s1 nf03_s4
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import shutil
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

from common import RENDERER, WORK, gemini_generate, load_json, parse_json_loose, save_json  # noqa: E402

spec = importlib.util.spec_from_file_location("visuals_stage", ROOT / "pipeline" / "2_5_generate_visuals.py")
vis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vis)

QUEUE_PATH = WORK / "image_gen_queue.json"
STAGING_DIR = WORK / "library_staging"
QA_DIR = WORK / "qa"
SCRIPTS_DIR = WORK / "scripts"
TOPICS_QUEUE = WORK / "topics_queue.json"
HISTORY_PATH = ROOT / "data" / "history.json"
LIBRARY_DIR = RENDERER / "public" / "library"
LIBRARY_INDEX = LIBRARY_DIR / "index.json"

OUT_W, OUT_H = 768, 1344  # 9:16 vertical nitido y ligero en WebP


def _resize_cover(img: Image.Image, w: int = OUT_W, h: int = OUT_H) -> Image.Image:
    img = img.convert("RGB")
    s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l, t = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((l, t, l + w, t + h))


def _load_existing_script_coverage() -> set[str]:
    """Devuelve IDs de guiones que ya tienen imagenes dedicadas en library/index.json o ya fueron producidos."""
    covered: set[str] = set()
    idx = load_json(LIBRARY_INDEX, {}) or {}
    for img in idx.get("images", []):
        sid = str(img.get("script_id") or "").strip()
        if sid:
            covered.add(sid)
        fn = str(img.get("file") or "")
        m = re.search(r"_(cr\d+|nf\d+|seed\d+)_", fn)
        if m:
            covered.add(m.group(1))
    return covered


def _enrich_prompts_with_gemini(script_batch: list[dict]) -> dict[str, str]:
    """Genera prompts visuales en ingles, realistas, de un solo sujeto y sin texto para un lote de guiones."""
    compact = []
    for sc_pkg in script_batch:
        compact.append({
            "script_id": sc_pkg["script_id"],
            "topic": sc_pkg["topic"],
            "category": sc_pkg["category"],
            "scenes": [
                {
                    "item_id": it["id"],
                    "headline": it["headline"],
                    "narration": it["narration"],
                    "tags": it["tags"],
                }
                for it in sc_pkg["items"]
            ],
        })
    prompt = f"""You are a 3D visual art director writing image-generation subjects in ENGLISH for vertical 9:16 YouTube Shorts.

STRICT RULES FOR EVERY SCENE:
1. PHYSICAL REALISM: Describe ONE clear, concrete, physically believable 3D subject or realistic scene directly illustrating what the narration talks about. NEVER combine contradictory objects (e.g., if the narration talks about an engine/fuel, show ONLY a clean realistic 3D engine on a studio pedestal — NOT an engine fused on top of a car!).
2. ZERO TEXT RULE: NEVER include quotes, spoken sentences, labels, signs, captions, numbers, or instructions to write text. Describe PURELY visual physical objects, lighting, materials, and camera angle.
3. VARIETY WITHIN EACH SCRIPT: Every scene of the same script must have a distinct visual composition, camera angle, or concrete subject so consecutive scenes never look identical.
4. Keep each subject concise (18-38 English words), concrete, vivid, and unmistakable in 1 second.

Scripts to illustrate:
{json.dumps(compact, ensure_ascii=False)}

Return ONLY valid JSON mapping each "item_id" to its English visual subject string:
{{"seed06_s1": "...", "seed06_s2": "..."}}"""

    raw = parse_json_loose(gemini_generate(prompt, temperature=0.45))
    out: dict[str, str] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            txt = re.sub(r"[¿?¡!\"'«»]", "", str(v or "")).strip()
            if len(txt) >= 15:
                out[str(k)] = txt
    return out


def build_queue(target: int = 300, use_gemini: bool = False, include_covered: bool = False) -> dict:
    tq = load_json(TOPICS_QUEUE, {}) or {}
    topics = tq.get("topics", tq.get("queue", [])) if isinstance(tq, dict) else tq
    pending = [t for t in topics if str(t.get("status") or "").lower() == "pending"]
    covered = set() if include_covered else _load_existing_script_coverage()

    existing_q = load_json(QUEUE_PATH, None)
    existing_by_id = {it["id"]: it for it in (existing_q.get("items", []) if isinstance(existing_q, dict) else [])}

    scripts_selected: list[dict] = []
    total_items = 0
    for t in pending:
        sid = str(t.get("id") or t.get("queue_id") or "").strip()
        if not sid or sid in covered:
            continue
        sp = SCRIPTS_DIR / f"{sid}.json"
        if not sp.exists():
            continue
        raw_script = load_json(sp, None)
        if not raw_script or not isinstance(raw_script.get("scenes"), list):
            continue

        # Asigna scene_id identico a normalize() de pipeline/2_ideate_script.py (s1, s2, ...)
        sc_items = []
        scene_num = 0
        for s in raw_script["scenes"][:15]:
            narr = str(s.get("narration") or "").strip()
            if not narr:
                continue
            scene_num += 1
            if s.get("visual_mode") != "ai_3d_scene":
                continue
            scene_id = f"s{scene_num}"
            item_id = f"{sid}_{scene_id}"
            if item_id in existing_by_id:
                sc_items.append(existing_by_id[item_id])
                continue
            subject = vis._focused_scene_subject(s, raw_script)
            sc_items.append({
                "id": item_id,
                "script_id": sid,
                "scene_id": scene_id,
                "topic": str(raw_script.get("topic") or t.get("topic") or ""),
                "category": str(raw_script.get("category") or t.get("category") or "general").lower(),
                "headline": str(s.get("headline") or "").upper(),
                "narration": narr,
                "tags": [str(x).strip().lower() for x in (s.get("visual_tags") or []) if str(x).strip()][:8],
                "mood": "tense" if s.get("sfx") == "impact" else "warm",
                "subject_en": subject,
                "prompt_source": "local_rules",
                "status": "pending",
                "attempt": 0,
            })

        if not sc_items:
            continue
        scripts_selected.append({
            "script_id": sid,
            "topic": str(raw_script.get("topic") or t.get("topic") or ""),
            "category": str(raw_script.get("category") or t.get("category") or "general").lower(),
            "count": len(sc_items),
            "items": sc_items,
        })
        total_items += len(sc_items)
        if total_items >= target:
            break

    # Opcional: enriquecer prompts con Gemini en lotes de 6 guiones (~5 llamadas totales para 300 imagenes)
    if use_gemini:
        need_enrich = [
            pkg for pkg in scripts_selected
            if any(it.get("prompt_source") != "gemini" and it.get("status") == "pending" for it in pkg["items"])
        ]
        batch_size = 6
        for i in range(0, len(need_enrich), batch_size):
            batch = need_enrich[i:i + batch_size]
            ids_str = ", ".join(p["script_id"] for p in batch)
            print(f"[queue] enriqueciendo prompts con Gemini lote {i // batch_size + 1}: {ids_str} ...", flush=True)
            try:
                mapping = _enrich_prompts_with_gemini(batch)
                hits = 0
                for pkg in batch:
                    for it in pkg["items"]:
                        if it["id"] in mapping and it.get("status") == "pending":
                            it["subject_en"] = mapping[it["id"]]
                            it["prompt_source"] = "gemini"
                            hits += 1
                print(f"[queue]   -> {hits} prompts personalizados OK", flush=True)
            except Exception as exc:
                print(f"[queue]   -> aviso Gemini fallo ({str(exc)[:140]}); conservo reglas locales", flush=True)

    flat_items = [it for pkg in scripts_selected for it in pkg["items"]]
    queue_obj = {
        "version": 1,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "target": target,
        "total_items": len(flat_items),
        "scripts_count": len(scripts_selected),
        "scripts": [
            {"script_id": p["script_id"], "category": p["category"], "count": p["count"], "topic": p["topic"]}
            for p in scripts_selected
        ],
        "items": flat_items,
    }
    save_json(QUEUE_PATH, queue_obj)
    print(f"[queue] OK -> {QUEUE_PATH} ({len(flat_items)} imagenes en {len(scripts_selected)} guiones pending)")
    return queue_obj


def build_review_sheets(per_sheet: int = 16) -> list[Path]:
    q = load_json(QUEUE_PATH, None)
    if not q:
        return []
    staged = [
        it for it in q.get("items", [])
        if it.get("status") == "staged" and (STAGING_DIR / f"{it['id']}.webp").exists()
    ]
    QA_DIR.mkdir(parents=True, exist_ok=True)
    for old in QA_DIR.glob("review_sheet_*.jpg"):
        old.unlink(missing_ok=True)
    if not staged:
        return []

    cols, rows = 4, 4
    tw, th, bar = 240, 420, 32
    sheets: list[Path] = []
    for s_idx in range(0, len(staged), per_sheet):
        chunk = staged[s_idx:s_idx + per_sheet]
        sheet = Image.new("RGB", (cols * tw, rows * (th + bar)), (22, 24, 30))
        draw = ImageDraw.Draw(sheet)
        for i, it in enumerate(chunk):
            c, r = i % cols, i // cols
            x0, y0 = c * tw, r * (th + bar)
            im = Image.open(STAGING_DIR / f"{it['id']}.webp").convert("RGB").resize((tw, th), Image.LANCZOS)
            sheet.paste(im, (x0, y0 + bar))
            draw.rectangle([x0, y0, x0 + tw - 1, y0 + bar - 1], fill=(15, 20, 30))
            label = f"{it['id']} | {it.get('headline', '')[:18]}"
            draw.text((x0 + 6, y0 + 9), label, fill=(250, 220, 110))
        out = QA_DIR / f"review_sheet_{len(sheets) + 1:02d}.jpg"
        sheet.save(out, quality=88)
        sheets.append(out)
    print(f"[review] {len(sheets)} hoja(s) de revision generadas para {len(staged)} imagenes en staging -> {QA_DIR}")
    return sheets


def run_batch(limit: int = 0) -> int:
    q = load_json(QUEUE_PATH, None)
    if not q:
        print("[run] ERROR: no existe work/image_gen_queue.json. Corre --build-queue primero.")
        return 1
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    pending = [it for it in q.get("items", []) if it.get("status") == "pending"]
    if not pending:
        print("[run] No quedan imagenes pending en la cola.")
        build_review_sheets()
        return 0

    if limit > 0:
        pending = pending[:limit]

    made = 0
    quota_hit = False
    for it in pending:
        prompt = f"{it['subject_en']}. {vis.STYLE}"
        seed_hex = hashlib.md5(f"{it['id']}|{it.get('attempt', 0)}|{vis.STYLE_VERSION}".encode()).hexdigest()[:8]
        seed = int(seed_hex, 16) % 1_000_000
        try:
            img, model = vis.cloudflare_render(prompt, seed)
            out_path = STAGING_DIR / f"{it['id']}.webp"
            _resize_cover(img).save(out_path, format="WEBP", quality=88, method=6)
            it["status"] = "staged"
            it["model"] = model
            it["staged_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            it["bytes"] = out_path.stat().st_size
            made += 1
            save_json(QUEUE_PATH, q)
            print(f"[run] ({made}/{len(pending)}) OK {it['id']} [{it['headline']}] -> {model} ({out_path.stat().st_size // 1024} KB)", flush=True)
            time.sleep(0.25)
        except vis.CloudflareQuotaError as exc:
            quota_hit = True
            print(f"[run] CUOTA DIARIA ALCANZADA tras {made} imagenes hoy ({str(exc)[:140]}). Se reanudara manana a las 00:00 UTC.", flush=True)
            break
        except Exception as exc:
            it["last_error"] = str(exc)[:200]
            it["attempt"] = int(it.get("attempt", 0)) + 1
            save_json(QUEUE_PATH, q)
            print(f"[run] ERROR en {it['id']}: {str(exc)[:160]}", flush=True)

    sheets = build_review_sheets()
    print(f"[run] Resumen: {made} generadas hoy | cuota_agotada={quota_hit} | hojas={len(sheets)}")
    return 0


def approve_items(item_ids: list[str] | None = None, approve_all: bool = False) -> int:
    q = load_json(QUEUE_PATH, None)
    if not q:
        print("[approve] ERROR: falta work/image_gen_queue.json")
        return 1
    idx = load_json(LIBRARY_INDEX, {"version": 1, "style": "realistic_3d", "count": 0, "images": []})
    images = idx.get("images", [])
    by_id = {x.get("id"): x for x in images}

    targets = set(item_ids or [])
    approved = 0
    for it in q.get("items", []):
        if it.get("status") != "staged":
            continue
        if not approve_all and it["id"] not in targets:
            continue
        src = STAGING_DIR / f"{it['id']}.webp"
        if not src.exists():
            continue
        fn = f"cf_{it['id']}.webp"
        dst = LIBRARY_DIR / fn
        shutil.copy2(src, dst)
        src.unlink(missing_ok=True)

        lib_id = f"cf_{it['id']}"
        entry = {
            "id": lib_id,
            "file": fn,
            "path": f"library/{fn}",
            "script_id": it["script_id"],
            "scene_id": it["scene_id"],
            "cluster": it.get("category") or "general",
            "mood": it.get("mood") or "warm",
            "tags": list(dict.fromkeys((it.get("tags") or []) + [it["script_id"], it.get("category") or "general"])),
            "width": OUT_W,
            "height": OUT_H,
            "bytes": dst.stat().st_size,
            "style": "realistic_3d",
            "source_model": it.get("model", ""),
        }
        if lib_id in by_id:
            by_id[lib_id].update(entry)
        else:
            images.append(entry)
            by_id[lib_id] = entry

        it["status"] = "approved"
        it["library_file"] = fn
        it["approved_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        approved += 1

    idx["images"] = images
    idx["count"] = len(images)
    save_json(LIBRARY_INDEX, idx)
    save_json(QUEUE_PATH, q)
    build_review_sheets()
    print(f"[approve] OK ✅ {approved} imagenes aprobadas y registradas en library/index.json (total biblioteca={len(images)})")
    return 0


def reject_items(item_ids: list[str], note: str = "") -> int:
    q = load_json(QUEUE_PATH, None)
    if not q:
        return 1
    targets = set(item_ids)
    rejected = 0
    for it in q.get("items", []):
        if it["id"] in targets:
            (STAGING_DIR / f"{it['id']}.webp").unlink(missing_ok=True)
            it["status"] = "pending"
            it["attempt"] = int(it.get("attempt", 0)) + 1
            if note:
                it["subject_en"] = f"{it['subject_en']}. Adjustment: {note}"
            rejected += 1
    save_json(QUEUE_PATH, q)
    build_review_sheets()
    print(f"[reject] {rejected} imagenes devueltas a pending para regenerar.")
    return 0


def print_status() -> int:
    q = load_json(QUEUE_PATH, None)
    if not q:
        print("[status] No existe work/image_gen_queue.json todavia.")
        return 0
    counts: dict[str, int] = {}
    for it in q.get("items", []):
        st = it.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1
    print(f"[status] Cola: {q.get('total_items', 0)} imagenes en {q.get('scripts_count', 0)} guiones | {counts}")
    for sc in q.get("scripts", [])[:15]:
        sc_items = [it for it in q["items"] if it["script_id"] == sc["script_id"]]
        ok = sum(1 for x in sc_items if x.get("status") == "approved")
        stg = sum(1 for x in sc_items if x.get("status") == "staged")
        print(f"  {sc['script_id']:8s} | {ok:2d} aprobadas, {stg:2d} en revision, {len(sc_items) - ok - stg:2d} pendientes | {sc['topic'][:52]}")
    if len(q.get("scripts", [])) > 15:
        print(f"  ... y {len(q['scripts']) - 15} guiones mas en cola.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-queue", action="store_true")
    ap.add_argument("--target", type=int, default=300)
    ap.add_argument("--use-gemini", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sheets", action="store_true")
    ap.add_argument("--approve-all", action="store_true")
    ap.add_argument("--approve", nargs="+", default=[])
    ap.add_argument("--reject", nargs="+", default=[])
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    if args.build_queue:
        build_queue(target=args.target, use_gemini=args.use_gemini)
        return 0
    if args.status:
        return print_status()
    if args.run:
        return run_batch(limit=args.limit)
    if args.sheets:
        build_review_sheets()
        return 0
    if args.approve_all:
        return approve_items(approve_all=True)
    if args.approve:
        return approve_items(item_ids=args.approve)
    if args.reject:
        return reject_items(item_ids=args.reject, note=args.note)
    return print_status()


if __name__ == "__main__":
    sys.exit(main())
