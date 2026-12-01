"""Wan 2.2 imagen->video en Modal (GPU por segundo, creditos gratis $30/mes).

Uso local/CI:
    modal run modal_wan/wan_app.py::main --jobs jobs.json --out out_dir
jobs.json = [{"image": "ruta.webp", "prompt": "...", "name": "clip1"}, ...]

Modelo: Wan2.2-I2V-A14B (Apache 2.0) + LoRA Lightx2v (4 pasos, sin CFG).
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

import modal

APP_NAME = "faceless-wan22"
GPU = os.environ.get("WAN_GPU", "A100-80GB")
MODEL_ID = "Wan-AI/Wan2.2-I2V-A14B-Diffusers"
BF16_ID = "cbensimon/Wan2.2-I2V-A14B-bf16-Diffusers"  # mismos pesos en bf16 (descarga a la mitad)
LORA_REPO = "Kijai/WanVideo_comfy"
LORA_FILE = "Lightx2v/lightx2v_I2V_14B_480p_cfg_step_distill_rank128_bf16.safetensors"

NEG = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，"
       "丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，"
       "静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走, text, watermark, logo, letters")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "git")
    .pip_install(
        "torch==2.5.1", "torchvision==0.20.1",
        "git+https://github.com/huggingface/diffusers.git",
        "transformers>=4.49", "accelerate>=1.1", "peft>=0.15", "sentencepiece", "ftfy",
        "imageio[ffmpeg]", "pillow", "huggingface_hub[hf_transfer]",
    )
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "HF_HOME": "/cache/hf"})
)
cache = modal.Volume.from_name("faceless-wan-cache", create_if_missing=True)
app = modal.App(APP_NAME, image=image)


@app.cls(gpu=GPU, volumes={"/cache": cache}, timeout=3600, scaledown_window=60, max_containers=1, memory=32768)
class Wan:
    @modal.enter()
    def load(self):
        import torch
        from diffusers import WanImageToVideoPipeline, WanTransformer3DModel

        self.torch = torch
        tr = {k: WanTransformer3DModel.from_pretrained(BF16_ID, subfolder=k, torch_dtype=torch.bfloat16,
                                                       device_map="cuda") for k in ("transformer", "transformer_2")}
        pipe = WanImageToVideoPipeline.from_pretrained(MODEL_ID, torch_dtype=torch.bfloat16, **tr)
        pipe.load_lora_weights(LORA_REPO, weight_name=LORA_FILE, adapter_name="lx")
        pipe.load_lora_weights(LORA_REPO, weight_name=LORA_FILE, adapter_name="lx2", load_into_transformer_2=True)
        pipe.set_adapters(["lx", "lx2"], adapter_weights=[1.0, 1.0])
        pipe.fuse_lora(adapter_names=["lx"], lora_scale=3.0, components=["transformer"])
        pipe.fuse_lora(adapter_names=["lx2"], lora_scale=1.0, components=["transformer_2"])
        pipe.unload_lora_weights()
        pipe.to("cuda")
        self.pipe = pipe
        cache.commit()

    @modal.method()
    def generate(self, image_bytes: bytes, prompt: str, width: int = 480, height: int = 832,
                 frames: int = 81, steps: int = 4, seed: int = 42) -> bytes:
        import tempfile, time
        from diffusers.utils import export_to_video
        from PIL import Image

        t0 = time.time()
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        # recorte 9:16 centrado y escala al tamano de trabajo
        iw, ih = img.size
        tw = int(ih * width / height)
        if tw <= iw:
            img = img.crop(((iw - tw) // 2, 0, (iw - tw) // 2 + tw, ih))
        else:
            th = int(iw * height / width)
            img = img.crop((0, (ih - th) // 2, iw, (ih - th) // 2 + th))
        img = img.resize((width, height), Image.LANCZOS)
        out = self.pipe(image=img, prompt=prompt, negative_prompt=NEG, height=height, width=width,
                        num_frames=frames, guidance_scale=1.0, guidance_scale_2=1.0,
                        num_inference_steps=steps,
                        generator=self.torch.Generator("cuda").manual_seed(seed)).frames[0]
        with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
            export_to_video(out, f.name, fps=16)
            data = Path(f.name).read_bytes()
        print(f"[wan] clip {width}x{height} {frames}f {steps} pasos en {time.time() - t0:.1f}s", flush=True)
        return data


@app.local_entrypoint()
def main(jobs: str, out: str = "wan_out", width: int = 480, height: int = 832, steps: int = 4):
    import time
    items = json.loads(Path(jobs).read_text(encoding="utf-8"))
    Path(out).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    w = Wan()
    args = [(Path(it["image"]).read_bytes(), it["prompt"], width, height, it.get("frames", 81), steps,
             it.get("seed", 42)) for it in items]
    for it, data in zip(items, w.generate.starmap(args, order_outputs=True)):
        (Path(out) / f"{it['name']}.mp4").write_bytes(data)
        print("ok", it["name"], len(data), flush=True)
    print(f"[wan] total {len(items)} clips en {time.time() - t0:.1f}s (incluye arranque)", flush=True)
