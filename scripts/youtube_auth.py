"""Genera YT_REFRESH_TOKEN (una sola vez) y lo guarda en .env.
Requisitos: en .env, YT_CLIENT_ID y YT_CLIENT_SECRET de un cliente OAuth tipo "App de escritorio"
(Google Cloud > YouTube Data API v3 habilitada; pantalla de consentimiento en "Produccion" para que el token no caduque a los 7 dias).
Uso: .venv\\Scripts\\python scripts\\youtube_auth.py
"""
import http.server
import re
import sys
import urllib.parse
import webbrowser
from pathlib import Path

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
cfg = dotenv_values(ENV)
cid, secret = cfg.get("YT_CLIENT_ID"), cfg.get("YT_CLIENT_SECRET")
if not cid or not secret:
    sys.exit("Falta YT_CLIENT_ID / YT_CLIENT_SECRET en .env")
REDIRECT = "http://127.0.0.1:8765"
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cid, "redirect_uri": REDIRECT, "response_type": "code", "access_type": "offline", "prompt": "consent",
    "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"})
code = {}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code["v"] = q.get("code", [""])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write("Listo, ya puedes cerrar esta pestaña.".encode())

    def log_message(self, *a):
        pass


print("Abriendo el navegador para autorizar el canal de YouTube...")
webbrowser.open(url)
http.server.HTTPServer(("127.0.0.1", 8765), H).handle_request()
r = requests.post("https://oauth2.googleapis.com/token", data={"code": code.get("v"), "client_id": cid, "client_secret": secret,
                                                              "redirect_uri": REDIRECT, "grant_type": "authorization_code"}, timeout=60)
r.raise_for_status()
rt = r.json().get("refresh_token")
if not rt:
    sys.exit(f"Google no devolvio refresh_token: {r.json()}")
t = ENV.read_text(encoding="utf-8-sig")
t = re.sub(r"(?m)^YT_REFRESH_TOKEN=.*\n?", "", t).rstrip() + f"\nYT_REFRESH_TOKEN={rt}\n"
ENV.write_text(t, encoding="utf-8")
print("OK: YT_REFRESH_TOKEN guardado en .env. Copialo tambien a GitHub > Settings > Secrets > Actions.")
