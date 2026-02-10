from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import time
import re
import csv
from datetime import datetime
from webdriver_manager.chrome import ChromeDriverManager

# ==========================================
# 사용자 설정 (USER CONFIG)
# ==========================================
NAVER_ID = "cheon43"
NAVER_PW = "QPalzm!!05"
HEADLESS_MODE = True  # True: 화면 없이 실행

# 연말정산용 수집 기간 설정: 2025년 4월 1일 ~ 현재
CUTOFF_DATE = datetime(2025, 4, 1)

OUTPUT_FILE = "naver_pay_history_2025.csv"

def setup_driver():
    chrome_options = Options()
    if HEADLESS_MODE:
        chrome_options.add_argument("--headless")
    
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    return driver

def naver_login(driver):
    print(f">>> [로그인] ID: {NAVER_ID} 로 로그인 시도...")
    driver.get("https://nid.naver.com/nidlogin.login")
    time.sleep(2)
    
    # 캡차 우회 입력
    driver.execute_script(f"document.getElementById('id').value = '{NAVER_ID}'")
    time.sleep(0.5)
    driver.execute_script(f"document.getElementById('pw').value = '{NAVER_PW}'")
    time.sleep(0.5)
    
    try:
        driver.find_element(By.CSS_SELECTOR, "#log\.login").click()
    except:
        driver.find_element(By.XPATH, '//*[@id="log.login"]').click()
        
    time.sleep(3)
    
    if "captcha" in driver.page_source:
        print("!!! [경고] 캡차 발생. 수동 해결이 필요할 수 있습니다.")
        if not HEADLESS_MODE: time.sleep(15)
    else:
        print(">>> [로그인] 성공")

def extract_text(driver, xpath):
    try:
        return driver.find_element(By.XPATH, xpath).text.strip()
    except:
        return ""

def process_receipt(driver, payment_id):
    url = f"https://pay.naver.com/receipts/offline?paymentId={payment_id}"
    driver.get(url)
    time.sleep(0.8) # 빠른 수집을 위해 대기 시간 최적화
    
    data = {"paymentId": payment_id}
    
    # 사용자 제공 XPath 매핑
    fields = {
        "구매자명": "//dt[contains(text(),'구매자명')]/following-sibling::dd",
        "거래일시": "//dt[contains(text(),'거래일시')]/following-sibling::dd", 
        "상호명": "//dt[contains(text(),'상호명')]/following-sibling::dd",
        "대표자명": "//dt[contains(text(),'대표자명')]/following-sibling::dd",
        "사업자등록번호": "//dt[contains(text(),'사업자 등록번호')]/following-sibling::dd",
        "전화번호": "//dt[contains(text(),'전화번호')]/following-sibling::dd",
        "사업장주소": "//dt[contains(text(),'사업장 주소')]/following-sibling::dd",
        "상품금액": "//dt[contains(text(),'상품금액')]/following-sibling::dd",
        "합계": "//h2[contains(text(),'합계')]/following-sibling::div"
    }
    
    for key, xpath in fields.items():
        data[key] = extract_text(driver, xpath)
        
    return data

def main():
    driver = setup_driver()
    all_rows = []
    
    try:
        naver_login(driver)
        
        page = 1
        current_year = datetime.now().year # 2026년부터 시작 (역순 탐색 가정)
        last_month = None
        stop_crawling = False
        
        print(f">>> [수집시작] 목표: {CUTOFF_DATE.strftime('%Y-%m-%d')} 이후 데이터")
        
        while not stop_crawling:
            list_url = f"https://pay.naver.com/pc/history?page={page}"
            driver.get(list_url)
            time.sleep(1.5)
            
            # 결제 상세 링크 수집
            links = driver.find_elements(By.CSS_SELECTOR, 'a[href*="orders.pay.naver.com/instantPay/detail"]')
            
            if not links:
                print(">>> [종료] 더 이상 내역이 없음.")
                break
                
            print(f">>> [Page {page}] 항목 {len(links)}개 분석 중...")
            
            # 현재 페이지 항목 ID 및 텍스트(날짜추론용) 임시 저장
            page_items = []
            for link in links:
                href = link.get_attribute("href")
                match = re.search(r"detail/([^?]+)", href)
                if match:
                    page_items.append({
                        "id": match.group(1),
                        "text": link.text # 여기에 날짜 정보 포함되어 있다고 가정 (예: 1. 22. 결제)
                    })
            
            if not page_items:
                break

            for item in page_items:
                # ------------------------------
                # 1. 날짜 파싱 및 연도 추론 (Year Inference)
                # ------------------------------
                # 텍스트 예시: "1. 22. 20:36 결제"
                # 월/일 추출
                dt_match = re.search(r"(\d+)\.\s*(\d+)\.", item['text'])
                final_date = None
                
                if dt_match:
                    month, day = int(dt_match.group(1)), int(dt_match.group(2))
                    
                    # 연도 보정 로직 (역순 탐색이므로 월이 갑자기 커지면 해가 바뀐 것)
                    # 예: 1월 데이터를 보다가 12월 데이터가 나오면 작년으로 간주
                    if last_month is not None:
                        if month > last_month + 2: # 여유있게 2달 차이 이상 역행 시
                            current_year -= 1
                            print(f"    [Info] 연도 변경 감지 -> {current_year}년")
                    
                    last_month = month
                    final_date = datetime(current_year, month, day)
                else:
                    # 리스트에서 날짜 못 찾으면 일단 상세 들어가서 확인 (안전장치)
                    pass 
                
                # ------------------------------
                # 2. 날짜 필터링 (기간 확인)
                # ------------------------------
                if final_date:
                    if final_date < CUTOFF_DATE:
                        print(f"    [Stop] 기준일({CUTOFF_DATE.date()}) 이전 데이터 발견: {final_date.date()}")
                        stop_crawling = True
                        break
                
                # ------------------------------
                # 3. 상세(영수증) 크롤링
                # ------------------------------
                print(f"    - 수집: {item['id']} ({final_date.strftime('%Y-%m-%d') if final_date else '날짜미상'})")
                receipt_data = process_receipt(driver, item['id'])
                
                # 상세정보에서 연도/날짜 재확인 (더 정확함)
                # "2026.01.22 20:36:35"
                if receipt_data.get("거래일시"):
                    try:
                        dt_str = receipt_data["거래일시"].split(" ")[0] # 2026.01.22
                        real_date = datetime.strptime(dt_str, "%Y.%m.%d")
                        
                        # 리스트 추론 연도와 다르면 보정 (선택사항)
                        current_year = real_date.year 
                        
                        if real_date < CUTOFF_DATE:
                            print(f"    [Stop] 상세 날짜 기준 범위 초과 ({real_date.date()})")
                            stop_crawling = True
                            break
                    except:
                        pass
                
                all_rows.append(receipt_data)
            
            page += 1
            
    except Exception as e:
        print(f"!!! 에러: {e}")
    finally:
        if all_rows:
            print(f">>> 저장 중... ({len(all_rows)}건) -> {OUTPUT_FILE}")
            with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
                writer.writeheader()
                writer.writerows(all_rows)
        else:
            print(">>> 수집된 데이터가 없습니다.")
            
        driver.quit()

if __name__ == "__main__":
    main()
