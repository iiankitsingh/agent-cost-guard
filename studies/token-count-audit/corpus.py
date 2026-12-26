"""Original deterministic synthetic text, no external/private data."""
import random,base64,json,unicodedata
CATEGORIES=('english','devanagari','cjk','arabic','emoji','python','json','csv','identifiers','base64','logs','latin_normalization')
LENGTHS=(1,4,16,64)
SEED=17821
def block(cat,rng,v,i):
    n=rng.randrange(100000,999999); k=rng.randrange(1,10000)
    if cat=='english': return f"Archive the synthetic worksheet {n}. Compare the two totals, keep the original row, and record the revision {k} in the summary.\n"
    if cat=='devanagari':
        return f"नमूना क्रमांक {n}। कृपया इस सूची के सभी अंकों की जाँच करें। हा नमुना क्रमांक {k} आहे, नोंद पुन्हा तपासा.\n"
    if cat=='cjk': return f"資料番号{n}：各項目の値を確認してください。样例{k}，比较两组数据并保存结果。\n"
    if cat=='arabic': return f"العينة رقم {n}، تحقق من القيم في الجدول واحفظ الملخص رقم {k}.\n"
    if cat=='emoji': return f"🧑🏽‍💻👩‍🔬🧭🧪🟣🟩🔢📚📈🫖🧩🇮🇳 {n} [🦉✨🌱] {k}\n"
    if cat=='python': return f"def sample_{n}(values):\n    return [round(float(x) / {k}, 3) for x in values if x is not None]\n"
    if cat=='json': return json.dumps({'synthetic_id':n,'values':[k,k/100,None,True],'tag':'fictional/record'},separators=(',',':'))+'\n'
    if cat=='csv': return f"{n},{k},{rng.randrange(-10000,10000)/100:.2f},sample-{v},fictional,false,\n"
    if cat=='identifiers': return ':'.join(str(rng.randrange(10**14,10**15)) for _ in range(6))+'\n'
    if cat=='base64': return base64.b64encode(bytes(rng.randrange(256) for _ in range(60))).decode()+'\n'
    if cat=='logs': return f"2024-01-{i%28+1:02d}T04:30:00Z    INFO    synthetic-task-{n}\tcompleted\titeration={k}\n"+' '*rng.randrange(4,40)+'\n'
    if cat=='latin_normalization':
        s=f"Café, naïve, résumé, coöperate, piñata; dossier {n}; été {k}.\n"
        return unicodedata.normalize('NFC' if (v+i)%2==0 else 'NFD',s)
    raise ValueError(cat)
def documents():
    for c,cat in enumerate(CATEGORIES):
        for length in LENGTHS:
            for v in range(10):
                rng=random.Random(SEED+10000*c+100*length+v)
                s=''.join(block(cat,rng,v,i) for i in range(length))
                yield f"{cat}-{length}-{v:02d}",cat,length,v,s
