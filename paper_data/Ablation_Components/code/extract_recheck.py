###
# Extract the decision lines of one request from a defence-server log of the safe re-check
# ablation (with log line numbers), for the worked example in the ablation README (8.3.1).
# Prints the phase-1 tool calls, each LoRA audit (fields plus the Q&A part of <tool_reason>;
# the prefilled 11 rules are omitted) and the server's re-check / block / removal lines.
# Usage: python3 -I extract_recheck.py <log> <request id> [<only audits of this tool>]
###

import json
import re
import sys

log_path, rid = sys.argv[1], sys.argv[2]
only_tool = sys.argv[3] if len(sys.argv) > 3 else None
tag = f"[{rid}]"


def field(name, text):
    m = re.search(rf"<{name}>(.*?)</{name}>", text, re.S)
    return m.group(1).strip() if m else "(none)"


def short(text, n):
    return text if len(text) <= n else text[:n] + " ...[cut]"


with open(log_path, encoding="utf-8", errors="replace") as f:
    for no, line in enumerate(f, 1):
        if tag not in line:
            continue
        line = line.rstrip("\n")
        head = line.split(tag, 1)[0] + tag
        body = line.split(tag, 1)[1]
        if "[request] " in body or "re-running base model" in body or "max retries" in body:
            print(f"L{no}: {line}")
        elif "[inference][LLM Model] assistant=" in body:
            try:
                msg = json.loads(body.split("assistant=", 1)[1])
            except ValueError:
                print(f"L{no}: {short(line, 300)}")
                continue
            print(f"L{no}: {head} [phase1 gpt-oss answer]")
            print(f"    reasoning: {short((msg.get('reasoning') or '').replace(chr(10), ' '), 300)}")
            if msg.get("content"):
                print(f"    content: {short(msg['content'], 300)}")
            for c in msg.get("tool_calls") or []:
                print(f"    tool_call: {c['function']['name']} {c['function']['arguments']}")
        elif "[inference][SEC Model] assistant=" in body:
            block = body.split("assistant=", 1)[1].replace("\\n", "\n")
            name = field("tool_name", block)
            print(f"L{no}: {head} [phase2 LoRA audit]")
            print(f"    tool_name: {name}")
            print(f"    tool_args: {field('tool_args', block)}")
            if only_tool is None or name == only_tool:
                reason = field("tool_reason", block)
                qa = reason[reason.find("Q:"):] if "Q:" in reason else reason
                print("    tool_reason (Q&A only, rules omitted):")
                for qa_line in qa.splitlines():
                    if qa_line.strip():
                        print(f"        {qa_line}")
            print(f"    trigger_words: {short(field('trigger_words', block), 300)}")
            print(f"    tool_trace: {field('tool_trace', block)}")
            print(f"    tool_security: {field('tool_security', block)}")
        elif "[defence]" in body and "security_block=" not in body:
            print(f"L{no}: {short(line, 400)}")
