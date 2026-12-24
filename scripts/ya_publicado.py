"""Seguro contra duplicados: consulta el main de AHORITA (no el de cuando empezo la corrida) antes de subir nada.
En un reintento de GitHub el codigo es el de la primera vez, asi que la copia local no sirve para saber si ya salio."""
import datetime as dt
import json
import subprocess


def ya_publicado(qid: str, cola: str, titulo: str | None = None, dias: int = 20) -> bool:
    def ver(p):
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "main"], check=True)
        r = subprocess.run(["git", "show", f"FETCH_HEAD:{p}"], capture_output=True)
        return json.loads(r.stdout.decode("utf-8")) if r.returncode == 0 else {}
    try:
        q = ver(cola)
        L = q.get("topics") or q.get("items") or []
        if any(i.get("id") == qid and i.get("status") == "done" for i in L):
            return True
        lim = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=dias)).isoformat()
        return bool(titulo) and any(v.get("title") == titulo and v.get("published") and str(v.get("date", "")) > lim for v in ver("data/history.json").get("videos", []))
    except Exception as e:  # noqa: BLE001
        print("[duplicados] no se pudo consultar main:", str(e)[:150], flush=True)
        return False
