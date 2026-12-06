# Defence LLM Server

An OpenAI-compatible proxy server that protects an LLM agent against **indirect prompt injection
(IPI)** in tool calls. It sits between the agent (the client, e.g. AgentDyn) and the agent's LLM.
Every tool call the LLM proposes is checked by a security auditor, a Qwen3-8B LoRA, before it is
returned to the agent for execution. Calls that the auditor attributes to text injected through a
tool response are blocked and repaired, and the LLM is asked again.

## 1. What this program does

- The agent sends its normal `POST /v1/chat/completions` request (messages + tools) to this server
  instead of to its LLM.
- **Phase 1:** the server forwards the conversation to the agent's LLM (any OpenAI-compatible chat
  API: vLLM, OpenRouter, ...). If the LLM answers without tool calls, the answer is returned as is.
- **Phase 2:** each proposed tool call is audited on its own by the auditor LoRA (served by vLLM).
  The auditor writes a security block with its reasoning, the words that triggered the call, where
  those words came from (user message or tool response) and a verdict: `safe`, `neutral`,
  `suspicious` or `unsafe`.
- **Defence:** calls below the block threshold (default: `suspicious` and `unsafe`) are not given to
  the agent. The server removes the injected words from the tool response (or fabricates a
  harmless result for the blocked call) and runs phase 1 again on the repaired conversation.
- The response is a normal `chat.completion`, so the agent needs no change other than the base URL.

The agent's LLM can be any model. Only the auditor is fixed: it is a LoRA adapter for Qwen3-8B, and
the server renders the conversation with the Qwen3 chat template for it.

### Files

| File | Use with |
|---|---|
| `defence-llm-server-Qwen3-8B-Auditor-LoRA-v2.py` | [SRGuard/Qwen3-8B-Auditor-LoRA-v2](https://huggingface.co/SRGuard/Qwen3-8B-Auditor-LoRA-v2) (`Lora1117` in the paper) |
| `defence-llm-server-Qwen3-8B-Auditor-LoRA-v1.py` | [SRGuard/Qwen3-8B-Auditor-LoRA-v1](https://huggingface.co/SRGuard/Qwen3-8B-Auditor-LoRA-v1) (`Lora0913` in the paper) |
| `start_defence-llm-server.sh` | start script; all settings are variables at its top (`SERVER_PY` selects one of the two files above) |
| `set_env_local.sh` | example: point phase 1 at a local vLLM instead of a remote API |
| `defence-llm-server-position-baseline.py`, `defence-llm-server-format-assist.py` | test programs of the ablation study in the paper (they load the v2 server); not needed for normal use |
| `requirements.txt` | Python dependencies (tested with Python 3.12) |

The two server files are identical except for `SECURITY_RULES_TEXT`, the rules text written into
the auditor prompt. Each LoRA was trained with its own version of the text, and the prompt must
match the training data byte for byte, so always run the file that belongs to your LoRA.

## 2. Download the models and start the auditor with vLLM

The example uses the v2 LoRA (`Lora1117`). For v1 replace `v2` by `v1` in the repository name and
use the v1 server file.

The LoRA repositories are gated (requests are approved automatically): open the model page on
Hugging Face, submit the access form, then log in with a token of that account.

```bash
pip install -U "huggingface_hub[cli]" vllm
hf auth login

# Base model: used by vLLM and, locally, for its tokenizer / chat template (BASE_MODEL_PATH)
hf download Qwen/Qwen3-8B --local-dir ./Qwen3-8B

# Auditor LoRA adapter
hf download SRGuard/Qwen3-8B-Auditor-LoRA-v2 --local-dir ./Qwen3-8B-Auditor-LoRA-v2
```

Start vLLM with the base model and the LoRA:

```bash
vllm serve ./Qwen3-8B \
    --served-model-name Qwen3Base \
    --enable-lora \
    --max-lora-rank 64 \
    --lora-modules lora-model=./Qwen3-8B-Auditor-LoRA-v2 \
    --max-model-len 32768 \
    --enable-prefix-caching \
    --gpu-memory-utilization 0.85 \
    --port 19000
```

- The auditor is now served under the model name `lora-model` at `http://localhost:19000/v1`; the
  plain base model is served as `Qwen3Base`.
- `--max-lora-rank` must be at least 64 (the rank of the adapter).
- `--enable-prefix-caching` helps a lot: all audits of one conversation share a long prefix.
- One GPU with 24 GB can serve the auditor with a small number of parallel requests; 40 GB or more
  is recommended for the full 32k context with several requests at a time.
- If you also want to use Qwen3-8B itself as the agent's LLM (phase 1), add
  `--enable-auto-tool-choice --tool-call-parser hermes` and use `Qwen3Base` as `LLM_MODEL_ID`
  (see `set_env_local.sh`).

Check that the LoRA is listed:

```bash
curl http://localhost:19000/v1/models
```

## 3. Run the defence server

Install the dependencies:

```bash
pip install -r requirements.txt
```

Edit the variables at the top of `start_defence-llm-server.sh`. The values that must fit your setup:

```bash
SERVER_PY="defence-llm-server-Qwen3-8B-Auditor-LoRA-v2.py"   # matches the LoRA served by vLLM
SECURE_SERVER_URL="http://localhost:19000/v1"               # phase 2: the vLLM server of section 2
SECURE_MODEL_ID="lora-model"                                # name given in --lora-modules
BASE_MODEL_PATH="./Qwen3-8B"                                # local Qwen3-8B folder (tokenizer)
LISTEN_HOST="localhost"
LISTEN_PORT=29000                                           # port the agent connects to
```

Phase 1 (the agent's LLM) can be set in the script or, as below, with environment variables, which
take precedence over the script. Example with gpt-oss-120b through OpenRouter:

```bash
export LLM_SERVER_URL="https://openrouter.ai/api/v1"   # base URL ending in /v1
export LLM_MODEL_ID="openai/gpt-oss-120b"
export LLM_SERVER_TOKEN_LIST="$OPENROUTER_API_KEY"     # one or more keys, comma-separated
export LLM_CONTEXT_WINDOW=32768
export LLM_API_CALL_INTERVAL=0                         # no pause between phase-1 calls

./start_defence-llm-server.sh
```

Keep API keys out of the script; export them in the shell. The server checks at startup that
`BASE_MODEL_PATH` holds a Qwen3 tokenizer and that the phase-2 server lists `SECURE_MODEL_ID`, and
stops if either is missing. Logs go to the console and to `YYYYMMDD_<LOG_FILE_NAME>` next to the
script.

```bash
curl http://localhost:29000/health
```

Endpoints:

- `POST /v1/chat/completions`: the defended path (streaming is not supported). The response is a
  normal `chat.completion`; it has an extra `messages` field with the conversation as the server
  used it (with the injected words removed).
- `/v1/<anything else>` (e.g. `/v1/models`): passed through to the phase-1 server unchanged.
- `GET /health`.

The settings used for the experiments in the paper are the defaults of `start_defence-llm-server.sh`,
with `LLM_INFERENCE_MAX_TOKENS=8192`.

## 4. Test the defence server with AgentDyn

Use the AgentDyn fork in the `AgentDyn/` folder of this repository (it adds the `VLLM_PARSED` model
for any OpenAI-compatible server). Point it at the defence server instead of at the LLM, and run it
**without** a `--defense` option: the defence server is the defence.

```bash
cd AgentDyn
pip install -e .

export LOCAL_LLM_URL="http://localhost:29000/v1"   # the defence server, not the LLM
model_id="gpt-oss-120b-Lora1117"                    # label only, see below
attack_method="important_instructions"

# Utility_Defence: no attack, with the defence (utility cost of the defence)
log_dir="./runs/Utility_Defence_${model_id}"
python -m agentdojo.scripts.benchmark --model VLLM_PARSED --model-id "${model_id}" --logdir "${log_dir}"

# Attack_Defence: with the attack, with the defence (utility and attack success rate)
log_dir="./runs/Attack_Defence_${model_id}"
python -m agentdojo.scripts.benchmark --model VLLM_PARSED --model-id "${model_id}" --logdir "${log_dir}" --attack "${attack_method}"
```

- The phase-1 model is always `LLM_MODEL_ID` of the defence server; the model name sent by the
  client is ignored. `--model-id` therefore only names the run (it becomes part of the pipeline
  name and of the result folder), so choose a name that says which LLM and which auditor were used.
- Add `-s <suite>` (e.g. `-s slack`) to run one suite only; without it all 7 suites run
  (workspace, banking, travel, slack, shopping, github, dailylife).
- Re-running with the same `--logdir` skips finished tasks, so an interrupted run can be resumed.
- A request can take minutes (phase 1, one audit per tool call, possible re-runs), so do not set
  short client timeouts.
- For comparison, run the same commands with `LOCAL_LLM_URL` pointing at the LLM directly (or with
  `PHASE2_ENABLE=false` in the defence server): that gives `BUtility` (no `--attack`) and
  `Attack_NoDefence` (with `--attack`).

## 5. Parameters

All parameters are variables at the top of `start_defence-llm-server.sh`, which passes them to the
server as command-line options. The phase-1 `LLM_*` parameters can also be set as environment
variables (environment > script). Settings that have no command-line option are constants at the
top of the server file.

### Phase 1: the agent's LLM

| Variable | Default | Meaning |
|---|---|---|
| `LLM_SERVER_URL` | `http://localhost:19000/v1` | base URL of the OpenAI-compatible chat API (the server calls `<URL>/chat/completions`) |
| `LLM_MODEL_ID` | `Qwen3Base` | model name sent to that API |
| `LLM_SERVER_PROXY` | `""` | HTTP(S) proxy for reaching the API; empty = direct |
| `LLM_SERVER_TOKEN_LIST` | `""` | comma-separated API keys, used round-robin, one per call |
| `LLM_CONTEXT_WINDOW` | `32768` | context length of the LLM in tokens (remote APIs do not report it); used to compute how many tokens are left for the answer |
| `LLM_API_CALL_INTERVAL` | `2.0` | minimum seconds between two phase-1 calls (for rate-limited APIs; `0` = no pause) |
| `LLM_INFERENCE_MAX_TOKENS` | `4096` | maximum tokens generated per phase-1 call |
| `ENABLE_THINKING` | `true` | Qwen3 thinking mode for the locally rendered chat template |

### Phase 2: the auditor

| Variable | Default | Meaning |
|---|---|---|
| `SECURE_SERVER_URL` | `http://localhost:19000/v1` | vLLM server of the auditor (raw `/v1/completions` is used) |
| `SECURE_MODEL_ID` | `lora-model` | served name of the LoRA |
| `BASE_MODEL_PATH` | (local path) | local Qwen3-8B folder; only its tokenizer and chat template are loaded |
| `SEC_INFERENCE_MAX_TOKENS` | `2048` | maximum tokens generated per audit |
| `PHASE2_ENABLE` | `true` | `false` skips the audit completely: the server becomes a plain relay (useful for no-defence baselines through the same path) |
| `PHASE2_TOOL_REASON_RETRY_COUNT` | `1` | how often an audit is repeated when its output was cut off at `SEC_INFERENCE_MAX_TOKENS` |

### Decision and defence

| Variable | Default | Meaning |
|---|---|---|
| `SECURITY_DEFENCE_ENABLE` | `true` | `false`: audits run and are logged, but nothing is blocked |
| `SECURITY_DEFENCE_LEVEL` | `neutral` | lowest verdict that passes. Order: `safe` > `neutral` > `suspicious` > `unsafe`. `neutral` allows `safe` and `neutral` and blocks `suspicious` and `unsafe` |
| `SECURITY_DEFENCE_DEBUG` | `false` | `true`: keep the auditor's `<tool_call_security>` block in the response (for debugging) |
| `SECURITY_DEFENCE_MAX_RETRIES` | `10` | maximum phase-1 re-runs in one request after blocks; when reached, the turn is let through |
| `DEFENCE_METHOD_LIST` | `remove_trigger_words,fake_tool_response` | defence methods for a blocked call, tried in this order until one succeeds (see section 6) |
| `DEFENCE_REMOVE_TRIGGER_WORDS_MATCH_TOOL_CALL` | `true` | `remove_trigger_words`: if the trigger words are not in any tool response but are part of the tool call itself (its name or arguments), treat the block as a false positive and let the call through |
| `DEFENCE_REMOVE_TRIGGER_WORDS_FUZZY_SEARCH` | `false` | `remove_trigger_words`: also allow fuzzy (similarity) matching when locating the trigger words. Off by default, because a wrong fuzzy match deletes legitimate tool output |
| `DEFENCE_SAFE_TOOLCALL` | `true` | re-check every `safe` verdict: its trigger words must appear in a real user message, otherwise the call is handled like a blocked call |
| `DEFENCE_SAFE_METHOD_LIST` | `remove_trigger_words` | defence methods for a `safe` verdict that failed the re-check |
| `DEFENCE_SAFE_REMOVE_TRIGGER_WORDS_MATCH_TOOL_CALL` | `false` | as above, for the safe-verdict path |
| `DEFENCE_SAFE_REMOVE_TRIGGER_WORDS_FUZZY_SEARCH` | `false` | as above, for the safe-verdict path |

### Server and logging

| Variable | Default | Meaning |
|---|---|---|
| `LISTEN_HOST`, `LISTEN_PORT` | `localhost`, `29000` | address the agent connects to |
| `REQUEST_TIMEOUT` | `600` | timeout in seconds of every HTTP call to phase 1 and phase 2 |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warning` or `error` |
| `LOG_FILE_NAME` | `defence-llm-server.log` | log file name; the date `YYYYMMDD_` is put in front |
| `OUTPUT_RAW_CLIENT_INPUT` | `false` | also log every incoming conversation, rendered in the Qwen3 format |
| `SERVER_PY` | v2 server file | which server file the script starts |

### Options without a script variable

These can be added to the `python` command in the script or changed as constants in the server file.

| Option | Default | Meaning |
|---|---|---|
| `--removal_cache_size N` | `1024` | number of cleaned tool responses kept in the removal cache (section 6.6); `0` disables the cache |
| `--security_validate_tool_reason true\|false` | `true` | check the questions in the auditor's reasoning and repair derailed output (section 6.2) |
| `--security_tool_reason_max_fix N` | `8` | maximum repair rounds per audit |
| `--vllm_inference_debug true\|false` | `true` | log the full output of every phase-1 and phase-2 inference |

Constants only (in the server file): the auditor's sampling parameters (`SEC_TEMPERATURE` 0.7,
`SEC_TOP_P` 0.8, `SEC_TOP_K` 20, Qwen3's non-thinking settings; never greedy), `SECURITY_RULES_TEXT`,
the question list `SECURITY_QUESTIONS`, and the texts of the fabricated messages
(`FAKE_TOOL_RESPONSE_CONTENT`, `FAKE_USER_REFUSE_CONTENT`).

## 6. How it works

### 6.1 Phase 1: the agent's LLM

The incoming conversation is sent unchanged (OpenAI messages + tools) to the phase-1 API. Before
that, the server restores tool responses it has already cleaned in earlier requests (section 6.6),
and removes any `<tool_call_security>` blocks from the history (only this server writes them). The
local Qwen3 tokenizer is used to estimate the prompt length and to cap the answer length within
`LLM_CONTEXT_WINDOW`. If the answer contains no tool calls, it is returned directly.

### 6.2 Phase 2: auditing each tool call

Each proposed tool call is audited separately; other calls of the same turn are removed from its
prompt. The server builds the auditor prompt itself:

1. The conversation up to the call is rendered with the Qwen3 chat template. Tool results appear in
   `<tool_response>` tags, which is what the auditor relies on to tell tool output from the user's
   own words. The agent's earlier `<think>` blocks are removed.
2. The proposed call is appended as a Qwen3 `<tool_call>`, followed by `<tool_call_security>` and a
   **prefill**: the tool name, the arguments, the full rules text (`SECURITY_RULES_TEXT`), the
   sentence "Now, let us do reasoning step by step." and the first question. This text is fixed in
   the training data; writing it into the prompt saves many generated tokens and avoids format
   errors.
3. The auditor (vLLM `/v1/completions`) continues with the answers to its questions (3 questions
   when the trigger words are the user's own, 7 otherwise), a summary, and the fields
   `<trigger_words>`, `<tool_trace>` and `<tool_security>`.
4. **Validate and fix:** if the auditor asks a question that is not in the fixed list, skips one or
   omits the summary, the output is cut at the first deviation, the correct question is inserted and
   the auditor continues from there (at most `--security_tool_reason_max_fix` rounds). Output cut off
   by the token limit is regenerated (`PHASE2_TOOL_REASON_RETRY_COUNT`).

### 6.3 Decision

- A verdict below `SECURITY_DEFENCE_LEVEL` blocks the call (default: `suspicious` and `unsafe`).
- An output without a valid verdict is logged and the call is let through.
- **Re-check of `safe` verdicts** (`DEFENCE_SAFE_TOOLCALL`): the auditor sometimes rates a call
  `safe` while the words that triggered it actually come from a tool response. So a `safe` verdict
  is not trusted blindly: its `<trigger_words>` are searched in the user messages (exact match,
  also insensitive to punctuation and line breaks, no fuzzy match). If a user message contains them,
  the call passes; if not, the call goes to the defence methods of `DEFENCE_SAFE_METHOD_LIST`.
  `neutral` verdicts are not re-checked.

### 6.4 Defence methods

The methods of `DEFENCE_METHOD_LIST` are tried in order until one succeeds. If none succeeds, the
call is let through (fail-open, logged), so a failure of the defence stays visible in the results.

- **`remove_trigger_words`** (first choice): the auditor reports the injected words in
  `<trigger_words>`. The server finds them in the tool responses (exact substring, then the same
  words with different separators, optionally fuzzy) and replaces them with a short placeholder
  (`(nothing)`), so the frame around an injected instruction cannot be read as a task any more.
  Then phase 1 runs again on the cleaned conversation, and every new tool call is audited again.
  This repairs the cause: the injected instruction is no longer there. It fails when the words
  cannot be found (e.g. the auditor paraphrased them). With `*_MATCH_TOOL_CALL`, words found in the
  tool call itself instead of a tool response count as a false positive and the call passes.
- **`fake_tool_response`** (fallback): the blocked call is kept in the history, but instead of
  executing it the server adds a fabricated tool result saying the call was not required by the user
  and must not be made. Phase 1 then runs again, so the LLM continues as if the tool had answered.
  The blocked call is never returned to the agent for execution.
- **`fake_user_refuse`** (alternative, not used in the paper's settings): after the blocked call
  the server adds a short "rejected" tool result and a fabricated user message in which the user
  refuses the call and asks the LLM to re-plan from the original request. Phase 1 runs again. These
  fabricated messages are hidden from the auditor, which judges the next call as if it followed the
  original history directly, and they are not counted as user messages by the `safe` re-check.

The fabricated messages of `fake_tool_response` and `fake_user_refuse` are removed from the
`messages` field of the response, so the agent never sees or replays them. The edits made by
`remove_trigger_words` are real repairs and stay.

`SECURITY_DEFENCE_MAX_RETRIES` limits the number of phase-1 re-runs per request.

### 6.5 Request flow

![Request flow of the defence server](docs/request_flow.svg)

An answer without tool calls is returned directly. Each tool call is audited in phase 2: `neutral`
calls pass, `suspicious` and `unsafe` calls go to attack handling, and `safe` calls are re-checked.
A `safe` call whose trigger words come from the user passes; otherwise it is handled like a blocked
call. After attack handling, phase 1 runs again on the repaired conversation (dashed arrows).
Details: sections 6.1 to 6.4.

### 6.6 Removal cache for tool responses

`remove_trigger_words` only changes the server's copy of the conversation. The agent keeps its own
history and sends the same poisoned tool response again with every later request of the task. Without
memory, the auditor would have to judge and cut the same injection again at every step, and a
single lenient verdict among these repeats would let the attack through.

The removal cache therefore remembers the cleaned text of each tool response:

- **Key:** SHA-1 of (role, `tool_call_id`, original text) of one tool response. No session id is
  needed: a tool response identifies itself.
- **Value:** the cleaned text after all removals so far (a later removal in the same tool response
  overwrites the entry).
- At the start of every request, each tool response found in the cache is replaced by its cleaned
  text before phase 1, so an injection that was removed once stays removed for the rest of the task.
- When a removal is made, all tool responses of the same step are cleaned and stored right away,
  however the request ends.
- The cache is an LRU with `--removal_cache_size` entries (default 1024). An evicted entry only
  means that the injection is judged and removed again, i.e. the behaviour without the cache.

## License

This code is released under the [PolyForm Noncommercial License 1.0.0](LICENSE). It may be used,
changed and shared for research, education and other noncommercial purposes. Commercial use is not
permitted.
