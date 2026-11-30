"""docs/architecture/diagram.html → docs/architecture/architecture.png (2배 해상도).

필요: playwright (pip install playwright) 와 Chrome. `make diagram`으로 실행합니다.
"""

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "architecture" / "diagram.html"
OUT = ROOT / "docs" / "architecture" / "architecture.png"
CHROME = os.environ.get("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME if Path(CHROME).exists() else None, headless=True)
    page = browser.new_page(viewport={"width": 1680, "height": 1200}, device_scale_factor=2)
    page.goto(SRC.as_uri())
    page.wait_for_timeout(1500)  # 웹 폰트 로딩
    page.locator("#diagram").screenshot(path=str(OUT))
    browser.close()
print(OUT, file=sys.stderr)
