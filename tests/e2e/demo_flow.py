"""데모데이 시연 흐름을 실제 브라우저로 점검합니다.

사전 조건: `make demo` 후 `make run`으로 서버가 떠 있어야 합니다. 상태를 바꾸므로 끝나면 `make demo`로 되돌립니다.
실행: `make e2e`  (playwright와 Chrome 필요)
"""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = os.environ.get("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def api(base: str, path: str):
    return json.load(urllib.request.urlopen(f"{base}{path}"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8600")
    base = ap.parse_args().base
    checks: list[tuple[str, bool]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME if Path(CHROME).exists() else None, headless=True)
        page = browser.new_page(viewport={"width": 1512, "height": 1000})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # 1~4: 기준일 9/30 화면들이 오류 없이 열리는지
        page.goto(f"{base}/"); page.evaluate("localStorage.setItem('ieum.asOf','2026-09-30')")
        for path in ["/", "/programs", "/review", "/leads", "/contacts", "/content", "/analytics", "/policies", "/onsite"]:
            page.goto(f"{base}{path}"); page.wait_for_timeout(900)
        checks.append(("모든 화면 열림", not errors))

        # 2: 검토함 단축키 승인
        page.goto(f"{base}/review"); page.wait_for_timeout(1200)
        before = len(api(base, "/api/messages"))
        page.keyboard.press("a"); page.wait_for_timeout(1200)
        checks.append(("검토함 A 키 승인", len(api(base, "/api/messages")) == before - 1))

        # 4: 초대 추천 → 요청 초안
        page.goto(f"{base}/onsite"); page.wait_for_timeout(1200)
        page.get_by_text("초대 추천", exact=True).click(); page.wait_for_timeout(1200)
        page.get_by_role("button", name="요청 초안 만들기").click(); page.wait_for_timeout(1500)
        checks.append(("초대 요청 초안 생성", any(m["kind"] == "colleague_invite" for m in api(base, "/api/messages?event=E07"))))

        # 5: 기준일 이동 → 체크인 → 메모(후속 연락 약속) → 리드
        page.get_by_text("참가자 · 현장 메모", exact=True).click(); page.wait_for_timeout(600)
        page.get_by_role("button", name="기준일을 행사일로").click(); page.wait_for_timeout(800)
        code = next(a["code"] for a in api(base, "/api/onsite/E07?as_of=2026-10-22")["attendees"] if not a["checked_in_at"])
        page.get_by_role("button", name="체크인 화면").click(); page.wait_for_timeout(1000)
        page.fill("input[placeholder='입장 코드 6자리']", code); page.get_by_role("button", name="확인").click(); page.wait_for_timeout(1200)
        checks.append(("입구 체크인", page.locator("text=입장 확인").count() == 1))
        page.fill("textarea", "e2e: 견적 요청"); page.get_by_text("후속 연락을 약속했습니다").click()
        page.get_by_role("button", name="메모 저장").click(); page.wait_for_timeout(1200)
        leads = api(base, "/api/leads?as_of=2026-10-22")
        checks.append(("현장 약속 → P1 리드", any(l["priority"] == 1 and "현장에서 후속 연락 약속" in l["reasons"] for l in leads)))
        checks.append(("브라우저 오류 없음", not errors))
        browser.close()

    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
