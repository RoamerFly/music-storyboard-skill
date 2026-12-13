"""Optional local browser check with an exported review and its sibling MP4."""
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

folder = Path(sys.argv[1]).resolve()
review = json.loads((folder/"动作核验.json").read_text(encoding="utf8"))
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome",headless=True)
    page = browser.new_page()
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto((folder/"动作复核.html").as_uri())
    page.wait_for_function("document.querySelector('video').readyState>=2",timeout=8000)
    for w in (1280,800,390):
        page.set_viewport_size({"width":w,"height":850})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
    events = sorted(review["events"],key=lambda e:e["target_frame"])
    assert page.locator("#events .item").count()==len(events)
    for i,event in enumerate(events):
        page.locator("#events .item").nth(i).click()
        page.wait_for_function("n=>current()===n && !video.seeking",arg=event["target_frame"])
    if events and events[-1]["target_frame"]>0:
        page.click("#prev")
        page.wait_for_function("n=>current()===n",arg=events[-1]["target_frame"]-1)
        page.click("#next")
        page.wait_for_function("n=>current()===n",arg=events[-1]["target_frame"])
    flags = review.get("vocal_flags",[])
    assert page.locator("#vocals .item").count()==len(flags)
    if flags:
        page.locator("#vocals .item").first.click()
        page.wait_for_function("n=>current()===n && !video.seeking",arg=flags[0]["start_frame"])
    page.select_option("#rate",".5")
    page.click("#replay")
    page.wait_for_function("!video.paused && video.playbackRate===.5")
    assert not errors,errors
    print("OK",len(events),"events",page.locator("#takes .item").count(),"singer shots")
    browser.close()
