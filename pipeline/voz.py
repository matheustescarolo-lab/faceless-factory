"""VOZ OFICIAL (Matheus, 28-dic-2026): Gemini TTS, voz Fenrir, locutor mexicano. Shorts y largos.

  - Una sola TOMA completa por guion (o por bloque de capitulos): la entonacion es continua. NUNCA partir una frase en pedazos.
  - Whisper ubica cada frase dentro de la toma y comprueba que se dijo lo mismo que el guion; si no, se repite.
  - Si no hay cuota, falla: no se cambia de voz a escondidas (auto_retry y el guardian lo reintentan).
"""
from __future__ import annotations

import base64
import difflib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from common import env, find_binary, log

STAGE = "voz"
VOICE = "Fenrir"
MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")   # cuota aparte cada uno
# 29-dic-2026 (Matheus): en el video del caza la voz sonaba con miedo y bajito. La voz NARRA con seguridad; no actua el susto de la escena.
FIRME = ("Voz firme, segura y bien proyectada, a volumen alto y parejo desde la primera hasta la última palabra, como locutor de "
         "televisión que domina el tema. Está emocionado por contarlo, siempre confiado y con energía; las frases cortas y las "
         "exclamaciones van con fuerza y a plena voz. ")
STYLE = ("Locutor mexicano nativo de Ciudad de México, unos 30 años. Español de México auténtico, cero acento extranjero. " + FIRME +
         "Ritmo ágil, frases de corrido sin arrastrar palabras; sube en las preguntas y remata con autoridad.")
STYLE_LONG = ("Locutor mexicano nativo de Ciudad de México, unos 30 años. Español de México auténtico, cero acento extranjero. "
              "Narra un documental. " + FIRME + "Ritmo ágil y natural, frases de corrido; sube en las preguntas y remata con autoridad.")
SR = 24000


class SinCuota(RuntimeError):
    pass


def _ask(model: str, text: str, style: str) -> bytes:
    body = {"model": model, "input": [{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": [
        {"type": "speech_metadata", "style": style}]}]}], "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": env("GEMINI_VOICE", VOICE)}]}}
    rq = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/interactions", json.dumps(body).encode(),
                                {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    try:
        r = json.load(urllib.request.urlopen(rq, timeout=300))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {e.read().decode(errors='ignore')[:500]}") from None
    a = [x["data"] for t in r.get("steps", []) if t.get("type") == "model_output" for x in t.get("content", []) if x.get("type") == "audio"]
    if not a:
        raise RuntimeError("respuesta sin audio")
    return base64.b64decode(a[-1])


def _pcm(raw: bytes) -> np.ndarray:
    out = subprocess.run([find_binary("ffmpeg"), "-v", "error", "-i", "-", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         input=raw, capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


_W = [None]
_EXTRA = [2]      # tomas de mas por corrida si la voz susurra (la cuota gratis es de 10 al dia por modelo)


def _hear(x: np.ndarray, prompt: str) -> list[dict]:
    from faster_whisper import WhisperModel
    if _W[0] is None:
        _W[0] = WhisperModel(env("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
    pcm = subprocess.run([find_binary("ffmpeg"), "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-ar", "16000", "-f", "f32le", "-"],
                         input=x.tobytes(), capture_output=True, check=True).stdout
    seg, _ = _W[0].transcribe(np.frombuffer(pcm, np.float32), language="es", word_timestamps=True, initial_prompt=prompt[:600],
                              vad_filter=False, beam_size=5, condition_on_previous_text=False)
    return [{"text": w.word.strip(), "start": float(w.start), "end": float(w.end)} for s in seg for w in (s.words or []) if w.word.strip()]


def _n(t: str) -> str:
    return re.sub(r"[^\w]", "", t.lower())


def _match(script: list[str], heard: list[dict]) -> tuple[float, list[dict]]:
    """Parecido 0-1 y tiempo de cada palabra del guion (las que whisper escribe distinto, p. ej. cifras, se reparten)."""
    a, b = [_n(t) for t in script], [_n(w["text"]) for w in heard]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out: list = [None] * len(script)
    for bl in sm.get_matching_blocks():
        for k in range(bl.size):
            out[bl.a + k] = (heard[bl.b + k]["start"], heard[bl.b + k]["end"])
    end = heard[-1]["end"] if heard else 0.0
    i = 0
    while i < len(out):
        if out[i] is None:
            j = i
            while j < len(out) and out[j] is None:
                j += 1
            t0, t1 = (out[i - 1][1] if i else 0.0), (out[j][0] if j < len(out) else end)
            u = np.cumsum([0] + [len(x) + 1 for x in script[i:j]])
            u = u / u[-1] * max(t1 - t0, .05 * (j - i)) + t0
            for k in range(i, j):
                out[k] = (float(u[k - i]), float(u[k - i + 1]))
            i = j
        else:
            i += 1
    la, lb = "".join(a), "".join(b)
    ratio = difflib.SequenceMatcher(None, la, lb, autojunk=False).ratio()
    return ratio, [{"text": t, "start": s, "end": max(e, s + .04)} for t, (s, e) in zip(script, out)]


def _level(x: np.ndarray) -> np.ndarray:
    h = SR // 100
    c = np.cumsum(np.r_[0, x.astype(np.float64) ** 2])
    n = max(len(x) // h - 2, 1)
    return np.sqrt((c[np.arange(n) * h + 2 * h] - c[np.arange(n) * h]) / (2 * h))


def _cuts(x: np.ndarray, words: list[dict], counts: list[int]) -> list[tuple[float, float]]:
    """Inicio y fin real de cada frase: el silencio mas claro entre la ultima palabra de una y la primera de la siguiente."""
    r = _level(x)
    thr = np.percentile(r, 95) * .045
    on = np.flatnonzero(r > thr)
    k, lim = 0, []
    for c in counts[:-1]:
        k += c
        a, b = words[k - 1], words[k]
        lo, hi = int(max((a["start"] + a["end"]) / 2, 0) * 100), int((b["start"] + b["end"]) / 2 * 100)
        lo, hi = max(lo - 12, 0), min(max(hi + 12, lo + 20), len(r) - 1)
        q = r[lo:hi] <= thr
        best, i = (0, (lo + hi) // 2, (lo + hi) // 2), 0
        while i < len(q):
            if q[i]:
                j = i
                while j < len(q) and q[j]:
                    j += 1
                if j - i > best[0]:
                    best = (j - i, lo + i, lo + j)
                i = j
            else:
                i += 1
        if best[0] == 0:
            m = lo + int(np.argmin(r[lo:hi]))
            best = (1, m, m + 1)
        lim.append((best[1] / 100, best[2] / 100))
    st = [on[0] / 100] + [b for _, b in lim]
    en = [a for a, _ in lim] + [on[-1] / 100 + .02]
    return list(zip(st, en))


def _soplo(y: np.ndarray) -> tuple[float, float]:
    """(aire, nivel) en dB. Aire = energia de 5-8 kHz contra 80-4000 Hz: voz plena < -14; un susurro pasa de -6."""
    n, h = 960, 240
    if len(y) < 4 * n:
        return -20.0, -99.0
    X = np.lib.stride_tricks.sliding_window_view(y, n)[::h]
    r = np.sqrt((X ** 2).mean(1))
    on = r > np.percentile(r, 95) * .1
    P = (np.abs(np.fft.rfft(X[on] * np.hanning(n))) ** 2).mean(0)
    f = np.fft.rfftfreq(n, 1 / SR)
    b = lambda lo, hi: P[(f >= lo) & (f < hi)].sum() + 1e-12
    return float(10 * np.log10(b(5000, 8000) / b(80, 4000))), float(20 * np.log10(np.sqrt((r[on] ** 2).mean()) + 1e-9))


def firmeza(clips: list[np.ndarray]) -> tuple[float, list[int]]:
    """Que tan susurrada sale la toma (0 = firme) y que frases fallan."""
    q = [_soplo(c) for c in clips]
    med = float(np.median([l for _, l in q]))
    tot, _ = _soplo(np.concatenate(clips))
    bad = [i for i, (a, l) in enumerate(q) if a > -6 or l < med - 6]
    pen = max(tot + 13.5, 0) + sum(max(a + 6, 0) + max(med - 6 - l, 0) for a, l in q)
    return round(pen, 2), bad


def _parejo(clips: list[np.ndarray]) -> list[np.ndarray]:
    """Todas las frases al mismo volumen (ajuste maximo de 7 dB) y sin saturar."""
    ls = [_soplo(c)[1] for c in clips]
    med = float(np.median([l for l in ls if l > -90] or [-20]))
    out = [c * 10 ** (np.clip(med - l, -7, 7) / 20) if l > -90 else c for c, l in zip(clips, ls)]
    pk = max(float(np.abs(c).max()) for c in out)
    return [(c * min(1.0, .97 / pk)).astype(np.float32) for c in out]


def _split(x: np.ndarray, words: list[dict], counts: list[int]) -> tuple[list[np.ndarray], list[list[dict]]]:
    cuts, clips, ws, i = _cuts(x, words, counts), [], [], 0
    f = SR // 100
    for (a, b), c in zip(cuts, counts):
        a0 = max(a - .03, 0)
        y = x[int(a0 * SR): int((b + .08) * SR)].copy()
        if len(y) > 4 * f:
            y[:f] *= np.linspace(0, 1, f)
            y[-3 * f:] *= np.linspace(1, 0, 3 * f)
        clips.append(y)
        d = len(y) / SR
        ws.append([{"text": w["text"], "start": round(min(max(w["start"] - a0, 0), d - .05), 3),
                    "end": round(min(max(w["end"] - a0, .05), d), 3)} for w in words[i:i + c]])
        i += c
    return clips, ws


def take(lines: list[str], style: str = STYLE, floor: float = 0.86) -> tuple[list[np.ndarray], list[list[dict]]]:
    """Graba todas las frases de corrido. Devuelve por frase: su audio y sus palabras con tiempo relativo."""
    lines = [re.sub(r"\s+", " ", x).strip() for x in lines]
    # pausa solo donde termina la idea; una frase repartida en dos tomas se dice de corrido
    text = "".join(x + (" <short pause>\n" if re.search(r"[.!?…:][»\")]*$", x) else " ") for x in lines).strip()
    text = re.sub(r"\s*<short pause>$", "", text)
    script = [w for x in lines for w in x.split()]
    counts = [len(l.split()) for l in lines]
    best, last, dead = None, None, set()
    for k in range(5):
        mods = [m for m in MODELS if m not in dead]
        if not mods:
            break
        m = mods[0]
        try:
            x = _pcm(_ask(m, text, style))
        except Exception as e:
            last = str(e)
            log(STAGE, f"{m}: {last[:260]}")
            if last[:3] in ("404", "403", "400") or (last[:3] == "429" and re.search(r"PerDay|per day|limit: 0", last)):
                dead.add(m)
            else:
                time.sleep(35 if last[:3] == "429" else 8)
            continue
        ratio, words = _match(script, _hear(x, " ".join(lines)))
        log(STAGE, f"toma {k + 1} ({m}, {env('GEMINI_VOICE', VOICE)}): {len(x) / SR:.1f}s, parecido con el guion {ratio:.2f}")
        if ratio < floor:
            if best is None or (best[1] is None and ratio > best[0]):
                best = (ratio, None, *(_split(x, words, counts) if ratio >= .70 else ([], [])))
            continue
        clips, ws = _split(x, words, counts)
        pen, bad = firmeza(clips)
        log(STAGE, f"firmeza: {'ok' if not pen else f'susurra ({pen}) en frases {bad}'}")
        if best is None or best[1] is None or pen < best[1]:
            best = (ratio, pen, clips, ws)
        if not pen or _EXTRA[0] <= 0:
            break
        _EXTRA[0] -= 1
    if best is None:
        raise SinCuota(f"no hubo voz {VOICE}: {last}")
    if best[0] < 0.70:
        raise RuntimeError(f"la voz no dice el guion (parecido {best[0]:.2f})")
    return _parejo(best[2]), best[3]
