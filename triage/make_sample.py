"""Pick a small, mixed sample of flagged pairs from the OPEN part of the failure corpus.

    python make_sample.py CORPUS_DIR WEEK_DIR OUT_DIR

Writes OUT_DIR/cases/ (what the readers may see) and OUT_DIR/key.csv (the answers). Never put key.csv
on the computer that runs the readers. Never point this at heldout/.
"""
import csv
import json
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

corpus, week, out = map(Path, sys.argv[1:4])
rows = lambda f: [json.loads(x) for x in open(f, encoding="utf-8")]
table = lambda f: list(csv.DictReader(open(f, encoding="utf-8-sig")))
rng = random.Random(27)
results = [d for d in (corpus / "results").iterdir() if (d / "pairs.csv").exists()]


def alarms_from(name, key):
    found = defaultdict(dict)
    for d in results:
        for r in table(d / name):
            if r.get("tripped", "1") == "1":
                heard = {k: r[k] for k in ("client_name", "application_name", "shared") if r.get(k)}
                found[key(r)][r["alarm"]] = {"alarm": r["alarm"], **heard}
    return {k: list(v.values()) for k, v in found.items()}


marks = {m["id"]: m for m in rows(corpus / "open/marks.jsonl")}
classes = {c["id"]: c["classes"] for c in rows(corpus / "classes/open.jsonl")}
read = {r["id"]: r["names"] for r in rows(corpus / "results/logo-reading/readings.jsonl")}
cases = {c["case_id"]: c for c in rows(corpus / "open/cases.jsonl")}
flagged = {r["case_id"] for r in table(corpus / "flags.csv")}
trips = alarms_from("pairs.csv", lambda r: r["pair_id"])

groups, seen = defaultdict(list), set()
pairs = rows(corpus / "open/pairs.jsonl")
rng.shuffle(pairs)
for p in pairs:
    c = cases[p["case_id"]]
    if p["case_id"] in flagged or p["case_id"] in seen or p["pair_id"] not in trips:
        continue
    seen.add(p["case_id"])
    few = len(trips[p["pair_id"]]) < 3
    both = marks[p["client_id"]]["image"] and marks[p["application_id"]]["image"]
    if c["kind"] == "conflict" and not c["constructed"]:
        group = f"real conflict, {'1-2' if few else '3+'} alarms, {'two pictures' if both else 'a name'}"
    else:
        group = "constructed conflict" if c["kind"] == "conflict" else c["kind"]
    groups[group].append((p, c))

TAKE = {
    "real conflict, 1-2 alarms, two pictures": 5,
    "real conflict, 1-2 alarms, a name": 5,
    "real conflict, 3+ alarms, two pictures": 4,
    "real conflict, 3+ alarms, a name": 4,
    "constructed conflict": 2,
    "cleared": 8,
    "harmless": 4,
}
picked = []
for group, n in TAKE.items():
    for p, c in groups[group][:n]:
        side = lambda i: {**marks[i], "classes": classes.get(i) or marks[i]["classes"], "read": read.get(i), "base": corpus / "open"}
        picked.append((side(p["client_id"]), side(p["application_id"]), trips[p["pair_id"]], group, p["pair_id"], c["country"], c["outcome"], c["url"]))

# Eight pairs from the real journal week, where nobody knows the right answer.
clients = {c["id"]: c for c in rows(corpus / "background/clients-open.jsonl")}
client_classes = {c["id"]: c["classes"] for c in rows(corpus / "classes/clients-open.jsonl")}
apps = {a["id"]: a for a in rows(week / "marks.jsonl")}
week_trips = alarms_from("week.csv", lambda r: (r["client_id"], r["application_id"]))
for cid, aid in rng.sample(sorted(k for k in week_trips if k[0] in clients), 8):
    client = {**clients[cid], "classes": client_classes.get(cid) or clients[cid]["classes"], "base": corpus / "background"}
    picked.append((client, {**apps[aid], "base": week}, week_trips[cid, aid], "journal week", f"{cid}/{aid}", "IN", "unknown", ""))

rng.shuffle(picked)
(out / "cases/pictures").mkdir(parents=True, exist_ok=True)
with open(out / "cases/cases.jsonl", "w", encoding="utf-8") as cases_file, open(out / "key.csv", "w", newline="", encoding="utf-8") as key_file:
    key = csv.writer(key_file)
    key.writerow(["id", "group", "source_id", "country", "outcome", "url", "alarms"])
    for n, (client, app, alarms, group, source, country, outcome, url) in enumerate(picked, 1):
        line = {"id": f"p{n:02}"}
        for role, m in (("client", client), ("application", app)):
            line[role] = {"name": m["text"], "read": m.get("read"), "classes": m["classes"], "goods": m["goods"]}
            if m["image"]:
                line[role]["picture"] = f"pictures/{line['id']}-{role}.png"
                shutil.copyfile(m["base"] / m["image"], out / "cases" / line[role]["picture"])
        line["alarms"] = alarms
        cases_file.write(json.dumps(line, ensure_ascii=False) + "\n")
        key.writerow([line["id"], group, source, country, outcome, url, len(alarms)])
