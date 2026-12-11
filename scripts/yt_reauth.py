"""Renueva el permiso de YouTube desde el celular (sin laptop), en 2 corridas del workflow yt-reauth:
1) sin input: deja en el resumen del run el enlace para autorizar.
2) con el enlace 127.0.0.1/?code=... de la barra del navegador: canjea el codigo, confirma permisos y canal, y actualiza
   el secreto YT_REFRESH_TOKEN via API de GitHub (cifrado con la llave publica del repo). El token nunca se imprime."""
import base64
import os
import sys
import urllib.parse

import requests

REDIRECT = "http://127.0.0.1:8765"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"


def e(k):
    return os.environ.get(k, "").strip().strip('"').strip("'")


def summary(t):
    with open(os.environ.get("GITHUB_STEP_SUMMARY", "/dev/stdout"), "a", encoding="utf-8") as f:
        f.write(t + "\n")


code_url = e("CODE_URL")
if not code_url:
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": e("YT_CLIENT_ID"), "redirect_uri": REDIRECT, "response_type": "code", "access_type": "offline",
        "prompt": "consent select_account", "scope": SCOPES})
    summary("## Paso 1: abre este enlace y autoriza con la cuenta del canal Faceless Factory\n\n" + url +
            "\n\nAl final el navegador dira que no puede abrir 127.0.0.1: es normal. Copia la direccion completa de la barra "
            "(empieza con http://127.0.0.1:8765/?code=) y pegala en el paso 2.")
    print("Enlace en el resumen del run (Summary).")
    sys.exit(0)

gh = e("SECRETS_TOKEN")
if not gh:
    sys.exit("Falta el secreto SECRETS_TOKEN (token de GitHub con permiso Secrets: Read and write en faceless-factory)")
q = urllib.parse.parse_qs(urllib.parse.urlparse(code_url).query)
code = (q.get("code") or [""])[0]
if not code:
    sys.exit("No encontre ?code= en lo que pegaste")
r = requests.post("https://oauth2.googleapis.com/token", data={"code": code, "client_id": e("YT_CLIENT_ID"),
                  "client_secret": e("YT_CLIENT_SECRET"), "redirect_uri": REDIRECT, "grant_type": "authorization_code"}, timeout=30)
if not r.ok:
    sys.exit(f"Google rechazo el codigo ({r.status_code}). Repite el paso 1 (el codigo dura pocos minutos y sirve una vez).")
tok = r.json()
rt, at = tok.get("refresh_token"), tok.get("access_token")
if not rt or "force-ssl" not in tok.get("scope", "") or "youtube.upload" not in tok.get("scope", ""):
    sys.exit("Faltan permisos: repite el paso 1 y acepta todo")
ch = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                  headers={"Authorization": f"Bearer {at}"}, timeout=30).json()
name = (ch.get("items") or [{}])[0].get("snippet", {}).get("title", "")
if "faceless" not in name.lower():
    sys.exit(f"Elegiste el canal '{name or 'sin canal'}', no Faceless Factory. No cambie nada; repite el paso 1 con la cuenta correcta.")
from nacl import encoding, public  # noqa: E402
repo = os.environ["GITHUB_REPOSITORY"]
H = {"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"}
k = requests.get(f"https://api.github.com/repos/{repo}/actions/secrets/public-key", headers=H, timeout=30)
if not k.ok:
    sys.exit(f"SECRETS_TOKEN no tiene permiso sobre secretos ({k.status_code})")
k = k.json()
box = public.SealedBox(public.PublicKey(k["key"].encode(), encoding.Base64Encoder()))
val = base64.b64encode(box.encrypt(rt.encode())).decode()
u = requests.put(f"https://api.github.com/repos/{repo}/actions/secrets/YT_REFRESH_TOKEN", headers=H, timeout=30,
                 json={"encrypted_value": val, "key_id": k["key_id"]})
if u.status_code not in (201, 204):
    sys.exit(f"No pude actualizar el secreto ({u.status_code})")
summary(f"## Listo: permiso renovado para el canal **{name}**\nEl secreto YT_REFRESH_TOKEN quedo actualizado (subir videos + comentarios).")
print(f"OK canal: {name}")
