"""Runs on the GPU machine: serve each vision model with vLLM and read every packed logo.

    pip install vllm==0.36.*
    tar xf pack.tar
    python job.py q8vl,q35_9b        # writes out/<tag>.jsonl; no argument runs every model

About 5,500 logos take a few minutes per model on an A40 (48 GB).
"""

import base64
import json
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# (model, exact revision). None had changed since before the first run on 27 Dec 2026.
MODELS = {
    "q8vl": ("Qwen/Qwen3-VL-8B-Instruct-FP8", "9cdc6310a8cb770ce18efaf4e9935334512aee45"),
    "q35_9b": ("Qwen/Qwen3.5-9B", "c202236235762e1c871ad0ccb60c8ee5ba337b9a"),
    "q35_4b": ("Qwen/Qwen3.5-4B", "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"),
    "gemma4e4b": ("google/gemma-4-E4B-it", "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c"),
}
URL = "http://127.0.0.1:9000"
PROMPT = """This picture is a trademark logo filed in India. Reply with JSON only.
"name": the brand name a customer would call it by, usually the largest words, in the script it is written in. Include stylised letters where a drawing stands for a letter. Empty if there are no letters at all.
"all_text": every other word or line that is readable, as a list, in the script it is written in.
"latin": the name spelled in English letters (transliterate if it is in an Indian script).
"looks_like": other names a person glancing at it could mistake it for because of the lettering or because one part is much larger, as a list. Empty if none."""


def texts(most: int) -> dict:
    return {"type": "array", "items": {"type": "string", "maxLength": 60}, "maxItems": most}


SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "maxLength": 80},
        "all_text": texts(8),
        "latin": {"type": "string", "maxLength": 80},
        "looks_like": texts(3),
    },
    "required": ["name", "all_text", "latin", "looks_like"],
    "additionalProperties": False,
}


def ask(item: dict) -> dict:
    picture = base64.b64encode(Path(item["f"]).read_bytes()).decode()
    body = {
        "model": "m",
        "temperature": 0,
        "max_tokens": 400,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "logo", "schema": SCHEMA}},
        "messages": [
            {"role": "system", "content": PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + picture}},
                    {"type": "text", "text": "Read this logo."},
                ],
            },
        ],
    }
    row = {"set": item["set"], "id": item["id"], "out": None, "err": None}
    try:
        request = urllib.request.Request(
            URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=300) as reply:
            row["out"] = json.loads(json.load(reply)["choices"][0]["message"]["content"])
    except Exception as error:  # one bad logo must not stop the run; it is recorded as failed
        row["err"] = repr(error)[:200]
    return row


def ready(server: subprocess.Popen, limit: float = 600) -> bool:
    start = time.time()
    while time.time() - start < limit and server.poll() is None:
        try:
            urllib.request.urlopen(URL + "/health", timeout=2)
            return True
        except OSError:
            time.sleep(2)
    return False


def main(wanted: str = ",".join(MODELS)) -> None:
    Path("out").mkdir(exist_ok=True)
    items = [json.loads(line) for line in open("items.jsonl")]
    for tag in wanted.split(","):
        model, revision = MODELS[tag]
        command = ["vllm", "serve", model, "--revision", revision, "--served-model-name", "m", "--trust-remote-code", "--port", "9000"]
        command += ["--max-model-len", "4096", "--gpu-memory-utilization", "0.92", "--max-num-seqs", "96"]
        command += ["--limit-mm-per-prompt", '{"image":1}']
        with open(f"out/{tag}.log", "w") as log:
            server = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            if not ready(server):
                print(tag, f"did not start, see out/{tag}.log", flush=True)
                continue
            with ThreadPoolExecutor(64) as pool:
                rows = list(pool.map(ask, items))
        finally:
            server.terminate()
            server.wait(60)
        with open(f"out/{tag}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        print(tag, len(rows), "logos,", sum(bool(r["err"]) for r in rows), "failed", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
