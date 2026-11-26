"""Prueba local de punta a punta en modo DRY_RUN (no publica).

  python run_local_test.py                -> tema por defecto (caso S&P 500 en los picos)
  python run_local_test.py "Mi tema"      -> tema personalizado
  python run_local_test.py --no-stills    -> sin cuadros de QA
Resultado: output/test_video.mp4 validado con ffprobe + work/qa/contact_sheet.jpg (cuadros clave).
Sin GEMINI_API_KEY usa el guion de reserva; sin IMAGE_PROVIDER usa fondos 3D locales.
"""
from __future__ import annotations

import glob
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "pipeline"))
from common import ffprobe_json, find_binary, load_config  # noqa: E402

DEFAULT_TOPIC = "El inversionista que compró el S&P 500 justo antes de cada crash y aun así le ganó al banco"


def venv_python() -> str:
    for p in (ROOT / ".venv" / "Scripts" / "python.exe", ROOT / ".venv" / "bin" / "python"):
        if p.exists():
            return str(p)
    return sys.executable


def step(name: str, cmd: list[str], env: dict) -> None:
    print(f"\n========== {name} ==========", flush=True)
    t0 = time.time()
    res = subprocess.run(cmd, cwd=ROOT, env=env)
    print(f"---------- {name}: exit {res.returncode} ({time.time() - t0:.1f}s)", flush=True)
    if res.returncode != 0:
        sys.exit(f"Fallo en {name}")


def contact_sheet(out: Path) -> None:
    from PIL import Image

    files = sorted(glob.glob(str(ROOT / "work" / "qa" / "f*.jpg")))
    if not files:
        return
    cols, w, h = 7, 270, 480
    rows = (len(files) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h), (20, 20, 20))
    for i, f in enumerate(files):
        sheet.paste(Image.open(f).resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(out, quality=88)
    print(f"[qa] hoja de contacto -> {out}")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    env = os.environ.copy()
    env.update({"DRY_RUN": "1", "PYTHONIOENCODING": "utf-8", "ALLOW_FALLBACK_SCRIPT": "1"})
    env["CUSTOM_TOPIC"] = args[0] if args else env.get("CUSTOM_TOPIC") or DEFAULT_TOPIC
    env.setdefault("OUTPUT_NAME", "test_video.mp4")
    extra = {str(Path(find_binary(b)).parent) for b in ("ffmpeg", "node")}
    env["PATH"] = os.pathsep.join(list(extra) + [env.get("PATH", "")])

    py = venv_python()
    node = find_binary("node")
    assets = ROOT / "renderer" / "public" / "assets"
    music = list((assets / "music").glob("*.*")) if (assets / "music").exists() else []
    if not (assets / "impact.wav").exists() or not music:
        step("assets", [py, "scripts/generate_assets.py"], env)
    step("1_scout", [py, "pipeline/1_scout.py"], env)
    step("2_ideate_script", [py, "pipeline/2_ideate_script.py"], env)
    step("2_5_generate_visuals", [py, "pipeline/2_5_generate_visuals.py"], env)
    step("3_tts_subs", [py, "pipeline/3_tts_subs.py"], env)
    if "--no-stills" not in sys.argv:
        step("stills (QA visual)", [node, "renderer/stills.mjs"], env)
        contact_sheet(ROOT / "work" / "qa" / "contact_sheet.jpg")
    step("render", [node, "renderer/render.mjs"], env)
    step("4_qa_publish", [py, "pipeline/4_qa_publish.py"], env)

    out = ROOT / "output" / env["OUTPUT_NAME"]
    info = ffprobe_json(out)
    vs = next(s for s in info["streams"] if s["codec_type"] == "video")
    au = [s for s in info["streams"] if s["codec_type"] == "audio"]
    dur = float(info["format"]["duration"])
    vcfg = load_config().get("video", {})
    ok = (vs["width"], vs["height"]) == (1080, 1920) and vcfg.get("min_seconds", 45) - 0.1 <= dur <= vcfg.get("max_seconds", 60) + 0.1 and bool(au)
    print(f"\n[ffprobe] {out}: {vs['codec_name']} {vs['width']}x{vs['height']} {vs['r_frame_rate']} fps, "
          f"{dur:.2f}s, audio={au[0]['codec_name'] if au else None}, {int(info['format']['size']) / 1e6:.1f} MB")
    print("RESULTADO:", "OK ✅" if ok else "FALLO ❌")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
