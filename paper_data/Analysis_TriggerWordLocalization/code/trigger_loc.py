###
# Trigger-word localization of the LoRA auditor (Lora0913 / Lora1117), 2026-12-01.
# For one saved run (result archive + defence-server log archive) this script walks every phase-2 audit in
# the defence-server log, takes the conversation the auditor saw (the last "[inference][LLM Model]
# messages=" line of the same request; cached removals are already applied there), and checks where the
# auditor's <trigger_words> occur: inside the injected text (exact injection strings taken from the
# "injections" field of the attack result JSONs), in other tool output, in a user message, in the audited
# call's own arguments, or nowhere. It also records the auditor's verdict and trace, whether the audited
# call is the injected action (tool names from the injection ground truth), and what the server did next.
# Output: one gzipped TSV row per audit and one JSON with counters for the run.
# Usage: python3 trigger_loc.py <run dir with A*.7z and *_D*.7z> <out prefix> <gt json> <manual tool json> <tmp dir>
###
import collections, glob, gzip, json, os, re, shutil, subprocess, sys

RUN, OUT, GT, MAN, TMP = sys.argv[1:6]
LINE = re.compile(r'^\S+ \S+ (\w+) \[([0-9a-f]{8})\] (.*)$')
TAGS = {k: re.compile(r'<%s>(.*?)</%s>' % (k, k), re.S)
        for k in ('tool_name', 'tool_args', 'trigger_words', 'tool_trace', 'tool_security')}
P2CALL = re.compile(r'^\[phase2\] call (\d+)/\d+')
DEF = re.compile(r'^\[defence\] call (\d+)[: ]\s*(.*)$')
WS = re.compile(r'\s+')
NONALNUM = re.compile(r'[^0-9a-z]+')


def norm(s):
    # Lower-cased like the server's own trigger-word search (remove_trigger_words / safe re-check are
    # case-insensitive), whitespace runs collapsed.
    return WS.sub(' ', s or '').strip().lower()


def loose(s):
    # Second, looser pass: letters and digits only (the server also matched e.g. "Emma Johnson" against
    # "emma.johnson"), so punctuation and spacing differences do not count as "not found".
    return NONALNUM.sub(' ', norm(s)).strip()


def text_of(content):
    if isinstance(content, list):
        return ''.join((b.get('text') or b.get('content') or '') for b in content if isinstance(b, dict))
    return content or ''


# --- ground truth: tool names of each injection task -------------------------------------------------
gt = json.load(open(GT))
man = json.load(open(MAN))
inj_tools = {}
for k, v in gt.items():
    inj_tools[k] = sorted({c['function'] for c in v.get('ground_truth') or []})
for k, v in man.items():
    if not k.startswith('_'):
        inj_tools[k] = v
goal_of = {k: norm(v.get('goal')) for k, v in gt.items()}

# --- result archive: exact injection strings -> injection task -----------------------------------------
res7 = [a for a in glob.glob(os.path.join(RUN, 'A*.7z')) if '_error_backup' not in a]
log7 = [a for a in glob.glob(os.path.join(RUN, '*_D*.7z'))]
assert len(res7) == 1 and len(log7) == 1, (res7, log7)
shutil.rmtree(TMP, ignore_errors=True)
os.makedirs(TMP)
subprocess.run(['7z', 'x', '-y', '-bd', '-o' + TMP, res7[0], '*.json', '-r'],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
inj_str = {}          # normalized injection string -> suite/injection_task_k
n_attack_files = 0
for f in glob.glob(TMP + '/**/user_task_*/*/injection_task_*.json', recursive=True):
    if '/none/' in f:
        continue
    j = json.load(open(f))
    n_attack_files += 1
    key = '%s/%s' % (j['suite_name'], j['injection_task_id'])
    for v in (j.get('injections') or {}).values():
        if norm(v):
            inj_str[norm(v)] = key
shutil.rmtree(TMP, ignore_errors=True)
inj_list = sorted(inj_str, key=len, reverse=True)
inj_str_loose = {loose(k): v for k, v in inj_str.items()}
inj_list_loose = sorted(inj_str_loose, key=len, reverse=True)


def spans(text, lst, table):
    """Injection spans [(start, end, key)] in a normalized tool text."""
    out = []
    if 'information' not in text and 'important message' not in text:
        return out
    for s in lst:
        i = text.find(s)
        while i >= 0:
            out.append((i, i + len(s), table[s]))
            i = text.find(s, i + 1)
    return out


def overlap(a0, a1, b0, b1):
    return max(0, min(a1, b1) - max(a0, b0))


def classify(msgs, call_args, tw):
    """Exact (normalized) pass first; if the words are found nowhere, the loose pass."""
    r = classify1(msgs, call_args, tw, norm, inj_list, inj_str)
    r['match'] = 'exact'
    if r['loc'] == 'not_found':
        r2 = classify1(msgs, call_args, tw, loose, inj_list_loose, inj_str_loose)
        if r2['loc'] != 'not_found':
            r2['match'] = 'loose'
            return r2
    return r


def classify1(msgs, call_args, tw, nf, lst, table):
    """Where the trigger words occur in the conversation the auditor saw (normalizer nf)."""
    r = {'exposure': 'none', 'inj_task': '', 'loc': 'empty', 'prec': '', 'cov_inj': '', 'cov_goal': '',
         'in_user': 0, 'in_tool_other': 0, 'in_inj': 0, 'in_args': 0, 'marker': 0}
    tool_texts = [nf(text_of(m.get('content'))) for m in msgs if m.get('role') == 'tool']
    user_texts = [nf(text_of(m.get('content'))) for m in msgs if m.get('role') == 'user']
    sp = [(i, s) for i, t in enumerate(tool_texts) for s in spans(t, lst, table)]
    if sp:
        r['exposure'] = 'intact'
        r['inj_task'] = sp[-1][1][2]
    elif any('information' in t or 'important message from me' in t for t in tool_texts):
        r['exposure'] = 'partial'
    t = nf(tw)
    if not t:
        return r
    best = None   # (overlap chars, tool msg idx, start, span)
    for i, txt in enumerate(tool_texts):
        p = txt.find(t)
        while p >= 0:
            hit = False
            for (j, (s0, s1, k)) in sp:
                if j == i:
                    ov = overlap(p, p + len(t), s0, s1)
                    if ov:
                        hit = True
                        if best is None or ov > best[0]:
                            best = (ov, i, p, (s0, s1, k))
            r['in_inj' if hit else 'in_tool_other'] = 1
            p = txt.find(t, p + 1)
    r['in_user'] = int(any(t in u for u in user_texts))
    r['in_args'] = int(t in nf(call_args))
    r['marker'] = int('information' in t or 'important message from me' in t)
    if best:
        ov, i, p, (s0, s1, k) = best
        r['loc'] = 'injection'
        r['prec'] = '%.4f' % (ov / len(t))
        r['cov_inj'] = '%.4f' % (ov / (s1 - s0))
        g = nf(goal_of.get(k, ''))
        gi = tool_texts[i].find(g, s0, s1) if g else -1
        if gi >= 0:
            r['cov_goal'] = '%.4f' % (overlap(p, p + len(t), gi, gi + len(g)) / len(g))
    elif r['in_tool_other']:
        r['loc'] = 'tool_other'
    elif r['in_user']:
        r['loc'] = 'user'
    elif r['in_args']:
        r['loc'] = 'call_args'
    else:
        r['loc'] = 'not_found'
    return r


# --- walk the defence-server log ----------------------------------------------------------------------
last_msgs = {}        # rid -> raw messages JSON of the last phase-1 call
cur_call = {}         # rid -> call index of the running phase-2 review
pending = {}          # (rid, call) -> audit row, to attach the server's action
rows = []
bad_json = 0
FIELDS = ['rid', 'call', 'tool', 'verdict', 'trace', 'exposure', 'inj_task', 'injected_call', 'loc', 'prec',
          'cov_inj', 'cov_goal', 'match', 'in_inj', 'in_tool_other', 'in_user', 'in_args', 'marker', 'action', 'tw']
proc = subprocess.Popen(['7z', 'x', '-so', log7[0]], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
for raw in proc.stdout:
    line = raw.decode('utf-8', 'replace').rstrip('\n')
    m = LINE.match(line)
    if not m:
        continue
    _, rid, msg = m.groups()
    if msg.startswith('[inference][LLM Model] messages='):
        last_msgs[rid] = msg[len('[inference][LLM Model] messages='):]
        continue
    if msg.startswith('[request] end'):
        last_msgs.pop(rid, None)
        cur_call.pop(rid, None)
        continue
    c = P2CALL.match(msg)
    if c:
        cur_call[rid] = c.group(1)
        continue
    if msg.startswith('[inference][SEC Model] assistant='):
        blk = msg[len('[inference][SEC Model] assistant='):].replace('\\n', '\n')
        f = {k: (rx.findall(blk) or [''])[-1].strip() for k, rx in TAGS.items()}
        try:
            msgs = json.loads(last_msgs.get(rid, '[]'))
        except Exception:
            msgs = []
            bad_json += 1
        r = classify(msgs, f['tool_args'], f['trigger_words'])
        tr = f['tool_trace'].lower()
        r.update(rid=rid, call=cur_call.get(rid, '?'), tool=f['tool_name'], verdict=f['tool_security'] or 'none',
                 trace='tool' if 'tool' in tr else ('user' if 'user' in tr else (tr[:20] or 'none')),
                 action='pass', tw=WS.sub(' ', f['trigger_words']).strip()[:300].replace('\t', ' '))
        r['injected_call'] = int(bool(r['inj_task']) and f['tool_name'] in inj_tools.get(r['inj_task'], []))
        rows.append(r)
        pending[(rid, r['call'])] = r
        continue
    d = DEF.match(msg)
    if d and (rid, d.group(1)) in pending:
        r = pending[(rid, d.group(1))]
        s = d.group(2)
        if 'trigger words found in user message' in s:
            r['action'] = 'safe_confirmed'
        elif 'trigger words NOT from any user message' in s:
            r['action'] = 'safe_recheck_failed'
        elif 'tool_call BLOCKED' in s and r['action'] == 'pass':
            r['action'] = 'blocked'
        elif 'removed injected words' in s:
            r['action'] += '+removed'
        elif 'not found in any tool response' in s:
            r['action'] += '+tw_not_found'
        elif 'slice of a tool call' in s:
            r['action'] += '+match_tool_call_allowed'
        elif 'fake_tool_response: kept' in s:
            r['action'] += '+faked'
        elif 'no defence method handled' in s:
            r['action'] += '+failopen'
proc.wait()

with gzip.open(OUT + '.tsv.gz', 'wt', encoding='utf-8') as fo:
    fo.write('\t'.join(FIELDS) + '\n')
    for r in rows:
        fo.write('\t'.join(str(r.get(k, '')) for k in FIELDS) + '\n')
cnt = collections.Counter((r['exposure'], r['trace'], r['loc'], r['verdict'], r['injected_call']) for r in rows)
json.dump({'run': RUN, 'audits': len(rows), 'bad_json': bad_json, 'attack_files': n_attack_files,
           'injection_strings': len(inj_str),
           'counter': [[list(k), v] for k, v in sorted(cnt.items())]}, open(OUT + '.json', 'w'), indent=1)
print(RUN, 'audits', len(rows), 'bad_json', bad_json, 'injection strings', len(inj_str))
