"""Optional offline UI test. Run playwright install chromium --only-shell first."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for width in (360, 1280):
        page = browser.new_page(viewport={"width": width, "height": 760}, offline=True)
        page.set_default_timeout(10000)
        page.on("pageerror", lambda err: print(err))
        page.goto((root/"index.html").as_uri())
        page.click("#demo")
        page.wait_for_selector("text=4 findings")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_input_files("#files", root/"tests/Fine/Source/Fine/Door.h")
        page.wait_for_selector("text=0 findings")
        with page.expect_file_chooser() as picker:
            page.click("#pickFolder")
        picker.value.set_files(root/"tests/Broken")
        page.wait_for_selector("text=Move the generated include")
        page.click("summary")
        duplicate='#include "Example.generated.h"\n#include "Example.generated.h"\nUCLASS()\nclass AExample { GENERATED_BODY() };'
        page.fill("#code",duplicate)
        page.click("#check")
        page.wait_for_selector("#apply")
        assert "Duplicate generated" in page.inner_text("#output")
        page.fill("#query","no-match")
        assert page.inner_text("#hits")=="0 / 1"
        page.click("#apply")
        page.wait_for_selector("text=0 findings")
        assert page.input_value("#code").count("generated.h")==1
        page.fill("#code",'#if DEBUG\n'+duplicate+'\n#endif')
        page.click("#check")
        page.wait_for_selector("#check:enabled")
        assert not page.is_visible("#apply")
        page.fill("#code","UFUNCTION(Server, Client, Reliable, Unreliable) void Run();")
        page.click("#check")
        page.wait_for_selector("text=2 findings")
        page.fill("#code", '#include "Example.generated.h"\nUCLASS()\nclass AExample { GENERATED_BODY() };')
        page.click("#check")
        page.wait_for_selector("text=0 findings")
        for code, expected in (
            ('UENUM()\nenum class EKind : uint8 { A };', 0),
            ('#include "Example.generated.h"\n#if NEW\n#include "Other.h"\n#endif\nUCLASS()\nclass AExample { GENERATED_BODY() };', 0),
            ('#include "Example.generated.h"\n#include "Other.h"\nUCLASS()\nclass AExample { GENERATED_BODY() };', 1),
            ('UCLASS()\nclass AExample { GENERATED_BODY() };', 1),
            ('#include "Example.generated.h"\nUENUM()\nenum class EKind : uint8 { A };', 0)):
            page.fill("#code", code)
            page.click("#check")
            page.wait_for_selector("#check:enabled")
            page.wait_for_selector(f"text={expected} finding")
        with page.expect_download() as download:
            page.click("#save")
        assert "0 findings" in download.value.path().read_text()
        page.set_input_files("#files", {"name":"large.h", "mimeType":"text/plain", "buffer":b" " * 4194305})
        page.wait_for_selector("text=1 skipped")
        page.click("#lang")
        page.click("#demo")
        page.wait_for_selector("text=Nálezy 4")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.evaluate("Object.defineProperty(navigator,'clipboard',{value:undefined})")
        page.click("#ai")
        assert "Lamp.h" in page.input_value("#fallback")
        page.close()
        print("Offline browser checks passed at", width)
    browser.close()

import tempfile
import sys
sys.path.insert(0,str(root))
import project_insights as pi
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    path=Path(tmp)/'map.html'
    path.write_text(pi.graph(pi.index(root/'tests/Fine')),encoding='utf8')
    browser=pw.chromium.launch()
    page=browser.new_page(offline=True)
    page.goto(path.as_uri())
    page.click('#list button:has-text("Door.h")')
    assert 'Door.cpp' in page.inner_text('#impact')
    page.select_option('#mode','Methods')
    page.fill('#query','Slam')
    page.click('#list button')
    assert 'ADoor::Slam' in page.inner_text('#title')
    browser.close()
