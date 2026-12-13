"""Optional browser smoke test. Pass a local 2-track calibration HTML with a flagged word."""
import json
from pathlib import Path
import sys
import tempfile
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import karaoke

with sync_playwright() as pw, tempfile.TemporaryDirectory() as temp:
    browser = pw.chromium.launch(channel="chrome",headless=True)
    page = browser.new_page()
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(Path(sys.argv[1]).resolve().as_uri())
    page.wait_for_function("document.querySelector('audio').readyState>=1")
    for w in (1440,1024,768,390):
        page.set_viewport_size({"width":w,"height":850})
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
    initial = page.locator(".warn").count()
    assert initial
    page.locator(".warn").first.click()
    page.wait_for_function("!document.querySelector('audio').paused")
    page.select_option("#source","voice")
    page.wait_for_function("document.querySelector('audio').readyState>=1")
    page.select_option("#speed",".75")
    page.click("#later")
    page.click("#confirm")
    assert page.locator(".warn").count()==initial-1
    with page.expect_download() as evt:
        page.click("#save")
    target = Path(temp)/"download.json"
    evt.value.save_as(target)
    data = json.loads(target.read_text(encoding="utf8"))
    assert data["review_count"]==initial-1
    assert "Dialogue:" in karaoke.render(data)
    assert not errors,errors
    print("4 viewports, track swap, playback, time edit, confirmation, download, ASS OK")
    browser.close()
