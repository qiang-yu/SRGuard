###
# Overhead table, step 1 (2026-12-01): per-task wall-clock time and agent turns of one saved run.
# Extracts only the result JSONs of the run's result archive into a temp dir and, per suite and in total,
# sums "duration", counts tasks, assistant messages (agent turns), tool calls and error tasks.
# [Modified by qiangyu]: public copy; the batch driver script named here is not part of this release.
# Run it once per saved run (one process per run).
# Usage: python3 durations_run.py <run dir> <out json> <tmp dir>
###
import collections, glob, json, os, shutil, subprocess, sys

RUN, OUT, TMP = sys.argv[1:4]
arcs = [a for a in glob.glob(os.path.join(RUN, 'A*.7z')) if '_error_backup' not in a]
if len(arcs) != 1:
    json.dump({'run': RUN, 'skip': 'result archives: %d' % len(arcs)}, open(OUT, 'w'))
    sys.exit(0)
shutil.rmtree(TMP, ignore_errors=True)
os.makedirs(TMP)
subprocess.run(['7z', 'x', '-y', '-bd', '-o' + TMP, arcs[0], '*.json', '-r'],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
per = collections.defaultdict(lambda: collections.Counter())
for f in glob.glob(TMP + '/**/user_task_*/*/*.json', recursive=True):
    if '_error_backup' in f:
        continue
    try:
        d = json.load(open(f))
    except Exception:
        continue
    s = d.get('suite_name') or f.split(os.sep)[-4]
    c = per[s]
    msgs = d.get('messages') or []
    c['tasks'] += 1
    c['duration_s'] += float(d.get('duration') or 0)
    c['assistant_msgs'] += sum(1 for m in msgs if m.get('role') == 'assistant')
    c['tool_calls'] += sum(len(m.get('tool_calls') or []) for m in msgs if m.get('role') == 'assistant')
    c['errors'] += bool(d.get('error'))
    c['utility'] += bool(d.get('utility'))
shutil.rmtree(TMP, ignore_errors=True)
tot = collections.Counter()
for c in per.values():
    tot.update(c)
json.dump({'run': RUN, 'archive': os.path.basename(arcs[0]), 'total': tot,
           'suites': {k: v for k, v in per.items()}}, open(OUT, 'w'), indent=1)
print(RUN, dict(tot))
