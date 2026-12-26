import csv,hashlib,math,statistics
from collections import defaultdict
from pathlib import Path
from fractions import Fraction as F
import os
import tiktoken
from corpus import documents
def close(a,b): assert math.isclose(float(a),float(b),abs_tol=1e-12,rel_tol=1e-12),(a,b)
def main():
    os.environ['TIKTOKEN_CACHE_DIR']=str(Path('cache').resolve())
    docs={d:s for d,_,_,_,s in documents()}
    enc={n:tiktoken.get_encoding(n) for n in ('cl100k_base','o200k_base')}
    groups=defaultdict(list); unique=defaultdict(set); n=0
    for r in csv.DictReader(open('counts.csv')):
        s=docs[r['document']]; a=enc[r['encoding']]
        expected=round(max(F(len(s),4),F(4*len(s.split()),3)))
        assert expected==int(r['heuristic'])
        byt=sum(1 if ord(c)<128 else 2 if ord(c)<2048 else 3 if ord(c)<65536 else 4 for c in s)
        assert byt==int(r['utf8_bytes']) and len(s)==int(r['codepoints'])
        assert hashlib.sha256(s.encode()).hexdigest()==r['sha256']
        tokens=a.encode(s,allowed_special=set(),disallowed_special=())
        assert len(tokens)==int(r['actual']) and len(set(tokens))==int(r['unique_tokens'])
        decoded=[a.decode_single_token_bytes(x) for x in tokens]
        assert all(decoded) and b''.join(decoded)==s.encode(); assert len(tokens)<=byt
        unique[r['encoding']].update(tokens); groups[r['encoding'],r['category']].append(r); groups[r['encoding'],'ALL'].append(r)
        n+=1
    assert n==960
    count=0
    for r in csv.DictReader(open('summary.csv')):
        xx=groups[r['encoding'],r['category']]; est=[int(x[r['method']]) for x in xx]; real=[int(x['actual']) for x in xx]
        assert len(xx)==int(r['documents'])
        assert sum(x<y for x,y in zip(est,real))==int(r['under'])
        assert sum(x>y for x,y in zip(est,real))==int(r['over'])
        assert sum(x==0 for x in est)==int(r['zero_estimate'])
        ratios=[F(y,x) for x,y in zip(est,real) if x]
        close(statistics.median(ratios),r['median_actual_over_estimate']); close(max(ratios),r['max_actual_over_estimate'])
        close(statistics.median(abs(x-y) for x,y in zip(est,real)),r['median_abs_error'])
        close(statistics.median(F(x,y) for x,y in zip(est,real)),r['median_estimate_over_actual'])
        count+=1
    cases=0
    for r in csv.DictReader(open('decisions.csv')):
        xx=groups[r['encoding'],r['category']]; cap=int(r['cap']); est=[int(x[r['method']]) for x in xx]; real=[int(x['actual']) for x in xx]
        for name,e,t in [('true_accept',True,True),('true_reject',False,False),('false_accept',True,False),('false_reject',False,True)]:
            assert sum((x<=cap)==e and (y<=cap)==t for x,y in zip(est,real))==int(r[name])
        cases+=1
    print(f'Audit PASS: {n} document/encoding pairs, {count} category summaries, {cases} cap summaries; emitted unique token IDs: '+str({k:len(v) for k,v in unique.items()}))
if __name__=='__main__': main()
