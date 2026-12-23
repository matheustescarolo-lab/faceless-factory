"""Guarda historial, cola e Instagram pendiente SIN chocar con otra corrida que haya guardado mientras se publicaba.
En vez de fusionar texto (daba conflicto y se perdia el registro: riesgo de publicar dos veces), toma lo ultimo de main y le vuelve a aplicar solo lo propio.
Uso (solo en GitHub Actions, descarta el arbol local): python scripts/save_state.py <queue_id> "<mensaje>" """
import json
import subprocess
import sys
import time

qid, msg = sys.argv[1], sys.argv[2]
BR = "main"
H, Q, P = "data/history.json", "work/topics_queue.json", "data/ig_pending.json"


def git(*a, check=True):
    return subprocess.run(["git", *a], check=check, capture_output=True, text=True)


def load(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except FileNotFoundError:
        return {}


def base(p):
    r = git("show", f"{BASE}:{p}", check=False)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}


def dump(p, d, ind):
    open(p, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=ind))


def topics(q):
    return q["topics"] if isinstance(q, dict) else q


BASE = git("rev-parse", "HEAD").stdout.strip()
mine = {p: load(p) for p in (H, Q, P)}
old = {p: base(p) for p in (H, Q, P)}
new_hist = [v for v in mine[H].get("videos", []) if v not in old[H].get("videos", [])]
item = next((t for t in topics(mine[Q]) if t.get("id") == qid), None)
changed = item is not None and item not in topics(old[Q])
ig = {k: ([x for x in mine[P].get(k, []) if x not in old[P].get(k, [])], [x for x in old[P].get(k, []) if x not in mine[P].get(k, [])]) for k in ("pending", "done")}

for n in range(8):
    git("fetch", "-q", "origin", BR)
    git("reset", "-q", "--hard", "FETCH_HEAD")
    h, q, p = load(H) or {"videos": []}, load(Q), load(P)
    h["videos"] += [v for v in new_hist if v not in h["videos"]]
    if changed:
        cur = next((t for t in topics(q) if t.get("id") == qid), None)
        if cur is None:
            topics(q).append(item)
        else:
            cur.clear()
            cur.update(item)
    for k, (add, rem) in ig.items():
        if add or rem:
            p[k] = [x for x in p.get(k, []) if x not in rem] + [x for x in add if x not in p.get(k, [])]
    if new_hist:
        dump(H, h, 2)
    if changed:
        dump(Q, q, 2)
    if any(a or r for a, r in ig.values()):
        dump(P, p, 1)
    git("add", H, Q, P, check=False)
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        print("[estado] nada que guardar")
        break
    git("commit", "-qm", msg)
    r = git("push", "-q", "origin", f"HEAD:{BR}", check=False)
    if r.returncode == 0:
        print(f"[estado] guardado (intento {n + 1})")
        break
    print("[estado] otra corrida guardo primero, reintento:", r.stderr.strip()[-120:])
    time.sleep(3 + 2 * n)
else:
    sys.exit("[estado] no se pudo guardar")
