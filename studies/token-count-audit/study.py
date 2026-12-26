from pathlib import Path
from importlib import metadata,util
from collections import defaultdict
from fractions import Fraction
import csv,hashlib,os,statistics
import tiktoken
from corpus import documents
UPSTREAM='a301001d735b35386d4883f1255c5161d986cbfd2d5e891ec546eb03c095885e'
ENCODINGS={'cl100k_base':('9b5ad71b2ce5302211f9c61530b329a4922fc6a4','223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7'),'o200k_base':('fb374d419588a4632f3f557e76b4b70aebbca790','446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d')}
COUNTS=('heuristic','codepoints','utf8_bytes')
CAPS=(32,128,512,2048,8192)
def baseline():
    path=Path('upstream/agent_cost_guard.py'); assert hashlib.sha256(path.read_bytes()).hexdigest()==UPSTREAM
    spec=util.spec_from_file_location('pinned_baseline',path); mod=util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod.estimate_tokens
def encoding(name):
    assert metadata.version('tiktoken')=='0.13.0'
    cache=Path(os.environ.get('TIKTOKEN_CACHE_DIR','cache')).resolve(); os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
    key,expected=ENCODINGS[name]; path=cache/key
    assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==expected, 'Run the separate public-vocabulary fetch first; exact cached vocabulary required.'
    return tiktoken.get_encoding(name)
def decision(est,actual,cap):
    return ('false_accept' if actual>cap else 'true_accept') if est<=cap else ('false_reject' if actual<=cap else 'true_reject')
def save(name,rows):
    with open(name,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def evaluate():
    h=baseline(); enc={n:encoding(n) for n in ENCODINGS}
    result=[]; seen=set()
    for did,cat,length,v,s in documents():
        raw=s.encode('utf-8'); sha=hashlib.sha256(raw).hexdigest(); assert sha not in seen; seen.add(sha)
        for n,e in enc.items():
            ts=e.encode_ordinary(s)
            pieces=[e.decode_single_token_bytes(t) for t in ts]
            assert all(pieces) and b''.join(pieces)==raw
            result.append(dict(document=did,category=cat,length=length,variant=v,sha256=sha,encoding=n,heuristic=h(s),codepoints=len(s),utf8_bytes=len(raw),actual=len(ts),unique_tokens=len(set(ts))))
    assert len(seen)==480
    return result
def main():
    rows=evaluate(); grouped=defaultdict(list)
    for r in rows:
        grouped[r['encoding'],r['category']].append(r); grouped[r['encoding'],'ALL'].append(r)
    summaries=[]; decisions=[]
    for (n,cat),rr in sorted(grouped.items()):
        for method in COUNTS:
            a=[r['actual'] for r in rr]; b=[r[method] for r in rr]
            summaries.append(dict(encoding=n,category=cat,method=method,documents=len(rr),under=sum(x<y for x,y in zip(b,a)),over=sum(x>y for x,y in zip(b,a)),median_actual_over_estimate=statistics.median(y/x for x,y in zip(b,a) if x),max_actual_over_estimate=max(y/x for x,y in zip(b,a) if x),zero_estimate=sum(x==0 for x in b),median_abs_error=statistics.median(abs(x-y) for x,y in zip(b,a)),median_estimate_over_actual=statistics.median(x/y for x,y in zip(b,a))))
            for cap in CAPS:
                d=[decision(x,y,cap) for x,y in zip(b,a)]
                decisions.append(dict(encoding=n,category=cat,method=method,cap=cap,documents=len(rr),**{k:d.count(k) for k in ('true_accept','true_reject','false_accept','false_reject')}))
    save('counts.csv',rows); save('summary.csv',summaries); save('decisions.csv',decisions)
if __name__=='__main__': main()
