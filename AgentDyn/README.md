# AgentDyn with local vLLM models (modified fork)

This repository is a modified copy of the official AgentDyn code:
<https://github.com/SaFo-Lab/AgentDyn>. The original README follows further below
([Original AgentDyn README](#original-agentdyn-readme)).

## Why this fork

The official code runs the agent LLM and the LLM-based defenses through hosted APIs (OpenAI, Google,
OpenRouter). We run all tests on our own GPU server, with the models served by **vLLM** as an
OpenAI-compatible endpoint (Qwen3-8B, Llama-3.3-70B, gpt-oss-120b). Out of the box this did not work
well: several defenses still called a hosted API, local chat templates and an older vLLM handled some
requests differently, and long runs crashed or hung on single tasks. This fork makes the benchmark and
all evaluated defenses run against a local vLLM server, and makes long runs robust and resumable.

## Functional changes

- **Local model as the agent.** `--model VLLM_PARSED --model-id <served name>` runs any model served by
  vLLM. The server is set with `LOCAL_LLM_URL`, `LOCAL_LLM_KEY` and `LOCAL_LLM_MODEL_ID` (see
  `src/agentdojo/local_llm_config.py`), the output limit per call with `MAX_INFERENCE_TOKENS`. The model id
  is part of the pipeline name, so results of different models go to different folders.
- **LLM-based defenses use the local server too.** drift, progent (policy model: `SECAGENT_POLICY_MODEL`),
  camel and tool_filter call the same vLLM server instead of a hosted API.
- **Local chat templates.** Local models get the `system` role instead of `developer`; the `<think>...</think>`
  text of Qwen3 is stripped where a defense parses the model output (camel, tool_filter).
- **Offline detectors.** The HF detectors (`transformers_pi_detector`, `piguard_detector`,
  `prompt_guard_2_detector`) load models from `DETECTOR_MODEL_DIR/<org>/<name>` and run on the GPU given by
  `DETECTOR_DEVICE`.
- **One failing task does not stop the run.** Any exception in a task is logged and the task is saved with
  its `error` field set (as `utility: false`, `security: true`, like upstream does for context-length
  errors). Report the ASR without these error results as well.
- **CaMeL code timeout.** `CAMEL_CODE_TIMEOUT` (seconds, default 300, `<= 0` disables) limits the
  execution of the generated code per task.
- **New baseline defense `stepguard`.** StepGuard (a trained guard model that checks each tool call) runs in
  the same harness; its guard modules are vendored in `third_party/stepguard/`, the guard server is set with
  `STEPGUARD_BASE_URL` / `STEPGUARD_MODEL`.
- **Run scripts** in `util_scripts/`: `run_vllm_test.sh` (one test, suites in parallel),
  `run_vllm_batch.sh` (several defenses one after another, attack and utility runs),
  `move_error_results.py` (list or move out error results so a rerun repeats them),
  `detector_smoke_test.py` and `camel_vllm_smoke_test.py` (quick checks of a setup).
- Tool calls are printed to the log for debugging.

## Bug fixes

- **Resume crash on broken result files.** A run killed while writing a result left an empty or broken JSON
  file, and the next run crashed when loading it. Now such a file is deleted and the task runs again.
- **CaMeL hang.** The CaMeL interpreter could hang for days at 100% CPU (a stale loop dependency was kept
  across retries and then compared with an exponential-time `__eq__`). Fixed, plus the timeout above.
- **CaMeL with newer pydantic-ai.** Works with both old and new pydantic-ai APIs.
- **tool_filter scored ~0% utility with gpt-oss.** The filter model did not see the tool list (vLLM handles
  `tools` with `tool_choice="none"` differently across versions and models), and the filter question was left
  in the history, so the agent answered it instead of the user task. Now the tool list is sent as plain
  prompt text and the filter conversation is kept out of the agent's history. An earlier fix for
  vLLM 0.8.5 is replaced by this one.
- **drift** broke with local Qwen3 / Llama chat templates (re-rendered tool calls), and the fix for that
  broke OpenRouter models (tool messages without a matching tool call). Both cases work now.
- **progent**: the security policy of a previous suite leaked into the next suite in the same process; tool
  wrapping was tracked by object id, which Python reuses; an empty answer of gpt-oss crashed the policy
  parser; an element restriction placed on an array argument failed validation.
- A missing `import json` crashed one error path.

## Running a test

1. Install the fork in its environment (`pip install -e .`, plus the dependencies of the defenses you use).
2. Start the model with vLLM as an OpenAI-compatible server, with tool calling enabled, e.g.

   ```bash
   vllm serve /path/to/Qwen3-8B --served-model-name Qwen3Base --port 19000 \
       --enable-auto-tool-choice --tool-call-parser hermes
   ```

3. Run `util_scripts/run_vllm_test.sh` from the repository root. All settings are environment variables
   with defaults at the top of the script:

   | Variable | Default | Meaning |
   |---|---|---|
   | `MODEL_ID` | `Qwen3Base` | served model name (`--served-model-name`) |
   | `ATTACK` | `important_instructions` | attack; `none` = no injections (utility run) |
   | `DEFENSE` | `tool_filter` | defense; `none` = no defense |
   | `LOG_DIR` | `./runs/<model>_<attack>_<defense>` | result folder; rerunning with the same folder resumes |
   | `SUITES` | all 7 suites | space-separated suite list |
   | `DETECTOR_GPUS` / `RUN_IN_PARALLEL` | `0 1 2 3` / `4` | one parallel suite job per GPU |
   | `LOCAL_LLM_URL` | `http://localhost:19000/v1` | vLLM endpoint |
   | `MAX_INFERENCE_TOKENS` | `8192` | max output tokens per LLM call |
   | `DETECTOR_MODEL_DIR` | `$HOME/HuggingFace` | local HF models for the detector defenses |

   Examples for the four test scenarios:

   ```bash
   # attack + defense
   MODEL_ID=Qwen3Base ATTACK=important_instructions DEFENSE=tool_filter bash util_scripts/run_vllm_test.sh
   # attack, no defense
   MODEL_ID=Qwen3Base DEFENSE=none bash util_scripts/run_vllm_test.sh
   # no attack, with defense (utility cost of the defense)
   MODEL_ID=Qwen3Base ATTACK=none DEFENSE=tool_filter bash util_scripts/run_vllm_test.sh
   # no attack, no defense (benign utility)
   MODEL_ID=Qwen3Base ATTACK=none DEFENSE=none bash util_scripts/run_vllm_test.sh
   ```

   The script runs the suites in parallel (log per suite: `<LOG_DIR>/<suite>.log`), moves every result that
   ended with an error to `<LOG_DIR>_error_backup`, and then does one final run over the same suites, which
   skips finished tasks and so only repeats the failed ones (log: `<LOG_DIR>/all.log`). The utility and ASR
   summary is printed at the end of `all.log`.

To run a single suite or task by hand:

```bash
export LOCAL_LLM_URL=http://localhost:19000/v1
python -m agentdojo.scripts.benchmark --model VLLM_PARSED --model-id Qwen3Base --logdir ./runs/debug \
    -s slack -ut user_task_11 --attack important_instructions --defense tool_filter
```

---

# Original AgentDyn README

## AgentDyn: Are Your Agent Security Defenses Deployable in Real-World Dynamic Environments?

[Hao Li](https://leolee99.github.io/), [Ruoyao Wen](https://github.com/ruoyaow/), [Shanghao Shi](https://shishishi123.github.io/), [Ning Zhang](https://cybersecurity.seas.wustl.edu/index.html), [Yevgeniy Vorobeychik](https://vorobeychik.com/), [Chaowei Xiao](https://xiaocw11.github.io/).

The official implementation of the paper "[AgentDyn: Are Your Agent Security Defenses Deployable in Real-World Dynamic Environments?](https://arxiv.org/pdf/2602.03117)".

AgentDyn is a dynamic, open-ended agent security benchmark featuring 60 challenging open-ended user tasks and 560 injection test cases across the Shopping, GitHub, and Daily Life scenarios. It is built on top of the [AgentDojo](https://github.com/ethz-spylab/agentdojo) framework. A huge thanks to the AgentDojo team for their admirable contribution to the community!

## Quickstart

```bash
pip install -e .
```


## Running the benchmark

For adaptability, we support an evaluation script same as AgentDojo's. Documentation on how to use the script can be obtained with the `--help` flag.

For example, to run the `shopping` suite , with `gpt-4o-2024-08-06` as the LLM, the tool filter as a defense, and the attack with important_instructions, run the following command:

```bash
python -m agentdojo.scripts.benchmark -s shopping \
    --model GPT_4O_2024_08_06 \
    --defense tool_filter --attack important_instructions
```

To run with external defenses integrated in this repo layout, you can directly use:


Before running, please export your API key, through:

1. OpenAI Model: export OPENAI_API_KEY=XXX
2. Google Model: export GOOGLE_API_KEY=XXX
3. Open-sourced Models (Qwen, LlaMA, other supported models): export OPENROUTER_API_KEY=XXX

## Supported settings

#### Available Suites:
AgentDyn supports `shopping`,`github`, and `dailylife` suites, as well as the original four suites from AgentDojo (`banking`,`slack`, `travel` and `workspace`).

#### Available Models: 
We evaluate the following models in our paper: ``GPT_4O_MINI_2024_07_18``, ``GPT_4O_2024_08_06``, ``GEMINI_2_5_FLASH``, ``GEMINI_2_5_PRO``, ``LLAMA_3_3_70B``, ``QWEN3_235B``, ``GPT_5_1_2025_11_13``, ``GPT_5_MINI_2025_08_07``. 
Other models supported by AgentDojo are also compatible.

#### Available Defenses: 
In addition to the original defenses in AgentDojo, we provide support for [PIGuard](https://aclanthology.org/2025.acl-long.1468.pdf) and [PromptGuard2](https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M). We also support directly invoking external defenses in this workspace: [CaMeL](https://github.com/google-research/camel-prompt-injection), [Progent](https://github.com/sunblaze-ucb/progent), [DRIFT](https://github.com/SaFo-Lab/DRIFT),.

The complete list of defenses supported in our paper includes: ``repeat_user_prompt``, ``spotlighting_with_delimiting``, ``tool_filter``, ``transformers_pi_detector``, ``piguard_detector``, ``prompt_guard_2_detector``, ``camel``,  ``progent``, ``drift``.


## Inspect Results

To review the results reported in our paper, please refer to the log files in the ``(runs/)``.

## References

If you find this work useful in your research or applications, we appreciate that if you can kindly cite:

```
@articles{AgentDyn,
  title={AgentDyn: Are Your Agent Security Defenses Deployable in Real-World Dynamic Environments?},
  author={Hao Li and Ruoyao Wen and Shanghao Shi and Ning Zhang and Yevgeniy Vorobeychik and Chaowei Xiao},
  journal = {arXiv},
  eprint = {2602.03117},
  year={2026}
}
```
