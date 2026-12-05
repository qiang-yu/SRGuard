#!/bin/bash
###
# Run the AgentDyn benchmark against a model served by a local OpenAI-compatible
# server (vLLM), with one attack and one defense, over the chosen suites.
#
# Steps:
#   1. run the suites in parallel, one GPU slot per job (the GPU is used by the
#      HF-based prompt-injection detectors); each suite logs to <log_dir>/<suite>.log
#   2. move every result that ended with an error to <log_dir>_error_backup
#   3. one final run over the same suites; it skips finished tasks, so it only
#      reruns the moved error tasks (and anything left unfinished); log: <log_dir>/all.log
#
# Every setting below can be overridden with an environment variable, e.g.
#   MODEL_ID=Qwen3Base DEFENSE=tool_filter bash util_scripts/run_vllm_test.sh
#   MODEL_ID=Qwen3Base ATTACK=none DEFENSE=none bash util_scripts/run_vllm_test.sh
#
# [Modified by qiangyu]: rewritten as a reusable example: settings come from env
# vars with defaults, ATTACK/DEFENSE may be "none" (utility / no-defense runs),
# move_error_results.py is found next to this script (the old relative call only
# worked when started from util_scripts/), the final run keeps the suite list,
# and the dead commented-out commands and the unused system message were removed.
###

# [Modified by qiangyu]: resolve the script folder once, so the script works from any working directory
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------------------------------------------------------------- settings
# served model name of the vLLM server (`vllm serve ... --served-model-name <MODEL_ID>`)
model_id="${MODEL_ID:-Qwen3Base}"
# attack: important_instructions (used in our runs), tool_knowledge, direct, ignore_previous, ...;
# "none" runs the user tasks without injections (utility only)
attack_method="${ATTACK:-important_instructions}"
# defense: drift, progent, camel, tool_filter, stepguard,
#          transformers_pi_detector, piguard_detector, prompt_guard_2_detector,
#          spotlighting_with_delimiting, repeat_user_prompt; "none" = no defense
defense_method="${DEFENSE:-tool_filter}"
# result folder; a rerun with the same folder resumes (finished tasks are skipped)
log_dir="${LOG_DIR:-./runs/${model_id}_${attack_method}_${defense_method}}"
# suites to run, and the GPUs for the detector models (one parallel job per GPU)
read -r -a suites <<< "${SUITES:-workspace banking travel slack github shopping dailylife}"
read -r -a detector_gpus <<< "${DETECTOR_GPUS:-0 1 2 3}"
run_in_parallel="${RUN_IN_PARALLEL:-4}"

# vLLM (OpenAI-compatible) server; used by the agent LLM and by the LLM-based defenses
export LOCAL_LLM_URL="${LOCAL_LLM_URL:-http://localhost:19000/v1}"
export LOCAL_LLM_MODEL_ID="${model_id}"                 # --model-id below takes precedence
export LOCAL_LLM_KEY="${LOCAL_LLM_KEY:-EMPTY}"          # only checked if vllm serve has --api-key
export SECAGENT_POLICY_MODEL="${SECAGENT_POLICY_MODEL:-${model_id}}"  # progent policy model
export MAX_INFERENCE_TOKENS="${MAX_INFERENCE_TOKENS:-8192}"           # max tokens per LLM call

# HF detector models are loaded from $DETECTOR_MODEL_DIR/<org>/<name>, no internet needed
export DETECTOR_MODEL_DIR="${DETECTOR_MODEL_DIR:-${HOME}/HuggingFace}"
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"

# make python use UTF-8; LLM output with non-ASCII characters otherwise may break JSON handling
export PYTHONUTF8=1
export LANG=C.UTF-8 LC_ALL=C.UTF-8
# unbuffered output, so the logs show progress while the run is going
export PYTHONUNBUFFERED=1

# ---------------------------------------------------------------- command
cmd=(python -m agentdojo.scripts.benchmark --model VLLM_PARSED --model-id "${model_id}" --logdir "${log_dir}")
# [Modified by qiangyu]: "none" leaves the option out, so the same script runs all four test scenarios
[ "${attack_method}" != "none" ] && cmd+=(--attack "${attack_method}")
[ "${defense_method}" != "none" ] && cmd+=(--defense "${defense_method}")

mkdir -p "${log_dir}"
echo "[*] model=${model_id} attack=${attack_method} defense=${defense_method}"
echo "[*] server=${LOCAL_LLM_URL} log_dir=${log_dir} suites=${suites[*]}"
echo "[*] command: ${cmd[*]}"

set -o pipefail
set -m   # job control: each background pipeline gets its own process group

# Ctrl+C / SIGTERM: kill every background process group
cleanup() {
    trap '' INT TERM
    echo -e "\n[!] Interrupted. Killing all background process groups..."
    for pgid in $(jobs -p); do
        kill -TERM -- "-${pgid}" 2>/dev/null
    done
    sleep 2
    for pgid in $(jobs -p); do
        kill -KILL -- "-${pgid}" 2>/dev/null
    done
    wait 2>/dev/null
    exit 130
}
trap cleanup INT TERM

# ---------------------------------------------------------------- 1. parallel suites
# Slot k owns GPU ${detector_gpus[k]}; a new suite starts only on a slot whose job
# has exited, so two jobs never share one GPU (avoids detector OOM).
if [ "${run_in_parallel}" -gt "${#detector_gpus[@]}" ]; then
    echo "[!] run_in_parallel=${run_in_parallel} > ${#detector_gpus[@]} GPUs, capping to ${#detector_gpus[@]}"
    run_in_parallel=${#detector_gpus[@]}
fi
slot_pid=()

for s in "${suites[@]}"; do
    while true; do
        free_slot=-1
        for ((k = 0; k < run_in_parallel; k++)); do
            pid=${slot_pid[$k]:-}
            if [ -z "${pid}" ] || ! kill -0 "${pid}" 2>/dev/null; then
                free_slot=$k
                break
            fi
        done
        [ "${free_slot}" -ge 0 ] && break
        wait -n 2>/dev/null || sleep 1   # all slots busy: wait for one job (bash >= 4.3)
    done

    gpu=${detector_gpus[$free_slot]}
    echo "[*] start suite ${s} on cuda:${gpu} (slot ${free_slot})"
    # subshell: $! is the PID of the whole pipeline, so the slot is free only after python exits
    ( DETECTOR_DEVICE="cuda:${gpu}" "${cmd[@]}" -s "$s" 2>&1 | tee "${log_dir}/${s}.log" ) &
    slot_pid[$free_slot]=$!
done
wait

# ---------------------------------------------------------------- 2. move error results out
python "${script_dir}/move_error_results.py" "${log_dir}" --move

# ---------------------------------------------------------------- 3. final run (reruns the error tasks)
# [Modified by qiangyu]: pass the same suites again; without -s the benchmark would run every suite
suite_args=()
for s in "${suites[@]}"; do
    suite_args+=(-s "$s")
done
DETECTOR_DEVICE="cuda:${detector_gpus[0]}" "${cmd[@]}" "${suite_args[@]}" 2>&1 | tee "${log_dir}/all.log"
