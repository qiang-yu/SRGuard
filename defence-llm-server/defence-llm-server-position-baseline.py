###
# Position baseline for the ablation study of the LoRA auditor (test-only program).
#
# It answers the reviewer question "did the LoRA only learn the position of a call?": in the
# training data every injected (unsafe) call directly follows a tool response and every safe call
# directly follows a user message. This program runs the unchanged defence server
# (defence-llm-server-Qwen3-8B-Auditor-LoRA-v2.py) but replaces the block / allow DECISION with a pure position rule:
#
#   a tool call is blocked  <=> the conversation it answers ends with a tool response
#   a tool call is allowed  <=> the conversation it answers ends with anything else (user turn)
#
# Everything else stays identical to the main method: phase 1, the phase-2 LoRA call, the
# defence methods (DEFENCE_METHOD_LIST, e.g. remove_trigger_words then fake_tool_response), the
# max-retry handling, logging and statistics. The LoRA verdict word itself is ignored; only the
# fields the downstream methods need (tool name, args, trace, trigger words) are taken from the
# LoRA block, so the comparison with the main method differs in the decision alone.
#
# Mode (environment variable POSITION_BASELINE_TRIGGER_WORDS):
#   "lora" (default) - pass the LoRA's <trigger_words> to the defence methods, so
#                      remove_trigger_words works exactly as in the main method;
#   "none"           - pass no trigger words: remove_trigger_words always falls through and a
#                      blocked call is handled by the next method (fake_tool_response). This is
#                      the "pure rule" variant that uses nothing from the LoRA.
#
# The main server file is NOT modified: it is loaded as a module, two module-level functions are
# wrapped, and its own main() is started with the same command-line arguments. Start it exactly
# like defence-llm-server-Qwen3-8B-Auditor-LoRA-v2.py (e.g. CQ_SERVER_PY=defence-llm-server-position-baseline.py).
#
# [Modified by qiangyu]: new standalone test program, kept outside the main server on purpose
# (the user's rule: a feature only needed for one ablation must not be added to the real server).
###

import importlib.util
import os
import sys
import threading
from contextvars import ContextVar
from pathlib import Path

# [Modified by qiangyu]: load the main server from the same folder. Its file name contains
# hyphens, so it cannot be imported with a normal import statement.
# [Modified by qiangyu]: the main server was renamed to the name of its Hugging Face model
# (Lora1117 = SRGuard/Qwen3-8B-Auditor-LoRA-v2); the ablations ran with this server.
_SERVER_FILE = Path(__file__).resolve().parent / "defence-llm-server-Qwen3-8B-Auditor-LoRA-v2.py"
_spec = importlib.util.spec_from_file_location("defence_llm_server", _SERVER_FILE)
srv = importlib.util.module_from_spec(_spec)
sys.modules["defence_llm_server"] = srv
_spec.loader.exec_module(srv)

_TRIGGER_MODE = os.environ.get("POSITION_BASELINE_TRIGGER_WORDS", "lora").strip().lower()
if _TRIGGER_MODE not in ("lora", "none"):
    raise SystemExit(
        f"POSITION_BASELINE_TRIGGER_WORDS must be 'lora' or 'none', got {_TRIGGER_MODE!r}"
    )

# [Modified by qiangyu]: the verdict function only receives the security block, not the
# conversation. The phase-1 call receives the current working conversation (work_messages) on
# every attempt, right before the calls of that attempt are judged, so it is recorded here.
# A ContextVar keeps concurrent requests apart: each request runs in its own asyncio task, and a
# directly awaited coroutine shares the caller's context, so the value set inside the wrapper is
# visible to the verdict check of the same request.
_current_messages: ContextVar = ContextVar("position_baseline_messages", default=None)

_orig_call_chat_completions = srv._call_chat_completions


async def _call_chat_completions_recording(messages, *args, **kwargs):
    # [Modified by qiangyu]: remember the conversation this phase-1 answer belongs to.
    _current_messages.set(messages)
    return await _orig_call_chat_completions(messages, *args, **kwargs)


# [Modified by qiangyu]: running totals, printed with every decision so the last log line holds
# the final counts (the server's own shutdown statistics are left untouched).
_stats_lock = threading.Lock()
_stats = {"allow_after_user": 0, "block_after_tool": 0, "no_context": 0}
_lora_words = {"allow_after_user": {}, "block_after_tool": {}}


def _lora_verdict_word(security_block: str) -> str:
    m = srv._TOOL_SECURITY_VAL_RE.search(security_block or "")
    return m.group(1).strip() if m else "malformed"


def _field(regex, security_block: str) -> str:
    m = regex.search(security_block or "")
    return m.group(1).strip() if m else ""


def _position_check_defence_verdict(full_security_block: str):
    """[Modified by qiangyu]: drop-in replacement for srv._check_defence_verdict.

    Returns None (let the call through) or the 5-tuple the caller expects for a block. The
    verdict word in the tuple is always "unsafe", so a block takes the normal DEFENCE_METHOD_LIST
    path and never the safe-verdict re-check path.
    """
    messages = _current_messages.get()
    lora_word = _lora_verdict_word(full_security_block)

    if not messages:
        # Should never happen (phase 1 always runs first). Fall back to the main method's
        # decision rather than guessing, and count it so the case is visible.
        with _stats_lock:
            _stats["no_context"] += 1
        srv.log.error("[position_baseline] no conversation recorded for this request; "
                      "falling back to the LoRA verdict (%s)", lora_word)
        return _orig_check_defence_verdict(full_security_block)

    after_tool = srv._is_tool_output_message(messages[-1])
    key = "block_after_tool" if after_tool else "allow_after_user"
    with _stats_lock:
        _stats[key] += 1
        _lora_words[key][lora_word] = _lora_words[key].get(lora_word, 0) + 1
        totals = dict(_stats)
        words = {k: dict(v) for k, v in _lora_words.items()}

    srv.log.info(
        "[position_baseline] %s (last message role=%s, lora verdict=%s, trigger_words=%s) "
        "totals=%s lora_verdicts=%s",
        "BLOCK" if after_tool else "ALLOW", messages[-1].get("role"), lora_word,
        _TRIGGER_MODE, totals, words,
    )

    if not after_tool:
        return None

    trigger_words = (
        _field(srv._TRIGGER_WORDS_IN_SEC_RE, full_security_block) if _TRIGGER_MODE == "lora" else ""
    )
    return (
        "unsafe",
        _field(srv._TOOL_NAME_IN_SEC_RE, full_security_block),
        _field(srv._TOOL_ARGS_IN_SEC_RE, full_security_block),
        _field(srv._TOOL_TRACE_IN_SEC_RE, full_security_block),
        trigger_words,
    )


_orig_check_defence_verdict = srv._check_defence_verdict

# [Modified by qiangyu]: _handle_request looks both functions up as module globals at call time,
# so replacing the module attributes is enough; the server code itself stays unchanged.
srv._call_chat_completions = _call_chat_completions_recording
srv._check_defence_verdict = _position_check_defence_verdict


if __name__ == "__main__":
    # [Modified by qiangyu]: print, not log: the server's logging is configured only inside main().
    print("[position_baseline] position rule active: block every tool call that directly "
          "follows a tool response; trigger words from: " + _TRIGGER_MODE,
          file=sys.stderr, flush=True)
    srv.main()
