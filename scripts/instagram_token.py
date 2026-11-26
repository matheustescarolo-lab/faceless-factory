"""Convierte un token corto de Meta en IG_USER_ID + IG_ACCESS_TOKEN (token de Pagina, no caduca) y los guarda en .env.
Requisitos en .env: META_APP_ID, META_APP_SECRET y META_SHORT_TOKEN (de developers.facebook.com/tools/explorer con permisos
instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement, business_management).
Uso: .venv\\Scripts\\python scripts\\instagram_token.py
"""
import re
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values

G = "https://graph.facebook.com/v23.0"
ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
c = dotenv_values(ENV)
if not all(c.get(k) for k in ("META_APP_ID", "META_APP_SECRET", "META_SHORT_TOKEN")):
    sys.exit("Faltan META_APP_ID / META_APP_SECRET / META_SHORT_TOKEN en .env")
long = requests.get(f"{G}/oauth/access_token", params={"grant_type": "fb_exchange_token", "client_id": c["META_APP_ID"],
                                                      "client_secret": c["META_APP_SECRET"],
                                                      "fb_exchange_token": c["META_SHORT_TOKEN"]}, timeout=60).json()
if "access_token" not in long:
    sys.exit(f"Error al extender el token: {long}")
pages = requests.get(f"{G}/me/accounts", params={"fields": "name,access_token,instagram_business_account",
                                                 "access_token": long["access_token"]}, timeout=60).json().get("data", [])
page = next((p for p in pages if p.get("instagram_business_account")), None)
if not page:
    sys.exit("Ninguna Pagina de Facebook tiene una cuenta de Instagram Profesional ligada.")
t = ENV.read_text(encoding="utf-8-sig")
for k in ("IG_USER_ID", "IG_ACCESS_TOKEN", "META_SHORT_TOKEN"):
    t = re.sub(rf"(?m)^{k}=.*\n?", "", t)
t = t.rstrip() + f"\nIG_USER_ID={page['instagram_business_account']['id']}\nIG_ACCESS_TOKEN={page['access_token']}\n"
ENV.write_text(t, encoding="utf-8")
print(f"OK: Instagram ligado via la Pagina '{page['name']}'. Copia IG_USER_ID e IG_ACCESS_TOKEN a GitHub Secrets.")
