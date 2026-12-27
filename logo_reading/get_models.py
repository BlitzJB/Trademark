"""Download the PP-OCRv6 medium models (Apache-2.0, about 140 MB).

    python -m logo_reading.get_models models/logo-reading
"""

import sys
import urllib.request
from pathlib import Path

import yaml

BASE = "https://huggingface.co/PaddlePaddle/PP-OCRv6_medium_{}_onnx/resolve/main/{}"
FILES = {"det.onnx": ("det", "inference.onnx"), "rec.onnx": ("rec", "inference.onnx"), "rec.yml": ("rec", "inference.yml")}


def main(folder: str) -> None:
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    for name, (kind, remote) in FILES.items():
        if not (target / name).exists():
            partial = target / (name + ".part")
            urllib.request.urlretrieve(BASE.format(kind, remote), partial)
            partial.rename(target / name)
    letters = yaml.safe_load((target / "rec.yml").read_text(encoding="utf-8"))["PostProcess"]["character_dict"]
    (target / "keys.txt").write_text("\n".join(map(str, letters)) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
