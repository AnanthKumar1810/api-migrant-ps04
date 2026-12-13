from playwright.sync_api import sync_playwright, expect
import tempfile, subprocess, sys, pathlib, json
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    server=subprocess.Popen([sys.executable,'server.py','--port','0','--state-dir',tmp],stdout=subprocess.PIPE,text=True)
    try:
        url=server.stdout.readline().strip()
        browser=pw.chromium.launch()
        page=browser.new_context().new_page()
        page.set_default_timeout(3000)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url+'/agent/index.html')
        for width in (390,1280):
            page.set_viewport_size(dict(width=width,height=850))
            for name in ('Customer','Payload alias','Order search','Missing region'):
                page.get_by_role('button',name=name,exact=True).click()
                page.click('#start')
                expect(page.locator("#start")).to_be_enabled()
                print(width,name,page.inner_text('#title'),page.inner_text('#status')[:42])
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                if name=='Missing region':
                    assert page.is_hidden('#actions') and 'Missing' in page.inner_text('#status')
                    continue
                assert page.is_disabled('#client')
                page.check('#approve')
                for button in ['client','report','patch']:
                    with page.expect_download() as download:
                        page.click('#'+button)
                    content=download.value.path().read_text()
                    if button=='client': source=content
                    if button=='report': assert json.loads(content)['source']==source
                    if button=='patch': assert content.startswith('--- a/client.py')
                if name=='Customer':
                    with page.context.new_page() as studio:
                        studio.goto(url+page.get_attribute('#studio','href'))
                        studio.wait_for_selector('#analyze')
                        studio.click('#analyze')
                        studio.wait_for_selector('#mapping-confirm',state='attached')
                        print('Studio analysis passed')
                page.fill('#request','Review orders')
                assert page.is_hidden('#actions')
        page.goto(url)
        folder=pathlib.Path(tmp)/'demo'/'nested'
        folder.mkdir(parents=True)
        (folder/'client.py').write_text("import httpx")
        page.on('dialog',lambda d:d.accept())
        page.set_input_files('#source-folder',str(folder.parent))
        expect(page.locator("#source-editors input").first).to_have_value("nested/client.py")
        print('Folder import passed',errors)
        assert not errors
        browser.close()
    finally:
        server.terminate()
        server.wait()
