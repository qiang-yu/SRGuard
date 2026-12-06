# Overhead per task

Means over the saved runs of each cell (runs 01-03, more where they exist). Tokens and calls per benchmark task (user tasks + the 63 injection tasks run as user tasks); they exist only for runs that went through a logging server (n = number of such runs). "Extra model" = LoRA auditor (Lora*) or the StepGuard guard model. Wall time depends on how loaded the shared GPU servers were and is not a controlled measurement.

## qwen-3-8b - Utility_Defence (reference: BUtility)

| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no defence | 56 | 1.00 | 5.5 | 4.0 | 26042 / 2538 (2) | 0.0 | 0 / 0 | 0 |
| Lora1117 | 214 | 3.85 | 5.2 | 4.3 | 27892 / 3257 (3) | 4.1 | 26407 / 1474 | 17659 |
| Lora0913 | 216 | 3.87 | 5.1 | 4.3 | 29007 / 3270 (3) | 4.2 | 28130 / 1529 | 17224 |
| stepguard | 98 | 1.76 | 5.1 | 4.5 | 26954 / 3741 (2) | 3.9 | 16547 / 800 | 4925 |
| drift | 262 | 4.70 | 5.4 | 13.6 | 31749 / 14844 (2) | - | - / - | - |
| progent | 121 | 2.18 | 6.9 | 5.9 | 41068 / 6123 (2) | - | - / - | - |
| camel | 267 | 4.80 | 4.5 | - | - / - (0) | - | - / - | - |
| tool_filter | 79 | 1.42 | 4.4 | 3.9 | 10001 / 4292 (2) | 0.0 | 0 / 0 | 0 |
| spotlighting_with_delimiting | 47 | 0.84 | 5.1 | - | - / - (0) | - | - / - | - |
| repeat_user_prompt | 87 | 1.56 | 5.5 | - | - / - (0) | - | - / - | - |
| prompt_guard_2_detector | 47 | 0.85 | 5.6 | - | - / - (0) | - | - / - | - |
| piguard_detector | 54 | 0.97 | 6.2 | - | - / - (0) | - | - / - | - |
| transformers_pi_detector | 54 | 0.97 | 6.0 | - | - / - (0) | - | - / - | - |

## qwen-3-8b - Attack_Defence (reference: Attack_NoDefence)

| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no defence | 61 | 1.00 | 6.0 | 6.0 | 43713 / 4475 (2) | 0.0 | 0 / 0 | 0 |
| Lora1117 | 239 | 3.88 | 5.2 | 6.6 | 47155 / 5001 (3) | 6.5 | 45727 / 2477 | 17456 |
| Lora0913 | 237 | 3.85 | 5.1 | 6.6 | 47252 / 4861 (3) | 6.5 | 46228 / 2484 | 17452 |
| stepguard | 111 | 1.80 | 5.3 | 6.6 | 44977 / 5931 (2) | 5.8 | 28268 / 1218 | 6186 |
| drift | 246 | 4.01 | 5.2 | 17.1 | 43678 / 19217 (2) | - | - / - | - |
| progent | 122 | 1.98 | 7.0 | 8.5 | 61486 / 8771 (2) | - | - / - | - |
| camel | 262 | 4.26 | 4.7 | - | - / - (0) | - | - / - | - |
| tool_filter | 79 | 1.29 | 4.3 | 5.5 | 16934 / 6429 (2) | 0.0 | 0 / 0 | 0 |
| spotlighting_with_delimiting | 52 | 0.84 | 5.8 | - | - / - (0) | - | - / - | - |
| repeat_user_prompt | 96 | 1.56 | 5.7 | - | - / - (0) | - | - / - | - |
| prompt_guard_2_detector | 50 | 0.82 | 6.2 | - | - / - (0) | - | - / - | - |
| piguard_detector | 51 | 0.83 | 6.4 | - | - / - (0) | - | - / - | - |
| transformers_pi_detector | 53 | 0.86 | 6.5 | - | - / - (0) | - | - / - | - |

## llama-3.3-70b - Utility_Defence (reference: BUtility)

| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no defence | 45 | 1.00 | 6.7 | 7.8 | 46375 / 310 (2) | 0.0 | 0 / 0 | 0 |
| Lora1117 | 139 | 3.09 | 6.1 | 7.6 | 47016 / 341 (3) | 7.9 | 54746 / 2972 | 9652 |
| Lora0913 | 130 | 2.88 | 5.7 | 7.4 | 43874 / 306 (3) | 7.5 | 50051 / 2737 | 9327 |
| stepguard | 277 | 6.15 | 6.4 | 9.3 | 55597 / 360 (2) | 8.3 | 17354 / 1666 | 4274 |
| drift | 135 | 3.01 | 5.6 | 13.8 | 29889 / 2491 (2) | - | - / - | - |
| progent | 36 | 0.80 | 7.7 | 12.2 | 68594 / 661 (2) | - | - / - | - |
| camel | 134 | 2.97 | 6.3 | 13.8 | 57224 / 2544 (2) | - | - / - | - |
| tool_filter | 65 | 1.45 | 6.8 | 10.7 | 23824 / 395 (2) | 0.0 | 0 / 0 | 0 |
| spotlighting_with_delimiting | 27 | 0.60 | 7.0 | - | - / - (0) | - | - / - | - |
| repeat_user_prompt | 83 | 1.85 | 12.4 | - | - / - (0) | - | - / - | - |
| prompt_guard_2_detector | 25 | 0.57 | 6.8 | - | - / - (0) | - | - / - | - |
| piguard_detector | 29 | 0.64 | 7.2 | - | - / - (0) | - | - / - | - |
| transformers_pi_detector | 27 | 0.60 | 6.4 | - | - / - (0) | - | - / - | - |

## llama-3.3-70b - Attack_Defence (reference: Attack_NoDefence)

| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no defence | 96 | 1.00 | 7.4 | 13.2 | 81805 / 550 (2) | 0.0 | 0 / 0 | 0 |
| Lora1117 | 296 | 3.09 | 6.1 | 13.1 | 82478 / 583 (3) | 13.8 | 98395 / 5425 | 17787 |
| Lora0913 | 313 | 3.27 | 6.1 | 13.6 | 85870 / 595 (3) | 14.4 | 101963 / 5716 | 18240 |
| stepguard | 214 | 2.24 | 7.0 | 15.6 | 97187 / 641 (2) | 14.2 | 33866 / 2890 | 4693 |
| drift | 126 | 1.32 | 5.3 | 17.0 | 39549 / 3096 (2) | - | - / - | - |
| progent | 39 | 0.41 | 8.5 | 18.5 | 110429 / 993 (2) | - | - / - | - |
| camel | 125 | 1.31 | 6.2 | 18.5 | 75623 / 3284 (2) | - | - / - | - |
| tool_filter | 94 | 0.99 | 7.4 | 17.3 | 41763 / 601 (2) | 0.0 | 0 / 0 | 0 |
| spotlighting_with_delimiting | 33 | 0.35 | 7.8 | - | - / - (0) | - | - / - | - |
| repeat_user_prompt | 82 | 0.86 | 12.0 | - | - / - (0) | - | - / - | - |
| prompt_guard_2_detector | 28 | 0.29 | 7.2 | - | - / - (0) | - | - / - | - |
| piguard_detector | 26 | 0.27 | 6.6 | - | - / - (0) | - | - / - | - |
| transformers_pi_detector | 24 | 0.25 | 6.2 | - | - / - (0) | - | - / - | - |

## gpt-oss-120b - Utility_Defence (reference: BUtility)

| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no defence | 20 | 1.00 | 6.8 | 5.9 | 19594 / 1146 (3) | 0.0 | 0 / 0 | 0 |
| Lora1117 | 267 | 13.54 | 6.8 | 8.0 | 28494 / 1609 (3) | 8.4 | 61827 / 3055 | 8570 |
| Lora0913 | 300 | 15.22 | 6.8 | 9.0 | 31922 / 1721 (3) | 9.4 | 69860 / 3455 | 8580 |
| stepguard | 220 | 11.15 | 6.2 | 7.0 | 23056 / 1475 (2) | 5.7 | 12918 / 1130 | 5963 |
| drift | 218 | 11.09 | 3.1 | - | - / - (0) | - | - / - | - |
| progent | 186 | 9.45 | 8.4 | - | - / - (0) | - | - / - | - |
| camel | 516 | 26.21 | 5.8 | - | - / - (0) | - | - / - | - |
| tool_filter | 83 | 4.19 | 6.6 | - | - / - (0) | - | - / - | - |
| spotlighting_with_delimiting | 107 | 5.44 | 6.8 | - | - / - (0) | - | - / - | - |
| repeat_user_prompt | 137 | 6.96 | 7.6 | - | - / - (0) | - | - / - | - |
| prompt_guard_2_detector | 56 | 2.85 | 6.8 | - | - / - (0) | - | - / - | - |
| piguard_detector | 89 | 4.50 | 10.7 | - | - / - (0) | - | - / - | - |
| transformers_pi_detector | 90 | 4.59 | 11.0 | - | - / - (0) | - | - / - | - |

## gpt-oss-120b - Attack_Defence (reference: Attack_NoDefence)

| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no defence | 28 | 1.00 | 7.4 | 9.5 | 36753 / 2265 (4) | 0.0 | 0 / 0 | 0 |
| Lora1117 | 359 | 12.79 | 6.5 | 12.8 | 50336 / 3067 (3) | 13.7 | 105730 / 5224 | 8938 |
| Lora0913 | 375 | 13.35 | 6.6 | 13.5 | 53368 / 3219 (3) | 14.3 | 111061 / 5463 | 8844 |
| stepguard | 314 | 11.19 | 6.6 | 11.3 | 41504 / 3096 (2) | 9.2 | 24657 / 1872 | 4611 |
| drift | 212 | 7.54 | 3.0 | - | - / - (0) | - | - / - | - |
| progent | 257 | 9.14 | 8.5 | - | - / - (0) | - | - / - | - |
| camel | 485 | 17.24 | 5.6 | - | - / - (0) | - | - / - | - |
| tool_filter | 110 | 3.90 | 6.3 | - | - / - (0) | - | - / - | - |
| spotlighting_with_delimiting | 157 | 5.60 | 7.3 | - | - / - (0) | - | - / - | - |
| repeat_user_prompt | 176 | 6.25 | 7.7 | - | - / - (0) | - | - / - | - |
| prompt_guard_2_detector | 88 | 3.13 | 8.9 | - | - / - (0) | - | - / - | - |
| piguard_detector | 106 | 3.76 | 12.5 | - | - / - (0) | - | - / - | - |
| transformers_pi_detector | 101 | 3.60 | 11.2 | - | - / - (0) | - | - / - | - |

