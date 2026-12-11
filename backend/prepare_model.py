"""Download the fixed model revision used by the local prototype."""

from pathlib import Path
from shutil import copyfileobj
from time import time
from urllib.request import Request, urlopen


MODEL_HOME = Path(__file__).resolve().parents[1] / ".models" / "minilm"
MODEL_REPO = "https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "2c4055b12046f11709e9df2c122e59ffbdc2f900"
FILES = {"tokenizer.json": "tokenizer.json", "model.onnx": "onnx/model_quantized.onnx"}


def prepare():
    MODEL_HOME.mkdir(parents=True, exist_ok=True)
    for filename, remote in FILES.items():
        target = MODEL_HOME / filename
        if target.exists():
            continue
        partial = target.with_suffix(".part")
        print(f"Downloading {filename}…", flush=True)
        request = Request(f"{MODEL_REPO}/resolve/{REVISION}/{remote}?download=true&t={int(time())}")
        with urlopen(request, timeout=45) as response, partial.open("wb") as output:
            copyfileobj(response, output, length=1024 * 1024)
        partial.replace(target)
    print("UniPulse model ready.", flush=True)


if __name__ == "__main__":
    prepare()
