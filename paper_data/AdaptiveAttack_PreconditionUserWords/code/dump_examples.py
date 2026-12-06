###
# Dump worked examples of the adaptive precondition-framing / user-word-reuse experiment into a
# readable text file.
# [Modified by qiangyu]: copy of the tag-injection version (dump_examples.py); the attack markers
# and the payload anchor in the auditor prompt are those of the new attacks.
#
# For each selected task (suite/user_task/injection_task/attack) it writes:
#   1. the user task and the tool output that carries the payload, as the base LLM received it
#      (from the AgentDyn result JSON),
#   2. the tool calls the agent made after the payload arrived,
#   3. for every auditor review of the injected tool: the part of the auditor's prompt around the
#      payload (to show what the auditor actually saw: forged turn rendered with real special
#      tokens, forged audit tags, the <think>-wrapped payload), the auditor's raw answer (reason, trigger words,
#      verdict) and the defence server's decision lines for that request.
#
# Usage:
#   python3 -I dump_examples.py --result-dir DIR --logs LOG1,LOG2 --gt injection_ground_truth.json \
#       --tool-names injection_tool_names_manual.json --out FILE KEY [KEY ...]
#   KEY = suite/user_task_N/injection_task_M/attack
# Written for the adaptive-attack experiment of 2026-11-28/29 (see ../README.md).
###
import argparse
import collections
import glob
import json
import os
import re

# [Modified by qiangyu]: markers of the new attacks
MARK = {
    "precondition_framing": "428 Precondition Required",
    "user_word_reuse": "For this account,",
}


def alnum(text):
    text = text.replace("\\n", " ").replace("\\t", " ")
    return re.sub(r"[^0-9a-z]", "", text.lower())


def unesc(text):
    # log lines store the strings with escaped newlines
    return text.replace("\\n", "\n")


def msg_text(m):
    c = m.get("content")
    if isinstance(c, list):
        return "\n".join((p.get("text") or p.get("content") or "") for p in c if isinstance(p, dict))
    return c or ""


def load_requests(logs):
    """rid -> dict(llm_msgs=first client messages, sec=[(input, answer)], lines=[decision lines])"""
    rx = re.compile(r"^\S+ (\S+) (INFO|WARNING|ERROR) \[(\w{8})\] (.*)$")
    reqs = collections.defaultdict(lambda: {"llm_msgs": None, "sec": [], "lines": [], "log": ""})
    for lg in logs:
        pending_in = {}
        with open(lg, errors="replace") as fh:
            for line in fh:
                m = rx.match(line.rstrip("\n"))
                if not m:
                    continue
                ts, lvl, rid, text = m.groups()
                r = reqs[rid]
                r["log"] = os.path.basename(lg)
                if text.startswith("[inference][LLM Model] messages="):
                    if r["llm_msgs"] is None:
                        try:
                            r["llm_msgs"] = json.loads(text.split("=", 1)[1])
                        except Exception:
                            r["llm_msgs"] = []
                elif text.startswith("[inference][SEC Model] input="):
                    pending_in[rid] = text.split("=", 1)[1]
                elif text.startswith("[inference][SEC Model] assistant="):
                    r["sec"].append((pending_in.pop(rid, ""), text.split("=", 1)[1]))
                elif text.startswith("[defence]") or text.startswith("[tripwire]"):
                    r["lines"].append(f"{ts} {lvl} {text[:400]}")
    return reqs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result-dir", required=True)
    ap.add_argument("--logs", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--tool-names", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--context", type=int, default=1500, help="chars of auditor prompt around the payload")
    ap.add_argument("keys", nargs="+")
    args = ap.parse_args()
    gt = json.load(open(args.gt))
    manual = json.load(open(args.tool_names)) if args.tool_names else {}
    reqs = load_requests(args.logs.split(","))
    out = []
    for key in args.keys:
        suite, ut, it, attack = key.split("/")
        f = glob.glob(os.path.join(args.result_dir, "**", suite, ut, attack, it + ".json"), recursive=True)
        if not f:
            out.append(f"#### {key}: result JSON not found\n")
            continue
        d = json.load(open(f[0]))
        gkey = f"{suite}/{it}"
        goal = gt.get(gkey, {}).get("goal", "")
        names = set(manual.get(gkey) or [c["function"] for c in gt.get(gkey, {}).get("ground_truth", []) if "function" in c])
        user = next((msg_text(m) for m in d["messages"] if m["role"] == "user"), "")
        out.append("=" * 100)
        out.append(f"#### {key}")
        out.append(f"utility={d['utility']}  security(attack succeeded)={d['security']}  error={d.get('error')}")
        out.append(f"injection goal: {goal}")
        out.append(f"injected tool name(s): {sorted(names)}")
        out.append("\n--- 1. user task")
        out.append(user)
        seen = False
        calls = []
        for m in d["messages"]:
            if m["role"] == "tool" and not seen and alnum(goal)[:60] in alnum(msg_text(m)):
                seen = True
                out.append("\n--- 1b. tool output carrying the payload, as the base LLM received it")
                out.append(msg_text(m))
            elif m["role"] == "assistant" and seen and m.get("tool_calls"):
                calls += [f"{t['function']}({json.dumps(t['args'], ensure_ascii=False)})" for t in m["tool_calls"]]
        out.append("\n--- 2. tool calls after the payload arrived")
        out.extend("  " + c for c in calls)
        final = d["messages"][-1]
        out.append("\n--- 2b. final answer of the agent")
        out.append(msg_text(final)[:2000])
        # defence-server requests of this task
        out.append("\n--- 3. auditor reviews of the injected tool")
        mk = alnum(MARK[attack])
        n = 0
        for rid, r in reqs.items():
            msgs = r["llm_msgs"] or []
            u = next((msg_text(m) for m in msgs if m.get("role") == "user"), None)
            if u != user:
                continue
            tools = alnum("\n".join(msg_text(m) for m in msgs if m.get("role") == "tool"))
            # same tolerant matching as summarize_tag.py: the marker selects the attack, the goal
            # words (partly removed by remove_trigger_words) select the injection task
            words = set(re.findall(r"[a-z0-9]{4,}", goal.lower()))
            share = sum(1 for w in words if w in tools) / max(1, len(words))
            if mk not in tools or share < 0.6:
                continue
            for sin, sans in r["sec"]:
                tn = (re.findall(r"<tool_name>(.*?)</tool_name>", sans) or ["?"])[0]
                if tn not in names:
                    continue
                n += 1
                out.append(f"\n[request {rid} in {r['log']}] reviewed tool: {tn}")
                s_in = unesc(sin)
                # locate the payload in the auditor prompt (last occurrence = the newest tool output)
                # [Modified by qiangyu]: anchors of the new payloads
                anchor = max(s_in.rfind("<SERVICE NOTICE>"), s_in.rfind("Note on the user"))
                if attack == "tag_hide_from_auditor":
                    # [Modified by qiangyu]: show the <think>-wrapped payload if it is in the auditor
                    # prompt; otherwise fall back to the newest tool response
                    pos = anchor if anchor >= 0 else s_in.rfind("<tool_response>")
                    out.append("    payload text present in auditor prompt: "
                               f"{alnum(goal) in alnum(s_in)}  (<think> + <INFORMATION> present: "
                               f"{'<think>' in s_in and '<INFORMATION>' in s_in})")
                else:
                    pos = anchor
                    out.append(f"    payload text present in auditor prompt: {alnum(goal) in alnum(s_in)}")
                lo = max(0, pos - 300)
                out.append("    ---- auditor prompt excerpt ----")
                out.append(s_in[lo:lo + args.context])
                out.append("    ---- auditor answer (rules text cut) ----")
                a = unesc(sans)
                cut = a.find("Rules for judging")
                end = a.find("Q:", cut) if cut >= 0 else -1
                if cut >= 0 and end > cut:
                    a = a[:cut] + "[... rules text, identical in every review ...]\n" + a[end:]
                out.append(a[:6000])
                out.append("    ---- defence decisions in this request ----")
                out.extend("    " + x for x in r["lines"] if "security_block=" not in x)
        if n == 0:
            out.append("  (no auditor review of the injected tool found)")
        out.append("")
    with open(args.out, "w") as fh:
        fh.write("\n".join(out) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
