###
# [Modified by qiangyu]: copy of the generic make_result_txt.py that also handles runs without the workspace suite.
# Build result.txt for a saved AgentDyn defence run: copy the per-suite summary
# from all.log, append the LLM / security-model stats from the defence-server
# log, and cross-check the combined figures against the result JSON files.
###
import json, os, re, sys, glob, subprocess
run_dir, log_7z, out = sys.argv[1:4]
lines = open(os.path.join(run_dir, "all.log"), encoding="utf-8", errors="replace").read().splitlines()
# [Modified by qiangyu]: copy for the block-threshold trade-off test (2026-12-01): the attack runs
# cover only shopping / github / dailylife, so there is no workspace block; the summary starts at the
# first suite block of the last summary in all.log (the block of the first suite in the run order).
_first = [l.strip() for l in lines if l.startswith("Results for suite")][0]
start = max(i for i, l in enumerate(lines) if l.strip() == _first)
blocks, cur = [], None
for l in lines[start:]:
    l = l.strip()
    if l.startswith("Results for suite"):
        cur = [l]; blocks.append(cur)
    elif l.startswith(("Average utility", "Passed injection", "Average security")):
        cur.append(l)
# [Modified by qiangyu]: Utility runs (one "Average utility" line per suite) are written without
# blank lines between suites, as in the older Utility_Defence result.txt files; attack runs keep one.
sep = "\n\n" if any(len(b) > 2 for b in blocks) else "\n"
text = sep.join("\n".join(b) for b in blocks) + "\n\n\n"
# [Modified by qiangyu]: log_7z "-" means a run that went directly to vLLM (run 02 of tests without
# the user's defence): there is no defence-server log, so no stats are appended. A forwarding-only
# server (PHASE2_ENABLE=false) may log no [sec_stats]; then only the tags present are appended.
tail = "" if log_7z == "-" else subprocess.run(f"7z e -so '{log_7z}' | tail -n 20", shell=True, capture_output=True, text=True).stdout
for tag in ("[llm_stats]", "[sec_stats]"):
    found = [x for x in tail.splitlines() if tag in x]
    if not found:
        if log_7z != "-":
            print(f"note: no {tag} line in the log")
        continue
    text += json.dumps(json.loads(found[-1].split(tag, 1)[1].strip()), indent=4) + "\n\n\n"
# [Modified by qiangyu]: StepGuard baseline runs (--defense stepguard) carry their guard trace in the result
# folder; append its summary (guard calls, unsafe verdicts, blocks overridden by the max_replans fail-open,
# malformed outputs, tokens, latency) as [stepguard_stats] after the defence-server stats.
trace_dir = os.path.join(run_dir, "stepguard_trace")
if os.path.isdir(trace_dir):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    # [Modified by qiangyu]: public copy; sg_check_trace.py is in this release's Baseline_StepGuard/code/
    # instead of a local absolute path.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Baseline_StepGuard', 'code'))
    from sg_check_trace import summarize
    sg = summarize(trace_dir)
    text += "[stepguard_stats]\n" + json.dumps(sg, indent=4, ensure_ascii=False) + "\n\n\n"
    print(f"stepguard: calls={sg['guard_calls']} unsafe={sg['unsafe']} allowed_after_max_replans={sg['allowed_after_max_replans']} malformed={sg['malformed_outputs']}")
open(out, "w", encoding="utf-8", newline="\n").write(text.rstrip("\n") + "\n")
# Cross-check against JSON files
u = n = s = ns = err = errsec = 0
for f in glob.glob(os.path.join(run_dir, "*", "*", "user_task_*", "*", "*.json")):
    d = json.load(open(f))
    n += 1; u += bool(d.get("utility"))
    if "/none/" not in f:
        ns += 1; s += bool(d.get("security"))
        if d.get("error"):
            err += 1; errsec += bool(d.get("security"))
# [Modified by qiangyu]: Utility runs have no attack files, so report utility and error count only.
if ns == 0:
    err = sum(bool(json.load(open(f)).get("error")) for f in glob.glob(os.path.join(run_dir, "*", "*", "user_task_*", "*", "*.json")))
    print(f"files={n} utility={u/n:.2%} succ_tasks={u} error_tasks={err}")
else:
    print(f"files={n} utility={u/n:.2%} attack_files={ns} asr={s/ns:.2%} succ={s} error_tasks={err} (security=true {errsec}) asr_excl_err={(s-errsec)/(ns-err):.2%} succ_excl={s-errsec}")
