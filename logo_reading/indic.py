"""Read Indian-script logos with IndicOCR, through llama.cpp, on a CPU.

    python -m logo_reading.indic LLAMA_SERVER MODEL.gguf MMPROJ.gguf OUT_JSONL \\
        readers/q8vl.jsonl readers/q35_9b.jsonl -- SET=FOLDER [SET=FOLDER ...]

Only logos in which a vision model saw Indian letters are read. About 4 s a logo on 4 cores.
"""

import base64
import json
import re
import subprocess
import sys
import time
import urllib.request

from logo_reading.gpu.pack import pictures, shrink

INDIC = re.compile("[\u0900-\u0dff]")
URL = "http://127.0.0.1:8112"


def routed(files: list[str]) -> set[tuple[str, str]]:
    """(set, id) of the logos where any vision model wrote an Indian letter."""
    found = set()
    for file in files:
        with open(file, encoding="utf-8") as f:
            for row in map(json.loads, f):
                if INDIC.search(json.dumps(row["out"], ensure_ascii=False)):
                    found.add((row["set"], row["id"]))
    return found


def ask(picture: bytes) -> str:
    image = {"url": "data:image/jpeg;base64," + base64.b64encode(picture).decode()}
    content = [{"type": "image_url", "image_url": image}, {"type": "text", "text": "Transcribe the text in this image."}]
    body = {"messages": [{"role": "user", "content": content}], "temperature": 0, "max_tokens": 60}
    body["chat_template_kwargs"] = {"enable_thinking": False}
    request = urllib.request.Request(
        URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=300) as reply:
        return json.load(reply)["choices"][0]["message"]["content"]


def main(server: str, model: str, mmproj: str, out: str, *rest: str) -> None:
    split = rest.index("--")
    wanted = routed(list(rest[:split]))
    items = [i for i in pictures(list(rest[split + 1 :])) if i[:2] in wanted]
    command = [server, "-m", model, "--mmproj", mmproj, "--port", "8112", "-c", "8192", "-np", "1"]
    process = subprocess.Popen(
        command + ["--jinja", "--image-max-tokens", "320", "--reasoning-budget", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        while True:
            try:
                urllib.request.urlopen(URL + "/health", timeout=2)
                break
            except OSError:
                if process.poll() is not None:
                    sys.exit("llama-server stopped before it was ready")
                time.sleep(1)
        with open(out, "w", encoding="utf-8") as f:
            for name, mark, path in items:
                row = {"set": name, "id": mark, "out": None}
                try:
                    row["out"] = ask(shrink(path))
                except OSError as error:
                    row["err"] = repr(error)[:200]
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
    finally:
        process.terminate()
    print(len(items), "logos")


if __name__ == "__main__":
    main(*sys.argv[1:])
