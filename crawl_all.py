"""
네이버페이 전체 크롤링 (세션 재사용 + 헤드리스)
- 2025년 4월 1일까지 수집
"""
import asyncio
import csv
import re
from datetime import datetime
from playwright.async_api import async_playwright

# 설정
CUTOFF_DATE = datetime(2025, 4, 1)
OUTPUT_FILE = "naver_pay_2025.csv"
SESSION_FILE = "naver_session.json"

async def crawl_all():
    results = []

    async with async_playwright() as p:
        # 헤드리스 모드 + 저장된 세션 사용
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(storage_state=SESSION_FILE)
        page = await context.new_page()

        try:
            page_num = 1
            stop_crawling = False
            seen_ids = set()

            print(f">>> 크롤링 시작 (목표: {CUTOFF_DATE.date()} 이후)")
            print("=" * 60)

            while not stop_crawling:
                # 결제 내역 페이지
                await page.goto(
                    f"https://pay.naver.com/pc/history?page={page_num}",
                    wait_until="networkidle"
                )

                # paymentId만 먼저 추출 (페이지 이동 전에)
                payment_ids = await page.evaluate("""
                    () => {
                        const links = document.querySelectorAll('a[href*="orders.pay.naver.com/instantPay/detail"]');
                        const ids = [];
                        links.forEach(link => {
                            const match = link.href.match(/detail\\/([A-Z0-9]+)\\?/);
                            if (match) ids.push(match[1]);
                        });
                        return [...new Set(ids)];  // 중복 제거
                    }
                """)

                if not payment_ids:
                    print(f">>> [Page {page_num}] 더 이상 항목 없음. 종료.")
                    break

                print(f">>> [Page {page_num}] {len(payment_ids)}개 항목 처리 중...")

                for payment_id in payment_ids:
                    # 중복 체크
                    if payment_id in seen_ids:
                        continue
                    seen_ids.add(payment_id)

                    # 영수증 페이지 방문
                    receipt_url = f"https://pay.naver.com/receipts/offline?paymentId={payment_id}"

                    try:
                        await page.goto(receipt_url, wait_until="networkidle", timeout=15000)
                    except:
                        print(f"    ⚠ 페이지 로드 실패: {payment_id}")
                        continue

                    # 데이터 추출
                    data = await page.evaluate("""
                        () => {
                            const getField = (label) => {
                                const dt = [...document.querySelectorAll('dt')].find(
                                    el => el.textContent.includes(label)
                                );
                                return dt?.nextElementSibling?.textContent.trim() || '';
                            };

                            return {
                                거래일시: getField('거래일시'),
                                상호명: getField('상호명'),
                                대표자명: getField('대표자명'),
                                사업자등록번호: getField('사업자 등록번호'),
                                전화번호: getField('전화번호'),
                                사업장주소: getField('사업장 주소'),
                                상품금액: getField('상품금액'),
                            };
                        }
                    """)

                    # 날짜 확인
                    if data['거래일시']:
                        try:
                            date_str = data['거래일시'].split()[0]
                            tx_date = datetime.strptime(date_str, "%Y.%m.%d")

                            if tx_date < CUTOFF_DATE:
                                print(f"    [Stop] {tx_date.date()} - 기준일 이전 도달")
                                stop_crawling = True
                                break

                            data['paymentId'] = payment_id
                            results.append(data)
                            print(f"    ✓ {data['거래일시'][:10]} | {data['상호명'][:15]:<15} | {data['상품금액']}")

                        except Exception as e:
                            print(f"    ⚠ 날짜 파싱 실패: {payment_id}")
                            data['paymentId'] = payment_id
                            results.append(data)
                    else:
                        # 거래일시 없어도 일단 저장
                        data['paymentId'] = payment_id
                        results.append(data)
                        print(f"    ? {payment_id} | 거래일시 없음")

                page_num += 1

            # CSV 저장
            print("\n" + "=" * 60)
            print(f">>> 수집 완료: {len(results)}건")

            if results:
                fieldnames = ['paymentId', '거래일시', '상호명', '대표자명',
                              '사업자등록번호', '전화번호', '사업장주소', '상품금액']

                with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(results)

                print(f">>> CSV 저장: {OUTPUT_FILE}")

        except Exception as e:
            print(f"!!! 에러: {e}")
            import traceback
            traceback.print_exc()

            # 에러 발생해도 수집된 데이터 저장
            if results:
                fieldnames = ['paymentId', '거래일시', '상호명', '대표자명',
                              '사업자등록번호', '전화번호', '사업장주소', '상품금액']
                with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(results)
                print(f">>> 중간 저장: {len(results)}건")

        finally:
            await browser.close()

    return results

if __name__ == "__main__":
    asyncio.run(crawl_all())
