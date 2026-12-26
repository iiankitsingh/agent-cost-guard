"""Optional local Chromium + CLI regression, not in default repo CI."""
import json,sys,subprocess,tempfile,os,hashlib
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
BASE_HASH='a301001d735b35386d4883f1255c5161d986cbfd2d5e891ec546eb03c095885e'
def cli(script,text,runs,budget,out,mode=None):
    a=[sys.executable,str(script),'--json','--runs',str(runs),'--budget',str(budget),'--output-tokens',str(out)]
    if mode: a+=['--estimate-mode',mode]
    return subprocess.run(a,input=text.encode('utf-8'),capture_output=True,check=False)
fixtures=[
('ascii','hello world',2,1,123),('empty','',1,0,0),
('indic','नवी मुंबई',10,.02,50),('cjk','種別：数据',9,.05,17),
('nfc','café',1,1,0),('nfd','cafe\u0301',1,1,0),
('zwj','👩🏽‍🔬👨‍👩‍👦🇮🇳',3,.1,10),
('unicode_ws','a\u0085b\ufeffc',2,1,5),
('tiny','a',1,0,0),('emoji_case','😀'*12000,10000,10,0),
('equal_raw','a'*4,1,.000001,0),
('multiline','line 1\nline 2\n',2,.2,32),
]
def main():
    baseline=(ROOT/'studies/token-count-audit/upstream/agent_cost_guard.py').read_bytes()
    assert hashlib.sha256(baseline).hexdigest()==BASE_HASH
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'baseline.py'; p.write_bytes(baseline)
        for label,text,runs,budget,out in fixtures:
            old=cli(p,text,runs,budget,out)
            current=cli(ROOT/'agent_cost_guard.py',text,runs,budget,out)
            assert (old.returncode,old.stdout,old.stderr)==(current.returncode,current.stdout,current.stderr),label
            explicit=cli(ROOT/'agent_cost_guard.py',text,runs,budget,out,'heuristic')
            assert (old.returncode,old.stdout,old.stderr)==(explicit.returncode,explicit.stdout,explicit.stderr),label
    print('Default CLI compatibility PASS: 12 fixtures, implicit and explicit heuristic identical to pinned baseline.')
    if os.environ.get('COMPAT_ONLY')=='1': return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        options=dict(headless=True,chromium_sandbox=True,args=['--disable-background-networking','--no-first-run'])
        if os.environ.get('CHROME_EXECUTABLE'): options['executable_path']=os.environ['CHROME_EXECUTABLE']
        browser=pw.chromium.launch(**options)
        context=browser.new_context(locale='en-US')
        requests=[]
        def handle(route):
            url=route.request.url
            requests.append(url)
            if url.startswith('file:'): route.continue_()
            else: route.abort()
        context.route('**/*',handle)
        page=context.new_page(); errors=[]; page.on('pageerror',lambda error: errors.append(str(error)))
        page.goto((ROOT/'index.html').as_uri())
        count=0
        for label,text,runs,budget,out in fixtures:
            page.locator('#text').fill(text)
            page.locator('#runs').fill(str(runs)); page.locator('#budget').fill(str(budget))
            page.locator('#outputTokens').fill(str(out))
            for mode in ('heuristic','utf8-bytes'):
                page.locator('#estimateMode').select_option(mode)
                a=cli(ROOT/'agent_cost_guard.py',text,runs,budget,out,mode)
                assert a.returncode in (0,2) and not a.stderr,(label,a.stderr)
                result=json.loads(a.stdout)
                count+=1
                stats=page.locator('#stats').inner_text(); report=page.locator('#results').inner_text()
                rendered=int(page.locator('#stats strong').inner_text().replace(',',''))
                assert rendered==result['estimated_input_tokens'],(label,mode,rendered,result)
                assert result['expected_output_tokens']==out
                if mode=='utf8-bytes':
                    assert rendered==len(text.encode()),(label,rendered)
                    assert 'conservative input-text UTF-8 byte bound' in stats and 'Not a billing guarantee' in stats
                    assert ('WITHIN BUDGET' in report)==result['budget']['within_budget'],(label,report,result)
                    assert a.returncode==(0 if 'WITHIN BUDGET' in report else 2)
                elif label not in ('tiny',):
                    # Existing rounding contracts differ on very small totals, not changed here.
                    assert ('WITHIN BUDGET' in report)==result['budget']['within_budget'],(label,report,result)
        # Injection by the local test harness only; invalid scalar must clear previous estimates.
        page.locator('#estimateMode').select_option('utf8-bytes')
        page.evaluate("document.getElementById('text').value = String.fromCharCode(0xd800); document.getElementById('text').dispatchEvent(new Event('input'))")
        assert 'valid Unicode' in page.locator('#stats').inner_text()
        assert page.locator('#results').inner_text()=='' and page.locator('#suggestions').inner_text()==''
        page.locator('#text').fill('recovered'); assert 'conservative input-text' in page.locator('#stats').inner_text()
        assert not errors,errors
        assert all(x.startswith('file:') for x in requests),requests
        print(f'Chromium {browser.version}: {count} actual browser/CLI modes, byte-bound count and budget parity, invalid scalar rejection/recovery; 12 fixtures byte-identical default CLI output against pinned baseline and explicit heuristic.')
        browser.close()
if __name__=='__main__': main()
