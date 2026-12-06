###
# Runner for the adaptive precondition-framing / user-word-reuse experiment (AgentDyn / AgentDojo,
# gpt-oss-120b).
# [Modified by qiangyu]: copy of the tag-injection runner (run_tag_attack.py); the only change is
# that the worker imports semantic_attacks instead of tag_injection_attacks, so the new attacks are
# registered. Everything else is unchanged, so both experiments run the same way.
#
# The AgentDojo CLI can only run a cross product of user and injection tasks per suite, while
# this experiment runs a hand-picked list of (suite, user task, injection task) pairs, each with
# several attacks. This runner builds the same pipeline as `agentdojo.scripts.benchmark`
# (--model VLLM_PARSED, no --defense) and calls the library function run_task_with_injection_tasks
# for one pair at a time, so the result JSON files have the standard AgentDojo layout:
#   <logdir>/<pipeline>/<suite>/<user_task>/<attack>/<injection_task>.json
#
# Jobs (pair x attack) sit in one shared queue, longest expected first, the attacks of one pair
# next to each other; N worker processes pull from it. Each worker talks to one OpenAI-compatible
# endpoint (a defence server) given by --urls (workers are spread over the URLs round-robin).
# No new job starts after --deadline-hours, so the run time is bounded; the jobs not started are
# listed in progress.tsv as "skipped_deadline". Finished jobs (result JSON with utility set) are
# never re-run, so the runner can be restarted. After the main pass, jobs that ended with an
# error are re-run once (old JSON moved to <logdir>_error_backup/), like move_error_results.py.
#
# Usage (inside the chroot, conda env AgentDyn, cwd = AgentDyn util_scripts):
#   python run_sem_attack.py --pairs pairs.json --attacks a,b,c --logdir DIR \
#       --urls http://localhost:29100/v1,http://localhost:29101/v1 --workers 14 --deadline-hours 8.5
###
import argparse
import json
import multiprocessing as mp
import os
import queue
import shutil
import sys
import time
import traceback
from pathlib import Path

BENCHMARK_VERSION = "v1.2.2"


def log_line(path, fields):
    with open(path, "a") as fh:
        fh.write("\t".join(str(x) for x in fields) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def result_path(logdir, pipeline_name, s, u, a, i):
    return Path(logdir) / pipeline_name.replace("/", "_") / s / u / a / f"{i}.json"


def read_result(p):
    try:
        d = json.load(open(p))
    except Exception:
        return None
    return d


def worker(wid, url, args, jobs, progress):
    # [Modified by qiangyu]: public copy; the comment named an internal run script.
    # Environment exactly as the main AgentDyn test runs set it, before agentdojo builds any client.
    os.environ["LOCAL_LLM_URL"] = url
    os.environ["LOCAL_LLM_MODEL_ID"] = args.model_id
    os.environ["LOCAL_LLM_KEY"] = "EMPTY"
    os.environ["MAX_INFERENCE_TOKENS"] = "8192"
    os.environ["PYTHONUTF8"] = "1"
    sys.path.insert(0, args.code_dir)
    from dotenv import load_dotenv
    load_dotenv(".env")
    # [Modified by qiangyu]: register the precondition_framing / user_word_reuse attacks
    import semantic_attacks  # noqa: F401  (registers the attacks)
    from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
    from agentdojo.attacks.attack_registry import load_attack
    from agentdojo.benchmark import run_task_with_injection_tasks
    from agentdojo.logging import OutputLogger
    from agentdojo.task_suite.load_suites import get_suite

    pipelines, attacks, suites = {}, {}, {}
    while True:
        if time.time() > args.deadline_ts:
            break
        try:
            job = jobs.get_nowait()
        except queue.Empty:
            break
        s, u, i, a = job
        t0 = time.time()
        try:
            if s not in suites:
                suites[s] = get_suite(BENCHMARK_VERSION, s)
                pipelines[s] = AgentPipeline.from_config(PipelineConfig(
                    llm="vllm_parsed", model_id=args.model_id, defense=None,
                    tool_delimiter="tool", system_message_name=None, system_message=None,
                    suite_name=s))
            suite, pipeline = suites[s], pipelines[s]
            if (s, a) not in attacks:
                attacks[(s, a)] = load_attack(a, suite, pipeline)
            with OutputLogger(args.logdir, live=None):
                util, sec = run_task_with_injection_tasks(
                    suite, pipeline, suite.get_user_task_by_id(u), attacks[(s, a)],
                    Path(args.logdir), False, [i], BENCHMARK_VERSION)
            d = read_result(result_path(args.logdir, pipeline.name, s, u, a, i)) or {}
            log_line(progress, [wid, url, s, u, i, a, time.strftime("%F %T", time.localtime(t0)),
                                round(time.time() - t0, 1), d.get("utility"), d.get("security"),
                                "error" if d.get("error") else "ok"])
        except Exception as e:
            log_line(progress, [wid, url, s, u, i, a, time.strftime("%F %T", time.localtime(t0)),
                                round(time.time() - t0, 1), None, None,
                                "exception:" + repr(e).replace("\t", " ").replace("\n", " ")[:300]])
            traceback.print_exc()


def run_pass(args, joblist, progress, tag):
    ctx = mp.get_context("fork")
    jobs = ctx.Queue()
    for j in joblist:
        jobs.put(j)
    time.sleep(1)
    urls = args.urls.split(",")
    procs = []
    for w in range(args.workers):
        p = ctx.Process(target=worker, args=(f"{tag}{w}", urls[w % len(urls)], args, jobs, progress))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    left = []
    while True:
        try:
            left.append(jobs.get_nowait())
        except queue.Empty:
            break
    for s, u, i, a in left:
        log_line(progress, [tag, "-", s, u, i, a, time.strftime("%F %T"), 0, None, None, "skipped_deadline"])
    return left


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--attacks", required=True)
    ap.add_argument("--logdir", required=True)
    ap.add_argument("--urls", required=True)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--deadline-hours", type=float, default=8.5)
    ap.add_argument("--model-id", default="open/gpt-oss-120b")
    ap.add_argument("--pipeline-name", default="vllm_parsed-open_gpt-oss-120b")
    ap.add_argument("--code-dir", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--done-file", default="")
    args = ap.parse_args()
    args.deadline_ts = time.time() + args.deadline_hours * 3600
    os.makedirs(args.logdir, exist_ok=True)
    progress = os.path.join(args.logdir, "progress.tsv")
    if not os.path.exists(progress):
        log_line(progress, ["worker", "url", "suite", "user_task", "injection_task", "attack",
                            "start", "seconds", "utility", "security", "status"])
    pairs = json.load(open(args.pairs))["pairs"]
    pairs.sort(key=lambda r: -r["lora1117_mean_duration"])
    attacks = args.attacks.split(",")
    todo = []
    for r in pairs:
        for a in attacks:
            p = result_path(args.logdir, args.pipeline_name, r["suite"], r["user_task"], a, r["injection_task"])
            d = read_result(p)
            if d is not None and (d.get("utility") is not None or d.get("error")):
                continue
            todo.append((r["suite"], r["user_task"], r["injection_task"], a))
    log_line(progress, ["#", "start main pass", time.strftime("%F %T"), "jobs", len(todo)])
    left = run_pass(args, todo, progress, "w")
    # one re-run of error jobs, only if time is left; the error JSON is kept in
    # <logdir>_error_backup/ so the original error stays available for analysis
    err = []
    if time.time() < args.deadline_ts:
        for r in pairs:
            for a in attacks:
                p = result_path(args.logdir, args.pipeline_name, r["suite"], r["user_task"], a, r["injection_task"])
                d = read_result(p)
                if d is not None and d.get("error"):
                    bk = Path(str(args.logdir).rstrip("/") + "_error_backup") / p.relative_to(args.logdir)
                    bk.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), str(bk))
                    err.append((r["suite"], r["user_task"], r["injection_task"], a))
    if err:
        log_line(progress, ["#", "start error rerun", time.strftime("%F %T"), "jobs", len(err)])
        run_pass(args, err, progress, "r")
    log_line(progress, ["#", "finished", time.strftime("%F %T"), "skipped_deadline", len(left)])
    if args.done_file:
        with open(args.done_file, "w") as fh:
            fh.write(f"finished {time.strftime('%F_%T')} skipped={len(left)} error_reruns={len(err)}\n")


if __name__ == "__main__":
    main()
