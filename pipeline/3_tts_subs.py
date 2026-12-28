"""Etapa 3: voz + subtitulos palabra a palabra + props para Remotion.

  - Voz por escena con ElevenLabs (si ELEVENLABS_API_KEY) o edge-tts (gratis).
  - Se concatenan las escenas con pausas y se ajusta la duracion total a 45-60 s.
  - faster-whisper (word_timestamps) obtiene el tiempo de cada palabra.
Salida: work/voice.wav, work/subs.json, work/props.json
"""
from __future__ import annotations

import asyncio
import hashlib
import random
import difflib
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import requests

from common import ASSETS, WORK, env, find_binary, load_config, load_json, log, run, save_json

STAGE = "3_tts"
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
SR = 44100
LEAD_IN = 0.25      # silencio inicial
GAP = 0.28          # pausa entre frases (referencia: ~265 ms, pocas pero claras)
TWIST_PAUSE = 0.45  # pausa dramatica antes del dato sorpresa
TAIL = 1.2          # cola final
TTS_DIR = WORK / "tts"


# ------------------------------------------------------------------ TTS
def tts_elevenlabs(text: str, out: Path) -> None:
    voice = env("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB")
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": env("ELEVENLABS_API_KEY"), "Content-Type": "application/json"},
        json={"text": text, "model_id": env("ELEVENLABS_MODEL", "eleven_multilingual_v2"),
              "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35, "use_speaker_boost": True}},
        timeout=120,
    )
    r.raise_for_status()
    out.write_bytes(r.content)


# VOZ OFICIAL desde el 28-dic-2026: Gemini TTS "Fenrir" (pipeline/voz.py), una toma completa por guion. Lo de abajo (edge-tts) solo se usa con TTS_ENGINE=edge.
# Voz anterior (elegida por Matheus el 25-dic-2026 tras escuchar las muestras; antes, es-ES-AlvaroNeural +4 %):
# edge-tts es-MX-JorgeNeural, rate +10 % (habla ~5.5 % mas lento que Alvaro: asi queda a la misma velocidad), pitch -4 Hz, ritmo por escena (scene_rate) + VOICE_FX. No cambiar sin su OK.
DEFAULT_VOICE, DEFAULT_RATE, DEFAULT_PITCH = "es-MX-JorgeNeural", "+10%", "-4Hz"


async def _edge(text: str, out: Path, voice: str, rate: str, pitch: str) -> None:
    import edge_tts

    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


# Pronunciacion: la voz es en español; los términos en inglés se escriben como se dicen (solo para el audio, los subtítulos no cambian)
PRONUNCIATION = [
    (r"S\s*&\s*P\s*500", "ese and pi quinientos"), (r"S\s*&\s*P", "ese and pi"), (r"Wall Street", "Wol Strit"),
    (r"Lehman Brothers", "Líman Brózers"), (r"Lehman", "Líman"), (r"Nasdaq", "Násdac"), (r"Dow Jones", "Dau Yóns"),
    (r"Warren Buffett", "Guórren Báfet"), (r"Buffett", "Báfet"), (r"Berkshire", "Bérkshair"), (r"Bitcoin", "Bitcóin"),
    (r"Apple", "Ápel"), (r"Google", "Gúgol"), (r"Amazon", "Ámazon"), (r"Microsoft", "Máicrosoft"), (r"Nvidia", "Envidia"),
    (r"Meta", "Meta"), (r"Netflix", "Nétflix"), (r"ETFs", "e te efes"), (r"ETF", "e te efe"), (r"IPO", "i pe o"),
    (r"COVID(-19)?", "cóvid"), (r"T-?Bills?", "bonos del Tesoro"), (r"trading", "tréiding"), (r"trader", "tréider"),
    (r"stock", "estoc"), (r"crash", "crash"), (r"Black Monday", "el Lunes Negro"),
]


def tts_text(text: str) -> str:
    """Texto que se manda a la voz: pronunciación en español y decimales leídos como 'punto'."""
    for pat, rep in PRONUNCIATION:
        text = re.sub(rf"(?<![\w&]){pat}(?![\w])", rep, text, flags=re.IGNORECASE)
    text = re.sub(r"(\d+)\.(\d+)(?=\s*(veces|%|por ciento))", r"\1 punto \2", text)
    return text


def scene_rate(base: str, idx: int, total: int, narration: str) -> str:
    """Prosodia pareja (estilo referencia): mismo ritmo en todo el video; cifras y cierre apenas más lentos."""
    b = int(re.sub(r"[^-\d]", "", base) or 0)
    if re.search(r"\d|mil|millón|millones|%", narration):
        b -= 2
    if idx == total - 1:
        b -= 2
    return f"{b:+d}%"


def tts_edge(text: str, out: Path, rate: str | None = None) -> None:
    voice = env("EDGE_TTS_VOICE", DEFAULT_VOICE)
    rate = rate or env("EDGE_TTS_RATE", DEFAULT_RATE)
    pitch = env("EDGE_TTS_PITCH", DEFAULT_PITCH)
    last = None
    for attempt in range(3):
        try:
            asyncio.run(_edge(text, out, voice, rate, pitch))
            if out.exists() and out.stat().st_size > 1000:
                return
        except Exception as e:  # red inestable
            last = e
            log(STAGE, f"edge-tts reintento {attempt + 1}: {e}")
    raise RuntimeError(f"edge-tts fallo: {last}")


def tts_espeak(text: str, out: Path) -> None:
    """Solo pruebas offline (voz robotica). TTS_ENGINE=espeak."""
    wav = out.with_suffix(".espeak.wav")
    run([find_binary("espeak-ng"), "-v", "es-419", "-s", "175", "-w", str(wav), text])
    run([find_binary("ffmpeg"), "-y", "-loglevel", "error", "-i", str(wav), str(out)])


def synthesize(text: str, out: Path, rate: str | None = None) -> str:
    engine = env("TTS_ENGINE", "edge").lower()  # fija la voz oficial aunque se agreguen secrets de ElevenLabs
    if engine == "espeak":
        tts_espeak(text, out)
        return "espeak"
    if engine in ("auto", "elevenlabs") and env("ELEVENLABS_API_KEY"):
        try:
            tts_elevenlabs(text, out)
            return "elevenlabs"
        except Exception as e:
            log(STAGE, f"ElevenLabs fallo ({e}); usando edge-tts")
    tts_edge(text, out, rate)
    return "edge-tts"


# ------------------------------------------------------------------ audio utils
def to_pcm(src: Path, tempo: float = 1.0) -> np.ndarray:
    dst = src.with_suffix(".wav")
    af = ["-af", f"atempo={tempo:.4f}"] if abs(tempo - 1) > 1e-3 else []
    run([find_binary("ffmpeg"), "-y", "-loglevel", "error", "-i", str(src), *af, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)])
    with wave.open(str(dst), "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    # recortar silencios al inicio/fin para un ritmo mas apretado
    idx = np.where(np.abs(data) > 0.01)[0]
    if len(idx):
        data = data[max(0, idx[0] - int(0.03 * SR)): idx[-1] + int(0.08 * SR)]
    return data


def write_wav(path: Path, data: np.ndarray) -> None:
    peak = float(np.abs(data).max() or 1)
    data = data / peak * 0.92  # normalizar
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(data, -1, 1) * 32767).astype(np.int16).tobytes())


VOICE_FX = ("highpass=f=70,equalizer=f=170:t=q:w=1.1:g=2.5,equalizer=f=3300:t=q:w=1.4:g=2,"
            "deesser=i=0.35,acompressor=threshold=0.1:ratio=2.8:attack=6:release=120:makeup=1.6,"
            "aecho=0.88:0.55:28|46:0.07|0.04,alimiter=limit=0.95")


def voice_fx(path: Path) -> None:
    """Cadena tipo locutor: cuerpo en graves, presencia, compresion suave y un poco de sala (menos robotico)."""
    if env("VOICE_FX", "1") != "1":
        return
    tmp = path.with_name("voice_fx.wav")
    try:
        run([find_binary("ffmpeg"), "-y", "-loglevel", "error", "-i", str(path), "-af", VOICE_FX, "-ar", str(SR), "-ac", "1",
             "-c:a", "pcm_s16le", str(tmp)])
        tmp.replace(path)
    except Exception as e:
        log(STAGE, f"voice_fx omitido: {e}")


def clamp_to_scenes(words: list[dict], scenes: list[dict]) -> list[dict]:
    """Evita desfase: cada palabra debe caer dentro del audio de su escena; si una escena se desalineó, se reparte."""
    out, k = [], 0
    for s in scenes:
        n = len(s["narration"].split())
        ws = words[k:k + n]
        k += n
        a, b = s["audio_start"], s["audio_start"] + s["audio_dur"]
        bad = sum(1 for w in ws if w["start"] < a - 0.25 or w["end"] > b + 0.35)
        if len(ws) != n or bad > 0.25 * max(1, n):
            ws = proportional_words([s])
        else:
            for w in ws:
                w["start"] = min(max(w["start"], a), b - 0.05)
                w["end"] = min(max(w["end"], w["start"] + 0.05), b + 0.2)
        out += ws
    return out


# ------------------------------------------------------------------ subtitulos
def whisper_words(audio: Path, prompt: str, language: str) -> list[dict]:
    from faster_whisper import WhisperModel

    model_name = env("WHISPER_MODEL", "base")
    log(STAGE, f"faster-whisper ({model_name}) transcribiendo...")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    # Decodificar con ffmpeg (16 kHz mono float32) en lugar de PyAV: evita incompatibilidades de versiones de 'av'
    pcm = subprocess.run([find_binary("ffmpeg"), "-loglevel", "error", "-i", str(audio), "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    samples = np.frombuffer(pcm, dtype=np.float32)
    segments, _ = model.transcribe(samples, language=language, word_timestamps=True,
                                   initial_prompt=prompt[:800], vad_filter=False, beam_size=5)
    words = []
    for seg in segments:
        for w in seg.words or []:
            t = w.word.strip()
            if t:
                words.append({"text": t, "start": round(w.start, 3), "end": round(w.end, 3)})
    return words


def _norm(t: str) -> str:
    return re.sub(r"[^\w]", "", t.lower())


def _spread(tokens: list[str], start: float, end: float) -> list[dict]:
    total = sum(len(t) + 1 for t in tokens) or 1
    out, t = [], start
    for tok in tokens:
        d = (end - start) * (len(tok) + 1) / total
        out.append({"text": tok, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out


def align_to_script(script: list[str], heard: list[dict]) -> list[dict]:
    """Usa el texto exacto del guion con los tiempos de whisper (corrige ortografia y numeros partidos)."""
    sm = difflib.SequenceMatcher(None, [_norm(t) for t in script], [_norm(w["text"]) for w in heard], autojunk=False)
    out: list[dict] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                w = heard[j1 + k]
                out.append({"text": script[i1 + k], "start": w["start"], "end": w["end"]})
        elif i2 > i1:
            if j2 > j1:
                start, end = heard[j1]["start"], heard[j2 - 1]["end"]
            else:
                start = out[-1]["end"] if out else 0.0
                end = heard[j1]["start"] if j1 < len(heard) else start + 0.35 * (i2 - i1)
            if end - start < 0.12 * (i2 - i1):
                end = start + 0.12 * (i2 - i1)
            out += _spread(script[i1:i2], start, end)
    for a, b in zip(out, out[1:]):  # tiempos monotonos
        if b["start"] < a["start"]:
            b["start"] = a["start"]
        b["end"] = max(b["end"], b["start"] + 0.05)
    return out


def proportional_words(scenes: list[dict]) -> list[dict]:
    """Respaldo: reparte las palabras del guion segun su longitud dentro de cada clip."""
    words = []
    for s in scenes:
        toks = s["narration"].split()
        total = sum(len(t) + 1 for t in toks) or 1
        t = s["audio_start"]
        for tok in toks:
            d = s["audio_dur"] * (len(tok) + 1) / total
            words.append({"text": tok, "start": round(t, 3), "end": round(t + d, 3)})
            t += d
    return words


# ------------------------------------------------------------------ main
def main() -> int:
    cfg = load_config()
    vcfg = cfg.get("video", {})
    fps = int(vcfg.get("fps", 30))
    min_s, max_s = float(vcfg.get("min_seconds", 45)), float(vcfg.get("max_seconds", 60))
    sb = load_json(WORK / "storyboard.json")
    if not sb:
        log(STAGE, "ERROR: falta work/storyboard.json")
        return 1
    scenes = sb["scenes"]
    TTS_DIR.mkdir(parents=True, exist_ok=True)

    engine = None
    mp3s = []
    gem = env("TTS_ENGINE", "gemini").lower() == "gemini"
    if gem:
        import voz
    voice_id = "|".join([env("TTS_ENGINE", "edge"), env("EDGE_TTS_VOICE", DEFAULT_VOICE), env("EDGE_TTS_RATE", DEFAULT_RATE),
                         env("EDGE_TTS_PITCH", DEFAULT_PITCH), env("ELEVENLABS_VOICE_ID")])
    base_rate = env("EDGE_TTS_RATE", DEFAULT_RATE)
    for i, s in enumerate(scenes if not gem else []):
        text = tts_text(s["narration"])
        rate = scene_rate(base_rate, i, len(scenes), s["narration"])
        h = hashlib.md5((voice_id + "|" + rate + "|" + text).encode()).hexdigest()[:12]
        p = TTS_DIR / f"{h}.mp3"
        if p.exists() and p.stat().st_size > 1000:
            engine = engine or "cache"
        else:
            engine = synthesize(text, p, rate)
        mp3s.append(p)
    if gem:
        raw, gwords = voz.take([s["narration"] for s in scenes])
        engine = f"gemini {voz.VOICE}"
        clips = [np.interp(np.arange(int(len(c) * SR / voz.SR)) * voz.SR / SR, np.arange(len(c)), c).astype(np.float32) for c in raw]
    else:
        clips = [to_pcm(p) for p in mp3s]
    log(STAGE, f"Voz generada con {engine} ({len(clips)} clips)")
    speech = sum(len(c) for c in clips) / SR
    twist_indices = {
        i for i in range(len(scenes) - 1)
        if (i + 1 in (9, 10, 11) and scenes[i + 1].get("sfx") in ("impact", "riser", "ding")) or (i + 1 == 9)
    }
    twist_extra = max(0.0, TWIST_PAUSE - GAP) * len(twist_indices)
    corto = str(sb.get("format", "")) == "corto"   # 30-45 s: arranca hablando y acaba pegado al inicio (se repite sin hueco); nunca se acelera la voz
    lead = 0.08 if corto else LEAD_IN
    if corto:
        twist_indices, twist_extra, max_s = set(), 0.0, 45.0
    else:      # guiones viejos y avances del video largo: su propia duracion, sin acelerar la voz para que quepan en 45 s
        min_s, max_s = 45.0, 88.0
    fixed = LEAD_IN + GAP * (len(clips) - 1) + twist_extra + TAIL
    tempo = 1.0
    if str(sb.get("format", "")) == "v2":   # v2 admite hasta 88 s: no acelerar la voz antes de tiempo
        max_s = 50.0 if str(sb.get("topic_id", sb.get("id", ""))).startswith("rayo01") else 88.0
    if speech + fixed > max_s - 1.2 and not corto and not gem:
        tempo = min(1.10, speech / max(1.0, max_s - 1.4 - fixed))  # acelerar poco: si no, la voz suena cortada
        log(STAGE, f"Narracion de {speech:.1f}s demasiado larga: acelerando x{tempo:.3f}")
        clips = [to_pcm(p, tempo) for p in mp3s]
        speech = sum(len(c) for c in clips) / SR

    gap, tail = GAP, TAIL
    if str(sb.get("format", "")) == "v2":  # v2: 60-85 s (Facebook Reels por API acepta hasta 90 s); cola minima para el bucle
        min_s, max_s = (20.0, 50.0) if str(sb.get("topic_id", sb.get("id", ""))).startswith("rayo01") else (58.0, 88.0)
        gap, tail = min(GAP, 0.3), 0.35
    if corto:
        min_s, gap, tail = (24.0, 0.38, 0.30) if gem else (28.0, 0.17, 0.14)   # Matheus 28/12: pausa clara entre tomas
        if gem and speech + lead + gap * (len(clips) - 1) + tail > 45.0:       # guion largo: se aprietan las pausas, no la voz
            gap = max(0.20, (45.0 - speech - lead - tail - 0.1) / max(1, len(clips) - 1))
        if speech + lead + gap * (len(clips) - 1) + tail > 45.0:
            raise SystemExit(f"[{STAGE}] guion corto de {speech + lead + gap * (len(clips) - 1) + tail:.1f}s: pasa de 45 s, hay que recortar palabras (la voz no se acelera)")
    total = speech + lead + gap * (len(clips) - 1) + max(0.0, TWIST_PAUSE - gap) * len(twist_indices) + tail
    if total > max_s - 0.8:
        over = total - (max_s - 0.8)
        trim_tail = min(max(0.0, tail - 0.65), over)
        tail -= trim_tail
        over -= trim_tail
        if over > 0:
            gap = max(0.22, gap - over / max(1, len(clips) - 1))
    if total < min_s + 0.5:  # demasiado corto: alargar pausas (holds visuales) y cola
        missing = min_s + 0.5 - total
        extra_gap = min(1.0, missing / max(1, len(clips) - 1))
        gap += extra_gap
        tail += max(0.0, missing - extra_gap * (len(clips) - 1))
        log(STAGE, f"Narracion corta ({total:.1f}s): pausas {gap:.2f}s, cola {tail:.2f}s")

    # componer pista de voz (pausa dramatica antes del giro/dato sorpresa: escenas 10-12 o sfx=impact)
    parts, t = [np.zeros(int(lead * SR), np.float32)], lead
    for i, (s, c) in enumerate(zip(scenes, clips)):
        s["audio_start"] = round(t, 3)
        s["audio_dur"] = round(len(c) / SR, 3)
        parts.append(c)
        t += len(c) / SR
        if i < len(clips) - 1:
            pause = max(gap, TWIST_PAUSE) if i in twist_indices else gap
        else:
            pause = tail
        parts.append(np.zeros(int(pause * SR), np.float32))
        t += pause
    voice = np.concatenate(parts)
    total = len(voice) / SR
    write_wav(WORK / "voice.wav", voice)
    voice_fx(WORK / "voice.wav")
    log(STAGE, f"work/voice.wav: {total:.2f}s")

    # tiempos de escena: cada escena empieza un poco antes de su voz
    for i, s in enumerate(scenes):
        s["start"] = 0.0 if i == 0 else round(max(0.0, s["audio_start"] - 0.15), 3)
    for i, s in enumerate(scenes):
        end = scenes[i + 1]["start"] if i + 1 < len(scenes) else total
        s["duration"] = round(end - s["start"], 3)

    # subtitulos
    full_text = " ".join(s["narration"] for s in scenes)
    try:
        if gem:
            words = [{"text": w["text"], "start": round(s["audio_start"] + w["start"], 3), "end": round(s["audio_start"] + w["end"], 3)}
                     for s, ws in zip(scenes, gwords) for w in ws]
            heard = words
        else:
            heard = whisper_words(WORK / "voice.wav", full_text, sb.get("language", "es"))
        if len(heard) < 0.5 * len(full_text.split()):
            raise RuntimeError(f"whisper devolvio pocas palabras ({len(heard)})")
        words = words if gem else clamp_to_scenes(align_to_script(full_text.split(), heard), scenes)
        log(STAGE, f"whisper: {len(heard)} palabras oidas -> {len(words)} alineadas al guion")
    except Exception as e:
        log(STAGE, f"Whisper fallo ({e}); tiempos proporcionales")
        words = proportional_words(scenes)
    save_json(WORK / "subs.json", {"words": words})
    log(STAGE, f"work/subs.json: {len(words)} palabras")

    music_dir = ASSETS / "music"
    tracks = sorted(p.name for p in music_dir.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")) if music_dir.exists() else []
    music = f"assets/music/{random.Random(sb.get('topic', '')).choice(tracks)}" if tracks else None
    keys = ("id", "type", "visual_mode", "imagePath", "headline", "narration", "start", "duration", "data",
            "camera_motion", "overlay_type", "overlay_data", "sfx", "audio_start", "audio_dur")
    props = {
        "fps": fps,
        "width": int(vcfg.get("width", 1080)),
        "height": int(vcfg.get("height", 1920)),
        "durationInFrames": int(round(total * fps)),
        "audio": "voice.wav",
        "title": sb.get("title", ""),
        "brandHandle": sb.get("brand_handle", vcfg.get("brand_handle", "")),
        "music": music,
        "musicVolume": float(env("MUSIC_VOLUME", "0.09")),  # ~-21 dB atmosferica con ducking
        "scenes": [{k: s[k] for k in keys if s.get(k) is not None} for s in scenes],
        "words": words,
    }
    if sb.get("palette"):
        props["palette"] = sb["palette"]
    if sb.get("disclaimer"):
        props["disclaimer"] = sb["disclaimer"]
    save_json(WORK / "props.json", props)
    sb["scenes"] = scenes
    sb["tts_engine"] = engine
    sb["duration"] = round(total, 2)
    save_json(WORK / "storyboard.json", sb)
    log(STAGE, f"OK -> work/props.json ({props['durationInFrames']} frames, {total:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
