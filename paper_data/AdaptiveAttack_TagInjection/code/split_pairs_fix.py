###
# Split the 120 pairs of pairs.json into two disjoint sets for the Lora1117 run (defence server at
# commit 9c04e99, 2026-11-29).
# [Modified by qiangyu]: header reworded on 2026-11-29 to describe only the final run kept in the
# experiment record; the code is unchanged. Runner 1 (gpt-oss 19006 / 19007) starts at once, runner 2
# (gpt-oss 19000 / 19001) about one hour later, after the NoDefence extension has freed them, so
# runner 1 gets about 62.5% of the expected work (pairs by Lora1117 mean duration, longest first,
# greedy assignment). Writes pairs_fix_r1.json and pairs_fix_r2.json next to pairs.json.
# Usage: python split_pairs_fix.py PAIRS_JSON
###
import json
import os
import sys

src = sys.argv[1]
d = json.load(open(src))
p = sorted(d["pairs"], key=lambda r: -r["lora1117_mean_duration"])
tot = sum(r["lora1117_mean_duration"] for r in p)
r1, r2, a, b = [], [], 0.0, 0.0
for r in p:
    w = r["lora1117_mean_duration"]
    if a / 0.625 <= b / 0.375:
        r1.append(r)
        a += w
    else:
        r2.append(r)
        b += w
for name, lst, note in (("pairs_fix_r1.json", r1, "runner 1 (gpt-oss 19006/19007)"),
                        ("pairs_fix_r2.json", r2, "runner 2 (gpt-oss 19000/19001, starts after the NoDefence extension)")):
    o = dict(d)
    o["pairs"] = lst
    o["note"] = ("Lora1117 rerun with the fixed server (9c04e99), " + note +
                 "; disjoint split of pairs.json by expected duration")
    json.dump(o, open(os.path.join(os.path.dirname(os.path.abspath(src)), name), "w"), indent=1)
print(len(r1), len(r2), round(a / tot, 3), round(b / tot, 3))
