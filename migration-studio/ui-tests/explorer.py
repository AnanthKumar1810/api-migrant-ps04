"""Run against a disposable Migration Studio server with Playwright installed."""

from playwright.sync_api import sync_playwright
import sys
import shutil

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page(viewport=dict(width=1360, height=820))
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: print(e.text[:200]) if e.type == "error" else None)
    page.goto(sys.argv[1])
    page.click("#guided-examples summary")
    page.click("[data-action=shared-helper-example]")
    page.wait_for_selector("[data-source-path]", state="attached")
    page.click("#city-open")
    page.select_option("#pick", "1")
    page.click('[data-tab="1"]')
    assert "build_payload" in page.inner_text("#city aside")
    page.click("#city #close")
    page.click("#analyze")
    page.wait_for_selector("#steps [data-step=impact][aria-current]")
    page.click("[data-map-id]")
    page.wait_for_selector("#city [data-tab='2'].on")
    assert page.input_value("#pick") == "1"
    page.select_option("#pick", "1")
    page.click('[data-tab="2"]')
    assert "customer_display_name" in page.inner_text("#city aside")
    page.click("[data-sim]")
    if len(sys.argv) > 2:
        page.screenshot(path=sys.argv[2])
    page.click("#city aside [data-l]")
    assert page.locator("#city mark").count()
    for id in ["flat", "focus", "all", "rotate", "plus", "minus", "reset", "replay"]:
        page.click("#city #" + id)
    page.keyboard.press("Escape")
    page.wait_for_selector("#city", state="detached")
    print(errors)
    assert not errors
    page.locator("[name=finding]").first.check()
    page.check("#mapping-confirm")
    page.click("#build-candidate")
    page.wait_for_selector("#steps [data-step=review][aria-current]")
    page.click("#city-open")
    page.click("#compare")
    page.wait_for_selector('#city aside h3:text("Proposed links")')
    page.click("#compare")
    page.select_option("#pick", "1")
    page.click('#city [data-fun="0"]')
    assert "Static reachability" in page.inner_text("#city aside")
    page.set_viewport_size(dict(width=390, height=844))
    page.click("#city #close")
    assert not errors, errors
    page.set_viewport_size(dict(width=1360, height=820))
    page.reload()
    page.wait_for_selector("#source-folder", state="attached")
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for i in range(12):
            folder = root / f"pkg{i//3}"
            folder.mkdir(exist_ok=True)
            (folder / f"module{i}.py").write_text(
                f"from pkg{((i+1)%12)//3}.module{(i+1)%12} import run as work\ndef run():\n    return work()\n"
            )
        page.set_input_files("#source-folder", str(root))
        page.locator("[data-source-path]").nth(11).wait_for(state="attached")
        page.click("#city-open")
        assert "12 files / 4 districts" in page.inner_text("#city header")
        page.click("#groups")
        page.locator("#city canvas").click(position=dict(x=90, y=85))
        assert page.input_value("#district") != "0"
        page.click("#reset")
        page.fill("#query", "module4.py")
        page.click("#ask")
        page.locator("#city aside button").first.click()
        assert "module4.py" in page.inner_text("#city aside")
        page.select_option("#depth", "4")
        page.click("#focus")
        page.click("#flat")
        page.click("#flat")
        assert not errors, errors
        if len(sys.argv) > 3:
            page.screenshot(path=sys.argv[3])
