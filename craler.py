# naver_pay_crawler.py
# 네이버페이 결제 내역 크롤링 스크립트 (헤드리스 모드 지원)

import asyncio
import json
from datetime import datetime
from playwright.async_api import async_playwright
import csv

class NaverPayCrawler:
    def __init__(self, headless=True):
        self.headless = headless
        self.username = "cheon43"  # 당신의 네이버 아이디
        self.password = "YOUR_PASSWORD"  # 비밀번호 (환경변수로 관리 권장)
        self.results = []
        self.target_month = 4  # 4월까지만 수집
        self.target_year = 2025
        
    async def run(self):
        async with async_playwright() as p:
            # 헤드리스 모드로 브라우저 실행
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                # 1단계: 로그인
                print("[1/3] 네이버 로그인 중...")
                await self.login(page)
                
                # 2단계: 결제 내역 페이지 순회
                print("[2/3] 결제 내역 수집 중...")
                await self.crawl_payment_history(page)
                
                # 3단계: 결과 저장
                print("[3/3] 데이터 저장 중...")
                await self.save_results()
                
                print(f"✅ 완료! 총 {len(self.results)}건 수집됨")
                
            finally:
                await browser.close()
    
    async def login(self, page):
        """네이버 로그인"""
        await page.goto("https://nid.naver.com/nidlogin.login", wait_until="networkidle")
        
        # 아이디 입력
        await page.fill("#id", self.username)
        await page.fill("#pw", self.password)
        
        # 로그인 버튼 클릭
        await page.click("#log\\.login")
        
        # 로그인 완료 대기
        await page.wait_for_url("**", wait_until="networkidle", timeout=30000)
        print("   ✓ 로그인 완료")
    
    async def crawl_payment_history(self, page):
        """결제 내역 크롤링"""
        page_num = 1
        max_pages = 86  # 총 페이지 수
        
        while page_num <= max_pages:
            print(f"   페이지 {page_num}/{max_pages} 처리 중...")
            
            # 페이지 방문
            await page.goto(
                f"https://pay.naver.com/pc/history?page={page_num}",
                wait_until="networkidle"
            )
            
            # 결제 항목들의 링크 추출
            detail_links = await page.eval_on_selector_all(
                'a[href*="orders.pay.naver.com/instantPay/detail"]',
                "elements => elements.map(el => el.href)"
            )
            
            # 중복 제거
            detail_links = list(set(detail_links))
            
            for link in detail_links:
                # paymentId 추출
                import re
                match = re.search(r'detail/([A-Z0-9]+)\?', link)
                if not match:
                    continue
                    
                payment_id = match.group(1)
                
                # 영수증 페이지 방문
                receipt_data = await self.fetch_receipt(page, payment_id)
                
                if receipt_data:
                    # 4월 이전인지 확인
                    trans_date = receipt_data.get('거래일시', '')
                    if not self.is_valid_date(trans_date):
                        print(f"   ⛔ {trans_date} - 4월 이전이므로 중단")
                        return
                    
                    self.results.append(receipt_data)
                    print(f"   ✓ {receipt_data.get('상호명', 'N/A')} - {receipt_data.get('금액', 'N/A')}")
            
            page_num += 1
    
    async def fetch_receipt(self, page, payment_id):
        """영수증 정보 추출"""
        try:
            receipt_url = f"https://pay.naver.com/receipts/offline?paymentId={payment_id}"
            await page.goto(receipt_url, wait_until="networkidle", timeout=15000)
            
            # 영수증 데이터 추출
            receipt_data = await page.evaluate("""
                () => {
                    const getText = (selector) => {
                        const el = document.evaluate(
                            `//*[contains(text(), '${selector}')]/following-sibling::*`,
                            document,
                            null,
                            XPathResult.FIRST_ORDERED_NODE_TYPE,
                            null
                        ).singleNodeValue;
                        return el ? el.textContent.trim() : 'N/A';
                    };
                    
                    return {
                        '거래일시': document.evaluate(
                            "//dt[contains(text(), '거래일시')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A',
                        
                        '상호명': document.evaluate(
                            "//dt[contains(text(), '상호명')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A',
                        
                        '대표자명': document.evaluate(
                            "//dt[contains(text(), '대표자명')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A',
                        
                        '사업자등록번호': document.evaluate(
                            "//dt[contains(text(), '사업자 등록번호')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A',
                        
                        '전화번호': document.evaluate(
                            "//dt[contains(text(), '전화번호')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A',
                        
                        '사업장주소': document.evaluate(
                            "//dt[contains(text(), '사업장 주소')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A',
                        
                        '금액': document.evaluate(
                            "//dt[contains(text(), '상품금액')]/following-sibling::dd[1]",
                            document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null
                        ).singleNodeValue?.textContent.trim() || 'N/A'
                    };
                }
            """)
            
            return receipt_data
            
        except Exception as e:
            print(f"   ⚠️  영수증 추출 실패: {payment_id} - {str(e)}")
            return None
    
    def is_valid_date(self, date_str):
        """4월 이상인지 확인"""
        try:
            # 형식: "2026.01.22 20:36:35"
            date_obj = datetime.strptime(date_str.split()[0], "%Y.%m.%d")
            
            # 2025년 4월 1일 이상인지 확인
            cutoff = datetime(2025, 4, 1)
            return date_obj >= cutoff
        except:
            return True
    
    async def save_results(self):
        """결과를 CSV로 저장"""
        if not self.results:
            print("   수집된 데이터가 없습니다")
            return
        
        csv_file = "naver_pay_results.csv"
        json_file = "naver_pay_results.json"
        
        # CSV 저장
        with open(csv_file, 'w', newline='', encoding='utf-8-sig') as f:
            fieldnames = ['거래일시', '상호명', '대표자명', '사업자등록번호', '전화번호', '사업장주소', '금액']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(self.results)
        
        # JSON 저장
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(self.results, f, ensure_ascii=False, indent=2)
        
        print(f"   ✓ CSV 저장: {csv_file}")
        print(f"   ✓ JSON 저장: {json_file}")

# 실행
if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    
    # 환경변수에서 비밀번호 읽기
    password = os.getenv("NAVER_PASSWORD")
    
    crawler = NaverPayCrawler(headless=True)  # headless=False로 변경하면 브라우저 표시
    crawler.password = password
    
    # 실행
    asyncio.run(crawler.run())
