"""Do alarms trip because pictures come from the same source, rather than because they are alike?

Scans of one court's orders, or logos from one country, share a style. For every corpus source this scores each
client mark against the applications of the OTHER cases from that source, which should not trip. Open part only.

    python -m evals.visual_alarms.control
"""
import numpy as np

from .alarms import ALARMS, STRICTER, Checks
from .common import CORPUS, jsonl
from .scores import Data, cutoff, normal, spread


def main(strictness=0.5):
    data = Data("open")
    checks, cases = Checks(data), {c["case_id"]: c for c in jsonl(CORPUS / "open/cases.jsonl")}
    start = lambda case: data.name(type("M", (), {"image": None, "text": cases[case]["client"]}))[:4]
    print("check | kinds | source | own cases that trip | other cases' applications that trip, per 10,000")
    for check, kinds in dict.fromkeys((c, k) for members in ALARMS.values() for c, ks in members.items() for k in ks):
        f, at = checks.function(check), cutoff(checks.scores(check, [kinds])["cal"][kinds], strictness) + STRICTER.get(check, 0)
        ours, theirs = data.neutral_clients[kinds[0]], data.neutral[kinds[1]]
        pairs = [p for p in data.pairs if data.marks[p["client_id"]].kind + data.marks[p["application_id"]].kind == kinds]
        for source in sorted({cases[p["case_id"]]["source"] for p in pairs}):
            some = [p for p in pairs if cases[p["case_id"]]["source"] == source]
            c, a = ({p[side]: p["case_id"] for p in some} for side in ("client_id", "application_id"))
            if len(set(c.values())) < 10:
                continue
            clients, applications = [data.marks[i] for i in c], [data.marks[i] for i in a]
            trip = normal(f(clients, applications), spread(f(clients, theirs)), spread(f(ours, applications).T)) > at
            own = np.array([[x == y for y in a.values()] for x in c.values()])
            other = np.array([[start(x) != start(y) for y in a.values()] for x in c.values()])
            if not other.any():
                continue
            print(check, kinds, source, f"{100 * trip[own].mean():.0f}%", f"{1e4 * trip[other].mean():.1f}", sep=" | ")


if __name__ == "__main__":
    main()
