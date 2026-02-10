"""
네이버페이 페이지 구조 테스트 스크립트
- GUI 모드로 로그인 후 페이지 구조 확인
"""
import asyncio
from playwright.async_api import async_playwright
import re

# 사용자 정보 (naver_pay_crawler.py에서 가져옴)
NAVER_ID = "cheon43"
NAVER_PW = "QPalzm!!05"

async def test_page_structure():
    async with async_playwright() as p:
        # GUI 모드로 실행 (로그인 확인용)
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()

        try:
            # 1. 로그인
            print("=" * 60)
            print("[1] 네이버 로그인 시도...")
            print("=" * 60)

            await page.goto("https://nid.naver.com/nidlogin.login")
            await page.fill("#id", NAVER_ID)
            await page.fill("#pw", NAVER_PW)
            await page.click("#log\\.login")

            # 로그인 완료 대기 (캡차/2FA 발생 시 수동 처리)
            print(">>> 캡차/2FA 발생 시 수동으로 처리하세요...")
            await page.wait_for_timeout(5000)

            # 로그인 성공 확인
            if "nid.naver.com" in page.url:
                print(">>> 아직 로그인 페이지입니다. 수동 로그인 대기중...")
                await page.wait_for_url("**", timeout=60000)

            print(f">>> 현재 URL: {page.url}")

            # 2. 결제 내역 페이지 분석
            print("\n" + "=" * 60)
            print("[2] 결제 내역 페이지 분석 (page=1)")
            print("=" * 60)

            await page.goto("https://pay.naver.com/pc/history?page=1")
            await page.wait_for_load_state("networkidle")

            # 결제 항목 링크 수집
            links = await page.query_selector_all('a[href*="orders.pay.naver.com/instantPay/detail"]')
            print(f">>> 결제 항목 수: {len(links)}개")

            # 첫 번째 항목 정보 출력
            if links:
                first_link = links[0]
                href = await first_link.get_attribute("href")
                text = await first_link.inner_text()
                print(f">>> 첫 번째 항목:")
                print(f"    - href: {href}")
                print(f"    - text: {text}")

                # paymentId 추출
                match = re.search(r'detail/([A-Z0-9]+)\?', href)
                if match:
                    payment_id = match.group(1)
                    print(f"    - paymentId: {payment_id}")

            # 페이지네이션 확인
            print("\n>>> 페이지네이션 분석:")
            pagination = await page.query_selector_all('.pagination a, .paging a, [class*="page"] a')
            print(f"    - 페이지네이션 링크 수: {len(pagination)}개")

            # 전체 페이지 수 추정
            page_numbers = await page.eval_on_selector_all(
                'a[href*="page="]',
                'els => els.map(el => el.href.match(/page=(\\d+)/)?.[1]).filter(Boolean)'
            )
            if page_numbers:
                max_page = max(int(p) for p in page_numbers)
                print(f"    - 발견된 최대 페이지: {max_page}")

            # 3. 영수증 페이지 분석
            if links:
                print("\n" + "=" * 60)
                print("[3] 영수증 페이지 분석")
                print("=" * 60)

                href = await links[0].get_attribute("href")
                match = re.search(r'detail/([A-Z0-9]+)\?', href)
                if match:
                    payment_id = match.group(1)
                    receipt_url = f"https://pay.naver.com/receipts/offline?paymentId={payment_id}"

                    print(f">>> 영수증 URL: {receipt_url}")
                    await page.goto(receipt_url)
                    await page.wait_for_load_state("networkidle")

                    # dt/dd 구조 확인
                    fields = [
                        ("거래일시", "//dt[contains(text(),'거래일시')]/following-sibling::dd"),
                        ("상호명", "//dt[contains(text(),'상호명')]/following-sibling::dd"),
                        ("대표자명", "//dt[contains(text(),'대표자명')]/following-sibling::dd"),
                        ("사업자등록번호", "//dt[contains(text(),'사업자 등록번호')]/following-sibling::dd"),
                        ("전화번호", "//dt[contains(text(),'전화번호')]/following-sibling::dd"),
                        ("사업장주소", "//dt[contains(text(),'사업장 주소')]/following-sibling::dd"),
                        ("상품금액", "//dt[contains(text(),'상품금액')]/following-sibling::dd"),
                    ]

                    print(">>> 영수증 필드 확인:")
                    for name, xpath in fields:
                        try:
                            el = await page.query_selector(f"xpath={xpath}")
                            if el:
                                text = await el.inner_text()
                                print(f"    ✓ {name}: {text}")
                            else:
                                print(f"    ✗ {name}: NOT FOUND")
                        except Exception as e:
                            print(f"    ✗ {name}: ERROR - {e}")

            # 4. 결과 요약
            print("\n" + "=" * 60)
            print("[결과 요약]")
            print("=" * 60)
            print(f"- 결제 내역 페이지: {'✓ 접근 가능' if links else '✗ 접근 불가'}")
            print(f"- 항목 수: {len(links)}개")
            print(f"- 영수증 페이지: 확인 완료")

            # 세션 저장 (향후 헤드리스 사용을 위해)
            await context.storage_state(path="naver_session.json")
            print("\n>>> 세션 저장됨: naver_session.json")

            input("\n>>> Enter 키를 눌러 종료...")

        except Exception as e:
            print(f"!!! 에러 발생: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(test_page_structure())
