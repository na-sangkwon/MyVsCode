import os
import re
import sys
import time
import datetime
import random
import platform
import traceback
import urllib.request
import urllib.parse
import json
import pyautogui
import pymysql
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, UnexpectedAlertPresentException, StaleElementReferenceException

# 삭제 매물 처리의 공용 판정(동일 매물 증명·번호 단독 소유·직전 재확인·기록)은 당근·오부사와 같은 함수를 쓴다.
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from util.property_utils import 삭제_허용_판정, 삭제_기록_남기기

# core/config.php의 $CFG['local_helper']['service_token'], OBJECT_reg/test.py·test_iros_manual.py의
# 같은 이름 상수와 반드시 같은 값이어야 한다(하나를 바꾸면 전부 같이 바꿀 것).
OBANG_SERVICE_TOKEN = '51b5f2f355a2e3958e6d5e9a744ab00b53cd181c3a9864ac'

def _오방_공용계정_조회():
    """
    [2026-09-27] 오방 로그인 이메일/비밀번호를 이 파일에 평문으로 박아두지 않고, 본섭
    core/config.php의 'obang'(전 직원 공용 계정) 값을 매 실행 시 API로 받아온다 — 저장 위치를
    새로 만들지 않고 이미 있던 apiGetObangServiceCredentials()를 그대로 쓴다. 원래 이 API는
    admin_id로 담당자 개인계정(pr_admin)을 조회하는 용도였는데, admin_id 없이 호출하면 공용계정을
    돌려주도록 그 함수를 확장해뒀다(obangtest/api/lib/lib_api.php, 같은 방식으로 본섭에도 배포 필요).
    OBJECT_reg/test.py::fetch_obang_credentials()와 같은 호출 방식(admin_id만 생략).
    """
    body = urllib.parse.urlencode({
        'fn': 'getobangservicecredentials',
        'service_token': OBANG_SERVICE_TOKEN,
    }).encode('utf-8')
    req = urllib.request.Request('https://obangkr.cafe24.com/api/get_api_lib.php', data=body, method='POST')
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode('utf-8'))
    if not res.get('ok'):
        raise RuntimeError(f'오방 공용계정 조회 실패: {res}')
    data = res['data']
    return data['obang_id'], data['obang_pw']

class ObangAutomationWorker:
    """ 오방부동산 웹사이트 제어 및 매물 업데이트/비공개 처리를 전담하는 클래스 """
    
    sele = {
        '원룸': [11, ['오픈형', '분리형', '통1.5룸', '1.5룸', '1.8룸']],
        '투룸/쓰리룸+': [12, ['투룸', '쓰리룸+']],
        '상가/사무실': [16, ['상가', '사무실']],
        '오피스텔': [13, []],
        '아파트': [14, []],
        '주택/고급빌라': [15, []],
        '공장/창고': [17, []],
        '토지': [18, []],
        '통건물': [19, ['상업용건물','상가주택','다가구주택','다세대주택','오피스텔','단독주택','도시형생활주택','주상복합건물','지식산업센터']],
    }

    def __init__(self, driver, data, mode, progress_callback=None, unattended=False, 공개표시_실제반영=False):
        self.driver = driver
        self.data = data
        self.mode = mode
        self.progress_callback = progress_callback
        # [2026-12-31 신규] 오방 공개표시 점검(공개표시_점검_및_보정)이 DB를 실제로 고칠지 여부. False면 "바꿀 목록"만 로그로 남기는 시험 상태다 —
        # 처음 며칠은 사람이 직접 확인한 값과 맞는지 본 뒤에 켜려고 기본값을 꺼짐으로 둔다(켜는 곳: pr_config auto_update 그룹의
        # 'obang_open_flag_sync_apply'='Y', auto.py::load_unattended_settings).
        self.공개표시_실제반영 = 공개표시_실제반영
        # 나스 무인 실행 등 사람이 화면 앞에 없는 경우 True — pyautogui 알림창은 사람 클릭을
        # 기다리며 무한정 멈추므로, 이때는 알림창 대신 progress_callback 로그로 대체한다.
        self.unattended = unattended

        self.complete_count = 0
        self.restart_ok = 0
        self.update_ok = 0
        self.end_ok = 0
        self.skip_count = 0
        # [처리결과 가시화] process_updates()의 per-item try/except가 예전엔 `except: pass`라
        # 처리 중 예외가 나면 그 매물은 성공/재등록/비공개/건너뜀 어디에도 집계되지 않고 조용히
        # 사라졌다 — 전체 대상건수와 집계 합계가 안 맞아도 원인을 알 길이 없었다. 이 카운트는
        # 그런 "설명되지 않는 예외"만 별도로 세어 완료 메시지에 드러낸다.
        self.error_count = 0
        # [처리결과 가시화] 거래완료 비공개 대상(DB완료_set)인데 "공개 상태 매물만" 보여주는
        # 검색 화면에 애초에 안 잡혀서(이미 비공개 처리돼 있는 등) 성공/스킵/실패 어디에도
        # 안 남던 건수 — 단독 테스트로 이미 완료된 매물 1건만 넣었는데 결과가 통째로 사라져서
        # "왜 하나도 표시가 안 되냐"는 질문이 나온 게 계기.
        self.not_found_count = 0
        # [2026-11-03 신규] 프로중개인에서 삭제된 매물을 오방에서도 삭제한 건수 — process_deletions() 참고.
        self.delete_ok = 0
        # [2026-11-08] 사람이 직접 고쳐야 하는 매물(사유·조치 문구 포함) — auto.py가 실행 뒤 담당자 알림으로 보낸다.
        # 구분 '거래완료삭제'는 비공개·삭제가 안 된 건이라 있으면 auto.py가 처리 기준일을 올리지 않고 다음 실행에서 다시 잡는다.
        self.조치필요_목록 = []
        # [2026-12-31 신규] 거래완료 비공개 단계(모든페이지_비공개처리)가 "공개 매물만" 목록을 끝까지 훑는 김에 모은 오방 공개 매물 번호 전체.
        # 공개표시_점검_및_보정()이 이 집합을 "오방이 지금 실제로 공개 중인 매물"의 기준으로 쓴다 — 목록을 따로 한 번 더 넘기지 않으려는 선택.
        # 수집완료는 마지막 쪽까지 정상으로 훑은 경우에만 True이고, 표시건수는 훑기 전에 화면이 알려준 "검색 매물 수"다(둘이 맞는지로 누락을 가린다).
        self.공개목록_오방코드_집합 = set()
        self.공개목록_표시건수 = None
        self.공개목록_수집완료 = False
        self.이번실행_비공개전환_오방코드 = set()
        # 공개표시_점검_및_보정()의 결과 — {'요약': 한 줄, '상세': 목록 포함 전문, '반영': 실제 반영 여부}. auto.py가 실행 뒤 pr_log에 남긴다.
        self.공개표시_점검결과 = None

    def _조치필요_추가(self, 구분, 오방코드, 사유, 조치):
        if any(x['구분'] == 구분 and x['외부번호'] == str(오방코드) for x in self.조치필요_목록):
            return
        self.조치필요_목록.append({'사이트': '오방', '외부번호': str(오방코드), '구분': 구분, '사유': 사유, '조치': 조치})

    def _경고_또는_로그(self, message):
        """ 수동 모드는 기존처럼 알림창으로 사람에게 묻고, 무인 모드는 로그로만 남기고 계속 진행한다. """
        if self.unattended:
            if self.progress_callback:
                self.progress_callback(0, 0, f"⚠️ {message}", 'determinate')
        else:
            pyautogui.alert(message)

    def modify_item(self, selector, value=''):
        element = self.driver.find_element(By.CSS_SELECTOR, selector)
        if element.is_displayed():
            try:
                if element.get_attribute('value'): element.clear()
            except: pass
            try: element.send_keys(value)
            except: pass

    def 현재페이지_매물번호수집(self, timeout=5):
        WebDriverWait(self.driver, timeout).until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "#search-items tr.admin_column")))
        ids = []
        for row in self.driver.find_elements(By.CSS_SELECTOR, "#search-items tr.admin_column"):
            try:
                pid = row.find_element(By.CSS_SELECTOR, "td:nth-of-type(2) strong").text.strip()
                if pid: ids.append(pid)
            except: continue
        return ids

    def 비공개여부(self, 토글):
        return (toggle_state.strip() == "1") if (toggle_state := 토글.get_attribute("data-state")) else False

    def 데이터베이스_공개상태_동기화(self, 새홈매물번호, 공개여부):
        # [근본수정] process_updates()가 오방 관리화면 토글에서 읽은 실제 공개/비공개 상태를
        # pr_object.obang_open_yn에 반영한다. 이 동기화가 없으면 오방 사이트에서는 이미
        # 공개(또는 비공개)로 확인됐어도 DB는 예전 값 그대로 남아, 그 값을 보는 화면의
        # 아이콘이 실제 상태와 계속 어긋나게 된다.
        try:
            conn = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            cur = conn.cursor()
            cur.execute("UPDATE pr_object SET obang_open_yn=%s WHERE object_code_new=%s", ('Y' if 공개여부 else 'N', 새홈매물번호))
            conn.commit()
            cur.close(); conn.close()
        except Exception as e:
            print(f"[❌ obang_open_yn 동기화 실패] 새홈번호:{새홈매물번호} 오류:{e}")

    def 비공개로_전환(self, 매물번호, timeout=6):
        행 = WebDriverWait(self.driver, timeout).until(EC.presence_of_element_located((By.CSS_SELECTOR, f"#tr_{매물번호}")))
        토글 = WebDriverWait(행, timeout).until(EC.element_to_be_clickable((By.CSS_SELECTOR, "td:nth-of-type(3) .btn-group[onclick^='activated_change']")))
        if self.비공개여부(토글): return "skip"
        토글.click()
        try:
            WebDriverWait(self.driver, timeout).until(lambda d: self.비공개여부(d.find_element(By.CSS_SELECTOR, f"#tr_{매물번호} td:nth-of-type(3) .btn-group[onclick^='activated_change']")))
            return "ok"
        except: return "fail"

    def 선택목록_비공개처리(self, 비공개할매물번호들_arr, timeout=6):
        성공, 스킵, 실패 = [], [], []
        for pid in 비공개할매물번호들_arr:
            try:
                결과 = self.비공개로_전환(pid, timeout=timeout)
                if 결과 == "ok": 성공.append(pid)
                elif 결과 == "skip": 스킵.append(pid)
                else: 실패.append(pid)
            except: 실패.append(pid)
        print(f"[비공개 처리] 성공:{len(성공)} / 이미 비공개:{len(스킵)} / 실패:{len(실패)}")
        return {"성공": 성공, "이미비공개": 스킵, "실패": 실패}

    def 현재페이지_비공개처리(self, DB완료_set, timeout=6):
        현재페이지_매물번호들_arr = self.현재페이지_매물번호수집()
        # 비공개로 바꾸기 전에 모은다 — 이 쪽에서 방금 숨긴 매물도 "이 목록을 읽을 때는 공개였던 것"이라 집합에 들어가고,
        # 숨긴 것은 점검 단계에서 이번실행_비공개전환_오방코드로 빼서 비공개로 센다.
        self.공개목록_오방코드_집합.update(현재페이지_매물번호들_arr)
        비공개할매물번호들_arr = [pid for pid in 현재페이지_매물번호들_arr if pid in DB완료_set]
        # if not 비공개할매물번호들_arr: return {"성공": [], "이미비공개": [], "실패": []}
        return self.선택목록_비공개처리(비공개할매물번호들_arr, timeout=timeout)

    def 다음페이지_있나(self):
        els = self.driver.find_elements(By.XPATH, "//ul[@id='paging']//a[contains(., '다음')]")
        return els[0] if els else None

    def 다음페이지로_이동(self, timeout=10):
        링크 = self.다음페이지_있나()
        if not 링크: return False
        기존_첫행 = None
        기존행들 = self.driver.find_elements(By.CSS_SELECTOR, "#search-items tr.admin_column")
        if 기존행들: 기존_첫행 = 기존행들[0]
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", 링크)
        링크.click()
        wait = WebDriverWait(self.driver, timeout)
        if 기존_첫행:
            try: wait.until(EC.staleness_of(기존_첫행))
            except: pass
        wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "#search-items tr.admin_column")))
        return True

    def _페이지_링크_클릭(self, 링크문구, timeout=10):
        """페이지 이동 링크('마지막'/'이전' 등)를 눌러 새 목록이 뜰 때까지 기다린다. 링크가 없으면 False."""
        링크들 = self.driver.find_elements(By.XPATH, f"//ul[@id='paging']//a[contains(., '{링크문구}')]")
        if not 링크들: return False
        기존행들 = self.driver.find_elements(By.CSS_SELECTOR, "#search-items tr.admin_column")
        기존_첫행 = 기존행들[0] if 기존행들 else None
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", 링크들[0])
        링크들[0].click()
        wait = WebDriverWait(self.driver, timeout)
        if 기존_첫행:
            try: wait.until(EC.staleness_of(기존_첫행))
            except: pass
        wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "#search-items tr.admin_column")))
        return True

    def 모든페이지_비공개처리(self, 최대페이지=None, timeout=8):
        """
        마지막 페이지에서 시작해 '이전'이 없을 때까지 거꾸로 처리.
        - obangData['거래완료매물']과 현재 페이지를 교집합 후 비공개 처리
        - 최대페이지: 안전장치(정수). None이면 제한 없음.
        [2026-11-05 순서 변경] 예전엔 첫 페이지부터 '다음'으로 넘겼는데, 이 목록은 '공개 매물만' 필터라
        앞 페이지에서 매물을 비공개로 바꾸면 목록이 줄어 뒤 매물이 앞으로 당겨지고(페이지 링크가
        /100, /200처럼 위치 번호 방식), 다음 페이지를 누르면 당겨진 매물들을 한 번도 검사하지 못하고
        건너뛰었다(2026-11-05 직접 재현: 같은 방식으로 114건을 닫으니 29건이 빠짐). 거꾸로 가면 뒤쪽에서
        숨겨도 아직 안 본 앞 페이지는 밀리지 않는다. 검토했다가 버린 방법: 대상마다 코드로 다시 검색 —
        건수만큼 검색이 늘어 느려서 제외.
        """
        DB완료_set = set(str(x).strip() for x in (self.data.get('거래완료매물') or []) if str(x).strip())
        총성공, 총스킵, 총실패 = [], [], []
        페이지 = 1

        # 점검용 기준값 — 비공개로 바꾸기 시작하기 전(=첫 쪽이 떠 있는 지금)의 "검색 매물 수 : N건"을 읽어 둔다. 끝까지 훑은 뒤 모은 번호 수가
        # 이 값과 다르면 중간에 누락이 있었다는 뜻이라 공개표시_점검_및_보정()이 DB를 건드리지 않는다.
        self.공개목록_오방코드_집합 = set()
        self.공개목록_수집완료 = False
        표시건수_문구 = re.search(r'검색 매물 수\s*:\s*([\d,]+)\s*건', self.driver.find_element(By.TAG_NAME, 'body').text)
        self.공개목록_표시건수 = int(표시건수_문구.group(1).replace(',', '')) if 표시건수_문구 else None

        self._페이지_링크_클릭('마지막', timeout=timeout)  # 한 페이지뿐이면 링크가 없어 그대로 현재(유일한) 페이지를 처리한다

        while True:
            print(f"\n=== [{페이지}페이지] 비공개 처리 시작 ===")
            if self.progress_callback:
                self.progress_callback(페이지, 100, f"🔒 오방 완료 매물 일괄 비공개 전환 중... ({페이지}페이지 분석 중)", mode='indeterminate')

            결과 = self.현재페이지_비공개처리(DB완료_set, timeout=timeout)
            총성공 += 결과.get("성공", [])
            총스킵 += 결과.get("이미비공개", [])
            총실패 += 결과.get("실패", [])
            if 최대페이지 and 페이지 >= 최대페이지: break
            이동됨 = self._페이지_링크_클릭('이전', timeout=timeout)
            if not 이동됨: break
            페이지 += 1

        # [처리결과 가시화] 검색 화면 자체가 "공개 상태인 매물만" 보여주도록 필터돼 있어서
        # (process_closures()가 #only_public='public'로 걸어둔다), DB완료_set에 있는 매물이
        # 이미 비공개 처리돼 있거나 어떤 이유로든 목록에 전혀 안 잡히면 성공/스킵/실패 어디에도
        # 안 남고 조용히 사라졌다 — 페이지를 다 훑고도 못 찾은 나머지를 명시적으로 집계한다.
        # 위 반복이 예외 없이 끝까지 돈 경우만 완료로 본다 — 최대페이지로 일부러 끊은 실행은 목록이 일부뿐이라 완료가 아니다.
        self.공개목록_수집완료 = 최대페이지 is None
        self.이번실행_비공개전환_오방코드 = set(총성공)
        전체_처리된_집합 = set(총성공) | set(총스킵) | set(총실패)
        총미등록 = sorted(DB완료_set - 전체_처리된_집합)
        return {"성공": 총성공, "이미비공개": 총스킵, "실패": 총실패, "미등록": 총미등록}

    def 메모에마크추가(self, 메모, 마크='-- '):
        if not 메모: return ""            
        return "<br>".join([f"{마크}{line}" for line in 메모.split("<br>") if line.strip()])       

    def 단일오방매물업데이트(self, 업데이트정보):
        if not 업데이트정보: return
        main_option, main_important, I_memo = '', '', ''
        current_date = datetime.date.today()
        formatted_date = current_date.strftime("%Y-%m-%d")

        admin_name = 업데이트정보['admin_name']
        object_code_new = 업데이트정보['object_code_new']
        request_code = 업데이트정보['request_code']
        # [2026-09-16 수정 — 다른 세션 DB 마이그레이션 반영] auto.py의 obang_data()가 이제
        # land_code/building_code/room_code 대신 land_group_code/building_group_code/
        # room_group_code를 담아 보낸다(아래 세 변수는 실제로 이 함수 안에서 쓰이지 않는
        # 값이라 이름만 맞춰둔다 — 366번째 줄 주석 처리된 디버그 로그가 유일한 참조).
        object_type1, object_type2, land_code = 업데이트정보.get('object_type1', ''), 업데이트정보.get('object_type2', ''), 업데이트정보.get('land_group_code', '')
        building_code, room_code, tr_target = 업데이트정보.get('building_group_code', ''), 업데이트정보.get('room_group_code', ''), 업데이트정보.get('tr_target', '')
        object_type, object_ttype = 업데이트정보.get('object_type', ''), 업데이트정보.get('object_ttype', '')
        
        obinfo_trading = '' if 업데이트정보['request_trading'] =='' else 업데이트정보['request_trading']
        obinfo_deposit1 = '' if 업데이트정보['request_deposit1'] =='' else 업데이트정보['request_deposit1']
        
        if obinfo_deposit1 == '' :
            land_address = 업데이트정보.get('land_address', '주소 미기재')

            if self.unattended:
                # 무인 모드는 팝업으로 사람에게 물어볼 수 없으므로 자동으로 건너뛴다.
                # DB 조회 로직(obang_data)이 매번 대상 후보를 새로 뽑기 때문에, 나중에 사람이
                # 임대료를 채워 넣으면 별도 재처리 큐 없이도 다음 실행 때 자연히 다시 시도된다.
                self._경고_또는_로그(f"[자동 건너뜀-임대료누락] 새홈번호:{object_code_new} 주소:{land_address}")
                self.skip_count += 1
                self.driver.find_element(By.CSS_SELECTOR, '#menu-product-1 > a').click()
                time.sleep(0.5)
                return "skip"

            import sys
            msg = f"[새홈 매물번호: {object_code_new}]\n주소: {land_address}\n\n임대료 값이 누락되었습니다! 이 매물을 건너뛰시겠습니까?"
            ans = pyautogui.confirm(text=msg, title="⚠️ 임대료 누락 경고", buttons=['건너뛰기(예)', '프로그램 종료(아니오)'])
            if ans == '건너뛰기(예)':
                self.skip_count += 1
                self.driver.find_element(By.CSS_SELECTOR, '#menu-product-1 > a').click()
                time.sleep(0.5)
                return "skip"
            else:
                self.driver.quit(); sys.exit()
            
        obinfo_deposit2 = '' if 업데이트정보['request_deposit2'] =='' else 업데이트정보['request_deposit2']
        obinfo_deposit3 = '' if 업데이트정보['request_deposit3'] =='' else 업데이트정보['request_deposit3']
        obinfo_rent1 = '' if 업데이트정보['request_rent1'] =='' else 업데이트정보['request_rent1']
        obinfo_rent2 = '' if 업데이트정보['request_rent2'] =='' else 업데이트정보['request_rent2']
        obinfo_rent3 = '' if 업데이트정보['request_rent3'] =='' else 업데이트정보['request_rent3']    
        request_manager = '' if 업데이트정보['request_manager'] =='' else 업데이트정보['request_manager']
        request_mmoney = 업데이트정보['request_mmoney']
        request_area1 = 업데이트정보['request_area1']
        request_mlist = 업데이트정보['request_mlist']
        tr_memo = 업데이트정보['tr_memo']

        location_do = 업데이트정보['land_do']
        if location_do.endswith('도'):
            if '경상남도' in location_do: location_do = '경남'
            elif '경상북도' in location_do: location_do = '경북'
            elif '충청남도' in location_do: location_do = '충남'
            elif '충청북도' in location_do: location_do = '충북'
            elif '전라남도' in location_do: location_do = '전남'
            elif '전라북도' in location_do: location_do = '전북'
            elif '강원특별자치도' in location_do: location_do = '강원'
            else: location_do = location_do[:-1]
        elif location_do.endswith('특별시'): location_do = location_do[:-3]

        # [버그 수정 - 2026-09-23] auto.py의 o_query가 land_jibun을 land_jibung으로 별칭 처리하도록
        # 스키마 마이그레이션됐는데(1efb3b6), 이 파일은 그때 함께 안 고쳐져서 KeyError: 'land_jibun'로
        # 매번 실패하고 있었다(나스 실행 로그로 실제 확인) — 더 심각한 건 이 예외가 이미 "관리"→"수정"
        # 페이지 진입 이후 시점이라, except로 잡혀도 검색 목록 화면으로 못 돌아가 그 뒤 모든 매물까지
        # "#search_id 못 찾음"으로 연쇄 실패시켰다.
        location_detail = 업데이트정보['land_dong'] + 업데이트정보['land_jibung'] if 업데이트정보['land_li'] == '' else 업데이트정보['land_li'] + ' ' + 업데이트정보['land_jibung']
        main_area, land_memo = 업데이트정보['land_totarea'], 업데이트정보['land_memo']
        land_memo_formatted = self.메모에마크추가(land_memo , '· ')
        if land_memo_formatted: I_memo += ("<br>" if I_memo else "") + land_memo_formatted
        main_important = 업데이트정보.get('land_important', '').strip()

        basic_secret = ('' if tr_memo == '' else tr_memo + Keys.ENTER) + ('' if land_memo == '' else land_memo + Keys.ENTER)
            
        if tr_target in ['건물', '층호수']:
            building_grndflr, building_ugrndflr = 업데이트정보['building_grndflr'], 업데이트정보['building_ugrndflr']
            main_area = 업데이트정보['building_totarea']
            building_memo_formatted = self.메모에마크추가(업데이트정보['building_memo'] , '· ')
            main_option += ','+업데이트정보.get('building_option', '').strip() if main_option != '' else 업데이트정보.get('building_option', '').strip()
            main_important += ','+업데이트정보.get('building_important', '').strip() if main_important != '' else 업데이트정보.get('building_important', '').strip()
            if building_memo_formatted: I_memo += ("<br>" if I_memo else "") + building_memo_formatted
            basic_secret += '' if 업데이트정보['building_memo'] == '' else 업데이트정보['building_memo'] + Keys.ENTER

        if tr_target == '층호수':
            room_status = ' '+업데이트정보['room_status'] if 업데이트정보['room_status']!='미확인' else ' 상태미확인' 
            room_gate1 = ' '+업데이트정보['room_gate1'] if 업데이트정보['room_gate1']!='비밀번호' else ' 방' 
            location_detail += ('' if 업데이트정보['room_num'] == '' else ' ' + 업데이트정보['room_num']) + (room_status+room_gate1+(':'+업데이트정보['room_gate2'] if 업데이트정보['room_gate2'] != '' else '') if room_gate1 != ' 미확인' else ' 미확인')
            main_area = 업데이트정보['room_area1']
            main_option += ','+업데이트정보.get('room_option', '').strip() if main_option != '' else 업데이트정보.get('room_option', '').strip()
            main_important += ','+업데이트정보.get('room_important', '').strip() if main_important != '' else 업데이트정보.get('room_important', '').strip()
            room_memo_formatted = self.메모에마크추가(업데이트정보['room_memo'] , '· ')
            if room_memo_formatted: I_memo += ("<br>" if I_memo else "") + room_memo_formatted
            basic_secret += '' if 업데이트정보['room_memo'] == '' else 업데이트정보['room_memo'] + Keys.ENTER
            
        basic_secret = f"[새홈{object_code_new}] 수정일:"+formatted_date+" "+admin_name + Keys.ENTER +" https://obangkr.cafe24.com/web/request/request_view/view_give_request_detail.php?request_code="+request_code
        main_area_pyeong = str(int(float(main_area)/3.305785)) if main_area != '' else ''

        if tr_target == '층호수' and object_type == '주거용' and 업데이트정보.get('room_rcount', '') != '':
            rcnt = float(업데이트정보['room_rcount'])
            if 1 <= rcnt < 2:
                object_type1 = '원룸'
                object_type2 = "오픈형" if "오픈형" in main_important else "분리형"
            elif rcnt >= 2:
                object_type1 = '투룸/쓰리룸+'
                object_type2 = '투룸' if rcnt == 2 else '쓰리룸+'
        elif tr_target == '층호수' and object_type == '상업용': object_type1 = '상가/사무실'
        elif tr_target == '층호수' and object_type == '공업용': object_type1 = '공장/창고'
        elif tr_target == '건물':
            object_type1 = '공장/창고' if object_type == '공업용' else '통건물'
            object_type2 = '다가구주택' if object_type == '주거용' else '상업용건물'
        elif tr_target == '토지': object_type1 = '토지'

        if object_type1 != '':
            self.driver.find_element(By.ID, f'category_{self.sele[object_type1][0]}').click()
            if self.sele[object_type1][1]: 
                for a in self.driver.find_elements(By.CLASS_NAME, f'main_{self.sele[object_type1][0]}'):
                    if a.text == object_type2: a.click()   

        거래종류값 = '전/월세' if ',' in object_ttype and '전세' in object_ttype and '월세' in object_ttype else object_ttype
        for group in self.driver.find_elements(By.CLASS_NAME, 'form-group'):
            try:
                if '거래종류' in group.find_element(By.CLASS_NAME, 'control-label').text:
                    for btn in group.find_elements(By.XPATH, './/div[contains(@class, "btn-group")]//div[contains(@class, "btn")]'):
                        if 거래종류값 in btn.text.strip(): btn.click(); break
                    break
            except: pass

        if 거래종류값 == '전/월세':
            first_deposit, first_rent = None, None
            for deposit, rent in [(obinfo_deposit1, obinfo_rent1), (obinfo_deposit2, obinfo_rent2), (obinfo_deposit3, obinfo_rent3)]:
                deposit_val, rent_val = int(deposit or 0), int(rent or 0)
                if deposit_val > 0 and rent_val == 0: self.modify_item("#full_rent_price", deposit_val)
                elif rent_val > 0 and first_deposit is None:
                    first_deposit, first_rent = deposit_val, rent_val
                    self.modify_item("#monthly_rent_deposit", first_deposit)  
                    self.modify_item("#monthly_rent_price", first_rent)       
        else:
            if obinfo_deposit1 != '': self.modify_item("#full_rent_price", obinfo_deposit1)  
            if obinfo_deposit1 != '': self.modify_item("#monthly_rent_deposit", obinfo_deposit1)  
            if obinfo_rent1 != '': self.modify_item("#monthly_rent_price", obinfo_rent1)  
            if obinfo_trading != '': self.modify_item("#sell_price", obinfo_trading)  

        if request_manager=='별도': self.modify_item("#mgr_price", request_mmoney)
        if tr_target == '층호수':
            관리내역ex = request_mlist.split(',') + ['일반관리']
            try:
                for item in 관리내역ex:
                    for 관리내역 in self.driver.find_elements(By.XPATH, '//*[@id="mgr_include_checkbox"]/input'):
                        if item == 관리내역.get_attribute("value") and not 관리내역.is_selected(): 관리내역.click(); break
            except: pass    
            if request_area1 != '' : self.modify_item("#real_area", request_area1)
            if 업데이트정보['room_floor'] != '' : self.modify_item("#current_floor", 업데이트정보['room_floor'])
            self.driver.find_element(By.XPATH, '//*[@id="enter_year"]').clear() 
            self.driver.find_element(By.XPATH, '//*[@id="enter_year"]').send_keys('입주협의' if '사용' in 업데이트정보['room_status'] else '즉시입주') 

        secret_box = self.driver.find_element(By.XPATH, '//*[@id="info_base"]/div[2]/div[13]/div[2]/textarea')
        secret_box.clear(); secret_box.send_keys(basic_secret) 

        if tr_target != '토지':
            main_collections = [option.strip() for option in list(set(main_option.split(',') + main_important.split(','))) if option.strip()]
            replace_options = {"가스렌지": "가스레인지", "지상주차장": "주차장", "지하주차장": "주차장", "벽걸이에어컨": "에어컨", "천정형에어컨": "에어컨", "건물CCTV": "CCTV", "전자렌지": "전자레인지", "구분공간": "내실"}    
            updated_options = [replace_options.get(opt, opt) for opt in main_collections]
            replace_importants = {"복층형": "복층형 구조", "무권리": "권리금 무", "전세대출가능": "전세대출", "천정형에어컨": "천정에어컨", "전자렌지": "전자레인지", "지상주차장": "주차장"}    
            updated_importants = [replace_importants.get(imp, imp) for imp in main_collections]
            if "엘리베이터" in updated_options: updated_importants.append("엘리베이터")  
            if "주차장" in updated_options: updated_importants.append("주차장")  
            if tr_target == '층호수' and 업데이트정보['room_floor'] == '1': updated_importants.append("1층")    
            
            for box in self.driver.find_elements(By.XPATH, '//*[@id="info_add"]/div[2]/div[17]/div[2]/div/label'):
                if box.text.strip().replace('\n', ' ') in updated_importants and not "active" in box.get_attribute("class"): box.click()
            
            # 🔥 [오타 수정] By.TAG_TAG_NAME 이었던 잘못된 부분을 By.TAG_NAME 으로 전면 수정
            for box in self.driver.find_elements(By.XPATH, '//*[@id="option"]/div/label'):
                if box.find_element(By.TAG_NAME, 'input').get_attribute('value').strip() in updated_options and not "active" in box.get_attribute("class"): box.click()

            object_detail = '[ 매 물 기 본 정 보 ]'
            if object_type == '주거용' and tr_target == '층호수' and 업데이트정보.get('room_rcount', '') != '':
                object_detail += f'<p>● 방: {int(float(업데이트정보["room_rcount"]))}개 / 욕실:{업데이트정보["room_bcount"]}개</p>'
            else:
                if tr_target == '건물' and building_grndflr: object_detail += f'<p>● 총층: {str(building_grndflr-building_ugrndflr)}층 (지상{str(building_grndflr)}층 / 지하{str(building_ugrndflr)}층)</p>'
                elif tr_target == '층호수' and main_area: object_detail += f'<p>● 면적: {main_area}㎡ (약{main_area_pyeong}평)</p>'
            
            if I_memo: object_detail += '<p><br>[ 매 물 주 요 특 징 ]</p><p>' + I_memo + '</p>'
            
            # 🔥 [원형 전수 복원] 유실되었던 3줄짜리 상세 홍보문구 레이아웃 전체 복구 완료
            detail = '<p>' + object_detail + '<br></p><p>----------------------------------------------------------------------------------------------</p>'
            detail += '<p>◈아직 등록되지 않은 매물도 다수 보유중이니 더 많은 매물을 안내받길 원하신다면 문의주시기 바랍니다.</p>'
            detail += '<p>◈편하게 연락 주시고 홈페이지도 방문해보세요!!</p><p>※렌트프리, 옵션, 협의사항 등 끝까지 도와드리겠습니다.</p>'
            detail += '<p>----------------------------------------------------------------------------------------------<br></p>'
            
            self.driver.switch_to.frame(self.driver.find_element(By.XPATH, '//*[@id="cke_1_contents"]/iframe'))            
            text_area = self.driver.find_element(By.XPATH, '//body')
            if text_area.get_attribute('innerHTML').strip() in ['', '<p><br></p>']:
                self.driver.execute_script("arguments[0].innerHTML = arguments[1];", text_area, detail)
            self.driver.switch_to.default_content()             

            try:
                # time.sleep(1)
                print("수정후 시작")
                수정후최신으로갱신버튼들 = self.driver.find_elements(By.XPATH, '//*[@id="product_form"]/div[7]/button[2]')
                if len(수정후최신으로갱신버튼들) > 0:
                    print("수정후최신으로갱신버튼들 개수:"+str(len(수정후최신으로갱신버튼들)))
                    # 수정후최신으로갱신버튼들이 존재하는 경우의 코드
                else:
                    print("수정후최신으로갱신버튼들이 페이지에 존재하지 않습니다.")       
                # pyautogui.alert("등록완료 수정 정상?")     
                # 수정후최신으로갱신버튼의 XPath를 사용하여 요소 찾기
                # time.sleep(1)
                수정후최신으로갱신버튼 = self.driver.find_element(By.XPATH, '//*[@id="product_form"]/div[7]/button[2]')
                수정후최신으로갱신버튼.click()
                try:
                    # 최대 3초 동안 수정후최신으로갱신버튼이 사라질 때까지 대기
                    WebDriverWait(self.driver, 3).until(EC.invisibility_of_element((By.XPATH, '//*[@id="product_form"]/div[7]/button[2]')))
                    print("정상적으로 최신등록일로갱신되었습니다.")
                except:
                    # 3초 내에 최신등록일로갱신 버튼이 사라지지 않으면 오류 메시지 출력
                    self._경고_또는_로그(f"[새홈번호:{object_code_new}] 정상적으로 최신등록일로갱신되지 않았습니다.")
                print("최신등록일로갱신 종료")

                # pyautogui.alert(f"{location_detail}\n\n등록완료 확인!! land_code:{land_code} building_code:{building_code} room_code:{room_code}")
            except Exception as e:
                self._경고_또는_로그(f"[새홈번호:{object_code_new}] 최신등록일로갱신시키기 에러발생: {e}")
                print("최신등록일로갱신시키기 에러발생:", str(e))
        
            # try:
            #     btn = self.driver.find_element(By.XPATH, '//*[@id="product_form"]/div[7]/button[2]')
            #     btn.click()
            #     WebDriverWait(self.driver, 3).until(EC.invisibility_of_element(btn))
            # except: pyautogui.alert("갱신 실패")            

    def _검색화면으로_복귀(self, timeout=10):
        """
        [복구 전용] process_updates() 루프 도중 어떤 매물에서 예외가 나면, 그 시점에 브라우저가
        검색목록 화면이 아니라 다른 화면(예: "관리"->"수정"으로 들어간 폼 화면 중간)에 멈춰있을
        수 있다 — 다음 매물을 그대로 진행하면 #search_id를 못 찾아 실패가 연쇄적으로 번진다
        (2026-09-23 나스 실행에서 실제로 재현: 매물 1건의 KeyError가 나머지 37건 전부를
        "no such element: #search_id"로 연쇄 실패시켰다). process_closures()가 process_updates()
        직후 복귀할 때 이미 쓰는 것과 같은 방식(사이드바 매물 메뉴 강제클릭)을 그대로 재사용한다.
        """
        try:
            메뉴버튼 = self.driver.find_element(By.CSS_SELECTOR, '#menu-product-1 > a')
            self.driver.execute_script("arguments[0].click();", 메뉴버튼)
            WebDriverWait(self.driver, timeout).until(EC.presence_of_element_located((By.ID, "search_id")))
        except Exception as 복구_오류:
            print(f"   [❌ 검색화면 복귀 실패] 다음 매물도 연쇄 실패할 수 있습니다: {복구_오류}")

    def process_updates(self):
        obang_update = self.data['업데이트매물']
        오방매물정보 = self.data['오방매물정보']
        total_items = len(obang_update)
        
        for idx, update_code in enumerate(obang_update, 1):
            if self.progress_callback:
                self.progress_callback(idx, total_items, f"🔄 오방 업데이트 중... ({idx}/{total_items} 완료) | 건너뜀: {self.skip_count}개")
                
            try:
                매물번호입력창 = self.driver.find_element(By.CSS_SELECTOR, "#search_id")
                매물번호입력창.clear(); 
                print(f"{update_code} 1.매물번호입력창 초기화")
                매물번호입력창.send_keys(update_code); 
                print("----- 2.매물번호입력창에 매물번호 입력")
                time.sleep(0.2); 
                매물번호입력창.send_keys(Keys.ENTER)
                print("----- 3.엔터(매물조회)")

                # [2026-10-01 버그수정 — 실사용 재현(오방코드 19731, 오방사이트에서 이미 삭제됨)으로
                # 확인] 삭제된 매물은 검색결과가 영구히 0건이라 아래처럼 결과[0]을 바로 인덱싱하면
                # IndexError로 죽어서 "처리 실패"로 잘못 집계됐었다. 빈 리스트일 때는 False를 돌려줘
                # WebDriverWait가 계속 재시도하게 하고, 끝까지 안 뜨면(=삭제 추정) 타임아웃을 잡아
                # 바로 아래 "자료없는 오방코드"와 같은 취급(건너뜀)으로 수렴시킨다.
                try:
                    WebDriverWait(self.driver, 5).until(
                        lambda d: (els := d.find_elements(By.CSS_SELECTOR, "#search-items tr strong")) and els[0].text.strip() == update_code
                    )
                except TimeoutException:
                    print(f"[⚠️ 검색결과 없음 - 오방코드:{update_code}] 삭제된 매물로 추정되어 건너뜁니다")
                    self.skip_count += 1
                    continue
                if len(self.driver.find_element(By.ID, "search-items").find_element(By.TAG_NAME, "tr").find_elements(By.TAG_NAME, "td")) == 1:
                    print(f"자료없는 오방코드: {update_code}")
                    self.skip_count += 1
                    continue

                #자료 존재유무 확인 = 첫번째목록의열개수가 1이면 자료없음을 의미
                첫번째목록의열개수 = len(self.driver.find_element(By.ID, "search-items").find_element(By.TAG_NAME, "tr").find_elements(By.TAG_NAME, "td"))
                # print(첫번째목록의열개수)
                # pyautogui.alert(f"첫번째목록의열개수 확인:{update_code}")
                if 첫번째목록의열개수 == 1:
                    print(f"자료없는 오방코드: {update_code}")
                    self.skip_count += 1
                    continue

                before_target = self.driver.find_element(By.CSS_SELECTOR, f"#tr_{update_code} > td:nth-child(15) > div").get_attribute('title').split(' ')[0]
                before_date = datetime.datetime.strptime(before_target , '%Y-%m-%d')
                today = datetime.datetime.today()
                print(f"----- before_date: ", before_date)
                # print(f"{update_code} today: ", today)
                # if before_date == today:            

                # 오늘 날짜와 비교하여 출력
                if before_target == str(datetime.date.today()):
                    print("----- 5.Today! pass")
                    self.skip_count += 1
                    continue
                elif before_date > today:
                    print("----- 5.Future Date! pass")
                    self.skip_count += 1
                    continue

                행 = WebDriverWait(self.driver, 6).until(EC.presence_of_element_located((By.CSS_SELECTOR, f"#tr_{update_code}")))
                토글 = 행.find_element(By.CSS_SELECTOR, "td:nth-of-type(3) .btn-group[onclick^='activated_change']")
                제목 = 행.find_element(By.CSS_SELECTOR, "td:nth-of-type(9) .admin_title_section").text
                print("조회수입력란 찾음")

                # [근본수정] 아래 if/else 어느 쪽을 타든 마지막에는 실제 토글 상태를 DB(obang_open_yn)에
                # 동기화한다 — 조건 판정에 쓴 값을 그대로 재사용(중복 DOM 조회 방지)하기 위해 미리 읽어둔다.
                현재_비공개여부 = self.비공개여부(토글)
                새홈매물번호 = (오방매물정보.get(update_code) or {}).get('object_code_new', '')

                if 현재_비공개여부 and not 제목 in ['상가/사무실','원룸','투룸','테스트','투룸/쓰리룸+']:
                    print(f"기본제목을 사용하지 않는 비공개매물 오방코드:{update_code}")
                    재오픈_성공 = False
                    try:
                        # [버그 수정 - 2026-10-08] 조회수 배지(.viewbadge)를 클릭해 입력칸을 여는 방식은 쓸 수 없다 —
                        # '조회' 열(td 18번째)이 class="hidden-xs responsive_cell"이라 창 폭에 따라 display:none이고
                        # (headless 1400px에서도 숨겨짐을 실제로 확인), 그러면 배지 크기가 0이라 클릭하면
                        # "element not interactable"이 난다(오방코드 25247, 21533이 이틀 연속 이 사유로 공개전환 실패).
                        # 사이트가 입력칸에서 포커스가 빠질 때 보내는 요청(/adminproduct/view_cnt_change)을 UI 없이
                        # 그대로 보낸다 — 열이 보이든 숨겨졌든 같은 결과다. 응답 "1"이 성공이다(사이트 스크립트 기준).
                        조회수응답 = self.driver.execute_async_script(
                            "var cb=arguments[arguments.length-1];"
                            "$.ajax({url:'/adminproduct/view_cnt_change',type:'POST',data:{product_id:arguments[0],view_cnt:0},"
                            "success:function(d){cb(String(d));},error:function(){cb('ERR');}});", update_code)
                        if 조회수응답.strip() != "1":
                            raise RuntimeError(f"조회수 초기화 요청이 실패했습니다(응답: {조회수응답.strip()[:40]})")
                        print("조회수 초기화")

                        토글.click() #공개로 전환
                        print("공개전환 완료")
                        self.restart_ok += 1
                        재오픈_성공 = True
                    except Exception as e:
                        print("조회수 초기화 및 공개전환 실패")
                        self._경고_또는_로그(f"[오방코드:{update_code}] 조회수 초기화/공개전환 실패: {e}")

                    # 클릭 시도가 실제로 먹혔는지는 예외 발생 여부만으로 단정할 수 없으므로,
                    # 토글을 다시 읽어 최종 상태 그대로 DB에 반영한다(추정이 아니라 실측).
                    if 새홈매물번호:
                        self.데이터베이스_공개상태_동기화(새홈매물번호, 공개여부=not self.비공개여부(토글))

                    # [2026-10-08] 다시 공개하지 못했으면 이 매물은 목적(재노출)을 이루지 못한 것이다 — 예전에는
                    # 실패가 로그에만 남고 아래 갱신까지 이어져 성공으로 집계돼, 요약에 실패 0으로 찍히며 이틀간
                    # 조용히 지나갔다. 비공개 상태 그대로 갱신해 봐야 의미가 없으므로 실패로 집계하고 넘어간다.
                    if not 재오픈_성공:
                        self.error_count += 1
                        continue

                    #수정페이지로 전환
                    행.find_element(By.CSS_SELECTOR, "td:nth-child(14) > div:nth-child(1)").click() #관리 클릭
                    self.driver.find_element(By.CSS_SELECTOR, f'#tr_{update_code} > td:nth-child(14) > div.dropdown.open > ul > li:nth-child(1)').click() #수정 클릭
                    #재등록 프로세스 시작
                    선택된매물정보 = 오방매물정보.get(update_code)
                    print("선택된매물정보:",선택된매물정보)
                    res_update = self.단일오방매물업데이트(선택된매물정보)
                    if res_update == "skip":
                        self.skip_count += 1
                        continue

                else:
                    print("----- 이미 공개된 매물")
                    # continue
                    # pyautogui.alert(f"이미 공개된 매물 오방코드:{update_code}")
                    # 여기로 온 이유는 (1) 이미 공개상태이거나 (2) 비공개지만 기본제목이라 자동공개를
                    # 건너뛴 경우, 둘 중 하나다 — 토글을 건드리지 않았으므로 위에서 읽어둔 현재
                    # 상태(현재_비공개여부) 그대로 DB에 반영한다(무조건 'Y'로 쓰면 (2)의 경우를 틀리게 만든다).
                    if 새홈매물번호:
                        self.데이터베이스_공개상태_동기화(새홈매물번호, 공개여부=not 현재_비공개여부)
                    print("----- 5.past Date! update")
                    행.find_element(By.CSS_SELECTOR, "td:nth-child(14) > div:nth-child(1)").click() #관리 클릭
                    print("----- 5-1.관리 클릭")
                    self.driver.find_element(By.CSS_SELECTOR, f'#tr_{update_code} > td:nth-child(14) > div.dropdown.open > ul > li:nth-child(7)').click() #최신등록일로갱신 클릭
                    print("----- 5-2.최신등록일로갱신 클릭")

                #거래완료 해제
                # [2026-10-01 버그수정 — 실사용 재현(오방코드 15603)으로 확인] 바로 위 "최신등록일로갱신"
                # 클릭이 비동기로 해당 행을 다시 그리는데, 그 재렌더링이 하필 아래 요소 조회 직후~text
                # 읽기 사이에 끼면 StaleElementReferenceException으로 이 매물 전체가 처리실패 처리됐다.
                # iros_document_issue.py의 기존 관례(stale이 뜬 개별 요소는 조용히 건너뛰고 나머지는
                # 그대로 쓴다)를 그대로 따른다 — 전부 stale이어도 아래 "완료라벨 없음" 분기로 안전하게
                # 빠지므로 재시도 없이도 죽지 않는다.
                status_span = self.driver.find_elements(By.XPATH, f'//*[@id="tr_{update_code}"]/td[10]/span')
                # print(status_span.text)
                span_texts = []
                for span in status_span:
                    try:
                        span_texts.append(span.text)
                    except StaleElementReferenceException:
                        continue
                if "완료" in span_texts:
                    print("----- 6.완료라벨 표시중 -> 완료라벨 제거")
                    self.driver.execute_script(f"change('is_finished','{update_code}','0');")
                    try:
                        alert = WebDriverWait(self.driver, 0.2).until(EC.alert_is_present())
                        alert.accept()
                    except Exception as e:
                        print("alert오류", str(e))
                        pass  # alert 창이 없는 경우, 그냥 넘어갑니다. 
                else:
                    print("----- 6.완료라벨 없음")
                    pass

                self.update_ok += 1; self.complete_count += 1
            except Exception as 오류:
                self.error_count += 1
                print(f"   [❌ 처리 실패 - 오방코드:{update_code}] 예상치 못한 예외로 이 매물을 건너뜁니다: {오류}")
                # [2026-09-29 추가 — 실사용 중 "stale element reference" 실패 원인을 정확히
                # 몇 번째 줄인지 특정 못해 정황 추정에 그쳤다] 메시지(str(오류))만으로는 어느 줄에서
                # 났는지 알 수 없다 — 다음에 재현되면 바로 정확한 줄을 알 수 있게 traceback을 남긴다.
                print(f"   [🔎 디버그 - {update_code}] 상세 traceback:\n{traceback.format_exc()}")
                if self.progress_callback:
                    self.progress_callback(idx, total_items, f"⚠️ 오방코드 {update_code} 처리 실패 — 건너뜀 (실패:{self.error_count}개)")
                # [연쇄 실패 방지] 예외가 어느 화면에서 났는지 알 수 없으므로, 다음 매물을 시도하기
                # 전에 항상 검색목록 화면으로 강제 복귀시킨다.
                self._검색화면으로_복귀()

    def process_closures(self):
        # process_updates()에서 매물을 순회하며 여러 페이지를 오간 뒤라 사이드바 서브메뉴가
        # 접혀있을 수 있어 일반 click()이 "element not interactable"로 실패한다(2026-08-30
        # 나스에서 실제로 재현). 이 파일 다른 곳들처럼 자바스크립트 강제클릭으로 우회한다.
        메뉴버튼 = self.driver.find_element(By.CSS_SELECTOR, '#menu-product-1 > a')
        self.driver.execute_script("arguments[0].click();", 메뉴버튼)
        # 자바스크립트 강제클릭은 일반 click()과 달리 페이지 전환을 기다려주지 않아서,
        # 곧바로 다음 스크립트를 실행하면 #search_form이 아직 없는 상태일 수 있다
        # (2026-08-30 나스에서 실제로 재현: dispatchEvent on null). 페이지 전환이 끝나서
        # #search_form이 실제로 나타날 때까지 명시적으로 기다린 뒤 진행한다.
        WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.ID, "search_form")))
        self.driver.execute_script("""
            const hidden = document.querySelector('#only_public');
            if (hidden) hidden.value = 'public';
            document.querySelector('#search_form').dispatchEvent(new Event('submit', {bubbles:true}));
        """)
        Select(WebDriverWait(self.driver, 5).until(EC.element_to_be_clickable((By.NAME, "per_page")))).select_by_value("100")
        결과 = self.모든페이지_비공개처리()
        self.end_ok += len(결과.get("성공", []))
        # [처리결과 가시화] 선택목록_비공개처리()가 이미 "이미비공개"/"실패" 목록을 만들어 돌려주고
        # 있었는데, 여기서는 "성공"만 집계하고 나머지 둘은 그냥 버리고 있었다 — 비공개 처리 대상
        # 중 몇 건이 실패했는지 알 방법이 없었다.
        self.skip_count += len(결과.get("이미비공개", []))
        self.error_count += len(결과.get("실패", []))
        for 오방코드 in 결과.get("실패", []):
            self._조치필요_추가('거래완료삭제', 오방코드, '거래완료된 매물인데 오방에서 비공개가 반영되지 않았습니다',
                            '오방 관리화면에서 해당 매물을 직접 비공개로 바꿔 주세요')
        # [2026-10-08 분류 변경 — 사용자 결정] 이 검색 화면은 공개 매물만 보여주므로, 거래완료 대상이 목록에 없다는
        # 것은 이미 비공개이거나 오방에 아예 없다는 뜻이다. 둘 다 "고객에게 노출되지 않음"이라는 목적이 이미
        # 달성된 상태라 미등록이 아니라 건너뜀으로 센다(업데이트 쪽도 오방 코드를 못 찾으면 건너뜀으로 센다).
        # 둘을 구분하려고 필터 없이 다시 검색하는 안은 검토 후 버렸다 — DB 번호가 틀려 실제 매물이 다른 번호로
        # 공개 중인 경우를 잡아 주지도 못하고(재검색해도 "그 번호가 없음"만 알 수 있다) 비용만 늘기 때문.
        # 그래서 not_found_count는 오방에서 더 이상 올리지 않는다(요약 형식 유지를 위해 변수는 남김).
        목적달성_목록 = 결과.get("미등록", [])
        self.skip_count += len(목적달성_목록)
        if 목적달성_목록:
            print(f"   [⏭️ 거래완료 대상 건너뜀] 오방코드 {목적달성_목록} — 검색화면(공개 매물만 표시)에 없음. 이미 비공개이거나 오방에 없어 거래완료 목적은 달성된 상태입니다.")
        # [2026-11-08] 비공개 처리 경로가 DB 공개 표시(obang_open_yn)를 안 바꿔서, 사이트는 비공개인데 프로중개인 목록에는
        # 활성 아이콘이 남았다(833272). 공개 목록에서 방금 비공개로 바꾼 것, 이미 비공개였던 것, 공개 목록에 없는 것은 모두
        # "지금 공개가 아님"이라 N으로 맞춘다 — 목록에 없는 것까지 맞추는 이유는 예전 처리에서 어긋난 채 남은 표시를 이 기간
        # 안에서 스스로 고치게 하기 위함. 실패한 건은 공개가 유지됐을 수 있어 건드리지 않는다.
        새홈번호_연결 = self.data.get('거래완료_새홈번호') or {}
        for 오방코드 in list(결과.get("성공", [])) + list(결과.get("이미비공개", [])) + list(목적달성_목록):
            새홈번호 = 새홈번호_연결.get(str(오방코드))
            if 새홈번호: self.데이터베이스_공개상태_동기화(새홈번호, 공개여부=False)

    def 공개표시_점검_및_보정(self):
        """
        [2026-12-31 신규] 프로중개인의 오방 공개 표시(pr_object.obang_open_yn)를 오방 관리화면의 실제 공개 상태에 맞춘다.
        왜 필요한가: 이 표시는 process_updates()가 그 매물을 직접 열어 볼 때만 맞춰져서, 갱신 대상(의뢰확인일이 최근이거나 관심 매물)에서
        빠진 매물은 오방에서 비공개가 돼도 프로중개인에는 계속 "공개"로 남는다(2026-12-31 실측: 오방 비공개인데 표시는 Y인 매물이 직접 쓴 제목
        기준으로만 22건, 반대로 오방은 공개인데 표시가 N인 매물 29건 — 오방 화면과 DB 대조로 확인, 비공개로 바뀐 주체는 확인하지 못함).
        기준: process_closures()가 이미 훑은 "공개 매물만" 목록의 번호 전체(self.공개목록_오방코드_집합). 목록을 따로 또 넘기지 않아 오방 접속이
        늘지 않는다. 그 목록에 없는 번호는 "공개가 아님"이고(비공개이거나 오방에 없음), 이를 DB의 오방번호와 맞대어 표시를 고친다.
        고치는 것은 표시(obang_open_yn)뿐이다 — 오방 사이트를 다시 공개/비공개로 바꾸지 않고, 오방번호도 지우지 않는다. 의뢰확인이 안 된 매물을
        자동으로 공개하면 거래가 끝난 매물이 노출될 수 있어서, "중개요청인데 오방에서 공개가 아닌 매물"은 목록만 남겨 사람이 보게 한다.
        안전장치: 공개 목록을 끝까지 읽지 못했거나(수집완료 아님), 읽은 번호 수가 화면의 "검색 매물 수"와 다르거나, 공개 건수가 DB의 "공개(Y)"
        표시 건수의 절반에도 못 미치면 오방 화면이 평소와 다른 상태라고 보고 DB를 건드리지 않는다(통째로 N으로 덮어쓰는 사고 방지).
        검토했다가 버린 방법: 방치 후보마다 오방에서 다시 검색해 "비공개+직접 쓴 제목/기본제목/오방에 없음"으로 나누는 안 — 공개 필터를 풀고 다시
        검색하는 화면 조작이 새벽 실행에서 검증되지 않아(건당 수 초씩 수백 건) 이번에는 뺐다. 이 구분은 첫 실행 결과로 목록을 확인한 뒤 따로 붙인다.
        """
        결과 = self.공개표시_점검결과 = {'요약': '', '상세': '', '반영': False}

        def 건너뜀(사유):
            결과['요약'] = f"건너뜀 — {사유}"
            결과['상세'] = 결과['요약']
            self._경고_또는_로그(f"[오방 공개표시 점검] {결과['요약']} (DB는 바꾸지 않았습니다)")

        if not self.공개목록_수집완료:
            return 건너뜀("오방 공개 매물 목록을 끝까지 읽지 못했습니다")
        if self.공개목록_표시건수 is None:
            return 건너뜀("화면의 '검색 매물 수'를 읽지 못해 목록이 빠짐없이 읽혔는지 확인할 수 없습니다")
        if len(self.공개목록_오방코드_집합) != self.공개목록_표시건수:
            return 건너뜀(f"읽은 번호 {len(self.공개목록_오방코드_집합)}건이 화면의 검색 매물 수 {self.공개목록_표시건수}건과 다릅니다(읽는 중 목록이 바뀌었거나 누락)")

        # 방금 이 실행이 비공개로 바꾼 매물은 읽을 당시엔 공개였지만 지금은 아니다.
        실제_공개 = self.공개목록_오방코드_집합 - self.이번실행_비공개전환_오방코드

        conn = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
        try:
            cur = conn.cursor()
            cur.execute("SELECT object_code_new, object_code_obang, object_status, obang_open_yn FROM pr_object "
                        "WHERE object_del='N' AND object_code_obang<>''")
            행들 = [(str(a), str(b).strip(), str(c), str(d)) for a, b, c, d in cur.fetchall()]

            DB_공개표시_건수 = sum(1 for _, _, _, 표시 in 행들 if 표시 == 'Y')
            if len(실제_공개) < DB_공개표시_건수 * 0.5:
                return 건너뜀(f"오방 공개 {len(실제_공개)}건이 프로중개인 공개 표시 {DB_공개표시_건수}건의 절반에도 못 미칩니다(오방 화면 이상 의심)")

            공개로_표시_고칠것 = [(n, o, s) for n, o, s, 표시 in 행들 if 표시 != 'Y' and o in 실제_공개]
            비공개로_표시_고칠것 = [(n, o, s) for n, o, s, 표시 in 행들 if 표시 == 'Y' and o not in 실제_공개]
            방치후보 = [(n, o) for n, o, s, 표시 in 행들 if s == '중개요청' and o not in 실제_공개]

            if self.공개표시_실제반영 and (공개로_표시_고칠것 or 비공개로_표시_고칠것):
                cur.executemany("UPDATE pr_object SET obang_open_yn='Y' WHERE object_code_new=%s AND object_del='N'", [(n,) for n, _, _ in 공개로_표시_고칠것])
                cur.executemany("UPDATE pr_object SET obang_open_yn='N' WHERE object_code_new=%s AND object_del='N'", [(n,) for n, _, _ in 비공개로_표시_고칠것])
                conn.commit()
                결과['반영'] = True
        finally:
            conn.close()

        머리말 = "실제 반영" if 결과['반영'] else "시험(DB 변경 없음)"
        결과['요약'] = (f"{머리말} — 오방 공개 {len(실제_공개)}건 · 표시 보정 대상: 공개로 {len(공개로_표시_고칠것)}건, 비공개로 {len(비공개로_표시_고칠것)}건 · "
                      f"중개요청인데 오방 공개 아님 {len(방치후보)}건")
        최대표시 = 300
        목록문구 = lambda 이름, 항목들, 형식: f"\n{이름}({len(항목들)}건): " + (", ".join(형식(x) for x in 항목들[:최대표시]) + (f" …외 {len(항목들) - 최대표시}건" if len(항목들) > 최대표시 else "")) if 항목들 else ""
        결과['상세'] = (결과['요약']
                      + 목록문구("공개로 고칠 표시[새홈번호/오방번호/상태]", 공개로_표시_고칠것, lambda x: f"{x[0]}/{x[1]}/{x[2]}")
                      + 목록문구("비공개로 고칠 표시[새홈번호/오방번호/상태]", 비공개로_표시_고칠것, lambda x: f"{x[0]}/{x[1]}/{x[2]}")
                      + 목록문구("중개요청인데 오방 공개 아님[새홈번호/오방번호] — 비공개이거나 오방에 없음, 오방 화면에서 확인 필요", 방치후보, lambda x: f"{x[0]}/{x[1]}"))
        self._경고_또는_로그(f"[오방 공개표시 점검] {결과['요약']}")

    def _오방_검색(self, 오방코드, timeout=5):
        """ 매물번호로 검색해 그 번호의 행이 목록 첫 줄에 나타나면 True, 끝까지 안 나타나면(없음) False. """
        창 = self.driver.find_element(By.CSS_SELECTOR, "#search_id")
        창.clear()
        창.send_keys(오방코드)
        time.sleep(0.2)
        창.send_keys(Keys.ENTER)
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda d: (els := d.find_elements(By.CSS_SELECTOR, "#search-items tr strong")) and els[0].text.strip() == 오방코드
            )
            return True
        except TimeoutException:
            return False

    def 사이트에서_삭제(self, 오방코드):
        """
        오방 매물 하나를 사이트에서 삭제하는 동작만 한다(삭제 허용 판정은 호출부가 먼저 한다 — util/property_utils.py 머리말).
        화면의 [관리 → 삭제]가 부르는 delete_product()를 그대로 부른다. 그 함수는 확인창(confirm) 뒤 삭제 주소로 이동하는데,
        자동화에서는 사람이 확인창을 누를 수 없어 true를 돌려주도록 바꿔 둔다.
        ⚠ 같은 화면에 있는 real_delete_all()(영구 전체 삭제)은 어떤 경우에도 부르지 않는다.
        :return: 사이트가 띄운 알림창 문구들(없으면 빈 문자열)
        """
        오래된_검색창 = self.driver.find_element(By.ID, "search_id")
        self.driver.execute_script("window.confirm = function(){ return true; }; delete_product(arguments[0]);", 오방코드)
        알림문구들 = []
        종료시각 = time.time() + 12
        while time.time() < 종료시각:
            try:
                if EC.staleness_of(오래된_검색창)(self.driver):
                    break   # 삭제 주소로 이동해 이전 화면이 사라짐
            except UnexpectedAlertPresentException:
                알림 = self.driver.switch_to.alert
                알림문구들.append(알림.text)
                알림.accept()
            time.sleep(0.3)
        try:
            WebDriverWait(self.driver, 2).until(EC.alert_is_present())
            알림 = self.driver.switch_to.alert
            알림문구들.append(알림.text)
            알림.accept()
        except TimeoutException:
            pass
        try:
            WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.ID, "search_id")))
        except TimeoutException:
            self._검색화면으로_복귀()
        return ' / '.join(알림문구들)

    def process_deletions(self):
        """
        [2026-11-03 사용자 결정] 프로중개인에서 삭제된 매물을 오방에서도 삭제한다(복구는 고려하지 않음 — 원본은 프로중개인에 있다).
        대상은 auto.py::obang_data가 모은 '삭제매물'(의뢰·매물이 모두 삭제되고 삭제 시각이 설정 기간 안인 것) 중 오방코드가 있는 것.
        삭제는 되돌릴 수 없어서 매물마다 삭제 허용 조건 4가지(util/property_utils.py 머리말)를 통과한 것만 지운다:
        오방은 행에 [새홈번호]가 함께 표시되므로 주소 일치에 더해 그 번호가 DB 새홈번호와 같은지도 본다.
        삭제 뒤에는 다시 검색해 사라졌는지 확인한다. 삭제 권한이 없어 거부되면(알림문구에 '권한') 실패가 아니라 건너뜀으로
        세고 사유를 로그에 남긴다(자동화 공용 계정의 삭제 권한은 아직 확인 못 함 — 사이트 안내: 관리자와 등록 직원만 삭제 가능).
        """
        삭제목록 = [x for x in (self.data.get('삭제매물') or []) if str(x.get('오방코드') or '').strip()]
        if not 삭제목록:
            return
        print(f"\n=== 오방 삭제 매물 정리 시작 ({len(삭제목록)}건) ===")
        self._검색화면으로_복귀()
        # 검색 화면이 '공개 매물만' 필터 상태일 수 있다(process_closures가 건다) — 삭제 대상은 비공개 매물도 찾아야 해서 비운다.
        self.driver.execute_script("var h=document.querySelector('#only_public'); if(h) h.value='';")
        for 순번, 항목 in enumerate(삭제목록, 1):
            오방코드, 새홈번호 = str(항목['오방코드']).strip(), str(항목['object_code_new'])
            if self.progress_callback:
                self.progress_callback(순번, len(삭제목록), f"🗑️ 오방 삭제 매물 정리 중... ({순번}/{len(삭제목록)}번째)")
            try:
                if not self._오방_검색(오방코드):
                    print(f"   [⏭️ 삭제 건너뜀 - 오방 {오방코드}] 오방에 이미 없음 — 삭제 목적은 달성된 상태입니다")
                    self.skip_count += 1
                    continue
                칸 = self.driver.find_element(By.CSS_SELECTOR, f"#tr_{오방코드} td:nth-of-type(9)")
                사이트주소 = ''
                주소칸 = 칸.find_elements(By.CSS_SELECTOR, ".help-block")
                if 주소칸:
                    사이트주소 = 주소칸[0].text.strip()
                표시새홈 = re.search(r'\[새홈(\d+)\]', 칸.text)
                if 표시새홈 and 표시새홈.group(1) != 새홈번호:
                    사유 = f"오방 행의 새홈번호({표시새홈.group(1)})가 DB 새홈번호({새홈번호})와 다름"
                    허용 = False
                else:
                    # DB 연결 수단은 auto.py::obang_data가 기존 연결에서 만들어 넘긴다(새 코드에 접속정보를 적지 않기 위함).
                    허용, 사유 = 삭제_허용_판정(self.data.get('DB연결'), '오방', 오방코드, 새홈번호, 항목.get('주소'), 사이트주소)
                if not 허용:
                    print(f"   [⏸️ 삭제 보류 - 오방 {오방코드}] {사유}")
                    삭제_기록_남기기('오방', 오방코드, 새홈번호, 사이트주소, '', '삭제보류', 사유)
                    self.skip_count += 1
                    continue
                삭제_기록_남기기('오방', 오방코드, 새홈번호, 사이트주소, '', '삭제전')
                알림문구 = self.사이트에서_삭제(오방코드)
                if not self._오방_검색(오방코드, timeout=4):
                    self.delete_ok += 1
                    print(f"   [✅ 삭제 완료 - 오방 {오방코드}] {사이트주소}")
                    삭제_기록_남기기('오방', 오방코드, 새홈번호, 사이트주소, '', '삭제완료', 알림문구)
                elif '권한' in 알림문구:
                    print(f"   [⏸️ 삭제 보류 - 오방 {오방코드}] 삭제 권한이 없어 거부됨: {알림문구}")
                    삭제_기록_남기기('오방', 오방코드, 새홈번호, 사이트주소, '', '삭제보류', f"권한 없음: {알림문구}")
                    self.skip_count += 1
                else:
                    self.error_count += 1
                    print(f"   [❌ 삭제 미반영 - 오방 {오방코드}] 삭제 뒤에도 검색됩니다(알림: {알림문구 or '없음'})")
                    삭제_기록_남기기('오방', 오방코드, 새홈번호, 사이트주소, '', '삭제실패', 알림문구 or '삭제 뒤에도 검색됨')
                    self._조치필요_추가('거래완료삭제', 오방코드, '프로중개인에서 삭제된 매물인데 오방에서 삭제되지 않았습니다',
                                    '오방 관리화면에서 해당 매물을 직접 삭제해 주세요')
            except Exception as 오류:
                self.error_count += 1
                print(f"   [❌ 삭제 처리 실패 - 오방 {오방코드}] {type(오류).__name__}: {str(오류)[:200]}")
                self._조치필요_추가('거래완료삭제', 오방코드, '프로중개인에서 삭제된 매물인데 오방에서 삭제 중 오류가 났습니다',
                                '오방 관리화면에서 해당 매물을 직접 삭제해 주세요')
                self._검색화면으로_복귀()

    def login_and_navigate(self):
        self.driver.implicitly_wait(10)
        # URL 열기
        # 나스 도커(리눅스 Xvfb)에는 창을 관리해주는 윈도우 매니저가 없어서 maximize_window()가
        # 내부적으로 쓰는 CDP 호출(Runtime.evaluate)이 깨진다(2026-08-30 실제로 재현).
        # auto.py 쪽에서 이미 --window-size로 크기를 지정해두므로 리눅스에서는 건너뛴다.
        if platform.system() == 'Windows':
            self.driver.maximize_window()
        # [2026-09-27] 브라우저를 열기 전에 먼저 계정정보를 받아온다 — API 호출 자체가 실패하면
        # (네트워크 문제, 서비스 토큰 불일치 등) 크롬을 띄우고 폼까지 조작한 뒤에야 실패를 알게 되는
        # 것보다, 여기서 바로 예외로 알리는 편이 원인 파악이 빠르다.
        오방_아이디, 오방_비밀번호 = _오방_공용계정_조회()
        self.driver.get(self._오방_로그인주소)
        self._로그인폼_입력_및_제출(오방_아이디, 오방_비밀번호)
        if self._사이드바_매물메뉴_열기():
            return
        # [2026-12-10 신규] 저장된 로그인이 풀린 날 로그인 화면이 남은 채 멈추는 문제(9/27·9/29·12/10 새벽 실행 실패, 사람이 다시 실행하면 정상) —
        # 로그인 화면이 아직 떠 있다면 사람이 "다시 실행"하는 것과 같은 효과를 이 실행 안에서 한 번 더 시도한다. 원인(입력 거부인지, 입력 자체가
        # 안 된 것인지)은 아직 확정하지 못했으므로, 재시도로도 실패하면 그때 화면의 문구를 오류 메시지에 담아 로그(traceback)로 원인을 확인할 수 있게 한다.
        if self._로그인폼이_남아있는가():
            print("🔁 로그인 화면이 남아 있어 로그인을 한 번 더 시도합니다.")
            time.sleep(3)
            self.driver.get(self._오방_로그인주소)
            self._로그인폼_입력_및_제출(오방_아이디, 오방_비밀번호)
            if self._사이드바_매물메뉴_열기():
                print("✅ 로그인 재시도로 진행됐습니다.")
                return
        raise TimeoutException(f"오방 로그인 뒤 사이드바 '매물' 메뉴가 나타나지 않음 — 현재 화면: {self._현재화면_요약()}")

    _오방_로그인주소 = 'https://osanbang.com/adminlogin/index'

    def _로그인폼이_남아있는가(self):
        # implicitly_wait(10)이 걸려 있어 "없음"을 확인하는 데 10초가 걸리므로 잠깐 0으로 낮춰 즉시 판정한다.
        self.driver.implicitly_wait(0)
        try:
            return len(self.driver.find_elements(By.XPATH, '//*[@id="login_form"]')) > 0
        finally:
            self.driver.implicitly_wait(10)

    def _현재화면_요약(self):
        """실패 원인을 로그에서 바로 읽기 위해 주소와 화면 글자(앞 300자)를 한 줄로 만든다. 계정·비밀번호 값은 읽지 않는다(글자만 읽음)."""
        try:
            글자 = re.sub(r'\s+', ' ', self.driver.find_element(By.TAG_NAME, 'body').text or '').strip()[:300]
            return f"주소={self.driver.current_url} / 화면글자={글자!r}"
        except Exception as 오류:
            return f"화면 요약 실패({type(오류).__name__})"

    def _로그인폼_입력_및_제출(self, 오방_아이디, 오방_비밀번호):
        try:
            아이디입력창 = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@id="login_form"]/div[1]/div/input'))
            )
            # 크롬 자동완성으로 필드에 값이 이미 채워져 있을 수 있어(2026-08-30 나스에서 실제로
            # 확인됨: 아이디가 중복 이어붙여져 로그인이 거부됨) 지우고 입력해야 하는데, 이 폼은
            # 자바스크립트로 값을 관리해서 .clear()가 안 먹는다(이 역시 실제로 확인됨). 이 파일
            # 다른 곳(조회수입력란)에서 이미 쓰고 있는 전체선택 방식이 이런 필드에 안전하다.
            # [2026-09-02] 이 Ctrl+A 방식만으로는 근본 해결이 안 됐다 — 크롬 자동완성이 언제
            # 끼어드는지가 실행마다 달라 Ctrl+A 이전/이후 어느 쪽으로도 경쟁(race condition)할
            # 수 있었다(진단 로그로 실제 확인함). 진짜 원인은 이 자동화가 쓰는 크롬 프로필에
            # 오방 로그인 정보가 저장돼 있던 것이라, auto.py의 드라이버 생성 옵션에서 비밀번호
            # 저장/자동완성 자체를 껐다(auto.py의 run_platform_workers, prefs 설정 참고). 이
            # Ctrl+A 방식은 그래도 안전장치로 남겨둔다.
            # [2026-09-27] 위 조치(auto.py의 credentials_enable_service/password_manager_enabled
            # 비활성화)에도 불구하고 나스에서 이메일 필드에 값이 중복 이어붙는 현상이 재발했다
            # (실패 시 자동 저장된 스크린샷으로 실제 확인). prefs만으로 막힌다는 보장이 없으므로,
            # 입력 직후 실제 DOM 값을 검증해 다르면 한 번 더 지우고 재입력하는 안전장치를 추가한다.
            def 로그인필드_자동완성검증_입력(입력창, 목표값, 필드이름):
                입력창.send_keys(Keys.CONTROL + "a")
                입력창.send_keys(목표값)
                if 입력창.get_attribute('value') != 목표값:
                    print(f"   [⚠️ 자동완성 간섭 감지 - {필드이름}] 입력값이 예상과 달라 재입력합니다: {입력창.get_attribute('value')!r}")
                    입력창.send_keys(Keys.CONTROL + "a")
                    입력창.send_keys(Keys.BACKSPACE)
                    입력창.send_keys(목표값)

            # [범위 한정] 실제로 재현된 건 이메일 필드뿐이라(스크린샷으로 확인된 증거 범위),
            # 비밀번호 필드는 기존 방식 그대로 두고 이메일 필드에만 검증을 적용한다.
            로그인필드_자동완성검증_입력(아이디입력창, 오방_아이디, "아이디")
            비밀번호입력창 = self.driver.find_element(By.XPATH, '//*[@id="login_form"]/div[2]/div/input')
            비밀번호입력창.send_keys(Keys.CONTROL + "a")
            비밀번호입력창.send_keys(오방_비밀번호)
            self.driver.find_element(By.XPATH, '//*[@id="login_form"]/div[3]/button').click()
        except TimeoutException:
            print("🔑 로그인창이 없습니다.")
            # self.driver.find_element(By.CSS_SELECTOR, '사이드바매물버튼좌표').click() #사이드바 매물 클릭

    def _사이드바_매물메뉴_열기(self):
        """사이드바 매물 메뉴를 열어 매물관리로 들어간다. 메뉴가 안 나타나면 실패 화면을 저장하고 False(호출한 쪽이 재시도·실패 처리를 정한다)."""
        사이드바매물버튼좌표 = 'body > div.page-container > div.page-sidebar-wrapper > div > ul > li:nth-child(3) > a > span.title'
        try:
            # [2026-09-02] 나스(도커) 환경이 로그인 직후 사이트 렌더링에 5초보다 오래 걸리는
            # 경우가 실제로 있었다(사람이 직접 로그인하면 문제없이 빠르게 뜨는 것과 대조적으로
            # 확인됨) — 여유를 두어 20초로 늘림. 그래도 실패하면(로그인 자체가 막혔거나 사이트
            # 구조가 바뀐 경우) 그 순간 화면을 스크린샷으로 남겨 다음에 원인을 바로 알 수 있게 한다.
            사이드바매물버튼 = WebDriverWait(self.driver, 20).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, 사이드바매물버튼좌표))
            )
        except TimeoutException:
            screenshot_dir = os.path.join('logs', 'screenshots')
            os.makedirs(screenshot_dir, exist_ok=True)
            screenshot_path = os.path.join(
                screenshot_dir,
                f"obang_login_timeout_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            )
            self.driver.save_screenshot(screenshot_path)
            print(f"🔍 사이드바 매물버튼을 못 찾음 — 실패 화면을 저장했습니다: {screenshot_path}")
            return False
        사이드바매물버튼.click() #사이드바 매물 클릭
        self.driver.find_element(By.CSS_SELECTOR, '#menu-product-1 > a').click() #매물->매물관리 클릭
        return True

    def run(self):
        self.login_and_navigate()
        if self.mode in ['all', 'update_only']: self.process_updates()
        if self.mode in ['all', 'close_only']:
            self.process_deletions()   # 삭제 매물은 비공개 필터를 거는 process_closures 앞에서 처리한다
            self.process_closures()
            # 무인 실행에서만 돈다 — 점검 결과를 알리는 방법이 로그뿐이고(수동 모드의 알림창은 사람 클릭을 기다린다), 점검이 실패해도
            # 위 업데이트·거래완료 결과를 잃지 않도록 따로 감싼다.
            if self.unattended:
                try:
                    self.공개표시_점검_및_보정()
                except Exception as e:
                    self.공개표시_점검결과 = {'요약': f"실패 — {e}", '상세': f"실패 — {traceback.format_exc()}", '반영': False}
                    self._경고_또는_로그(f"[오방 공개표시 점검] 실패 — {e} (다른 처리 결과에는 영향 없음)")

        # [처리결과 무결성 검증] 이번에 실제로 순회한 매물 수와, 성공/비공개/건너뜀/실패/미등록으로
        # 집계된 합계는 항상 정확히 같아야 한다(사용자 지침: "각 사이트마다 카운트된 것들의 합은
        # 항상 조회한 매물들의 숫자와 일치해야 한다") — 하나라도 어긋나면 어딘가에서 다시 "조용히
        # 사라지는 매물"이 생겼다는 뜻이므로, 조용히 넘어가지 않고 크게 경고한다.
        # restart_ok는 update_ok로 이미 집계된 항목의 부가 지표(공개전환 성공 여부)일 뿐,
        # 그 자체로 별도 매물을 가리키지 않으므로 합계 검증에서는 제외한다.
        총대상 = 0
        if self.mode in ['all', 'update_only']: 총대상 += len(self.data.get('업데이트매물', []))
        if self.mode in ['all', 'close_only']:
            총대상 += len(self.data.get('거래완료매물', []))
            총대상 += len([x for x in (self.data.get('삭제매물') or []) if str(x.get('오방코드') or '').strip()])
        집계합계 = self.update_ok + self.end_ok + self.delete_ok + self.skip_count + self.error_count + self.not_found_count
        if 집계합계 != 총대상:
            print(f"   [🚨 집계 불일치 경고] 오방 총 대상 {총대상}건 vs 집계 합계 {집계합계}건 — 어딘가에서 매물이 결과 집계 없이 누락되고 있을 수 있습니다. 코드 점검이 필요합니다.")

        return (self.complete_count, self.restart_ok, self.update_ok, self.end_ok, self.skip_count, self.error_count,
                self.not_found_count, self.delete_ok)