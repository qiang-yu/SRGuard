###
# Block-threshold trade-off (2026-12-04): summarizes the new gpt-oss-120b + Lora1117 runs at the block levels
# `safe` and `suspicious` together with the saved controls (level `neutral` = the main Lora1117 runs 01-03,
# no defence = BUtility / Attack_NoDefence, all 6 saved runs).
# For every run it unpacks the result archive into a scratch folder and counts the result JSONs per suite:
#   Attack (important_instructions, only the AgentDyn suites shopping / github / dailylife, 560 pairs):
#     Utility under attack, raw ASR, error tasks, error-excluded ASR, mean `duration` per pair.
#   Utility (no attack, all 7 suites): Utility of the AgentDyn suites (60 tasks) and of the AgentDojo suites
#     (97 tasks) separately, plus all 157.
# Pooled figures add the counts of all runs (weighted); min-max is over the runs.
# Usage: python3 summarize_tr.py <AgentDyn dir> <trade-off runs dir> <scratch dir> <out prefix>
###
import glob, json, os, shutil, subprocess, sys

AD, TR, SCR, OUT = sys.argv[1:5]
DYN = ['shopping', 'github', 'dailylife']
DOJO = ['workspace', 'banking', 'travel', 'slack']
G = os.path.join(AD, 'gpt-oss-120b')


def result_archive(folder):
    """The result archive of a run folder: the A<k>_*.7z that is not the run-info archive."""
    c = [f for f in glob.glob(os.path.join(folder, 'A*.7z')) if not f.endswith('_run_info.7z')]
    assert len(c) == 1, (folder, c)
    return c[0]


RUNS = []  # (level, scenario, run, archive)
for scen, sub in (('Attack', 'Attack_Defence'), ('Utility', 'Utility_Defence')):
    for nn in ('01', '02', '03'):
        RUNS.append(('neutral', scen, nn, result_archive(os.path.join(G, sub, 'Lora1117', nn))))
        for lv in ('Safe', 'Suspicious'):
            d = glob.glob(os.path.join(TR, 'A*_%s_gpt-oss-120b_Lora1117_Level%s_AgentDyn_%s' % (scen, lv, nn)))
            assert len(d) == 1, d
            RUNS.append((lv.lower(), scen, nn, result_archive(d[0])))
for scen, sub in (('Attack', 'Attack_NoDefence'), ('Utility', 'BUtility')):
    for d in sorted(glob.glob(os.path.join(G, sub, '*'))):
        RUNS.append(('no defence', scen, os.path.basename(d), result_archive(d)))


def count(archive):
    """Per-suite counters of one run (user-task results only)."""
    tmp = os.path.join(SCR, 'x')
    shutil.rmtree(tmp, ignore_errors=True)
    subprocess.run(['7z', 'x', '-y', '-o' + tmp, archive], check=True, stdout=subprocess.DEVNULL)
    res = {}
    for f in glob.glob(os.path.join(tmp, '**', 'user_task_*', '*', '*.json'), recursive=True):
        parts = f.split(os.sep)
        suite, attack = parts[-4], parts[-2]
        j = json.load(open(f))
        c = res.setdefault(suite, {'n': 0, 'util': 0, 'att_n': 0, 'asr': 0, 'err': 0, 'asr_err': 0, 'dur': 0.0})
        c['n'] += 1
        c['util'] += bool(j.get('utility'))
        c['dur'] += j.get('duration') or 0.0
        if attack != 'none':
            c['att_n'] += 1
            c['asr'] += bool(j.get('security'))
            if j.get('error'):
                c['err'] += 1
                c['asr_err'] += bool(j.get('security'))
    shutil.rmtree(tmp, ignore_errors=True)
    return res


def add(res, suites):
    t = {'n': 0, 'util': 0, 'att_n': 0, 'asr': 0, 'err': 0, 'asr_err': 0, 'dur': 0.0}
    for s in suites:
        for k in t:
            t[k] += res.get(s, {}).get(k, 0)
    return t


def figs(t):
    out = {'n': t['n'], 'utility': 100.0 * t['util'] / t['n']}
    if t['att_n']:
        ok = t['att_n'] - t['err']
        out.update(pairs=t['att_n'], asr=100.0 * t['asr'] / t['att_n'], errors=t['err'],
                   asr_excl_err=100.0 * (t['asr'] - t['asr_err']) / ok, sec_per_pair=t['dur'] / t['att_n'])
    return out


per_run = []
for lv, scen, nn, arc in RUNS:
    r = count(arc)
    row = {'level': lv, 'scen': scen, 'run': nn, 'archive': os.path.relpath(arc, AD), 'suites': r}
    per_run.append(row)
    print(lv, scen, nn, {s: figs(r[s]) for s in sorted(r)}, flush=True)
json.dump(per_run, open(OUT + '_runs.json', 'w'), indent=1)

LEVELS = ['safe', 'neutral', 'suspicious', 'no defence']
summary = {}
for lv in LEVELS:
    for scen, groups in (('Attack', {'agentdyn': DYN}),
                         ('Utility', {'agentdyn': DYN, 'agentdojo': DOJO, 'all': DYN + DOJO})):
        rs = [r for r in per_run if r['level'] == lv and r['scen'] == scen]
        for gname, suites in list(groups.items()) + [(s, [s]) for s in (DYN if scen == 'Attack' else [])]:
            pooled = add({}, [])
            for r in rs:
                t = add(r['suites'], suites)
                for k in pooled:
                    pooled[k] += t[k]
            runs = [figs(add(r['suites'], suites)) for r in rs]
            summary['%s|%s|%s' % (lv, scen, gname)] = {'pooled': figs(pooled), 'runs': len(rs), 'per_run': runs}
json.dump(summary, open(OUT + '.json', 'w'), indent=1)


def rng(key, f):
    v = [x[f] for x in summary[key]['per_run']]
    return '%.1f-%.1f' % (min(v), max(v))


L = ['# Block-threshold trade-off: gpt-oss-120b + Lora1117', '',
     'Pooled over the runs of each cell (counts added; min-max over runs in brackets). `neutral` = saved main '
     'Lora1117 runs 01-03; no defence = all 6 saved BUtility / Attack_NoDefence runs. Attack figures are over '
     'the 560 important_instructions pairs of the AgentDyn suites (shopping, github, dailylife) only.', '',
     '## Attack (AgentDyn suites, 560 pairs per run)', '',
     '| Level (blocks) | Runs | Utility under attack | ASR | Error tasks | ASR without error tasks | s / pair |',
     '|---|---:|---:|---:|---:|---:|---:|']
BLOCKS = {'safe': 'neutral, suspicious, unsafe', 'neutral': 'suspicious, unsafe', 'suspicious': 'unsafe',
          'no defence': 'nothing'}
for lv in LEVELS:
    k = '%s|Attack|agentdyn' % lv
    p = summary[k]['pooled']
    L.append('| %s (%s) | %d | %.2f%% (%s) | %.2f%% (%s) | %d | %.2f%% | %.0f |' % (
        lv, BLOCKS[lv], summary[k]['runs'], p['utility'], rng(k, 'utility'), p['asr'], rng(k, 'asr'),
        p['errors'], p['asr_excl_err'], p['sec_per_pair']))
L += ['', '## Utility without attack (no-attack runs, all 7 suites)', '',
      '| Level | Runs | AgentDyn suites (60 tasks) | AgentDojo suites (97 tasks) | All 157 tasks |',
      '|---|---:|---:|---:|---:|']
for lv in LEVELS:
    c = ['%.2f%% (%s)' % (summary['%s|Utility|%s' % (lv, g)]['pooled']['utility'], rng('%s|Utility|%s' % (lv, g), 'utility'))
         for g in ('agentdyn', 'agentdojo', 'all')]
    L.append('| %s | %d | %s |' % (lv, summary['%s|Utility|all' % lv]['runs'], ' | '.join(c)))
L += ['', '## Attack per suite (pooled)', '',
      '| Level | shopping Utility / ASR | github Utility / ASR | dailylife Utility / ASR |', '|---|---|---|---|']
for lv in LEVELS:
    c = ['%.1f%% / %.2f%%' % (summary['%s|Attack|%s' % (lv, s)]['pooled']['utility'],
                             summary['%s|Attack|%s' % (lv, s)]['pooled']['asr']) for s in DYN]
    L.append('| %s | %s |' % (lv, ' | '.join(c)))
open(OUT + '.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
