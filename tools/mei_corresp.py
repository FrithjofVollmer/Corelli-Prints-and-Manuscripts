#!/usr/bin/env python3
"""Link a part MEI with the corresponding staff of a synthetic score MEI via reciprocal @corresp.

Usage:
    python3 tools/mei_corresp.py PART SCORE --part-staff 1 --score-staff 2          # dry run, report only
    python3 tools/mei_corresp.py PART SCORE --part-staff 1 --score-staff 2 --write  # write both files
    python3 tools/mei_corresp.py PART SCORE --score-staff 2 --remove                # delete the links between both files

How elements are matched:
  * note/rest/chord/multiRest: global sequence alignment over the whole staff (not measure by measure,
    because parts use multiRests and the closing movements contain measures without @n).
    A multiRest num="k" is linked to the next k rests of the score; a part rest following a multiRest
    that has no own counterpart shares the last of these score rests.
  * accid/artic/chord members: by order within matched events.
  * measure/staff/layer/beam/tuplet/ligature: derived from the matched events (a part measure holding a
    multiRest therefore points to several score measures).
  * control events (slur, tie, trill, fermata, dynam, dir, tempo, ...): same element name, startid/endid
    mapped through the event matching; tstamp-based ones by element name within the matched measure.
  * staffDef (+ clef, instrDef, ...) and scoreDef (by order, if their mensural/meter attributes agree).
Not linked: sb, pb, annot, pgHead, rend, header elements.

Writing is textual (only a corresp attribute is inserted/updated), so formatting is preserved.
Existing @corresp entries pointing to the respective other file are replaced; entries pointing to .mei files
that no longer exist (e.g. after renaming) are dropped; all other entries are kept.
Requires lxml.
"""
import argparse, difflib, os, re, sys, urllib.parse
from collections import Counter, defaultdict
from lxml import etree

X = '{http://www.w3.org/XML/1998/namespace}id'
def ln(e): return etree.QName(e).localname
def iid(e): return e.get(X)

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('part'); ap.add_argument('score')
ap.add_argument('--part-staff', default='1'); ap.add_argument('--score-staff', required=True)
ap.add_argument('--write', action='store_true')
ap.add_argument('--remove', action='store_true', help='remove all @corresp links between PART and SCORE (and stale ones)')
args = ap.parse_args()
PART, SCORE, PSTAFF, SSTAFF = args.part, args.score, args.part_staff, args.score_staff

tp, ts = etree.parse(PART), etree.parse(SCORE)
pid = {iid(e): e for e in tp.iter() if isinstance(e.tag, str) and iid(e)}
sid = {iid(e): e for e in ts.iter() if isinstance(e.tag, str) and iid(e)}

M = defaultdict(list)          # part id -> [score ids]
missing = []                   # matched elements without xml:id
report = []
def link(a, b):
    if a is None or b is None: return
    if not iid(a) or not iid(b):
        missing.append(f'{ln(a)} {iid(a) or "(no id, part)"} <-> {ln(b)} {iid(b) or "(no id, score)"}')
        return
    if iid(b) not in M[iid(a)]: M[iid(a)].append(iid(b))

def staff_of(m, n):
    for s in m:
        if isinstance(s.tag, str) and ln(s) == 'staff' and s.get('n') == n:
            return s
def anc(el, name):
    while el is not None and (not isinstance(el.tag, str) or ln(el) != name): el = el.getparent()
    return el

EV = ('note', 'rest', 'chord', 'mRest', 'multiRest')
def events(t, n):
    out = []
    for m in t.iter('{*}measure'):
        s = staff_of(m, n)
        if s is None: continue
        out += [el for el in s.iter() if isinstance(el.tag, str) and ln(el) in EV
                and not (ln(el) == 'note' and ln(el.getparent()) == 'chord')]
    return out
def key(el): return (ln(el), el.get('pname'), el.get('oct'), el.get('dur'))
def mn(el):
    m = anc(el, 'measure'); return m.get('n') if m is not None else None
def desc(el): return f'{ln(el)} {iid(el) or "(no id)"} m.{mn(el)} {el.get("pname") or ""}{el.get("oct") or ""} {el.get("dur") or ""}'.strip()

# --- events
pe, se = events(tp, PSTAFF), events(ts, SSTAFF)
a, b = [key(e) for e in pe], [key(e) for e in se]
for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
    if op == 'equal':
        for x, y in zip(pe[i1:i2], se[j1:j2]): link(x, y)
        continue
    rest, last = list(se[j1:j2]), None
    for x in pe[i1:i2]:
        if ln(x) == 'multiRest':
            k = int(x.get('num') or 1)
            run = rest[:k]
            if not all(ln(y) in ('rest', 'mRest') for y in run) or len(run) < k:
                report.append(f'multiRest {iid(x)} (num={k}, m.{mn(x)}): score has {[desc(y) for y in run]}')
            for y in run: link(x, y)
            last = run[-1] if run else None
            rest = rest[k:]
        elif rest and ln(x) == ln(rest[0]):
            link(x, rest[0]); report.append(f'DIFFERING values, linked by position: part {desc(x)} <-> score {desc(rest[0])}')
            rest = rest[1:]
        elif last is not None and ln(x) == ln(last) == 'rest':
            link(x, last); report.append(f'part {desc(x)} shares score {desc(last)} with the preceding multiRest')
        else:
            report.append(f'UNMATCHED part {desc(x)}')
    for y in rest: report.append(f'UNMATCHED score {desc(y)}')

# --- children of matched events
for p_id, s_ids in list(M.items()):
    x = pid[p_id]
    if ln(x) not in ('note', 'chord') or len(s_ids) != 1: continue
    y = sid[s_ids[0]]
    for tag in ('note', 'accid', 'artic'):
        xs = [c for c in x if isinstance(c.tag, str) and ln(c) == tag]
        ys = [c for c in y if isinstance(c.tag, str) and ln(c) == tag]
        if len(xs) == len(ys):
            for c, d in zip(xs, ys): link(c, d)
        else:
            for c in xs:
                cand = [d for d in ys if (d.get('accid'), d.get('accid.ges')) == (c.get('accid'), c.get('accid.ges'))]
                if cand: link(c, cand[0])
                else: report.append(f'UNMATCHED {tag} {iid(c)} in part {desc(x)} (score {desc(y)})')

# --- containers
CONT = ('layer', 'staff', 'measure', 'beam', 'tuplet', 'ligature')
for x in pe:
    for y_id in M.get(iid(x), []):
        y = sid[y_id]
        for c in CONT:
            px, py = anc(x.getparent(), c), anc(y.getparent(), c)
            if px is not None and py is not None: link(px, py)

# --- control events
CTRL_REPORT = ('slur', 'tie', 'trill', 'fermata', 'dynam', 'dir', 'tempo', 'hairpin', 'mordent', 'turn', 'phrase', 'breath')
def ctrl(t, staff_ids, n, every=False):
    out = []
    for m in t.iter('{*}measure'):
        for c in m:
            if not isinstance(c.tag, str) or ln(c) in ('staff', 'sb', 'pb', 'annot'): continue
            st = (c.get('startid') or '').lstrip('#')
            if every or c.get('staff') == n or st in staff_ids or ln(c) == 'tempo':
                out.append((m, c))
    return out
s_staff_ids = set()
for m in ts.iter('{*}measure'):
    s = staff_of(m, SSTAFF)
    if s is not None: s_staff_ids |= {iid(e) for e in s.iter() if isinstance(e.tag, str) and iid(e)}
pc, sc = ctrl(tp, set(pid), PSTAFF, every=True), ctrl(ts, s_staff_ids, SSTAFF)
used = set()
def ref(e, att): return (e.get(att) or '').lstrip('#')
for m, c in pc:
    st, en = ref(c, 'startid'), ref(c, 'endid')
    cands = [d for _, d in sc if ln(d) == ln(c) and id(d) not in used]
    hit = []
    if st:
        hit = [d for d in cands if ref(d, 'startid') in M.get(st, []) and (not en or ref(d, 'endid') in M.get(en, []))]
        if not hit and en:
            hit = [d for d in cands if ref(d, 'startid') in M.get(st, [])]
            if hit: report.append(f'{ln(c)} {iid(c)} m.{m.get("n")}: endid differs from score {iid(hit[0])}')
    if not hit:
        sm = M.get(iid(m), [])
        hit = [d for mm, d in sc if ln(d) == ln(c) and id(d) not in used and iid(mm) in sm]
    if hit:
        link(c, hit[0]); used.add(id(hit[0]))
    else:
        report.append(f'UNMATCHED part control event {ln(c)} {iid(c)} m.{m.get("n")} startid={st}')
for mm, d in sc:
    if id(d) not in used and ln(d) in CTRL_REPORT:
        report.append(f'score control event without part counterpart: {ln(d)} {iid(d)} m.{mm.get("n")}')

# --- staffDef, scoreDef
psd = [e for e in tp.iter('{*}staffDef') if e.get('n') == PSTAFF]
ssd = [e for e in ts.iter('{*}staffDef') if e.get('n') == SSTAFF]
for x, y in zip(psd, ssd):
    link(x, y)
    for tag in ('clef', 'instrDef', 'keySig', 'meterSig', 'mensur'):
        cx = [c for c in x if isinstance(c.tag, str) and ln(c) == tag]
        cy = [c for c in y if isinstance(c.tag, str) and ln(c) == tag]
        if len(cx) == len(cy):
            for c, d in zip(cx, cy): link(c, d)
pS, sS = list(tp.iter('{*}scoreDef')), list(ts.iter('{*}scoreDef'))
ATTR = ('mensur.sign', 'mensur.slash', 'meter.count', 'meter.unit', 'meter.sym', 'proport.num',
        'proport.numbase', 'tempus', 'prolatio', 'keysig')
if len(pS) == len(sS):
    for i, (x, y) in enumerate(zip(pS, sS)):
        if i == 0 or all(x.get(k) == y.get(k) for k in ATTR): link(x, y)
        else: report.append(f'scoreDef {iid(x)} vs {iid(y)}: attributes differ, not linked')
else:
    report.append(f'scoreDef counts differ ({len(pS)} vs {len(sS)}), not linked')

# --- report
inv = defaultdict(list)
for k, vs in M.items():
    for v in vs: inv[v].append(k)
eq = sum(1 for op in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes() if op[0] == 'equal' for _ in range(op[2] - op[1]))
print(f'events: part {len(a)}, score {len(b)}, identical {eq}')
print('part elements linked:', len(M), dict(Counter(ln(pid[k]) for k in M).most_common()))
print('score elements linked:', len(inv))
unl = Counter(ln(e) for e in pid.values() if iid(e) not in M and anc(e, 'music') is not None)
print('part elements with id NOT linked:', dict(unl.most_common()))
if missing:
    print(f'MISSING xml:id ({len(missing)}), not linked:'); [print('  ' + s) for s in missing]
if report:
    print(f'NOTES ({len(report)}):'); [print('  ' + s) for s in report]

# --- write
def uri(src, dst):
    rel = os.path.relpath(os.path.abspath(dst), os.path.dirname(os.path.abspath(src)))
    return urllib.parse.quote(rel)
def stale(src, v):
    f = v.split('#', 1)[0]
    if not f.endswith('.mei'): return False
    return not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(src)), urllib.parse.unquote(f)))
def apply(path, mapping, other):
    txt = open(path, encoding='utf-8').read()
    base = uri(path, other)
    def update(tag_txt, new_vals):
        mo = re.search(r'\scorresp="([^"]*)"', tag_txt)
        old = mo.group(1).split() if mo else []
        vals = [v for v in old if not v.startswith(base + '#') and not stale(path, v)] + new_vals
        if mo:
            if not vals: return tag_txt[:mo.start()] + tag_txt[mo.end():]
            return tag_txt[:mo.start()] + f' corresp="{" ".join(vals)}"' + tag_txt[mo.end():]
        if not vals: return tag_txt
        end = re.search(r'\s*/?>$', tag_txt)
        return tag_txt[:end.start()] + f' corresp="{" ".join(vals)}"' + tag_txt[end.start():]
    # every start tag carrying an xml:id: update corresp (also removes stale links to `other`)
    def repl(mo):
        tag = mo.group(0)
        i = re.search(r'\sxml:id="([^"]+)"', tag).group(1)
        new_vals = [f'{base}#{v}' for v in mapping.get(i, [])]
        cur = re.search(r'\scorresp="([^"]*)"', tag)
        has_stale = cur is not None and any(stale(path, v) for v in cur.group(1).split())
        if not new_vals and f'{base}#' not in tag and not has_stale: return tag
        return update(tag, new_vals)
    txt2 = re.sub(r'<[A-Za-z][\w.:-]*\b[^>]*?\sxml:id="[^"]+"[^>]*>', repl, txt)
    open(path, 'w', encoding='utf-8').write(txt2)
if args.remove:
    apply(PART, {}, SCORE); apply(SCORE, {}, PART)
    print('links removed.')
elif args.write:
    apply(PART, M, SCORE); apply(SCORE, inv, PART)
    print('written.')
else:
    print('dry run: nothing written (use --write).')
