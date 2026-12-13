"""Optional browser test for the bundled demo."""
from pathlib import Path
import tempfile
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='chrome', headless=True)
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((Path(__file__).resolve().parents[1]/"build/demo/listen.html").as_uri())
    page.wait_for_function("document.querySelector('audio').readyState>=1")
    for w in (1440,1024,768,390):
        page.set_viewport_size({"width": w, "height": 860})
        page.wait_for_timeout(400)
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if w==1024:
            page.screenshot(path=str(Path(tempfile.gettempdir())/"score-review-demo.png"))
        page.locator('#tabs button').nth(1).click()
        assert "半步" in page.locator('#shot').inner_text()
        page.locator('#events button').last.click()
        assert page.locator('#clock').inner_text().startswith("9.00")
        page.locator('#play').click()
        page.wait_for_function("document.querySelector('#shot').textContent.includes('留下')",timeout=5000)
        page.locator('#play').click()
        page.locator('#copy').click()
        page.wait_for_function("document.querySelector('#copy').textContent.includes('已复制') || document.querySelector('#copy').textContent.includes('手动')")
        print(w, page.locator('#copy').inner_text())
        page.locator('#tabs button').first.click()
    assert not errors, errors
    browser.close()
