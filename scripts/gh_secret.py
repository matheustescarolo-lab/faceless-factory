"""Guarda un secreto del repo por la API de GitHub (cifrado con la llave publica del repo). Requiere SECRETS_TOKEN (permiso Secrets: R/W)."""
import base64
import os
import sys

import requests


def save_secret(name: str, value: str) -> None:
    from nacl import encoding, public
    gh = os.environ.get("SECRETS_TOKEN", "").strip()
    if not gh:
        sys.exit("Falta el secreto SECRETS_TOKEN (token de GitHub con permiso Secrets: Read and write en faceless-factory)")
    base = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/secrets"
    H = {"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"}
    k = requests.get(f"{base}/public-key", headers=H, timeout=30)
    if not k.ok:
        sys.exit(f"SECRETS_TOKEN no tiene permiso sobre secretos ({k.status_code})")
    k = k.json()
    box = public.SealedBox(public.PublicKey(k["key"].encode(), encoding.Base64Encoder()))
    val = base64.b64encode(box.encrypt(value.encode())).decode()
    u = requests.put(f"{base}/{name}", headers=H, timeout=30, json={"encrypted_value": val, "key_id": k["key_id"]})
    if u.status_code not in (201, 204):
        sys.exit(f"No pude actualizar el secreto {name} ({u.status_code})")
