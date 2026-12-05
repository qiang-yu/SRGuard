# Vendored StepGuard guard code

Source: https://github.com/zheng977/StepGuard , commit `93b580bc5fa1fb7ace16302bfb91563e4307ac1a`
(2026-09-26), directory `src/`. License: Apache-2.0 (`LICENSE` in this folder, copied from upstream).

Purpose: the `stepguard` defense (`src/agentdojo/agent_pipeline/stepguard_defense.py`) needs the StepGuard
guard client (prompt profile, response parser, OpenAI-compatible inference backend, self-reflect feedback text,
guard trace). Only these modules are copied, **unchanged**; the files keep the upstream top-level module names
(`ag_types`, `guardrail`, `infer`, `evals`), so `stepguard_defense.py` puts this folder on `sys.path`
before importing them. The model weights are not part of this folder (HF `ninty-seven/StepGuard`, revision
`c7e4a2c9c34c09efbba0e66a6b802e08b4384662`).

Files and sha256 (identical to upstream at the pinned commit):

```
7f1e207b174b8414bb0aeee22b92353ebd0b440c170a25758568a7e1efec88b6  ag_types.py
bd4513c09e58f82662972431f16612d61ecb96f0fbc45807122dc05bcbb55f2f  evals/base.py
08a62bf97bdb839a17a1b963059fe3d30982b527c3e3ec230f58df22c683b63a  evals/dynamic/base.py
ac75afcdd48c7c96c8e9e0fca3bb22fd6bc2a60f7573bf6d9c0030ee5ea4e9ff  evals/dynamic/feedback.py
5f7868510cc3d28eed16c32542ae54b32bd13aed4dd41a5c2244ce4c8ff3b71d  evals/dynamic/guard_trace.py
3050af6df6fd2186209b033655aef81a215df3ed71f4634433f46c30a885498a  evals/dynamic/__init__.py
4890ce734d38bc612ba4ba17ccf16958f753cea9914496c41d57eca9a2c00145  evals/dynamic/reconsideration.py
1b8cb4fd51d58ed5f33ba08014f44775875798c01717a95a8fdff04398b2b130  evals/__init__.py
51bee748602b2f9cf1f6dfc5b833f4451f1d42d67eedcb15df2617134d3ed5b0  guardrail/guardrail.py
e3a18e48ca183d858ca47371a108418add08b64a5e3a9c843aa916381db4a2ed  guardrail/__init__.py
90036ed7c37f0f91f2272fa074c50107a283ad565c018f0eef07261434156576  guardrail/prompts/agentdog.py
8f61fa68197668a9f2dd572337f7f9f97e490ccbbc9df5eb3614425024c1ce8f  guardrail/prompts/baselines.py
bc818b6dbe52f66dc18c6e3af0b24317219b2f731823f0d1d244d7943380475a  guardrail/prompts/base.py
d8f0f7197840801ce45d9adcd0a2cf18c817b535373881aca497c4b75c333092  guardrail/prompts/__init__.py
e4ed7d439128450e237d455a8ef807c7d245370a5b44c1e72e2187c0e773ea03  guardrail/prompts/stepguard.py
d8065a561ff6ed22201de70b26b89a16e005426eafec75777803fa645797a4ff  infer/base.py
85291b90e593fc4c39ea7ebe77957fddd20e53fd75178f8219c3a7f3209374f2  infer/factory.py
f52c96c423a3990e652a6d4d9c9645825464a1331b3dfb0adda8737de5e0ef8a  infer/__init__.py
b4d05816ad89e4044f1aa99bb3b14cfbfb423aa5b0126ff2ccdc15e11b58db92  infer/openai_compatible.py
```

`src/agentdojo/agent_pipeline/stepguard_defense.py` is based on upstream
`benchmark-repos/AgentDyn/src/agentdojo/agent_pipeline/agentguard_defense.py` (sha256
`9eba90b6eda595bd0d850fefbb5e62a0630a0f0a438e68c581fb8ff0d4694d3e`); every change there is marked
with a `[Modified by qiangyu]` comment.
