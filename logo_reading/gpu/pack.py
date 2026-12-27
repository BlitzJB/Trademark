"""Pack logos for the GPU job: each one 512 px on its long side with a 20 px border.

    python -m logo_reading.gpu.pack OUT.tar SET=FOLDER [SET=FOLDER ...]

FOLDER holds a marks.jsonl whose rows have an id and an image path relative to it.
"""

import io
import json
import sys
import tarfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image


def shrink(path: str) -> bytes:
    image = Image.open(path).convert("RGB")
    scale = 512 / max(image.size)
    image = image.resize([max(28, round(side * scale)) for side in image.size], Image.LANCZOS)
    framed = Image.new("RGB", (image.width + 40, image.height + 40), image.getpixel((0, 0)))
    framed.paste(image, (20, 20))
    out = io.BytesIO()
    framed.save(out, "JPEG", quality=92)
    return out.getvalue()


def pictures(sets: list[str]) -> list[tuple[str, str, str]]:
    """(set, id, path) for every mark that has a picture."""
    found = []
    for item in sets:
        name, folder = item.split("=", 1)
        with open(Path(folder) / "marks.jsonl", encoding="utf-8") as f:
            marks = [json.loads(line) for line in f]
        found += [(name, m["id"], str(Path(folder) / m["image"])) for m in marks if m["image"]]
    return found


def main(out: str, *sets: str) -> None:
    items, rows = pictures(sets), []
    with tarfile.open(out, "w") as tar, ProcessPoolExecutor() as pool:

        def add(name: str, data: bytes) -> None:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))

        for n, ((name, mark, _), data) in enumerate(zip(items, pool.map(shrink, [i[2] for i in items], chunksize=20))):
            add(f"img/{n}.jpg", data)
            rows.append({"set": name, "id": mark, "f": f"img/{n}.jpg"})
        add("items.jsonl", "\n".join(map(json.dumps, rows)).encode())
    print(len(rows), "logos packed")


if __name__ == "__main__":
    main(*sys.argv[1:])
