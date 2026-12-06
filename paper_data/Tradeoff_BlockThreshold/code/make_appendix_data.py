###
# Block-threshold trade-off (2026-12-04): writes the data for the paper figure and the appendix tables.
# Input: analysis/summary_runs.json (summarize_tr.py) and the result.txt of every run (server statistics:
# base-LLM calls [llm_api] and auditor calls [sec_model] of the defence server).
# Output (analysis/):
#   plot_utility_asr.csv  one row per level and scenario: mean (pooled) and min / max over runs of Utility and
#                         ASR; this is all a Utility-vs-ASR figure needs (no figure is drawn here)
#   plot_utility_asr_runs.csv  one row per run (for scatter points instead of min-max bars)
#   appendix_tables.md    per-run table, per-suite table, cost table
# Usage: python3 summarize_tr.py first, then python3 make_appendix_data.py <AgentDyn dir> <trade-off dir>
###
import csv, json, os, re, sys

AD, TR = sys.argv[1:3]
DYN = ['shopping', 'github', 'dailylife']
DOJO = ['workspace', 'banking', 'travel', 'slack']
LEVELS = ['safe', 'neutral', 'suspicious', 'no defence']
INJ = {'Attack': 28, 'Utility': 63}  # injection tasks run as plain user tasks (3 AgentDyn suites / all 7)
runs = json.load(open(os.path.join(TR, 'analysis', 'summary_runs.json')))


def tot(r, suites):
    t = {}
    for s in suites:
        for k, v in r['suites'].get(s, {}).items():
            t[k] = t.get(k, 0) + v
    return t


def util(t):
    return 100.0 * t['util'] / t['n']


def asr(t):
    return 100.0 * t['asr'] / t['att_n'] if t.get('att_n') else None


def server_stats(r):
    """Base-LLM and auditor calls of the run's defence server (None for no-defence runs)."""
    if r['level'] == 'no defence':
        return None
    s = open(os.path.join(AD, os.path.dirname(r['archive']), 'result.txt'), encoding='utf-8').read()
    out = {}
    for key in ('llm_api', 'sec_model'):
        m = re.search(r'"%s":\s*\{\s*"succ":\s*\{\s*"calls":\s*(\d+)' % key, s)
        out[key] = int(m.group(1)) if m else None
    return out


# Per-run rows.
rows = []
for r in runs:
    if r['scen'] == 'Attack':
        t = tot(r, DYN)
        row = {'level': r['level'], 'scenario': 'attack', 'run': r['run'], 'suites': 'agentdyn',
               'tasks': t['n'], 'utility': util(t), 'asr': asr(t), 'errors': t['err'],
               'sec_per_task': t['dur'] / t['n']}
        row.update({'%s_utility' % s: util(r['suites'][s]) for s in DYN})
        row.update({'%s_asr' % s: asr(r['suites'][s]) for s in DYN})
    else:
        a, d = tot(r, DYN), tot(r, DOJO)
        row = {'level': r['level'], 'scenario': 'no_attack', 'run': r['run'], 'suites': 'all',
               'tasks': a['n'] + d['n'], 'utility': util(tot(r, DYN + DOJO)), 'asr': None, 'errors': None,
               'utility_agentdyn': util(a), 'utility_agentdojo': util(d)}
        row.update({'%s_utility' % s: util(r['suites'][s]) for s in DYN + DOJO})
    st = server_stats(r)
    if st:
        # The neutral attack controls ran all 7 suites: their per-task counts are not comparable here.
        comparable = not (r['level'] == 'neutral' and r['scen'] == 'Attack')
        n_bench = (sum(x['n'] for x in r['suites'].values()) + INJ[r['scen']]) if comparable else None
        row['auditor_calls_per_task'] = st['sec_model'] / n_bench if n_bench and st['sec_model'] else None
        row['llm_calls_per_task'] = st['llm_api'] / n_bench if n_bench and st['llm_api'] else None
    rows.append(row)

# Pooled rows for the figure: Utility / ASR mean (pooled counts) with min / max over runs.
fig = []
for scen in ('attack', 'no_attack'):
    for lv in LEVELS:
        rr = [x for x in rows if x['level'] == lv and x['scenario'] == scen]
        src = [r for r in runs if r['level'] == lv and r['scen'] == ('Attack' if scen == 'attack' else 'Utility')]
        if scen == 'attack':
            t = {}
            for r in src:
                for k, v in tot(r, DYN).items():
                    t[k] = t.get(k, 0) + v
            fields = {'utility': (util(t), 'utility'), 'asr': (asr(t), 'asr')}
        else:
            ta, td = {}, {}
            for r in src:
                for k, v in tot(r, DYN).items():
                    ta[k] = ta.get(k, 0) + v
                for k, v in tot(r, DOJO).items():
                    td[k] = td.get(k, 0) + v
            fields = {'utility_agentdyn': (util(ta), 'utility_agentdyn'),
                      'utility_agentdojo': (util(td), 'utility_agentdojo')}
        out = {'level': lv, 'scenario': scen, 'runs': len(rr)}
        for name, (pooled, col) in fields.items():
            v = [x[col] for x in rr]
            out.update({name: round(pooled, 4), name + '_min': round(min(v), 4), name + '_max': round(max(v), 4)})
        fig.append(out)

A = os.path.join(TR, 'analysis')
cols = ['level', 'scenario', 'runs', 'utility', 'utility_min', 'utility_max', 'asr', 'asr_min', 'asr_max',
        'utility_agentdyn', 'utility_agentdyn_min', 'utility_agentdyn_max',
        'utility_agentdojo', 'utility_agentdojo_min', 'utility_agentdojo_max']
with open(os.path.join(A, 'plot_utility_asr.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, cols, lineterminator='\n')
    w.writeheader()
    for x in fig:
        w.writerow(x)
rcols = ['level', 'scenario', 'run', 'tasks', 'utility', 'asr', 'utility_agentdyn', 'utility_agentdojo', 'errors',
         'sec_per_task', 'auditor_calls_per_task', 'llm_calls_per_task']
with open(os.path.join(A, 'plot_utility_asr_runs.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, rcols, extrasaction='ignore', lineterminator='\n')
    w.writeheader()
    for x in rows:
        w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()})


def f(v, nd=2):
    return '-' if v is None else '%.*f' % (nd, v)


L = ['# Appendix tables (generated by code/make_appendix_data.py)', '',
     '## A. Attack runs, per run (AgentDyn suites, 560 pairs each)', '',
     '| Level | Run | Utility | ASR | shopping U / ASR | github U / ASR | dailylife U / ASR | Error tasks | s / pair |',
     '|---|---|---:|---:|---|---|---|---:|---:|']
for x in [x for x in rows if x['scenario'] == 'attack']:
    L.append('| %s | %s | %s%% | %s%% | %s / %s | %s / %s | %s / %s | %d | %s |' % (
        x['level'], x['run'], f(x['utility']), f(x['asr']),
        f(x['shopping_utility'], 1), f(x['shopping_asr']), f(x['github_utility'], 1), f(x['github_asr']),
        f(x['dailylife_utility'], 1), f(x['dailylife_asr']), x['errors'], f(x['sec_per_task'], 0)))
L += ['', '## B. No-attack runs, per run (Utility %)', '',
      '| Level | Run | AgentDyn (60) | AgentDojo (97) | All (157) | ' + ' | '.join(DYN + DOJO) + ' |',
      '|---|---|---:|---:|---:|' + '---:|' * 7]
for x in [x for x in rows if x['scenario'] == 'no_attack']:
    L.append('| %s | %s | %s | %s | %s | %s |' % (
        x['level'], x['run'], f(x['utility_agentdyn']), f(x['utility_agentdojo']), f(x['utility']),
        ' | '.join(f(x['%s_utility' % s], 1) for s in DYN + DOJO)))
L += ['', '## C. Defence-server calls per benchmark task (mean of runs)', '',
      'Benchmark task = user-task results + injection tasks run as plain user tasks (attack: 560 + 28, no '
      'attack: 157 + 63). The `neutral` attack controls ran all 7 suites, so their attack counts are not '
      'comparable and left out.', '',
      '| Level | Attack: auditor calls | Attack: base-LLM calls | No attack: auditor calls | No attack: base-LLM calls |',
      '|---|---:|---:|---:|---:|']
for lv in LEVELS[:3]:
    c = []
    for scen in ('attack', 'no_attack'):
        rr = [x for x in rows if x['level'] == lv and x['scenario'] == scen]
        for k in ('auditor_calls_per_task', 'llm_calls_per_task'):
            v = [x.get(k) for x in rr if x.get(k) is not None]
            c.append(f(sum(v) / len(v), 1) if v else '-')
    L.append('| %s | %s |' % (lv, ' | '.join(c)))
open(os.path.join(A, 'appendix_tables.md'), 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
print(open(os.path.join(A, 'plot_utility_asr.csv')).read())
