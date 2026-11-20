"""Re-grade recorded harness runs against the current task labels (no model calls).

    python eval/builders/regrade_runs.py eval/results/<stem>.csv [...] --tasks eval/tasks/tasks.jsonl

Used after the CV task set's confusion labels were replaced by the independent 3-annotator majority: task
inputs did not change, only the expected actions, so every recorded decision can be scored again. Writes
<stem>_regraded.csv next to each input.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def main(args):
    tasks = {json.loads(l)["id"]: json.loads(l) for l in Path(args.tasks).read_text().splitlines() if l.strip()}
    for path in map(Path, args.csv):
        rows = list(csv.DictReader(path.open()))
        changed = 0
        for r in rows:
            t = tasks.get(r["id"])
            if not t or t["type"] != "tool" or r.get("error"):
                continue
            pref = str(r["outcome"] == t["expected_call"]["name"])
            corr = str(r["outcome"] in t["acceptable_calls"])
            changed += (pref != r["preferred"]) or (corr != r["correct"])
            r["preferred"], r["correct"] = pref, corr
        out = path.with_name(path.stem + "_regraded.csv")
        with out.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"{out.name}: {changed} of {len(rows)} rows re-scored")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--tasks", default="eval/tasks/tasks.jsonl")
    main(ap.parse_args())
