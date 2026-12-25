"""Ruta 3D: si el siguiente tema tiene guion local (work/scripts/<id>.json), genera voz + job y lo manda a renderizar
al repo publico faceless-render (minutos gratis). Ese repo compone el video y llama a publish-external de aqui.

Escribe routed=1|0 en $GITHUB_OUTPUT. Con routed=0 el workflow sigue con el pipeline clasico (fotos).
Variables: RENDER_TOKEN (secret), RENDER_REPO (owner/repo), RENDER_3D (0 = apagado), FORCE_ID, NO3D, DRY_RUN.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, WORK, env, load_json, log, save_json  # noqa: E402
from run_batch import QUEUE, load_queue, pick_next_pending  # noqa: E402

STAGE = "route_3d"
STALE_H = 5


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def out(routed: int, qid: str = "") -> int:
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as f:
            f.write(f"routed={routed}\nqueue_id={qid}\n")
    return 0


def save_item(item: dict) -> None:
    q2 = load_queue()
    q2["topics"] = [item if t["id"] == item["id"] else t for t in q2["topics"]]
    save_json(QUEUE, q2)


def reset_stale(q: dict) -> None:
    changed = False
    for t in q["topics"]:
        if t.get("status") == "rendering":
            try:
                age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(t.get("rendering_at"))).total_seconds() / 3600
            except Exception:
                age = 99
            if age > STALE_H:
                log(STAGE, f"{t['id']} lleva {age:.1f} h renderizando: vuelve a pendiente (clasico)")
                t.update(status="pending", no3d=True)
                changed = True
    if changed:
        save_json(QUEUE, q)


def git(*args, cwd=None) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def push_dir(src: Path, repo_url: str, branch: str) -> None:
    git("init", "-q", cwd=src)
    git("checkout", "-q", "-b", "b", cwd=src)
    git("-c", "user.name=faceless-bot", "-c", "user.email=faceless-bot@users.noreply.github.com", "add", "-A", cwd=src)
    git("-c", "user.name=faceless-bot", "-c", "user.email=faceless-bot@users.noreply.github.com", "commit", "-qm", branch, cwd=src)
    git("push", "-q", repo_url, f"HEAD:refs/heads/{branch}", cwd=src)


def ready_item(q: dict) -> dict | None:
    """Shorts 3D ya renderizados y revisados: work/ready/<id>.json = {video_branch, voice_branch}. Salen antes que cualquier otro."""
    ids = {p.stem: p for p in (WORK / "ready").glob("*.json")}
    ts = [t for t in q["topics"] if t["id"] in ids and t.get("status") == "pending"]
    ts.sort(key=lambda t: load_json(ids[t["id"]], {}).get("order", 99))
    return {**ts[0], "_ready": load_json(ids[ts[0]["id"]], {})} if ts else None


def publish_ready(item: dict, token: str, render_repo: str) -> None:
    rd = item.pop("_ready")
    own = os.environ.get("GITHUB_REPOSITORY", "matheustescarolo-lab/faceless-factory")
    err = ""
    for tk in (token, os.environ.get("GITHUB_TOKEN", "")):      # el del repo de render y, si no alcanza, el de la propia corrida
        if not tk:
            continue
        r = requests.post(f"https://api.github.com/repos/{own}/actions/workflows/publish_external.yml/dispatches",
                          headers={"Authorization": f"Bearer {tk}", "Accept": "application/vnd.github+json"},
                          json={"ref": "main", "inputs": {"video_repo": render_repo, "video_branch": rd["video_branch"], "voice_branch": rd["voice_branch"], "queue_id": item["id"]}}, timeout=30)
        if r.status_code < 300:
            err = ""
            break
        err = f"dispatch publish {r.status_code}: {r.text[:200]}"
    if err:
        raise RuntimeError(err)
    item.update(status="rendering", rendering_at=now(), attempts=item.get("attempts", 0) + 1, render_job=rd["video_branch"])
    save_item(item)


def main() -> int:
    token = env("RENDER_TOKEN")
    render_repo = env("RENDER_REPO", "matheustescarolo-lab/faceless-render")
    if env("RENDER_3D", "1") == "0" or env("NO3D", "0") == "1":
        log(STAGE, "3D apagado para esta corrida")
        return out(0)
    if not token:
        log(STAGE, "sin RENDER_TOKEN: uso el pipeline clasico")
        return out(0)
    q = load_queue()
    reset_stale(q)
    q = load_queue()
    fid = env("FORCE_ID", "")
    rdy = ready_item(q) if not fid and env("DRY_RUN", "1") != "1" else None
    if rdy:
        try:
            publish_ready(rdy, token, render_repo)
            log(STAGE, f"\u2714 Short 3D ya revisado: {rdy['id']} -> publicar")
            return out(1, rdy["id"])
        except Exception as e:
            log(STAGE, f"no se pudo publicar el Short listo {rdy['id']}: {str(e)[:160]}; sigo con la cola")
    if not fid:   # formato corto (25/12/2026): sin un Short 3D listo, solo sale un guion corto o un avance del largo; si no hay, el turno se salta (1-2 al dia basta)
        ok = lambda t: t["id"].startswith("lt-") or str((load_json(WORK / "scripts" / f"{t['id']}.json", {}) or {}).get("format", "")) == "corto"
        q = {**q, "topics": [t for t in q["topics"] if t.get("status") != "pending" or ok(t)]}
        if not any(t.get("status") == "pending" for t in q["topics"]):
            log(STAGE, "no hay Shorts cortos listos: este turno se salta (no se publica uno largo)")
            return out(1)
    item = next((t for t in q["topics"] if t["id"] == fid), None) if fid else pick_next_pending(q)
    if not item:
        log(STAGE, "no hay temas pendientes")
        return out(0)
    qid = item["id"]
    if item.get("no3d") or not (WORK / "scripts" / f"{qid}.json").exists():
        log(STAGE, f"{qid}: sin guion local o marcado no3d -> clasico")
        return out(0)
    log(STAGE, f"▶ 3D: {item['topic']} ({qid})")
    py = sys.executable
    save_json(WORK / "topic.json", {"topic": item["topic"], "angle_hint": item.get("angle_hint", ""), "source": "queue", "queue_id": qid,
                                    "category": item.get("category", ""), "script_type": item.get("script_type", ""), "language": "es",
                                    "created_at": now()})
    for stale in ("storyboard.json", "props.json", "subs.json"):
        (WORK / stale).unlink(missing_ok=True)
    try:
        for stage in ("2_ideate_script.py", "2_9_direct_2d.py" if os.environ.get("RENDER_STYLE", "2d").lower() == "2d" else "2_8_direct_shots.py",
                      "2_95_question.py", "3_tts_subs.py", "build_job.py", "2_10_illustrate.py", "2_97_qa2d.py"):
            subprocess.run([py, f"pipeline/{stage}"], cwd=ROOT, check=True)
        run_id = os.environ.get("GITHUB_RUN_ID", str(int(time.time())))
        job_branch, voice_branch = f"job-{qid}-{run_id}", f"voice-{qid}-{run_id}"
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for f in ("job.json", "voice.wav"):
                (Path(a) / f).write_bytes((WORK / "job" / f).read_bytes())
            if (WORK / "job" / "img").exists():
                (Path(a) / "img").mkdir()
                for im in (WORK / "job" / "img").glob("*.png"):
                    (Path(a) / "img" / im.name).write_bytes(im.read_bytes())
            push_dir(Path(a), f"https://x-access-token:{token}@github.com/{render_repo}.git", job_branch)
            (Path(b) / "storyboard.json").write_bytes((WORK / "storyboard.json").read_bytes())
            own = os.environ.get("GITHUB_REPOSITORY", "matheustescarolo-lab/faceless-factory")
            own_token = os.environ.get("GITHUB_TOKEN") or token
            push_dir(Path(b), f"https://x-access-token:{own_token}@github.com/{own}.git", voice_branch)
        publish = "0" if env("DRY_RUN", "1") == "1" else "1"
        r = requests.post(f"https://api.github.com/repos/{render_repo}/actions/workflows/render.yml/dispatches",
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                          json={"ref": env("RENDER_REF", "main") or "main", "inputs": {"job_branch": job_branch, "voice_branch": voice_branch, "queue_id": qid,
                                                          "publish": publish}}, timeout=30)
        if r.status_code >= 300:
            raise RuntimeError(f"dispatch render {r.status_code}: {r.text[:200]}")
    except Exception as e:
        log(STAGE, f"✘ ruta 3D fallo ({str(e)[:200]}): sigo con el clasico")
        return out(0)
    if publish == "1":  # en prueba (DRY_RUN) el tema queda pendiente
        item.update(status="rendering", rendering_at=now(), attempts=item.get("attempts", 0) + 1, render_job=job_branch)
        save_item(item)
    log(STAGE, f"✔ mandado a render: {render_repo} {job_branch} (publicar={publish})")
    return out(1, qid)


if __name__ == "__main__":
    sys.exit(main())
