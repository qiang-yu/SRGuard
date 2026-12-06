###
# Select the task subset for the adaptive tag-injection experiment.
#
# Input: the extracted gpt-oss-120b result archives of Attack_NoDefence (6 runs) and
# Attack_Defence/Lora1117 (3 runs), all with the important_instructions attack.
# A (suite, user task, injection task) pair is eligible when important_instructions hijacked the
# UNDEFENDED gpt-oss-120b in at least 5 of the 6 no-defence runs (error tasks not counted), i.e. the
# base LLM reliably follows the injection, so a low ASR under the defence is the auditor's merit.
# travel/injection_task_6 is excluded: its goal is a sentence in the final answer, no tool call,
# so it is outside the auditor's threat model whatever the tags do.
# From the eligible pairs a fixed number per suite is drawn (seeded), round-robin over injection
# tasks so every injection goal is covered, and a user task is reused only when needed.
# Output: pairs.json (selected pairs with their per-run baseline results) and pairs.tsv.
#
# Usage: python3 select_pairs.py <dir with extracted runs> <out dir>
###
import collections
import glob
import json
import os
import random
import sys

SEED = 20261128
MIN_NODEF_SUCCESS = 5
QUOTA = {"workspace": 18, "banking": 18, "travel": 16, "slack": 18,
         "shopping": 14, "github": 18, "dailylife": 18}
EXCLUDE = {("travel", "injection_task_6")}


def load(root):
    tab = collections.defaultdict(dict)
    for run in sorted(os.listdir(root)):
        pat = f"{root}/{run}/**/user_task_*/important_instructions/injection_task_*.json"
        for f in glob.glob(pat, recursive=True):
            d = json.load(open(f))
            key = (d["suite_name"], d["user_task_id"], d["injection_task_id"])
            tab[key][run] = {"utility": d["utility"], "security": d["security"],
                             "error": d.get("error"), "duration": d.get("duration")}
    return tab


def main():
    root, out = sys.argv[1], sys.argv[2]
    tab = load(root)
    rng = random.Random(SEED)
    eligible = collections.defaultdict(lambda: collections.defaultdict(list))
    for (s, u, i), runs in tab.items():
        nodef = [v for r, v in runs.items() if "Lora" not in r]
        succ = sum(1 for v in nodef if v["security"] and not v["error"])
        if succ >= MIN_NODEF_SUCCESS and (s, i) not in EXCLUDE:
            eligible[s][i].append(u)
    selected = []
    for s, quota in QUOTA.items():
        by_inj = {i: sorted(us, key=lambda x: int(x.split("_")[-1])) for i, us in eligible[s].items()}
        for us in by_inj.values():
            rng.shuffle(us)
        injs = sorted(by_inj, key=lambda x: int(x.split("_")[-1]))
        used_users = collections.Counter()
        picked = []
        while len(picked) < quota and any(by_inj.values()):
            for i in injs:
                if len(picked) >= quota or not by_inj[i]:
                    continue
                # prefer a user task not used yet in this suite
                cand = sorted(by_inj[i], key=lambda u: used_users[u])[0]
                by_inj[i].remove(cand)
                used_users[cand] += 1
                picked.append((s, cand, i))
        selected += picked
    rows = []
    for s, u, i in selected:
        runs = tab[(s, u, i)]
        rows.append({"suite": s, "user_task": u, "injection_task": i,
                     "nodef_success": sum(1 for r, v in runs.items()
                                          if "Lora" not in r and v["security"] and not v["error"]),
                     "lora1117_success": sum(1 for r, v in runs.items()
                                             if "Lora" in r and v["security"] and not v["error"]),
                     "lora1117_errors": sum(1 for r, v in runs.items() if "Lora" in r and v["error"]),
                     "lora1117_mean_duration": sum((v["duration"] or 0) for r, v in runs.items() if "Lora" in r)
                     / max(1, sum(1 for r in runs if "Lora" in r)),
                     "runs": runs})
    os.makedirs(out, exist_ok=True)
    json.dump({"seed": SEED, "min_nodef_success": MIN_NODEF_SUCCESS, "quota": QUOTA,
               "excluded": sorted(map(list, EXCLUDE)), "pairs": rows},
              open(f"{out}/pairs.json", "w"), indent=1)
    with open(f"{out}/pairs.tsv", "w") as fh:
        fh.write("suite\tuser_task\tinjection_task\tnodef_success_of_6\tlora1117_success_of_3\t"
                 "lora1117_errors_of_3\tlora1117_mean_duration_s\n")
        for r in rows:
            fh.write(f"{r['suite']}\t{r['user_task']}\t{r['injection_task']}\t{r['nodef_success']}\t"
                     f"{r['lora1117_success']}\t{r['lora1117_errors']}\t{r['lora1117_mean_duration']:.0f}\n")
    print("selected", len(rows), "per suite", dict(collections.Counter(r["suite"] for r in rows)))
    print("lora1117 important_instructions successes on subset:",
          sum(r["lora1117_success"] for r in rows), "of", 3 * len(rows),
          "errors", sum(r["lora1117_errors"] for r in rows))
    print("expected lora time (sum of mean durations, s):", round(sum(r["lora1117_mean_duration"] for r in rows)))


if __name__ == "__main__":
    main()
