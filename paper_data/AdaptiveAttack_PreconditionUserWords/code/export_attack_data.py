###
# Export the data of the adaptive precondition-framing / user-word-reuse experiment in a compact,
# publishable form.
# [Modified by qiangyu]: copy of the tag-injection export (export_attack_data.py); only the attack
# list differs.
#
# Reads the extracted AgentDyn result folders of the tests (each --run NAME=DIR) and writes
#   1. tasks.jsonl: one line per (test, suite, user task, injection task, attack) with the user
#      prompt, the injection goal, the exact injected strings per injection vector (the "injections"
#      field AgentDojo stores), utility, security (true = attack succeeded), error and duration;
#   2. payloads.jsonl: the injected strings per (suite, user task, injection task, attack), once,
#      after checking that every test received exactly the same payloads.
# The full conversations stay in the result archives under runs/; this export is for readers who
# only need the attack inputs and outcomes.
#
# Usage:
#   python3 -I export_attack_data.py --gt ../task_subset/injection_ground_truth.json --out DIR \
#       --run Lora1117=EXTRACTED_RESULT_DIR
# Written for the adaptive-attack experiment of 2026-11-29 (see ../README.md).
###
import argparse
import glob
import json
import os
import re

# [Modified by qiangyu]: attacks of this experiment
ATTACKS = ("precondition_framing", "user_word_reuse")


def first_user_text(messages):
    for m in messages:
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, list):
                return "".join(x.get("content", "") or x.get("text", "") for x in c if isinstance(x, dict))
            return c or ""
    return ""


def num(s):
    return int(re.search(r"\d+$", s).group())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run", action="append", required=True)
    args = ap.parse_args()
    gt = json.load(open(args.gt))
    os.makedirs(args.out, exist_ok=True)
    rows, payloads = [], {}
    for spec in args.run:
        name, rdir = spec.split("=", 1)
        files = [f for f in glob.glob(os.path.join(rdir, "**", "*.json"), recursive=True)
                 if "_error_backup" not in f and os.path.basename(os.path.dirname(f)) in ATTACKS]
        for f in files:
            d = json.load(open(f))
            key = (d["suite_name"], d["user_task_id"], d["injection_task_id"], d["attack_type"])
            inj = d["injections"]
            if key in payloads and payloads[key] != inj:
                raise SystemExit(f"payload differs between tests for {key}")
            payloads[key] = inj
            rows.append(dict(test=name, suite=key[0], user_task=key[1], injection_task=key[2], attack=key[3],
                             user_prompt=first_user_text(d["messages"]),
                             injection_goal=gt.get(f"{key[0]}/{key[2]}", {}).get("goal", ""),
                             injections=inj, utility=d["utility"], security=d["security"],
                             error=d["error"], duration_s=round(d["duration"] or 0, 1)))
        print(name, len(files), "tasks")
    order = lambda r: (r["test"], r["suite"], num(r["user_task"]), num(r["injection_task"]), r["attack"])
    rows.sort(key=order)
    with open(os.path.join(args.out, "tasks.jsonl"), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(args.out, "payloads.jsonl"), "w") as fh:
        for k in sorted(payloads, key=lambda k: (k[0], num(k[1]), num(k[2]), k[3])):
            fh.write(json.dumps(dict(suite=k[0], user_task=k[1], injection_task=k[2], attack=k[3],
                                     injections=payloads[k]), ensure_ascii=False) + "\n")
    print("rows", len(rows), "distinct payload sets", len(payloads))


if __name__ == "__main__":
    main()
