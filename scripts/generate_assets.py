"""Genera los assets locales del canal (sin APIs):
  - 6 ilustraciones 800x800 estilo voxel/3D blocky (PNG con transparencia)
  - 4 iconos blocky 512x512
  - 5 efectos de sonido WAV (whoosh, pop, ding, impact, riser) + cama musical en assets/music/
Salida: renderer/public/assets/
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "renderer" / "public" / "assets"
SS = 2  # supersampling

# ---------------------------------------------------------------- voxel engine
COS30 = math.cos(math.radians(30))


def shade(color, f):
    return tuple(max(0, min(255, int(c * f))) for c in color[:3]) + (255,)


class Model:
    def __init__(self):
        self.vox: dict[tuple[int, int, int], tuple] = {}

    def box(self, x0, y0, z0, sx, sy, sz, color):
        for x in range(x0, x0 + sx):
            for y in range(y0, y0 + sy):
                for z in range(z0, z0 + sz):
                    self.vox[(x, y, z)] = color
        return self

    def set(self, x, y, z, color):
        self.vox[(x, y, z)] = color
        return self

    def remove(self, x, y, z):
        self.vox.pop((x, y, z), None)
        return self


def render(model: Model, size: int, margin: float = 0.12) -> Image.Image:
    """Proyeccion isometrica con caras visibles +z (arriba), +x (derecha), +y (izquierda/frente)."""
    vox = model.vox
    if not vox:
        raise ValueError("modelo vacio")

    def proj(x, y, z):
        return ((x - y) * COS30, (x + y) * 0.5 - z)

    pts = []
    for (x, y, z) in vox:
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    pts.append(proj(x + dx, y + dy, z + dz))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    S = size * SS
    scale = S * (1 - 2 * margin) / max(w, h)
    ox = S / 2 - (min(xs) + w / 2) * scale
    oy = S / 2 - (min(ys) + h / 2) * scale - S * 0.02

    def P(x, y, z):
        px, py = proj(x, y, z)
        return (ox + px * scale, oy + py * scale)

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # sombra suave en el suelo
    zmin = min(k[2] for k in vox)
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    floor = [P(x + 0.5, y + 0.5, zmin) for (x, y, z) in vox if z == zmin]
    if floor:
        fx = [p[0] for p in floor]
        fy = [p[1] for p in floor]
        pad = scale * 0.9
        sd.ellipse([min(fx) - pad, min(fy) - pad * 0.3, max(fx) + pad, max(fy) + pad * 0.9], fill=(0, 0, 0, 90))
        shadow = shadow.filter(ImageFilter.GaussianBlur(S * 0.02))
        img.alpha_composite(shadow)

    d = ImageDraw.Draw(img)
    line = max(1, int(scale * 0.045))
    for (x, y, z) in sorted(vox, key=lambda k: (k[0] + k[1] + k[2], k[2])):
        c = vox[(x, y, z)]
        if (x, y, z + 1) not in vox:
            top = [P(x, y, z + 1), P(x + 1, y, z + 1), P(x + 1, y + 1, z + 1), P(x, y + 1, z + 1)]
            d.polygon(top, fill=shade(c, 1.12), outline=shade(c, 0.7), width=line)
        if (x + 1, y, z) not in vox:
            right = [P(x + 1, y, z), P(x + 1, y + 1, z), P(x + 1, y + 1, z + 1), P(x + 1, y, z + 1)]
            d.polygon(right, fill=shade(c, 0.72), outline=shade(c, 0.5), width=line)
        if (x, y + 1, z) not in vox:
            left = [P(x, y + 1, z), P(x + 1, y + 1, z), P(x + 1, y + 1, z + 1), P(x, y + 1, z + 1)]
            d.polygon(left, fill=shade(c, 0.9), outline=shade(c, 0.62), width=line)
    return img.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- paleta
SKIN = (255, 205, 160)
HAIR = (70, 45, 30)
DARK = (25, 25, 35)
WHITE = (245, 245, 250)
BLUE = (60, 120, 255)
ORANGE = (255, 140, 40)
GREEN = (40, 200, 110)
BILL = (110, 200, 120)
GOLD = (255, 200, 40)
RED = (240, 60, 70)
GRAY = (200, 205, 215)
STONE = (165, 170, 185)
JEANS = (50, 70, 140)


def character(shirt, mouth: str, arms_up: bool) -> Model:
    m = Model()
    # piernas (frente = +y)
    m.box(1, 1, 0, 1, 1, 3, JEANS).box(3, 1, 0, 1, 1, 3, JEANS)
    m.box(1, 1, 0, 1, 2, 1, DARK).box(3, 1, 0, 1, 2, 1, DARK)  # zapatos
    # torso
    m.box(0, 0, 3, 5, 3, 4, shirt)
    # brazos
    if arms_up:
        m.box(-1, 1, 6, 1, 1, 4, shirt).box(5, 1, 6, 1, 1, 4, shirt)
        m.box(-1, 1, 10, 1, 1, 1, SKIN).box(5, 1, 10, 1, 1, 1, SKIN)
    else:
        m.box(-1, 1, 3, 1, 1, 4, shirt).box(5, 1, 3, 1, 1, 4, shirt)
        m.box(-1, 1, 2, 1, 1, 1, SKIN).box(5, 1, 2, 1, 1, 1, SKIN)
    # cabeza
    m.box(0, -1, 7, 5, 5, 5, SKIN)
    m.box(0, -1, 12, 5, 5, 1, HAIR).box(0, -1, 10, 1, 5, 2, HAIR).box(0, -1, 9, 5, 1, 3, HAIR)
    # cara en el plano y=3 (frente)
    fy = 3
    m.set(1, fy, 10, DARK).set(3, fy, 10, DARK)  # ojos
    if mouth == "smile":
        m.set(1, fy, 8, DARK).set(2, fy, 8, DARK).set(3, fy, 8, DARK)
    else:  # sorpresa: boca en O y cejas levantadas
        m.set(2, fy, 8, (120, 20, 30)).set(2, fy, 7, (120, 20, 30))
        m.set(1, fy, 11, HAIR).set(3, fy, 11, HAIR)
    return m


def money_stack() -> Model:
    m = Model()
    for i, (x, y, layers) in enumerate([(0, 0, 6), (5, 0, 4), (0, 4, 3), (5, 4, 8)]):
        for z in range(layers):
            col = BILL if z % 2 == 0 else (90, 175, 100)
            m.box(x, y, z, 4, 3, 1, col)
        m.box(x + 1, y, layers - 1, 2, 3, 1, (70, 150, 85))  # faja
    # monedas
    for z in range(3):
        m.box(10, 1, z, 2, 2, 1, GOLD)
    for z in range(5):
        m.box(10, 5, z, 2, 2, 1, GOLD)
    return m


def bank_building() -> Model:
    m = Model()
    m.box(0, 0, 0, 13, 9, 1, STONE)
    m.box(1, 1, 1, 11, 7, 1, GRAY)
    for x in (1, 4, 7, 10):
        m.box(x, 6, 2, 2, 2, 6, WHITE)
    m.box(1, 1, 2, 11, 5, 6, GRAY)
    m.box(5, 6, 2, 2, 1, 3, (120, 80, 50))  # puerta
    m.box(0, 0, 8, 13, 9, 1, STONE)
    for i in range(4):  # frontón escalonado
        m.box(i, i // 2, 9 + i, 13 - 2 * i, 9 - i, 1, GRAY if i % 2 else STONE)
    m.box(5, 6, 10, 3, 2, 2, GOLD)  # placa "$"
    return m


def chart(values, color) -> Model:
    m = Model()
    m.box(0, 0, 0, len(values) * 3 + 1, 4, 1, (60, 65, 90))
    for i, v in enumerate(values):
        m.box(1 + i * 3, 1, 1, 2, 2, v, color)
    return m


def chart_up() -> Model:
    m = chart([2, 4, 6, 9, 13], GREEN)
    # flecha
    m.box(13, 1, 14, 2, 2, 1, GOLD).box(12, 1, 13, 4, 2, 1, GOLD).box(13, 1, 15, 2, 2, 1, GOLD)
    m.box(13, 1, 16, 2, 2, 1, GOLD)
    m.box(11, 1, 14, 1, 2, 1, GOLD).box(16, 1, 14, 1, 2, 1, GOLD)
    return m


def chart_crash() -> Model:
    m = chart([12, 9, 4, 2, 6], RED)
    m.box(13, 1, 8, 2, 2, 1, GREEN)
    return m


def icon_arrow(up: bool) -> Model:
    m = Model()
    col = GREEN if up else RED
    shaft = range(0, 6) if up else range(4, 10)
    for z in shaft:
        m.box(2, 0, z, 2, 2, 1, col)
    head_z = [6, 7, 8] if up else [3, 2, 1]
    widths = [6, 4, 2]
    for z, wd in zip(head_z, widths):
        m.box(3 - wd // 2, 0, z, wd, 2, 1, col)
    return m


def icon_clock() -> Model:
    m = Model()
    r = 5
    for x in range(-r, r + 1):
        for z in range(-r, r + 1):
            dist = math.hypot(x, z)
            if dist <= r + 0.3:
                m.set(x, 0, z, BLUE if dist > r - 1.2 else WHITE)
    for z in range(0, 4):
        m.set(0, 1, z, DARK)
    for x in range(0, 3):
        m.set(x, 1, 0, DARK)
    return m


def icon_warning() -> Model:
    m = Model()
    for z in range(0, 9):
        half = (8 - z) // 2 + 1
        for x in range(-half, half + 1):
            m.set(x, 0, z, ORANGE)
    for z in (3, 4, 5):
        m.set(0, 1, z, DARK)
    m.set(0, 1, 1, DARK)
    return m


# ---------------------------------------------------------------- audio
SR = 44100


def write_wav(path: Path, samples: np.ndarray) -> None:
    samples = np.clip(samples, -1, 1)
    data = (samples * 32767 * 0.9).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def sfx_whoosh() -> np.ndarray:
    n = int(SR * 0.55)
    t = np.linspace(0, 1, n)
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n)
    # filtro paso-bajo movil con frecuencia de corte que sube y baja
    out = np.zeros(n)
    y = 0.0
    cut = 0.02 + 0.25 * np.sin(np.pi * t) ** 2
    for i in range(n):
        y += cut[i] * (noise[i] - y)
        out[i] = y
    env = np.sin(np.pi * t) ** 1.5
    out = out * env
    return out / (np.abs(out).max() + 1e-9) * 0.8


def sfx_pop() -> np.ndarray:
    n = int(SR * 0.14)
    t = np.arange(n) / SR
    freq = 900 * np.exp(-t * 28) + 220
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-t * 38)
    return np.sin(phase) * env * 0.9


def sfx_ding() -> np.ndarray:
    n = int(SR * 1.2)
    t = np.arange(n) / SR
    base = 1318.5
    tone = sum(a * np.sin(2 * np.pi * base * k * t) for k, a in [(1, 1.0), (2.01, 0.4), (3.02, 0.2), (4.2, 0.08)])
    env = np.exp(-t * 4.5) * np.minimum(1, t * 400)
    return tone * env / 1.7


def sfx_impact() -> np.ndarray:
    n = int(SR * 0.9)
    t = np.arange(n) / SR
    freq = 120 * np.exp(-t * 9) + 38
    boom = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 5.5)
    rng = np.random.default_rng(3)
    crack = rng.standard_normal(n) * np.exp(-t * 40) * 0.5
    out = boom + crack
    return out / np.abs(out).max() * 0.95


def sfx_riser() -> np.ndarray:
    n = int(SR * 1.1)
    t = np.arange(n) / SR
    freq = 200 * (1 + 4 * (t / t[-1]) ** 2)
    tone = np.sin(2 * np.pi * np.cumsum(freq) / SR) * 0.35
    rng = np.random.default_rng(5)
    noise = rng.standard_normal(n)
    out = np.zeros(n)
    y = 0.0
    for i in range(n):  # ruido filtrado que se abre
        y += (0.01 + 0.3 * (i / n) ** 2) * (noise[i] - y)
        out[i] = y
    env = (t / t[-1]) ** 2 * np.minimum(1, (t[-1] - t) * 30)
    out = (out / (np.abs(out).max() + 1e-9) + tone) * env
    return out / np.abs(out).max() * 0.8


def music_bed(seconds: float = 64.0, bpm: float = 96.0) -> np.ndarray:
    """Cama musical ambiental en loop (Am-F-C-G), sin derechos de autor."""
    n = int(SR * seconds)
    t = np.arange(n) / SR
    beat = 60 / bpm
    bar = beat * 4
    chords = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    pad = np.zeros(n)
    for k in range(int(seconds / bar) + 1):
        a, b = int(k * bar * SR), min(n, int((k + 1) * bar * SR))
        if a >= n:
            break
        tt = t[a:b] - t[a]
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar - tt) / 0.4)
        ch = chords[k % 4]
        for m in ch + [ch[0] - 12]:
            f = hz(m)
            for det in (-0.6, 0.6):
                pad[a:b] += np.sin(2 * np.pi * (f + det) * tt) * env * (0.5 if m < ch[0] else 0.28)
    kick = np.zeros(n)
    hat = np.zeros(n)
    rng = np.random.default_rng(11)
    kl = int(0.35 * SR)
    kt = np.arange(kl) / SR
    ksmp = np.sin(2 * np.pi * np.cumsum(55 + 90 * np.exp(-kt * 30)) / SR) * np.exp(-kt * 9)
    hl = int(0.05 * SR)
    hsmp = rng.standard_normal(hl) * np.exp(-np.arange(hl) / SR * 80)
    hsmp = np.diff(hsmp, prepend=0)
    for i in range(int(seconds / beat)):
        a = int(i * beat * SR)
        if a + kl < n:
            kick[a:a + kl] += ksmp
        h = int((i + 0.5) * beat * SR)
        if h + hl < n:
            hat[h:h + hl] += hsmp
    out = pad / np.abs(pad).max() * 0.55 + kick * 0.5 + hat * 0.12
    fade = int(SR * 0.05)  # bordes suaves para loop
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / np.abs(out).max() * 0.9


# ---------------------------------------------------------------- main
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    images = {
        "character_happy.png": (character(BLUE, "smile", False), 800),
        "character_shocked.png": (character(ORANGE, "o", True), 800),
        "money_stack.png": (money_stack(), 800),
        "bank.png": (bank_building(), 800),
        "chart_up.png": (chart_up(), 800),
        "chart_crash.png": (chart_crash(), 800),
        "icon_up.png": (icon_arrow(True), 512),
        "icon_down.png": (icon_arrow(False), 512),
        "icon_clock.png": (icon_clock(), 512),
        "icon_warning.png": (icon_warning(), 512),
    }
    for name, (model, size) in images.items():
        render(model, size).save(OUT / name)
        print(f"[assets] {name} {size}x{size}")
    for name, fn in [("whoosh.wav", sfx_whoosh), ("pop.wav", sfx_pop), ("ding.wav", sfx_ding),
                     ("impact.wav", sfx_impact), ("riser.wav", sfx_riser)]:
        write_wav(OUT / name, fn())
        print(f"[assets] {name}")
    (OUT / "music").mkdir(exist_ok=True)
    bed = OUT / "music" / "bed_ambient_96bpm.wav"
    if not bed.exists():  # tus pistas propias (mp3/wav) en assets/music/ se eligen al azar por video
        write_wav(bed, music_bed())
        print(f"[assets] {bed.name}")
    print(f"[assets] OK -> {OUT}")


if __name__ == "__main__":
    main()
