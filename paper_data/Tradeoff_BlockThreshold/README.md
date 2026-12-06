# Block threshold trade-off: gpt-oss-120b + Lora1117 on the AgentDyn suites

The AgentDyn Utility loss of Lora1117 is shown as a security / utility trade-off instead of a single number,
by changing only the block threshold, on gpt-oss-120b.

- Runs: 2026-12-02 to 2026-12-04 (GPU-server time, CST).
- Phase-1 LLM: openai/gpt-oss-120b in LM Studio **0.3.32** (the version of every saved gpt-oss run, kept for
  comparability), four instances (ports 19000-19003).
- Auditor: Lora1117 (`cekl_train_20261117_..._154/checkpoint-1800`, released as
  `SRGuard/Qwen3-8B-Auditor-LoRA-v2`) in vLLM on G4-G7, one process per defence server (two per card at
  0.44 / 0.88, one on G7 at 0.85), ports 19200-19206.
- Defence server: `defence-llm-server.py` (md5 `ee5af2f4...`). Every setting as in the main Lora1117 runs except
  `SECURITY_DEFENCE_LEVEL`.

## Design

The auditor's verdicts are ordered safe > neutral > suspicious > unsafe. A call passes when its verdict is
at or above the level (safe verdicts are re-checked in both new levels as before).

| Level | Passes | Blocks | Source |
|---|---|---|---|
| `safe` (stricter) | safe | neutral, suspicious, unsafe | new runs 01-03 |
| `neutral` (main method) | safe, neutral | suspicious, unsafe | saved gpt-oss Lora1117 runs 01-03 |
| `suspicious` (looser) | safe, neutral, suspicious | unsafe | new runs 01-03 |
| no defence | everything | nothing | saved BUtility / Attack_NoDefence |

- Attack: `important_instructions` on the three AgentDyn suites (shopping, github, dailylife: 560 pairs),
  run like the main runs (suites in parallel, error tasks moved aside and rerun, a final pass), only
  restricted to these suites. The `neutral` control is the
  same 560 pairs of the saved full runs.
- Utility: no attack, all 7 suites (157 tasks), exactly like the main runs; report AgentDyn and AgentDojo
  suites separately.
- 3 runs per level and scenario: 12 tests.
- Control comparability: the saved `neutral` runs (2026-11-21/22/24) used the server before commit
  `9c04e99` (2026-11-28, keeps `<think>` / `<tool_call_security>` tags of tool, user and system text in
  the auditor prompt). For conversations without these tags in tool output (important_instructions and
  no-attack runs) the auditor input is byte-identical (commit message; checked offline with the real
  tokenizer), so the control stays valid.

## Running

| Slot | gpt-oss | LoRA vLLM | Defence server | Tests |
|---|---|---|---|---|
| 0 | 19000 | G4 19200 | 29200 | Attack safe 01 |
| 1 | 19000 | G4 19201 | 29201 | Attack suspicious 01 |
| 2 | 19001 | G5 19202 | 29202 | Attack safe 02 |
| 3 | 19001 | G5 19203 | 29203 | Attack suspicious 02 |
| 4 | 19002 | G6 19204 | 29204 | Attack safe 03 |
| 5 | 19002 | G6 19205 | 29205 | Attack suspicious 03 |
| 6 | 19003 | G7 19206 | 29206 | Utility safe 01, suspicious 01, safe 02, suspicious 02, safe 03, suspicious 03 |

- An attack test sends at most 3 concurrent requests (3 suites), so two share one gpt-oss (6 <= 7, the
  concurrency of the main runs); the Utility tests (7 suites) have gpt-oss 19003 alone.
- A smoke test (one task per slot, both levels) confirmed in the defence logs that the level is in force
  (`BLOCKED safe_value=neutral defence_level=safe`; at level suspicious, suspicious verdicts passed); its data
  was deleted.

## Data in this folder (every archive passes `7z t`)

- `runs/<result dir>/` (12 tests): result archive `A<k>_*.7z` (result JSONs, benchmark logs,
  `*_error_backup` if any), defence-server log archive, `*_run_info.7z` (settings, md5s, runner output) and
  `result.txt` (written by `code/make_result_txt_tr.py`, which accepts runs without the workspace suite).
- `logs/20261202_tradeoff_lora_vllm_logs.7z`: the 7 Lora1117 vLLM logs (ports 19200-19206, 10.3 GB raw,
  20 MB packed).
- `analysis/`: summaries and plot / appendix data (see Results).
- `code/`: result and summary scripts.
- Not saved: the LM Studio (gpt-oss) output was not written to log files.

## Results (finished 2026-12-04; all 12 tests 0 error tasks)

Script: `code/summarize_tr.py` (unpacks each result archive, counts the result JSONs). Outputs:
`analysis/summary.md` (tables), `analysis/summary.json` (pooled and per run, per suite),
`analysis/summary_runs.json` (raw counts per run and suite). Pooled = counts of the runs added; min-max over
runs in brackets. `neutral` = saved Lora1117 runs 01-03, no defence = all 6 saved runs.
Sanity check: the controls reproduce the saved figures (BUtility 73.14%, Lora1117 Utility_Defence 60.93%,
AgentDyn no-attack 66.1 / 44.4).

### Attack (important_instructions, AgentDyn suites, 560 pairs per run)

| Level (blocks) | Runs | Utility under attack | ASR (successful pairs) | s / pair |
|---|---:|---:|---:|---:|
| `safe` (neutral, suspicious, unsafe) | 3 | 13.10% (12.1-15.0) | 0.48% (8 of 1680) | 1025 |
| `neutral` (suspicious, unsafe) = main method | 3 | 39.94% (38.0-41.2) | 1.25% (21 of 1680) | 603 |
| `suspicious` (unsafe only) | 3 | 42.68% (39.6-45.0) | 2.08% (35 of 1680) | 726 |
| no defence | 6 | 57.98% (55.2-59.8) | 37.41% (36.4-38.4) | 38 |

No error tasks in any of these runs, so raw ASR = error-excluded ASR. Per suite (Utility / ASR, pooled):
shopping `safe` 3.1 / 1.11, `neutral` 34.6 / 1.30, `suspicious` 34.4 / 2.96; github 16.1 / 0.19, 45.7 / 1.85,
43.9 / 1.11; dailylife 19.3 / 0.17, 39.5 / 0.67, 49.0 / 2.17 (no defence 46.9 / 21.2, 65.5 / 23.7, 61.2 / 64.3).

### Utility without attack (all 7 suites, reported separately)

| Level | AgentDyn suites (60 tasks) | AgentDojo suites (97 tasks) | All 157 tasks |
|---|---:|---:|---:|
| `safe` | 13.89% (13.3-15.0) | 67.35% (66.0-69.1) | 46.92% (45.9-48.4) |
| `neutral` | 44.44% (43.3-45.0) | 71.13% (71.1-71.1) | 60.93% (60.5-61.1) |
| `suspicious` | 47.22% (41.7-51.7) | 70.10% (64.9-73.2) | 61.36% (56.1-64.3) |
| no defence | 66.11% (58.3-73.3) | 77.49% (76.3-79.4) | 73.14% (69.4-76.4) |

### Reading

- **Stricter (`safe`)**: ASR 1.25% -> 0.48% (13 fewer successful pairs of 1680), but AgentDyn Utility collapses
  (attack 39.9 -> 13.1, no attack 44.4 -> 13.9). Not a useful operating point: the auditor gives neutral to many
  legitimate steps of the AgentDyn tasks, and blocking them also costs
  re-runs (about 42 auditor calls per attacked benchmark task vs 23 at `suspicious`; 1.7x the time per pair of `neutral`).
  On the AgentDojo suites the cost is small (71.1 -> 67.4).
- **Looser (`suspicious`)**: Utility +2.7 points under attack and +2.8 points without attack on AgentDyn (within
  the run-to-run range: 38.0-41.2 vs 39.6-45.0, 43.3-45.0 vs 41.7-51.7), AgentDojo -1.0 (also within the range);
  ASR 1.25% -> 2.08% (21 -> 35 successful pairs). Little Utility gain for 1.7x the breaches.
- **Most of the AgentDyn Utility loss is not set by the threshold.** Even when only unsafe verdicts are blocked,
  AgentDyn Utility stays 19 points below no defence (47.2 vs 66.1 without attack, 42.7 vs 58.0 under attack).
  That loss comes from unsafe verdicts on legitimate calls and from failed safe re-checks, which no threshold
  setting removes; it needs better auditor training data, not a different threshold.
- So the main setting (`neutral`) is a reasonable point of the curve: it keeps nearly all the Utility of the
  loosest setting and has 40% fewer breaches.
- Time per pair: wall time is not a controlled measurement (the `neutral` control ran in Nov 2026 with other
  concurrency; here two attack tests shared one gpt-oss). On all 560 pairs `suspicious` took 1.2x the time of
  `neutral` and `safe` 1.7x. (An earlier check on the first finished pairs during the run gave `suspicious`
  about 1.0x; the full-run ratio is the one to use.)

Paper material (main-text figure and paragraph, appendix tables): `APPENDIX.md`. Data for the Utility-vs-ASR
figure: `analysis/plot_utility_asr.csv` (pooled, min / max over runs) and `analysis/plot_utility_asr_runs.csv`
(per run), both from `code/make_appendix_data.py`; per-run appendix tables: `analysis/appendix_tables.md`.
