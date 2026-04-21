import os
import re
import sys
import time
import random
import logging
from datetime import datetime, timedelta

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    UnexpectedAlertPresentException,
)

# ==========================================
# [설정] 사용자 정보 및 옵션
# ==========================================
USER_ID = os.getenv("DOCTORVILLE_USER_ID", "kimhs950627@gmail.com")
USER_PW = os.getenv("DOCTORVILLE_USER_PW", "kim1462316")
USER_ID_HMP = os.getenv("HMP_USER_ID", "MD_kimhs950627")
USER_PW_HMP = os.getenv("HMP_USER_PW", "kim1462316")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "1200"))
LOG_FILE = os.getenv("LOG_FILE", "doctorville_bot.log")
HISTORY_FILE = os.getenv("HISTORY_FILE", "applied_history.txt")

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
    "fexuclue": [4, 1, 2],
}

FALLBACK_TEXT = "감사합니다, 잘 보았습니다, 또 해주세요."

# ==========================================
# [0] 로깅 설정
# ==========================================
for handler in logging.root.handlers[:]:
    logging.root.removeHandler(handler)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)


def log(msg: str) -> None:
    logging.info(msg)


class DoctorvilleFullBot:
    def __init__(self) -> None:
        self.driver = self.get_driver()
        self.wait = WebDriverWait(self.driver, 20)

    @staticmethod
    def get_driver():
        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-software-rasterizer")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36"
        )
        options.add_argument("--log-level=3")
        options.add_argument("--silent")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
        options.add_experimental_option("useAutomationExtension", False)

        service = Service()
        if os.name == "nt":
            service.creation_flags = 0x08000000

        driver = webdriver.Chrome(service=service, options=options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        return driver

    @staticmethod
    def load_history() -> set[str]:
        if not os.path.exists(HISTORY_FILE):
            return set()
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return set(line.strip() for line in f)

    @staticmethod
    def append_history(seminar_id: str) -> None:
        with open(HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(f"{seminar_id}\n")

    def check_and_close_popup(self, selector: str, action: str = "close") -> bool:
        try:
            element = WebDriverWait(self.driver, 0.5).until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, selector))
            )
            if element.is_displayed():
                if action == "agree":
                    log(f" [팝업] 필수 동의 발견({selector}) -> 동의 클릭")
                    try:
                        btn = element.find_element(By.XPATH, ".//button[contains(text(), '동의합니다')]")
                        self.driver.execute_script("arguments[0].click();", btn)
                    except Exception:
                        btn = element.find_element(By.CSS_SELECTOR, ".agg_confirm, .btn_confirm")
                        self.driver.execute_script("arguments[0].click();", btn)
                else:
                    log(f" [팝업] 선택/완료 발견({selector}) -> 닫기/완료 클릭")
                    try:
                        btn = element.find_element(By.XPATH, ".//button[contains(text(), '완료')]")
                        self.driver.execute_script("arguments[0].click();", btn)
                    except Exception:
                        btn = element.find_element(By.CSS_SELECTOR, ".btn_close, .btn_cancel")
                        self.driver.execute_script("arguments[0].click();", btn)
                time.sleep(1)
                return True
        except Exception:
            pass
        return False

    def handle_flexible_popups(self) -> None:
        log(" [팝업] 팝업 스캔 시작...")
        for _ in range(5):
            handled = False
            time.sleep(1)
            try:
                alert = self.driver.switch_to.alert
                log(f" [Alert] 내용: {alert.text}")
                alert.accept()
                handled = True
            except Exception:
                pass

            if self.check_and_close_popup("#seminarAgree", action="agree"):
                handled = True
            if self.check_and_close_popup("#marketingAgree", action="close"):
                handled = True

            try:
                modals = self.driver.find_elements(By.CSS_SELECTOR, "div.popup, div[id^='modalType']")
                for modal in modals:
                    if modal.is_displayed():
                        try:
                            btn = modal.find_element(By.CSS_SELECTOR, ".btn_close, .btn_confirm")
                            self.driver.execute_script("arguments[0].click();", btn)
                            log(" [팝업] 일반 메시지 창 닫기")
                            handled = True
                            time.sleep(1)
                        except Exception:
                            pass
            except Exception:
                pass

            if not handled:
                break

    def login_doctorville(self, user_id: str, user_pw: str) -> bool:
        log(">> [로그인] 시도 중...")
        try:
            self.driver.get("https://www.doctorville.co.kr/intro")
            wait = WebDriverWait(self.driver, 5)

            try:
                login_link = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a.btn_join.union")))
                login_link.click()
            except Exception:
                self.driver.execute_script("document.querySelector('a.btn_join.union').click();")

            wait.until(EC.url_contains("mims-account"))

            try:
                id_input = wait.until(
                    EC.visibility_of_element_located((By.CSS_SELECTOR, "input[placeholder*='아이디'], input[type='text']"))
                )
                id_input.clear()
                id_input.send_keys(user_id)

                pw_input = self.driver.find_element(By.CSS_SELECTOR, "input[placeholder*='비밀번호'], input[type='password']")
                pw_input.clear()
                pw_input.send_keys(user_pw)

                self.driver.find_element(By.XPATH, "//button[contains(text(), '로그인')]").click()
            except Exception as exc:
                log(f" [로그인] 입력 실패: {exc}")
                return False

            time.sleep(2)

            if "mypage" in self.driver.current_url:
                try:
                    wait.until(EC.element_to_be_clickable((By.XPATH, "//*[contains(text(), '닥터빌 바로가기')]"))).click()
                    time.sleep(3)
                    if len(self.driver.window_handles) > 1:
                        self.driver.switch_to.window(self.driver.window_handles[-1])
                except Exception:
                    self.driver.get("https://www.doctorville.co.kr/main")

            if (
                "doctorville.co.kr" in self.driver.current_url
                and "intro" not in self.driver.current_url
                and "login" not in self.driver.current_url
            ):
                log(" [로그인] 성공!")
                return True

            log(f" [로그인] 실패 (URL: {self.driver.current_url})")
            return False
        except Exception as exc:
            log(f" [로그인] 에러 발생: {exc}")
            return False

    def check_attendance(self) -> None:
        log(">> [출석] 출석 체크 페이지 접속...")
        try:
            self.driver.get("https://www.doctorville.co.kr/event/attend")
            try:
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".date_box"))
                )
            except Exception:
                log(" [출석] 페이지 로딩 시간 초과")
                return

            try:
                complete_btn = self.driver.find_element(By.CSS_SELECTOR, ".btn.complete")
                if complete_btn.is_displayed():
                    log(" [출석] 결과: 이미 '출석완료' 상태입니다.")
                    return
            except Exception:
                pass

            try:
                attend_btn = self.driver.find_element(By.CSS_SELECTOR, ".btn.point_down")
                if attend_btn.is_displayed():
                    log(f" [출석] 버튼 발견 ({attend_btn.text.strip()}) -> 클릭 시도")
                    self.driver.execute_script("arguments[0].click();", attend_btn)
                    time.sleep(2)
                    try:
                        popup = WebDriverWait(self.driver, 5).until(
                            EC.visibility_of_element_located((By.ID, "attendSuccessPopup"))
                        )
                        if popup.is_displayed():
                            log(" [출석] 성공 팝업 뜸 -> 닫기")
                            close_btn = popup.find_element(By.CSS_SELECTOR, ".btn_close")
                            self.driver.execute_script("arguments[0].click();", close_btn)
                            time.sleep(1)
                    except TimeoutException:
                        log(" [출석] 팝업이 뜨지 않았으나 클릭은 수행됨.")
                    except Exception as exc:
                        log(f" [출석] 팝업 처리 중 오류: {exc}")
                else:
                    log(" [출석] 출석하기 버튼이 화면에 보이지 않습니다.")
            except NoSuchElementException:
                log(" [출석] 출석 버튼 요소를 찾을 수 없습니다.")
        except Exception as exc:
            log(f" [출석] 에러 발생: {exc}")

    def get_available_seminars(self) -> list[dict[str, str]]:
        log(">> [리스트] 세미나 목록 조회 중...")
        seminar_list: list[dict[str, str]] = []
        try:
            self.driver.get("https://www.doctorville.co.kr/seminar/main")
            time.sleep(3)
            items = self.driver.find_elements(By.CSS_SELECTOR, "a.list_detail")
            for item in items:
                try:
                    html_inner = item.get_attribute("innerHTML")
                    if "ico_completion" in html_inner or "ico_finish" in html_inner:
                        continue
                    href = item.get_attribute("href")
                    if "seminarId=" in href:
                        seminar_id = re.search(r"seminarId=(\d+)", href).group(1)
                        title = item.find_element(By.CSS_SELECTOR, ".list_tit .tit").text.strip()
                        seminar_list.append({"id": seminar_id, "title": title})
                except Exception:
                    continue
        except Exception as exc:
            log(f" [리스트] 조회 중 에러: {exc}")
        return seminar_list

    def apply_specific_seminar(self, seminar_id: str) -> None:
        target_url = f"https://www.doctorville.co.kr/seminar/seminarDetail?seminarId={seminar_id}"
        log(f"\n>> [신청] 세미나(ID:{seminar_id}) 상세 페이지 이동")

        for attempt in range(2):
            try:
                self.driver.execute_script(f"window.location.href = '{target_url}';")
                try:
                    WebDriverWait(self.driver, 3).until(EC.alert_is_present()).accept()
                    time.sleep(2)
                    if "login" in self.driver.current_url:
                        if attempt == 0 and self.login_doctorville(USER_ID, USER_PW):
                            continue
                        return
                except Exception:
                    pass
                WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                break
            except Exception:
                if attempt == 0:
                    continue
                return

        try:
            time.sleep(3)
            try:
                apply_btn = self.driver.find_element(By.ID, "applyLiveSeminarMemberBtn")
                if not apply_btn.is_displayed():
                    apply_btn = self.driver.find_element(
                        By.XPATH,
                        "//button[contains(text(), '신청하기') or contains(text(), '신청')]",
                    )
                if apply_btn.is_displayed():
                    log(" [상태] '신청하기' 버튼 발견 -> 클릭 시도")
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", apply_btn)
                    time.sleep(1)
                    self.driver.execute_script("arguments[0].click();", apply_btn)
                    time.sleep(3)
                    self.handle_flexible_popups()
                    self.driver.refresh()
                    time.sleep(3)
                    if len(self.driver.find_elements(By.ID, "cancelLiveSeminarMemberBtn")) > 0:
                        log(f" [성공] 세미나(ID:{seminar_id}) 신청 완료!")
                        self.append_history(seminar_id)
                        return
            except NoSuchElementException:
                pass

            if len(self.driver.find_elements(By.ID, "cancelLiveSeminarMemberBtn")) > 0:
                log(" [결과] 이미 신청된 상태입니다.")
                self.append_history(seminar_id)
                return

            try:
                enter_btns = self.driver.find_elements(
                    By.XPATH,
                    "//button[contains(text(), '입장하기') or contains(@class, 'btn_enter')]",
                )
                for btn in enter_btns:
                    if btn.is_displayed() and btn.is_enabled():
                        log(" [결과] '입장하기' 버튼 확인 -> 라이브 진행 중 (이미 신청됨).")
                        self.append_history(seminar_id)
                        return
            except Exception:
                pass

            try:
                if "마감" in self.driver.find_element(By.CSS_SELECTOR, ".seminar_info .apply").text:
                    log(" [결과] 마감된 세미나입니다.")
                    self.append_history(seminar_id)
                    return
            except Exception:
                pass

            log(" [상태] 신청 가능한 버튼을 찾지 못했습니다.")
        except Exception as exc:
            log(f" [에러] 신청 로직 처리 중: {exc}")

    def login_hmp(self, user_id: str, user_pw: str) -> bool:
        log(">> [HMP] 로그인 시도...")
        try:
            self.driver.get("https://www.hmp.co.kr/login/loginForm.hm")
            wait = WebDriverWait(self.driver, 10)
            try:
                id_input = wait.until(EC.visibility_of_element_located((By.ID, "memId")))
                id_input.clear()
                id_input.send_keys(user_id)

                pw_input = self.driver.find_element(By.ID, "passwd")
                pw_input.clear()
                pw_input.send_keys(user_pw)

                login_btn = self.driver.find_element(By.CSS_SELECTOR, "button.btn_login")
                self.driver.execute_script("arguments[0].click();", login_btn)
                log(" [HMP] 로그인 OK!")
            except Exception as exc:
                log(f" [HMP] 로그인 입력 실패: {exc}")
                return False

            time.sleep(3)
            if "login" not in self.driver.current_url and len(self.driver.find_elements(By.ID, "logoutBnt")) > 0:
                log(" [HMP] 로그인 성공!")
                return True
            log(f" [HMP] 로그인 실패 (URL: {self.driver.current_url})")
            return False
        except Exception as exc:
            log(f" [HMP] 에러: {exc}")
            return False

    def check_hmp_attendance(self) -> None:
        log(">> [HMP] 출석 체크 시도...")
        try:
            if "hmpMain" not in self.driver.current_url:
                self.driver.get("https://www.hmp.co.kr/main/hmpMain.hm")
                time.sleep(3)
            try:
                wait = WebDriverWait(self.driver, 10)
                capsule_area = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "li.capsule.att")))
                area_text = capsule_area.text.strip()
                log(f" [HMP] 출석 영역 텍스트 감지: {area_text}")
                if "완료" in area_text:
                    log(" [HMP] 결과: 이미 오늘의 캡슐을 받았습니다.")
                    return
                try:
                    attend_link = capsule_area.find_element(By.TAG_NAME, "a")
                    log(" [HMP] '캡슐 받기' 버튼 클릭!")
                    self.driver.execute_script("arguments[0].click();", attend_link)
                    time.sleep(3)
                    try:
                        self.driver.switch_to.active_element.send_keys(Keys.ENTER)
                        log(" [HMP] 팝업 닫기 시도 (Enter)")
                    except Exception:
                        try:
                            self.driver.switch_to.alert.accept()
                            log(" [HMP] 알림창(Alert) 닫음")
                        except Exception:
                            pass
                except NoSuchElementException:
                    log(f" [HMP] 버튼(링크)을 찾을 수 없습니다. (현재 상태: {area_text})")
                    return
            except TimeoutException:
                log(" [HMP] 출석체크 영역(li.capsule.att)을 찾지 못했습니다.")
            except Exception as exc:
                log(f" [HMP] 로직 수행 중 오류: {exc}")
        except Exception as exc:
            log(f" [HMP] 에러: {exc}")

    def wait_until_finish(self, finish_time_str: str) -> None:
        finish_time = datetime.strptime(finish_time_str, "%H:%M")
        now = datetime.now()
        target_time = now.replace(
            hour=finish_time.hour,
            minute=finish_time.minute,
            second=0,
            microsecond=0,
        ) + timedelta(minutes=10)
        wait_seconds = (target_time - now).total_seconds()
        if wait_seconds > 0:
            log(f"Waiting {wait_seconds} seconds until {target_time}...")
            time.sleep(wait_seconds)

    def handle_survey(self, drug_name: str) -> None:
        try:
            survey_btn = self.wait.until(EC.element_to_be_clickable((By.ID, "surveyEnter")))
            survey_btn.click()
            time.sleep(2)
            self.driver.switch_to.window(self.driver.window_handles[-1])

            try:
                agree_chk = self.driver.find_element(By.XPATH, "//label[contains(text(), '동의합니다')]")
                agree_chk.click()
                start_survey_btn = self.driver.find_element(By.XPATH, "//button[contains(text(), '설문하기')]")
                start_survey_btn.click()
                time.sleep(2)
            except Exception:
                pass

            answers = ANSWERS_DICT.get(drug_name, [])
            questions = self.driver.find_elements(By.CLASS_NAME, "question-item")

            for idx, question in enumerate(questions):
                if idx < len(answers):
                    ans_idx = answers[idx]
                    if ans_idx is not None:
                        options = question.find_elements(By.TAG_NAME, "input")
                        if len(options) >= ans_idx:
                            options[ans_idx - 1].click()
                else:
                    text_inputs = question.find_elements(By.TAG_NAME, "input")
                    if text_inputs and text_inputs[0].get_attribute("type") == "radio":
                        random.choice(text_inputs).click()
                    else:
                        text_area = question.find_elements(By.TAG_NAME, "textarea") or question.find_elements(
                            By.CSS_SELECTOR,
                            "input[type='text']",
                        )
                        if text_area:
                            text_area[0].send_keys(FALLBACK_TEXT)

            submit_btn = self.driver.find_element(By.XPATH, "//button[contains(text(), '제출하기')]")
            submit_btn.click()
            time.sleep(1)
            self.driver.switch_to.alert.accept()
            log("Survey submitted successfully.")
        except Exception as exc:
            log(f"Error during survey: {exc}")

    def run_once(self) -> None:
        if not self.login_doctorville(USER_ID, USER_PW):
            raise RuntimeError("Doctorville login failed")

        self.check_attendance()
        history = self.load_history()
        available_seminars = self.get_available_seminars()
        log(f" [현황] 신청 가능 세미나: {len(available_seminars)}개")

        processed_count = 0
        for seminar in available_seminars:
            seminar_id = seminar["id"]
            seminar_title = seminar["title"]
            if seminar_id in history:
                continue
            log(f" -> 신청 대상 발견: [{seminar_id}] {seminar_title}")
            self.apply_specific_seminar(seminar_id)
            processed_count += 1
            time.sleep(5)

        if processed_count == 0:
            log(" [대기] 신청할 새로운 세미나가 없습니다.")

        log(">> [시스템] 닥터빌 작업 완료. HMP 작업을 시작합니다.")
        try:
            self.driver.delete_all_cookies()
            time.sleep(1)
        except Exception:
            pass

        if self.login_hmp(USER_ID_HMP, USER_PW_HMP):
            self.check_hmp_attendance()
        else:
            log(" [HMP] 로그인 실패로 건너뜁니다.")

    def run_forever(self) -> None:
        log("=" * 40)
        log(f" full_bot 시작 (주기: {CHECK_INTERVAL // 60}분)")
        log("=" * 40)

        try:
            while True:
                try:
                    self.run_once()
                    next_run_time = time.time() + CHECK_INTERVAL
                    log(
                        f">> 작업 완료. {CHECK_INTERVAL / 60}분간 대기합니다. "
                        f"(다음 실행: {datetime.fromtimestamp(next_run_time).strftime('%H:%M:%S')})"
                    )
                    time.sleep(CHECK_INTERVAL)
                except UnexpectedAlertPresentException:
                    try:
                        self.driver.switch_to.alert.accept()
                    except Exception:
                        pass
                    time.sleep(3)
                except Exception as exc:
                    log(f"!!! 메인 루프 에러 발생: {exc}")
                    try:
                        self.driver.save_screenshot("fatal_loop_error.png")
                    except Exception:
                        pass
                    try:
                        self.driver.quit()
                    except Exception:
                        pass
                    self.driver = self.get_driver()
                    self.wait = WebDriverWait(self.driver, 20)
                    log(">> 1분 후 봇을 재시작합니다...")
                    time.sleep(60)
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass


if __name__ == "__main__":
    bot = DoctorvilleFullBot()
    bot.run_forever()
