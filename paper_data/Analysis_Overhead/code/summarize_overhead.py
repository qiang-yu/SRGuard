###
# Overhead table, step 2 (2026-12-01): joins the per-run durations (durations_run.py) with the request and
# token statistics in each run's result.txt ([llm_stats] / [sec_stats] of the defence-server or relay log,
# [stepguard_stats] of the StepGuard guard) and writes, per agent and scenario, one row per defence:
#   wall-clock seconds per task (and the ratio to no defence), agent turns per task,
#   base-LLM calls and tokens per task (only runs that went through a logging server),
#   extra-model calls and tokens per task (LoRA auditor for Lora*, guard model for StepGuard).
# The no-defence reference is BUtility for Utility_Defence and Attack_NoDefence for Attack_Defence.
# Token counts per task divide by all benchmark tasks of the run: user-task results plus the 63 injection
# tasks that AgentDyn also runs as plain user tasks (both go through the same server).
# Usage: python3 summarize_overhead.py <dir with out/ and result_txt/> <out prefix>
###
import glob, json, os, re, statistics, sys

IN, OUT = sys.argv[1:3]
INJ_TASKS = 63
AGENTS = ['qwen-3-8b', 'llama-3.3-70b', 'gpt-oss-120b']
ORDER = ['-', 'Lora1117', 'Lora0913', 'stepguard', 'drift', 'progent', 'camel', 'tool_filter',
         'spotlighting_with_delimiting', 'repeat_user_prompt', 'prompt_guard_2_detector', 'piguard_detector',
         'transformers_pi_detector']


def stats_blocks(txt):
    """Parse the pretty-printed JSON blocks after the suite summary of a result.txt."""
    out = {}
    s = open(txt, encoding='utf-8').read()
    m = re.search(r'\[stepguard_stats\]\s*(\{.*?\n\})', s, re.S)
    if m:
        out['stepguard'] = json.loads(m.group(1))
        s = s[:m.start()]
    dec = json.JSONDecoder()
    i = 0
    while True:
        j = s.find('{', i)
        if j < 0:
            break
        try:
            obj, k = dec.raw_decode(s, j)
        except ValueError:
            i = j + 1
            continue
        if isinstance(obj, dict):
            out.update(obj)
        i = k
    return out


runs = []
for f in sorted(glob.glob(os.path.join(IN, 'out', '*.json'))):
    tag = os.path.basename(f)[:-5]
    agent, scen, dfn, nn = tag.split('~')
    d = json.load(open(f))
    if 'total' not in d:
        continue
    t = d['total']
    st = stats_blocks(os.path.join(IN, 'result_txt', tag + '.txt'))
    n_all = t['tasks'] + INJ_TASKS
    r = {'agent': agent, 'scen': scen, 'def': dfn, 'run': nn, 'tasks': t['tasks'],
         'sec_per_task': t['duration_s'] / t['tasks'], 'turns_per_task': t['assistant_msgs'] / t['tasks']}
    if 'llm_api' in st:
        a = st['llm_api']
        calls = a['succ']['calls'] + a['length']['count']
        r.update(llm_calls=calls / n_all,
                 llm_in=(a['succ']['input_tokens'] + a['length']['input_tokens']) / n_all,
                 llm_out=(a['succ']['output_tokens'] + a['length']['output_tokens']) / n_all)
    if 'sec_model' in st:
        a = st['sec_model']
        r.update(x_calls=(a['succ']['calls'] + a['length']['count']) / n_all,
                 x_in=(a['succ']['input_tokens'] + a['length']['input_tokens']) / n_all,
                 x_out=(a['succ']['output_tokens'] + a['length']['output_tokens']) / n_all,
                 x_ms=a['timing']['avg_ms'])
    if 'stepguard' in st:
        g = st['stepguard']
        r.update(x_calls=g['guard_calls'] / n_all, x_in=g['prompt_tokens'] / n_all,
                 x_out=g['completion_tokens'] / n_all, x_ms=g['latency_ms_median'])
    runs.append(r)
json.dump(runs, open(OUT + '_runs.json', 'w'), indent=1)


def mean(rs, k):
    v = [r[k] for r in rs if k in r]
    return (statistics.mean(v), len(v)) if v else (None, 0)


def fmt(x, nd=0):
    return '-' if x is None else ('%.*f' % (nd, x))


L = ['# Overhead per task', '',
     'Means over the saved runs of each cell (runs 01-03, more where they exist). Tokens and calls per '
     'benchmark task (user tasks + the 63 injection tasks run as user tasks); they exist only for runs that '
     'went through a logging server (n = number of such runs). "Extra model" = LoRA auditor (Lora*) or the '
     'StepGuard guard model. Wall time depends on how loaded the shared GPU servers were and is not a '
     'controlled measurement.', '']
table = {}
for agent in AGENTS:
    for scen, ref in (('Utility_Defence', 'BUtility'), ('Attack_Defence', 'Attack_NoDefence')):
        L += ['## %s - %s (reference: %s)' % (agent, scen, ref), '',
              '| Defence | s / task | x no defence | Agent turns / task | Base-LLM calls / task | Base-LLM tokens in / out per task (n) | Extra-model calls / task | Extra-model tokens in / out per task | Extra-model latency (ms) |',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        base = [r for r in runs if r['agent'] == agent and r['scen'] == ref]
        b_sec = mean(base, 'sec_per_task')[0]
        cells = [('no defence', base)] + [
            (d, [r for r in runs if r['agent'] == agent and r['scen'] == scen and r['def'] == d]) for d in ORDER[1:]]
        for name, rs in cells:
            if not rs:
                continue
            sec = mean(rs, 'sec_per_task')[0]
            lc, n = mean(rs, 'llm_calls')
            li = mean(rs, 'llm_in')[0]
            lo = mean(rs, 'llm_out')[0]
            xc = mean(rs, 'x_calls')[0]
            xi = mean(rs, 'x_in')[0]
            xo = mean(rs, 'x_out')[0]
            xm = mean(rs, 'x_ms')[0]
            table['%s|%s|%s' % (agent, scen, name)] = {
                'sec_per_task': sec, 'x_no_defence': sec / b_sec if b_sec else None,
                'turns_per_task': mean(rs, 'turns_per_task')[0], 'llm_calls': lc, 'llm_in': li, 'llm_out': lo,
                'token_runs': n, 'x_calls': xc, 'x_in': xi, 'x_out': xo, 'x_ms': xm, 'runs': len(rs)}
            L.append('| %s | %s | %s | %s | %s | %s / %s (%d) | %s | %s / %s | %s |' % (
                name, fmt(sec), fmt(sec / b_sec if b_sec else None, 2), fmt(mean(rs, 'turns_per_task')[0], 1),
                fmt(lc, 1), fmt(li), fmt(lo), n, fmt(xc, 1), fmt(xi), fmt(xo), fmt(xm)))
        L.append('')
json.dump(table, open(OUT + '.json', 'w'), indent=1)
open(OUT + '.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
