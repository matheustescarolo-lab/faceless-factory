"""Convierte META_USER_TOKEN (token de usuario ya extendido a 60 dias) en un token de la Pagina Facelessfactory que no caduca, comprueba los
permisos de comentarios y lo guarda como META_COMMENTS_TOKEN. No toca IG_ACCESS_TOKEN ni FB_PAGE_TOKEN (con esos se publica) ni imprime tokens."""
import os
import sys

import requests

from gh_secret import save_secret

G = "https://graph.facebook.com/v23.0"
PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip() or "1533040103216010"
NEED = {"instagram_basic", "instagram_manage_comments", "pages_show_list", "pages_read_engagement", "pages_read_user_content",
        "pages_manage_engagement"}


def get(path: str, tok: str, **data) -> dict:
    """Lectura con el token en el cuerpo/cabecera, nunca en la URL."""
    r = requests.post(f"{G}/{path}", headers={"Authorization": f"Bearer {tok}"}, data={"method": "get", **data}, timeout=60)
    d = r.json()
    if not r.ok:
        sys.exit(f"Meta respondio {r.status_code}: {str(d.get('error', {}).get('message', ''))[:250]}")
    return d


user = os.environ.get("META_USER_TOKEN", "").strip().strip('"')
if not user:
    sys.exit("Falta el secreto META_USER_TOKEN")
pages = get("me/accounts", user, fields="id,name,access_token,instagram_business_account{username}", limit="100").get("data", [])
page = next((p for p in pages if p["id"] == PAGE_ID), None)
if not page:
    sys.exit(f"El token no incluye la Pagina Facelessfactory (vi {len(pages)} paginas). Genera el token otra vez y marca esa Pagina.")
tok = page["access_token"]
print(f"::add-mask::{tok}")
info = get("debug_token", tok, input_token=tok).get("data", {})
miss = NEED - set(info.get("scopes", []))
if miss:
    sys.exit("Faltan permisos en el token: " + ", ".join(sorted(miss)))
if info.get("expires_at"):
    sys.exit("El token es de corta duracion. En el depurador de tokens toca 'Extender token de acceso' y guarda ESE token.")
save_secret("META_COMMENTS_TOKEN", tok)
ig = (page.get("instagram_business_account") or {}).get("username", "sin Instagram ligado")
print(f"OK: permiso de comentarios guardado para la Pagina {page['name']} e Instagram @{ig}")
