"""Chromium touch emulation with a real local document. No Apple device claims."""

from pathlib import Path
import os, json, signal, subprocess, sys
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]).resolve()
out.mkdir()
chrome = os.environ.get("CHROME") or next(
    (Path.home() / "Library/Caches/ms-playwright").glob(
        "chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell"
    ),
    None,
)
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=str(chrome) if chrome else None,
        args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
    )
    for width, height in [(390, 844), (1024, 768)]:
        home = out / str(width)
        proc = subprocess.Popen(
            [root / "launch", "--port", "0"],
            env=dict(os.environ, LILIPLI_HOME=str(home)),
            cwd=out,
            stdout=subprocess.PIPE,
            stderr=(out / f"{width}.log").open("w"),
            text=True,
        )
        try:
            url = proc.stdout.readline().strip().split()[-1]
            p = browser.new_page(
                viewport=dict(width=width, height=height), has_touch=True, is_mobile=True
            )
            p.set_default_timeout(7000)
            p.goto(url)

            def wait():
                p.wait_for_selector("body[data-busy=no]")
                assert not p.locator("#status.error").count(), p.inner_text("#status")

            wait()
            p.tap("[data-mode=rect]")
            for x, y in [(0.2, 0.2), (0.76, 0.7)]:
                svg = p.locator("#map")
                svg.scroll_into_view_if_needed()
                rect = svg.bounding_box()
                svg.tap(position=dict(x=x * rect["width"], y=y * rect["height"]))
                wait()
            assert "1 panel" in p.inner_text("#meta")
            p.tap("#add")
            wait()
            p.tap("#drop")
            wait()
            p.tap("#copy")
            wait()
            p.tap("#mirror")
            wait()
            p.tap("#delete")
            wait()
            p.tap("#save")
            wait()
            d = json.loads((home / "v1.json").read_bytes())["design"]
            assert len(d["panels"]) == 1 and len(d["panels"][0]["edges"]) == 4
            p.reload()
            wait()
            assert p.input_value("#versions") == "1"
            assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            p.screenshot(path=out / f"{width}.png", full_page=True)
            print(width, height, p.inner_text("#meta"), flush=True)
            p.tap("#new")
            wait()
            p.select_option("#avatar", value="1")
            wait()
            p.tap("#shoulder")
            wait()
            p.tap("#home")
            wait()
            scene = p.locator("#scene")
            scene.scroll_into_view_if_needed()
            box = scene.bounding_box()
            scale = min(box["width"] / 650, box["height"] / 970)
            for x, y in [(-50, 360), (40, 365), (30, 435), (-45, 445)]:
                scene.tap(
                    position=dict(
                        x=box["width"] / 2 + x * scale, y=box["height"] / 2 + (y - 400) * scale
                    )
                )
                wait()
            p.tap("#close3")
            wait()
            p.tap("#flatten")
            wait()
            assert "1 panel" in p.inner_text("#meta")
            p.tap("#save")
            wait()
            design = json.loads((home / "v2.json").read_bytes())["design"]
            assert len(design["panels"][0]["patch"]["anchors"]) == 4
            p.screenshot(path=out / f"{width}-form.png", full_page=True)
            print(width, height, design["form"], flush=True)
            p.close()
        finally:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=10) == 0
    browser.close()
