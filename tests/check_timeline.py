"""Local Playwright round trip on a timeline containing at least one free shot."""
import json
from pathlib import Path
import sys
import time

from playwright.sync_api import sync_playwright

folder = Path(sys.argv[1]).resolve()
target = Path(sys.argv[2]).resolve()
if target.exists():
    raise ValueError("请选择新的导出文件")
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome",headless=True)
    page = browser.new_page()
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto((folder/"时间线.html").as_uri())
    def until(condition):
        for _ in range(100):
            if page.evaluate(condition):
                return
            time.sleep(.05)
        raise AssertionError((condition,errors))
    until("master.readyState>=2 && src.readyState>=2")
    for width in (390,820,1360):
        page.set_viewport_size({"width":width,"height":900})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    n = page.evaluate("items.findIndex(t=>t.low<t.high)")
    assert n>=0
    page.locator("#rail button").nth(n).click()
    until("src.readyState>=2")
    page.click("#next" if page.is_enabled("#next") else "#prev")
    page.click("#play")
    until("!src.paused && src.currentTime>0")
    page.screenshot(path=str(target.with_suffix(".png")),full_page=True)
    with page.expect_download() as evt:
        page.click("#save")
    evt.value.save_as(target)
    data = json.loads(target.read_text(encoding="utf8"))
    assert abs(data["offset_frames"][n])==1
    page.click("#reset")
    assert page.evaluate("items.every(t=>t.offset===0)")
    assert not errors,errors
    print("OK",data["offset_frames"])
    browser.close()
