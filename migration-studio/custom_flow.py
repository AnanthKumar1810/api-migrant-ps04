from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import json,sys,tempfile
import engine
url=sys.argv[1]
with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
    browser=pw.chromium.launch()
    ctx=browser.new_context(viewport=dict(width=1360,height=900))
    p=ctx.new_page()
    p.set_default_timeout(5500)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(url+"/agent/index.html")
    p.click("#start")
    p.wait_for_selector("#cityLink")
    q=ctx.new_page()
    q.goto(p.locator('#cityLink').get_attribute("href"))
    q.wait_for_selector("#city canvas",timeout=5000)
    print('sample→3D passed')
    p.click("#own")
    sample=json.loads(json.dumps(engine.sample_input()).replace("user_id","member_code").replace("customer_id","buyer_code").replace("/customers","/accounts"))
    d=Path(tmp)
    for key in ('old','new'):
        f=d/(key+'.json')
        f.write_text(json.dumps(sample[key+'_spec']))
        p.set_input_files('#'+key+'-file',str(f))
        p.wait_for_timeout(450)
    folder=d/'repo'
    (folder/'sdk').mkdir(parents=True)
    (folder/'sdk/client.py').write_text(sample['files'][0]['content'])
    (folder/'sdk/main.py').write_text('from sdk.client import create_customer\n')
    p.set_input_files("#source-folder",str(folder))
    p.wait_for_selector('[data-source-path]',state="attached")
    p.fill('#project-goal','Rename member_code to buyer_code on /accounts')
    p.click('#analyze')
    p.wait_for_selector('#steps [data-step=impact][aria-current]')
    expect(p.locator('#notice')).to_contain_text('/accounts')
    p.click('[data-map-id]')
    p.wait_for_selector('#city canvas')
    assert 'buyer_code' in p.inner_text('#city aside')
    p.click('#city #close')
    p.check('#mapping-confirm')
    p.click('#build-candidate')
    p.wait_for_selector('#steps [data-step=review][aria-current]')
    p.click('#city-open')
    p.click('#compare')
    p.wait_for_selector('#city aside h3:text("Proposed links")')
    assert not errors,errors
    print('Custom two-file migration → 3D → review → compare passed')
    browser.close()
