import json
import logging
from logging.handlers import RotatingFileHandler
import os
import random
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException, UnexpectedAlertPresentException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.getenv("DOCTORVILLE_CONFIG_PATH", BASE_DIR / "bot_config.json"))
DEFAULT_CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "1200"))
DEFAULT_LOG_FILE = Path(os.getenv("LOG_FILE", BASE_DIR / "doctorville_bot.log"))
DEFAULT_HISTORY_FILE = Path(os.getenv("HISTORY_FILE", BASE_DIR / "applied_history.txt"))
DEFAULT_LIVE_HISTORY_FILE = Path(os.getenv("LIVE_HISTORY_FILE", BASE_DIR / "live_history.json"))

ANSWERS_DICT = {
    "더스피로킷": [1, 3, 4], "디클래시": [1, 2, 1], "렉사프로": [4, 2, 3], "에빅사": [4, 2, 3],
    "리브레": [3, 2, 3, 2], "리토바젯": [4, 4, 4], "리포타손": [2, 3, 1], "릭시아나": [4, 2, 3],
    "모비케어": [3, 3, 1], "브리바탑": [1, 1, 1], "세비카": [2, 1, 2], "세벨머": [1, 4, 1],
    "스토브클로": [2, 1, 3], "시너지아": [2, 4, 4], "실리스칸": [4, 4, 4], "아피니온": [3, 1, 2],
    "에스코텐": [3, 3, 1, 3], "에티아": [3, 3, 3], "에피언트": [3, 3, 2], "엔블로": [1, 1, 1],
    "우루사": [1, 2, 1], "은행잎": [2, 3, 3], "윈레비": [1, 4, 2], "이스미젠": [1, 2, 2],
    "이코사": [1, 1, 1, 5], "제미글로": [1, 4, 1], "제미다파": [5, 1, 1], "젤토파": [4, 4, 3],
    "카트비피프로": [1, 3, 4], "케어트로핀": [1, 2, 4], "크레스토": [3, 4, 1], "펙수클루": [4, 1, 2],
    "fexuclue": [4, 1, 2],
}
FALLBACK_TEXT = "감사합니다, 잘 보았습니다, 또 해주세요."
TIME_RANGE_PATTERN = re.compile(r"(\d{1,2}:\d{2})\s*[~-]\s*(\d{1,2}:\d{2})")
logger = logging.getLogger("doctorville_full_bot")

@dataclass
class BotConfig:
    doctorville_user_id: str
    doctorville_user_pw: str
    hmp_user_id: str
    hmp_user_pw: str
    check_interval: int = DEFAULT_CHECK_INTERVAL
    log_file: Path = DEFAULT_LOG_FILE
    history_file: Path = DEFAULT_HISTORY_FILE
    live_history_file: Path = DEFAULT_LIVE_HISTORY_FILE
    survey_delay_minutes: int = 10

    @classmethod
    def load(cls, path: Path) -> "BotConfig":
        env_data = {
            "doctorville_user_id": os.getenv("DOCTORVILLE_USER_ID", ""),
            "doctorville_user_pw": os.getenv("DOCTORVILLE_USER_PW", ""),
            "hmp_user_id": os.getenv("HMP_USER_ID", ""),
            "hmp_user_pw": os.getenv("HMP_USER_PW", ""),
        }
        file_data = {}
        if path.exists():
            file_data = json.loads(path.read_text(encoding="utf-8"))
        merged = {
            "doctorville_user_id": env_data["doctorville_user_id"] or file_data.get("doctorville_user_id", ""),
            "doctorville_user_pw": env_data["doctorville_user_pw"] or file_data.get("doctorville_user_pw", ""),
            "hmp_user_id": env_data["hmp_user_id"] or file_data.get("hmp_user_id", ""),
            "hmp_user_pw": env_data["hmp_user_pw"] or file_data.get("hmp_user_pw", ""),
            "check_interval": int(os.getenv("CHECK_INTERVAL", file_data.get("check_interval", DEFAULT_CHECK_INTERVAL))),
            "log_file": Path(os.getenv("LOG_FILE", file_data.get("log_file", str(DEFAULT_LOG_FILE)))),
            "history_file": Path(os.getenv("HISTORY_FILE", file_data.get("history_file", str(DEFAULT_HISTORY_FILE)))),
            "live_history_file": Path(os.getenv("LIVE_HISTORY_FILE", file_data.get("live_history_file", str(DEFAULT_LIVE_HISTORY_FILE)))),
            "survey_delay_minutes": int(os.getenv("SURVEY_DELAY_MINUTES", file_data.get("survey_delay_minutes", 10))),
        }
        missing = [k for k in ["doctorville_user_id", "doctorville_user_pw", "hmp_user_id", "hmp_user_pw"] if not merged[k]]
        if missing:
            raise ValueError(f"Missing credentials: {missing}. Set env vars or bot_config.json")
        return cls(**merged)

def setup_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    file_handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    file_handler.setFormatter(formatter)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

def log(message: str) -> None:
    logger.info(message)

class DoctorvilleFullBot:
    def __init__(self, config: BotConfig) -> None:
        self.config = config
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
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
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

    def restart_driver(self) -> None:
        try:
            self.driver.quit()
        except Exception:
            pass
        self.driver = self.get_driver()
        self.wait = WebDriverWait(self.driver, 20)

    def load_history(self) -> set[str]:
        path = self.config.history_file
        if not path.exists():
            return set()
        return set(line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip())

    def append_history(self, seminar_id: str) -> None:
        self.config.history_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config.history_file, "a", encoding="utf-8") as file:
            file.write(f"{seminar_id}\n")

    def load_live_history(self) -> dict:
        path = self.config.live_history_file
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_live_history(self, data: dict) -> None:
        self.config.live_history_file.parent.mkdir(parents=True, exist_ok=True)
        self.config.live_history_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def find_first(self, by_values: list[tuple[str, str]], timeout: int = 5, clickable: bool = False) -> Optional[WebElement]:
        for by, value in by_values:
            try:
                wait = WebDriverWait(self.driver, timeout)
                condition = EC.element_to_be_clickable((by, value)) if clickable else EC.presence_of_element_located((by, value))
                return wait.until(condition)
            except Exception:
                continue
        return None

    def find_all_any(self, by_values: list[tuple[str, str]]) -> list[WebElement]:
        results = []
        for by, value in by_values:
            try:
                results.extend(self.driver.find_elements(by, value))
            except Exception:
                continue
        return results

    def click_element(self, element: WebElement) -> bool:
        try:
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
            time.sleep(0.3)
            self.driver.execute_script("arguments[0].click();", element)
            return True
        except Exception:
            try:
                element.click()
                return True
            except Exception:
                return False

    def dismiss_alert_if_present(self) -> bool:
        try:
            alert = self.driver.switch_to.alert
            log(f" [Alert] 내용: {alert.text}")
            alert.accept()
            time.sleep(1)
            return True
        except Exception:
            return False

    def check_and_close_popup(self, selector: str, action: str = "close") -> bool:
        try:
            element = WebDriverWait(self.driver, 0.7).until(EC.visibility_of_element_located((By.CSS_SELECTOR, selector)))
            if not element.is_displayed():
                return False
            candidates = [
                (By.XPATH, ".//button[contains(text(), '동의합니다') or contains(text(), '동의') or contains(text(), '완료') or contains(text(), '닫기') or contains(text(), '확인')]"),
                (By.CSS_SELECTOR, ".agg_confirm, .btn_confirm, .btn_ok, .btn_close, .btn_cancel, .close"),
            ]
            for by, value in candidates:
                try:
                    btn = element.find_element(by, value)
                    if self.click_element(btn):
                        time.sleep(1)
                        return True
                except Exception:
                    continue
        except Exception:
            pass
        return False

    def handle_flexible_popups(self) -> None:
        for _ in range(8):
            handled = False
            if self.dismiss_alert_if_present():
                handled = True
            if self.check_and_close_popup("#seminarAgree", "agree"):
                handled = True
            if self.check_and_close_popup("#marketingAgree", "close"):
                handled = True
            for modal in self.find_all_any([(By.CSS_SELECTOR, "div.popup"), (By.CSS_SELECTOR, "div[id^='modalType']"), (By.CSS_SELECTOR, ".modal.show, .modal.in")]):
                try:
                    if not modal.is_displayed():
                        continue
                    for by, value in [
                        (By.CSS_SELECTOR, ".btn_close, .btn_confirm, .btn_ok, .close"),
                        (By.XPATH, ".//button[contains(text(), '확인') or contains(text(), '완료') or contains(text(), '닫기')]")
                    ]:
                        try:
                            btn = modal.find_element(by, value)
                            if self.click_element(btn):
                                handled = True
                                time.sleep(1)
                                break
                        except Exception:
                            continue
                except Exception:
                    continue
            if not handled:
                break
            time.sleep(0.8)

    def login_doctorville(self, user_id: str, user_pw: str) -> bool:
        log(">> [로그인] 시도 중...")
        try:
            self.driver.get("https://www.doctorville.co.kr/intro")
            login_link = self.find_first([(By.CSS_SELECTOR, "a.btn_join.union"), (By.XPATH, "//a[contains(text(), '로그인') or contains(text(), 'Login')]")], timeout=8, clickable=True)
            if not login_link:
                return False
            self.click_element(login_link)
            WebDriverWait(self.driver, 10).until(EC.url_contains("mims-account"))
            id_input = self.find_first([(By.CSS_SELECTOR, "input[placeholder*='아이디']"), (By.CSS_SELECTOR, "input[type='text']"), (By.ID, "id"), (By.NAME, "id")], timeout=10)
            pw_input = self.find_first([(By.CSS_SELECTOR, "input[placeholder*='비밀번호']"), (By.CSS_SELECTOR, "input[type='password']"), (By.ID, "password"), (By.NAME, "password")], timeout=10)
            login_btn = self.find_first([(By.XPATH, "//button[contains(text(), '로그인') or contains(text(), 'Login') ]"), (By.CSS_SELECTOR, "button[type='submit']")], timeout=10, clickable=True)
            if not (id_input and pw_input and login_btn):
                return False
            id_input.clear(); id_input.send_keys(user_id)
            pw_input.clear(); pw_input.send_keys(user_pw)
            self.click_element(login_btn)
            time.sleep(2)
            if "mypage" in self.driver.current_url:
                shortcut = self.find_first([(By.XPATH, "//*[contains(text(), '닥터빌 바로가기') ]"), (By.XPATH, "//*[contains(text(), '바로가기') ]")], timeout=5, clickable=True)
                if shortcut:
                    self.click_element(shortcut)
                    time.sleep(3)
                    if len(self.driver.window_handles) > 1:
                        self.driver.switch_to.window(self.driver.window_handles[-1])
                else:
                    self.driver.get("https://www.doctorville.co.kr/main")
            ok = "doctorville.co.kr" in self.driver.current_url and "intro" not in self.driver.current_url and "login" not in self.driver.current_url
            log(" [로그인] 성공!" if ok else f" [로그인] 실패 (URL: {self.driver.current_url})")
            return ok
        except Exception as exc:
            log(f" [로그인] 에러 발생: {exc}")
            return False

    def check_attendance(self) -> None:
        log(">> [출석] 출석 체크 페이지 접속...")
        try:
            self.driver.get("https://www.doctorville.co.kr/event/attend")
            if not self.find_first([(By.CSS_SELECTOR, ".date_box"), (By.CSS_SELECTOR, ".attend_wrap")], timeout=10):
                log(" [출석] 페이지 로딩 시간 초과")
                return
            complete_btn = self.find_first([(By.CSS_SELECTOR, ".btn.complete"), (By.XPATH, "//*[contains(text(), '출석완료')]")], timeout=2)
            if complete_btn and complete_btn.is_displayed():
                log(" [출석] 결과: 이미 '출석완료' 상태입니다.")
                return
            attend_btn = self.find_first([(By.CSS_SELECTOR, ".btn.point_down"), (By.XPATH, "//button[contains(text(), '출석하기') or contains(text(), '출석') ]"), (By.XPATH, "//a[contains(text(), '출석하기') or contains(text(), '출석') ]")], timeout=5, clickable=True)
            if attend_btn:
                self.click_element(attend_btn)
                time.sleep(2)
        except Exception as exc:
            log(f" [출석] 에러 발생: {exc}")

    def parse_time_range(self, text: str) -> tuple[Optional[str], Optional[str]]:
        match = TIME_RANGE_PATTERN.search(text.replace("~", "-"))
        return (match.group(1), match.group(2)) if match else (None, None)

    def extract_drug_name(self, title: str) -> str:
        normalized = title.strip()
        for key in sorted(ANSWERS_DICT.keys(), key=len, reverse=True):
            if key.lower() in normalized.lower():
                return key
        return normalized.split()[0] if normalized.split() else normalized

    def get_available_seminars(self) -> list[dict]:
        log(">> [리스트] 세미나 목록 조회 중...")
        seminar_list = []
        try:
            self.driver.get("https://www.doctorville.co.kr/seminar/main")
            time.sleep(3)
            items = self.find_all_any([(By.CSS_SELECTOR, "a.list_detail"), (By.CSS_SELECTOR, ".seminar_list a")])
            for item in items:
                try:
                    href = item.get_attribute("href") or ""
                    if "seminarId=" not in href:
                        continue
                    m = re.search(r"seminarId=(\d+)", href)
                    if not m:
                        continue
                    seminar_id = m.group(1)
                    title = ""
                    for by, value in [(By.CSS_SELECTOR, ".list_tit .tit"), (By.CSS_SELECTOR, ".tit"), (By.CSS_SELECTOR, ".title")]:
                        try:
                            title = item.find_element(by, value).text.strip()
                            if title:
                                break
                        except Exception:
                            continue
                    full_text = item.text.strip()
                    start_time, end_time = self.parse_time_range(full_text)
                    seminar_list.append({"id": seminar_id, "title": title or full_text.split("\n")[0], "href": href, "start_time": start_time, "end_time": end_time, "drug_name": self.extract_drug_name(title or full_text)})
                except Exception:
                    continue
        except Exception as exc:
            log(f" [리스트] 조회 중 에러: {exc}")
        return seminar_list

    def extract_seminar_metadata(self, seminar_id: str, seminar_title: str) -> dict:
        detail_text = self.driver.find_element(By.TAG_NAME, "body").text
        start_time, end_time = self.parse_time_range(detail_text)
        drug_name = self.extract_drug_name(seminar_title)
        metadata = {"seminar_id": seminar_id, "title": seminar_title, "start_time": start_time, "end_time": end_time, "drug_name": drug_name}
        if end_time:
            finish_dt = datetime.strptime(end_time, "%H:%M")
            now = datetime.now()
            target = now.replace(hour=finish_dt.hour, minute=finish_dt.minute, second=0, microsecond=0)
            if target < now - timedelta(hours=12):
                target += timedelta(days=1)
            metadata["survey_target_at"] = (target + timedelta(minutes=self.config.survey_delay_minutes)).isoformat()
        return metadata

    def record_live_target(self, seminar_meta: dict) -> None:
        if "survey_target_at" not in seminar_meta:
            return
        data = self.load_live_history()
        seminar_id = seminar_meta["seminar_id"]
        existing = data.get(seminar_id, {})
        existing.update(seminar_meta)
        existing.setdefault("entered", False)
        existing.setdefault("survey_done", False)
        data[seminar_id] = existing
        self.save_live_history(data)

    def mark_live_state(self, seminar_id: str, **kwargs) -> None:
        data = self.load_live_history()
        item = data.get(seminar_id, {})
        item.update(kwargs)
        data[seminar_id] = item
        self.save_live_history(data)

    def open_seminar_detail(self, seminar_id: str) -> bool:
        try:
            self.driver.get(f"https://www.doctorville.co.kr/seminar/seminarDetail?seminarId={seminar_id}")
            WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            return True
        except Exception as exc:
            log(f" [세미나] 상세 페이지 열기 실패: {exc}")
            return False

    def apply_specific_seminar(self, seminar_id: str) -> None:
        log(f"\n>> [신청] 세미나(ID:{seminar_id}) 상세 페이지 이동")
        if not self.open_seminar_detail(seminar_id):
            return
        try:
            time.sleep(2)
            title = self.find_first([(By.CSS_SELECTOR, ".seminar_tit"), (By.CSS_SELECTOR, ".tit"), (By.CSS_SELECTOR, "h2"), (By.CSS_SELECTOR, "h3")], timeout=3)
            seminar_title = title.text.strip() if title else seminar_id
            apply_btn = self.find_first([(By.ID, "applyLiveSeminarMemberBtn"), (By.XPATH, "//button[contains(text(), '신청하기') or contains(text(), '신청')]"), (By.XPATH, "//a[contains(text(), '신청하기') or contains(text(), '신청')]")], timeout=3, clickable=True)
            if apply_btn and apply_btn.is_displayed():
                self.click_element(apply_btn)
                time.sleep(3)
                self.handle_flexible_popups()
                self.driver.refresh()
                time.sleep(2)
                if self.find_first([(By.ID, "cancelLiveSeminarMemberBtn")], timeout=2):
                    log(f" [성공] 세미나(ID:{seminar_id}) 신청 완료!")
                    self.append_history(seminar_id)
                    return
            if self.find_first([(By.ID, "cancelLiveSeminarMemberBtn")], timeout=2):
                log(" [결과] 이미 신청된 상태입니다.")
                self.append_history(seminar_id)
                return
            enter_btn = self.find_first([(By.XPATH, "//button[contains(text(), '입장하기') or contains(@class, 'btn_enter')]"), (By.XPATH, "//a[contains(text(), '입장하기') or contains(@class, 'btn_enter')]")], timeout=2, clickable=True)
            if enter_btn and enter_btn.is_displayed():
                meta = self.extract_seminar_metadata(seminar_id, seminar_title)
                self.record_live_target(meta)
                self.append_history(seminar_id)
                log(" [결과] '입장하기' 버튼 확인 -> 라이브 진행 중")
                return
        except Exception as exc:
            log(f" [에러] 신청 로직 처리 중: {exc}")

    def login_hmp(self, user_id: str, user_pw: str) -> bool:
        try:
            self.driver.get("https://www.hmp.co.kr/login/loginForm.hm")
            id_input = self.find_first([(By.ID, "memId"), (By.NAME, "memId")], timeout=10)
            pw_input = self.find_first([(By.ID, "passwd"), (By.NAME, "passwd")], timeout=10)
            login_btn = self.find_first([(By.CSS_SELECTOR, "button.btn_login"), (By.XPATH, "//button[contains(text(), '로그인')]")], timeout=10, clickable=True)
            if not (id_input and pw_input and login_btn):
                return False
            id_input.clear(); id_input.send_keys(user_id)
            pw_input.clear(); pw_input.send_keys(user_pw)
            self.click_element(login_btn)
            time.sleep(3)
            return "login" not in self.driver.current_url
        except Exception:
            return False

    def check_hmp_attendance(self) -> None:
        try:
            if "hmpMain" not in self.driver.current_url:
                self.driver.get("https://www.hmp.co.kr/main/hmpMain.hm")
                time.sleep(3)
            capsule_area = self.find_first([(By.CSS_SELECTOR, "li.capsule.att")], timeout=10)
            if not capsule_area:
                return
            if "완료" in capsule_area.text.strip():
                return
            try:
                attend_link = capsule_area.find_element(By.TAG_NAME, "a")
                self.click_element(attend_link)
                time.sleep(2)
            except NoSuchElementException:
                return
        except Exception:
            return

    def try_enter_live_seminar(self, seminar_id: str) -> bool:
        if not self.open_seminar_detail(seminar_id):
            return False
        enter_btn = self.find_first([(By.XPATH, "//button[contains(text(), '입장하기') or contains(@class, 'btn_enter')]"), (By.XPATH, "//a[contains(text(), '입장하기') or contains(@class, 'btn_enter')]")], timeout=5, clickable=True)
        if not enter_btn:
            return False
        if self.click_element(enter_btn):
            time.sleep(3)
            if len(self.driver.window_handles) > 1:
                self.driver.switch_to.window(self.driver.window_handles[-1])
            self.handle_flexible_popups()
            return True
        return False

    def detect_question_blocks(self) -> list[WebElement]:
        blocks = self.find_all_any([(By.CLASS_NAME, "question-item"), (By.CSS_SELECTOR, ".question-item, .question, .survey_question, .q_box, .qus_item")])
        unique, seen = [], set()
        for block in blocks:
            try:
                if block.id not in seen:
                    seen.add(block.id)
                    unique.append(block)
            except Exception:
                continue
        return unique

    def answer_question_block(self, block: WebElement, answer_idx: Optional[int]) -> None:
        radios = block.find_elements(By.CSS_SELECTOR, "input[type='radio']")
        checkboxes = block.find_elements(By.CSS_SELECTOR, "input[type='checkbox']")
        textareas = block.find_elements(By.TAG_NAME, "textarea")
        text_inputs = block.find_elements(By.CSS_SELECTOR, "input[type='text'], input:not([type])")
        if answer_idx and radios and len(radios) >= answer_idx:
            self.click_element(radios[answer_idx - 1]); return
        if answer_idx and checkboxes and len(checkboxes) >= answer_idx:
            self.click_element(checkboxes[answer_idx - 1]); return
        if radios:
            self.click_element(random.choice(radios)); return
        if checkboxes:
            self.click_element(random.choice(checkboxes)); return
        target_inputs = textareas or text_inputs
        if target_inputs:
            target_inputs[0].send_keys(FALLBACK_TEXT)

    def handle_survey(self, drug_name: str) -> bool:
        try:
            survey_btn = self.find_first([(By.ID, "surveyEnter"), (By.XPATH, "//button[contains(text(), '설문') or contains(text(), 'survey')]"), (By.XPATH, "//a[contains(text(), '설문') or contains(text(), 'survey')]")], timeout=6, clickable=True)
            if not survey_btn:
                return False
            self.click_element(survey_btn)
            time.sleep(2)
            if len(self.driver.window_handles) > 1:
                self.driver.switch_to.window(self.driver.window_handles[-1])
            agree_chk = self.find_first([(By.XPATH, "//label[contains(text(), '동의합니다') or contains(text(), '동의') ]"), (By.CSS_SELECTOR, "label[for*='agree']")], timeout=3, clickable=True)
            if agree_chk:
                self.click_element(agree_chk)
                start_btn = self.find_first([(By.XPATH, "//button[contains(text(), '설문하기') or contains(text(), '시작') ]"), (By.XPATH, "//a[contains(text(), '설문하기') or contains(text(), '시작') ]")], timeout=3, clickable=True)
                if start_btn:
                    self.click_element(start_btn)
                    time.sleep(2)
            questions = self.detect_question_blocks()
            answers = ANSWERS_DICT.get(drug_name, [])
            for idx, question in enumerate(questions):
                self.answer_question_block(question, answers[idx] if idx < len(answers) else None)
            submit_btn = self.find_first([(By.XPATH, "//button[contains(text(), '제출하기') or contains(text(), '제출') or contains(text(), '완료')]"), (By.XPATH, "//a[contains(text(), '제출하기') or contains(text(), '제출') or contains(text(), '완료')]"), (By.CSS_SELECTOR, "button[type='submit']")], timeout=5, clickable=True)
            if not submit_btn:
                return False
            self.click_element(submit_btn)
            time.sleep(1)
            self.dismiss_alert_if_present()
            return True
        except Exception as exc:
            log(f" [설문] Error during survey: {exc}")
            return False

    def process_pending_live_seminars(self) -> None:
        history = self.load_live_history()
        now = datetime.now()
        for seminar_id, info in list(history.items()):
            if info.get("survey_done"):
                continue
            survey_target_at = info.get("survey_target_at")
            if not survey_target_at:
                continue
            target_dt = datetime.fromisoformat(survey_target_at)
            if not info.get("entered") and now >= target_dt - timedelta(minutes=self.config.survey_delay_minutes):
                entered = self.try_enter_live_seminar(seminar_id)
                self.mark_live_state(seminar_id, entered=entered, last_enter_attempt_at=now.isoformat())
            if now >= target_dt:
                if self.open_seminar_detail(seminar_id):
                    success = self.handle_survey(info.get("drug_name", ""))
                    self.mark_live_state(seminar_id, survey_done=success, last_survey_attempt_at=now.isoformat(), survey_completed_at=now.isoformat() if success else None)

    def run_once(self) -> None:
        if not self.login_doctorville(self.config.doctorville_user_id, self.config.doctorville_user_pw):
            raise RuntimeError("Doctorville login failed")
        self.check_attendance()
        self.process_pending_live_seminars()
        history = self.load_history()
        available_seminars = self.get_available_seminars()
        for seminar in available_seminars:
            seminar_id = seminar["id"]
            if seminar_id in history:
                continue
            self.apply_specific_seminar(seminar_id)
            if seminar.get("end_time"):
                finish_dt = datetime.strptime(seminar["end_time"], "%H:%M")
                now = datetime.now()
                target = now.replace(hour=finish_dt.hour, minute=finish_dt.minute, second=0, microsecond=0)
                if target < now - timedelta(hours=12):
                    target += timedelta(days=1)
                self.record_live_target({"seminar_id": seminar_id, "title": seminar["title"], "start_time": seminar.get("start_time"), "end_time": seminar.get("end_time"), "drug_name": seminar.get("drug_name"), "survey_target_at": (target + timedelta(minutes=self.config.survey_delay_minutes)).isoformat()})
            time.sleep(5)
        try:
            self.driver.delete_all_cookies(); time.sleep(1)
        except Exception:
            pass
        if self.login_hmp(self.config.hmp_user_id, self.config.hmp_user_pw):
            self.check_hmp_attendance()

    def run_forever(self) -> None:
        try:
            while True:
                try:
                    self.run_once()
                    time.sleep(self.config.check_interval)
                except UnexpectedAlertPresentException:
                    self.dismiss_alert_if_present(); time.sleep(3)
                except Exception as exc:
                    log(f"!!! 메인 루프 에러 발생: {exc}")
                    try:
                        self.driver.save_screenshot(str(BASE_DIR / "fatal_loop_error.png"))
                    except Exception:
                        pass
                    self.restart_driver()
                    time.sleep(60)
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass

def ensure_sample_config(path: Path) -> None:
    if path.exists():
        return
    sample = {
        "doctorville_user_id": "your_doctorville_id",
        "doctorville_user_pw": "your_doctorville_password",
        "hmp_user_id": "your_hmp_id",
        "hmp_user_pw": "your_hmp_password",
        "check_interval": DEFAULT_CHECK_INTERVAL,
        "survey_delay_minutes": 10,
        "log_file": str(DEFAULT_LOG_FILE),
        "history_file": str(DEFAULT_HISTORY_FILE),
        "live_history_file": str(DEFAULT_LIVE_HISTORY_FILE),
    }
    path.write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    ensure_sample_config(CONFIG_PATH)
    config = BotConfig.load(CONFIG_PATH)
    setup_logging(config.log_file)
    bot = DoctorvilleFullBot(config)
    bot.run_forever()
