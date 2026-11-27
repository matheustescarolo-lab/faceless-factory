"""Produccion en lote desde work/topics_queue.json.

  python pipeline/run_batch.py                    # procesa 1 tema pendiente
  python pipeline/run_batch.py --limit 3          # hasta 3 temas
  python pipeline/run_batch.py --add "Tema" ...   # agrega temas a la cola
  python pipeline/run_batch.py --refill 8         # Gemini propone 8 temas nuevos (1 llamada)
  python pipeline/run_batch.py --auto-refill 5    # si la cola esta vacia, rellena 5 y sigue
  python pipeline/run_batch.py --status           # resumen de la cola
  python pipeline/run_batch.py --retry-errors     # vuelve a 'pending' los temas con error

Publica solo si DRY_RUN=0 y hay credenciales (ver .env.example). Cada video queda en
output/<fecha>_<slug>.mp4 + .json (titulo, caption, hashtags, QA) y su log en output/logs/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUTPUT, ROOT, WORK, env, find_binary, gemini_generate, is_dry_run, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "batch"
QUEUE = WORK / "topics_queue.json"
LOCK = OUTPUT / ".batch.lock"
MAX_ATTEMPTS = 2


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


def add_topics(q: dict, items: list[dict]) -> int:
    seen = {norm(t["topic"]) for t in q["topics"]}
    seen |= {norm(v.get("topic") or "") for v in (load_json(ROOT / "data" / "history.json", {}) or {}).get("videos", [])}
    added = 0
    for it in items:
        topic = str(it.get("topic", "")).strip()
        if len(topic) < 12 or norm(topic) in seen:
            continue
        seen.add(norm(topic))
        q["topics"].append({"id": f"t{int(time.time() * 1000) % 10**10}{added}", "topic": topic,
                            "angle_hint": str(it.get("angle_hint", "")).strip(), "status": "pending",
                            "attempts": 0, "created_at": now()})
        added += 1
    return added


def refill(q: dict, n: int) -> int:
    """Una sola llamada a Gemini para proponer temas nuevos y variados."""
    existing = [t["topic"] for t in q["topics"]][-60:]
    prompt = f"""Propón {n} temas NUEVOS para Reels de finanzas en español latino (50-60 s, caso de estudio concreto o paradoja con datos).
Variedad: bolsa (S&P 500), oro, ahorro bancario/inflación, interés compuesto, errores de inversionistas, historia de crisis, psicología del dinero.
Prioriza temas que se puedan demostrar con rendimientos anuales del S&P 500, bonos del Tesoro a 3 meses u oro (1985-hoy).
No repitas ni parafrasees estos: {existing}
Devuelve SOLO JSON: [{{"topic": "titulo del tema", "angle_hint": "gancho/paradoja en una frase"}}]"""
    items = parse_json_loose(gemini_generate(prompt, temperature=1.0))
    return add_topics(q, items if isinstance(items, list) else items.get("topics", []))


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
                                    "queue_id": item["id"], "language": "es", "created_at": now()})
    for stale in ("storyboard.json", "props.json", "final.mp4", "qa_report.json"):
        (WORK / stale).unlink(missing_ok=True)
    log_path = OUTPUT / "logs" / f"{name}.log"
    with open(log_path, "w", encoding="utf-8") as logf:
        run_stage("2_ideate_script", [py, "pipeline/2_ideate_script.py"], envd, logf)
        sb = load_json(WORK / "storyboard.json", {})
        fallback_topic = norm(item["topic"]).startswith(norm("El inversionista que compró el S&P 500 justo antes de cada crash"))
        if sb.get("fallback") and env("ALLOW_FALLBACK_SCRIPT", "0") != "1" and not fallback_topic:
            raise RuntimeError("Gemini no genero guion (sin clave/cuota): no se produce un video de reserva repetido")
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
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--retry-errors", action="store_true")
    a = ap.parse_args()

    q = load_queue()
    if a.add:
        log(STAGE, f"agregados {add_topics(q, [{'topic': t} for t in a.add])} temas")
    if a.retry_errors:
        for t in q["topics"]:
            if t["status"] == "error":
                t.update(status="pending", attempts=0)
    if a.refill:
        log(STAGE, f"Gemini agrego {refill(q, a.refill)} temas")
    save_json(QUEUE, q)

    counts = {s: sum(t["status"] == s for t in q["topics"]) for s in ("pending", "done", "error", "running")}
    if a.status or a.add or a.refill or a.retry_errors:
        log(STAGE, f"cola: {counts}")
        for t in q["topics"]:
            if t["status"] != "done":
                log(STAGE, f"  [{t['status']}] {t['topic']}" + (f"  <- {t.get('error')}" if t.get("error") else ""))
        return 0  # las opciones de gestion no producen videos; corre sin ellas para producir

    if not acquire_lock():
        return 1
    try:
        done = 0
        for _ in range(a.limit):
            q = load_queue()
            item = next((t for t in q["topics"] if t["status"] == "pending"), None)
            if item is None and a.auto_refill:
                try:
                    log(STAGE, f"cola vacia: Gemini agrega {refill(q, a.auto_refill)} temas")
                    save_json(QUEUE, q)
                    item = next((t for t in q["topics"] if t["status"] == "pending"), None)
                except Exception as e:
                    log(STAGE, f"refill fallo: {str(e)[:200]}")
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
