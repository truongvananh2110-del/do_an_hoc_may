"""Fetch the pinned multilingual encoder once. No download at inference time."""
from hashlib import sha256
from pathlib import Path

import requests

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REV = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
FILES = {
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    "onnx/model_quint8_avx2.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}
DEST = Path(__file__).resolve().parents[1] / "models" / "minilm"


def install():
    DEST.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        target = DEST / Path(name).name
        if target.exists() and sha256(target.read_bytes()).hexdigest() == digest:
            continue
        tmp = target.with_suffix(".part")
        print("Downloading", name, flush=True)
        with requests.get(f"https://huggingface.co/{MODEL}/resolve/{REV}/{name}",
                          stream=True, timeout=(15, 60)) as response:
            response.raise_for_status()
            check = sha256()
            with tmp.open("wb") as stream:
                for chunk in response.iter_content(1024 * 1024):
                    check.update(chunk)
                    stream.write(chunk)
        if check.hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {name}")
        tmp.replace(target)
    print("MiniLM ready.")


if __name__ == "__main__":
    install()
