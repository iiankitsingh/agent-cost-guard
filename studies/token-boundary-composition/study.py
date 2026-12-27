"""Exact local ordinary-BPE composition audit, aggregate outputs only."""
import argparse,csv,hashlib,importlib.util,json,os
from collections import defaultdict
from fractions import Fraction as F
from importlib.metadata import version
from pathlib import Path
from statistics import median
import tiktoken
import tiktoken.load

ROOT=Path(__file__).resolve().parents[2]
ENCODINGS={'cl100k_base':('9b5ad71b2ce5302211f9c61530b329a4922fc6a4','223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7'),'o200k_base':('fb374d419588a4632f3f557e76b4b70aebbca790','446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d')}
CORPUS_SHA='0197c3b72f30ec95b6bccf5e190c2eef9b64d0b8fcb1c1ff1f148d7b621e07a9';COUNTS_SHA='96816d9df0cabbd77bbd54d662ddd66e7e158d73fbbc8439301bab0033eb45de'
CHUNKS=(2,4,8);SEPS={'empty':'','space':' ','lf':'\n','double_lf':'\n\n','crlf':'\r\n'};CAPS=(32,128,512,2048,8192)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def prepare(root,cache):
    parent=root/'studies'/'token-count-audit';source=parent/'corpus.py';counts=parent/'counts.csv'
    if sha(source)!=CORPUS_SHA or sha(counts)!=COUNTS_SHA:raise ValueError('Changed original audit corpus or counts')
    spec=importlib.util.spec_from_file_location('original_corpus',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    if version('tiktoken')!='0.13.0':raise ValueError('Expected original tokenizer version')
    cache=cache.resolve();os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
    for key,expected in ENCODINGS.values():
        if sha(cache/key)!=expected:raise ValueError('Original local vocabulary hash mismatch')
    # Deny any cache-miss external reads; verified dictionaries are already local.
    original_read=tiktoken.load.read_file
    def refuse(*args,**kwargs):raise RuntimeError('Network/cache-miss reads disabled for this audit')
    tiktoken.load.read_file=refuse
    try:enc={k:tiktoken.get_encoding(k) for k in ENCODINGS}
    finally:tiktoken.load.read_file=original_read
    with counts.open(newline='') as f:rows=list(csv.DictReader(f))
    known={(r['document'],r['encoding']):r for r in rows}
    assert len(known)==len(rows)==960
    return module,enc,known

def partition(text,k):
    if k<1 or len(text)<k:raise ValueError('Nonempty partitions required')
    n=len(text);parts=[text[i*n//k:(i+1)*n//k] for i in range(k)];assert ''.join(parts)==text and all(parts)
    return parts

def encoded(e,text):
    tokens=e.encode_ordinary(text);chunks=[e.decode_single_token_bytes(t) for t in tokens]
    raw=text.encode('utf-8');assert all(chunks) and b''.join(chunks)==raw and len(tokens)<=len(raw)
    return tokens,len(raw)

def decision(estimate,actual,cap):return ('false_accept' if actual>cap else 'true_accept') if estimate<=cap else ('false_reject' if actual<=cap else 'true_reject')

def p90(values):
    v=sorted(values);return v[(9*len(v)+9)//10-1]

def summarize(rows):
    deltas=[a-s for a,s,b,mismatch in rows];n=len(rows);abs_d=list(map(abs,deltas))
    return [n,sum(d>0 for d in deltas),sum(d<0 for d in deltas),deltas.count(0),sum(mismatch for a,s,b,mismatch in rows),sum(mismatch and a==s for a,s,b,mismatch in rows),str(F(sum(deltas),n)),str(median(list(map(F,abs_d)))),p90(abs_d),max([0,*deltas]),max([0,*[-d for d in deltas]]),sum(a>b for a,s,b,mismatch in rows),n,str(F(sum(b-a for a,s,b,mismatch in rows),n))]

def build(root,cache,out):
    corpus,enc,known=prepare(root,cache);groups=defaultdict(list);seen=set();total=empty_checks=0
    for doc,category,length,v,text in corpus.documents():
        digest=hashlib.sha256(text.encode()).hexdigest();assert digest not in seen;seen.add(digest)
        for name,e in enc.items():
            archived=known.pop((doc,name));assert archived['sha256']==digest and archived['category']==category and int(archived['length'])==length and int(archived['variant'])==v
            original,byte_count=encoded(e,text);assert len(original)==int(archived['actual']) and byte_count==int(archived['utf8_bytes'])
            sep_enc={key:encoded(e,sep) for key,sep in SEPS.items()}
            for k in CHUNKS:
                parts=partition(text,k);separate=[encoded(e,p) for p in parts]
                for label,q in SEPS.items():
                    joined=q.join(parts);actual,joined_bytes=encoded(e,joined);qt,qb=sep_enc[label]
                    proxy=[]
                    for i,(tokens,b) in enumerate(separate):
                        if i:proxy.extend(qt)
                        proxy.extend(tokens)
                    byte_sum=sum(b for tokens,b in separate)+(k-1)*qb
                    assert byte_sum==joined_bytes and len(proxy)==sum(len(t) for t,b in separate)+(k-1)*len(qt)
                    assert byte_sum>=len(actual)
                    if not q:
                        assert actual==original;empty_checks+=1
                    r=(len(actual),len(proxy),byte_sum,actual!=proxy)
                    groups[name,k,label,category].append(r);groups[name,k,label,'ALL'].append(r);total+=1
    assert not known and len(seen)==480 and total==14400 and empty_checks==2880 and len(groups)==390
    summary=[];caps=[]
    for key,rows in sorted(groups.items()):
        summary.append([*key,*summarize(rows)])
        for method,idx in [('component_sum',1),('utf8_bytes',2)]:
            for cap in CAPS:
                cls=[decision(row[idx],row[0],cap) for row in rows]
                caps.append([*key,method,cap,len(rows),*[cls.count(x) for x in ('true_accept','true_reject','false_accept','false_reject')]])
    out.mkdir(parents=True,exist_ok=True)
    def write(path,header,rr):
        with path.open('w',newline='') as f:w=csv.writer(f,lineterminator='\n');w.writerow(header);w.writerows(rr)
    key=['encoding','chunk_count','separator','category']
    write(out/'summary.csv',[*key,'cases','component_sum_undercount','component_sum_overcount','count_equal','token_sequence_mismatch','equal_count_sequence_mismatch','mean_actual_minus_component_sum_exact','median_abs_delta_exact','p90_abs_delta','max_undercount_tokens','max_overcount_tokens','byte_bound_undercount','byte_additivity_checks','mean_byte_bound_slack_exact'],summary)
    write(out/'cap_scenarios.csv',[*key,'method','hypothetical_local_token_cap','cases','true_accept','true_reject','false_accept','false_reject'],caps)
    (out/'coverage.json').write_text(json.dumps({'corpus_sha256':CORPUS_SHA,'original_counts_sha256':COUNTS_SHA,'vocabulary_sha256':{k:v[1] for k,v in ENCODINGS.items()},'tokenizer_version':version('tiktoken'),'synthetic_documents':480,'encodings':2,'joined_cases':total,'empty_separator_archived_matches':empty_checks,'aggregate_summary_rows':len(summary),'aggregate_cap_rows':len(caps)},sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=ROOT);p.add_argument('--cache',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.source,a.cache,a.out)
