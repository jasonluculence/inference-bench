"""Load public Safetensors weights at one recorded Hugging Face revision."""
import json
import os
import platform
import sys
from pathlib import Path

import requests
import torch
import transformers

MODEL = "HuggingFaceTB/SmolLM2-135M-Instruct"


def load_model():
    root = "https://huggingface.co/"
    revision = os.environ.get("MODEL_REVISION")
    if not revision:
        response = requests.get(root + "api/models/" + MODEL, timeout=30)
        response.raise_for_status()
        revision = response.json()["sha"]
    if len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision):
        raise ValueError("Expected an immutable model commit")
    dest = Path(".weights") / revision
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors"):
        path = dest / name
        if not path.exists():
            with requests.get(f"{root}{MODEL}/resolve/{revision}/{name}", stream=True, timeout=120) as r:
                r.raise_for_status()
                partial = path.with_suffix(".part")
                with partial.open("wb") as out:
                    for chunk in r.iter_content(1024 * 1024):
                        out.write(chunk)
                partial.replace(path)
    torch.set_num_threads(1)
    tok = transformers.AutoTokenizer.from_pretrained(dest, local_files_only=True)
    model = transformers.AutoModelForCausalLM.from_pretrained(
        dest, local_files_only=True, use_safetensors=True, attn_implementation="eager"
    ).eval()
    system = dict(model=MODEL, revision=revision, threads_per_request=1,
                  platform=platform.platform(), python=sys.version.split()[0],
                  torch=torch.__version__, transformers=transformers.__version__,
                  logical_cpus=os.cpu_count())
    if Path("/proc/cpuinfo").exists():
        system["cpu"] = next((s.split(":", 1)[1].strip() for s in
                              Path("/proc/cpuinfo").read_text().splitlines()
                              if s.startswith("model name")), "unknown")
    return tok, model, system


def publish(name, obj):
    body = json.dumps(obj, separators=(",", ":"))
    Path(name).write_text(body + "\n", encoding="utf8")
    for start in range(0, len(body), 1800):
        print("STUDY", name, start, body[start:start + 1800])
