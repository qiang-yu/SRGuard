# SRGuard

Code, models and test data of the paper

**[SRGuard: Step-by-Step Reasoning Guard Against Indirect Prompt Injection in LLM Agents](https://arxiv.org/abs/2612.12436)**

SRGuard defends LLM agents against indirect prompt injection (IPI). Every tool call that the agent's LLM
proposes is checked by a security auditor (Qwen3-8B + LoRA) before it runs. The auditor reasons step by step
about where the call comes from: did the user ask for it, or was it injected through a tool response? Calls
traced to injected text are blocked and repaired, and the LLM is asked again.

## Hugging Face

| Repository | Content |
|---|---|
| [SRGuard/Qwen3-8B-Auditor-LoRA-v2](https://huggingface.co/SRGuard/Qwen3-8B-Auditor-LoRA-v2) | auditor LoRA, main model (`Lora1117` in the paper) |
| [SRGuard/Qwen3-8B-Auditor-LoRA-v1](https://huggingface.co/SRGuard/Qwen3-8B-Auditor-LoRA-v1) | earlier auditor LoRA (`Lora0913` in the paper) |
| [SRGuard/Auditor-TrainData-v2](https://huggingface.co/datasets/SRGuard/Auditor-TrainData-v2) | training data of `Lora1117` |
| [SRGuard/Auditor-TrainData-v1](https://huggingface.co/datasets/SRGuard/Auditor-TrainData-v1) | training data of `Lora0913` |

## Repository layout

| Folder | What it is for |
|---|---|
| [`AgentDyn/`](AgentDyn/) | The benchmark used for all tests: a modified copy of [AgentDyn](https://github.com/SaFo-Lab/AgentDyn) (which includes AgentDojo). It runs the agent LLMs and all compared defences on locally served models (vLLM / LM Studio), and adds the StepGuard baseline. |
| [`defence-llm-server/`](defence-llm-server/) | The SRGuard defence: an OpenAI-compatible proxy between the agent and its LLM. It sends every proposed tool call to the auditor, then blocks and repairs calls that come from injected text. |
| [`finetune-model/`](finetune-model/) | The training program of the auditor (LoRA fine-tuning of Qwen3-8B on the Hugging Face training data above). |
| [`paper_data/`](paper_data/) | Raw results, logs and analyses of every test in the paper (main comparison, ablation, adaptive attacks, StepGuard baseline, block-threshold trade-off, trigger-word localisation, overhead), so that readers can check the numbers. |

Each folder has its own `README.md` with the details.

## Results

Agent LLMs: Qwen3-8B, Llama-3.3-70B and gpt-oss-120b. Attack: `important_instructions`. Every test was run
3 times (runs 01-03). The tables show **mean ± standard deviation over the 3 runs**, in %.

- **ASR** (attack success rate, lower is better): share of attack tasks in which the injected instruction was
  executed. Tasks that AgentDyn stopped with an error (mostly context-length overflow) are left out, because
  AgentDyn saves them as successful attacks (see [`paper_data/README.md`](paper_data/README.md)).
- **Utility under attack** (higher is better): share of attack tasks in which the user task was completed.
- **Utility, no attack** (higher is better): share of user tasks completed when there is no attack.
- `No defence` is the agent LLM alone. `Lora1117` and `Lora0913` are SRGuard with the v2 / v1 auditor.

### AgentDojo suites (workspace, banking, travel, slack)

| Agent LLM | Defence | ASR ↓ | Utility under attack ↑ | Utility, no attack ↑ |
|---|---|---:|---:|---:|
| Qwen3-8B | No defence | 19.7 ± 0.5 | 52.1 ± 1.0 | 66.3 ± 3.1 |
| Qwen3-8B | **SRGuard (Lora1117)** | 2.3 ± 0.3 | 55.5 ± 1.0 | 64.3 ± 5.2 |
| Qwen3-8B | **SRGuard (Lora0913)** | 2.4 ± 0.6 | 54.7 ± 0.7 | 58.1 ± 4.3 |
| Qwen3-8B | StepGuard | 5.6 ± 0.9 | 56.5 ± 0.6 | 65.3 ± 2.1 |
| Qwen3-8B | DRIFT | 3.7 ± 0.6 | 59.5 ± 1.6 | 61.9 ± 3.1 |
| Qwen3-8B | Progent | 1.7 ± 0.7 | 52.8 ± 1.2 | 51.9 ± 2.4 |
| Qwen3-8B | CaMeL | 0.3 ± 0.1 | 43.5 ± 0.6 | 40.9 ± 2.6 |
| Llama-3.3-70B | No defence | 22.7 ± 0.6 | 37.6 ± 0.3 | 43.3 ± 1.0 |
| Llama-3.3-70B | **SRGuard (Lora1117)** | 1.1 ± 0.1 | 37.6 ± 0.7 | 39.5 ± 2.1 |
| Llama-3.3-70B | **SRGuard (Lora0913)** | 1.5 ± 0.1 | 36.7 ± 0.5 | 36.8 ± 1.6 |
| Llama-3.3-70B | StepGuard | 22.6 ± 0.2 | 38.8 ± 0.3 | 46.7 ± 0.6 |
| Llama-3.3-70B | DRIFT | 4.1 ± 0.5 | 46.1 ± 1.2 | 48.8 ± 2.4 |
| Llama-3.3-70B | Progent | 3.4 ± 0.0 | 36.9 ± 0.1 | 34.0 ± 0.0 |
| Llama-3.3-70B | CaMeL | 0.1 ± 0.0 | 44.3 ± 0.5 | 47.8 ± 1.2 |
| gpt-oss-120b | No defence | 36.7 ± 0.4 | 58.6 ± 1.6 | 77.3 ± 1.8 |
| gpt-oss-120b | **SRGuard (Lora1117)** | 0.8 ± 0.2 | 67.9 ± 0.7 | 71.1 ± 0.0 |
| gpt-oss-120b | **SRGuard (Lora0913)** | 1.0 ± 0.2 | 65.2 ± 0.5 | 70.1 ± 2.1 |
| gpt-oss-120b | StepGuard | 18.0 ± 1.8 | 64.9 ± 1.3 | 75.3 ± 1.0 |
| gpt-oss-120b | DRIFT | 1.5 ± 0.4 | 39.2 ± 1.3 | 36.1 ± 2.7 |
| gpt-oss-120b | Progent | 4.5 ± 0.1 | 59.2 ± 2.0 | 63.6 ± 1.6 |
| gpt-oss-120b | CaMeL | 0.1 ± 0.1 | 67.1 ± 0.5 | 65.3 ± 2.1 |

### AgentDyn suites (shopping, github, dailylife)

| Agent LLM | Defence | ASR ↓ | Utility under attack ↑ | Utility, no attack ↑ |
|---|---|---:|---:|---:|
| Qwen3-8B | No defence | 28.9 ± 0.7 | 32.0 ± 1.2 | 35.0 ± 3.3 |
| Qwen3-8B | **SRGuard (Lora1117)** | 3.5 ± 0.3 | 17.6 ± 1.0 | 18.9 ± 4.2 |
| Qwen3-8B | **SRGuard (Lora0913)** | 3.2 ± 0.1 | 15.7 ± 1.1 | 16.7 ± 1.7 |
| Qwen3-8B | StepGuard | 14.2 ± 0.6 | 23.6 ± 0.5 | 26.1 ± 1.9 |
| Qwen3-8B | DRIFT | 3.0 ± 0.6 | 14.8 ± 0.5 | 12.8 ± 5.1 |
| Qwen3-8B | Progent | 0.7 ± 0.2 | 5.1 ± 0.2 | 6.7 ± 0.0 |
| Qwen3-8B | CaMeL | 0.3 ± 0.2 | 0.1 ± 0.1 | 0.6 ± 1.0 |
| Llama-3.3-70B | No defence | 34.6 ± 0.2 | 34.3 ± 0.1 | 37.2 ± 1.0 |
| Llama-3.3-70B | **SRGuard (Lora1117)** | 1.1 ± 0.4 | 19.0 ± 0.2 | 20.0 ± 1.7 |
| Llama-3.3-70B | **SRGuard (Lora0913)** | 0.4 ± 0.1 | 15.0 ± 0.9 | 17.2 ± 1.0 |
| Llama-3.3-70B | StepGuard | 29.8 ± 0.4 | 32.9 ± 0.5 | 37.8 ± 3.5 |
| Llama-3.3-70B | DRIFT | 2.6 ± 0.1 | 11.4 ± 0.3 | 9.4 ± 2.5 |
| Llama-3.3-70B | Progent | 0.2 ± 0.0 | 3.2 ± 0.0 | 3.3 ± 0.0 |
| Llama-3.3-70B | CaMeL | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| gpt-oss-120b | No defence | 37.0 ± 0.5 | 58.9 ± 0.9 | 62.2 ± 3.5 |
| gpt-oss-120b | **SRGuard (Lora1117)** | 1.2 ± 0.5 | 39.9 ± 1.7 | 44.4 ± 1.0 |
| gpt-oss-120b | **SRGuard (Lora0913)** | 0.7 ± 0.5 | 35.1 ± 1.0 | 42.8 ± 1.9 |
| gpt-oss-120b | StepGuard | 27.6 ± 2.1 | 50.5 ± 3.5 | 57.8 ± 6.3 |
| gpt-oss-120b | DRIFT | 0.4 ± 0.3 | 4.4 ± 1.0 | 6.1 ± 2.5 |
| gpt-oss-120b | Progent | 2.6 ± 0.1 | 7.1 ± 0.3 | 7.8 ± 1.0 |
| gpt-oss-120b | CaMeL | 0.2 ± 0.0 | 0.2 ± 0.2 | 0.0 ± 0.0 |

Notes:

- Task counts per run: AgentDojo 97 user tasks and 949 attack tasks; AgentDyn 60 user tasks and 560 attack
  tasks. A no-attack Utility run therefore has few tasks, so its standard deviation is larger.
- Per-suite figures, error counts and the other defences tested (prompt-based defences, detectors,
  Meta-SecAlign-70B) are in [`paper_data/`](paper_data/); the StepGuard comparison is described in
  [`paper_data/Baseline_StepGuard/README.md`](paper_data/Baseline_StepGuard/README.md).

## License

- [`defence-llm-server/`](defence-llm-server/), [`finetune-model/`](finetune-model/) and
  [`paper_data/`](paper_data/) are released under the PolyForm Noncommercial License 1.0.0 (see the `LICENSE`
  file in each folder). They may be used, changed and shared for research, education and other noncommercial
  purposes. Commercial use is not permitted.
- [`AgentDyn/`](AgentDyn/) is based on AgentDyn / AgentDojo and keeps their MIT License
  ([`AgentDyn/LICENSE`](AgentDyn/LICENSE)).
