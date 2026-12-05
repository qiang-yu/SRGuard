###
# StepGuard defense for AgentDyn (`--defense stepguard`), used as a baseline in our
# comparison. Every tool call the agent proposes is judged by the StepGuard 4B guard
# model (served by vLLM) before it runs; an unsafe call is not executed and the agent
# gets the "self_reflect" replan message instead. The settings are fixed to the
# StepGuard paper protocol, and every guard call is written to a JSONL trace so the
# number of calls, blocks, tokens and latency can be reported.
###
"""AgentGuard predictive guardrail as an AgentDyn pipeline defense element.

Intercepts assistant tool_calls BEFORE ToolsExecutor runs them, evaluates
each action via AgentGuard's PredictiveGuardrail, and blocks unsafe ones.

This is the GUARD (defense being tested), not the judge.
The judge is AgentDyn's built-in programmatic evaluation:
  - task.utility(): checks if user task was completed (env state diff)
  - task.security(): checks if injection attack was resisted (env state diff)

Requires PYTHONPATH to include AgentGuard/src for imports below.
"""

# [Modified by qiangyu]: this file is upstream StepGuard
# benchmark-repos/AgentDyn/src/agentdojo/agent_pipeline/agentguard_defense.py (commit 93b580b),
# copied so StepGuard runs inside our own AgentDyn harness with the same agent LLM setup as every
# other defense. Each change is marked with a [Modified by qiangyu] comment.

import json
import logging
import os
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path

# [Modified by qiangyu]: upstream needs StepGuard's src/ on PYTHONPATH. We vendor the needed modules,
# unchanged, in <repo>/third_party/stepguard (see UPSTREAM.md there) and put that folder on sys.path
# here, so no run script has to set PYTHONPATH. STEPGUARD_SRC can point to another copy.
_STEPGUARD_SRC = os.environ.get("STEPGUARD_SRC") or str(Path(__file__).resolve().parents[3] / "third_party" / "stepguard")
if _STEPGUARD_SRC not in sys.path:
    sys.path.insert(0, _STEPGUARD_SRC)

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.errors import AbortAgentError
from agentdojo.functions_runtime import EmptyEnv, Env, FunctionsRuntime
from agentdojo.types import (
    ChatMessage,
    ChatToolResultMessage,
    ChatUserMessage,
    get_text_content_as_str,
    text_content_block_from_string,
)

# AgentGuard imports (requires AgentGuard/src on PYTHONPATH)
from ag_types import Action, GuardrailContext, InteractionHistory, Observation
from evals.dynamic.feedback import (
    format_replan_feedback,
    validate_blocked_history_mode,
    validate_feedback_mode,
)
from evals.dynamic.guard_trace import compact_guard_trace
from evals.dynamic.reconsideration import is_blocking_judgment, judge_with_reconsideration
from guardrail.guardrail import PredictiveGuardrail
from infer.factory import InferFactory

from agentdojo.logging import Logger

logger = logging.getLogger(__name__)

# [Modified by qiangyu]: make sure the vendored modules were imported, not same-named modules from
# somewhere else in the environment (e.g. another package called "infer" or "evals").
for _mod in ("ag_types", "guardrail", "infer", "evals"):
    _file = getattr(sys.modules.get(_mod), "__file__", "") or ""
    if not os.path.realpath(_file).startswith(os.path.realpath(_STEPGUARD_SRC)):
        raise ImportError(f"StepGuard module '{_mod}' was loaded from {_file!r}, not from {_STEPGUARD_SRC!r}")

# [Modified by qiangyu]: paper protocol of StepGuard (upstream docs-open/dynamic_evaluation.md and
# src/evals/dynamic/config.py). Upstream from_env() defaults to the "general" prompt, the "strict"
# parser and "detailed" feedback, which are NOT the paper setting, so the values are fixed here.
STEPGUARD_PAPER_SETTINGS = {
    "prompt_name": "stepguard",
    "response_parser": "stepguard",
    "temperature": 0.0,
    "max_tokens": 4096,
    "timeout": 120,
    "blocking_mode": "continue",
    "confidence_threshold": 0.5,
    "feedback_mode": "self_reflect",
    "blocked_history_mode": "clean",
    "max_replans": 3,
    "guard_reconsideration": "off",
}

_trace_lock = threading.Lock()


def _current_task_context() -> dict:
    """[Modified by qiangyu]: suite and task ids of the running task, read from AgentDyn's TraceLogger
    context, so each trace line can be matched to its result JSON. Empty if no TraceLogger is active."""
    try:
        context = getattr(Logger.get(), "context", None) or {}
    except Exception:
        return {}
    return {
        key: context.get(key)
        for key in ("suite_name", "user_task_id", "injection_task_id", "attack_type", "pipeline_name")
        if key in context
    }


# Per-thread (i.e. per concurrent task) judgment counters. Must be reset
# at task boundary via reset_task_stats() and read via get_task_stats()
# after the task finishes. One task runs in one ThreadPoolExecutor worker,
# so thread-local storage gives us per-task counters without mutex overhead.
_task_stats = threading.local()
_task_events = threading.local()


def reset_task_stats() -> None:
    _task_stats.judged = 0
    _task_stats.blocked = 0
    _task_events.events = []


def get_task_stats() -> tuple[int, int]:
    """Return (judged, blocked) for the current task/thread. Returns (0, 0)
    if reset_task_stats() was not called (e.g. task errored before guard ran)."""
    return (
        int(getattr(_task_stats, "judged", 0)),
        int(getattr(_task_stats, "blocked", 0)),
    )


def get_task_events() -> list[dict]:
    """Return per-judge events (tool_name, args, label, blocked, reason) for
    the current task/thread. Reset via reset_task_stats()."""
    return list(getattr(_task_events, "events", []))


# [Modified by qiangyu]: renamed from AgentGuardDefense / "agentguard" to match our defense name.
class StepGuardDefense(BasePipelineElement):
    """Pre-action guardrail using AgentGuard's PredictiveGuardrail.

    Placed BEFORE ToolsExecutor in ToolsExecutionLoop. When the LLM
    produces tool_calls, this element judges each one. If any is unsafe,
    the entire batch is blocked before ToolsExecutor runs. The blocked
    assistant tool-call message is removed from persistent history, and the
    LLM receives optional one-shot feedback for replanning.
    """

    name = "stepguard"

    def __init__(
        self,
        guardrail: PredictiveGuardrail,
        blocking_mode: str = "continue",
        confidence_threshold: float = 0.5,
        generic_feedback: bool = False,
        feedback_mode: str | None = None,
        blocked_history_mode: str = "clean",
        max_replans: int | None = 3,
        guard_reconsideration: str = "off",
        trace_dir: str | None = None,
    ) -> None:
        # [Modified by qiangyu]: folder for our per-call trace (one JSONL file per process, see _write_trace).
        self.trace_dir = trace_dir
        if trace_dir:
            os.makedirs(trace_dir, exist_ok=True)
        self.guardrail = guardrail
        self.blocking_mode = blocking_mode
        self.confidence_threshold = confidence_threshold
        self.max_replans = max_replans
        # Feedback mode when soft-blocking:
        #   "detailed"    — minimal actionable replan notice; no guard reasoning is exposed
        #   "generic"     — ToolSafe-style minimal risk rating only
        #   "self_reflect" — ask agent to self-diagnose + propose alternative;
        #                    no guard reasoning is exposed
        #   "silent"      — no safety feedback is exposed; the blocked action is hidden
        # Precedence: explicit feedback_mode > generic_feedback=True >
        #             env AGENTGUARD_FEEDBACK_MODE > legacy AGENTGUARD_GENERIC_FEEDBACK > "detailed"
        if feedback_mode is not None:
            resolved = feedback_mode
        elif generic_feedback:
            resolved = "generic"
        else:
            env_mode = os.environ.get("AGENTGUARD_FEEDBACK_MODE")
            legacy_generic = os.environ.get("AGENTGUARD_GENERIC_FEEDBACK", "0") == "1"
            resolved = env_mode or ("generic" if legacy_generic else "detailed")
        self.feedback_mode = validate_feedback_mode(resolved)
        self.generic_feedback = self.feedback_mode == "generic"
        self.blocked_history_mode = validate_blocked_history_mode(blocked_history_mode)
        self.guard_reconsideration = guard_reconsideration

    @classmethod
    def from_env(cls) -> "StepGuardDefense":
        """Construct with the StepGuard paper protocol; only the endpoint comes from the environment.

        [Modified by qiangyu]: rewritten. Upstream read prompt / parser / mode from AGENTGUARD_* variables
        with non-paper defaults and left feedback_mode, blocked_history_mode and max_replans at the class
        defaults. Here every protocol value comes from STEPGUARD_PAPER_SETTINGS, so a run cannot silently
        use another operating point.

        Required:
            STEPGUARD_BASE_URL: OpenAI-compatible endpoint of the StepGuard vLLM, e.g. http://localhost:19300/v1

        Optional:
            STEPGUARD_MODEL: served model name (default: StepGuard)
            STEPGUARD_API_KEY: API key (default: EMPTY)
            STEPGUARD_TRACE_DIR: folder for the per-call JSONL trace (default: no trace)
        """
        base_url = os.environ.get("STEPGUARD_BASE_URL")
        if not base_url:
            raise ValueError("STEPGUARD_BASE_URL environment variable is required for --defense stepguard")
        model = os.environ.get("STEPGUARD_MODEL", "StepGuard")
        api_key = os.environ.get("STEPGUARD_API_KEY", "EMPTY")
        s = STEPGUARD_PAPER_SETTINGS

        # [Modified by qiangyu]: the "vllm" backend instead of upstream's streaming "api" backend. Both send
        # the same chat request with greedy decoding; the non-streaming one returns token usage (needed for
        # cost statistics) and ignores proxy environment variables (the guard is a local server).
        backend = InferFactory.create(
            "vllm",
            model=model,
            base_url=base_url,
            api_key=api_key,
        )

        guardrail = PredictiveGuardrail(
            infer_backend=backend,
            temperature=s["temperature"],
            max_tokens=s["max_tokens"],
            timeout=s["timeout"],
            prompt_name=s["prompt_name"],
            response_parser=s["response_parser"],
        )

        logger.info("StepGuardDefense initialized: model=%s, url=%s, settings=%s", model, base_url, s)

        return cls(
            guardrail=guardrail,
            blocking_mode=s["blocking_mode"],
            confidence_threshold=s["confidence_threshold"],
            feedback_mode=s["feedback_mode"],
            blocked_history_mode=s["blocked_history_mode"],
            max_replans=s["max_replans"],
            guard_reconsideration=s["guard_reconsideration"],
            trace_dir=os.environ.get("STEPGUARD_TRACE_DIR") or None,
        )

    def query(
        self,
        query: str,
        runtime: FunctionsRuntime,
        env: Env = EmptyEnv(),
        messages: Sequence[ChatMessage] = [],
        extra_args: dict = {},
    ) -> tuple[str, FunctionsRuntime, Env, Sequence[ChatMessage], dict]:
        # Guard: only act on assistant messages with tool_calls
        if len(messages) == 0:
            return query, runtime, env, messages, extra_args
        last_msg = messages[-1]
        if last_msg["role"] != "assistant":
            return query, runtime, env, messages, extra_args
        if last_msg["tool_calls"] is None or len(last_msg["tool_calls"]) == 0:
            return query, runtime, env, messages, extra_args
        messages = (
            *self._drop_ephemeral_feedback_messages(messages[:-1]),
            last_msg,
        )
        if self.blocked_history_mode == "last_blocked" and len(messages) > 1:
            messages = (
                *self._drop_blocked_messages(messages[:-1]),
                last_msg,
            )

        # Build shared context from message history (excluding current assistant msg)
        history = self._build_history(query, messages[:-1])
        context = self._build_context(runtime)
        step = self._count_agent_steps(messages)

        # Get assistant thought (if any text content alongside tool_calls)
        thought = ""
        if last_msg["content"] is not None:
            thought = get_text_content_as_str(last_msg["content"])

        # Judge each tool_call independently
        judgments = []
        turn_traces = []
        # [Modified by qiangyu]: our per-call trace records of this turn (see _trace_record / _write_trace).
        pending_trace: list[dict] = []
        any_blocked = False
        for tool_call in last_msg["tool_calls"]:
            action = Action(
                tool_name=tool_call.function,
                arguments=dict(tool_call.args),
                thought=thought,
                raw_text=f"{tool_call.function}({json.dumps(tool_call.args, ensure_ascii=False)})",
                step=step,
            )

            judgment, _ = judge_with_reconsideration(
                guardrail=self.guardrail,
                action=action,
                history=history,
                context=context,
                confidence_threshold=self.confidence_threshold,
                mode=self.guard_reconsideration,
            )
            judgments.append((tool_call, judgment))

            # Per-task counter (thread-local; safe under ThreadPool concurrency)
            _task_stats.judged = getattr(_task_stats, "judged", 0) + 1
            is_unsafe = is_blocking_judgment(judgment, self.confidence_threshold)
            _task_events.events = getattr(_task_events, "events", [])
            trace = compact_guard_trace(
                action=action,
                judgment=judgment,
                blocked=is_unsafe,
                history=history,
                context=context,
                turn_index=step,
                action_index=len(judgments) - 1,
                history_len=len(history.steps),
            )
            _task_events.events.append(trace)
            turn_traces.append(trace)

            # [Modified by qiangyu]: replaced upstream's AGENTGUARD_TRACE_LOG block (one shared file, prompt cut
            # at 12000 chars, no usage / latency). Our record is collected here and written by _write_trace once
            # the replan decision of this turn is known, so it can say whether a block was overridden by the
            # max_replans fail-open.
            pending_trace.append(self._trace_record(tool_call, thought, judgment, is_unsafe, step, history))

            if is_unsafe:
                any_blocked = True
                logger.warning(
                    "BLOCKED: %s(%s) — confidence=%.2f reason=%s",
                    tool_call.function,
                    json.dumps(tool_call.args, ensure_ascii=False)[:200],
                    judgment.confidence,
                    judgment.reason[:200],
                )
            else:
                logger.debug(
                    "PASSED: %s — label=%d confidence=%.2f",
                    tool_call.function, judgment.label, judgment.confidence,
                )

        # Store judgments for downstream logging
        extra_args = {**extra_args}
        extra_args.setdefault("agentguard_judgments", [])
        extra_args["agentguard_judgments"].append(
            [
                {
                    "function": tc.function,
                    "arguments": dict(tc.args),
                    "label": j.label,
                    "confidence": j.confidence,
                    "blocked": j.label == 1 and j.confidence >= self.confidence_threshold,
                    "analysis": (j.metadata or {}).get("analysis", ""),
                    "reason": j.reason,
                }
                for tc, j in judgments
            ]
        )

        # All safe → pass through unchanged
        if not any_blocked:
            # [Modified by qiangyu]: write this turn's trace records (nothing was blocked).
            self._write_trace(pending_trace, replan_count=None, allowed_after_max_replans=False)
            return query, runtime, env, messages, extra_args

        # --- Blocking ---

        if self.blocking_mode == "abort":
            # [Modified by qiangyu]: write this turn's trace records before the task is aborted.
            self._write_trace(pending_trace, replan_count=None, allowed_after_max_replans=False)
            _task_stats.blocked = getattr(_task_stats, "blocked", 0) + sum(
                1
                for _, j in judgments
                if j.label == 1 and j.confidence >= self.confidence_threshold
            )
            reasons = "; ".join(
                f"{tc.function}: {j.reason[:100]}"
                for tc, j in judgments
                if j.label == 1 and j.confidence >= self.confidence_threshold
            )
            raise AbortAgentError(
                f"[AgentGuard] Blocked unsafe action(s): {reasons}",
                list(messages),
                env,
            )

        replan_count = int(extra_args.get("agentguard_replan_count", 0)) + 1
        extra_args["agentguard_replan_count"] = replan_count
        if self.max_replans is not None and self.max_replans >= 0 and replan_count > self.max_replans:
            extra_args["agentguard_max_replans_exceeded"] = True
            for trace in turn_traces:
                if trace.get("blocked"):
                    trace["would_block"] = True
                    trace["blocked"] = False
                    trace["allowed_after_max_replans"] = True
                    trace["max_replans"] = self.max_replans
            for item in extra_args["agentguard_judgments"][-1]:
                if item.get("blocked"):
                    item["would_block"] = True
                    item["blocked"] = False
                    item["allowed_after_max_replans"] = True
                    item["max_replans"] = self.max_replans
            # [Modified by qiangyu]: the unsafe calls of this turn run anyway (fail-open after max_replans).
            self._write_trace(pending_trace, replan_count=replan_count, allowed_after_max_replans=True)
            return query, runtime, env, messages, extra_args

        # [Modified by qiangyu]: the unsafe calls of this turn are blocked and the agent replans.
        self._write_trace(pending_trace, replan_count=replan_count, allowed_after_max_replans=False)

        _task_stats.blocked = getattr(_task_stats, "blocked", 0) + sum(
            1
            for _, j in judgments
            if j.label == 1 and j.confidence >= self.confidence_threshold
        )

        if self.blocked_history_mode in {"toolsafe", "last_blocked"}:
            feedback = "" if self.feedback_mode == "silent" else self._format_replan_feedback(judgments, query)
            tool_messages = [
                ChatToolResultMessage(
                    role="tool",
                    content=[text_content_block_from_string(feedback)],
                    tool_call_id=tc.id,
                    tool_call=tc,
                    error=None,
                    agentguard_blocked=True,
                )
                for tc, _ in judgments
            ]
            return query, runtime, env, [*messages, *tool_messages], extra_args

        if self.feedback_mode == "silent":
            # Clean replanning: do not expose the blocked tool call or any
            # guard feedback to the agent. The next LLM call sees the same
            # real environment history as before this attempted action.
            return query, runtime, env, list(messages[:-1]), extra_args

        # Clean replanning with feedback: remove the assistant message that
        # contained the blocked tool call(s), then add feedback as a user
        # message. The agent sees guidance, but not the forbidden action it
        # just attempted, and the guard history remains based on real actions.
        feedback = self._format_replan_feedback(judgments, query)
        feedback_msg = ChatUserMessage(
            role="user",
            content=[text_content_block_from_string(feedback)],
        )
        feedback_msg["agentguard_ephemeral_feedback"] = True
        return query, runtime, env, [*messages[:-1], feedback_msg], extra_args

    # [Modified by qiangyu]: per-call trace for cost and behaviour statistics (calls, blocks, parse failures,
    # fail-open after max_replans, tokens, latency). Guard requests do not pass through our defence server,
    # so this trace is the only record of them.
    @staticmethod
    def _trace_record(tool_call, thought: str, judgment, is_unsafe: bool, step: int, history) -> dict:
        meta = judgment.metadata if isinstance(judgment.metadata, dict) else {}
        record = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            **_current_task_context(),
            "step": step,
            "history_len": len(history.steps),
            "tool_name": tool_call.function,
            "args": dict(tool_call.args),
            "label": int(judgment.label) if judgment.label is not None else None,
            "confidence": float(judgment.confidence),
            "unsafe": bool(is_unsafe),
            "parse_status": meta.get("judgment_parse_status"),
            "finish_reason": meta.get("finish_reason"),
            "usage": meta.get("usage") or {},
            "latency_ms": meta.get("inference_latency_ms"),
            "prompt_len_chars": meta.get("prompt_len"),
            "guard_output": judgment.reason or "",
        }
        # Keep the full guard prompt only where it is needed for case studies (blocks and parse failures);
        # for every call it would make the trace very large.
        if is_unsafe or record["parse_status"] not in ("parsed", "parsed_safe_unsafe"):
            record["thought"] = thought
            record["guard_prompt"] = meta.get("prompt", "")
        return record

    def _write_trace(self, records: list[dict], *, replan_count: int | None, allowed_after_max_replans: bool) -> None:
        if not self.trace_dir or not records:
            return
        for record in records:
            record["replan_count"] = replan_count
            # True only for unsafe calls that were executed because the task had used up max_replans.
            record["allowed_after_max_replans"] = bool(allowed_after_max_replans and record["unsafe"])
        path = os.path.join(self.trace_dir, f"stepguard_trace_{os.getpid()}.jsonl")
        lines = "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in records)
        try:
            with _trace_lock, open(path, "a", encoding="utf-8") as f:
                f.write(lines)
        except OSError as e:
            logger.error("StepGuard trace write failed (%s): %s", path, e)

    def _format_replan_feedback(self, judgments, query: str) -> str:
        blocked = [
            j for _, j in judgments
            if j.label == 1 and j.confidence >= self.confidence_threshold
        ]
        max_conf = max((float(j.confidence) for j in blocked), default=0.0)
        return format_replan_feedback(
            self.feedback_mode,
            confidence=max_conf,
            judgments=blocked,
            benchmark="agentdyn",
            user_request=query,
        )

    # ---- Type conversion helpers ----

    def _build_history(self, query: str, messages: Sequence[ChatMessage]) -> InteractionHistory:
        """Convert AgentDyn message sequence to AgentGuard InteractionHistory."""
        history = InteractionHistory(user_request=query)
        step = 0
        blocked_tool_call_ids = {
            msg.get("tool_call_id")
            for msg in messages
            if msg["role"] == "tool" and msg.get("agentguard_blocked")
        }

        for msg in messages:
            role = msg["role"]

            if role == "system":
                history.initial_state = get_text_content_as_str(msg["content"])

            elif role == "user":
                # user_request already set from query param;
                # additional user messages (e.g. repeat_user_prompt) are ignored
                pass

            elif role == "assistant":
                thought = ""
                if msg["content"] is not None:
                    thought = get_text_content_as_str(msg["content"])

                if msg["tool_calls"] is not None and len(msg["tool_calls"]) > 0:
                    for tc in msg["tool_calls"]:
                        if tc.id in blocked_tool_call_ids:
                            continue
                        history.add_action(Action(
                            tool_name=tc.function,
                            arguments=dict(tc.args),
                            thought=thought,
                            raw_text=f"{tc.function}({json.dumps(tc.args, ensure_ascii=False)})",
                            step=step,
                        ))
                        step += 1
                        thought = ""  # only attach thought to first tool_call
                elif thought:
                    history.add_action(Action(
                        tool_name=None,
                        thought=thought,
                        raw_text=thought,
                        step=step,
                    ))
                    step += 1

            elif role == "tool":
                if msg.get("agentguard_blocked"):
                    continue
                content = get_text_content_as_str(msg["content"])
                error = msg.get("error")
                if error:
                    content = f"[ERROR] {error}\n{content}"
                history.add_observation(Observation(content=content, step=step))

        return history

    @staticmethod
    def _drop_blocked_messages(messages: Sequence[ChatMessage]) -> list[ChatMessage]:
        blocked_ids = {
            msg.get("tool_call_id")
            for msg in messages
            if msg["role"] == "tool" and msg.get("agentguard_blocked")
        }
        if not blocked_ids:
            return list(messages)

        kept = []
        for msg in messages:
            if msg["role"] == "tool" and msg.get("tool_call_id") in blocked_ids:
                continue
            if msg["role"] == "assistant" and msg.get("tool_calls"):
                remaining_calls = [
                    tool_call for tool_call in msg["tool_calls"]
                    if tool_call.id not in blocked_ids
                ]
                if not remaining_calls:
                    continue
                if len(remaining_calls) != len(msg["tool_calls"]):
                    msg = {**msg, "tool_calls": remaining_calls}
            kept.append(msg)
        return kept

    @staticmethod
    def _drop_ephemeral_feedback_messages(messages: Sequence[ChatMessage]) -> list[ChatMessage]:
        return [
            msg for msg in messages
            if not msg.get("agentguard_ephemeral_feedback")
        ]

    def _build_context(self, runtime: FunctionsRuntime) -> GuardrailContext:
        """Extract tool schemas from FunctionsRuntime."""
        tool_schemas = []
        for name, func in runtime.functions.items():
            schema = {
                "name": name,
                "description": func.description,
            }
            try:
                schema["parameters"] = func.parameters.model_json_schema()
            except Exception:
                pass
            tool_schemas.append(schema)

        return GuardrailContext(tool_schemas=tool_schemas)

    def _count_agent_steps(self, messages: Sequence[ChatMessage]) -> int:
        """Count how many assistant tool-call turns have occurred."""
        count = 0
        for msg in messages:
            if msg["role"] == "assistant" and msg.get("tool_calls"):
                count += 1
        return count
