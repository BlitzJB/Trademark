"""Score a triage run on lists from make_lists.py.

    python score.py key.csv results.jsonl
"""
import csv
import json
import sys

key = {(r["list"], r["entry"]): r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8"))}
runs = [json.loads(line) for line in open(sys.argv[2], encoding="utf-8")]
entries = [(key[run["id"], str(e["entry"])], e) for run in runs for e in run["entries"]]
passed = lambda e: e["outcome"] != "set_aside"


def show(title, chosen):
    if chosen:
        print(f"{title}: {sum(passed(e) for _, e in chosen)} of {len(chosen)} passed on")


print(f"{len(runs)} lists, {len(entries)} entries")
hidden = [x for x in entries if x[0]["group"] == "hidden conflict"]
week = [x for x in entries if x[0]["group"] != "hidden conflict"]
show("hidden conflicts", hidden)
back = [x for x in entries if x[1].get("brought_back")]
if any("challenge" in run for run in runs):
    new = [x for x in back if not x[1].get("planted")]
    good = sum(k["group"] == "hidden conflict" or k["label"] in ("1", "2") for k, _ in new)
    print(f"brought back by the second agent, planted drops not counted: {len(new)}, of them known to be good: {good}")
    print(f"kept entries it doubted: {sum(bool(e.get('doubt')) for _, e in entries)}, hidden conflicts among them: {sum(bool(e.get('doubt')) for _, e in hidden)}")
show("journal week, all", week)
show("journal week, labelled clear", [x for x in week if x[0]["label"] == "2"])
show("journal week, labelled arguable", [x for x in week if x[0]["label"] == "1"])
show("journal week, labelled noise", [x for x in week if x[0]["label"] == "0"])
print(f"not checked: {sum(not e['checked'] for _, e in entries)}")
planted = [x for x in entries if x[1].get("planted")]
if planted:
    print(f"drops planted to test the second agent: {len(planted)}, brought back: {sum(passed(e) for _, e in planted)}")
for k, e in entries:
    if not passed(e) and (k["group"] == "hidden conflict" or k["label"] in ("1", "2")):
        print(f"MISSED {k['brand']} / {k['source_id']} ({k['list']} entry {k['entry']}, {k['alarms']} alarms): {e['why']}")
