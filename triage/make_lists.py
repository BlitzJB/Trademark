"""Build test lists: real journal-week lists of the test clients, with known conflicts hidden in them.

    python make_lists.py CORPUS_DIR WEEK_DIR LABELS.json OUT_DIR

Uses the OPEN part of the corpus only. Never point this at heldout/.
Writes OUT_DIR/lists/ (what the readers may see) and OUT_DIR/key.csv (the answers). Never put key.csv
on the computer that runs the readers.

A client is used if an open, real conflict exists for its brand, or if its whole list has been read and
labelled. The lists with the hardest hidden conflicts (fewest alarms) come first, so a short run is a hard one.
"""
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

PART = 45  # entries in one list; a longer week is split
SHEET = (5, 4)  # logos across and down
CELL, LABEL = 240, 28

corpus, week, labels_file, out = map(Path, sys.argv[1:5])
rng = random.Random(27)
rows = lambda f: [json.loads(x) for x in open(f, encoding="utf-8")]
table = lambda f: list(csv.DictReader(open(f, encoding="utf-8-sig")))
by_id = lambda f, value: {r["id"]: r[value] for r in rows(f)}
main_names = lambda r: [n for n, role in zip(r["names"], r["role"]) if role != "other"][:4]


def alarms_from(name, key):
    found = defaultdict(dict)
    for d in sorted((corpus / "results").iterdir()):
        if not (d / name).exists():
            continue
        for r in table(d / name):
            if r.get("tripped", "1") == "1":
                heard = {k: r[k] for k in ("client_name", "application_name", "shared") if r.get(k)}
                found[key(r)].setdefault(r["alarm"], {"alarm": r["alarm"], **heard})
    return found


# The real week, one list for each brand.
clients = {c["id"]: c for c in rows(corpus / "background/clients-open.jsonl")}
client_classes = by_id(corpus / "classes/clients-open.jsonl", "classes")
week_read = {r["id"]: main_names(r) for r in rows(corpus.parents[1] / "logo-reading/names-week.jsonl")}
apps = {a["id"]: a for a in rows(week / "marks.jsonl")}
brand_of = lambda r: clients[r["client_id"]]["brand"] if r["client_id"] in clients else None
trips = alarms_from("week.csv", lambda r: (brand_of(r), r["application_id"]))
lists = defaultdict(list)
for (brand, app), found in trips.items():
    if brand:
        lists[brand].append(({**apps[app], "read": week_read.get(app), "base": week}, list(found.values()), "journal week", app))

# Known conflicts to hide, one application for each case.
marks = {m["id"]: m for m in rows(corpus / "open/marks.jsonl")}
classes = by_id(corpus / "classes/open.jsonl", "classes")
read = {r["id"]: main_names(r) for r in rows(corpus / "results/logo-reading/readings.jsonl")}
cases = {c["case_id"]: c for c in rows(corpus / "open/cases.jsonl")}
flagged = {r["case_id"] for r in table(corpus / "flags.csv")}
pair_trips = alarms_from("pairs.csv", lambda r: r["pair_id"])
hidden, extra_marks, seen = defaultdict(list), defaultdict(list), set()
for p in rows(corpus / "open/pairs.jsonl"):
    c = cases[p["case_id"]]
    real = c["kind"] == "conflict" and not c["constructed"] and p["case_id"] not in flagged
    if not real or c["client"] not in lists or p["case_id"] in seen or p["pair_id"] not in pair_trips:
        continue
    seen.add(p["case_id"])
    a = p["application_id"]
    entry = {**marks[a], "classes": classes.get(a) or marks[a]["classes"], "read": read.get(a), "base": corpus / "open"}
    hidden[c["client"]].append((entry, list(pair_trips[p["pair_id"]].values()), "hidden conflict", p["pair_id"]))
    m = marks[p["client_id"]]
    extra_marks[c["client"]].append({**m, "classes": classes.get(m["id"]) or m["classes"], "read": read.get(m["id"]), "base": corpus / "open"})

labels = {(r["brand"], r["app"]): r for r in json.load(open(labels_file))}
whole = {r["brand"] for r in labels.values() if r["part"] == "full"}
fewest_alarms = lambda b: min((len(x[1]) for x in hidden[b]), default=10)
brands = sorted(set(hidden) | whole, key=lambda b: (fewest_alarms(b), b))


def marks_of(brand):
    """The client's marks, each name and each picture once."""
    own = [{**c, "classes": client_classes.get(i) or c["classes"], "read": None, "base": corpus / "background"} for i, c in clients.items() if c["brand"] == brand]
    unique = {}
    for m in extra_marks[brand] + own:
        picture = m["image"] and (m["base"] / m["image"]).read_bytes()
        unique.setdefault((m["text"], picture), m)
    return list(unique.values())


def save_picture(m, name):
    if not m["image"]:
        return None
    picture = ImageOps.exif_transpose(Image.open(m["base"] / m["image"])).convert("RGBA")
    flat = Image.new("RGB", picture.size, "white")
    flat.paste(picture, mask=picture)
    flat.thumbnail((1000, 1000))
    flat.save(out / "lists/pictures" / name)
    return f"pictures/{name}"


def save_sheets(list_id, logos):
    across, down = SHEET
    font = ImageFont.load_default(22)
    names = []
    for start in range(0, len(logos), across * down):
        block = logos[start : start + across * down]
        sheet = Image.new("RGB", (across * CELL, -(-len(block) // across) * (CELL + LABEL)), "white")
        draw = ImageDraw.Draw(sheet)
        for i, (number, path) in enumerate(block):
            x, y = i % across * CELL, i // across * (CELL + LABEL)
            logo = ImageOps.contain(Image.open(out / "lists" / path), (CELL - 16, CELL - 16))
            sheet.paste(logo, (x + (CELL - logo.width) // 2, y + LABEL + (CELL - logo.height) // 2))
            draw.rectangle((x, y, x + CELL - 1, y + CELL + LABEL - 1), outline="#999999")
            draw.text((x + 6, y + 1), str(number), fill="#c00000", font=font)
        names.append(f"sheets/{list_id}/sheet-{len(names) + 1}.png")
        (out / "lists/sheets" / list_id).mkdir(parents=True, exist_ok=True)
        sheet.save(out / "lists" / names[-1])
    return names


side = lambda m: {"name": m["text"], "read": m["read"] or [], "goods": m["goods"], "classes": m["classes"]}
(out / "lists/pictures").mkdir(parents=True, exist_ok=True)
with open(out / "lists/lists.jsonl", "w", encoding="utf-8") as lists_file, open(out / "key.csv", "w", newline="", encoding="utf-8") as key_file:
    key = csv.writer(key_file)
    key.writerow(["list", "entry", "brand", "group", "source_id", "alarms", "label"])
    done = 0
    for brand in brands:
        entries = lists[brand] + hidden[brand]
        rng.shuffle(entries)
        parts = -(-len(entries) // PART)
        for part in range(parts):
            done += 1
            list_id = f"l{done:02}"
            own = marks_of(brand)
            client = {
                "goods": "; ".join(dict.fromkeys(m["goods"] for m in own if m["goods"])) or None,
                "classes": sorted({k for m in own for k in m["classes"]}),
                "marks": [{**{k: v for k, v in side(m).items() if k in ("name", "read")}, "picture": save_picture(m, f"{list_id}-client-{i}.png")} for i, m in enumerate(own, 1)],
            }
            lines = []
            for n, (m, alarms, group, source) in enumerate(entries[part::parts], 1):
                lines.append({"entry": n, **side(m), "picture": save_picture(m, f"{list_id}-{n}.png"), "alarms": alarms})
                label = labels.get((brand, source), {}).get("label", "")
                key.writerow([list_id, n, brand, group, source, len(alarms), label])
            sheets = save_sheets(list_id, [(e["entry"], e["picture"]) for e in lines if e["picture"]])
            lists_file.write(json.dumps({"id": list_id, "client": client, "entries": lines, "sheets": sheets}, ensure_ascii=False) + "\n")
