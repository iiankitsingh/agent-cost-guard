"""Independent partition, alternate ordinary encode API, byte and exact summary oracle."""
import argparse,csv,hashlib,importlib.util,json,os
from collections import Counter,defaultdict
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path
import tiktoken
import tiktoken.load

ROOT=Path(__file__).resolve().parents[2]

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))

def literal(enc,text):
    tokens=enc.encode(text,allowed_special=set(),disallowed_special=())
    reconstructed=b'';count=0
    for token in tokens:
        v=enc.decode_single_token_bytes(token);assert len(v)>0;reconstructed+=v;count+=1
    # Independent character-by-character byte count, no codepoint count assumption.
    byte_length=sum(len(ch.encode('utf-8')) for ch in text)
    assert reconstructed==text.encode('utf-8') and byte_length==len(reconstructed) and count<=byte_length
    return tuple(tokens),byte_length,reconstructed

def audit(root,cache,out):
    original=root/'studies/token-count-audit';assert sha(original/'corpus.py')=='0197c3b72f30ec95b6bccf5e190c2eef9b64d0b8fcb1c1ff1f148d7b621e07a9';assert sha(original/'counts.csv')=='96816d9df0cabbd77bbd54d662ddd66e7e158d73fbbc8439301bab0033eb45de'
    spec=importlib.util.spec_from_file_location('audit_original_corpus',original/'corpus.py');corpus=importlib.util.module_from_spec(spec);spec.loader.exec_module(corpus)
    keys={'cl100k_base':('9b5ad71b2ce5302211f9c61530b329a4922fc6a4','223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7'),'o200k_base':('fb374d419588a4632f3f557e76b4b70aebbca790','446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d')};assert version('tiktoken')=='0.13.0';cache=cache.resolve();os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
    for key,digest in keys.values():assert sha(cache/key)==digest
    old=tiktoken.load.read_file
    def refuse(*args,**kwargs):raise RuntimeError('No external/cache-miss reads in audit')
    tiktoken.load.read_file=refuse
    try:enc={n:tiktoken.get_encoding(n) for n in keys}
    finally:tiktoken.load.read_file=old
    records=read(original/'counts.csv');prior={(r['document'],r['encoding']):r for r in records};assert len(prior)==len(records)==960
    counts=defaultdict(Counter);hist=defaultdict(Counter);decision_counts=defaultdict(Counter);total=empty=0
    sepmap=(('empty',''),('space',' '),('lf','\n'),('double_lf','\n\n'),('crlf','\r\n'))
    for doc,cat,length,v,text in corpus.documents():
        raw=text.encode('utf-8');digest=hashlib.sha256(raw).hexdigest()
        for n,e in enc.items():
            r=prior.pop((doc,n));orig,bytes_,decoded=literal(e,text);assert len(orig)==int(r['actual']) and bytes_==int(r['utf8_bytes']) and r['sha256']==digest and r['category']==cat
            for k in (2,4,8):
                # Independently derive boundaries via quotient/remainder, then iterate original codepoints.
                quo,rem=divmod(len(text),k);bounds=[i*quo+(i*rem)//k for i in range(k+1)];parts=[''.join(list(text[lo:hi])) for lo,hi in zip(bounds,bounds[1:])];assert len(parts)==k and all(parts) and ''.join(parts)==text
                individually=[literal(e,x) for x in parts]
                for label,q in sepmap:
                    seq,nb,qraw=literal(e,q);joined=''.join(part if i==0 else q+part for i,part in enumerate(parts));joined_seq,jb,joined_raw=literal(e,joined)
                    separate_seq=[];separate_bytes=b'';byte_sum=0
                    for i,(tokens,b,raw_part) in enumerate(individually):
                        if i:separate_seq.extend(seq);separate_bytes+=qraw;byte_sum+=nb
                        separate_seq.extend(tokens);separate_bytes+=raw_part;byte_sum+=b
                    assert separate_bytes==joined_raw and byte_sum==jb and len(joined_seq)<=jb
                    a=len(joined_seq);s=len(separate_seq);delta=a-s;mismatch=tuple(separate_seq)!=joined_seq
                    if label=='empty':assert joined_seq==orig;empty+=1
                    total+=1
                    for category in (cat,'ALL'):
                        key=(n,k,label,category);c=counts[key];hist[key][abs(delta)]+=1
                        c['cases']+=1;c['component_sum_undercount']+=delta>0;c['component_sum_overcount']+=delta<0;c['count_equal']+=delta==0;c['token_sequence_mismatch']+=mismatch;c['equal_count_sequence_mismatch']+=mismatch and delta==0;c['delta_sum']+=delta;c['max_undercount_tokens']=max(c['max_undercount_tokens'],delta);c['max_overcount_tokens']=max(c['max_overcount_tokens'],-delta);c['byte_bound_undercount']+=a>jb;c['byte_additivity_checks']+=1;c['slack_sum']+=jb-a
                        for method,p in [('component_sum',s),('utf8_bytes',jb)]:
                            for cap in (32,128,512,2048,8192):
                                decision_counts[(*key,method,cap)][('true' if (a<=cap)==(p<=cap) else 'false')+('_accept' if p<=cap else '_reject')]+=1
    assert not prior and total==14400 and empty==2880 and len(counts)==390 and len(decision_counts)==3900
    def order_stat(counter,position):
        n=0
        for x,v in sorted(counter.items()):
            n+=v
            if n>position:return x
        raise AssertionError('Missing statistic')
    rows=read(out/'summary.csv');seen=set()
    for r in rows:
        k=(r['encoding'],int(r['chunk_count']),r['separator'],r['category']);assert k in counts and k not in seen;seen.add(k);c=counts[k];n=c['cases']
        for field in ('cases','component_sum_undercount','component_sum_overcount','count_equal','token_sequence_mismatch','equal_count_sequence_mismatch','max_undercount_tokens','max_overcount_tokens','byte_bound_undercount','byte_additivity_checks'):assert int(r[field])==c[field],(k,field)
        exact={'mean_actual_minus_component_sum_exact':Fraction(c['delta_sum'],n),'median_abs_delta_exact':Fraction(order_stat(hist[k],(n-1)//2)+order_stat(hist[k],n//2),2),'mean_byte_bound_slack_exact':Fraction(c['slack_sum'],n)}
        for field,v in exact.items():assert Fraction(r[field])==v,(k,field)
        assert int(r['p90_abs_delta'])==order_stat(hist[k],-((-9*n)//10)-1)
    assert seen==set(counts)
    cap_rows=read(out/'cap_scenarios.csv');seen=set()
    for r in cap_rows:
        k=(r['encoding'],int(r['chunk_count']),r['separator'],r['category'],r['method'],int(r['hypothetical_local_token_cap']));assert k in decision_counts and k not in seen;seen.add(k);c=decision_counts[k];assert int(r['cases'])==sum(c.values())
        for field in ('true_accept','true_reject','false_accept','false_reject'):assert int(r[field])==c[field]
    assert seen==set(decision_counts)
    coverage=json.loads((out/'coverage.json').read_text());assert coverage=={'corpus_sha256':sha(original/'corpus.py'),'original_counts_sha256':sha(original/'counts.csv'),'vocabulary_sha256':{k:v[1] for k,v in keys.items()},'tokenizer_version':'0.13.0','synthetic_documents':480,'encodings':2,'joined_cases':14400,'empty_separator_archived_matches':2880,'aggregate_summary_rows':390,'aggregate_cap_rows':3900}
    print('PASS: 14,400 alternate ordinary joined encodings, exact nonempty decoded byte/additivity and sequence checks, 2,880 archived original count matches, 390 independent summary and 3,900 cap rows; no text/API requests')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=ROOT);p.add_argument('--cache',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();audit(a.source,a.cache,a.out)
