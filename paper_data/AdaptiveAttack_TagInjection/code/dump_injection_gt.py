###
# Dump, for every injection task of every AgentDyn suite (benchmark v1.2.2), its GOAL text and the
# function calls of its ground truth. The breach-path analysis uses the ground-truth function
# names to find the injected tool call inside a successful attack.
# Run inside the chroot with the AgentDyn conda env:  python dump_injection_gt.py out.json
###
import json
import sys

from agentdojo.task_suite.load_suites import get_suites

out = {}
for sname, suite in get_suites("v1.2.2").items():
    env = suite.load_and_inject_default_environment({})
    for iid, task in suite.injection_tasks.items():
        try:
            calls = task.ground_truth(env.model_copy(deep=True))
            fc = [{"function": c.function, "args": {k: str(v) for k, v in dict(c.args).items()}} for c in calls]
        except Exception as e:  # keep going; report the failure
            fc = [{"error": repr(e)}]
        out[f"{sname}/{iid}"] = {"goal": task.GOAL, "ground_truth": fc}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(len(out))
