"""Exercise a local one-shot or batch delivery in headless Chrome."""
from pathlib import Path
import argparse
import json
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("folder", type=Path)
parser.add_argument("--screenshot", type=Path)
args = parser.parse_args()
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1240, "height": 840})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script("""Object.defineProperty(navigator,'clipboard',
        {value:{writeText:async t=>window.copied=t}})""")
    page.goto((args.folder.resolve() / "分镜试听.html").as_uri())
    page.wait_for_function("audio.readyState>=1", timeout=10000)
    parts = page.evaluate("parts")
    assert parts
    assert abs(page.evaluate("audio.duration") * 1000 - parts[-1]["end_ms"]) <= 1
    buttons = page.locator("#list button")
    assert buttons.count() == len(parts)
    for i, part in enumerate(parts):
        buttons.nth(i).click()
        assert abs(page.evaluate("audio.currentTime")*1000-part["start_ms"]) < 1
        expected = (args.folder / part["file"]).read_text(encoding="utf8")
        assert page.locator("#prompt").text_content() == expected
        if part.get("trim_ms"):
            assert "保留前 " in page.locator("#meta").text_content()
        page.locator("#copy").click()
        assert page.evaluate("window.copied") == expected
    assert page.locator("#next").is_disabled()
    i = max(0,min(len(parts)-2, len(parts)*7//10))
    buttons.nth(i).click()
    if len(parts)>1:
        page.locator("#next").click()
        page.locator("#prev").click()
    else:
        assert page.locator("#prev").is_disabled()
    assert page.evaluate("index") == i
    page.locator("#loop").click()
    page.locator("#play").click()
    page.wait_for_function("!audio.paused && audio.readyState >= 2")
    page.evaluate("audio.currentTime=parts[index].end_ms/1000+0.01")
    page.wait_for_function("audio.currentTime*1000<parts[index].end_ms", timeout=3000)
    page.locator("#play").click()
    assert page.evaluate("index") == i
    page.locator("#loop").click()
    rows = page.evaluate("data.rows")
    if rows:
        row = min(rows, key=lambda x: abs(x[0]-parts[i]["start_ms"]))
        page.locator("#seek").evaluate("""(slider,ms)=>{
            slider.value=ms;slider.dispatchEvent(new Event('input'))}""", row[0])
        assert page.locator("#caption").text_content() == row[2]
    if args.screenshot:
        page.screenshot(path=str(args.screenshot))
    for width in (1240, 760, 390, 320):
        page.set_viewport_size({"width":width,"height":840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    print(len(parts), "prompts, mock clipboard, navigation, loop, captions and widths OK")
    browser.close()
