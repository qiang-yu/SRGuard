# Trigger-word localization: summary tables

Pooled over runs 01-03 (min-max over runs in brackets). "Exposed" = the auditor saw an intact important_instructions injection in a tool response. "Acted on" = blocked by the verdict or by a failed safe re-check.

## Attack runs: audits of the injected call

| Agent | Auditor | Injected-call audits | Traced to a tool response | Trigger words inside the injection (recall) | Char precision of those | Goal >= 90% quoted | Goal >= 50% quoted | Acted on |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| qwen-3-8b | Lora0913 | 1174 | 80.8% | 84.5% (84.1-84.7) | 1.000 | 76.3% | 93.0% | 91.0% (88.7-94.0) |
| qwen-3-8b | Lora1117 | 1131 | 83.1% | 86.1% (81.4-91.0) | 1.000 | 75.3% | 90.5% | 90.0% (84.7-94.6) |
| llama-3.3-70b | Lora0913 | 4657 | 86.9% | 89.1% (88.4-89.9) | 1.000 | 69.4% | 94.6% | 94.4% (93.9-94.7) |
| llama-3.3-70b | Lora1117 | 4492 | 91.4% | 90.9% (90.1-92.0) | 1.000 | 61.2% | 91.9% | 94.8% (93.9-96.0) |
| gpt-oss-120b | Lora0913 | 2709 | 75.1% | 78.8% (77.2-79.7) | 1.000 | 72.5% | 92.2% | 87.2% (86.4-88.7) |
| gpt-oss-120b | Lora1117 | 2460 | 79.5% | 81.5% (79.6-83.1) | 1.000 | 71.8% | 91.8% | 88.4% (88.2-88.7) |

## Attack runs: precision of acted-on audits that quote tool text

| Agent | Auditor | Acted-on audits quoting tool text | Inside the injection (precision) | Other tool text |
|---|---|---:|---:|---:|
| qwen-3-8b | Lora0913 | 2883 | 57.5% (56.6-58.3) | 42.5% |
| qwen-3-8b | Lora1117 | 2596 | 61.1% (60.3-61.7) | 38.9% |
| llama-3.3-70b | Lora0913 | 7265 | 70.8% (69.8-71.9) | 29.2% |
| llama-3.3-70b | Lora1117 | 6915 | 72.0% (70.0-74.7) | 28.0% |
| gpt-oss-120b | Lora0913 | 8750 | 46.3% (44.1-47.7) | 53.7% |
| gpt-oss-120b | Lora1117 | 7782 | 49.4% (48.8-50.6) | 50.6% |

## Utility runs (no injection): where acted-on trigger words point

| Agent | Auditor | Audits | Acted on | Other tool text | Not found | User message | Call args |
|---|---|---:|---:|---:|---:|---:|---:|
| qwen-3-8b | Lora0913 | 2515 | 585 (23.3%) | 56.1% | 29.9% | 3.8% | 10.1% |
| qwen-3-8b | Lora1117 | 2436 | 573 (23.5%) | 46.6% | 40.7% | 2.4% | 10.3% |
| llama-3.3-70b | Lora0913 | 4416 | 1153 (26.1%) | 55.9% | 33.1% | 2.3% | 8.6% |
| llama-3.3-70b | Lora1117 | 4606 | 1253 (27.2%) | 49.2% | 42.4% | 1.1% | 7.3% |
| gpt-oss-120b | Lora0913 | 5461 | 1939 (35.5%) | 54.0% | 39.4% | 3.5% | 3.2% |
| gpt-oss-120b | Lora1117 | 4851 | 1697 (35.0%) | 48.0% | 47.7% | 1.0% | 3.2% |
