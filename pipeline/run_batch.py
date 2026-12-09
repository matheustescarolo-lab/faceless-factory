"""Produccion en lote desde work/topics_queue.json.

  python pipeline/run_batch.py                    # procesa 1 tema pendiente
  python pipeline/run_batch.py --limit 3          # hasta 3 temas
  python pipeline/run_batch.py --add "Tema" ...   # agrega temas a la cola
  python pipeline/run_batch.py --refill 8         # Gemini propone 8 temas nuevos (1 llamada)
  python pipeline/run_batch.py --auto-refill 10   # si hay < 6 pendientes, rellena 10 (1 llamada) y sigue
  python pipeline/run_batch.py --status           # resumen de la cola
  python pipeline/run_batch.py --retry-errors     # vuelve a 'pending' los temas con error

Publica solo si DRY_RUN=0 y hay credenciales (ver .env.example). Cada video queda en
output/<fecha>_<slug>.mp4 + .json (titulo, caption, hashtags, QA) y su log en output/logs/.
"""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import HISTORY, OUTPUT, ROOT, WORK, env, find_binary, gemini_generate, is_dry_run, load_json, log, parse_json_loose, save_json  # noqa: E402
from palettes import last_used_palette_id, pick_palette  # noqa: E402

STAGE = "batch"
QUEUE = WORK / "topics_queue.json"
LOCK = OUTPUT / ".batch.lock"
MAX_ATTEMPTS = 2
DEFAULT_REFILL_BELOW = 6

# Categorias rotativas 100% respaldadas por pipeline/data/market_annual.json y market_monthly.json
REFILL_CATEGORIES: list[tuple[str, str]] = [
    ("crisis_historicas", "Crisis históricas y recuperaciones del S&P 500 (1987, 1990, 2000-2002, 2008, 2020, 2022)"),
    ("oro_vs_mercado", "Oro vs S&P 500 o vs bonos del Tesoro a 3 meses (décadas perdidas del oro, 2002-2011, 2013, boom 2024-2025)"),
    ("interes_compuesto", "Interés compuesto y horizonte de tiempo en el S&P 500 (empezar antes vs después, 15/20/30/40 años)"),
    ("bonos_vs_acciones", "Bonos del Tesoro a 3 meses (ahorro bancario) vs S&P 500 en distintas épocas y tasas"),
    ("timing_mercado", "Timing del mercado: comprar en el pico vs en el valle vs esperar la caída perfecta (1987-2022)"),
    ("ahorro_periodico", "Aportes periódicos (mensuales o anuales) en S&P 500 vs banco vs oro en ventanas históricas desde 1985"),
    ("errores_inversionistas", "Errores clásicos y psicología del inversionista (vender en pánico, perseguir al ganador pasado, paralizarse)"),
    ("dividendos_reinvertidos", "El poder del S&P 500 con dividendos reinvertidos en décadas largas (90s, década perdida 2000-2009 y rebote)"),
    ("tasas_e_inflacion_2022", "Ciclos de tasas de interés (tasas casi cero en 2009-2015 y 2020-2021 vs ~5% en 2023-2025 y caída de 2022)"),
    ("comparativas_decadas", "Paradojas y '¿qué hubiera pasado si…?' comparando décadas o activos verificados (S&P 500, oro, banco)"),
]
VALID_CATEGORIES = {k for k, _ in REFILL_CATEGORIES}
NON_FINANCE_CATEGORIES = {"ciencia", "historia", "psicologia", "tecnologia", "economia", "salud", "negocios", "curiosidades"}
ALL_CATEGORIES = VALID_CATEGORIES | NON_FINANCE_CATEGORIES

# Rechaza temas que no se puedan demostrar con market_annual.json / market_monthly.json (1985-hoy)
FORBIDDEN_TOPIC_RE = re.compile(
    r"\b("
    r"bitcoin|btc|ethereum|eth|cripto\w*|crypto\w*|blockchain|nft|solana|dogecoin|"
    r"apple|tesla|nvidia|amazon|microsoft|netflix|google|alphabet|meta|berkshire|gamestop|acciones individuales|"
    r"bienes ra[ií]ces|inmuebles?|hipotecas?|alquiler(?:es)?|arrendamiento|propiedad(?:es)?|casa propia|departamentos?|"
    r"forex|divisas|d[oó]lar blue|peso mexicano|bonos a 10 a[ñn]os|"
    r"19(?:[0-7]\d|8[0-4])"
    r")\b",
    re.IGNORECASE,
)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def slug(text: str, n: int = 40) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:n].strip("-") or "video"


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", slug(text, 200))


def load_queue() -> dict:
    q = load_json(QUEUE, None) or {"topics": []}
    q.setdefault("topics", [])
    return q


def history_videos() -> list[dict]:
    return (load_json(HISTORY, {}) or {}).get("videos", [])


def dataset_summary() -> str:
    annual = load_json(ROOT / "pipeline" / "data" / "market_annual.json", {}) or {}
    monthly = load_json(ROOT / "pipeline" / "data" / "market_monthly.json", {}) or {}
    series = annual.get("series", {})
    crashes = annual.get("crash_events", {})
    years = [int(y) for s in series.values() for y in s.get("returns", {})]
    y_min, y_max = (min(years), max(years)) if years else (1985, 2025)
    last_month = monthly.get("last_month", f"{y_max}-12")
    s_desc = {k: v.get("desc", k) for k, v in series.items()}
    c_desc = {k: f"{v['label']} ({v['year']}, {v['drawdown_pct']}%)" for k, v in crashes.items()}
    return (
        f"- Series anuales ({y_min}-{y_max}) y mensuales (1985-01 a {last_month} para S&P 500 y T-Bill 3m): "
        f"{json.dumps(s_desc, ensure_ascii=False)}\n"
        f"- Eventos de caída verificados: {json.dumps(c_desc, ensure_ascii=False)}"
    )


def next_categories(q: dict, n: int) -> list[tuple[str, str]]:
    """Elige n categorías rotando por las menos usadas en la cola para forzar variedad."""
    counts = Counter(t.get("category") for t in q.get("topics", []) if t.get("category") in VALID_CATEGORIES)
    recent = [t.get("category") for t in q.get("topics", [])[-10:] if t.get("category") in VALID_CATEGORIES]
    # Penaliza ligeramente las usadas más recientemente para evitar repetir seguidas
    scores = {k: (counts[k], recent.count(k), idx) for idx, (k, _) in enumerate(REFILL_CATEGORIES)}
    order = sorted(REFILL_CATEGORIES, key=lambda pair: scores[pair[0]])
    return [order[i % len(order)] for i in range(n)]


def add_topics(q: dict, items: list[dict], *, enforce_dataset_rules: bool = False) -> int:
    seen_topics = {norm(t["topic"]) for t in q["topics"]}
    seen_angles = {norm(t.get("angle_hint", "")) for t in q["topics"] if len(norm(t.get("angle_hint", ""))) >= 16}
    for v in history_videos():
        for field in ("topic", "title"):
            val = norm(v.get(field) or "")
            if val:
                seen_topics.add(val)
    added = 0
    for it in items:
        topic = str(it.get("topic", "")).strip()
        angle = str(it.get("angle_hint", "")).strip()
        cat = str(it.get("category", "")).strip()
        nt, na = norm(topic), norm(angle)
        if len(topic) < 12 or nt in seen_topics or (len(na) >= 16 and na in seen_angles):
            continue
        if enforce_dataset_rules and FORBIDDEN_TOPIC_RE.search(f"{topic} {angle}"):
            log(STAGE, f"descartado fuera de dataset: {topic}")
            continue
        seen_topics.add(nt)
        if len(na) >= 16:
            seen_angles.add(na)
        entry = {
            "id": f"t{int(time.time() * 1000) % 10**10}{added}",
            "topic": topic,
            "angle_hint": angle,
            "status": "pending",
            "attempts": 0,
            "created_at": now(),
        }
        if cat in ALL_CATEGORIES:
            entry["category"] = cat
        if it.get("script_type"):
            entry["script_type"] = str(it["script_type"]).strip()
        q["topics"].append(entry)
        added += 1
    return added


def refill(q: dict, n: int) -> int:
    """Una sola llamada a Gemini para proponer n temas variados y 100% respaldados por los datasets."""
    cats = next_categories(q, n)
    cat_slots = "\n".join(f"  {i + 1}. [{k}] {desc}" for i, (k, desc) in enumerate(cats))
    existing_topics = list(dict.fromkeys(
        [t["topic"] for t in q["topics"]]
        + [v.get("topic") or "" for v in history_videos()]
        + [v.get("title") or "" for v in history_videos()]
    ))
    existing_topics = [x for x in existing_topics if x][-120:]
    existing_angles = [t.get("angle_hint", "") for t in q["topics"] if t.get("angle_hint")][-80:]
    prompt = f"""Propón exactamente {n} temas NUEVOS y MUY VARIADOS para Shorts/Reels de finanzas en español latino (50-60 s).

REGLA CLAVE DE DATOS (obligatoria):
TODOS los temas deben poder demostrarse SOLO con los datos reales de nuestros datasets locales:
{dataset_summary()}

PROHIBIDO proponer temas de: criptomonedas/Bitcoin, acciones individuales (Apple, Tesla, Nvidia, etc.), bienes raíces/vivienda/hipotecas, bonos a 10 años, inflación IPC/CPI suelta o precios cotidianos (cafés, salarios), ni fechas anteriores a 1985.

CATEGORÍAS A CUBRIR (1 tema por cada línea, en ese orden exacto):
{cat_slots}

VARIEDAD DE FORMATO: alterna entre caso de estudio con protagonista, comparativa directa (A vs B), "¿qué hubiera pasado si…?", paradoja contraintuitiva y duelo entre décadas. Nunca repitas la misma fórmula dos veces seguidas.

NO REPITAS NI PARAFRASEES ninguno de estos temas ya usados o en cola:
{json.dumps(existing_topics, ensure_ascii=False)}

NO REPITAS tampoco estos ángulos ya usados:
{json.dumps(existing_angles, ensure_ascii=False)}

Devuelve SOLO JSON (lista de {n} objetos):
[{{"category": "clave_de_categoria", "topic": "titulo concreto del tema", "angle_hint": "gancho o paradoja en una frase basada en los datos reales"}}]"""
    items = parse_json_loose(gemini_generate(prompt, temperature=0.95))
    raw_list = items if isinstance(items, list) else items.get("topics", [])
    return add_topics(q, raw_list, enforce_dataset_rules=True)


def pick_next_pending(q: dict) -> dict | None:
    """Toma el siguiente pendiente evitando >2 seguidos de la misma categoría y sin repetir paleta."""
    pending = [t for t in q["topics"] if t["status"] == "pending"]
    if not pending:
        return None
    prio = [t for t in pending if t.get("priority")]
    if prio:  # temas marcados a mano para salir primero
        return prio[0]
    done_with_cat = [t for t in q["topics"] if t["status"] == "done" and t.get("category")]
    last_cat = done_with_cat[-1]["category"] if done_with_cat else None
    last2_same = len(done_with_cat) >= 2 and done_with_cat[-1]["category"] == done_with_cat[-2]["category"]
    last_pal = last_used_palette_id()

    def pal_id(t: dict) -> str:
        return pick_palette(str(t.get("id") or t["topic"]), t["topic"], prev_palette_id=None, category=t.get("category", ""))["id"]

    if last_cat or last_pal:
        for t in pending:
            cat = t.get("category")
            cat_ok = (not last_cat) or (cat != last_cat) if last2_same else (not last_cat or cat != last_cat)
            pal_ok = not last_pal or pal_id(t) != last_pal
            if cat_ok and pal_ok:
                return t
        for t in pending:
            if (not last2_same or t.get("category") != last_cat) and (not last_pal or pal_id(t) != last_pal):
                return t
        if last_cat:
            for t in pending:
                if t.get("category") != last_cat:
                    return t
    return pending[0]


def acquire_lock() -> bool:
    OUTPUT.mkdir(exist_ok=True)
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 3 * 3600:
        log(STAGE, f"otro lote en curso ({LOCK}); salgo")
        return False
    LOCK.write_text(str(os.getpid()))
    return True


def run_stage(name: str, cmd: list[str], envd: dict, logf) -> None:
    logf.write(f"\n===== {name} {now()} =====\n")
    logf.flush()
    t0 = time.time()
    res = subprocess.run(cmd, cwd=ROOT, env=envd, stdout=logf, stderr=subprocess.STDOUT)
    logf.write(f"----- {name}: exit {res.returncode} ({time.time() - t0:.1f}s)\n")
    logf.flush()
    if res.returncode != 0:
        logf.flush()
        try:  # muestra el final del log en la consola (visible en GitHub Actions)
            tail = Path(logf.name).read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
            print("\n".join(f"    | {l}" for l in tail), flush=True)
        except Exception:
            pass
        raise RuntimeError(f"{name} exit {res.returncode}")


def produce(item: dict) -> dict:
    py = sys.executable
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    name = f"{stamp}_{slug(item['topic'])}"
    (OUTPUT / "logs").mkdir(parents=True, exist_ok=True)
    envd = os.environ.copy()
    envd.update({"PYTHONIOENCODING": "utf-8", "OUTPUT_NAME": f"{name}.mp4"})
    extra = {str(Path(find_binary(b)).parent) for b in ("ffmpeg", "node")}
    envd["PATH"] = os.pathsep.join(list(extra) + [envd.get("PATH", "")])
    save_json(WORK / "topic.json", {"topic": item["topic"], "angle_hint": item.get("angle_hint", ""), "source": "queue",
                                    "queue_id": item["id"], "category": item.get("category", ""),
                                    "script_type": item.get("script_type", ""), "language": "es", "created_at": now()})
    for stale in ("storyboard.json", "props.json", "final.mp4", "qa_report.json"):
        (WORK / stale).unlink(missing_ok=True)
    log_path = OUTPUT / "logs" / f"{name}.log"
    with open(log_path, "w", encoding="utf-8") as logf:
        run_stage("2_ideate_script", [py, "pipeline/2_ideate_script.py"], envd, logf)
        sb = load_json(WORK / "storyboard.json", {})
        fallback_topic = norm(item["topic"]).startswith(norm("El inversionista que compró el S&P 500 justo antes de cada crash"))
        if sb.get("fallback") and env("ALLOW_FALLBACK_SCRIPT", "0") != "1" and not fallback_topic:
            raise RuntimeError("Gemini no genero guion (sin clave/cuota): no se produce un video de reserva repetido")
        run_stage("2_95_question", [py, "pipeline/2_95_question.py"], envd, logf)
        run_stage("2_5_generate_visuals", [py, "pipeline/2_5_generate_visuals.py"], envd, logf)
        run_stage("3_tts_subs", [py, "pipeline/3_tts_subs.py"], envd, logf)
        run_stage("render", [find_binary("node"), "renderer/render.mjs"], envd, logf)
        run_stage("4_qa_publish", [py, "pipeline/4_qa_publish.py"], envd, logf)
    sb = load_json(WORK / "storyboard.json", {})
    qa = load_json(WORK / "qa_report.json", {})
    return {"output": f"output/{name}.mp4", "log": str(log_path.relative_to(ROOT)), "title": sb.get("title"),
            "duration": qa.get("technical", {}).get("duration"), "published": qa.get("published", False)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1)
    ap.add_argument("--add", nargs="+")
    ap.add_argument("--refill", type=int, default=0)
    ap.add_argument("--auto-refill", type=int, default=0)
    ap.add_argument("--refill-below", type=int, default=DEFAULT_REFILL_BELOW)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--force-id", default="", help="produce este tema aunque no sea el siguiente (p. ej. respaldo si fallo el 3D)")
    a = ap.parse_args()

    q = load_queue()
    modified = False
    if a.add:
        log(STAGE, f"agregados {add_topics(q, [{'topic': t} for t in a.add])} temas")
        modified = True
    if a.retry_errors:
        for t in q["topics"]:
            if t["status"] == "error":
                t.update(status="pending", attempts=0)
        modified = True
    if a.refill:
        log(STAGE, f"Gemini agrego {refill(q, a.refill)} temas")
        modified = True
    if modified:
        save_json(QUEUE, q)

    counts = {s: sum(t["status"] == s for t in q["topics"]) for s in ("pending", "done", "error", "running")}
    if a.status or a.add or a.refill or a.retry_errors:
        log(STAGE, f"cola: {counts}")
        for t in q["topics"]:
            if t["status"] != "done":
                cat = f"({t['category']}) " if t.get("category") else ""
                log(STAGE, f"  [{t['status']}] {cat}{t['topic']}" + (f"  <- {t.get('error')}" if t.get("error") else ""))
        return 0  # las opciones de gestion no producen videos; corre sin ellas para producir

    if not acquire_lock():
        return 1
    try:
        done = 0
        refilled = False
        for _ in range(a.limit):
            q = load_queue()
            pending_count = sum(t["status"] == "pending" for t in q["topics"])
            if a.auto_refill and not refilled and pending_count < a.refill_below:
                refilled = True
                try:
                    added = refill(q, a.auto_refill)
                    log(STAGE, f"cola baja ({pending_count} < {a.refill_below} pendientes): Gemini agrega {added} temas")
                    save_json(QUEUE, q)
                except Exception as e:
                    log(STAGE, f"refill fallo: {str(e)[:200]}")
            forced = next((t for t in q["topics"] if t["id"] == a.force_id and t["status"] != "done"), None) if a.force_id else None
            if a.force_id and not done and forced is None:
                log(STAGE, f"--force-id {a.force_id}: no existe o ya esta publicado")
            item = forced if (a.force_id and not done) else pick_next_pending(q)
            if item is None:
                log(STAGE, "no hay temas pendientes")
                break
            item.update(status="running", started_at=now(), attempts=item.get("attempts", 0) + 1)
            save_json(QUEUE, q)
            log(STAGE, f"▶ {item['topic']} (intento {item['attempts']}, DRY_RUN={int(is_dry_run())})")
            try:
                result = produce(item)
                item.update(status="done", finished_at=now(), error=None, **result)
                done += 1
                log(STAGE, f"✔ {result['output']} ({result['duration']} s)")
            except Exception as e:
                item.update(status="error" if item["attempts"] >= MAX_ATTEMPTS else "pending", error=str(e)[:300], finished_at=now())
                log(STAGE, f"✘ {item['topic']}: {e} (ver output/logs/)")
            q2 = load_queue()  # fusionar por si se agregaron temas mientras tanto
            q2["topics"] = [item if t["id"] == item["id"] else t for t in q2["topics"]]
            save_json(QUEUE, q2)
        log(STAGE, f"lote terminado: {done} video(s)")
        return 0 if done or a.limit == 0 else 2
    finally:
        LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
