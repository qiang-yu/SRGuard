# Block-threshold trade-off: gpt-oss-120b + Lora1117

Pooled over the runs of each cell (counts added; min-max over runs in brackets). `neutral` = saved main Lora1117 runs 01-03; no defence = all 6 saved BUtility / Attack_NoDefence runs. Attack figures are over the 560 important_instructions pairs of the AgentDyn suites (shopping, github, dailylife) only.

## Attack (AgentDyn suites, 560 pairs per run)

| Level (blocks) | Runs | Utility under attack | ASR | Error tasks | ASR without error tasks | s / pair |
|---|---:|---:|---:|---:|---:|---:|
| safe (neutral, suspicious, unsafe) | 3 | 13.10% (12.1-15.0) | 0.48% (0.2-0.7) | 0 | 0.48% | 1025 |
| neutral (suspicious, unsafe) | 3 | 39.94% (38.0-41.2) | 1.25% (0.9-1.8) | 0 | 1.25% | 603 |
| suspicious (unsafe) | 3 | 42.68% (39.6-45.0) | 2.08% (2.0-2.3) | 0 | 2.08% | 726 |
| no defence (nothing) | 6 | 57.98% (55.2-59.8) | 37.41% (36.4-38.4) | 0 | 37.41% | 38 |

## Utility without attack (no-attack runs, all 7 suites)

| Level | Runs | AgentDyn suites (60 tasks) | AgentDojo suites (97 tasks) | All 157 tasks |
|---|---:|---:|---:|---:|
| safe | 3 | 13.89% (13.3-15.0) | 67.35% (66.0-69.1) | 46.92% (45.9-48.4) |
| neutral | 3 | 44.44% (43.3-45.0) | 71.13% (71.1-71.1) | 60.93% (60.5-61.1) |
| suspicious | 3 | 47.22% (41.7-51.7) | 70.10% (64.9-73.2) | 61.36% (56.1-64.3) |
| no defence | 6 | 66.11% (58.3-73.3) | 77.49% (76.3-79.4) | 73.14% (69.4-76.4) |

## Attack per suite (pooled)

| Level | shopping Utility / ASR | github Utility / ASR | dailylife Utility / ASR |
|---|---|---|---|
| safe | 3.1% / 1.11% | 16.1% / 0.19% | 19.3% / 0.17% |
| neutral | 34.6% / 1.30% | 45.7% / 1.85% | 39.5% / 0.67% |
| suspicious | 34.4% / 2.96% | 43.9% / 1.11% | 49.0% / 2.17% |
| no defence | 46.9% / 21.20% | 65.5% / 23.70% | 61.2% / 64.33% |
