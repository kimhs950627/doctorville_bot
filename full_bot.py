import time
import datetime
import random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# [약품명:답안 목록] 사전
ANSWERS_DICT = {
    "더스피로킷": [1, 3, 4],
    "디클래시": [1, 2, 1],
    "렉사프로": [4, 2, 3],
    "에빅사": [4, 2, 3],
    "리브레": [3, 2, 3, 2],
    "리토바젯": [4, 4, 4],
    "리포타손": [2, 3, 1],
    "릭시아나": [4, 2, 3],
    "모비케어": [3, 3, 1],
    "브리바탑": [1, 1, 1],
    "세비카": [2, 1, 2],
    "세벨머": [1, 4, 1],
    "스토브클로": [2, 1, 3],
    "시너지아": [2, 4, 4],
    "실리스칸": [4, 4, 4],
    "아피니온": [3, 1, 2],
    "에스코텐": [3, 3, 1, 3],
    "에티아": [3, 3, 3],
    "에피언트": [3, 3, 2],
    "엔블로": [1, 1, 1],
    "우루사": [1, 2, 1],
    "은행잎": [2, 3, 3],
    "윈레비": [1, 4, 2],
    "이스미젠": [1, 2, 2],
    "이코사": [1, 1, 1, 5],
    "제미글로": [1, 4, 1],
    "제미다파": [5, 1, 1],
    "젤토파": [4, 4, 3],
    "카트비피프로": [1, 3, 4],
    "케어트로핀": [1, 2, 4],
    "크레스토": [3, 4, 1],
    "펙수클루": [4, 1, 2],
    "fexuclue": [4, 1, 2]
}

FALLBACK_TEXT = "감사합니다, 잘 보았습니다, 또 해주세요."

class DoctorvilleBot:
    def __init__(self):
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-popup-blocking")
        self.driver = webdriver.Chrome(options=chrome_options)
        self.wait = WebDriverWait(self.driver, 20)

    def login(self, user_id, user_pw):
        # 기존 login 로직 (생략 - 유저 제공 doctorville_bot.py 기반)
        pass

    def check_and_enter_seminar(self):
        # 기존 세미나 목록 확인 및 신청/입장 로직
        pass

    def wait_until_finish(self, finish_time_str):
        # "20:00" 같은 형식의 종료 시간을 받아 10분 뒤까지 대기
        finish_time = datetime.datetime.strptime(finish_time_str, "%H:%M")
        now = datetime.datetime.now()
        target_time = now.replace(hour=finish_time.hour, minute=finish_time.minute, second=0, microsecond=0)
        target_time += datetime.timedelta(minutes=10)
        
        wait_seconds = (target_time - now).total_seconds()
        if wait_seconds > 0:
            print(f"Waiting {wait_seconds} seconds until {target_time}...")
            time.sleep(wait_seconds)

    def handle_survey(self, drug_name):
        try:
            # 설문 참여 버튼 클릭
            survey_btn = self.wait.until(EC.element_to_be_clickable((By.ID, "surveyEnter")))
            survey_btn.click()
            time.sleep(2)
            
            # 새 창(설문 페이지)으로 전환
            self.driver.switch_to.window(self.driver.window_handles[-1])
            
            # 개인정보 동의 등 팝업 처리
            try:
                agree_chk = self.driver.find_element(By.XPATH, "//label[contains(text(), '동의합니다')]")
                agree_chk.click()
                start_survey_btn = self.driver.find_element(By.XPATH, "//button[contains(text(), '설문하기')]")
                start_survey_btn.click()
                time.sleep(2)
            except:
                pass

            # 문제 풀이
            answers = ANSWERS_DICT.get(drug_name, [])
            questions = self.driver.find_elements(By.CLASS_NAME, "question-item") # 실제 클래스명에 맞춰 수정 필요
            
            for idx, q in enumerate(questions):
                if idx < len(answers):
                    ans_idx = answers[idx]
                    if ans_idx is not None:
                        # 라디오 버튼 선택 (ans_idx 번째 선지)
                        options = q.find_elements(By.TAG_NAME, "input")
                        if len(options) >= ans_idx:
                            options[ans_idx-1].click()
                else:
                    # 랜덤 선택 또는 서술형 처리
                    text_inputs = q.find_elements(By.TAG_NAME, "input")
                    if text_inputs and text_inputs[0].get_attribute("type") == "radio":
                        random.choice(text_inputs).click()
                    else:
                        text_area = q.find_elements(By.TAG_NAME, "textarea") or q.find_elements(By.CSS_SELECTOR, "input[type='text']")
                        if text_area:
                            text_area[0].send_keys(FALLBACK_TEXT)

            # 제출하기
            submit_btn = self.driver.find_element(By.XPATH, "//button[contains(text(), '제출하기')]")
            submit_btn.click()
            time.sleep(1)
            # 확인 팝업
            self.driver.switch_to.alert.accept()
            print("Survey submitted successfully.")
            
        except Exception as e:
            print(f"Error during survey: {e}")

    def run_forever(self):
        while True:
            # 전체 프로세스 반복 (로그인 -> 세미나 체크 -> 입장 -> 대기 -> 설문)
            pass

if __name__ == "__main__":
    bot = DoctorvilleBot()
    # bot.run_forever()
