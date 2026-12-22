"""post.json + theme.json → 카드 이미지(1.jpg, 2.jpg ...). editor.html의 디자인을 그대로 씀.

사용: python render.py posts/2026-11-07
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent


def render(post_dir):
    post_dir = Path(post_dir)
    post = json.loads((post_dir / "post.json").read_text(encoding="utf-8"))
    theme = json.loads((ROOT / "theme.json").read_text(encoding="utf-8"))
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))  # 비워두면 playwright 기본 크롬
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.goto((ROOT / "editor.html").resolve().as_uri() + "#render")
        n = page.evaluate("([p, t]) => window.show(p, t)", [post, theme])
        paths = []
        for i, card in enumerate(page.locator(".card").all(), 1):
            path = post_dir / f"{i}.jpg"
            card.screenshot(path=str(path), type="jpeg", quality=92)  # 인스타 API는 JPEG만 받음
            paths.append(path)
        browser.close()
    assert len(paths) == n
    return paths


if __name__ == "__main__":
    for path in render(sys.argv[1]):
        print(path)
