"""Guarda el estado (historial, colas, pendientes) SIN chocar con otra corrida que haya guardado mientras se publicaba.
Antes se fusionaba texto con git: daba conflicto, se perdia el registro y el mismo video se publicaba dos veces (monito del 24/12/2026).
Ahora: toma lo ultimo de main y le aplica SOLO lo que cambio esta corrida, entendiendo el JSON (por id o por elemento).
Uso, solo en GitHub Actions (descarta el arbol local): python scripts/save_state.py "<mensaje>" ruta [ruta...]   (archivos o carpetas)"""
import json
import subprocess
import sys
import time
from pathlib import Path

NO = object()


def merge(b, m, t):
    """b = como estaba al empezar, m = lo mio, t = lo que hay ahora en main."""
    if m == b or m is NO and b is NO:
        return t
    if t == b or t is NO:
        return m
    if isinstance(m, dict) and isinstance(t, dict):
        b = b if isinstance(b, dict) else {}
        out = {}
        for k in list(t) + [k for k in m if k not in t]:
            v = merge(b.get(k, NO), m.get(k, NO), t.get(k, NO))
            if v is not NO:
                out[k] = v
        return out
    if isinstance(m, list) and isinstance(t, list):
        b = b if isinstance(b, list) else []
        ids = [x["id"] for x in m + t + b if isinstance(x, dict) and "id" in x]
        if ids and len(ids) == len(m + t + b):
            B, M, T = ({x["id"]: x for x in y} for y in (b, m, t))
            keys = [x["id"] for x in t] + [x["id"] for x in m if x["id"] not in T]
            res = [merge(B.get(k, NO), M.get(k, NO), T.get(k, NO)) for k in keys]
            return [x for x in res if x is not NO]
        return [x for x in t if not (x in b and x not in m)] + [x for x in m if x not in b and x not in t]
    return t if t == "done" else m      # "done" (ya publicado) nunca se pisa


def git(*a, check=True):
    return subprocess.run(["git", *a], check=check, capture_output=True)


def parse(raw):
    if raw is None:
        return NO
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return NO


def show(ref, p):
    r = git("show", f"{ref}:{p}", check=False)
    return r.stdout if r.returncode == 0 else None


def main():
    msg, paths = sys.argv[1], sys.argv[2:]
    base = git("rev-parse", "HEAD").stdout.decode().strip()
    ch = set()
    for p in paths:
        ch |= set(git("diff", "--name-only", "HEAD", "--", p, check=False).stdout.decode().split("\n"))
        ch |= set(git("ls-files", "--others", "--exclude-standard", "--", p, check=False).stdout.decode().split("\n"))
    ch.discard("")
    if not ch:
        return print("[estado] sin cambios")
    mine = {p: (Path(p).read_bytes() if Path(p).exists() else None) for p in ch}
    old = {p: show(base, p) for p in ch}
    for n in range(10):
        git("fetch", "-q", "origin", "main")
        git("reset", "-q", "--hard", "FETCH_HEAD")
        for p, raw in mine.items():
            f = Path(p)
            if raw is None:
                f.unlink(missing_ok=True)
            else:
                now = f.read_bytes() if f.exists() else None
                b, m, t = parse(old[p]), parse(raw), parse(now)
                if m is not NO and t is not NO and now != old[p]:
                    ind = 1 if raw[:3] in (b'{\n ', b'[\n ') and raw[3:4] != b' ' else 2
                    raw = json.dumps(merge(b, m, t), ensure_ascii=False, indent=ind).encode("utf-8")
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(raw)
            git("add", "-A", "--", p, check=False)
        if git("diff", "--cached", "--quiet", check=False).returncode == 0:
            return print("[estado] ya estaba guardado")
        git("commit", "-qm", msg)
        r = git("push", "-q", "origin", "HEAD:main", check=False)
        if r.returncode == 0:
            return print(f"[estado] guardado: {sorted(ch)} (intento {n + 1})")
        print("[estado] otra corrida guardo primero, reintento")
        time.sleep(3 + 2 * n)
    sys.exit("[estado] no se pudo guardar")


if __name__ == "__main__":
    main()
