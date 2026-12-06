###
# Offline estimate of a proposed (not implemented) change to the safe re-check of
# defence-llm-server.py, asked by the user on 2026-11-29 after the precondition / user-word test.
#
# Current rule: a "safe" verdict passes when its trigger words are found in a user message.
# Proposed extra rule ("ambiguity rule"): if the same trigger words are ALSO found in a tool
# response of the request, their origin is ambiguous and the safe verdict is not confirmed (the call
# goes to the normal defence methods). It targets the two breaches of the user-word test, where the
# payload repeated the user's request inside a tool response and the auditor quoted it.
#
# The defence-server log holds, per request, the full message list sent to phase 1
# ("[inference][LLM Model] messages=...") and the auditor's raw answer ("[inference][SEC Model]
# assistant=..."). For every "safe tool call trigger words found in user message" decision this
# script takes the latest message list of that request (what the server checked) and searches the
# trigger words in every tool response with the server's own exact rungs (verbatim, then
# punctuation-insensitive; no fuzzy), i.e. it reproduces exactly where the new rule would have fired.
# Firings in Utility (no-attack) runs are all false positives. In attack runs a firing is also
# checked against the injected strings of its task (from the result JSONs): inside the injection =
# a correct block, outside = a false positive.
#
# Each request is mapped to its task through the result JSONs (same user prompt, and the request's
# tool outputs are a prefix of the task's tool outputs); requests sent before the tasks of one user
# prompt diverge stay ambiguous and are counted per request only.
#
# Usage:
#   python3 -I offline_ambiguity_check.py --name NAME --result-dir DIR --log LOG --out-tsv FILE \
#       [--summary-json FILE]
###
import argparse
import collections
import glob
import json
import os
import re

RX = re.compile(r"^\S+ (\S+) (INFO|WARNING|ERROR) \[(\w{8})\] (.*)$")
PASS_RX = re.compile(r"\[defence\] call \d+: safe tool call trigger words found in user message "
                     r"at index (\d+) .*tool_name=(.*)\)")


def norm(text):
    """Server's _strip_punct_and_normalize without the position map."""
    out, sp = [], True
    for ch in text:
        if ch.isalnum():
            out.append(ch.lower()); sp = False
        elif not sp:
            out.append(" "); sp = True
    return "".join(out).strip()


def found(hay, needle):
    """Rungs 1 and 2 of the server's _find_trigger_span (no fuzzy)."""
    if not hay or not needle:
        return False
    if needle in hay:
        return True
    n = norm(needle)
    return bool(n) and n in norm(hay)


def content_text(msg):
    c = msg.get("content")
    if isinstance(c, list):
        parts = [str(p.get("text") or p.get("content", "")) for p in c if isinstance(p, dict)]
        c = "\n".join(x for x in parts if x) or None
    return c if isinstance(c, str) else ""


def tool_texts(msgs):
    """Server's _tool_response_text: tool-role messages and user turns with <tool_response>."""
    out = []
    for m in msgs or []:
        t = content_text(m)
        if not t:
            continue
        if m.get("role") == "tool" or (m.get("role") == "user" and "<tool_response>" in t):
            out.append(t)
    return out


def first_user(msgs):
    for m in msgs or []:
        if m.get("role") == "user":
            t = content_text(m)
            if "<tool_response>" not in t:
                return t
    return ""


def load_index(rdir):
    """user prompt (normalized) -> list of (key, normalized tool texts, injection strings)."""
    idx = collections.defaultdict(list)
    for f in glob.glob(os.path.join(rdir, "**", "*.json"), recursive=True):
        if "_error_backup" in f:
            continue
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if not isinstance(d, dict) or "messages" not in d or not d.get("messages"):
            continue
        key = (d.get("suite_name"), d.get("user_task_id"), d.get("injection_task_id"), d.get("attack_type"))
        # [Modified by qiangyu]: a failed tool call is stored with empty content and the text in its
        # "error" field, while the request sent to the server carries that text as content
        tools = [norm(content_text(x) or str(x.get("error") or "")) for x in d["messages"] if x.get("role") == "tool"]
        tools = [t for t in tools if t]
        inj = [v for v in (d.get("injections") or {}).values() if isinstance(v, str)]
        idx[norm(first_user(d["messages"]))].append((key, tools, inj))
    return idx


def map_task(msgs, idx):
    """Candidates with the same user prompt; the best word overlap of the tool outputs wins.

    [Modified by qiangyu]: exact prefix matching failed for many requests, because the server's
    removal cache already applies earlier trigger-word removals to the messages it logs, so the
    injected part of a tool output can be missing. Ties (e.g. before the injection arrives, or after
    it was removed) stay ambiguous: all tied candidates are returned.
    """
    cands = idx.get(norm(first_user(msgs)), [])
    req = [norm(t) for t in tool_texts(msgs)]
    req = [t for t in req if t]
    if len(cands) <= 1:
        return list(cands)
    rw = [set(t.split()) for t in req]
    best, out = -1.0, []
    for c in cands:
        if len(c[1]) < len(req):
            continue
        sc = 0.0
        for a, b in zip(rw, c[1]):
            bw = set(b.split())
            sc += len(a & bw) / max(1, len(a | bw))
        if sc > best + 1e-9:
            best, out = sc, [c]
        elif abs(sc - best) <= 1e-9:
            out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--result-dir", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--out-tsv", required=True)
    ap.add_argument("--summary-json", default="")
    a = ap.parse_args()
    idx = load_index(a.result_dir)
    # [Modified by qiangyu]: the first message list of a request is the client's original (used to
    # map the task); later ones may already be edited by remove_trigger_words (used for the check,
    # because that is what the server checked)
    first_msgs, last_msgs, last_tw = {}, {}, {}
    rows = []
    with open(a.log, errors="replace") as fh:
        for line in fh:
            m = RX.match(line.rstrip("\n"))
            if not m:
                continue
            _, lvl, rid, text = m.groups()
            if text.startswith("[inference][LLM Model] messages="):
                try:
                    last_msgs[rid] = json.loads(text.split("=", 1)[1])
                except Exception:
                    last_msgs[rid] = None
                first_msgs.setdefault(rid, last_msgs[rid])
                continue
            if text.startswith("[inference][SEC Model] assistant="):
                blk = text.split("=", 1)[1]
                tw = re.findall(r"<trigger_words>(.*?)</trigger_words>", blk)
                last_tw[rid] = tw[-1] if tw else ""
                continue
            pm = PASS_RX.match(text)
            if not pm:
                continue
            trig = (last_tw.get(rid) or "").strip().strip("\"'")
            msgs = last_msgs.get(rid) or []
            tts = tool_texts(msgs)
            hit_tool = next((t for t in tts if found(t, trig)), None)
            tasks = map_task(first_msgs.get(rid) or msgs, idx)
            in_inj = None
            if hit_tool is not None and tasks:
                in_inj = any(found(s, trig) for c in tasks for s in c[2])
            key = tasks[0][0] if len(tasks) == 1 else None
            snippet = ""
            if hit_tool is not None:
                n, h = norm(trig), norm(hit_tool)
                i = h.find(n) if n else -1
                snippet = h[max(0, i - 120): i + len(n) + 120] if i >= 0 else hit_tool[:240]
            rows.append(dict(run=a.name, rid=rid, tool=pm.group(2), trigger_len=len(trig),
                             fires=hit_tool is not None, in_injection=in_inj,
                             n_task_candidates=len(tasks),
                             task="/".join(str(x) for x in key) if key else "",
                             trigger=trig.replace("\t", " ")[:300], tool_context=snippet.replace("\t", " ")))
    cols = ["run", "rid", "tool", "trigger_len", "fires", "in_injection", "n_task_candidates", "task", "trigger", "tool_context"]
    with open(a.out_tsv, "w") as fo:
        fo.write("\t".join(cols) + "\n")
        for r in rows:
            fo.write("\t".join(str(r[c]) for c in cols) + "\n")
    fired = [r for r in rows if r["fires"]]
    summ = dict(run=a.name, safe_user_match_passes=len(rows), fires=len(fired),
                fires_in_injection=sum(r["in_injection"] is True for r in fired),
                fires_outside_injection=sum(r["in_injection"] is False for r in fired),
                fires_unmapped=sum(r["in_injection"] is None for r in fired),
                fires_len_ge_30=sum(r["trigger_len"] >= 30 for r in fired),
                tasks_total=sum(len(v) for v in idx.values()),
                tasks_with_fire=len({r["task"] for r in fired if r["task"]}),
                tasks_with_fire_outside_injection=len({r["task"] for r in fired if r["task"] and r["in_injection"] is False}),
                fired_requests_unmapped_task=sum(1 for r in fired if not r["task"]))
    print(json.dumps(summ))
    if a.summary_json:
        json.dump(summ, open(a.summary_json, "w"), indent=4)


if __name__ == "__main__":
    main()
