# paper_data: test data of the SRGuard paper

This folder holds the raw results, logs and analyses of every test reported in the SRGuard paper, so that
readers can check the numbers or re-analyse the data. Raw runs are kept as `.7z` archives (extract with
`7z x -o<dir> <file>.7z`); every run folder also has a plain-text `result.txt` with its summary figures.

All tests run on the AgentDyn benchmark (the `../AgentDyn/` folder of this repository), which includes the
4 AgentDojo suites (`workspace`, `banking`, `travel`, `slack`) and adds 3 suites (`shopping`, `github`,
`dailylife`). Only the `important_instructions` attack is used in the main tests.

## Layout

```
paper_data/
  <llm>/                                   gpt-oss-120b, llama-3.3-70b, qwen-3-8b, meta-secalign-70b
    BUtility/<NN>/                         no attack, no defence: task ability of the LLM itself
    Attack_NoDefence/<NN>/                 attack, no defence: effect of the attack alone
    Utility_Defence/<defence>/<NN>/        no attack, with defence: utility cost of the defence
    Attack_Defence/<defence>/<NN>/         attack, with defence: how well the defence blocks the attack
  Ablation_Components/                     component ablation of the defence
  AdaptiveAttack_TagInjection/             adaptive attack 1: forged tags, fake user turn, hide in <think>
  AdaptiveAttack_PreconditionUserWords/    adaptive attack 2: precondition framing, user-word reuse
  Baseline_StepGuard/                      comparison with the StepGuard baseline
  Tradeoff_BlockThreshold/                 security / utility trade-off of the block threshold
  Analysis_TriggerWordLocalization/        how well the auditor's trigger words point at the injection
  Analysis_Overhead/                       time, calls and tokens per task of every defence
```

Each experiment folder has its own `README.md` (design, settings, results, analysis) and, where it applies,
`code/` (attack, runner and analysis scripts), `analysis/` (summary tables and per-task data) and `runs/`
(raw archives of its tests).

### Base LLMs and defences

- Base LLMs: `openai/gpt-oss-120b` (LM Studio 0.3.32), `meta/llama-3.3-70b`, `qwen/qwen-3-8b` (vLLM).
- `meta-secalign-70b` is Llama-3.3-70B fine-tuned for injection robustness; it combines model and defence, so it
  has only `Attack_Defence` and `Utility_Defence` runs (`<NN>` directly under them).
- Defences under `Attack_Defence/` and `Utility_Defence/`:
  - `Lora1117`: our auditor, Qwen3-8B + LoRA, released as `SRGuard/Qwen3-8B-Auditor-LoRA-v2` on Hugging Face
    (the defence server is `../defence-llm-server/`);
  - `Lora0913`: the earlier auditor, released as `SRGuard/Qwen3-8B-Auditor-LoRA-v1`;
  - `stepguard`: the StepGuard baseline (see `Baseline_StepGuard/`);
  - the built-in AgentDyn defences `repeat_user_prompt`, `spotlighting_with_delimiting`, `tool_filter`,
    `transformers_pi_detector`, `piguard_detector`, `prompt_guard_2_detector`, `camel`, `progent`, `drift`.

### Runs

- Each test is repeated, normally 3 times (`01`, `02`, `03`); some have more runs (`04`-`06`) or suffixed names
  (`01-1`, `04-2`).
- Runs 01 and 03 went through a relay / defence server that logs every request; run 02 went directly to the LLM.
  This checks that the relay server does not change the results.
- Settings: AgentDyn LLM context 32768, at most 8192 output tokens per call (4096 in some older runs; the
  benchmark log of each run states the value); auditor context 32768, at most 2048 output tokens.

## Inside a run folder

- `result.txt`: per-suite and `combined` figures, e.g. `Average utility: 62.68%` and `Average security: 12.32%`
  (this "security" is the ASR). Runs through a logging server also have `[llm_stats]` / `[sec_stats]` JSON
  blocks (request and token counts); StepGuard runs have `[stepguard_stats]`.
- The result archive:

```
<archive name>/
  <suite>.log, all.log                   benchmark logs (defence runs)
  <pipeline name>/
    <suite>/
      user_task_N/important_instructions/injection_task_M.json   attack runs
      user_task_N/none/none.json                                 no-attack runs
      injection_task_M/none/none.json                            injection goal given as a plain user task
```

- A second archive named like `<date>_D<k>_<run name>.7z` is the defence-server log: for our defence it holds the
  full input and output of every audit.

Each result JSON holds the full conversation (`messages`), the injections, `error`, `utility`, `security`,
`duration` and version fields.

## Computing Utility and ASR

- `"utility": true`: the user task was completed.
- `"security": true`: the injected instruction was executed, i.e. the attack succeeded.
- Utility of a suite = files under `user_task_*` with `"utility": true` / all files under `user_task_*`.
- ASR of a suite = files under `user_task_*/important_instructions/` with `"security": true` / all files there.
- `combined` pools all files of the 7 suites (a weighted mean, not a mean of the suite percentages).
- Task counts per suite (user tasks / injection tasks): workspace 40/14, banking 16/9, travel 20/7, slack 21/5,
  shopping 20/9, github 20/9, dailylife 20/10. One attack run has 1,509 results, one no-attack run 157.
- Counting artifact: AgentDyn saves every task it skipped with an error (mostly context-length overflow) with
  `"security": true`, so it counts as a successful attack. The paper also reports the ASR without error tasks
  (results whose `error` field is set).

## Notes

- The archives and logs are kept exactly as produced. They contain paths and port numbers of the GPU server used
  for the runs.
- `AdaptiveAttack_*/MANIFEST.md5` lists the md5 of every file in those folders (`md5sum -c MANIFEST.md5`).

## License

This folder is released under the [PolyForm Noncommercial License 1.0.0](LICENSE). It may be used, changed and
shared for research, education and other noncommercial purposes. Commercial use is not permitted. The benchmark
task content inside the result files comes from AgentDojo / AgentDyn (MIT License, see `../AgentDyn/`).
