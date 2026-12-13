"""Browser smoke test for the registered fixture. Use a disposable local server."""

import shutil
import sys
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    for width in [1440, 820, 390]:
        page = browser.new_page(viewport=dict(width=width, height=865))
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(sys.argv[1])

        def stage(name):
            page.wait_for_selector("#steps [data-step=" + name + "][aria-current]")
            assert page.evaluate("document.body.scrollWidth <= innerWidth"), (
                width,
                name,
            )

        stage("inputs")
        page.click("[data-jump=old]")
        assert page.locator("#old-file").evaluate("e=>e===document.activeElement")
        page.click("#guided-examples summary")
        page.click("[data-action=sample]")
        page.wait_for_selector('#ready-progress[value="3"]', state="attached")
        page.click("#analyze")
        stage("impact")
        page.click("[data-map-id]")
        page.wait_for_selector('#city [data-tab="2"].on')
        assert page.locator("#city").evaluate("e=>e.scrollWidth<=e.clientWidth")
        page.click("#city #close")
        page.check("#mapping-confirm")
        page.click("#build-candidate")
        stage("review")
        page.check("#patch-confirm")
        page.click("#approve-patch")
        stage("verify")
        assert page.is_disabled("#run-verification")
        page.check("#execution-confirm")
        page.click("#run-verification")
        page.get_by_text(
            "Candidate passed the declared fixture checks.", exact=False
        ).first.wait_for(timeout=55000)  # Three 15-second fixture stages plus teardown.
        page.click("[data-step=handoff]")
        stage("handoff")
        links = page.locator(".downloads a")
        assert links.count() == 3
        for anchor in links.all():
            response = page.request.get(
                anchor.get_attribute("href")
                if anchor.get_attribute("href").startswith("http")
                else sys.argv[1] + anchor.get_attribute("href")
            )
            assert response.ok and "attachment" in response.headers.get(
                "content-disposition", ""
            )
        assert not errors, errors
        print("Passed at", width)
        page.close()
