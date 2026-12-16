"""Smoke test the static Pages site locally or at a provided deployment URL."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--url", default=(root/"site/index.html").as_uri())
p.add_argument("--proxy")
args = p.parse_args()
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome",headless=True,
                                 proxy={"server":args.proxy} if args.proxy else None)
    page = browser.new_page(reduced_motion="reduce")
    errors,tracks = [],[]
    page.on("request",lambda r:tracks.append(r.url) if r.url.endswith(("/platform.wav","/preview.m4a")) else None)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.add_init_script("""Object.defineProperty(navigator,'clipboard',
        {value:{writeText:async text=>window.copied=text}})""")
    response = page.goto(args.url,wait_until="domcontentloaded",timeout=30000)
    if response:
        assert response.ok, response.status
    page.wait_for_function("document.querySelector('audio')?.readyState >= 1",timeout=18000)
    assert abs(page.evaluate("audio.duration")-15)<.01
    assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
    for width in (1440,1024,820,768,390,320):
        page.set_viewport_size({"width":width,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for i,t in enumerate((0,4,10)):
            button = page.locator(".shots button").nth(i)
            button.click()
            assert abs(page.evaluate("audio.currentTime")-t)<.05
            page.locator("#copy").click()
            assert page.evaluate("window.copied===score.shots[active].prompt")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#show").click()
    page.locator("#copy-all").click()
    assert page.evaluate("window.copied===score.full")
    page.keyboard.press("Escape")
    page.locator("#seek").evaluate("(el)=>{el.value=3850;el.dispatchEvent(new Event('input'))}")
    page.locator("#play").click()
    page.wait_for_function("active===1 && !audio.paused",timeout=8000)
    page.locator("#play").click()
    assert page.locator("#install .path").inner_text()=="music-storyboard/SKILL.md"
    assert page.locator("#modes button").count()==7
    for i in range(7):
        page.locator("#modes button").nth(i).click()
        page.locator("#copy-brief").click()
        assert page.evaluate("window.copied.startsWith('请使用音乐分镜') && window.copied===saved[chosen]")
    page.locator("#request").fill("custom")
    page.locator("#reset").click()
    assert page.locator("#request").input_value().startswith("请使用音乐分镜")
    page.evaluate("() => { navigator.clipboard.writeText=()=>Promise.reject(new Error('test fallback')) }")
    page.locator("#copy").click()
    assert page.locator("#dialog").is_visible()
    assert page.evaluate("getSelection().toString().includes('竖屏')")
    assert not errors,errors
    if args.url.startswith(("https://","http://")):
        assert len(tracks)==1,tracks
        if page.evaluate("""!!audio.canPlayType('audio/mp4; codecs="mp4a.40.2"')"""):
            assert tracks[0].endswith("/preview.m4a"),tracks
    print("PASS",args.url,"6 widths, audio, seek, shots, copy payloads, fallback, 7 editable briefs")
    browser.close()
