"""Video LARGO diario para YouTube (16:9, ~8-9 min): tema -> investigacion (Gemini + Google Search) -> guion por capitulos
-> voz con tiempos por palabra -> director (plantillas L_*) -> ilustraciones Flux 16:9 -> job para faceless-render.
Uso: python pipeline/long_video.py [--dry] [--id ID]
Salidas: work/long/<id>.json (guion y metadatos), work/long_job/ (job.json, voice.wav, img/)."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, env, find_binary, gemini_generate, load_json, log, parse_json_loose, save_json  # noqa: E402

STAGE = "largo"
ROOT = Path(__file__).resolve().parent.parent
QUEUE = WORK / "long_queue.json"
LDIR = WORK / "long"
JOB = WORK / "long_job"
CAT = load_json(Path(__file__).resolve().parent / "data" / "render_long_catalog.json", {})
SR = 24000
VOICE, RATE, PITCH = "es-MX-JorgeNeural", "+4%", "-4Hz"   # ya no se usa: la voz sale de voz.py
MIN_SECONDS = 510            # 8:30 -> pasa de 8:00 (anuncios a mitad del video); meta 8:30-10:00
MAX_IMAGES = int(os.environ.get("LONG_MAX_IMAGES", "30"))   # pruebas: menos para no gastar la cuota de Cloudflare (§0.18)
MAX_CUTOUTS = min(12, MAX_IMAGES)                                           # objetos recortados para L_studio
WORDS_LO, WORDS_HI, WORDS_TARGET = 1340, 1560, 1450   # Fenrir dice ~156 palabras por minuto: 8:35-10:00
IMG_STYLE = ("cinematic digital painting, dramatic volumetric lighting, rich detail, muted warm color palette, documentary "
             "illustration style, wide establishing shot, 16:9 composition, people only as small distant figures or silhouettes, "
             "no close-up faces, no hands in focus, no text, no letters, no signs, no logos, no watermark")
ACTOR_STYLE = ("digital painting of {s}, cinematic documentary illustration style, warm dramatic lighting, single object fully "
               "visible with margin, side view, isolated on a plain pure white background, no ground, no shadow, no text")


# ---------------------------------------------------------------- Gemini con busqueda
def gemini_grounded(prompt: str, temperature: float = 0.4) -> str:
    """Gemini con Google Search (hechos verificables). Si no hay busqueda disponible, cae a Gemini normal."""
    try:
        from google import genai
        from google.genai import types
        from common import discover_flash_models
        client = genai.Client(api_key=env("GEMINI_API_KEY"), http_options=types.HttpOptions(timeout=180_000))
        for model in list(dict.fromkeys(discover_flash_models(client)))[:4]:
            try:
                r = client.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(
                    temperature=temperature, tools=[types.Tool(google_search=types.GoogleSearch())]))
                if r.text:
                    log(STAGE, f"investigacion con busqueda ({model})")
                    return r.text
            except Exception as e:
                log(STAGE, f"busqueda {model} fallo: {str(e)[:120]}")
    except Exception as e:
        log(STAGE, f"sin google-genai: {e}")
    return ""


def wiki_sources(idea: str) -> str:
    """Plan B sin cuota: articulos de Wikipedia (es + en) sobre el tema."""
    import requests
    H = {"User-Agent": "FacelessFactory/1.0 (github.com/matheustescarolo-lab)"}
    try:
        kw = parse_json_loose(gemini_generate(
            'Para investigar este tema en Wikipedia, da los titulos de articulo mas probables. TEMA: ' + idea +
            ' Devuelve SOLO JSON: {"es": ["2-3 busquedas en espanol"], "en": ["2-3 busquedas en ingles"]}', temperature=0.2))
    except Exception:
        kw = {"es": [idea[:80]], "en": []}
    out, seen = [], set()
    for lang in ("es", "en"):
        for q in (kw.get(lang) or [])[:3]:
            try:
                r = requests.get(f"https://{lang}.wikipedia.org/w/api.php", headers=H, timeout=20, params={
                    "action": "query", "list": "search", "srsearch": q, "srlimit": 2, "format": "json"}).json()
                for hit in r.get("query", {}).get("search", []):
                    t = hit["title"]
                    if (lang, t) in seen:
                        continue
                    seen.add((lang, t))
                    e = requests.get(f"https://{lang}.wikipedia.org/w/api.php", headers=H, timeout=20, params={
                        "action": "query", "prop": "extracts", "explaintext": 1, "titles": t, "format": "json",
                        "redirects": 1}).json()
                    for pg in e.get("query", {}).get("pages", {}).values():
                        txt = (pg.get("extract") or "")[:9000]
                        if len(txt) > 800:
                            out.append(f"### Wikipedia ({lang}): {t}\n{txt}")
            except Exception as ex:
                log(STAGE, f"wikipedia {lang} '{q}': {ex}")
    log(STAGE, f"plan B wikipedia: {len(out)} articulos")
    return "\n\n".join(out)[:45000]


def research(idea: str, tid: str = "") -> str:
    man = ROOT / "work" / "long_notes" / f"{tid}.md"     # notas que dejo el guardian (Claude) si todo lo demas fallo
    if tid and man.exists() and len(man.read_text(encoding="utf-8")) > 1500:
        log(STAGE, f"investigacion: notas manuales {man.name}")
        return man.read_text(encoding="utf-8")
    notes = gemini_grounded(RESEARCH.format(idea=idea))
    if notes:
        return notes
    src = wiki_sources(idea)
    if not src:
        raise RuntimeError("sin investigacion: Gemini con busqueda y Wikipedia fallaron (no se publica sin fuentes)")
    return gemini_generate(RESEARCH.format(idea=idea) + "\n\nUSA SOLO ESTAS FUENTES (no agregues datos de memoria):\n" + src,
                           json_mode=False, temperature=0.3)


# ---------------------------------------------------------------- 1. cola de temas
TOPICS_PROMPT = """Eres estratega de un canal de YouTube en español (Faceless Factory) de videos largos (8-9 min) que dejan a la gente
CLAVADA hasta el final. Propone {n} temas NUEVOS, muy interesantes y algo controversiales, de estos tipos:
- "¿Qué pasaría si...?" (historia alternativa o escenarios extremos con base real)
- "Esto fue lo que pasó en..." (eventos reales impactantes: desastres, crimenes famosos ya juzgados, misterios, experimentos)
- "Cómo se hace / cómo funciona..." (procesos sorprendentes, ingenieria, dinero)
- "Cómo pasó..." (caídas de imperios, fraudes, burbujas, inventos)
- "¿Qué pasó con...?" (misterios sin resolver contados paso a paso como investigacion: aviones o barcos desaparecidos,
  expediciones perdidas, tesoros nunca encontrados; ej. "¿Qué pasó con el vuelo MH370?"). Prioriza este tipo (1 de cada 3).
Reglas: temas con hechos verificables; nada de politica partidista actual, odio, ni crimenes con victimas menores; evita lo ya hecho.
Ya hechos: {done}
Devuelve SOLO JSON: {{"topics": [{{"id": "slug-corto", "type": "que_pasaria|que_paso|como_se_hace|como_paso|misterio",
"idea": "el tema en una frase", "hook": "por que nadie lo deja de ver"}}]}}"""


def ensure_queue() -> dict:
    q = load_json(QUEUE, {"items": []})
    pend = [i for i in q["items"] if i.get("status") == "pending"]
    if len(pend) >= 4:
        return q
    done = [i["idea"] for i in q["items"]][-60:]
    r = parse_json_loose(gemini_generate(TOPICS_PROMPT.format(n=15, done=json.dumps(done, ensure_ascii=False)), temperature=0.95))
    ids = {i["id"] for i in q["items"]}
    for t in (r.get("topics", []) if isinstance(r, dict) else []):
        tid = re.sub(r"[^a-z0-9-]", "", str(t.get("id", "")).lower())[:40] or f"t{int(time.time())}"
        if tid in ids:
            continue
        q["items"].append({"id": tid, "type": t.get("type"), "idea": t.get("idea"), "hook": t.get("hook"), "status": "pending"})
        ids.add(tid)
    save_json(QUEUE, q)
    log(STAGE, f"cola de temas largos: {sum(i['status'] == 'pending' for i in q['items'])} pendientes")
    return q


# ---------------------------------------------------------------- 2. investigacion + guion
RESEARCH = """Investiga a fondo este tema para un video documental de YouTube de 8-9 minutos en español:
TEMA: {idea}
Busca hechos verificables: fechas, lugares, personas, cifras, citas textuales cortas, detalles sorprendentes y poco conocidos,
y el dato mas impactante. Si el tema es hipotetico ("que pasaria si"), reune los hechos reales que lo sustentan y lo que dicen
historiadores o cientificos. Escribe NOTAS en español en vinetas (40-70 vinetas), cada una con su fuente entre corchetes."""

SCRIPT = """Escribe el guion de un video de YouTube de 8:30 a 10 minutos en español neutro (tuteo), narrado por una sola voz.
TEMA: {idea}
GANCHO: {hook}
NOTAS DE INVESTIGACION (usa SOLO estos hechos y cifras; no inventes nada):
{notes}

Estructura para retener al espectador:
0. GANCHO ("cold_open", 5 a 7 frases CORTAS de 6 a 11 palabras, 40-60 palabras en total, unos 15 segundos): son los segundos
   que deciden si la gente se queda. Arranca EN la accion o con el dato mas impactante, sin introduccion; cada frase es una
   imagen fuerte y concreta que se pueda MOSTRAR (lugar, maquina, cifra enorme, momento exacto). Cuenta rapido y en orden el
   momento clave como si lo vieramos pasar. La ultima frase abre la pregunta: "Esta es la historia de..." / "¿Como fue
   posible?". Si el tema es hipotetico, recrea el escenario ("imagina que..."). Solo hechos de las notas.
1. INTRO (5-7 escenas): abre con el momento mas impactante o una pregunta fuerte; promete lo que vera ("al final vas a entender...").
2. 5 o 6 CAPITULOS con titulo corto y llamativo. Cada capitulo termina con un mini gancho hacia el siguiente ("pero lo peor aun no habia pasado").
3. Cambia el ritmo cada 30-40 segundos: una cifra, una comparacion, una pregunta al espectador, un giro.
4. CIERRE: conclusion fuerte + una pregunta que provoque comentarios (que opinen, elijan bando o se pongan en la situacion).
Reglas: 1,340-1,540 palabras en total (8.5 a 10 minutos narrados; ni una mas). Cada escena = UNA frase de 8 a 18 palabras
(cada escena es un corte de imagen de unos 5 segundos). Nada de "en este video", ni pedir suscripcion
al inicio. Si es hipotetico, dilo claramente ("probablemente", "segun historiadores"). Sin contenido grafico ni odio.
Devuelve SOLO JSON:
{{"title": "titulo de YouTube (max 70 caracteres, curiosidad, sin clickbait falso)",
"thumbnail_text": "2 a 4 palabras para la miniatura", "thumbnail_prompt": "escena visual EN INGLES para la miniatura: UN objeto o momento impactante del tema, grande y nitido en el tercio DERECHO, con el lado izquierdo mas oscuro y despejado (ahi va el texto)",
"topic_en": "tema y lugar principal EN INGLES en 3-6 palabras (ej. 'Iceland 2008 banking collapse')",
"description": "2 parrafos para la descripcion", "tags": ["10 etiquetas"],
"cold_open": ["frase", "frase", "frase"],
"chapters": [{{"title": "Introducción", "scenes": ["frase", "frase"]}}, {{"title": "...", "scenes": [...]}}],
"question": "pregunta final para comentarios"}}"""


def make_script(item: dict) -> dict:
    notes = research(item["idea"], item.get("id", ""))
    best = None
    for k in range(3):
        try:
            s = parse_json_loose(gemini_generate(SCRIPT.format(idea=item["idea"], hook=item.get("hook", ""), notes=notes[:14000]),
                                                 temperature=0.8))
            words = sum(len(x.split()) for ch in s.get("chapters", []) for x in ch.get("scenes", []))
            log(STAGE, f"guion intento {k + 1}: {words} palabras, {len(s.get('chapters', []))} capitulos")
            if best is None or abs(words - WORDS_TARGET) < abs(best[0] - WORDS_TARGET):
                best = (words, s)
            if WORDS_LO - 60 <= words <= WORDS_HI and len(s.get("chapters", [])) >= 4:
                break
        except Exception as e:
            log(STAGE, f"guion intento {k + 1} fallo: {str(e)[:150]}")
    if not best:
        raise RuntimeError("sin guion")
    for k in range(2):   # guion corto -> ampliarlo (8+ min hacen falta para anuncios a mitad del video)
        if best[0] >= WORDS_LO - 80:
            break
        try:
            s = parse_json_loose(gemini_generate(
                f"Este guion de YouTube tiene {best[0]} palabras y necesita {WORDS_LO:,}-{WORDS_HI - 50:,}. AMPLIALO: agrega escenas a cada capitulo "
                "con mas detalle, contexto, consecuencias y datos de las NOTAS (no inventes nada), manteniendo el estilo, el "
                "cold_open y los titulos. Devuelve el JSON completo con la misma estructura.\nNOTAS:\n" + notes[:12000] +
                "\nGUION:\n" + json.dumps(best[1], ensure_ascii=False), temperature=0.6))
            words = sum(len(x.split()) for ch in s.get("chapters", []) for x in ch.get("scenes", []))
            log(STAGE, f"guion ampliado: {words} palabras")
            if words > best[0] and len(s.get("chapters", [])) >= 4:
                best = (words, s)
        except Exception as e:
            log(STAGE, f"ampliar guion fallo: {str(e)[:150]}")
    s = best[1]
    s["notes"] = notes
    return s


# ---------------------------------------------------------------- 3. voz con tiempos por palabra
async def _tts(text: str, out: Path) -> list[dict]:
    import edge_tts
    comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH, boundary="WordBoundary")
    words = []
    with open(out, "wb") as fh:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                fh.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"text": ch["text"], "start": ch["offset"] / 1e7, "end": (ch["offset"] + ch["duration"]) / 1e7})
    return words


def pcm(mp3: Path) -> np.ndarray:
    raw = subprocess.run([find_binary("ffmpeg"), "-v", "error", "-i", str(mp3), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def _norm(w: str) -> str:
    return re.sub(r"[^0-9a-záéíóúüñ]", "", w.lower())


TAKES: dict = {}


def voice(scenes: list[dict], rate: str = RATE) -> float:
    """Voz oficial (voz.py, Fenrir): tomas de ~2.5 min y cada escena ubicada dentro de la toma."""
    tmp = JOB / "tts"
    tmp.mkdir(parents=True, exist_ok=True)
    import voz
    groups = {}
    for i, s in enumerate(scenes):
        groups.setdefault(s.get("chapter_n", 0), []).append(i)
    slow = rate != RATE                      # segunda pasada: misma toma, pausas mas largas (no gasta otra vez la cuota)
    if not slow or not TAKES:                # un bloque = capitulos seguidos hasta ~2,300 letras (~2.5 min): pocas llamadas y voz pareja
        TAKES.clear()
        blocks, size = [[]], 0
        for g, idx in sorted(groups.items()):
            n = sum(len(scenes[i]["narration"]) for i in idx)
            if blocks[-1] and size + n > 2300:
                blocks.append([]); size = 0
            blocks[-1] += idx; size += n
        for b in blocks:
            clips, ws = voz.take([scenes[i]["narration"] for i in b], voz.STYLE_LONG)
            TAKES.update({i: (c, w) for i, c, w in zip(b, clips, ws)})
            time.sleep(8)
    gap, lead, between, tail = (0.55, 0.4, 1.1, 1.4) if slow else (0.34, 0.4, 0.8, 1.4)
    parts, t, words = [np.zeros(int(lead * SR), np.float32)], lead, []
    order = [i for _, idx in sorted(groups.items()) for i in idx]
    for k, i in enumerate(order):
        clip, ws = TAKES[i]
        scenes[i]["audio_start"] = round(t, 3)
        words += [{"text": w["text"], "start": round(t + w["start"], 3), "end": round(t + w["end"], 3)} for w in ws]
        parts.append(clip); t += len(clip) / SR
        nx = order[k + 1] if k + 1 < len(order) else None
        # frase partida en dos tomas (sin punto final): se dice de corrido
        run_on = not re.search(r"[.!?…:]\W*$", scenes[i]["narration"])
        pause = tail if nx is None else between if scenes[nx].get("chapter_n") != scenes[i].get("chapter_n") else 0.06 if run_on else gap
        parts.append(np.zeros(int(pause * SR), np.float32)); t += pause
    v = np.concatenate(parts)
    wav = JOB / "voice.wav"
    import wave
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((np.clip(v, -1, 1) * 32767).astype(np.int16).tobytes())
    try:   # misma cadena de voz que los Shorts
        import importlib.util
        spec = importlib.util.spec_from_file_location("tts", Path(__file__).resolve().parent / "3_tts_subs.py")
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        m.voice_fx(wav)
    except Exception as e:
        log(STAGE, f"voice_fx omitido: {e}")
    for i, s in enumerate(scenes):
        s["start"] = 0.0 if i == 0 else round(max(0.0, s["audio_start"] - 0.12), 3)
    for i, s in enumerate(scenes):
        s["duration"] = round(max(0.6, (scenes[i + 1]["start"] if i + 1 < len(scenes) else t) - s["start"]), 3)
    save_json(JOB / "words.json", words)
    shutil.rmtree(tmp, ignore_errors=True)
    log(STAGE, f"voz por capitulos: {t / 60:.2f} min, {len(words)} palabras (tasa {rate})")
    return t


async def _tts_rate(text: str, out: Path, rate: str) -> list[dict]:
    import edge_tts
    comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=PITCH, boundary="WordBoundary")
    words = []
    with open(out, "wb") as fh:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                fh.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"text": ch["text"], "start": ch["offset"] / 1e7, "end": (ch["offset"] + ch["duration"]) / 1e7})
    return words


# ---------------------------------------------------------------- 4. director
DIRECTOR = """Eres director de un documental de YouTube 16:9 de alta calidad, estilo canales de ciencia y documental que
mezclan VIDEO REAL de archivo, animacion explicativa e imagenes editadas, con un corte de imagen cada ~5 segundos. Para CADA
escena elige UN visual que muestre LITERALMENTE lo que dice la frase.
TEMA DEL VIDEO: {topic}
Plantillas y parametros (usa solo estas):
{cat}
MEZCLA OBLIGATORIA en cada bloque de 10 escenas (aprox.):
- 2 a 3 L_stock (nunca mas de 3): video real de lo que se nombra (lugares, maquinas, naturaleza, ciudades, procesos, gente de lejos). La
  "query" EN INGLES debe ser algo que de verdad existe filmado en un banco de videos gratis: concreto y visual
  ("cargo ship storm", "airplane landing runway", "gold mine tunnel"), nunca conceptos abstractos ni metaforas (nada de
  "fuego" para una crisis o "mar" para una economia). Si la frase ocurre en un lugar, ponlo ("reykjavik city", "london bank").
- 5 a 6 de SIMULACION Y ANIMACION (es lo principal: si algo se puede simular, simulalo antes que poner stock): L_sim (lo que
  se mueve, viaja, choca, desaparece; recreaciones), L_flow (como funciona / causas),
  L_icons (cantidades), L_map/L_globe (geografia), L_timeline, L_number, L_bars, L_versus, L_document, L_quote.
- 1 a 2 L_studio: explicar UN objeto o mecanismo con un dato animado (contador, pasos, diagrama de factores o etiqueta).
- 0 a 1 L_photo: solo cuando la frase nombra algo REAL con nombre propio que tiene foto historica (persona, barco, avion,
  edificio, evento). 0 a 1 L_illustration: solo para algo que no se puede filmar (epoca antigua, escena hipotetica).
Reglas:
- NINGUNA TOMA SE REPITE en todo el video: cada "query" es distinta de todas las demas (otro lugar, objeto o angulo) y cada
  animacion muestra algo nuevo, nunca los mismos parametros dos veces.
- Nunca la misma plantilla mas de 2 escenas seguidas (L_stock puede ir 2 seguidas si las tomas son distintas).
- L_sim: con map/radar usa coordenadas reales [lon, lat] y "region" ajustada; con street/sea/sky usa [x, y] de 0 a 1.
  Mantén continuidad: si el mismo avion/barco aparece en escenas seguidas, que siga desde donde se quedo.
- L_illustration: "prompt" EN INGLES (lugar, epoca, objetos, accion, luz), plano general, personas solo pequenas y lejanas,
  sin texto. "fx" opcional (dust|embers|rain|snow|smoke|fog|rays|sparks|water|fireflies).
- L_studio "subject": un objeto solido concreto (pieza, herramienta, vehiculo, moneda...), nunca personas, agua, fuego ni humo.
- Geografia -> L_map (region: world|europe|americas|north_america|latin_america|south_america|asia|middle_east|africa|
  east_asia|oceania|mexico) o L_globe. Documentos/planes/listas -> L_document. Lo que alguien dijo -> L_quote.
- CIFRAS SOLO TEXTUALES DE LA NARRACION (contadores, etiquetas, fechas). Rotulos (label) cortos: max 5 palabras.
- TODO texto que se ve en pantalla (label, title, steps, notes, quote, nombres de pasos) en ESPAÑOL, aunque la fuente este
  en ingles (traduce las citas). En ingles SOLO query, subject y prompt.
- "counter" y L_number solo con un numero de verdad (con digitos); nada de palabras como valor.
Devuelve SOLO JSON: {{"scenes": [{{"i": <indice>, "template": "...", "params": {{...}}}}]}}
ESCENAS:
{scenes}"""


HOOK = """Eres el editor de los PRIMEROS 15 SEGUNDOS de un documental de YouTube: decides si la gente se queda o se va. Cada
frase es un corte de 2 a 3 segundos y tiene que ser la imagen MAS LLAMATIVA posible de lo que dice, literal y concreta.
TEMA: {title}
FRASES:
{frases}
Para cada frase elige UNA:
- "L_stock" con "query" EN INGLES de una toma real espectacular que exista en bancos de video gratis (tormenta, despegue,
  explosion controlada, oceano profundo, ciudad de noche, maquina gigante...). Puede llevar "counter" {{value, unit, label}}
  con una cifra TEXTUAL de la frase, o "label" corto (lugar, fecha).
- "L_sim" (recreacion animada de algo que se mueve o pasa: params como la plantilla L_sim: bg radar|map|street|sea|sky,
  region, actors con path, events).
- "L_studio" con "subject" (objeto EN INGLES) y "counter" o "tag" cuando la frase da una cifra impactante de un objeto.
- "L_map" si el gancho es un lugar del mundo.
Regla: al menos la mitad L_stock; la primera frase SIEMPRE L_stock o L_sim (movimiento desde el cuadro 1). Sin texto largo
en pantalla. Solo cifras textuales de las frases. TODO texto en pantalla (label, unit, label del counter, tag) en ESPAÑOL
(PIB, no GDP; "72 horas", no "72 hours"); en ingles solo query y subject. L_studio lleva siempre "icon" (Font Awesome).
Devuelve SOLO JSON: {{"scenes": [{{"i": <indice>, "template": "...", "params": {{...}}}}]}}"""


SIM = """Eres animador de un documental de YouTube. Las primeras frases del video son una RECREACION rapida del momento clave
y cada frase se ve como una mini animacion 2D (estilo infografia animada): vehiculos que recorren rutas, radar, explosiones,
disparos, senal perdida, reloj corriendo. Disena UNA animacion por frase, con continuidad entre frases (el mismo vehiculo sigue
desde donde se quedo). Que se vea lo que dice la frase, literal y claro.
TEMA: {title}
FRASES:
{frases}
Para cada frase devuelve params de la plantilla L_sim:
- "bg": "radar" (control aereo/naval, señal), "map" (rutas entre paises/ciudades), "street" (ciudad desde arriba, de noche),
  "sea" (oceano visto desde arriba) o "sky" (cielo, vista lateral).
- Con "map" o "radar" pon "region": [lon_min, lat_min, lon_max, lat_max] ajustada a la zona (o "countries": [...]) y TODAS las
  coordenadas como [lon, lat] reales. Con street/sea/sky las coordenadas son [x, y] de 0 a 1 (x derecha, y abajo).
- "actors" (1 a 3): {{"id": "a", "icon": "plane|helicopter|ship|sailboat|car-side|truck|train|carriage|horse|person|person-walking",
  "label": "nombre corto (vuelo, barco, persona)", "color": "orange|red|cream|blue|green", "path": [[..],[..],...] (2-6 puntos),
  "start": 0-1, "end": 0-1 (fraccion de la frase en que recorre la ruta)}}. Un actor quieto = path de 1 punto.
- "events" (0-4): {{"at": 0-1, "type": "explode|shot|vanish|signal_lost|ping|label|flash|stop", "actor": "id" o "where": [..],
  "text": "texto corto en español (para label/signal_lost)"}}.
- "places" opcional (0-3): {{"at": [..], "icon": "tower-broadcast|location-dot|flag|building|anchor|house", "label": "nombre"}}.
- "clock" opcional ["HH:MM","HH:MM"] si la hora es parte de la historia; "caption" opcional: fecha y lugar ("Sarajevo, 1914").
Solo datos de las frases o hechos muy conocidos del tema. Sin sangre ni personas reales dibujadas: solo iconos.
Devuelve SOLO JSON: {{"scenes": [{{"i": <indice>, "params": {{...}}}}]}}"""


def _ok_sim(P: dict) -> bool:
    try:
        acts = [a for a in P.get("actors", []) if isinstance(a.get("path"), list) and a["path"]
                and all(isinstance(q, list) and len(q) == 2 and all(isinstance(v, (int, float)) for v in q) for q in a["path"])]
        return P.get("bg") in ("radar", "map", "street", "sea", "sky") and len(acts) >= 1
    except Exception:
        return False


def direct_cold(scenes: list[dict], title: str) -> None:
    idx = [i for i, s in enumerate(scenes) if s.get("cold")]
    if not idx:
        return
    frases = json.dumps([{"i": i, "frase": scenes[i]["narration"]} for i in idx], ensure_ascii=False)
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(SIM.format(title=title, frases=frases), temperature=0.5))
            got = 0
            for v in r.get("scenes", []):
                i = int(v.get("i", -1))
                if i in idx and isinstance(v.get("params"), dict) and _ok_sim(v["params"]):
                    scenes[i]["visual"] = {"template": "L_sim", "params": v["params"]}
                    got += 1
            log(STAGE, f"recreacion: {got}/{len(idx)} escenas animadas")
            if got >= len(idx) - 1:
                return
        except Exception as e:
            log(STAGE, f"recreacion intento {k + 1}: {str(e)[:150]}")


def _num_text(P) -> str:
    """Textos que se ven en pantalla (las coordenadas, tiempos y horas de las animaciones no cuentan como cifras)."""
    out = []

    def walk(x, key=""):
        if key in ("path", "region", "at", "where", "start", "end", "size", "clock", "x", "y", "scale", "query", "subject",
                   "prompt", "video_url", "ss", "image", "icon"):
            return
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) or (key == "values" and isinstance(x, (int, float))):
            out.append(str(x))
    walk(P)
    return " ".join(out)


TOPIC = [""]
TOPIC_EN = [""]
_second = [False]


def _nn(x: str) -> str:
    """Cifra normalizada: solo digitos ('6.700' = '6,700' = '6700')."""
    return re.sub(r"\D", "", x)


def _clean_numbers(P: dict) -> None:
    """Contadores con valor sin digitos (ej. 'GLOBAL') se quitan."""
    for k in ("counter",):
        if isinstance(P.get(k), dict) and not re.search(r"\d", str(P[k].get("value", ""))):
            P.pop(k, None)
    for k in ("steps", "hub"):
        if k in P and not isinstance(P[k], list):
            P.pop(k, None)


def direct(scenes: list[dict]) -> None:
    cat = json.dumps(CAT.get("templates", {}), ensure_ascii=False)
    allowed = {_nn(x) for x in re.findall(r"\d[\d,.]*", " ".join(s["narration"] for s in scenes))}
    B = 10
    why: dict = {}
    for a in range(0, len(scenes), B):
        chunk = [{"i": i, "narration": scenes[i]["narration"], "chapter": scenes[i].get("chapter")} for i in range(a, min(len(scenes), a + B))
                 if "visual" not in scenes[i]]
        if not chunk:
            continue
        for k in range(3):
            try:
                r = parse_json_loose(gemini_generate(DIRECTOR.format(cat=cat, topic=TOPIC[0], scenes=json.dumps(chunk, ensure_ascii=False)),
                                                     temperature=0.6))
                for v in (r.get("scenes", []) if isinstance(r, dict) else []):
                    i = int(v.get("i", -1))
                    if not a <= i < a + B or v.get("template") not in CAT.get("templates", {}):
                        continue
                    P = v.get("params") if isinstance(v.get("params"), dict) else {}
                    if v["template"] == "L_sim" and not _ok_sim(P):
                        why["sim"] = why.get("sim", 0) + 1
                        continue
                    if v["template"] == "L_number" and not re.search(r"\d", str(P.get("value", ""))):
                        why["num_sin_digitos"] = why.get("num_sin_digitos", 0) + 1
                        continue
                    bad = lambda Q: any(n not in allowed and len(n) > 1 for n in {_nn(x) for x in re.findall(r"\d[\d,.]*", _num_text(Q))})
                    if v["template"] != "L_illustration" and bad(P):
                        if v["template"] in ("L_stock", "L_studio", "L_photo", "L_map", "L_globe", "L_illustration"):
                            for f in ("label", "sub", "counter", "tag", "date", "steps"):   # se quitan solo los rotulos con cifra
                                if f in P and bad({f: P[f]}):
                                    P.pop(f)
                        if bad(P):
                            why["cifra_inventada"] = why.get("cifra_inventada", 0) + 1
                            continue   # cifra inventada -> se queda con ilustracion
                    if "visual" not in scenes[i]:
                        _clean_numbers(P)
                        scenes[i]["visual"] = {"template": v["template"], "params": P}
                break
            except Exception as e:
                log(STAGE, f"director bloque {a}: {str(e)[:150]}")
    miss = [i for i, s in enumerate(scenes) if "visual" not in s]
    if why or miss:
        log(STAGE, f"director: sin visual {len(miss)}, descartes {why}")
    if miss and not _second[0]:   # una segunda pasada solo con las que faltaron (JSON roto, indices saltados)
        _second[0] = True
        log(STAGE, f"director: {len(miss)} escenas sin visual, segunda pasada")
        sub = [scenes[i] for i in miss]
        direct(sub)
        return
    for s in scenes:   # escenas sin visual -> video real del tema (pasa por el ojo); si no hay tema, ilustracion marcada
        if "visual" not in s:
            s["visual"] = ({"template": "L_stock", "params": {"query": TOPIC_EN[0], "_auto": True}} if TOPIC_EN[0] else
                           {"template": "L_illustration", "params": {"prompt": s["narration"], "motion": "zoom_in", "_auto": True}})
    log(STAGE, "visuales: " + json.dumps({t: sum(s["visual"]["template"] == t for s in scenes) for t in CAT.get("templates", {})}))


def split_scenes(scenes: list[dict], hook_max: int = 9, max_words: int = 20) -> list[dict]:
    """Ritmo V3: un corte cada ~5 s. Frases largas se parten en dos tomas (en una coma o a la mitad); en el gancho, toda
    frase de mas de `hook_max` palabras se parte (cortes de 2-3 s). La narracion no cambia: solo se reparte."""
    out = []
    for sc in scenes:
        w = sc["narration"].split()
        lim = hook_max if sc.get("cold") else max_words
        if len(w) <= lim or sc.get("cta"):
            out.append(sc)
            continue
        mid = len(w) // 2
        cut = min((i for i in range(3, len(w) - 3) if w[i - 1].endswith((",", ";", ":"))), key=lambda i: abs(i - mid), default=mid)
        a, b = dict(sc), dict(sc)
        a["narration"], b["narration"] = " ".join(w[:cut]), " ".join(w[cut:])
        b.pop("chapter_start", None)
        out += [a, b]
    return out


def direct_hook(scenes: list[dict], title: str) -> None:
    """Los primeros ~15 s: el visual mas llamativo posible por toma (video real, recreacion o estudio con cifra)."""
    idx = [i for i, s in enumerate(scenes) if s.get("cold")]
    if not idx:
        return
    allowed = {_nn(a) for a in re.findall(r"\d[\d,.]*", " ".join(scenes[i]["narration"] for i in idx))}
    frases = json.dumps([{"i": i, "frase": scenes[i]["narration"]} for i in idx], ensure_ascii=False)
    for k in range(3):
        try:
            r = parse_json_loose(gemini_generate(HOOK.format(title=title, frases=frases), temperature=0.5))
            got = 0
            for v in r.get("scenes", []):
                i, tp, P = int(v.get("i", -1)), v.get("template"), v.get("params") or {}
                if i not in idx or tp not in ("L_stock", "L_sim", "L_studio", "L_map") or not isinstance(P, dict):
                    continue
                if tp == "L_sim" and not _ok_sim(P):
                    continue
                if tp == "L_stock" and not str(P.get("query", "")).strip():
                    continue
                nums = {_nn(x) for x in re.findall(r"\d[\d,.]*", _num_text(P))}
                if any(n not in allowed and len(n) > 1 for n in nums):
                    P.pop("counter", None); P.pop("tag", None)
                _clean_numbers(P)
                if tp == "L_studio" and not P.get("counter"):   # en el gancho el estudio solo vale con una cifra enorme
                    tp, P = "L_stock", {"query": P.get("subject") or P.get("query") or TOPIC_EN[0], "label": P.get("label")}
                scenes[i]["visual"] = {"template": tp, "params": P}
                got += 1
            log(STAGE, f"gancho: {got}/{len(idx)} tomas")
            if got >= len(idx) - 1:
                break
        except Exception as e:
            log(STAGE, f"gancho intento {k + 1}: {str(e)[:150]}")
    first = scenes[idx[0]].get("visual")
    if first and first["template"] == "L_stock":
        first["params"]["flash"] = True


def balance(scenes: list[dict]) -> None:
    """Topes de la mezcla V3 (el director a veces abusa de una plantilla): ilustraciones <=12 %, estudio <=22 %, fotos <=12 %.
    Lo que sobra se vuelve video real (si trae algo filmable) o se queda como estaba."""
    n = len(scenes)
    caps = {"L_illustration": 0.12, "L_studio": 0.22, "L_photo": 0.12}
    for tp, frac in caps.items():
        idx = [i for i, s in enumerate(scenes) if s.get("visual", {}).get("template") == tp and not s.get("cold")]
        for i in idx[int(frac * n):]:
            P = scenes[i]["visual"]["params"]
            q = P.get("query") or P.get("subject") or (None if P.get("_auto") else P.get("prompt"))
            if q:
                scenes[i]["visual"] = {"template": "L_stock", "params": {"query": " ".join(str(q).split()[:4]), "label": P.get("label")}}
    log(STAGE, "mezcla: " + json.dumps({t: sum(s.get("visual", {}).get("template") == t for s in scenes)
                                         for t in ("L_stock", "L_studio", "L_photo", "L_illustration", "L_sim", "L_map", "L_flow")}))


# ---------------------------------------------------------------- 4b. video real, fotos de archivo y objetos del estudio
PIX_USED: set = set()          # clips y fotos usados en ESTE video
USED_FILE = ROOT / "data" / "long_used.json"   # ... y en los anteriores: una toma no se repite nunca (Matheus, 28/12)
PAST: dict = load_json(USED_FILE, {}) or {}
PAST_IDS = {x for v in PAST.values() for x in v}
SERIES: dict = {}              # mismo autor y mismas etiquetas = misma toma con otro numero


def used(x) -> bool:
    return x in PIX_USED or str(x) in PAST_IDS


def dedupe_anims(scenes: list[dict]) -> None:
    """Autocorreccion: si el director repitio una animacion identica, esa escena pasa a otra imagen (video nuevo o ilustracion)."""
    sig, n = set(), 0
    for s in scenes:
        v = s["visual"]; P = v.get("params", {})
        if P.get("video_url") or P.get("image") or v["template"] in ("L_illustration", "L_stock"):
            continue
        z = json.dumps([v["template"], P], sort_keys=True, ensure_ascii=False)
        if z not in sig:
            sig.add(z)
            continue
        n += 1
        c = next((c for c in pixabay_video(str(P.get("subject") or TOPIC_EN[0]), float(s.get("duration", 5)))
                  if c["serie"] not in SERIES), None)
        if c:
            PIX_USED.add(c["pid"]); SERIES[c["serie"]] = -1
            s["visual"] = {"template": "L_stock", "params": {"video_url": c["video_url"], "ss": c["ss"]}}
        else:
            s["visual"] = {"template": "L_illustration", "params": {"prompt": f"{TOPIC_EN[0]}, {s['narration'][:120]}", "motion": "zoom_in"}}
    if n:
        log(STAGE, f"{n} animaciones repetidas cambiadas por tomas nuevas")


def unique_check(scenes: list[dict], item_id: str) -> None:
    """Ultimo candado: ningun clip, foto o imagen sale dos veces y ninguna animacion es identica a otra."""
    seen, sig = {}, {}
    for i, s in enumerate(scenes):
        P = s["visual"].get("params", {})
        for k in ("video_url", "image"):
            if P.get(k):
                if P[k] in seen:
                    raise RuntimeError(f"toma repetida en las escenas {seen[P[k]]} y {i}: {P[k][-60:]}")
                seen[P[k]] = i
        if not P.get("video_url") and not P.get("image"):
            z = json.dumps([s["visual"]["template"], P], sort_keys=True, ensure_ascii=False)
            if z in sig:
                raise RuntimeError(f"animacion identica en las escenas {sig[z]} y {i} ({s['visual']['template']})")
            sig[z] = i
    PAST[item_id] = sorted({str(x) for x in PIX_USED})
    log(STAGE, f"sin tomas repetidas: {len(seen)} clips e imagenes distintos, {len(sig)} animaciones distintas")


GENERIC = {"the", "a", "of", "and", "in", "on", "at", "with", "for", "to", "view", "shot", "close", "up", "closeup", "aerial",
           "slow", "motion", "background", "footage", "video", "night", "day", "city", "people", "old"}


def _stem(w: str) -> str:
    w = w.lower().strip(".,")
    return w[:-1] if len(w) > 4 and w.endswith("s") else w


def pixabay_video(query: str, need: float, n: int = 3) -> list[dict]:
    """Hasta n clips de Pixabay para la query (no repetidos, horizontales). Solo pasan los que comparten alguna palabra
    clave con la query en sus etiquetas (evita tomas bonitas pero sin relacion). Licencia Pixabay: uso comercial libre."""
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key or not query.strip():
        return []
    words = query.split()
    need_kw = {_stem(w) for w in words if _stem(w) not in GENERIC and len(w) > 2}
    out = []
    for q in dict.fromkeys([" ".join(words[:4]), " ".join(words[:2])]):
        if not q or len(out) >= n:
            continue
        try:
            r = requests.get("https://pixabay.com/api/videos/", timeout=30, params={
                "key": key, "q": q[:100], "per_page": 40, "safesearch": "true", "video_type": "film"})
            hits = r.json().get("hits", []) if r.ok else []
        except Exception as e:
            log(STAGE, f"pixabay '{q}': {str(e)[:100]}")
            continue
        ranked = []
        for h in hits:
            if used(h.get("id")) or any(h.get("id") == o["pid"] for o in out) or h.get("duration", 0) < need + 0.3:
                continue   # ya usado, o mas corto que la escena (se repetiria en bucle)
            tags = {_stem(t) for t in re.split(r"[,\s]+", str(h.get("tags", ""))) if t}
            if need_kw and not (need_kw & tags):
                continue
            v = h.get("videos", {})
            pick = next((v[k] for k in ("large", "medium") if v.get(k, {}).get("url") and v[k].get("width", 0) >= 1280
                         and v[k].get("width", 0) >= 1.5 * max(1, v[k].get("height", 1))), None)
            if not pick:
                continue
            thumb = next((v[k].get("thumbnail") for k in ("medium", "small", "large", "tiny") if v.get(k, {}).get("thumbnail")), None)
            score = (len(need_kw & tags), h.get("duration", 0) >= need + 0.6, pick.get("width", 0) >= 1920, h.get("downloads", 0))
            ranked.append((score, h, pick, thumb))
        ranked.sort(key=lambda x: x[0], reverse=True)
        for _, h, pick, thumb in ranked[:n - len(out)]:
            dur = float(h.get("duration", 0))
            ss = round(min(1.0, max(0.0, dur - need - 0.2)) if dur > need + 0.5 else 0.0, 2)
            out.append({"video_url": pick["url"], "ss": ss, "pid": h["id"], "thumb": thumb, "tags": h.get("tags", ""), "serie": f"{h.get('user_id')}|{h.get('tags', '')}"})
    return out


EYE = """Eres el editor de un documental de YouTube sobre: {topic}
Cada imagen es el primer cuadro de un VIDEO DE STOCK que va a salir mientras la voz dice la frase indicada. Decide si la
toma sirve para lo que dice la frase en el contexto del tema: o muestra lo que se nombra, o es una toma de apoyo creible
y relacionada (si la frase habla de un banco islandes, sirve un edificio de banco, billetes, una pantalla de bolsa, gente en
una oficina o un paisaje de Islandia). Rechaza solo lo que no tiene relacion o contradice: una fogata para una crisis, un
campo de flores, un mar al atardecer para una economia, una ciudad con letreros de otro pais, una guitarra.
TOMAS:
{shots}
Devuelve SOLO JSON: {{"shots": [{{"n": 0, "ok": true, "why": "max 8 palabras"}}]}}"""


def eye_check(items: list[tuple[int, str, str]], topic: str) -> dict[int, bool]:
    """items = [(n, frase, url_miniatura)] -> {n: ok}. Una llamada de Gemini con vision por cada 12 tomas."""
    from google.genai import types
    res = {}
    for a in range(0, len(items), 12):
        chunk, parts, desc = items[a:a + 12], [], []
        for n, frase, thumb in chunk:
            try:
                b = requests.get(thumb, timeout=30).content
                parts += [types.Part.from_text(text=f"Toma {n}:"), types.Part.from_bytes(data=b, mime_type="image/jpeg")]
                desc.append(f"Toma {n}: «{frase}»")
            except Exception:
                res[n] = True   # sin miniatura: no se puede juzgar, se deja
        if not desc:
            continue
        try:
            r = parse_json_loose(gemini_generate([EYE.format(topic=topic, shots="\n".join(desc))] + parts, temperature=0.1))
            for x in r.get("shots", []):
                res[int(x.get("n", -1))] = bool(x.get("ok"))
        except Exception as e:
            log(STAGE, f"ojo de stock: {str(e)[:120]}")
            for n, _, _ in chunk:
                res.setdefault(n, True)
    return res


def pixabay_photo(query: str, name: str) -> str | None:
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        return None
    try:
        r = requests.get("https://pixabay.com/api/", timeout=30, params={
            "key": key, "q": query[:100], "image_type": "photo", "orientation": "horizontal", "min_width": 1600,
            "safesearch": "true", "per_page": 10})
        for h in (r.json().get("hits", []) if r.ok else []):
            if used(h.get("id")):
                continue
            im = Image.open(io.BytesIO(requests.get(h["largeImageURL"], timeout=60).content))
            _cover169(im, 1920, 1080).save(JOB / "img" / f"{name}.jpg", quality=90)
            PIX_USED.add(h["id"])
            return f"img/{name}.jpg"
    except Exception as e:
        log(STAGE, f"pixabay foto '{query}': {str(e)[:100]}")
    return None


def assets(scenes: list[dict], topic: str = "", topic_en: str = "") -> None:
    """Consigue lo que piden L_stock (clip de Pixabay), L_photo (Wikimedia, con credito) y L_studio (objeto recortado)."""
    (JOB / "img").mkdir(parents=True, exist_ok=True)
    import importlib.util
    spec = importlib.util.spec_from_file_location("ill", Path(__file__).resolve().parent / "2_10_illustrate.py")
    ill = importlib.util.module_from_spec(spec); spec.loader.exec_module(ill)
    st = {"stock": 0, "stock_photo": 0, "photo": 0, "cutout": 0, "fallback": 0, "eye_no": 0}
    cands: dict[int, list] = {}

    def stock_fail(i, s, P):   # sin clip que sirva: ilustracion de lo mismo (o la imagen se rota despues)
        s["visual"] = {"template": "L_illustration", "params": {"prompt": f"{P.get('query') or ''}, {topic_en}".strip(", "),
                                                                "motion": "zoom_in", "label": P.get("label")}}
    for i, s in enumerate(scenes):
        v = s.get("visual") or {}
        P = v.get("params") or {}
        tp = v.get("template")
        if tp == "L_stock":
            cands[i] = pixabay_video(str(P.get("query", "")), float(s.get("duration", 5)))
            if not cands[i]:
                stock_fail(i, s, P); st["fallback"] += 1
        elif tp == "L_photo":
            pool = stock_pool([str(P.get("query", ""))], 8) if P.get("query") else []
            ok = False
            for u, cred in [x for x in pool if not used(x[0])][:3]:
                try:
                    im = Image.open(io.BytesIO(requests.get(u, headers=UA, timeout=60).content))
                    if im.width < 900:
                        continue
                    im.convert("RGB").save(JOB / "img" / f"h{i:03d}.jpg", quality=90)
                    P["image"], P["credit"] = f"img/h{i:03d}.jpg", cred[:80]
                    CREDITS.append(cred)
                    PIX_USED.add(u); ok = True; st["photo"] += 1
                    break
                except Exception as e:
                    log(STAGE, f"foto archivo {i}: {str(e)[:80]}")
            if not ok:   # sin foto de archivo: video real de lo mismo
                s["visual"] = {"template": "L_stock", "params": {"query": " ".join(str(P.get("query", s["narration"])).split()[:3]),
                                                                  "label": P.get("label")}}
                cands[i] = pixabay_video(s["visual"]["params"]["query"], float(s.get("duration", 5)))
                if not cands[i]:
                    s["visual"] = {"template": "L_studio", "params": {"icon": "image", "label": P.get("label")}}
                    st["fallback"] += 1
        elif tp == "L_studio" and P.get("subject"):
            try:
                if st["cutout"] >= MAX_CUTOUTS:
                    raise RuntimeError("tope de recortes")
                cut = None
                for k in range(2):
                    cut = ill.cutout(ill.render_any(ACTOR_STYLE.format(s=P["subject"]), 8000 + i + k))
                    if cut is not None:
                        break
                if cut is None:
                    raise RuntimeError("recorte dudoso")
                cut.thumbnail((1000, 1000))
                cut.save(JOB / "img" / f"o{i:03d}.png")
                P["image"] = f"img/o{i:03d}.png"; st["cutout"] += 1
            except Exception as e:
                log(STAGE, f"objeto estudio {i} ({P.get('subject')}): {str(e)[:100]}")
                P.setdefault("icon", "circle-info")
        if s["visual"]["template"] == "L_studio" and not P.get("image"):
            data = any(P.get(k) for k in ("counter", "steps", "hub", "tag"))
            if not data:   # sin objeto ni dato animado no hay nada que ver: mejor el video real del objeto
                q = P.get("subject") or TOPIC_EN[0]
                s["visual"] = {"template": "L_stock", "params": {"query": q, "label": P.get("label")}}
                cands[i] = pixabay_video(q, float(s.get("duration", 5)))
                if not cands[i]:
                    stock_fail(i, s, s["visual"]["params"]); st["fallback"] += 1
    # el ojo: cada clip se revisa contra su frase; si no sirve, el siguiente candidato; si ninguno, respaldo
    for rnd in range(4):
        tomados = set()
        for i in cands:            # dos escenas nunca compiten por el mismo clip ni por la misma serie
            cands[i] = [c for c in cands[i] if not used(c["pid"]) and c["serie"] not in SERIES]
            for k, c in enumerate(cands[i]):
                if c["pid"] not in tomados and c["serie"] not in tomados:
                    cands[i].insert(0, cands[i].pop(k)); tomados |= {c["pid"], c["serie"]}
                    break
            else:
                if cands[i] or scenes[i]["visual"]["template"] == "L_stock" and not scenes[i]["visual"]["params"].get("video_url"):
                    cands[i] = []
                    stock_fail(i, scenes[i], scenes[i]["visual"]["params"]); st["fallback"] += 1
        todo = [(i, c[0]) for i, c in cands.items() if c]
        if not todo:
            break
        ok = eye_check([(i, scenes[i]["narration"], c["thumb"]) for i, c in todo if c.get("thumb")], topic) if rnd < 3 else {}
        for i, c in todo:
            if ok.get(i, rnd < 3 and not c.get("thumb")):
                P = scenes[i]["visual"]["params"]
                P.update({k: c[k] for k in ("video_url", "ss")})
                PIX_USED.add(c["pid"]); SERIES[c["serie"]] = i; st["stock"] += 1
                cands[i] = []
            else:
                st["eye_no"] += 1
                cands[i] = cands[i][1:] if rnd < 3 else []
                if not cands[i]:
                    stock_fail(i, scenes[i], scenes[i]["visual"]["params"]); st["fallback"] += 1
    log(STAGE, "recursos: " + json.dumps(st))


# ---------------------------------------------------------------- 5. ilustraciones 16:9
DEAD: dict = {}


def flux_169(prompt: str, seed: int, hq: bool = False) -> Image.Image:
    """16:9. Cuota gratis de Cloudflare = 10k neuronas/dia: klein (caro) solo para la miniatura; escenas con schnell
    (barato, cuadrado recortado); si se acaba la cuota, Pollinations (gratis) directo en 16:9."""
    acc, tok = env("CLOUDFLARE_ACCOUNT_ID").strip(), env("CLOUDFLARE_API_TOKEN").strip()
    H = {"Authorization": f"Bearer {tok}"}
    full = f"{prompt}. {IMG_STYLE}"[:1900]
    errs = []
    if DEAD.get("cf"):   # cuota diaria de Cloudflare agotada en esta corrida: no gastar tiempo
        acc = ""
    if hq and acc:
        u = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
        r = requests.post(u, headers=H, files={"prompt": (None, full), "width": (None, "1344"), "height": (None, "768"),
                                               "steps": (None, "4"), "seed": (None, str(seed))}, timeout=120)
        d = r.json().get("result", {}) if r.ok else {}
        b = d.get("image") if isinstance(d, dict) else None
        if b:
            return Image.open(io.BytesIO(base64.b64decode(b))).convert("RGB")
        errs.append(f"klein {r.status_code}: {r.text[:120]}")
    if acc:
        u = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        r = requests.post(u, headers=H, json={"prompt": (full + ", wide cinematic framing")[:2000], "steps": 6}, timeout=120)
        if r.ok and r.json().get("result", {}).get("image"):
            im = Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")
            w, h = im.size
            nh = int(w * 9 / 16)
            return im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        errs.append(f"schnell {r.status_code}: {r.text[:120]}")
        if "daily free allocation" in r.text:
            DEAD["cf"] = True
    import urllib.parse
    for k in range(0 if DEAD.get("poll") else 4):
        try:
            r = requests.get("https://image.pollinations.ai/prompt/" + urllib.parse.quote(full[:900]), timeout=150, params={
                "width": 1344, "height": 768, "model": "flux", "seed": seed + k, "nologo": "true", "private": "true"})
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
                if im.width >= 1000:
                    return im
            errs.append(f"pollinations {r.status_code} {r.text[:60]}")
            if "FREE_LIMIT" in r.text:   # sin cuota en todo el dia: no seguir esperando
                DEAD["poll"] = True
                break
        except Exception as e:
            errs.append(f"pollinations: {str(e)[:80]}")
        time.sleep(12 + 12 * k)   # la version gratis limita la frecuencia
    raise RuntimeError(" | ".join(errs))


# ---- respaldo si se acaban las cuotas de IA: fotos libres (Wikimedia Commons -> Openverse) -> fondos hechos con codigo
UA = {"User-Agent": "FacelessFactory/1.0 (https://github.com/matheustescarolo-lab/faceless-factory)"}
CREDITS: list[str] = []
STOP = {"el", "la", "los", "las", "un", "una", "que", "qué", "por", "cómo", "como", "cuando", "cuándo", "donde", "dónde",
        "the", "how", "why", "del", "de", "y", "en", "se", "su", "sus", "lo", "historia", "misterio", "verdad", "caso"}


def _cover169(im: Image.Image, W: int = 1344, H: int = 756) -> Image.Image:
    im = im.convert("RGB")
    w, h = im.size
    if w / h > W / H:
        nw = int(h * W / H)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w * H / W)
        im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return im.resize((W, H), Image.LANCZOS)


def _queries(item: dict, script: dict) -> list[str]:
    """Busquedas para fotos del tema: nombres propios (lugares, personas, eventos) y luego frases completas."""
    text = f"{item.get('idea', '')}. {script.get('title', '')}"
    names = re.findall(r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü'-]+(?:\s+(?:de |del |la |of )?[A-ZÁÉÍÓÚÑ0-9][\wáéíóúñü'-]+)*", text)
    names = [x for x in dict.fromkeys(names) if x.lower() not in STOP and len(x) > 3]
    words = [w for w in re.findall(r"[\wáéíóúñü]+", item.get("idea", "")) if w.lower() not in STOP and len(w) > 3]
    q = ([script["topic_en"]] if script.get("topic_en") else []) + names[:4] + [" ".join(words[:4]), " ".join(words[:2])]
    return [x for x in dict.fromkeys(q) if x.strip()]


def _strip(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()[:50]


def stock_pool(queries: list[str], want: int) -> list[tuple[str, str]]:
    """(url, credito) de fotos con licencia libre que permite uso comercial y modificacion."""
    out, seen = [], set()
    for q in queries:
        if len(out) >= want:
            break
        try:
            r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
                "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
                "gsrnamespace": 6, "gsrlimit": 40, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600})
            pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
            for p in pages:
                ii = (p.get("imageinfo") or [{}])[0]
                lic = ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
                ll = lic.lower()
                if ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < 1000 \
                        or ii.get("width", 0) < 1.15 * ii.get("height", 1):
                    continue
                if not ll.startswith(("cc0", "public domain", "cc by", "cc-by", "pd")) or re.search(r"\b(nc|nd)\b", ll):
                    continue
                u = ii.get("thumburl") or ii.get("url")
                if u and u not in seen:
                    seen.add(u)
                    who = _strip(ii.get("extmetadata", {}).get("Artist", {}).get("value", "")) or "Wikimedia Commons"
                    out.append((u, f"{who} ({lic}, Wikimedia Commons)"))
        except Exception as e:
            log(STAGE, f"commons '{q}': {str(e)[:100]}")
    for q in queries:
        if len(out) >= want:
            break
        try:
            r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=30, params={
                "q": q, "license_type": "commercial,modification", "aspect_ratio": "wide", "size": "large", "page_size": 20})
            for x in r.json().get("results", []):
                u = x.get("url")
                if u and u not in seen and (x.get("width") or 1200) >= 1000:
                    seen.add(u)
                    lic = f"CC {str(x.get('license', '')).upper()} {x.get('license_version', '')}".replace("CC CC0", "CC0").strip()
                    out.append((u, f"{(x.get('creator') or x.get('source') or 'Openverse')[:50]} ({lic}, Openverse)"))
        except Exception as e:
            log(STAGE, f"openverse '{q}': {str(e)[:100]}")
    log(STAGE, f"fotos libres encontradas: {len(out)}")
    return out


def code_image(seed: int) -> Image.Image:
    """Ultimo recurso sin internet: fondo cinematografico abstracto (degradado, luces suaves, vineta y grano)."""
    from PIL import ImageFilter
    W, H = 1344, 756
    pals = [((18, 24, 38), (70, 52, 40), (230, 160, 90)), ((12, 28, 32), (40, 70, 72), (200, 220, 190)),
            ((30, 18, 22), (90, 40, 36), (240, 150, 110)), ((16, 18, 30), (50, 56, 96), (170, 190, 255)),
            ((26, 24, 18), (80, 70, 44), (250, 210, 140))]
    top, bot, glow = (np.array(c, float) for c in pals[seed % len(pals)])
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 1, H)[:, None, None]
    img = (1 - y) * top + y * bot + np.zeros((1, W, 3))
    yy, xx = np.mgrid[0:H, 0:W]
    for _ in range(int(rng.integers(3, 6))):
        cx, cy, r = rng.uniform(0, W), rng.uniform(0, H * 0.8), rng.uniform(140, 420)
        a = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))[..., None] * rng.uniform(0.15, 0.4)
        img = img * (1 - a) + glow * a
    v = 1 - 0.55 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)[..., None] / 2
    img = img * np.clip(v, 0.35, 1) + rng.normal(0, 5, (H, W, 1))
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))


def fill_missing(names: list[str], n: int, need_n: int, item: dict, script: dict) -> int:
    """Completa las imagenes que la IA no pudo hacer, para que el largo salga si o si."""
    d = JOB / "img"
    miss = [nm for nm in names if not (d / f"{nm}.jpg").exists()]
    if n < need_n and miss:
        log(STAGE, f"faltan {len(miss)} imagenes de IA: uso fotos libres del tema")
        pool = stock_pool(_queries(item, script), len(miss) + 6)
        for nm in miss:
            while pool:
                u, cred = pool.pop(0)
                if used(u):
                    continue
                PIX_USED.add(u)
                try:
                    r = requests.get(u, headers=UA, timeout=60)
                    im = Image.open(io.BytesIO(r.content))
                    if im.width < 900:
                        continue
                    _cover169(im).save(d / f"{nm}.jpg", quality=90)
                    CREDITS.append(cred)
                    n += 1
                    break
                except Exception as e:
                    log(STAGE, f"foto {u[-60:]}: {str(e)[:80]}")
    miss = [nm for nm in names if not (d / f"{nm}.jpg").exists()]
    if n < need_n and miss:
        log(STAGE, f"aun faltan: {need_n - n} fondos hechos con codigo")
        for k, nm in enumerate(miss[:need_n - n]):
            code_image(5000 + k).save(d / f"{nm}.jpg", quality=92)
            n += 1
    if not (d / "thumb.jpg").exists():   # miniatura: la mejor imagen disponible
        pool = sorted(d.glob("s*.jpg"))
        (shutil.copy(pool[0], d / "thumb.jpg") if pool else code_image(1).save(d / "thumb.jpg", quality=92))
    return n


def illustrate(scenes: list[dict], script: dict, item: dict | None = None) -> None:
    (JOB / "img").mkdir(parents=True, exist_ok=True)
    n = 0
    jobs = [("thumb", (script.get("thumbnail_prompt") or scenes[0]["narration"])
             + ", main subject large and sharp on the right third of the frame, darker empty left side, high contrast")]
    jobs += [(f"s{i:03d}", s["visual"]["params"].get("prompt") or s["narration"]) for i, s in enumerate(scenes)
             if s["visual"]["template"] == "L_illustration"]
    for name, prompt in (jobs[:MAX_IMAGES + 1] if MAX_IMAGES > 0 else []):
        try:
            im = flux_169(prompt, 4000 + n, hq=(name == "thumb"))
            im.save(JOB / "img" / f"{name}.jpg", quality=90)
            n += 1
        except Exception as e:
            log(STAGE, f"imagen {name} fallo: {str(e)[-260:]}")
    cap = MAX_IMAGES + 1 if MAX_IMAGES > 0 else 31   # MAX_IMAGES=0 (pruebas): ni una imagen de IA, todo con fotos libres
    need = min(len(jobs), cap)
    floor = min(need, max(8, int(0.6 * need))) if MAX_IMAGES > 0 else need
    n = fill_missing([nm for nm, _ in jobs[:cap]], n, floor, item or {}, script)
    if n < floor:   # ya no deberia pasar: los respaldos completan
        raise RuntimeError(f"solo {n}/{need} imagenes: no se publica (cuota de imagenes?)")
    for i, s in enumerate(scenes):
        if s["visual"]["template"] == "L_illustration":
            f = JOB / "img" / f"s{i:03d}.jpg"
            if f.exists():
                s["visual"]["params"]["image"] = f"img/{f.name}"
            else:   # sin imagen propia: otra foto que no haya salido; nunca se recicla una del mismo video
                P = s["visual"]["params"]
                q = " ".join(re.findall(r"[A-Za-z]+", str(P.get("prompt", "")))[:4])
                im = pixabay_photo(q, f"s{i:03d}") if q else None
                if not im:
                    for u, cred in [x for x in stock_pool([q] + _queries(item or {}, script)[:3], 60) if not used(x[0])]:
                        try:
                            ph = Image.open(io.BytesIO(requests.get(u, headers=UA, timeout=60).content))
                            if ph.width < 900:
                                continue
                            _cover169(ph, 1920, 1080).save(f, quality=90)
                            PIX_USED.add(u); CREDITS.append(cred); im = f"img/{f.name}"
                            break
                        except Exception as e:
                            log(STAGE, f"foto {i}: {str(e)[:80]}")
                if not im:
                    code_image(9000 + i).save(f, quality=92); im = f"img/{f.name}"
                P["image"] = im
                P["motion"] = ["pan_left", "pan_right", "zoom_out", "pan_up"][i % 4]
                P.pop("callouts", None)
    # objetos animados (recortados del fondo blanco)
    import importlib.util
    spec = importlib.util.spec_from_file_location("ill", Path(__file__).resolve().parent / "2_10_illustrate.py")
    ill = importlib.util.module_from_spec(spec); spec.loader.exec_module(ill)
    na = 0
    for i, s in enumerate(scenes):
        a = s["visual"]["params"].get("actor") if s["visual"]["template"] == "L_illustration" else None
        if not isinstance(a, dict) or not a.get("subject") or na >= 18:
            s["visual"]["params"].pop("actor", None)
            continue
        try:
            cut = None
            for k in range(2):
                img = ill.render_any(ACTOR_STYLE.format(s=a["subject"]), 7000 + i + k)
                cut = ill.cutout(img)
                if cut is not None:
                    break
            if cut is None:
                raise RuntimeError("recorte dudoso")
            cut.thumbnail((900, 900))
            cut.save(JOB / "img" / f"a{i:03d}.png")
            a["image"] = f"img/a{i:03d}.png"
            na += 1
        except Exception as e:
            log(STAGE, f"actor {i} ({a.get('subject')}) fallo: {str(e)[:120]}")
            s["visual"]["params"].pop("actor", None)
    log(STAGE, f"ilustraciones: {n}, objetos animados: {na}")


# ---------------------------------------------------------------- 6. job para el render
def build_job(item: dict, script: dict, scenes: list[dict], total: float) -> dict:
    fps, out = 24, []
    chapters = []
    for i, s in enumerate(scenes):
        st, du = s["start"], s["duration"]
        if s.get("chapter_start") and i > 0:
            if s["chapter_n"] > 0:
                chapters.append((st, s["chapter"]))
            cd = min(2.4, du * 0.45)
            out.append({"template": "L_chapter", "params": {
                        "number": f"Capítulo {s['chapter_n']}" if s["chapter_n"] > 0 else "",
                        "title": s["chapter"] if s["chapter_n"] > 0 else script["title"],
                                                             "image": s["visual"]["params"].get("image")},
                        "start": st, "duration": cd, "frames": int(round(cd * fps)) + 1, "sfx": "whoosh"})
            st, du = st + cd, du - cd
        out.append({"template": s["visual"]["template"], "params": s["visual"]["params"], "start": st, "duration": du,
                    "frames": int(round(du * fps)) + 1})
    return {"id": item["id"], "title": script["title"], "fps": fps, "style": "2d", "orientation": "landscape", "watermark": "@facelessfactorytv",
            "total": total, "words": load_json(JOB / "words.json", []), "scenes": out,
            "thumb": {"image": "img/thumb.jpg", "text": script.get("thumbnail_text", "")},
            "chapters": [[0.0, "Introducción"]] + [[round(a, 1), b] for a, b in chapters]}


def main() -> int:
    dry = "--dry" in sys.argv
    if "--img-test" in sys.argv:   # prueba barata de los respaldos de imagen (sin IA): --img-test "tema"
        (JOB / "img").mkdir(parents=True, exist_ok=True)
        n = fill_missing([f"s{i:03d}" for i in range(12)], 0, 12, {"idea": sys.argv[sys.argv.index("--img-test") + 1]}, {})
        log(STAGE, f"prueba: {n} imagenes | " + "; ".join(CREDITS)[:800])
        return 0
    q = ensure_queue()
    want = sys.argv[sys.argv.index("--id") + 1] if "--id" in sys.argv else None
    item = next((i for i in q["items"] if (i["id"] == want if want else i["status"] == "pending")), None)
    if not item:
        log(STAGE, "no hay temas")
        return 1
    log(STAGE, f"tema: {item['idea']}")
    shutil.rmtree(JOB, ignore_errors=True); JOB.mkdir(parents=True)
    script = make_script(item)
    if "--cold-test" in sys.argv:   # prueba barata: solo guion + recreacion animada
        sc = [{"narration": x, "cold": True} for x in script.get("cold_open", [])]
        direct_cold(sc, script.get("title", ""))
        print("COLD_JSON=" + json.dumps({"title": script.get("title"), "scenes": sc}, ensure_ascii=False))
        return 0
    scenes = []
    for sent in (script.get("cold_open") or [])[:8]:
        if str(sent).strip():
            scenes.append({"narration": str(sent).strip(), "chapter": "Introducción", "chapter_n": -1, "cold": True})
    for n, ch in enumerate(script["chapters"]):
        for k, sent in enumerate(ch.get("scenes", [])):
            if str(sent).strip():
                scenes.append({"narration": str(sent).strip(), "chapter": ch.get("title", ""), "chapter_n": n,
                               "chapter_start": k == 0})
    if script.get("question"):
        scenes.append({"narration": script["question"], "chapter": "Cierre", "chapter_n": len(script["chapters"]), "cta": True})
    scenes = split_scenes(scenes)
    log(STAGE, f"{len(scenes)} tomas (gancho: {sum(1 for x in scenes if x.get('cold'))})")
    total = voice(scenes)
    if total < MIN_SECONDS:
        log(STAGE, f"{total:.0f}s < {MIN_SECONDS}s: narrando mas pausado")
        total = voice(scenes, "-4%")
    TOPIC[0] = f"{item['idea']} ({script.get('topic_en', '')})"
    TOPIC_EN[0] = " ".join(str(script.get("topic_en", "")).split()[:4])
    direct_hook(scenes, TOPIC[0])
    direct(scenes)
    balance(scenes)
    for s in scenes:
        if s.get("cta"):
            s["visual"] = {"template": "L_quote", "params": {"name": "¿Y tú qué opinas?", "quote": script["question"],
                                                             "icon": "comments"}}
    assets(scenes, f"{item['idea']} ({script.get('title', '')})", str(script.get("topic_en", "")))
    dedupe_anims(scenes)
    illustrate(scenes, script, item)
    unique_check(scenes, item["id"])
    job = build_job(item, script, scenes, total)
    save_json(JOB / "job.json", job)
    LDIR.mkdir(parents=True, exist_ok=True)
    meta = {k: script.get(k) for k in ("title", "description", "tags", "question", "thumbnail_text")}
    meta.update({"id": item["id"], "idea": item["idea"], "chapters": job["chapters"], "minutes": round(total / 60, 2),
                 "scenes": [s["narration"] for s in scenes], "notes": script.get("notes", "")[:6000]})
    if CREDITS:   # licencias CC BY / BY-SA piden atribucion
        meta["credits"] = ("Imágenes: " + "; ".join(dict.fromkeys(CREDITS)))[:1200]
    if PIX_USED:
        meta["credits"] = (meta.get("credits", "") + "\nVideos y fotos de stock: Pixabay (pixabay.com).").strip()
    save_json(LDIR / f"{item['id']}.json", meta)
    if not dry:
        item["status"] = "rendering"
        save_json(QUEUE, q)
        save_json(USED_FILE, PAST)
    log(STAGE, f"listo: {job['title']} ({total / 60:.1f} min, {len(job['scenes'])} tomas)")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"id={item['id']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
