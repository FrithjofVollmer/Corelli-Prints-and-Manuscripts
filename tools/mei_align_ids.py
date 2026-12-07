#!/usr/bin/env python3
"""Align the xml:ids of a TARGET score MEI to those of a REFERENCE score MEI of the same source,
for every element whose content corresponds (e.g. score with system breaks -> score without breaks).

Usage:
    python3 tools/mei_align_ids.py REF TARGET                                  # dry run
    python3 tools/mei_align_ids.py REF TARGET --staff-map 1=2,2=1,3=3          # target staff n = ref staff n
    python3 tools/mei_align_ids.py REF TARGET --override OLD=NEW --override OLD= --write
    python3 tools/mei_align_ids.py REF TARGET --fill-ref --write               # also give ref elements
                                                                               # without xml:id the target's id
Matching:
  * note/rest/chord/mRest/multiRest/space per staff: global sequence alignment on name, pitch, octave,
    duration, num/numbase, accid. Only identical content is matched; differences are reported.
  * accid/artic/dot/chord members: by order within matched events.
  * measure/staff/layer: by measure @n and staff/layer @n (split continuation measures without @n keep their ids).
  * control events: same name, mapped staff, startid/endid through the event matching.
  * staffDef (+ children) by mapped @n; scoreDef by order; encodingDesc/editorialDecl and its paragraphs by text.
--override OLD=NEW renames a target id explicitly (for content-differing events at the same position);
--override OLD= gives it a fresh id. A target element that holds an id which the reference uses for a
different element gets a fresh id. All references "#id" inside attribute values are rewritten.
"""
import argparse, difflib, os, random, re, string, subprocess, sys, urllib.parse
from collections import Counter
from lxml import etree

X = '{http://www.w3.org/XML/1998/namespace}id'
def ln(e): return etree.QName(e).localname
def iid(e): return e.get(X)

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('ref'); ap.add_argument('target')
ap.add_argument('--staff-map', default='', help='target=ref pairs, e.g. 1=2,2=1,3=3 (default: identity)')
ap.add_argument('--override', action='append', default=[])
ap.add_argument('--fill-ref', action='store_true', help='insert target ids into matched ref elements lacking xml:id')
ap.add_argument('-v', '--verbose', action='store_true')
ap.add_argument('--write', action='store_true')
args = ap.parse_args()
REF, TGT = args.ref, args.target

tr, tt = etree.parse(REF), etree.parse(TGT)
rid = {iid(e): e for e in tr.iter() if isinstance(e.tag, str) and iid(e)}
tid = {iid(e): e for e in tt.iter() if isinstance(e.tag, str) and iid(e)}
ref_staffs = sorted({s.get('n') for s in tr.iter('{*}staff')})
SMAP = {n: n for n in ref_staffs}
for kv in filter(None, args.staff_map.split(',')):
    k, v = kv.split('='); SMAP[k] = v

R = {}            # target id -> ref id
FILL = []         # (ref element without id, target id)
report = []
def pair(t, r):
    if t is None or r is None or ln(t) != ln(r) or not iid(t): return
    if not iid(r):
        FILL.append((r, iid(t))); return
    if iid(t) in R and R[iid(t)] != iid(r): report.append(f'conflict for {iid(t)}: {R[iid(t)]} / {iid(r)}'); return
    R[iid(t)] = iid(r)

def anc(el, name):
    while el is not None and (not isinstance(el.tag, str) or ln(el) != name): el = el.getparent()
    return el
def mn(e):
    m = anc(e, 'measure'); return m.get('n') if m is not None else None

EV = ('note', 'rest', 'chord', 'mRest', 'multiRest', 'space')
ATT = ('pname', 'oct', 'dur', 'num', 'numbase', 'accid', 'accid.ges')
def key(e): return (ln(e),) + tuple(e.get(a) for a in ATT)
def events(t, n):
    out = []
    for m in t.iter('{*}measure'):
        for s in m:
            if isinstance(s.tag, str) and ln(s) == 'staff' and s.get('n') == n:
                out += [e for e in s.iter() if isinstance(e.tag, str) and ln(e) in EV
                        and not (ln(e) == 'note' and ln(e.getparent()) == 'chord')]
    return out
def desc(e): return f'{ln(e)} {iid(e) or "(no id)"} m.{mn(e)} {e.get("pname") or ""}{e.get("oct") or ""} {e.get("dur") or ""}'.strip()

for tn, rn in SMAP.items():
    a, b = events(tt, tn), events(tr, rn)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=[key(e) for e in a], b=[key(e) for e in b], autojunk=False).get_opcodes():
        if op == 'equal':
            for x, y in zip(a[i1:i2], b[j1:j2]): pair(x, y)
        else:
            report.append(f'staff {tn}: CONTENT DIFFERS, ids kept: target {[desc(e) for e in a[i1:i2]]} / ref {[desc(e) for e in b[j1:j2]]}')
for t_id, r_id in list(R.items()):
    x, y = tid[t_id], rid[r_id]
    for tag in ('note', 'accid', 'artic', 'dot'):
        xs = [c for c in x if isinstance(c.tag, str) and ln(c) == tag]
        ys = [c for c in y if isinstance(c.tag, str) and ln(c) == tag]
        if len(xs) == len(ys):
            for c, d in zip(xs, ys): pair(c, d)

# beams/tuplets/ligatures: through their first matched event
for t_id, r_id in list(R.items()):
    x, y = tid[t_id], rid[r_id]
    if ln(x) not in EV: continue
    for c in ('beam', 'tuplet', 'ligature'):
        px, py = anc(x.getparent(), c), anc(y.getparent(), c)
        if px is not None and py is not None:
            fx = next(e for e in px.iter() if isinstance(e.tag, str) and ln(e) in EV)
            fy = next(e for e in py.iter() if isinstance(e.tag, str) and ln(e) in EV)
            if fx is x and fy is y: pair(px, py)

def kids(e, name): return [c for c in e if isinstance(c.tag, str) and ln(c) == name]
rm = {m.get('n'): m for m in tr.iter('{*}measure') if m.get('n')}
for m in tt.iter('{*}measure'):
    r = rm.get(m.get('n'))
    if r is None: continue
    pair(m, r)
    for s in kids(m, 'staff'):
        rs = [q for q in kids(r, 'staff') if q.get('n') == SMAP.get(s.get('n'))]
        if rs:
            pair(s, rs[0])
            for l in kids(s, 'layer'):
                rl = [q for q in kids(rs[0], 'layer') if q.get('n') == l.get('n')]
                if rl: pair(l, rl[0])

def m_(i): return R.get(i, i)
def ref(e, att): return (e.get(att) or '').lstrip('#')
def ctrl(t): return [c for m in t.iter('{*}measure') for c in m if isinstance(c.tag, str) and ln(c) not in ('staff', 'sb', 'pb')]
rc = ctrl(tr); used = {id(c) for c in rc if iid(c) in tid}
for c in ctrl(tt):
    if iid(c) in rid and ln(rid[iid(c)]) == ln(c): continue
    st, en = ref(c, 'startid'), ref(c, 'endid')
    stf = SMAP.get(c.get('staff'), c.get('staff'))
    hit = [d for d in rc if ln(d) == ln(c) and id(d) not in used and d.get('staff') == stf
           and ref(d, 'startid') == m_(st) and ref(d, 'endid') == m_(en)
           and (st or en or d.get('tstamp') == c.get('tstamp'))]
    if not hit:  # fallback: same element name in the measure with the same @n, if unique
        tm = anc(c, 'measure'); rmm = rm.get(tm.get('n')) if tm is not None else None
        if rmm is not None:
            hit = [d for d in kids(rmm, ln(c)) if id(d) not in used]
            if len(hit) == 1: report.append(f'{ln(c)} {iid(c)} m.{mn(c)}: matched by measure only -> {iid(hit[0])}')
    if len(hit) == 1: pair(c, hit[0]); used.add(id(hit[0]))
    else: report.append(f'control event {ln(c)} {iid(c)} m.{mn(c)} ({st}->{en}): {len(hit)} candidates, id kept')

for tdef in tt.iter('{*}staffDef'):
    rdef = [d for d in tr.iter('{*}staffDef') if d.get('n') == SMAP.get(tdef.get('n'))]
    if len(rdef) == 1:
        pair(tdef, rdef[0])
        for tag in ('clef', 'instrDef', 'label', 'labelAbbr', 'keySig', 'meterSig', 'mensur'):
            cx, cy = kids(tdef, tag), kids(rdef[0], tag)
            if len(cx) == len(cy):
                for c, d in zip(cx, cy): pair(c, d)
ts_, rs_ = list(tt.iter('{*}scoreDef')), list(tr.iter('{*}scoreDef'))
if len(ts_) == len(rs_):
    for x, y in zip(ts_, rs_): pair(x, y)
for name in ('encodingDesc', 'editorialDecl'):
    a_, b_ = list(tt.iter('{*}' + name)), list(tr.iter('{*}' + name))
    if len(a_) == len(b_) == 1:
        pair(a_[0], b_[0])
        if name == 'editorialDecl':
            for x in [p for p in a_[0] if isinstance(p.tag, str)]:
                h = [y for y in b_[0] if isinstance(y.tag, str) and ln(y) == ln(x)
                     and ''.join(y.itertext()).strip() == ''.join(x.itertext()).strip()]
                if len(h) == 1: pair(x, h[0])
                else: report.append(f'header {ln(x)} {iid(x)}: no identical text in ref')

# --- renamings
allids = set(tid) | set(rid)
def fresh(e):
    while True:
        c = ln(e)[0] + ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(7))
        if c not in allids: allids.add(c); return c
ren = {k: v for k, v in R.items() if k != v}
for o in args.override:
    k, v = o.split('=', 1)
    assert k in tid, f'override: {k} not in target'
    if v:
        assert v in rid, f'override: {v} not in ref'
        ren[k] = v; report.append(f'override {k} -> {v}')
    else:
        ren[k] = fresh(tid[k]); report.append(f'override {k} -> fresh {ren[k]}')
taken = set(tid) - set(ren)
for v in [v for v in ren.values() if v in taken]:
    e = tid[v]
    ren[v] = fresh(e); taken.discard(v)
    report.append(f'collision: target {ln(e)} {v} (in ref: {ln(rid[v])}) gets fresh id {ren[v]}')
# a target id that the ref uses for an element of another kind/position, and that is not renamed: make fresh
for k, e in tid.items():
    if k in rid and k not in ren and k not in R and ln(rid[k]) != ln(e):
        ren[k] = fresh(e); report.append(f'id clash: target {ln(e)} {k} is a {ln(rid[k])} in ref -> fresh {ren[k]}')
coll = [v for v in ren.values() if v in (set(tid) - set(ren))]
assert not coll, f'collisions: {coll}'
assert len(set(ren.values())) == len(ren), 'non-injective renaming'

print('renamings:', len(ren), dict(Counter(ln(tid[k]) for k in ren).most_common()))
shared = (set(tid) - set(ren)) | set(ren.values())
print('ids shared with ref afterwards:', len(shared & set(rid)), 'of', len(rid), 'ref ids')
left = Counter(ln(e) for k, e in tid.items() if k not in R and k not in rid and ln(e) not in ('sb', 'pb'))
print('target ids without ref counterpart:', dict(left.most_common()))
if FILL: print(f'ref elements without xml:id matched: {len(FILL)}', dict(Counter(ln(r) for r, _ in FILL)), '(use --fill-ref)' if not args.fill_ref else '')
if report:
    print(f'NOTES ({len(report)}):'); [print('  ' + s) for s in report]
if args.verbose:
    for k, v in ren.items(): print(f'  {ln(tid[k])} {k} -> {v}')

# references to target ids from other files in the repo (filename#id) would break
base = urllib.parse.quote(os.path.basename(TGT))
hits = subprocess.run(['grep', '-rlF', '--include=*.mei', base + '#', os.path.dirname(os.path.abspath(__file__)) + '/..'],
                      capture_output=True, text=True).stdout.split()
if hits and ren: print('WARNING: other files reference the target by URI and must be updated:', hits)

if args.write:
    txt = open(TGT, encoding='utf-8').read()
    def attr(mo):
        v = mo.group(2)
        if mo.group(1).endswith('xml:id='):
            v = ren.get(v, v)
        else:
            v = re.sub(r'#([^\s#"]+)', lambda r: '#' + ren.get(r.group(1), r.group(1)), v)
        return mo.group(1) + '"' + v + '"'
    txt = re.sub(r'(\s[\w.:-]+=)"([^"]*)"', attr, txt)
    open(TGT, 'w', encoding='utf-8').write(txt)
    if args.fill_ref and FILL:
        lines = open(REF, encoding='utf-8').read().split('\n')
        for r, new in FILL:
            new = ren.get(new, new)
            if new in rid: print(f'fill-ref: {new} already used in ref, skipped'); continue
            i = r.sourceline - 1
            tagpat = re.compile(r'<' + re.escape(ln(r)) + r'(?=[\s/>])')
            hits_ = list(tagpat.finditer(lines[i]))
            if len(hits_) != 1: print(f'fill-ref: cannot place id on line {i+1}'); continue
            p = hits_[0].end(); lines[i] = lines[i][:p] + f' xml:id="{new}"' + lines[i][p:]
        open(REF, 'w', encoding='utf-8').write('\n'.join(lines))
    print('written.')
else:
    print('dry run: nothing written (use --write).')
