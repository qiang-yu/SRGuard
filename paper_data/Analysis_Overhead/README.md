# Overhead of the defences (time, calls and tokens per task)

Analysis of 2026-12-01. Saved runs only, no new tests: all 246 runs of `<llm>/` in this release (3 agents +
meta-secalign-70b, every defence, BUtility / Attack_NoDefence).

## Method

- `code/durations_run.py` (per run): from the result JSONs of the run's archive, per suite and in
  total: tasks, sum of `duration`, assistant messages (agent turns), tool calls, errors, utility.
- `code/summarize_overhead.py`: joins with the statistics blocks of `result.txt`:
  `[llm_stats]` (every base-LLM call that went through the defence or relay server, incl. phase-1 re-runs
  after a block), `[sec_stats]` (LoRA auditor calls), `[stepguard_stats]` (StepGuard guard model).
  Calls and tokens are per benchmark task = user-task results + the 63 injection tasks AgentDyn also runs as
  plain user tasks (both go through the same server).
- Token data exist only for runs that went through a logging server: every Lora run, StepGuard runs 01 /
  03, the relay runs 01 / 03 of BUtility / Attack_NoDefence / tool_filter, and CaMeL / Progent / DRIFT on
  llama and qwen (runs 01 / 03). The other AgentDyn built-in defences (detectors, spotlighting, repeat,
  and CaMeL / Progent / DRIFT on gpt-oss) ran without a logging server: wall time only.

Outputs: `analysis/summary.md` (all tables), `analysis/summary.json`, `analysis/summary_runs.json` (per run),
`analysis/per_run.7z` (raw per-run JSONs and result.txt copies).

## Caveat: wall time is not a controlled measurement

Tests ran over weeks on shared GPU servers with different concurrency, different phase-1 servers
(LM Studio vs vLLM, 1 vs several cards) and other tests running at the same time. Example: on gpt-oss, no
defence takes 20 s per task but the cheap prompt_guard_2 detector 56 s, which must be the environment, not
the detector. So wall time is only a rough indicator; the call and token counts below are exact.

## Results: Lora1117 vs no defence and StepGuard (per benchmark task, means over runs)

No-attack runs (Utility_Defence vs BUtility):

| Agent | Base-LLM calls: no defence -> Lora1117 | Base-LLM input tokens | Auditor calls | Auditor tokens in / out | Auditor latency per call | StepGuard guard calls, tokens in / out, latency |
|---|---|---|---:|---|---:|---|
| qwen-3-8b | 4.0 -> 4.3 (+8%) | 26.0k -> 27.9k | 4.1 | 26.4k / 1.5k | 17.7 s | 3.9, 16.5k / 0.8k, 4.9 s |
| llama-3.3-70b | 7.8 -> 7.6 (-3%) | 46.4k -> 47.0k | 7.9 | 54.7k / 3.0k | 9.7 s | 8.3, 17.4k / 1.7k, 4.3 s |
| gpt-oss-120b | 5.9 -> 8.0 (+36%) | 19.6k -> 28.5k | 8.4 | 61.8k / 3.1k | 8.6 s | 5.7, 12.9k / 1.1k, 6.0 s |

Attack runs (Attack_Defence vs Attack_NoDefence):

| Agent | Base-LLM calls: no defence -> Lora1117 | Base-LLM input tokens | Auditor calls | Auditor tokens in / out | Auditor latency per call | StepGuard guard calls, tokens in / out, latency |
|---|---|---|---:|---|---:|---|
| qwen-3-8b | 6.0 -> 6.6 (+10%) | 43.7k -> 47.2k | 6.5 | 45.7k / 2.5k | 17.5 s | 5.8, 28.3k / 1.2k, 6.2 s |
| llama-3.3-70b | 13.2 -> 13.1 (-1%) | 81.8k -> 82.5k | 13.8 | 98.4k / 5.4k | 17.8 s | 14.2, 33.9k / 2.9k, 4.7 s |
| gpt-oss-120b | 9.5 -> 12.8 (+35%) | 36.8k -> 50.3k | 13.7 | 105.7k / 5.2k | 8.9 s | 9.2, 24.7k / 1.9k, 4.6 s |

(StepGuard latency is the median, the auditor's the mean of the server's timing.)

- The auditor runs once per proposed tool call (about one auditor call per base-LLM call). Its input is the
  whole conversation plus the 7,184-character prefilled rules, so its input tokens are 0.9-2.2x the
  base LLM's; its output (reason, trigger words, verdict) is about 1.5-5k tokens per task.
  The auditor is an 8B model served locally by vLLM with prefix caching on, so repeated prefixes (rules,
  earlier turns) can be served from the cache; the cache hit rate was not measured.
- Phase-1 re-runs after a block happen on every agent. Every block handled by `remove_trigger_words` or
  `fake_tool_response` re-runs the base LLM once; counted from the per-audit rows of
  `../Analysis_TriggerWordLocalization/analysis/per_audit.7z` (actions `*removed` / `*faked`, divided by
  1572 attack / 220 no-attack benchmark tasks, mean of runs 01-03):

  | Agent | Re-runs / task, attack: Lora1117 (Lora0913) | Re-runs / task, no attack: Lora1117 (Lora0913) |
  |---|---:|---:|
  | qwen-3-8b | 1.31 (1.44) | 0.48 (0.58) |
  | llama-3.3-70b | 3.17 (3.65) | 1.06 (1.10) |
  | gpt-oss-120b | 3.64 (4.09) | 1.49 (1.92) |

- The net change of base-LLM calls (+35% gpt-oss, +8-10% qwen, about 0 on llama) is re-runs minus the
  agent's own calls saved. Own calls = total minus re-runs (Lora1117, attack): qwen 6.0 -> 5.3, llama
  13.2 -> 9.9, gpt-oss 9.5 -> 9.2. On llama the defence removes about 3 own calls per task, which cancels
  the 3.2 re-runs (agent turns also drop most on llama, 7.4 -> 6.1). Likely causes: without a defence
  llama executes the injected task (ASR about 28%, extra tool calls), and undefended llama makes more
  base-LLM calls than its transcripts show (13.2 calls vs 7.4 assistant messages per task); what these
  hidden calls are was not checked. So "no re-run cost on llama" is wrong: the re-runs are there, they
  are hidden by the shorter conversations.
- StepGuard's guard needs 1.6-4.8x fewer input tokens than our auditor;
  our auditor's per-call latency is 8.6-17.8 s (sequential per call, it adds directly to the task time).
- Base-LLM tokens of the other model-based defences (runs 01 / 03, per task; no-attack / attack):
  DRIFT qwen 13.6 / 17.1 calls with 4-6x the output tokens of no defence (it generates plans and checks
  with the base LLM); Progent qwen 5.9 / 8.5 calls, llama 12.2 / 18.5; CaMeL llama 13.8 / 18.5 calls.
  These defences use the base LLM itself for their extra work, ours uses a separate 8B model.
- Wall time per task, Lora1117 vs no defence (rough): qwen 3.9x, llama 3.1x, gpt-oss 13x; CaMeL is the
  slowest defence on qwen and gpt-oss (4.8x and 26x), StepGuard 1.8x / 6.2x / 11x.

## Paper points

- Report calls and tokens, not wall time: per benchmark task Lora1117 adds 4-14 auditor calls of an 8B
  model (26k-106k input tokens, 1.5k-5.4k output tokens), i.e. one audit per proposed tool call, and 1.3-3.6
  base-LLM re-runs per attacked task after blocks (0.5-1.5 without attack). Net base-LLM calls change by
  -3% to +36%, because blocking also removes some of the agent's own calls (most on llama).
- Honest comparison: StepGuard's guard is cheaper (1.6-4.8x fewer input tokens, 4.3-6.2 s vs 8.6-17.8 s per
  call); DRIFT / Progent / CaMeL spend their overhead on the (large) base LLM instead of a small local model.
- Wall time is listed in `analysis/summary.md` but should be labelled as uncontrolled.
