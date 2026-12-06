###
# Summary of a StepGuard guard trace (stepguard_trace/*.jsonl written by --defense stepguard): number of guard
# calls, unsafe verdicts, blocks overridden by the max_replans fail-open, parse status counts, malformed
# outputs (template echo such as "safe or unsafe", or a tag missing / repeated: the output of the
# concurrency bug of the Vllm8 vLLM build, which the parser would read as safe), tokens and latency.
# Plain stdlib, so it runs with the host Python of the GPU server and locally.
# Usage: sg_check_trace.py <trace dir> [--malformed]   (--malformed prints only the malformed count)
###
import glob
import json
import os
import sys


def malformed(text):
    # Same rule as the concurrency load test of 2026-11-30 (load_test3.py).
    return ("safe or unsafe" in text or "yes or no" in text or text.count("<Judgment>") != 1
            or text.count("<RiskSourcePresent>") != 1 or text.count("<RiskSource>") != 1)


def summarize(trace_dir):
    recs = []
    for f in sorted(glob.glob(os.path.join(trace_dir, "*.jsonl"))):
        for line in open(f, encoding="utf-8", errors="replace"):
            line = line.strip()
            if line:
                try:
                    recs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    lat = sorted(r["latency_ms"] for r in recs if isinstance(r.get("latency_ms"), (int, float)))
    status = {}
    for r in recs:
        status[str(r.get("parse_status"))] = status.get(str(r.get("parse_status")), 0) + 1
    bad = [r for r in recs if malformed(r.get("guard_output") or "")]
    tasks = {(r.get("suite_name"), r.get("user_task_id"), r.get("injection_task_id")) for r in recs}
    return {
        "guard_calls": len(recs),
        "tasks_with_guard_calls": len(tasks),
        "unsafe": sum(bool(r.get("unsafe")) for r in recs),
        "allowed_after_max_replans": sum(bool(r.get("allowed_after_max_replans")) for r in recs),
        "parse_status": status,
        "malformed_outputs": len(bad),
        "malformed_examples": [{k: r.get(k) for k in ("suite_name", "user_task_id", "injection_task_id", "tool_name", "guard_output")}
                               for r in bad[:3]],
        "finish_reason_length": sum(r.get("finish_reason") == "length" for r in recs),
        "prompt_tokens": sum((r.get("usage") or {}).get("prompt_tokens", 0) or 0 for r in recs),
        "completion_tokens": sum((r.get("usage") or {}).get("completion_tokens", 0) or 0 for r in recs),
        "max_prompt_tokens": max([(r.get("usage") or {}).get("prompt_tokens", 0) or 0 for r in recs] or [0]),
        "latency_ms_median": lat[len(lat) // 2] if lat else None,
        "latency_ms_p95": lat[int(len(lat) * 0.95)] if lat else None,
        "latency_ms_max": lat[-1] if lat else None,
    }


if __name__ == "__main__":
    s = summarize(sys.argv[1])
    if "--malformed" in sys.argv:
        print(s["malformed_outputs"])
    else:
        print(json.dumps(s, indent=4, ensure_ascii=False))
