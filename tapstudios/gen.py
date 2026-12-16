"""Genera fotos para las páginas demo de Tap Studios (Cloudflare FLUX schnell, respaldo Pollinations)."""
import base64, io, json, os, sys, time, urllib.parse
import requests
from PIL import Image

ACC = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
TOK = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
STYLE = (" Professional editorial photograph, realistic, natural light, high detail, "
         "shallow depth of field. No text, no letters, no logos, no watermark.")
CF = "@cf/black-forest-labs/flux-1-schnell"
cf_dead = False

def cloudflare(p):
    global cf_dead
    if cf_dead or not ACC or not TOK:
        return None
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{ACC}/ai/run/{CF}",
                      headers={"Authorization": f"Bearer {TOK}"}, json={"prompt": p[:2000], "steps": 8}, timeout=120)
    if r.status_code == 200:
        return Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")
    print("cloudflare", r.status_code, r.text[:200])
    if r.status_code in (429, 401, 403):
        cf_dead = True
    return None

def pollinations(p, w, h):
    for _ in range(3):
        u = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(p[:900])
        r = requests.get(u, params=dict(width=w, height=h, model="flux", nologo="true", private="true", enhance="false"), timeout=180)
        if r.ok and r.headers.get("content-type", "").startswith("image"):
            return Image.open(io.BytesIO(r.content)).convert("RGB")
        print("pollinations", r.status_code, r.text[:120])
        if "FREE_LIMIT" in r.text:
            return None
        time.sleep(18)
    return None

def fit(img, w, h):
    s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l, t = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((l, t, l + w, t + h))

jobs = json.load(open(sys.argv[1]))
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
for j in jobs:
    p = j["prompt"] + STYLE
    img = cloudflare(p) or pollinations(p, j["w"], j["h"])
    if img is None:
        print("FALLO", j["name"]); continue
    fit(img, j["w"], j["h"]).save(f"{out}/{j['name']}.jpg", quality=84, optimize=False, progressive=True)
    print("ok", j["name"])
