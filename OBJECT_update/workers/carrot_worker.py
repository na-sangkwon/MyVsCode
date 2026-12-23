# D:\241103_nsk98\Documents\repos_python\OBJECT_update\workers\carrot_worker.py

import os
import time
import datetime
import json   # 끌올관측 기록을 한 줄 JSON으로 남길 때 사용
import sys
import pyautogui
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

# 🚀 상위 폴더의 패키지를 인식할 수 있도록 시스템 경로(sys.path)에 추가하는 마법의 코드
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from util.property_utils import (
    확인창클릭,
    최상단알림창,

    당근매물번호_검색창_입력,
    당근_열린_팝업_모두_닫기,
    당근_검색결과_첫행_매물번호_확인,
    검색결과_목록개수_확인,
    리액트_입력창_값_강제주입, 
    당근_매물상태_확인, 
    당근_날짜및_끌어올리기_가능여부_확인,
    텍스트창_값검속_및_신규업데이트판정,
    체크박스_상태검속_및_신규업데이트판정,
    라디오버튼_선택검속_및_신규업데이트판정,
    드롭다운_선택검속_및_신규업데이트판정,
    로그저장,
    텍스트기준_버튼_클릭,
    삭제_허용_판정,
    삭제_기록_남기기,
    최상단_예아니오_창,
    당근_끌어올리기_마스터_통합엔진,
    당근_사진필수팝업_감지시_게시글수정_탈출,
    데이터베이스_다중_가격스펙_전수조회,
)

# [2026-09-13 추정치 — 확인 필요, 사용자 요청] 당근이 끌어올려진 매물을 실제로 며칠 만에 자동
# 숨김 처리하는지 정확한 정책을 모른다. 이 값은 네이버 등 다른 사이트가 관행적으로 쓰는 30일
# 주기를 우선 차용한 추정치일 뿐이다 — 아래 데이터베이스_광고시작종료일_최신화()가 '숨김' 상태를
# 구출할 때마다 남기는 관측 로그(pr_log, log_item='danggeun_hide_cycle')가 쌓이면 실측값으로
# 교정할 것. 이 값을 바꿀 땐 여기 한 곳만 고치면 되도록 상수로 뺐다(두 성공 분기가 함께 참조).
당근_광고주기_일수 = 30

# [2026-10-22 신규 — 사용자 승낙, 관측 최종 분석 근거] 이미 판매중인 매물을 끌어올리기만 성공(BUMP_SUCCESS)했을 때 ad_end를
# "최소 이 날짜까지는 노출 중"으로 올리는 일수. 예전엔 끌올이 노출 기간을 새로 시작시키지 않는다는 판단으로 ad_end를 아예 안
# 건드려(2026-09-13), 끌올한 광고가 실제로는 노출 중인데 프로중개인에는 "종료"로 남았다(2026-10-22 당근 일괄연장 10건).
# 근거(본섭 관측 10-03~10-22, 읽기 전용 분석): 끌올 성공 60건 중 58건이 관측 끝(최대 18.6일)까지 판매중 유지, 끌올 직후 다음 끌올까지
# 남은 기간 팝업은 13일(19건)·6일(7건)·4일(2건). 30일 유지는 아직 관측되지 않아 확인된 범위인 14일로 둔다(하한선 — 더 늦은
# ad_end가 있으면 줄이지 않는다, 당근_최소보장_광고종료일_상향 참고). 관측이 더 쌓이면 이 값만 고치면 된다.
당근_끌올후_최소노출보장_일수 = 14

# [2026-10-22 신규 — 사용자 승낙, 관측 검증 근거] 이 기간 안에 숨기기 해제에 성공한 매물이 또 '숨김'이면 다시 해제하지 않는다.
# 검증(본섭 관측 10-03~10-22): 사진 있는 매물의 해제 79건 중 다시 숨김 21건은 매물별로 고정돼 있었다 — 3699244·3692932는 3번,
# 3693897·3652937은 2번 해제할 때마다 0.2~3.4시간 뒤 다시 숨김. 유지된 매물이 다른 때 다시 숨김이 된 사례는 0건이고, 우리 DB 특징
# (상업용·층호수·중개요청·계정 안 중복 없음)으로는 두 그룹이 구분되지 않아 당근 쪽 매물별 판단으로 보인다(사유 미확인).
# 해제 1초 뒤 다시 읽는 확인(노출복구_결과_확인)으로는 몇 시간 뒤의 재숨김을 못 잡으므로, 다음 처리 때 "최근 해제했는데 또 숨김"으로
# 판정한다. 30일로 잡지 않은 이유: 해제 뒤 오래 노출되다가 당근의 30일 무활동 규칙으로 다시 숨겨진 정상 경우는 계속 자동 해제해야 한다.
당근_재숨김_판정_일수 = 7


def 당근_노출복구_결과_판정(복구후_상태, 사진팝업_감지):
    """
    [2026-10-22 신규 — 사용자 승낙] 숨김/거래완료 매물을 되살리는 조작(숨기기 해제·판매중으로 변경) 뒤 목록에서 다시 읽은 상태로
    성공 여부와 사람이 읽을 사유를 정한다 → (성공: bool, 사유: str). 예전엔 버튼을 누르기만 하면 성공으로 기록하고 광고기간을 30일로
    잡았는데, 관측 결과(10-01~10-22) 숨기기 해제 39건 중 24건이 바로 다음 관측에서 숨김이었고, 특히 사진 없는 매물은 12건 중 0건이
    유지됐다 — 당근은 사진 없는 매물을 해제하면 "사진을 추가해 주세요" 창을 띄우고 노출하지 않는다.
    화면 조작과 분리한 순수 판정 함수라 단위 시험이 가능하다.
    """
    복구후_상태 = (복구후_상태 or '').strip()
    if 복구후_상태 == '판매중':
        return True, ''
    if 사진팝업_감지:
        return False, '사진이 없어 당근이 노출을 막았습니다(사진을 추가해 주세요 창) — 당근 매물에 사진을 올린 뒤 다시 연장해주세요'
    if 복구후_상태 == '':
        return False, '다시 노출 조작 후 상태를 다시 읽지 못했습니다 — 당근 화면에서 직접 확인해주세요'
    return False, f"다시 노출 조작을 했지만 당근에서 여전히 '{복구후_상태}' 상태입니다 — 이 방법으로는 다시 노출되지 않는 매물일 수 있습니다(재등록 필요 여부 확인)"


class CarrotAutomationWorker:
    """ 당근부동산 비즈니스 센터 제어 및 매물 끌올/수정/완료 처리를 전담하는 클래스 """

    def __init__(self, 브라우저_객체, 수집된_데이터, 작업_모드, progress_callback=None, unattended=False):
        self.브라우저 = 브라우저_객체
        self.데이터 = 수집된_데이터
        self.모드 = 작업_모드

        # 🔥 외부 호출 이름(progress_callback)은 맞추고, 내부 변수는 직관적인 한글명을 유지합니다!
        self.진행상황_알림함수 = progress_callback
        # 나스 무인 실행처럼 사람이 화면 앞에 없는 경우 True — 로그인 세션 만료 시 QR/문자인증을
        # 대신 해줄 사람이 없으므로, 무한정 기다리는 대신 즉시 중단하고 원인을 로그에 남긴다.
        self.unattended = unattended
        
        # 내부 성과 지표 한글 변수 초기화
        self.최종완료_개수 = 0
        self.끌어올리기_성공_개수 = 0
        self.수정업데이트_성공_개수 = 0
        self.비공개완료_성공_개수 = 0
        # [2026-11-03 신규] 프로중개인에서 삭제된 매물을 당근에서도 삭제한 건수 — 삭제_프로세스_총괄() 참고.
        self.삭제완료_성공_개수 = 0
        self.건너뜀_개수 = 0
        self.숨김해제_성공_개수 = 0
        # [처리결과 가시화] 판정 로직 밖에서 예상 못한 예외(타임아웃/DOM 변경 등)가 나면, 그
        # 매물은 지금까지 성공/재등록/비공개/건너뜀 어디에도 집계되지 않고 조용히 사라졌다 —
        # 전체 건수와 (성공+재등록+비공개+건너뜀) 합계가 안 맞아도 원인을 알 수 없었다.
        # 이 카운트는 그런 "설명되지 않는 예외"만 별도로 세어 완료 메시지에 드러낸다.
        self.오류_개수 = 0
        # [2026-09-10 추가] 업데이트_프로세스_총괄()이 매물마다 채워준다 — 단계_알림()이 "지금 몇
        # 번째/총 몇 건인지"를 알려줄 때 쓴다. 첫 알림 전에 이 메서드가 불릴 일은 없다.
        self._진행_인덱스 = 0
        self._진행_총량 = 0
        # [2026-10-22 신규] 되살리기(숨기기 해제·판매중으로 변경)를 시도했지만 실제로 판매중이 되지 않은 매물 —
        # [{'당근번호','사유'}]. 호출부(local_helper/main.py::run_danggeun_extend_worker)가 연장 결과 문구에 매물별로 싣는다.
        self.노출복구_실패_목록 = []
        # [2026-11-05 신규 — 사용자 승낙, 3639847 연장 실패 사례] 위 오류_개수는 "몇 건 실패했는지"만 세고 이유는 로컬도우미 콘솔에만
        # 찍혀서, 연장 결과창에 "처리된 건이 없습니다 (건너뜀 0건)"만 떠 원인을 알 수 없었다. 처리 중 예외/False로 끝난 매물과 그 사유를
        # [{'당근번호','사유'}]로 모아 호출부(local_helper/main.py::run_danggeun_extend_worker)가 연장 결과 문구에 매물별로 싣는다.
        # (노출복구_실패_목록과 달리 "되살리기 시도 결과"가 아니라 "처리 자체가 실패한 이유"를 담는다 — 두 목록은 같은 매물을 중복으로 싣지 않는다)
        self.처리실패_목록 = []
        # [2026-12-04 신규 — 사용자 승낙 "로그 재설계 없이 한 번에", 당근 연장] 매물(당근번호)마다 이번 연장의 **최종 결과 한 건**: {'결과','사유'}.
        # 결과 낱말은 서버(core/lib/lib_external_ad.php::writeAdExtendResultEvent)와 같은 4가지 — 성공/건너뜀/실패/중단.
        # 위의 건너뜀_개수·처리실패_목록은 "몇 건"과 "실패 사유"만 있고 건너뜀 사유와 매물별 결과가 없어서, 관리이력에 연장 결과가 안 남던 원인이었다.
        # 로컬도우미(local_helper/main.py::run_danggeun_extend_worker)가 run()이 끝난 뒤 이 값을 읽어 서버 API로 이력을 남긴다(워커는 DB에 직접 쓰지 않음).
        self.연장결과_목록 = {}
        # [2026-11-08] 거래완료 비공개·삭제가 안 된 매물 — [{'당근번호','사유','조치'}]. run() 끝에서 조치필요_목록에 '거래완료삭제'로 담긴다
        # (있으면 auto.py가 처리 기준일을 올리지 않아 다음 실행에서 다시 잡고, 담당자에게 알린다).
        self._거래완료삭제_실패 = []
        # [2026-11-08] 사람이 직접 고쳐야 하는 매물 전체(사유·조치 문구 포함) — run() 끝에서 조립한다. auto.py가 담당자 알림으로 보낸다.
        self.조치필요_목록 = []
        self._직전_실패사유 = ''          # 수정방식_업데이트_실행()이 False로 끝날 때 남기는 사유 — 호출부(총괄)가 매물 단위로 읽고 비운다
        self._마지막_단계_메시지 = ''     # 예외가 났을 때 "어느 단계에서" 났는지 사유에 붙이려고 단계_알림()이 매번 기억해 둔다

    # [2026-09-10 신규 — 사용자 요청 "진행 단계도 알 수 있게"] progress_callback을 부르는 자리가
    # 여러 곳(업데이트_프로세스_총괄 한 번, 수정방식_업데이트_실행 안에서 여러 번)으로 늘어나면서,
    # 매번 "콜백이 있는지 확인 + 지금 인덱스/총량 채워넣기"를 반복해서 적지 않도록 뽑은 헬퍼.
    def 단계_알림(self, 당근매물번호, message):
        self._마지막_단계_메시지 = str(message)   # 콜백 유무와 상관없이 기억 — 실패 사유에 단계를 붙이기 위함
        if self.진행상황_알림함수:
            # 여러 매물을 한 번에 처리할 때 "지금 이 메시지가 어느 매물 이야기인지" 구분되도록
            # 당근매물번호를 앞에 붙인다 — 매물 1건짜리 요청이면 굳이 없어도 되지만, 여러 건이면
            # 이게 없으면 진행 배너에 "가격 동기화 중"만 계속 떠서 어느 건인지 알 수 없다.
            self.진행상황_알림함수(self._진행_인덱스 - 1, self._진행_총량, f"[{당근매물번호}] {message}")

    # [2026-10-03 신규 — 사용자 요청 "당근 노출 알고리즘 규명용 관측"] 우리가 당근 매물에 실제로 상태를
    # 바꾸는 조치(숨김해제/숨기기/끌올/가격변경 등)를 한 건씩 "그 시각 그대로" pr_log에 남긴다.
    # [왜 기존 '당근끌올관측'에 필드를 추가하지 않고 별도 항목인가] 그 로그는 "처리 직전에 본 상태"를 한 줄로
    # 쓰는 용도라 시각이 조치 시각과 다르고, 수정방식 경로(숨김해제 등)는 결과코드가 비어 있어 어떤 조치를
    # 했는지 구분이 안 됐다 — 이 구분이 없으면 observe_carrot_exposure.py가 기록하는 "당근 목록 상태 변화"가
    # 우리가 한 일인지 당근이 스스로 한 일인지 가릴 수 없다. 기록 실패는 본작업을 막지 않는다.
    def 조치_기록(self, 당근매물번호, 조치명, 상세=''):
        try:
            로그저장(
                log_target=str(당근매물번호),
                log_item='당근조치기록',
                log_value=json.dumps({'당근번호': str(당근매물번호), '조치': 조치명, '상세': 상세}, ensure_ascii=False),
                admin_id='SYSTEM'
            )
        except Exception as 오류:
            print(f"   [⚠️ 조치기록 실패 - {당근매물번호}] {오류}")

    # [2026-10-22 신규 — 사용자 승낙] 되살리기 조작 뒤 그 매물을 목록에서 다시 검색해 지금 상태를 읽는다 → 상태 문자열(못 읽으면 '').
    # 조작 직후의 행 객체는 화면 갱신으로 낡을 수 있어 재검색한다(수정방식_업데이트_실행이 폼 저장 뒤 재검색하는 것과 같은 방식).
    def 노출복구_결과_확인(self, 당근매물번호):
        try:
            time.sleep(1.0)   # 당근 목록이 바뀐 상태를 반영할 시간
            당근매물번호_검색창_입력(self.브라우저, 당근매물번호)
            if self.검색결과_목록개수_확인(당근매물번호) != 1:
                return ''
            행 = self.브라우저.find_element(By.CSS_SELECTOR, "div.flex.w-full.cursor-pointer.items-center.border-b")
            return self.매물상태_확인(행, 당근매물번호)
        except Exception as 오류:
            print(f"   [⚠️ 경고 - {당근매물번호}] 되살리기 후 상태 재확인 실패: {오류}")
            return ''

    # 되살리기 결과를 한 곳에서 기록한다 — 성공이면 조치기록(성공 이름), 실패면 조치기록(실패)과 실패 목록에 사유를 남긴다.
    # 광고기간 갱신은 호출부가 성공일 때만 한다(실제로 노출되지 않았는데 30일 진행중으로 기록하던 문제의 근본 수정).
    def 노출복구_결과_기록(self, 당근매물번호, 조치명, 성공_상세, 복구후_상태, 사진팝업_감지):
        성공, 사유 = 당근_노출복구_결과_판정(복구후_상태, 사진팝업_감지)
        if 성공:
            self.조치_기록(당근매물번호, 조치명, 성공_상세)
            print(f"   [✅ 노출 복구 확인 - {당근매물번호}] {조치명} 후 판매중 확인 V")
        else:
            self.노출복구_실패_기록(당근매물번호, f'{조치명}실패', 사유)
        return 성공

    # 예외를 사람이 읽을 한 줄로 줄인다 — selenium 예외 문자열은 "Message: \nStacktrace: ..." 형태라 그대로 쓰면 길고,
    # TimeoutException처럼 메시지가 비어 있는 경우도 많아 예외 종류 이름을 항상 앞에 붙인다(종류만으로도 "시간 초과"임을 알 수 있다).
    # [2026-12-04 수정 — 사용자 지적 "오류 원문을 자르는 건 눈가림"] 이 문구는 직원이 보는 연장 결과·관리이력에 사유로 실린다. 알려진 종류는
    # 원인을 말해 주는 문장으로 바꾼다(원문 전체는 호출부가 진단 로그에 이미 print한다 — 이력에는 원인, 로그에는 원문).
    # 모르는 종류는 정보를 잃지 않도록 예전처럼 "종류: 본문"을 그대로 둔다(길이를 자르지 않음).
    @staticmethod
    def _예외_요약(오류):
        종류 = type(오류).__name__
        본문 = str(오류).split('Stacktrace')[0].replace('Message:', '').strip()
        if 종류 == 'ElementClickInterceptedException':
            # 실측(2026-12-04): 화면 오른쪽 아래에 고정된 "서비스 문의" 위젯(div.fixed.bottom-[48px].right-[48px])이 폭 좁은 작업 창에서 [수정] 버튼을 덮었다
            return "누르려는 버튼 위를 다른 화면 요소(주로 우측 하단 '서비스 문의' 위젯)가 덮고 있어 클릭되지 않음"
        if 종류 == 'TimeoutException':
            return "기다리던 화면 요소가 제한 시간 안에 나타나지 않음"
        if 종류 == 'NoSuchElementException':
            return "화면에서 누를/읽을 항목을 찾지 못함(당근 화면 구조가 달라졌거나 아직 안 그려짐)"
        if 종류 == 'StaleElementReferenceException':
            return "화면이 다시 그려져 잡아둔 항목이 사라짐"
        return f"{종류}: {본문}" if 본문 else 종류

    # 수정 폼의 "관리비에 포함" 중 '기타'가 체크돼 있는데 항목명 칸이 비어 있으면 체크를 푼다 → 풀었으면 True.
    # [왜] 당근은 이 상태로는 "기타 관리비 항목명은 필수 항목입니다" 오류로 저장을 막는다(매물 3639847 — 우리 자동화가 손대기 전 평소 크롬에서도
    # 이미 같은 상태였음을 확인했다). 등록 코드(OBJECT_reg/daangn.py)도 "기타는 체크 제외"가 방침이라 같은 기준으로 맞춘다.
    # [범위를 이것 하나로 한정한 이유] 그 밖의 알 수 없는 필수 오류는 칸 의미를 모른 채 값을 채우면 광고 내용이 틀어질 수 있어 고치지 않고
    # 저장이 막힌 뒤 사유 보고(_화면_입력오류_문구_수집)로만 남긴다. 항목명이 이미 적혀 있으면(사람이 쓴 의미 있는 값) 건드리지 않는다.
    # 선택자는 2026-11-05 당근 수정 폼 실측: label.seed-checkbox__root(글자 '기타') 안 input[name=includeManageCostOptionV3],
    # 항목명 칸은 [name=includeManageCostOptionV3_ETC_customOptionName]. 실패해도 본작업(가격 수정)은 막지 않는다.
    # [2026-11-16 수정 — 항목명 칸을 못 찾던 결함] 항목명 칸은 input이 아니라 **textarea**다(2026-11-16 당근 수정폼 실측). 처음엔 input[name=…]으로 찾아서
    # 늘 null이 되었고, 그러면 "항목명 비어 있음"으로 오판해 **직원이 적어둔 항목명이 있는 '기타'까지 풀어버릴** 위험이 있었다. 이제 태그와 무관하게 name으로 찾고,
    # 체크됐는데 칸을 못 읽으면(비었는지 확인 불가) 건드리지 않는다.
    # ⚠️ 동기화: chrome_extension/danggeun_autofill/autofill_core.js::uncheckEmptyEtcManageCostItem()과 OBJECT_reg/daangn.py::관리비포함_기타_빈항목_해제()가
    # 같은 규칙(같은 선택자)을 쓴다 — 하나를 고치면 나머지도 맞출 것.
    def 관리비포함_기타_빈항목_해제(self, 당근매물번호):
        try:
            판정 = self.브라우저.execute_script("""
                var labels = [].slice.call(document.querySelectorAll('label.seed-checkbox__root')).filter(function (l) {
                    return (l.textContent || '').trim() === '기타' && l.querySelector("input[name='includeManageCostOptionV3']");
                });
                if (!labels.length) return 'NONE';
                var box = labels[0].querySelector('input');
                if (!box.checked) return 'UNCHECKED';
                var nameInput = document.querySelector("[name='includeManageCostOptionV3_ETC_customOptionName']");
                if (!nameInput) return 'NAME_UNREADABLE';
                if ((nameInput.value || '').trim() !== '') return 'HAS_NAME';
                labels[0].click();   // 실제 클릭 이벤트로 풀어야 폼 상태(React)에도 반영된다
                return 'CLICKED';
            """)
            if 판정 == 'NAME_UNREADABLE':
                print(f"   [⚠️ 경고 - {당근매물번호}] '기타 관리비'가 체크돼 있는데 항목명 칸을 읽지 못해 그대로 뒀습니다(비었는지 확인 불가)")
            if 판정 != 'CLICKED':
                return False
            time.sleep(0.4)
            해제됨 = self.브라우저.execute_script("""
                var l = [].slice.call(document.querySelectorAll('label.seed-checkbox__root')).filter(function (x) {
                    return (x.textContent || '').trim() === '기타' && x.querySelector("input[name='includeManageCostOptionV3']");
                })[0];
                return !!l && !l.querySelector('input').checked;
            """)
            if 해제됨:
                print(f"   [🧹 자동 보정 - {당근매물번호}] 항목명이 빈 '기타 관리비' 체크를 해제했습니다(저장이 막히는 필수 오류 예방)")
                self.조치_기록(당근매물번호, '기타관리비해제', '항목명이 빈 기타 체크가 저장을 막아 해제')
                return True
            print(f"   [⚠️ 경고 - {당근매물번호}] '기타 관리비' 체크 해제를 시도했지만 풀리지 않았습니다")
            return False
        except Exception as 오류:
            print(f"   [⚠️ 경고 - {당근매물번호}] 기타 관리비 자동 보정 실패(가격 수정은 계속 진행): {오류}")
            return False

    # 지금 화면에 보이는 입력 오류 문구(예: "기타 관리비 항목명은 필수 항목입니다")를 읽어 돌려준다 — 못 읽거나 없으면 [].
    # 당근 폼은 오류 문구를 별도 클래스 없이 칸 아래 짧은 글로 붙이므로, 문구에 흔히 들어가는 말("필수", "입력해", "올바른")로 찾고
    # 글자가 보이는 가장 안쪽 요소만 취한다(상위 요소가 하위 글을 통째로 품어 같은 문장이 중복되는 것을 피하기 위함).
    # [추정] 이 말들이 당근의 모든 오류 문구를 잡는지는 확인 못 했다 — 놓치면 사유가 예전처럼 "시간 초과"로만 남는다.
    def _화면_입력오류_문구_수집(self):
        try:
            문구목록 = self.브라우저.execute_script("""
                var out = [];
                document.querySelectorAll('body *').forEach(function (el) {
                    if (el.children.length > 0) return;
                    var t = (el.textContent || '').trim();
                    if (!t || t.length > 80) return;
                    if (!/필수|입력해|올바른/.test(t)) return;
                    var r = el.getBoundingClientRect();
                    if (r.width === 0 || r.height === 0) return;
                    if (out.indexOf(t) === -1) out.push(t);
                });
                return out.slice(0, 5);
            """)
            return [str(x) for x in (문구목록 or [])]
        except Exception as 오류:
            print(f"   [⚠️ 경고] 화면 오류 문구 수집 실패: {오류}")
            return []

    # 처리 자체가 실패한 매물과 그 사유를 연장 결과에 실을 목록에 남긴다(같은 매물은 한 번만).
    def 처리실패_기록(self, 당근매물번호, 사유):
        self.연장결과_기록(당근매물번호, '실패', 사유)
        if any(x['당근번호'] == str(당근매물번호) for x in self.처리실패_목록):
            return
        self.처리실패_목록.append({'당근번호': str(당근매물번호), '사유': 사유})

    # [2026-12-04 신규] 매물 하나의 연장 최종 결과를 남긴다. 먼저 기록된 것이 이긴다 — 안쪽 함수가 남긴 구체적 사유(예: 노출 복구 실패)를
    # 바깥 루프의 일반적인 문구가 덮어쓰지 않게 하려는 것. 건너뜀은 사유 없이는 남기지 않는다(사유 없는 건너뜀이 "왜 안 됐지"를 다시 만든다).
    def 연장결과_기록(self, 당근매물번호, 결과, 사유=''):
        번호 = str(당근매물번호)
        if 번호 in self.연장결과_목록:
            return
        if 결과 == '건너뜀' and not (사유 or '').strip():
            사유 = '사유가 기록되지 않음(코드 확인 필요)'
        self.연장결과_목록[번호] = {'결과': 결과, '사유': (사유 or '').strip()}

    # 노출이 복구되지 않은 매물을 조치기록과 실패 목록(연장 결과 문구에 매물별로 실림)에 함께 남긴다 → 항상 False.
    # 조작했는데 안 먹힌 경우(…실패)와 일부러 조작하지 않은 경우(…보류)가 같은 경로로 직원에게 보이도록 한 곳에 모았다.
    # [2026-12-04] 일부러_멈춤=True(…보류 — 되돌리기·해제를 프로그램이 일부러 하지 않은 경우)는 관리이력에 "실패"가 아니라 "건너뜀"으로 남긴다.
    # 조작했는데 안 먹힌 진짜 실패와 섞이면 직원이 "오류가 난 것"으로 오해한다(거래완료 매물 되돌리기 보류가 실패로 보이던 사례). 이름 끝 '보류'로
    # 자동 판별하지 않고 호출부가 명시하게 한 것은 조치명이 바뀌어도 분류가 조용히 틀어지지 않게 하려는 것.
    # 일부러 멈춘 건은 직원이 확인해야 하는 건이라 노출복구_실패_목록(→ 조치필요_목록 알림)에는 그대로 싣되 '일부러_멈춤' 표시를 달아,
    # 연장 결과 배너(local_helper/main.py::run_danggeun_extend_worker)가 "실패"가 아니라 "건너뜀"으로 따로 세게 한다.
    # 반환값: 진짜 실패는 False, 일부러 멈춤은 None(호출부가 건너뜀으로 끝내도록 — 건너뜀_개수는 여기서 올린다. 실패(오류_개수)로 세지 않는다).
    def 노출복구_실패_기록(self, 당근매물번호, 기록_조치명, 사유, 일부러_멈춤=False):
        self.조치_기록(당근매물번호, 기록_조치명, 사유)
        if 일부러_멈춤:
            self.연장결과_기록(당근매물번호, '건너뜀', f'일부러 처리하지 않음 — {사유}')
        else:
            self.연장결과_기록(당근매물번호, '실패', f'노출 복구 실패 — {사유}')
        self.노출복구_실패_목록.append({'당근번호': str(당근매물번호), '사유': 사유, '일부러_멈춤': bool(일부러_멈춤)})
        if 일부러_멈춤:
            self.건너뜀_개수 += 1
            print(f"   [⏸️ 일부러 처리하지 않음 - {당근매물번호}] {사유}")
            return None
        print(f"   [❌ 노출 복구 안 됨 - {당근매물번호}] {사유}")
        return False

    # [2026-10-22 신규 — 사용자 승낙] 최근 당근_재숨김_판정_일수 안에 우리가 이 매물의 숨김 해제에 성공한 횟수(조회 실패 시 0 — 판정을
    # 못 하면 예전처럼 해제를 시도하는 쪽으로 둔다). 성공 기록 이름: '숨기기해제'(시나리오 C), '숨김해제(끌올엔진)'(10-22부터),
    # 그 전 끌올엔진 경로는 '끌올' + 상세 'RESCUE_BUMP_SUCCESS'로 남았다. 10-22 전의 '숨기기해제'는 클릭만으로 기록된 것이지만
    # 당근_재숨김_판정_일수 안에서 "해제를 시도했는데 또 숨김"이라는 판정에는 그대로 쓸 수 있다.
    def 최근_숨김해제_성공_횟수(self, 당근매물번호):
        import pymysql
        try:
            기준일 = (datetime.date.today() - datetime.timedelta(days=당근_재숨김_판정_일수)).isoformat()
            연결고리 = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            명령조수 = 연결고리.cursor()
            명령조수.execute("SELECT log_value FROM pr_log WHERE log_item='당근조치기록' AND log_target=%s AND log_wdate >= %s",
                         (str(당근매물번호), 기준일))
            행목록 = 명령조수.fetchall()
            명령조수.close(); 연결고리.close()
        except Exception as 오류:
            print(f"   [⚠️ 경고 - {당근매물번호}] 최근 숨김 해제 기록 조회 실패(해제는 그대로 시도): {오류}")
            return 0
        횟수 = 0
        for (값,) in 행목록:
            try:
                기록 = json.loads(값)
            except Exception:
                continue
            if 기록.get('조치') in ('숨기기해제', '숨김해제(끌올엔진)') or (기록.get('조치') == '끌올' and 기록.get('상세') == 'RESCUE_BUMP_SUCCESS'):
                횟수 += 1
        return 횟수

    # [2026-10-16 신규] 로그인 판정 실패 시 "그 순간 브라우저가 어디에 있었는지"를 한 줄로 만든다 — 진단용이라
    # 주소·제목을 못 읽어도 예외를 올리지 않는다(본래 오류 보고를 가리면 안 되므로).
    def _현재화면_설명(self, 판정사유):
        try:
            주소 = self.브라우저.current_url
            제목 = self.브라우저.title
        except Exception as 오류:
            return f"{판정사유} — 그 순간 화면을 읽지 못함: {오류}"
        return f"{판정사유} — 그 순간 주소: {주소} / 제목: {제목}"

    # [2026-12-23 신규 — 사용자 승낙] 새 대표자 계정으로 로그인한 다음 날 새벽 실행이 "4초 안에 검색창이 안 보임"으로 멈췄는데, 그 메시지만으로는
    # ①로그인이 저장 안 됨 ②로그인은 있는데 화면이 느림 ③당근이 세션을 끊음 중 무엇인지 가를 수 없었다(실행 기회가 하루 한 번이라 재현도 어렵다).
    # 그래서 판정 실패 순간의 근거를 한 줄에 같이 남긴다: 당근 도메인 쿠키의 이름과 만료 시각(값은 로그인 정보이므로 읽지도 남기지도 않는다),
    # 화면에 '로그인' 글자가 있는지, 그리고 16초를 더 기다리면 검색창이 뜨는지(뜨면 느린 화면을 로그아웃으로 오판한 것).
    # 카페의 네이버 로그인 진단(cafe_worker._네이버_로그인_진단)과 같은 취지다. 진단용이라 어떤 단계가 실패해도 예외를 올리지 않는다
    # (본래 오류 보고를 가리면 안 되므로). 판정 자체(실패 시 중단)는 바꾸지 않았다 — 추가 대기는 진단 결과를 기록하는 데만 쓴다.
    def _당근_로그인_쿠키_진단(self):
        조각 = []
        try:
            당근쿠키 = [c for c in self.브라우저.get_cookies() if 'daangn' in str(c.get('domain', ''))]
            def 만료표시(쿠키):
                만료 = 쿠키.get('expiry')
                return '세션쿠키' if not 만료 else datetime.datetime.fromtimestamp(만료).strftime('%m-%d %H:%M')
            조각.append(f"당근 쿠키 {len(당근쿠키)}개: " + ", ".join(f"{c['name']}({만료표시(c)})" for c in 당근쿠키[:30]))
        except Exception as 오류:
            조각.append(f"쿠키를 읽지 못함: {오류}")
        try:
            본문 = self.브라우저.execute_script("return document.body ? document.body.innerText : ''") or ''
            조각.append(f"화면 글자에 '로그인' {'있음' if '로그인' in 본문 else '없음'}")
        except Exception as 오류:
            조각.append(f"화면 글자를 읽지 못함: {오류}")
        try:
            WebDriverWait(self.브라우저, 16).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "form input[placeholder*='지번']"))
            )
            조각.append("추가 16초 대기 후 검색창이 나타남(= 로그인은 유효하고 화면만 느렸던 오판 가능성)")
        except Exception:
            조각.append("추가 16초를 더 기다려도 검색창이 안 나타남(= 로그인이 풀린 것으로 보임)")
        return "로그인 진단 — " + " / ".join(조각)

    # =================================================================
    # 🔒 [신설] 로그인 세션 자동 검증 및 페이지 로드 안정화 모듈 (daangn.py 이식)
    # =================================================================
    def 로그인확인_및_페이지로드_안정화(self):
        """ 당근 Realty CEO 홈 페이지 진입 후 로그인 상태를 검수하고 화면이 완벽히 켜질 때까지 동적 대기 """
        초기_제한시간_대기기구 = WebDriverWait(self.브라우저, 4)
        
        print("\n[🔎 디버그] 1단계: 당근 비즈니스 센터 매물 관리 홈 주소로 브라우저 이동을 명령합니다.")
        self.브라우저.get('https://realty.daangn.com/ceo/home')
        
        try:
            print("[🔎 디버그] 2단계: 기존 로그인 세션(쿠키) 유효성을 판별하기 위해 대시보드 핵심 요소(통합 검색창)를 탐색합니다...")
            # 대시보드 내 검색 필터 input 요소가 4초 안에 발견되는지 실시간 감시
            초기_제한시간_대기기구.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "form input[placeholder*='지번']"))
            )
            print("[✅ 로그인 검증 성공] 기존 세션이 안전하게 유지되어 있어 수동 인증 없이 즉시 통과합니다.")
            
        except TimeoutException:
            print("🔑 [로그인 세션 만료] 대시보드 진입이 차단되어 사용자 인증 대기 제동 장치를 발동합니다.")

            if self.unattended:
                # 무인 모드에서는 QR/문자인증을 대신 해줄 사람이 없다 — 기다려봐야 영원히 풀리지
                # 않으므로 팝업을 띄우는 대신 즉시 예외를 던져 이번 사이클을 중단시키고 로그로 남긴다.
                # [2026-10-16 추가 — 같은 계정에서 몇 시간 간격으로 성공/만료가 번갈아 나온 사례] 이 판정은
                # "4초 안에 검색창이 안 보였다"는 것뿐이라, 진짜 로그아웃(로그인 화면으로 넘어감)인지 화면이
                # 늦게 떠서 오판한 것인지 구분할 근거가 없었다 — 그 순간의 주소·제목을 메시지에 같이 남긴다.
                화면설명 = self._현재화면_설명('4초 안에 매물 검색창이 안 보임')
                raise RuntimeError(f"당근 로그인 세션 만료 — 무인 모드에서는 자동 재로그인이 불가능하여 실행을 중단합니다. ({화면설명}) / {self._당근_로그인_쿠키_진단()}")

            # daangn.py와 동일하게 사용자가 인증을 마칠 때까지 매크로 엔진의 흐름을 임시 정지시킵니다.
            pyautogui.alert(
                "당근마켓 로그인 세션이 유효하지 않습니다!\n\n"
                "크롬 창에서 휴대폰 번호 인증 또는 QR 코드 스캔 로그인을 완료하신 뒤,\n"
                "대표 중개소 매물 목록 대시보드가 화면에 완벽히 로드되면\n"
                "이 프로그램 안내창의 [확인]을 눌러 계속 진행해 주세요."
            )
            
            print("[🔎 디버그] 사용자 수동 로그인 완료 신호를 수신했습니다. 화면 재검증 시퀀스를 가동합니다...")
            # 로그인 완료 후 대시보드가 완전히 그려질 때까지 넉넉하게 스캔 대기 (최대 60초 제한)
            WebDriverWait(self.브라우저, 60).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "form input[placeholder*='지번']"))
            )
            print("[✅ 로그인 검증 성공] 사용자가 로그인을 성공적으로 마쳤음을 감지했습니다.")
            
        print("[🔎 디버그] 3단계: 비동기 AJAX 데이터 그리드 테이블이 완전히 안착할 수 있도록 물리적 버퍼 시간을 부여합니다.")
        time.sleep(2.0)

        # [버그 수정 - 2026-09-23] 로그인 직후 당근이 새로 띄우는 기능 안내 팝업(예: "이제
        # 매물별로 광고 성과와 지출을 확인할 수 있어요")이 자동화에서는 닫히지 않고 그대로
        # 남아있었다 — 이 팝업의 배경(seed-content-dialog__backdrop)이 화면 전체를 덮어, 이후
        # 검색창 클릭부터 끌어올리기 버튼 클릭까지 전부 가로채여 실패하는 걸 실측으로 확인함
        # (나스가 아닌 로컬 실행에서 재현: 오늘 처리 대상 15건 전부 같은 지점에서 실패).
        # 열려있는 팝업이 있으면 닫고, 없으면 아무 일도 하지 않는다(방어적 — 이 팝업은 매번
        # 뜨는 게 아니라 신규 기능 안내처럼 뜨다 안 뜨다 할 수 있어서 무조건 있다고 가정하지 않는다).
        try:
            닫기_버튼_목록 = self.브라우저.find_elements(By.XPATH, "//div[@role='dialog']//button[@aria-label='닫기']")
            if 닫기_버튼_목록:
                print("[🔎 디버그] 로그인 직후 안내 팝업 감지 ➡️ 자동으로 닫습니다.")
                self.브라우저.execute_script("arguments[0].click();", 닫기_버튼_목록[0])
                time.sleep(0.5)
        except Exception as 팝업_오류:
            print(f"[⚠️ 경고] 안내 팝업 자동 닫기 시도 중 오류(무시하고 계속 진행): {팝업_오류}")

        print("[🔎 디버그] 당근 비즈니스 센터 화면 초기화 및 페이지 로드 안정화 작업 완료!\n")

    # =================================================================
    # 🔍 기능별 독립 검증 함수 (순수 한글화 및 디버깅 강화)
    # =================================================================

    # [2026-11-22 신규 — 당근 일괄연장 22건 연쇄 실패(7/29건만 처리)의 근본 수정] 매물 하나를 시작하기 전에 화면을 깨끗이 만들고, 검색 결과의 첫 줄이 정말 이 매물인지 확인한다.
    # 예전 순서("검색창 입력 → 줄 수가 1이면 통과 → 첫 줄 클릭")에는 구멍이 셋이었다: ①검색창 입력 실패의 반환값을 안 봤고 ②검색이 안 바뀐 채 이전 매물 한 줄만 남아 있어도 줄 수 1로 통과했고
    # ③첫 줄이 대상 매물인지 확인하지 않았다 — 앞 매물에서 안내창이 한 번 남으면 그 창이 검색창을 막고, 같은 줄의 [끌어올리기]를 매물 수만큼 눌러 새 창이 쌓이며 뒤의 모두가 실패했다.
    # 재시도 1회: 안내창이 검색 직전에 뒤늦게 떠서 막힌 경우를 한 번 더 정리하고 다시 검색한다(그래도 안 되면 잘못된 매물을 누르지 않고 이 매물만 실패로 남긴다).
    # @return (상태, 사유)  상태: 'OK' / '없음'(검색 결과 줄이 없음 — 기존 코드가 건너뜀으로 처리) / '실패'(누르면 안 되는 상태)
    def 화면_정리_후_대상매물_검색(self, 당근매물번호, 최대시도=2):
        마지막_사유 = ''
        for 시도 in range(1, 최대시도 + 1):
            정리됨 = 당근_열린_팝업_모두_닫기(self.브라우저)
            if not 정리됨:
                print(f"   [🧹 화면 정리 - {당근매물번호}] 팝업이 안 닫혀 대시보드를 새로 엽니다({시도}/{최대시도})")
                try:
                    self.브라우저.get('https://realty.daangn.com/ceo/home')
                    WebDriverWait(self.브라우저, 10).until(
                        EC.presence_of_element_located((By.XPATH, "//form//input[contains(@placeholder, '지번')]")))
                except Exception as 오류:
                    마지막_사유 = f"대시보드를 새로 열지 못함({self._예외_요약(오류)})"
                    continue
            입력성공 = 당근매물번호_검색창_입력(self.브라우저, 당근매물번호)
            상태, 읽은번호, 행요약 = 당근_검색결과_첫행_매물번호_확인(self.브라우저, 당근매물번호)
            if 입력성공 and 상태 == 'OK':
                return 'OK', ''
            if 입력성공 and 상태 == '없음':
                return '없음', ''
            마지막_사유 = (f"검색창 입력 실패" if not 입력성공 else
                          f"검색 뒤 목록 첫 줄이 대상 매물이 아님(읽은 번호 {읽은번호 or '없음'} / 줄 내용 '{행요약}')")
            print(f"   [⚠️ 검색 확인 실패 - {당근매물번호}] {마지막_사유} ({시도}/{최대시도})")
        return '실패', 마지막_사유

    def 검색결과_목록개수_확인(self, 당근매물번호):
        """ 현재 화면에 노출된 검색 결과 매물 행(Row)의 개수를 반환 (공용 유틸 이식 버전) """
        개수 = 검색결과_목록개수_확인(self.브라우저)
        print(f"   [🔎 디버그 - {당근매물번호}] 현재 화면에 감지된 매물 카드 개수: {개수}개")
        return 개수

    def 매물상태_확인(self, 매물_행_객체, 당근매물번호):
        """ 해당 매물의 현재 상태 값('숨김', '판매중' 등)을 추출하여 반환 (공용 유틸 이식 버전) """
        status_text = 당근_매물상태_확인(매물_행_객체)
        print(f"   [🔎 디버그 - {당근매물번호}] 매물의 현재 화면 표시 상태값: '{status_text}'")
        return status_text

    def 날짜및_끌어올리기_가능여부_확인(self, 매물_행_객체, 당근매물번호):
        """ 날짜 필드의 텍스트와 [끌어올리기] 버튼 존재 여부를 판별하여 반환 (공용 유틸 이식 버전) """
        date_text, can_up = 당근_날짜및_끌어올리기_가능여부_확인(매물_행_객체)
        print(f"   [🔎 디버그 - {당근매물번호}] 표시된 날짜: '{date_text}' | 끌어올리기 버튼 활성화 여부: {can_up}")
        return date_text, can_up

    def 팝업_제목_텍스트_추출(self, driver, timeout=3):
        """
        현재 열려 있는 가격 조정 팝업창의 H2 타이틀 영역 텍스트를 100% 수거하는 당근 전속 함수
        """
        try:
            h2_요소 = WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.XPATH, "//div[@role='dialog' and @data-state='open']//h2"))
            )
            팝업제목 = h2_요소.get_attribute("textContent").strip()
            # pyautogui.alert(f"팝업제목:{팝업제목}")
            # span 태그 등으로 쪼개져 있어도 한눈에 합쳐서 문자열로 반환합니다.
            return 팝업제목
        except:
            return ""

    # =================================================================
    # 🎯 [신설 함수] 가격 최신화/신설/소거 공정을 완전히 전담하는 하부 모듈
    # =================================================================
    def 팝업창_가격_동기화_처리(self, 팝업창, 당근매물번호, DB_유효_가격목록):
        """ 팝업창 내부의 카드들을 DB 스펙에 맞춰 조율하고 변동 여부 리포트를 반환합니다. """
        DB_요구_유형들 = [x['종류'] for x in DB_유효_가격목록]
        처리완료_목표_유형들 = set()
        실제_변경_발생함 = False
        변경_리포트_목록 = []

        # 🔄 [1단계]: 기존 카드 재사용 및 실시간 금액 최신화 (덮어쓰기)
        현재_팝업창_카드들 = 팝업창.find_elements(By.XPATH, ".//span[contains(@class, 't5-bold')]/ancestor::div[contains(@class, 'rounded-r3')]")
        print(f"   [🔎 1단계: 기존카드 검속 - {당근매물번호}] 팝업창 내 기존 생성 카드 {len(현재_팝업창_카드들)}개 감지")
        
        for 카드 in 현재_팝업창_카드들:
            카드_텍스트 = 카드.find_element(By.XPATH, ".//span[contains(@class, 't5-bold')]").get_attribute("textContent").strip()
            정제_종류 = "월세" if "월세" in 카드_텍스트 else "전세" if "전세" in 카드_텍스트 else "매매" if "매매" in 카드_텍스트 else "단기" if "단기" in 카드_텍스트 else ""
            
            if 정제_종류 in DB_요구_유형들:
                DB_아이템 = next(x for x in DB_유효_가격목록 if x['종류'] == 정제_종류)
                카드_수치_변경됨 = False
                
                if 정제_종류 == "월세" or 정제_종류 == "단기":
                    현재_보증금 = 카드.find_element(By.NAME, "deposit").get_attribute("value")
                    현재_월세 = 카드.find_element(By.NAME, "monthlyPay").get_attribute("value")
                    if 현재_보증금 != str(DB_아이템["보증금"]) or 현재_월세 != str(DB_아이템["월세"]):
                        변경_리포트_목록.append(f" 🔄 [{정제_종류} 수정] 기존: {현재_보증금}/{현재_월세} ➡️ 완료: {DB_아이템['보증금']}/{DB_아이템['월세']}")
                        self.리액트_입력창_값_강제주입(카드.find_element(By.NAME, "deposit"), str(DB_아이템["보증금"]))
                        self.리액트_입력창_값_강제주입(카드.find_element(By.NAME, "monthlyPay"), str(DB_아이템["월세"]))
                        카드_수치_변경됨 = True
                        
                elif 정제_종류 == "전세":
                    현재_보증금 = 카드.find_element(By.NAME, "deposit").get_attribute("value")
                    if 현재_보증금 != str(DB_아이템["보증금"]):
                        변경_리포트_목록.append(f" 🔄 [{정제_종류} 수정] 기존: {현재_보증금} ➡️ 완료: {DB_아이템['보증금']}")
                        self.리액트_입력창_값_강제주입(카드.find_element(By.NAME, "deposit"), str(DB_아이템["보증금"]))
                        카드_수치_변경됨 = True
                        
                elif 정제_종류 == "매매":
                    try: 매매_인풋 = 카드.find_element(By.NAME, "price")
                    except: 매매_인풋 = 카드.find_element(By.XPATH, ".//input[@type='number']")
                    현재_매매가 = 매매_인풋.get_attribute("value")
                    if 현재_매매가 != str(DB_아이템["매매가"]):
                        변경_리포트_목록.append(f" 🔄 [{정제_종류} 수정] 기존: {현재_매매가} ➡️ 완료: {DB_아이템['매매가']}")
                        self.리액트_입력창_값_강제주입(매매_인풋, str(DB_아이템["매매가"]))
                        카드_수치_변경됨 = True
                
                if 카드_수치_변경됨:
                    print(f"   [✍️ 금액 업데이트 - {당근매물번호}] 구형 [{정제_종류}] 카드 가격 변동 검지 ➡️ 최신 금액 덮어쓰기 완수")
                    실제_변경_발생함 = True
                else:
                    print(f"   [ 동결 - {당근매물번호}] 구형 [{정제_종류}] 카드 데이터 완전 일치 ➡️ 수정 스킵")
                    
                처리완료_목표_유형들.add(정제_종류)

        # 🔄 [2단계]: 누락된 거래 종류 스마트 신설 (정밀 추적 트랩 탑재)
        for DB_아이템 in DB_유효_가격목록:
            목표_유형 = DB_아이템["종류"]
            if 목표_유형 in 처리완료_목표_유형들:
                continue

            체크_카드들 = 팝업창.find_elements(By.XPATH, ".//span[contains(@class, 't5-bold')]/ancestor::div[contains(@class, 'rounded-r3')]")
            
            if len(체크_카드들) == 0:
                print(f"   [➕ 방식 직통신설 - {당근매물번호}] 청정 공실 상태 확인 ➡️ 대형 직통 [{목표_유형}] 단추 직접 클릭")
                try:
                    직통_단추 = 팝업창.find_element(By.XPATH, f".//div[contains(@class, 'gap-x2_5')]/button[text()='{목표_유형}']")
                    self.브라우저.execute_script("arguments[0].click();", 직통_단추)
                    time.sleep(0.8)
                except Exception as 단추오류:
                    print(f"   [❌ 단계 실패] 빈 화면 직통 [{목표_유형}] 단추를 클릭하지 못했습니다: {단추오류}")
                    raise 단추오류
            else:
                print(f"   [➕ 방식 레이어신설 - {당근매물번호}] 팝업창 내 [{목표_유형}] 누락 확인 ➡️ 다른 거래 방식 메뉴 가동")
                
                try:
                    스크롤_컨테이너 = 팝업창.find_element(By.XPATH, ".//div[contains(@class, 'overflow-y-auto')]")
                    self.브라우저.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight;", 스크롤_컨테이너)
                    time.sleep(0.5)
                    
                    추가_버튼 = 팝업창.find_element(By.XPATH, ".//span[contains(text(), '다른 거래 방식 추가')]/ancestor::button")
                    동적_메뉴_ID = 추가_버튼.get_attribute("aria-controls")
                    
                    self.브라우저.implicitly_wait(0) 
                    드롭다운_옵션들 = self.브라우저.find_elements(By.XPATH, "//div[@role='menuitem'] | //div[contains(@class, 'menu')]//button")
                    메뉴_실제_보임 = any(옵션.is_displayed() for 옵션 in 드롭다운_옵션들)
                    self.브라우저.implicitly_wait(5) 
                    
                    if not 메뉴_실제_보임:
                        print(f"   [🔎 디버그 - {당근매물번호}] 추가 메뉴가 물리적으로 열려있지 않으므로 무조건 클릭 탈환!")
                        try: 추가_버튼.click()
                        except: self.브라우저.execute_script("arguments[0].click();", 추가_버튼)
                        time.sleep(0.6)
                except Exception as 버튼오류:
                    print(f"   [❌ 단계 실패] '다른 거래 방식 추가' 버튼 및 스크롤바 제어 실패: {버튼오류}")
                    raise 버튼오류
                    
                try:
                    제어_레이어_ID = 동적_메뉴_ID if 동적_메뉴_ID else "radix-_r_53_"
                    정밀_옵션_XPATH = (
                        f"//*[@id='{제어_레이어_ID}']//*[contains(text(), '{목표_유형}') or contains(., '{목표_유형}')] | "
                        f"//div[@role='menuitem' and contains(., '{목표_유형}')] | "
                        f"//div[contains(@id, 'radix-')]//span[text()='{목표_유형}'] | "
                        f"//button[contains(., '{목표_유형}') and not(ancestor::div[@role='dialog'])]"
                    )
                    옵션_타겟 = WebDriverWait(self.브라우저, 4).until(EC.presence_of_element_located((By.XPATH, 정밀_옵션_XPATH)))
                    self.브라우저.execute_script("arguments[0].click();", 옵션_타겟)
                    time.sleep(0.8)
                except Exception as 옵션오류:
                    raise 옵션오류
                
            최종_타겟_카드 = 팝업창.find_element(By.XPATH, f".//span[contains(@class, 't5-bold') and contains(text(), '{목표_유형}')]/ancestor::div[contains(@class, 'rounded-r3')]") if False else 팝업창.find_element(By.XPATH, f".//span[contains(@class, 't5-bold') and contains(text(), '{목표_유형}')]/ancestor::div[contains(@class, 'rounded-r3')]")
            if 목표_유형 == "월세" or 목표_유형 == "단기":
                self.리액트_입력창_값_강제주입(최종_타겟_카드.find_element(By.NAME, "deposit"), str(DB_아이템["보증금"]))
                self.리액트_입력창_값_강제주입(최종_타겟_카드.find_element(By.NAME, "monthlyPay"), str(DB_아이템["월세"]))
            elif 목표_유형 == "전세":
                self.리액트_입력창_값_강제주입(최종_타겟_카드.find_element(By.NAME, "deposit"), str(DB_아이템["보증금"]))
            elif 목표_유형 == "매매":
                try: 매매_인풋 = 최종_타겟_카드.find_element(By.NAME, "price")
                except: 매매_인풋 = 최종_타겟_카드.find_element(By.XPATH, ".//input[@type='number']")
                self.리액트_입력창_값_강제주입(매매_인풋, str(DB_아이템["매매가"]))
                
            print(f"   [✍️ 금액 신설완료 - {당근매물번호}] 신설 배치된 [{목표_유형}] 카드에 타겟 금액 기입 완료")
            신설_금액 = f"{DB_아이템['보증금']}/{DB_아이템['월세']}" if 목표_유형 in ["월세", "단기"] else f"{DB_아이템['보증금']}" if 목표_유형 == "전세" else f"{DB_아이템['매매가']}"
            변경_리포트_목록.append(f" ➕ [{목표_유형} 신설] ➡️ 입력금액: {신설_금액}")
            실제_변경_발생함 = True

        # 🗑️ [3단계]: DB 요구사항 스펙에 전혀 없는 껍데기 구형 카드 최종 철거
        while True:
            마무리_카드들 = 팝업창.find_elements(By.XPATH, ".//span[contains(@class, 't5-bold')]/ancestor::div[contains(@class, 'rounded-r3')]")
            최종_삭제_실행됨 = False
            
            for 카드 in 마무리_카드들:
                카드_텍스트 = 카드.find_element(By.XPATH, ".//span[contains(@class, 't5-bold')]").get_attribute("textContent").strip()
                정제_종류 = "월세" if "월세" in 카드_텍스트 else "전세" if "전세" in 카드_텍스트 else "매매" if "매매" in 카드_텍스트 else "단기" if "단기" in 카드_텍스트 else ""
                
                if 정제_종류 not in DB_요구_유형들:
                    print(f"   [🗑️ 최종 소거 - {당근매물번호}] DB에 없는 불필요 카드 완전 박멸 ➡️ 유형:[{카드_텍스트}] 휴지통 격파")
                    try:
                        이전_값 = 카드.find_element(By.NAME, "price").get_attribute("value") if 정제_종류 == "매매" else f"{카드.find_element(By.NAME, 'deposit').get_attribute('value')}/{카드.find_element(By.NAME, 'monthlyPay').get_attribute('value') if 정제_종류 in ['월세','단기'] else ''}".rstrip('/')
                    except: 이전_값 = "확인불가"
                    변경_리포트_목록.append(f" 🗑️ [{정제_종류} 삭제] 기존에 적혀있던 금액: {이전_값}")
                    
                    삭제_단추 = 카드.find_element(By.XPATH, ".//button[@aria-label='삭제']")
                    self.브라우저.execute_script("arguments[0].click();", 삭제_단추)
                    time.sleep(0.8) 
                    최종_삭제_실행됨 = True
                    실제_변경_발생함 = True
                    break 
                    
            if not 최종_삭제_실행됨:
                break 

        return 실제_변경_발생함, 변경_리포트_목록

    # 🔥 [신설] 사장님 검속용 DB 전체 데이터 가로 한 줄 출력 엔진
    def 데이터베이스_전체_정보_출력(self, 당근매물번호):
        """ 당근 매물 번호에 매핑된 DB 원본 레코드 전체 필드를 가로로 컴팩트하게 출력 """
        import pymysql
        try:
            연결고리 = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            명령조수 = 연결고리.cursor(pymysql.cursors.DictCursor)
            조회쿼리 = """
                SELECT * FROM pr_externalad AS e
                JOIN pr_object AS o ON e.object_code_new = o.object_code_new
                JOIN pr_request_give AS c ON o.land_group_code = c.land_group_code AND o.building_group_code = c.building_group_code AND o.room_group_code = c.room_group_code
                WHERE e.ad_code = %s AND e.ad_site = '당근' LIMIT 1
            """
            명령조수.execute(조회쿼리, (str(당근매물번호),))
            원본행 = 명령조수.fetchone()
            if 원본행:
                # pprint를 쓰지 않고 내장 dict 출력으로 가로 정렬 강제 유지
                print(f"   [🔎 DB 원본 전수조사 - {당근매물번호}] {dict(원본행)}")
            명령조수.close(); 연결고리.close()
        except Exception as 오류:
            print(f"   [❌ 오류 - {당근매물번호}] 원본 데이터 출력 중 실패: {오류}")

    # =================================================================
    # 💾 [신설] 끌올 성공 매물 광고시작일(ad_start) 오늘 날짜 동기화 엔진
    # =================================================================
    def 데이터베이스_광고시작종료일_최신화(self, 당근매물번호, 발견경위='정상', 발견_시점_상태=None):
        """ 끌어올리기 성공(또는 '숨김'/'거래완료' 상태에서 구출) 시 광고 시작일을 오늘로,
        종료일을 당근_광고주기_일수 뒤로 전격 연장 동기화.

        발견경위='구출'이면서 발견_시점_상태='숨김'일 때만(=RESCUE_BUMP_SUCCESS, '숨김' 상태를
        발견해 되살린 경우) 덮어쓰기 직전의 옛 ad_start를 먼저 읽어 "그때부터 오늘까지 며칠 만에
        '숨김'으로 발견됐는지"를 관측 로그(danggeun_hide_cycle)로 남긴다.

        [2026-09-14 발견_시점_상태 파라미터 추가 — 사용자 요청으로 로직을 재검증하다 직접 발견]
        수정방식_업데이트_실행()의 시나리오 A(거래완료→구출)도 이 함수를 '구출'로 부르게 되면서,
        발견_시점_상태 구분 없이 그냥 '구출'이면 무조건 로그를 남기면 실제로는 '거래완료'에서
        되살린 경우까지 "'숨김' 상태로 발견됨"이라는 고정 문구로 잘못 기록되어 버린다. 이 관측은
        당근이 며칠 만에 자동으로 '숨김' 처리하는지(당근_광고주기_일수 추정치 교정용)를 재려는
        것이라 '거래완료' 사례가 섞이면 그 측정 자체가 오염된다. 그래서 관측 로그는
        발견_시점_상태== '숨김'일 때만 남기고, 광고기간(ad_start/ad_end) 갱신 자체는 발견경위가
        '구출'이기만 하면(거래완료 구출 포함) 항상 실행되도록 두 동작을 분리했다.
        """
        import pymysql
        try:
            연결고리 = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            명령조수 = 연결고리.cursor()

            if 발견경위 == '구출' and 발견_시점_상태 == '숨김':
                try:
                    명령조수.execute(
                        "SELECT ad_start FROM pr_externalad WHERE ad_code=%s AND ad_site='당근' AND ad_del='N'",
                        (str(당근매물번호),)
                    )
                    이전행 = 명령조수.fetchone()
                    if 이전행 and 이전행[0]:
                        경과일수 = (datetime.date.today() - 이전행[0]).days
                        명령조수.execute(
                            """INSERT INTO pr_log (log_target, log_item, log_value, admin_id, log_wdate, log_wtime)
                               VALUES (%s, 'danggeun_hide_cycle', %s, 'system', CURRENT_DATE, CURRENT_TIME)""",
                            (str(당근매물번호),
                             f"마지막 갱신({이전행[0]}) 이후 {경과일수}일 만에 '숨김' 상태로 발견됨 — 현재 추정 주기({당근_광고주기_일수}일)와 비교용")
                        )
                        연결고리.commit()
                except Exception as 오류:
                    print(f"   [❌ 관측로그 실패 - {당근매물번호}] 숨김주기 관측 기록 중 실패(무시하고 계속): {오류}")

            # 🎯 [종료일 연장 이식] 시작일(오늘), 업데이트일(오늘), 종료일(오늘+당근_광고주기_일수) 삼각 편대를 동시에 리셋합니다.
            업데이트쿼리 = """
                UPDATE pr_externalad
                SET ad_start = CURRENT_DATE,
                    ad_end = DATE_ADD(CURRENT_DATE, INTERVAL %s DAY),
                    ad_udate = CURRENT_DATE
                WHERE ad_code = %s AND ad_site = '당근' AND ad_del = 'N'
            """
            명령조수.execute(업데이트쿼리, (당근_광고주기_일수, str(당근매물번호)))
            연결고리.commit()
            명령조수.close(); 연결고리.close()
            print(f"   [💾 DB 동기화 - {당근매물번호}] 광고시작일(오늘) 및 종료일({당근_광고주기_일수}일 뒤) 패키지 갱신 완료")
        except Exception as 오류:
            print(f"   [❌ DB 업데이트 실패 - {당근매물번호}] 광고 정보 연장 업데이트 중 실패: {오류}")

    # =================================================================
    # 💾 [2026-09-17 신설 — 사용자 요청] 끌올 쿨타임 팝업 기반 광고종료일 "최소 보장" 상향
    # =================================================================
    def 당근_최소보장_광고종료일_상향(self, 당근매물번호, 최소보장_종료일시_iso):
        """ 당근이 팝업으로 알려준 "N일 M시간 뒤에 끌어올릴 수 있어요"는 최소한 그 시점까지는
        노출이 유지된다는 당근 자신의 안내다(사용자 판단, 2026-09-17). 그 시각을 ad_end의
        하한선으로 반영한다 — 이미 이보다 늦은 ad_end가 있으면 절대 단축하지 않는다
        (사람이 수기로 더 긴 기간을 입력해뒀거나 다른 로직이 더 정확히 계산해둔 값을 이 대략적인
        보정이 실수로 깎아먹으면 안 되므로).

        [왜 데이터베이스_광고시작종료일_최신화()와 별도 함수인가]
        그 함수는 "숨김/거래완료 → 판매중"으로 상태가 실제로 바뀐 진짜 사건에서만 불려야 하고
        (끌어올리기_실행()의 RESCUE_BUMP_SUCCESS 참고), ad_start까지 오늘로 리셋한다. 반면 이미
        판매중이던 매물을 그냥 끌어올린 경우(BUMP_SUCCESS)는 노출이 새로 시작된 게 아니므로
        ad_start는 건드리면 안 된다(2026-09-13 사용자 지적) — 그래서 ad_end만, 그것도 하한선으로만
        올리는 이 함수를 별도로 둔다. """
        import pymysql
        try:
            최소보장_종료일 = 최소보장_종료일시_iso[:10]  # 'YYYY-MM-DDTHH:MM' 앞 10자 = 날짜부(ad_end는 DATE 컬럼)
            연결고리 = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            명령조수 = 연결고리.cursor()
            업데이트쿼리 = """
                UPDATE pr_externalad
                SET ad_end = IF(ad_end IS NULL OR ad_end < %s, %s, ad_end),
                    ad_udate = CURRENT_DATE
                WHERE ad_code = %s AND ad_site = '당근' AND ad_del = 'N'
            """
            명령조수.execute(업데이트쿼리, (최소보장_종료일, 최소보장_종료일, str(당근매물번호)))
            연결고리.commit()
            명령조수.close(); 연결고리.close()
            print(f"   [💾 DB 최소보장 갱신 - {당근매물번호}] ad_end 하한선을 {최소보장_종료일}로 반영(기존 값이 더 길면 유지)")
        except Exception as 오류:
            print(f"   [❌ DB 업데이트 실패 - {당근매물번호}] 광고종료일 최소보장 갱신 중 실패: {오류}")

    def 리액트_입력창_값_강제주입(self, 엘리먼트, 주입할_텍스트):
        """ 리액트 가상돔(State)의 압착을 무력화하고 값을 완벽하게 동기화 주입 (공용 유틸 이식 버전) """
        return 리액트_입력창_값_강제주입(self.브라우저, 엘리먼트, 주입할_텍스트)

    def 끌어올리기_실행(self, 매물_행_객체, 당근매물번호, 현재_상태):
        """ 
        [소장님 아키텍처 연동 완수] 내부 비즈니스 로직 연산을 공용 마스터 통합 엔진에 일임하고,
        반환된 결과 코드 명사에 맞추어 인스턴스 성과 카운터 지표만 정밀 누적 처리합니다.
        """
        # ① 공용 엔진에 대조하기 위해 선행 조회한 DB 다중 가격 스펙 주머니를 먼저 빌드합니다.
        DB_유효_가격목록 = 데이터베이스_다중_가격스펙_전수조회(당근매물번호, "당근")
        
        # ② 🚀 [핵심 연동] 복잡한 모든 팝업 추적 처리를 공용 통합 엔진에게 배달 위임합니다!
        # 팝업에서 읽히는 쿨타임 문구를 받아올 그릇 — 총괄 루프가 이걸 관측기록으로 남긴다.
        관측 = {}
        결과_코드명사 = 당근_끌어올리기_마스터_통합엔진(
            driver=self.브라우저,
            row_element=매물_행_객체,
            ad_code=당근매물번호,
            current_status=현재_상태,
            price_specs=DB_유효_가격목록,
            unattended=self.unattended,
            끌올관측_수집함=관측
        )
        # 총괄 루프에서 꺼내 쓴다(여기서 바로 적재하지 않는 이유: 상태·날짜표시는 루프가 들고 있어서
        #  한 줄로 합치려면 그쪽에서 써야 한다. 여기서 따로 적재하면 관측이 두 줄로 쪼개진다).
        self.최근_끌올관측 = {**관측, '결과코드': 결과_코드명사}

        # [2026-09-17 추가 — 사용자 요청] 당근이 방금 알려준 "다음끌올가능시각"이 있으면(=쿨타임
        # 팝업을 실제로 읽어낸 경우), 그 시점까지는 최소한 노출이 유지된다는 근거이므로 ad_end의
        # 하한선으로 즉시 반영한다. BUMP_SUCCESS/NO_CHANGE_SKIP/PRICE_UPDATE_SUCCESS/FAIL 어느
        # 결과든 상관없이 적용한다 — 이 팝업 문구 자체는 이후 우리가 뭘 했는지와 무관하게 그 순간
        # 당근이 알려준 사실이기 때문이다(끌올이 실패해도 쿨타임 정보 자체는 유효하다).
        if 관측.get('다음끌올가능시각'):
            self.당근_최소보장_광고종료일_상향(당근매물번호, 관측['다음끌올가능시각'])

        # ③ 공용 엔진이 리턴해준 코드에 따라 이 파일 고유의 카운터 지표 가드레일을 밟습니다.
        if 결과_코드명사 == "BUMP_SUCCESS":
            print(f"   [✅ 성공 - {당근매물번호}] 다차원 가격 조율 및 정통 끌어올리기 최종 마감 완료 V")
            self.끌어올리기_성공_개수 += 1
            # [2026-09-13 추가했다가 같은 날 되돌림 — 사용자 지적] 처음엔 "성공은 다 같은 성공이니
            # RESCUE_BUMP_SUCCESS처럼 여기도 우리 DB 날짜를 갱신해야 한다"고 판단해 갱신 호출을
            # 넣었었다. 그런데 당근 실제 화면에서 "N일 후 끌어올릴 수 있다"는 쿨타임 안내를 보면,
            # 끌어올리기는 그저 목록 순서를 다시 위로 올리는 것뿐이지 노출 기간 자체를 새로 시작시키는
            # 동작이 아닌 것으로 보인다 — 노출 기간이 새로 시작되는(=우리 DB 날짜를 갱신할 근거가
            # 있는) 진짜 사건은 "숨김→판매중"으로 상태가 바뀌는 순간(RESCUE_BUMP_SUCCESS)뿐이다.
            # 그래서 갱신 호출을 다시 뺐다 — 이 매물이 이미 판매중이었다면 그대로 판매중이므로
            # 우리 DB의 시작일/종료일을 건드릴 이유가 없다.
            self.조치_기록(당근매물번호, '끌올', 결과_코드명사)
            # [2026-10-22 추가 — 사용자 승낙, 위 "되돌림" 판단을 관측 근거로 보완] ad_start는 여전히 건드리지 않지만(노출이 새로 시작된
            # 건 아니므로), ad_end는 "최소 오늘+N일까지는 노출 중"으로 하한선만 올린다 — 그대로 두면 실제로 노출 중인데 프로중개인에는
            # "종료"로 남았다. N과 근거는 파일 위쪽 당근_끌올후_최소노출보장_일수 주석 참고. 이미 더 늦은 ad_end는 줄이지 않는다.
            최소보장일 = (datetime.date.today() + datetime.timedelta(days=당근_끌올후_최소노출보장_일수)).isoformat()
            self.당근_최소보장_광고종료일_상향(당근매물번호, 최소보장일 + 'T00:00')
            return True

        elif 결과_코드명사 == "PRICE_UPDATE_SUCCESS":
            print(f"   [✅ 성공 - {당근매물번호}] 쿨타임 제한 매물 가격만 변경 처리 최종 완료 V")
            self.수정업데이트_성공_개수 += 1
            self.조치_기록(당근매물번호, '가격만변경', 결과_코드명사)
            return True

        elif 결과_코드명사 == "RESCUE_BUMP_SUCCESS":
            # 🚀 [대통합 치료 완료] 이제 쿨타임 중 구출이든 정통 끌올 중 구출이든 누락 없이 완벽히 이쪽으로 모입니다!
            # [2026-10-22 수정 — 사용자 승낙] 마스터 엔진은 해제 버튼을 누르기만 하면 이 코드를 돌려준다(실제로 판매중이 됐는지는
            # 보지 않음). 사진 없는 매물은 당근이 "사진을 추가해 주세요" 창으로 노출을 막아 숨김 그대로인데도 성공·30일 진행중으로
            # 기록됐다 — 이제 목록에서 다시 읽어 판매중일 때만 성공·광고기간 갱신을 한다(노출복구_결과_기록 참고).
            # 이 경로에서는 사진 창이 떴는지 엔진이 알려주지 않으므로 상태만으로 판정한다(사유 문구가 더 일반적으로 나옴).
            복구후_상태 = self.노출복구_결과_확인(당근매물번호)
            # 마스터 엔진이 쿨타임 중이면 '숨기기 해제'만, 쿨타임이 없으면 '해제+끌올'을 했다 — 둘 다 이 코드로
            # 돌아와 여기서는 구분이 안 되므로(쿨타임 문구 유무로 사후 판별 가능) 한 이름으로 기록한다.
            if not self.노출복구_결과_기록(당근매물번호, '숨김해제(끌올엔진)', 결과_코드명사, 복구후_상태, False):
                return False
            print(f"   [✅ 성공 - {당근매물번호}] '숨김' 유령 상태 해제 및 활성 트랙 구출 완수 V")
            self.숨김해제_성공_개수 += 1
            # RESCUE_BUMP_SUCCESS는 property_utils.py의 마스터 엔진이 current_status=='숨김'일 때만
            # 반환하는 코드라(끌어올리기_실행 호출부에서 그대로 전달) 발견_시점_상태를 '숨김'으로 고정.
            self.데이터베이스_광고시작종료일_최신화(당근매물번호, '구출', 발견_시점_상태='숨김') # 🛑 가로채기 당해 씹히던 수명 연장 쿼리 완벽 결속!
            return True
            
        elif 결과_코드명사 == "NO_CHANGE_SKIP":
            # [처리결과 가시화 - 버그 수정] 이 결과코드 이름 자체가 "SKIP"이고 로그도 "스킵 V"라고
            # 찍으면서, 정작 반환값은 True(성공)였다 — 쿨타임이라 가격도 그대로라 실제로는 아무
            # 것도 하지 않았는데 "성공"으로 집계됐다(반복 테스트 중 사용자가 직접 지적해 발견).
            # 진짜로 아무 조치도 하지 않은 경우이므로 건너뜀으로 집계하고, 총건수 계산에서
            # 중복 집계되지 않도록 None을 반환한다(호출부 업데이트_프로세스_총괄()이 True/False가
            # 아닌 None은 "이미 여기서 집계 끝남"으로 처리하도록 함께 수정했다).
            print(f"   [  동결 - {당근매물번호}] 쿨타임 제한 매물 일치 확인 ➡️ 가격 변동 없음 건너뜀 V")
            self.건너뜀_개수 += 1
            self.연장결과_기록(당근매물번호, '건너뜀', '끌어올리기 쿨타임 중이고 가격 변동도 없어 손대지 않음')
            return None
            
        else:
            # [2026-09-06 수정 — 실사용 중 재현된 버그] FAIL인 경우 아무 출력 없이 그냥 False만
            # 반환해서, 실패했다는 사실 자체를 콘솔/로그에서 알아챌 방법이 없었다(새홈 541535가
            # '숨김' 상태로 방치된 원인 추적 중 발견 — 실제 예외 내용은 이제 마스터 엔진
            # (당근_끌어올리기_마스터_통합엔진)이 자체적으로 출력한다).
            print(f"   [❌ 실패 - {당근매물번호}] 끌어올리기 결과코드 '{결과_코드명사}' — 위 마스터 엔진 로그에서 실제 원인 확인 필요")
            return False

    # =================================================================
    # 🔓 [독립 신설] 수정 방식 사후 검속용 DB 상태 단독 조회기
    # =================================================================
    def 새홈매물번호_조회(self, 당근매물번호):
        """ 당근 매물번호에 매핑된 새홈매물번호(우리 기본키)를 조회한다 """
        import pymysql
        try:
            연결고리 = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            명령조수 = 연결고리.cursor(pymysql.cursors.DictCursor)
            명령조수.execute("SELECT object_code_new FROM pr_externalad WHERE ad_code = %s AND ad_site = '당근' AND ad_del = 'N' LIMIT 1", (str(당근매물번호),))
            행 = 명령조수.fetchone()
            명령조수.close(); 연결고리.close()
            return 행['object_code_new'] if 행 else ''
        except Exception as 오류:
            print(f"   [❌ 오류 - {당근매물번호}] 새홈매물번호 조회 실패: {오류}")
            return ''

    def 끌올관측_기록(self, 당근매물번호, 현재_상태, 날짜_텍스트):
        """
        이 매물을 오늘 본 그대로 pr_log에 한 줄 남긴다(log_item='당근끌올관측').

        [왜 남기는가 — 2026-09-05 사용자 지시]
        당근의 두 규칙을 우리가 모른다: ① 끌올 쿨타임이 언제 몇 일로 바뀌는지
        (실측 14일이지만 과거 5일이던 시기가 있었다 — 고정값이 아니다) ② 끌올하지 않고 방치하면
        언제 노출이 끊기는지(= 실질 광고종료일). 둘 다 한 시점을 아무리 정밀하게 재도 알 수 없고,
        매일 같은 값을 찍어 시계열로 쌓아야만 보인다. 그래서 관측을 남긴다.

        [결과코드를 반드시 함께 남기는 이유]
        '숨김'에는 당근이 자동으로 내린 것과 우리가 내린 것이 섞여 있다(2026-09-05 확인: 판매중인데
        16일 방치된 매물과 숨김인데 20시간밖에 안 된 매물이 공존). 결과코드가 있어야 나중에
        '우리가 손대지 않은 매물'만 골라 자연 전이를 계산할 수 있다 —
        RESCUE_BUMP_SUCCESS(우리가 숨김해제) / NO_CHANGE_SKIP(손 안 댐)이 그 구분자다.
        """
        관측 = getattr(self, '최근_끌올관측', {}) or {}
        새홈매물번호 = self.새홈매물번호_조회(당근매물번호)
        기록 = {
            '당근번호': str(당근매물번호),
            '상태': 현재_상태,
            '날짜표시': 날짜_텍스트,
            '팝업제목': 관측.get('팝업제목', ''),      # 당근이 알려준 남은 쿨타임 원문
            '쿨타임여부': 관측.get('쿨타임여부', None),
            # [2026-09-17 추가 — 사용자 요청] 팝업제목을 절대시각으로 미리 환산해둔 값(파싱 실패
            # 시 None) — 나중에 알고리즘 분석 시 문구를 다시 파싱할 필요 없게 한다.
            '다음끌올가능시각': 관측.get('다음끌올가능시각', None),
            '결과코드': 관측.get('결과코드', ''),
        }
        try:
            로그저장(
                log_target=(새홈매물번호 or str(당근매물번호)),   # 새홈번호로 통일(사용자 확정) — 못 찾으면 당근번호로 대체
                log_item='당근끌올관측',
                log_value=json.dumps(기록, ensure_ascii=False),
                admin_id='SYSTEM'
            )
        except Exception as 오류:
            # 관측 실패가 본작업을 막지 않게 한다 — 기록은 부수적인 일이다
            print(f"   [⚠️ 관측기록 실패 - {당근매물번호}] {오류}")
        finally:
            self.최근_끌올관측 = {}   # 다음 매물에 이전 값이 새어나가지 않게 비운다
    def 데이터베이스_매물상태_조회(self, 당근매물번호):
        """ 당근 매물 번호에 매핑된 새홈 원본 매물의 현재 노출 상태(object_status)를 직통 조회 """
        import pymysql
        try:
            연결고리 = pymysql.connect(host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8')
            명령조수 = 연결고리.cursor(pymysql.cursors.DictCursor)
            조회쿼리 = """
                SELECT o.object_status 
                FROM pr_externalad AS e
                JOIN pr_object AS o ON e.object_code_new = o.object_code_new
                WHERE e.ad_code = %s AND e.ad_site = '당근' LIMIT 1
            """
            명령조수.execute(조회쿼리, (str(당근매물번호),))
            행 = 명령조수.fetchone()
            명령조수.close(); 연결고리.close()
            return 행['object_status'] if 행 else ""
        except:
            return ""

    # =================================================================
    # 🛠️ [정상 구조 안착] 사장님 특명 반영 가격 수정 및 상태 반전 제어 엔진
    # =================================================================
    # [2026-12-04 신규 — 사용자 승낙 "클릭 막힘 원인 확인 → 클릭 해결 → 사유 정리", 연장 8건 중 3건이 [수정] 버튼 클릭 막힘으로 실패]
    # 당근 화면 우하단에는 "서비스 문의" 위젯(div.fixed.bottom-[48px].right-[48px], 말풍선 포함 약 253×119px)이 항상 떠 있고, 폭이 좁은 작업 창에서는
    # 목록 오른쪽의 [수정] 버튼이 그 아래에 놓여 일반 click()이 ElementClickInterceptedException으로 죽는다.
    # 1순위: 버튼을 화면 가운데로 스크롤해 위젯 영역(맨 아래)에서 벗어나게 한 뒤 누른다(위젯을 건드리지 않음).
    # 2순위(그래도 가려질 때만): 우리 작업과 무관한 문의 위젯만 이 세션의 화면에서 숨기고 다시 누른다 — 당근 서버·계정 데이터는 건드리지 않는다.
    # 시간 대기로 넘기지 않는 이유: 위젯은 사라지지 않고 계속 떠 있어 기다려도 해결되지 않는다.
    def 가림_회피_클릭(self, 요소):
        from selenium.common.exceptions import ElementClickInterceptedException
        self.브라우저.execute_script("arguments[0].scrollIntoView({block:'center', inline:'center'});", 요소)
        try:
            요소.click()
        except ElementClickInterceptedException:
            print("   [🔎 가림 회피] 스크롤 후에도 다른 요소가 버튼을 덮고 있어 우측 하단 문의 위젯을 숨기고 다시 누릅니다.")
            self.브라우저.execute_script(
                "document.querySelectorAll('div[class*=\"bottom-[48px]\"][class*=\"right-[48px]\"]').forEach(function (e) { e.style.display = 'none'; });")
            요소.click()

    def 수정방식_업데이트_실행(self, 매물_행_객체, 당근매물번호):
        """ [수정] 버튼 진입 후 DB 스펙에 맞춘 항목 동기화 처리 및 메인 복귀 후 상태 반전 마킹 최종 완수 """
        try:
            # 1단계: 수정 폼 페이지 진입
            print(f"   [🔎 디버그 - {당근매물번호}] 1단계: 수정 버튼 클릭 및 수정 페이지 진입 시도...")
            self.단계_알림(당근매물번호, "1단계: 수정 폼 진입 중")
            수정_버튼 = 매물_행_객체.find_element(By.XPATH, ".//button[text()='수정']")
            self.가림_회피_클릭(수정_버튼)   # 우측 하단 문의 위젯이 버튼을 덮는 경우가 있어 일반 click() 대신 사용
            time.sleep(2.5) # 양식 폼 렌더링 안정화 대기 마진

            # 가격은 이 함수가 호출되는 한 항상 필수 동기화 대상이라, 다른 동기화 항목과 달리
            # 목록에 넣기 전에 미리 조회한다 — 유효한 가격 스펙이 아예 없으면 폼 수정 자체를 취소한다.
            DB_유효_가격목록 = 데이터베이스_다중_가격스펙_전수조회(당근매물번호, "당근")
            if not DB_유효_가격목록:
                print(f"   [⚠️ 경고 - {당근매물번호}] 유효한 DB 가격 스펙이 없어 양식 수정을 캔슬하고 백업 복귀합니다.")
                self._직전_실패사유 = "프로중개인에 유효한 가격 정보가 없어 수정을 취소함"
                self.브라우저.back()
                return False

            # [2026-09-10 추가 — 확장 가능한 동기화 항목 구조] 지금은 '가격' 하나뿐이지만, 앞으로
            # 다른 동기화 항목(예: 상세설명)이 늘어나도 이 목록에 (이름, 실행함수) 튜플만 추가하면
            # 되도록 분리했다. 항목마다 화면 구조가 완전히 달라서(가격은 체크박스+다중 입력창,
            # 상세설명은 텍스트에리어 하나 등) 하나의 공통 "값 비교 후 주입" 틀에 억지로 끼워맞추지
            # 않고, 각 실행함수가 자기 필드만 책임지고 처리하게 둔다.
            동기화_항목_목록 = [
                ("가격", lambda: self.가격_동기화_실행(당근매물번호, DB_유효_가격목록)),
            ]

            총_단계 = 2 + len(동기화_항목_목록)  # [폼 저장] + [상태 확인] 고정 2단계 + 동기화 항목 수
            현재_단계 = 1
            for 항목이름, 실행함수 in 동기화_항목_목록:
                현재_단계 += 1
                print(f"   [🔎 동기화 - {당근매물번호}] {현재_단계}/{총_단계}단계: {항목이름} 동기화 시작...")
                self.단계_알림(당근매물번호, f"{현재_단계}/{총_단계}단계: {항목이름} 동기화 중")
                실행함수()

            # [2026-11-05 추가 — 사용자 승낙, 매물 3639847] 저장 전에 "기타인데 항목명이 빈" 관리비 포함 체크를 풀어 저장이 막히지 않게 한다.
            self.관리비포함_기타_빈항목_해제(당근매물번호)

            # 매물 수정 완료 버튼 최종 제출
            현재_단계 += 1
            print(f"   [🔎 디버그 - {당근매물번호}] {현재_단계}/{총_단계}단계: [매물 수정] 폼 저장 승인 단추 터치...")
            self.단계_알림(당근매물번호, f"{현재_단계}/{총_단계}단계: 수정 폼 저장 중")
            try:
                수정완료_버튼 = self.브라우저.find_element(By.XPATH, "//button[text()='매물 수정' or contains(text(), '수정 완료') or text()='수정']")
                self.브라우저.execute_script("arguments[0].click();", 수정완료_버튼)
            except:
                print(f"   [⚠️ 버튼 유실 - {당근매물번호}] 수정 완료 저장 단추 가닥을 잡지 못해 백업 뒤로가기 우회")
                self._직전_실패사유 = "수정 폼의 저장 버튼('매물 수정')을 화면에서 찾지 못함"
                self.브라우저.back()
                return False
            self.조치_기록(당근매물번호, '수정폼저장', '가격동기화')

            # 비동기 저장 통신 및 메인 대시보드 리스트 목록 조회 화면 복귀 대기
            # [2026-11-05 추가 — 사용자 승낙, 매물 3639847] 저장이 막혀 목록으로 못 돌아오면(실제 화면에서 "기타 관리비 항목명은 필수 항목입니다"
            # 같은 빨간 문구가 폼에 남아 있었음) 그냥 시간 초과로 끝내지 않고 화면에 남은 오류 문구를 읽어 실패 사유로 남긴다.
            # [검토했다가 버린 방법] 막힌 칸(예: '기타' 체크)을 프로그램이 대신 고쳐 다시 저장하는 방식 — 당근 폼의 다른 칸을 임의로 바꾸는
            # 일이라 보류하고, 사람이 사유를 보고 판단하게 한다(같은 오류가 다른 매물에서도 나는지 먼저 알아야 함).
            try:
                WebDriverWait(self.브라우저, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "form input[placeholder*='지번']"))
                )
            except TimeoutException:
                화면오류_문구목록 = self._화면_입력오류_문구_수집()
                if 화면오류_문구목록:
                    print(f"   [❌ 저장 막힘 - {당근매물번호}] 수정 폼에 남은 오류: {' / '.join(화면오류_문구목록)}")
                    self._직전_실패사유 = "당근 수정 폼 저장이 막힘 — 화면의 오류 문구: " + ' / '.join(화면오류_문구목록)
                raise
            time.sleep(1.5)

            # 재조회 및 상태값 정밀 상호 교차 사후 검속 보정 벨트 가동
            현재_단계 += 1
            print(f"   [🔎 디버그 - {당근매물번호}] {현재_단계}/{총_단계}단계: 매물 락 해제 및 반전 제어를 위한 검색어 재입력...")
            self.단계_알림(당근매물번호, f"{현재_단계}/{총_단계}단계: 상태 확인 및 반영 중")
            당근매물번호_검색창_입력(self.브라우저, 당근매물번호)
            
            if self.검색결과_목록개수_확인(당근매물번호) == 1:
                새_매물_행 = self.브라우저.find_element(By.CSS_SELECTOR, "div.flex.w-full.cursor-pointer.items-center.border-b")
                현재_상태 = self.매물상태_확인(새_매물_행, 당근매물번호)
                DB_상태 = self.데이터베이스_매물상태_조회(당근매물번호)
                
                print(f"   [🔎 상태 교차 분석 - {당근매물번호}] 당근화면표시: '{현재_상태}' ↔️ DB원본진행: '{DB_상태}'")
                # [2026-10-22 추가] 아래 시나리오 A/C(되살리기)의 실제 결과 — None=되살리기 안 함, True/False=다시 읽어 확인한 결과
                노출복구_성공 = None
                일부러_멈춤_처리 = False   # 시나리오 A(거래완료 되돌리기 보류)·C(반복 해제 보류)로 일부러 안 한 경우 — 아래 성공 집계에서 빼기 위함
                # 시나리오 C 앞의 반복 해제 보류 판정에만 쓴다 — 숨김 + 중개요청일 때만 DB를 조회한다.
                최근_해제_횟수 = self.최근_숨김해제_성공_횟수(당근매물번호) if (DB_상태 == "중개요청" and 현재_상태 == "숨김") else 0

                # 🔄 [시나리오 A] DB는 활성 중개요청인데 당근은 거래완료일 때 ➡️ 자동으로 되돌리지 않고 직원 확인으로 넘긴다
                # [2026-10-22 변경 — 사용자 승낙] 예전엔 여기서 더보기 → '판매중으로 변경'을 눌러 되살렸다. 그런데 당근 알림함 원문으로
                # "매물이 다른 중개소에서 거래 완료된 매물과 일치하여 자동 거래 완료 처리"라는 당근 자체 처리가 확인됐다(사용자 캡처) —
                # 실제로 거래가 끝난 매물일 수 있는데 우리 DB만 중개요청으로 남아 있는 것이다(본섭 관측: 우리 조치 없는 판매중→거래완료
                # 10건 중 3건이 DB 중개요청). 거래완료를 직원이 앱에서 했는지 당근이 했는지 우리 기록으로는 구분할 수 없고, 끝난 거래를
                # 다시 노출하는 쪽이 더 위험해서, 버튼을 누르지 않고 사유만 남긴다. 직접 바꿀 땐 더보기 메뉴가 @data-state가 아니라
                # 값 없는 @data-open으로 열림을 표시한다는 점(2026-09-10 실측, 아래 시나리오 B와 같음)을 참고할 것.
                if DB_상태 == "중개요청" and 현재_상태 == "거래완료":
                    print(f"   [⏸️ 되돌리기 보류 - {당근매물번호}] 당근 '거래완료' ↔ DB '중개요청' — 자동 '판매중으로 변경' 하지 않음")
                    일부러_멈춤_처리 = True
                    노출복구_성공 = self.노출복구_실패_기록(당근매물번호, '판매중으로변경보류',
                        "당근에서 거래완료 상태입니다 — 다른 중개소에서 거래 완료된 같은 매물과 일치해 당근이 자동 처리했을 수 있어 "
                        "자동으로 되돌리지 않았습니다. 실제 거래 여부를 확인한 뒤 당근에서 직접 판매중으로 바꾸거나 프로중개인 매물 상태를 정리해주세요", 일부러_멈춤=True)

                # 🔒 [시나리오 B] DB는 이미 완료/종결인데 당근은 살아 숨 쉴 때 ➡️ 숨기기 예방 가드 작전
                elif DB_상태 != "중개요청" and 현재_상태 == "판매중":
                    print(f"   [🔒 상태반전 은닉 - {당근매물번호}] DB 종결 매물 당근 과노출 포착 ➡️ 표준 명찰 더보기 클릭")
                    더보기_버튼 = 새_매물_행.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
                    try: 더보기_버튼.click()
                    except: self.브라우저.execute_script("arguments[0].click();", 더보기_버튼)
                    time.sleep(0.8)

                    # [2026-09-10 수정 — 실사용 중 재현된 버그] 이 더보기 메뉴는 @data-state='open'이
                    # 아니라 값 없는 boolean 속성 @data-open으로 열림을 표시한다(실측 확인 — outerHTML에
                    # data-state는 아예 없고 data-open=""만 있었음). 예전 시나리오 A(판매중으로 변경)와 이 자리가
                    # 같은 이유로 매번 조용히 실패했다 — util/property_utils.py의 다른 다이얼로그/메뉴와 같은 방식으로 맞춘다.
                    변경_옵션 = WebDriverWait(self.브라우저, 3).until(
                        EC.element_to_be_clickable((By.XPATH, "//div[@role='menu' and (@data-state='open' or @data-open)]//*[text()='숨기기']"))
                    )
                    self.브라우저.execute_script("arguments[0].click();", 변경_옵션)
                    time.sleep(0.5)
                    확인창클릭(self.브라우저, 선택='확인', timeout=1, unattended=self.unattended)
                    print(f"   [✅ 상태은닉 마감 - {당근매물번호}] '숨기기' 락 격파 및 은닉 트랙 전송 완수 V")
                    self.조치_기록(당근매물번호, '숨기기', 'DB종결 매물의 당근 과노출 정리')
                    time.sleep(1.0)

                # 🔓 [시나리오 C, 2026-09-06 추가] DB는 활성 중개요청인데 당근이 '숨김'일 때 ➡️ 판매중 구출 작전
                # 실사용 중 새홈 458090(당근 3702955)이 살아있는 매물인데도 '숨김' 상태로 방치되는
                # 것을 발견했다 — 이 함수엔 '거래완료'→구출(시나리오 A), '판매중'→은닉(시나리오 B)만
                # 있고 '숨김'→구출 분기가 아예 없었던 게 원인이다. '숨김' 해제는 '거래완료'와 달리
                # 더보기 메뉴 없이 행에 바로 보이는 "숨기기 해제" 버튼 하나로 끝난다(실측 확인).
                # 이 지점은 이미 위 동기화 항목들(가격 등)을 DB 최신값으로 반영해 수정 폼을 저장한
                # 뒤이므로, 해제되는 순간 최신 정보가 광고된다(사용자 요구사항).
                # [2026-10-22 추가 — 사용자 승낙] 최근 해제했는데 또 숨김인 매물은 반복 해제하지 않는다(당근_재숨김_판정_일수 주석 참고) —
                # 매번 해제→성공 기록→광고기간 30일 갱신을 되풀이해 프로중개인은 진행중, 당근은 숨김으로 어긋나 있었다.
                elif DB_상태 == "중개요청" and 현재_상태 == "숨김" and 최근_해제_횟수 > 0:
                    print(f"   [⏸️ 해제 보류 - {당근매물번호}] 최근 {당근_재숨김_판정_일수}일 안에 해제 {최근_해제_횟수}번 했는데 또 숨김 — 반복 해제하지 않음")
                    일부러_멈춤_처리 = True
                    노출복구_성공 = self.노출복구_실패_기록(당근매물번호, '숨기기해제보류',
                        f"최근 {당근_재숨김_판정_일수}일 안에 숨기기 해제를 {최근_해제_횟수}번 했지만 당근이 다시 숨겼습니다 — 같은 방법을 반복하지 않고 "
                        "멈췄습니다. 당근 알림함 '부동산 게시글 검수'에서 사유를 확인해주세요(재등록이 필요할 수 있음)", 일부러_멈춤=True)

                elif DB_상태 == "중개요청" and 현재_상태 == "숨김":
                    print(f"   [🔓 상태반전 활성화 - {당근매물번호}] '숨김' 상태 포착 ➡️ '숨기기 해제' 버튼 클릭")
                    숨기기해제_버튼 = 새_매물_행.find_element(By.XPATH, ".//button[normalize-space(text())='숨기기 해제']")
                    self.브라우저.execute_script("arguments[0].click();", 숨기기해제_버튼)
                    time.sleep(1.0)
                    # [2026-09-23 추가 — 실사용 라이브 테스트로 확인] 사진 미등록 매물은 '숨기기 해제'
                    # 클릭 직후 당근이 자체적으로 '사진을 추가해 주세요' 팝업을 띄운다. 이걸 감지하지
                    # 못하고 그냥 넘어가면 팝업 배경(backdrop)이 남아 다음 매물부터 전부 [수정] 버튼
                    # 클릭이 막히는 연쇄 실패로 이어진다(실제 재현: 3번째 매물부터 이후 전부 실패).
                    # property_utils.py의 당근_끌어올리기_마스터_통합엔진()이 이미 쓰던 탈출 로직을
                    # 공용 함수로 뽑아 재사용 — 고칠 땐 그쪽 정의부도 함께 확인할 것.
                    사진팝업_감지 = 당근_사진필수팝업_감지시_게시글수정_탈출(self.브라우저, 당근매물번호)
                    # [2026-10-22 수정 — 사용자 승낙] 예전엔 여기서 바로 "해제 완수"로 기록했다 — 사진 창이 떠서 노출이 막혀도, 당근이
                    # 해제를 받아주지 않아도 성공으로 세고 광고기간을 30일로 잡았다(관측: 해제 39건 중 24건이 곧바로 숨김, 사진 없는
                    # 매물은 12건 중 0건 유지). 이제 목록에서 다시 읽어 판매중일 때만 성공으로 기록하고, 아니면 사유(사진 필요 등)를 남긴다.
                    노출복구_성공 = self.노출복구_결과_기록(당근매물번호, '숨기기해제', '숨김→판매중',
                                                    self.노출복구_결과_확인(당근매물번호), 사진팝업_감지)

                # 🎯 [2026-09-14 근본수정 — 사용자 지시] 시나리오 A(거래완료→구출)/C(숨김→구출) 중
                # 어느 경로를 거쳤든, 노출이 끊겼던 상태(숨김/거래완료)에서 DB 목표대로 판매중으로
                # 복귀했다면 광고기간을 갱신한다. 시나리오별로 갱신 호출을 각각 심으면(땜질) 나중에
                # 복귀 경로가 하나 더 생길 때 또 빠뜨릴 수 있어서, "복귀 전 상태 + DB 목표상태"
                # 조합 하나로 판정을 통일했다(끌어올리기_실행의 RESCUE_BUMP_SUCCESS와 동일한 개념).
                # 시나리오 B(판매중→숨김, 반대 방향)는 이 조건에 해당하지 않아 자연히 제외된다.
                # 새홈 112561(당근 3653090) 사례 — 시나리오 C로 '숨기기 해제'는 성공했지만 광고기간이
                # 갱신되지 않던 버그의 원인이 이 호출 누락이었다.
                # [2026-10-22 수정 — 사용자 승낙] "복귀 전 상태 + DB 목표상태"만 보던 조건에 "실제로 판매중이 된 것이 확인됨"을 더한다 —
                # 되살리기가 안 먹힌 매물에 광고기간을 30일로 잡으면 프로중개인은 진행중, 당근은 숨김으로 어긋났다.
                if 현재_상태 in ("숨김", "거래완료") and DB_상태 == "중개요청" and 노출복구_성공 is True:
                    self.데이터베이스_광고시작종료일_최신화(당근매물번호, '구출', 발견_시점_상태=현재_상태)
                # 가격 등 동기화(폼 저장)는 됐더라도 이번 처리의 목적(노출 복구)이 안 됐으면 실패로 센다 — 연장 결과에 미완료로 드러나게.
                if 노출복구_성공 is False:
                    return False
                if 일부러_멈춤_처리:
                    return None   # 건너뜀_개수는 노출복구_실패_기록()이 이미 올렸다 — 성공(수정업데이트_성공_개수)으로 세지 않는다

            print(f"   [✅ 성공 - {당근매물번호}] 수정방식 데이터 동기화 및 상태 교정 대마감")
            self.수정업데이트_성공_개수 += 1
            return True
        except Exception as 오류:
            print(f"   [❌ 오류 - {당근매물번호}] 수정방식 업데이트 고도화 시퀀스 도중 최종 실패: {오류}")
            # 위에서 화면의 오류 문구로 더 구체적인 사유를 이미 남겼으면 그걸 덮어쓰지 않는다
            if not self._직전_실패사유:
                self._직전_실패사유 = f"'{self._마지막_단계_메시지}' 중 {self._예외_요약(오류)}"
            # [2026-09-23 추가] 위 어느 단계(수정폼 진입/저장, 사진팝업 탈출 등)에서 실패했든 화면이
            # 수정폼이나 잔여 팝업에 멈춰있을 수 있다 — 정리하지 않고 다음 매물로 넘어가면 그 배경이
            # 다음 매물의 [수정] 버튼 클릭까지 막는 연쇄 실패로 이어진다(property_utils.py의
            # _검색화면으로_복귀류 복구와 동일한 원리).
            try:
                self.브라우저.get('https://realty.daangn.com/ceo/home')
                WebDriverWait(self.브라우저, 10).until(
                    EC.presence_of_element_located((By.XPATH, "//form//input[contains(@placeholder, '지번')]"))
                )
            except Exception as 복구_오류:
                print(f"   [❌ 목록화면 복귀 실패 - {당근매물번호}] 다음 매물도 연쇄 실패할 수 있습니다: {복구_오류}")
            return False

    def 가격_동기화_실행(self, 당근매물번호, DB_유효_가격목록):
        """ DB 최신 가격 스펙을 당근 수정폼의 거래유형 체크박스·금액 입력창에 반영 (daangn.py 가격 입력 알고리즘 이식) """
        target_types = [x['종류'] for x in DB_유효_가격목록]
        print(f"   [🔎 가격 동기화 - {당근매물번호}] 수정 페이지 내 거래방식 가격셋({target_types}) 매핑 시작...")

        # daangn.py 가격 입력 알고리즘을 이식하여 기존 체크박스 유무에 따른 동적 가상 토글 제어 가동
        전체_유형 = ["매매", "전세", "월세", "단기"]
        for t_name in 전체_유형:
            try:
                cb_xpath = f"//span[contains(@class, 'seed-checkbox__label') and text()='{t_name}']/parent::label"
                cb_label = self.브라우저.find_element(By.XPATH, cb_xpath)
                is_checked = cb_label.get_attribute("data-checked") is not None
                should_be_checked = t_name in target_types

                if should_be_checked != is_checked:
                    self.브라우저.execute_script("arguments[0].click();", cb_label)
                    time.sleep(0.2)
            except:
                pass

        time.sleep(0.4) # 입력창 가로 확장 버퍼 마진

        # 활성화된 입력창 영역에 리액트 가상돔 강제 주입 엔진으로 정밀 숫자 기입
        for item in DB_유효_가격목록:
            t_name = item["종류"]
            try:
                if t_name == "매매":
                    el = self.브라우저.find_element(By.XPATH, "//span[@class='t4-bold text-fg-neutral' and text()='매매']/following::input[@type='number'][1]")
                    self.리액트_입력창_값_강제주입(el, str(item["매매가"]))
                elif t_name == "전세":
                    el = self.브라우저.find_element(By.XPATH, "//span[@class='t4-bold text-fg-neutral' and text()='전세']/following::input[@type='number'][1]")
                    self.리액트_입력창_값_강제주입(el, str(item["보증금"]))
                elif t_name == "월세" or t_name == "단기":
                    el_dep = self.브라우저.find_element(By.XPATH, f"//span[@class='t4-bold text-fg-neutral' and text()='{t_name}']/following::input[@type='number'][1]")
                    el_rent = self.브라우저.find_element(By.XPATH, f"//span[@class='t4-bold text-fg-neutral' and text()='{t_name}']/following::input[@type='number'][2]")
                    self.리액트_입력창_값_강제주입(el_dep, str(item["보증금"]))
                    self.리액트_입력창_값_강제주입(el_rent, str(item["월세"]))
                print(f"   [✍️ 양식 수정수행 - {당근매물번호}] [{t_name}] 가격 세부 수치 금액 동기화 주입 완료")
            except Exception as 가격오류:
                print(f"   [❌ 가격 입력 누락 - {당근매물번호}] {t_name} 금액창 컴포넌트 타격 실패: {가격오류}")

    def 비공개_완료처리_실행(self, 매물_행_객체, 당근매물번호):
        """ 점 세개(...) 메뉴를 클릭하여 해당 매물을 비공개(광고 종료/숨기기) 처리 """
        try:
            print(f"   [🔎 디버그 - {당근매물번호}] 우측 관리탭 점 세개(...) 제어 버튼 탐색 중...")
            # [버그 수정 - 2026-09-23] 당근 UI 라이브러리가 업데이트되면서 버튼 id가
            # "radix-:r4c:" 형태에서 React 자체 useId 형태인 "_r_4c_"로 바뀌어 id 문자열에
            # "radix-"가 더는 없다(나스 실행 로그 + 실제 로그인 화면 DOM 실측으로 확인:
            # id="_r_4c_", aria-haspopup="menu"). id 포맷에 의존하지 않도록 이 버튼이 실제로
            # 갖는 의미론적 속성(드롭다운 메뉴를 여는 버튼)인 aria-haspopup="menu"로 대체한다 —
            # 이 속성은 UI 라이브러리가 또 바뀌어도(id 생성 방식과 무관하게) 유지될 가능성이 높다.
            더보기_버튼 = 매물_행_객체.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
            # [버그 수정 - 2026-09-23] 남아있는 안내 팝업 등 다른 배경(backdrop)이 이 버튼을
            # 가로채면 일반 click()이 ElementClickInterceptedException으로 죽는다(실측 확인) —
            # 자바스크립트 강제클릭을 폴백으로 둔다.
            try:
                더보기_버튼.click()
            except Exception:
                self.브라우저.execute_script("arguments[0].click();", 더보기_버튼)
            time.sleep(0.6)
            
            print(f"   [🔎 디버그 - {당근매물번호}] 하부 레이어 팝업 메뉴 노출 감지. 종료/숨기기 탭 저격 중...")
            # [버그 수정 - 2026-10-08] 메뉴 글자(span)를 직접 클릭하면 ElementClickInterceptedException이 난다 —
            # 실제 화면에서 확인: 이 글자 위치의 최상단 요소는 span이 아니라 바깥 div[role=menuitem]이라
            # 클릭을 그 div가 받는다(거래완료 상태의 4414573 비공개가 이 사유로 실패). 클릭 대상을 글자를
            # 감싼 menuitem div로 잡는다. 문구는 부분 일치가 아니라 정확 일치로 본다 — 부분 일치는 이미 숨김
            # 매물의 '숨기기 해제'와도 맞아 엉뚱한 항목을 누를 수 있다(위 이미 숨김 건너뜀 처리와 별개의 안전장치).
            비공개_메뉴_선택 = WebDriverWait(self.브라우저, 3).until(
                EC.element_to_be_clickable((By.XPATH, "//div[@role='menuitem'][normalize-space(.)='숨기기' or normalize-space(.)='종료']"))
            )
            try:
                비공개_메뉴_선택.click()
            except Exception:
                # 클릭이 가로채이면(안내 팝업 등) 자바스크립트 클릭으로 한 번 더 시도한다(위 점세개 버튼과 같은 폴백).
                self.브라우저.execute_script("arguments[0].click();", 비공개_메뉴_선택)
            time.sleep(1.2)
            
            print(f"   [✅ 성공 - {당근매물번호}] 거래완료 비공개 전환 마감")
            self.조치_기록(당근매물번호, '비공개처리', '거래완료 매물 종료/숨기기')
            return True
        except Exception as 오류:
            print(f"   [❌ 오류 - {당근매물번호}] 점 세개 레이어 팝업 제어 중 비공개 실패: {오류}")
            return False


    def 업데이트_프로세스_총괄(self):
        """ 당근 매물 최신화 프로세스 총괄 컨트롤러 """
        당근_업데이트_목록 = self.데이터.get('당근_업데이트목록', []) 
        총_작업량 = len(당근_업데이트_목록)
        
        print(f"[🔎 디버그] 당근 업데이트 대상 데이터셋 목록: {당근_업데이트_목록}")
        if 총_작업량 == 0:
            print("[🔎 디버그] 당근부동산 최신화 업데이트 대상 매물이 없어 프로세스를 스킵합니다.")
            return

        for 현재_인덱스, 당근매물번호 in enumerate(당근_업데이트_목록, 1):
            # [처리결과 가시화] 이 매물 하나를 처리하다 예상 못한 예외(타임아웃/DOM 변경 등)가 나면
            # 예전에는 그 예외가 for문 밖으로 그대로 튀어나가 남은 매물 전부를 처리하지 못한 채
            # 루프 자체가 중단됐다 — 그마저도 사용자에게는 그냥 "완료된 개수가 적다"로만 보였다.
            # 이 매물 하나만 실패로 세고 다음 매물로 계속 진행하도록 try/except로 감싼다.
            try:
                print(f"\n👉 [당근업데이트 사이클 {현재_인덱스}/{총_작업량}] 당근매물번호 {당근매물번호} 처리 시작")
                # 최상단알림창(f"\n👉 [당근업데이트 사이클 {현재_인덱스}/{총_작업량}] 당근매물번호 {당근매물번호} 처리 시작")

                # [2026-09-10 추가 — 사용자 요청 "진행 단계도 알 수 있게"] 지금 몇 번째/총 몇 건인지를
                # 인스턴스에 저장해둔다 — 수정방식_업데이트_실행()이 내부 단계마다(동기화 항목 수에 따라
                # 가변) 진행 알림을 보낼 때 이 매물이 전체 목록의 몇 번째인지 몰라도 되게 하기 위함
                # (단계_알림() 참고).
                self._진행_인덱스 = 현재_인덱스
                self._진행_총량 = 총_작업량
                self._직전_실패사유 = ''   # 앞 매물의 사유가 이 매물로 새어 들어가지 않게 매물마다 비운다

                # 🔥 [가로채기 출력 실행] 번호를 잡자마자 크롬 제어 전에 DB 전체 레코드를 가로 한 줄로 먼저 뿜어냅니다.
                self.데이터베이스_전체_정보_출력(당근매물번호)

                # 🎯 [수치 교정] 현재 작업 중인 녀석을 제외한 '진짜 완료된 개수'만 프로그레스바에 반영하고 문구를 '처리 중'으로 변경합니다.
                self.단계_알림(당근매물번호, f"🔄 당근 업데이트 진행 중... ({현재_인덱스}/{총_작업량}번째 매물 처리 중) | 건너뜀: {self.건너뜀_개수}개")

                # [2026-11-22] 예전엔 여기서 검색창 입력의 반환값을 안 보고, 줄 수만 확인한 뒤 첫 줄을 그대로 눌렀다 — 화면_정리_후_대상매물_검색() 설명 참고.
                검색상태, 검색실패사유 = self.화면_정리_후_대상매물_검색(당근매물번호)
                if 검색상태 == '실패':
                    self.오류_개수 += 1
                    print(f"   [❌ 처리 실패 - {당근매물번호}] 대상 매물을 화면에서 확인하지 못해 아무것도 누르지 않고 건너뜁니다: {검색실패사유}")
                    self.처리실패_기록(당근매물번호, f"대상 매물 검색 확인 실패 — {검색실패사유}")
                    continue

                if self.검색결과_목록개수_확인(당근매물번호) != 1:
                    print(f"   [⚠️ 경고 - {당근매물번호}] 검색된 행이 고정 1개가 아니므로 안전을 위해 스킵합니다.")
                    self.건너뜀_개수 += 1
                    self.연장결과_기록(당근매물번호, '건너뜀', '당근 검색 결과가 1건이 아니라 엉뚱한 매물을 건드리지 않으려고 손대지 않음')
                    continue

                매물_행 = self.브라우저.find_element(By.CSS_SELECTOR, "div.flex.w-full.cursor-pointer.items-center.border-b")

                # 🎯 [순서 교체] 상태를 체크하기 전에 날짜와 끌올 버튼 활성화 여부를 먼저 계측합니다.
                날짜_텍스트, 끌올_버튼_존재여부 = self.날짜및_끌어올리기_가능여부_확인(매물_행, 당근매물번호)
                현재_상태 = self.매물상태_확인(매물_행, 당근매물번호)

                # 🔥 [가드 확장 완료] 사장님 지침 반영: '거래완료' 명찰을 단 매물도 스킵 대상에서 전격 제외시켜 통과시킵니다!
                if 현재_상태 not in ["숨김", "미노출", "판매중", "거래완료"]:
                    print(f"   [⚠️ 경고 - {당근매물번호}] 수집 대상 외 상태('{현재_상태}')이므로 스킵합니다.")
                    self.건너뜀_개수 += 1
                    self.연장결과_기록(당근매물번호, '건너뜀', f"당근 화면의 상태가 '{현재_상태}'라 처리 대상이 아님")
                    continue

                # [2026-09-10 수정 — 상태보정을 끌어올리기보다 항상 먼저 판단] 끌어올리기_실행()은
                # DB_상태를 전혀 보지 않는다. 그래서 예전 순서(끌올버튼 유무만으로 분기)대로면, DB는
                # 이미 종결됐는데 당근엔 아직 '판매중'으로 남아 끌올버튼까지 떠 있는 매물을 숨기는 대신
                # 오히려 다시 끌어올려버리는 사고가 났다. 이제 DB 상태를 먼저 조회해서 당근 표시상태와
                # 어긋나는지부터 판정하고, 어긋나면 끌올버튼이 있어도 무조건 상태보정(시나리오 A/B/C,
                # 수정방식_업데이트_실행 내부)을 먼저 실행한다.
                DB_상태 = self.데이터베이스_매물상태_조회(당근매물번호)
                상태_일치 = (DB_상태 == "중개요청" and 현재_상태 == "판매중") or \
                           (DB_상태 != "중개요청" and 현재_상태 in ["숨김", "미노출", "거래완료"])

                if 상태_일치 and 현재_상태 == "판매중" and not 끌올_버튼_존재여부:
                    # 이미 정상 노출 중이고 끌올도 지금은 불가능(쿨타임 등) — 손댈 것이 없어 스킵
                    print(f"   [⚠️ 경고 - {당근매물번호}] 이미 정상 상태이며 끌올 쿨타임이 안 지나 스킵합니다.")
                    self.건너뜀_개수 += 1
                    self.연장결과_기록(당근매물번호, '건너뜀', f"이미 판매중으로 정상 노출 중이고 끌어올리기 쿨타임이 안 지나 손대지 않음(당근 표시: {날짜_텍스트})")
                    continue

                작업_성공_여부 = False
                처리_시도함 = not 상태_일치 or 끌올_버튼_존재여부
                if not 상태_일치:
                    print(f"   [🔎 판정 - {당근매물번호}] DB↔당근 상태 불일치(DB:{DB_상태} / 당근:{현재_상태}) → 상태보정 우선 실행")
                    작업_성공_여부 = self.수정방식_업데이트_실행(매물_행, 당근매물번호)
                elif 끌올_버튼_존재여부:
                    print("끌올버튼 있음")
                    # 🎯 [전달 파이프 연동] 목록에서 수집한 '현재_상태' 인자값을 마스터 일꾼 함수에 함께 주입합니다.
                    작업_성공_여부 = self.끌어올리기_실행(매물_행, 당근매물번호, 현재_상태)
                else:
                    # 상태는 이미 일치하지만(예: DB도 종결, 당근도 거래완료/숨김) 끌올 대상도 아닌 경우 —
                    # 노출되지 않을 매물이라 정보 동기화(가격 등)를 시도할 실익이 없어 그대로 둔다.
                    print(f"   [⚠️ 경고 - {당근매물번호}] 이미 노출되지 않는 상태로 DB와 일치해 처리를 건너뜁니다.")
                    self.건너뜀_개수 += 1
                    self.연장결과_기록(당근매물번호, '건너뜀', f"프로중개인도 당근도 노출하지 않는 상태(당근: {현재_상태})로 일치해 손대지 않음")

                # 오늘 본 그대로 한 줄 남긴다 — 쿨타임이 언제 바뀌는지, 방치 시 언제 노출이 끊기는지는
                # 매일 쌓아야만 알 수 있다(끌올관측_기록 주석 참고). 기록 실패는 본작업을 막지 않는다.
                self.끌올관측_기록(당근매물번호, 현재_상태, 날짜_텍스트)

                # pyautogui.alert("이상유무확인")
                # [처리결과 가시화] 끌어올리기_실행()은 이제 True(성공)/False(실패)뿐 아니라
                # None(쿨타임이라 아무 조치도 안 해 이미 자체적으로 건너뜀_개수에 집계함)도 반환할
                # 수 있다 — is True/is False로 명시 비교해야 None이 실수로 실패 쪽에 섞이지 않는다.
                if 작업_성공_여부 is True:
                    self.최종완료_개수 += 1
                    self.연장결과_기록(당근매물번호, '성공', ('당근 상태를 프로중개인에 맞춰 보정함(수정 방식)' if not 상태_일치 else '끌어올리기 완료'))
                elif 작업_성공_여부 is False and 처리_시도함:
                    # [처리결과 가시화] 수정방식_업데이트_실행()/끌어올리기_실행()이 예외 없이 그냥
                    # False를 반환한 경우(내부에서 이미 실패 사유를 print함) — 예전엔 이 경우
                    # 성공/건너뜀/실패 어디에도 안 잡히고 조용히 사라졌다.
                    self.오류_개수 += 1
                    print(f"   [❌ 처리 실패 - {당근매물번호}] 상태보정/끌어올리기 처리가 실패를 반환해 이 매물은 미완료로 남았습니다.")
                    # 노출 복구 실패(시나리오 A/C)는 이미 노출복구_실패_목록에 사유가 실려 있어 중복으로 싣지 않는다.
                    if not any(x['당근번호'] == str(당근매물번호) for x in self.노출복구_실패_목록):
                        self.처리실패_기록(당근매물번호, self._직전_실패사유 or
                                      ("끌어올리기 처리가 실패로 끝남 — 사유는 담당자 PC의 로컬도우미 콘솔 로그 확인 필요" if 상태_일치
                                       else "상태 보정 처리가 실패로 끝남 — 사유는 담당자 PC의 로컬도우미 콘솔 로그 확인 필요"))
            except Exception as 예외:
                self.오류_개수 += 1
                print(f"   [❌ 처리 실패 - {당근매물번호}] 예상치 못한 예외로 이 매물을 건너뜁니다: {예외}")
                self.처리실패_기록(당근매물번호, f"'{self._마지막_단계_메시지}' 중 {self._예외_요약(예외)}")
            finally:
                # [2026-12-04] 위 어느 길로 끝나도 매물마다 결과가 정확히 하나는 남게 한다 — 결과를 못 남긴 채 끝난 매물(예: 반환값이 None인데
                # 건너뜀도 못 남긴 새 분기)이 이력에서 "아무 일도 없던 것"처럼 사라지지 않도록, 빈칸을 '중단'으로 채운다(이미 있으면 그대로).
                self.연장결과_기록(당근매물번호, '중단', f"처리 결과가 기록되지 않고 끝남(마지막 단계: {getattr(self, '_마지막_단계_메시지', '') or '알 수 없음'})")
                # [2026-11-22] 이 매물이 성공·건너뜀·실패·예외 어떻게 끝났든 화면에 남은 팝업을 닫는다 — 안 닫힌 창이 다음 매물의 검색을 막아 연쇄 실패하던 근본 원인
                # (다음 매물 시작 때도 한 번 더 정리하지만, 마지막 매물 뒤나 이 작업 뒤에 이어지는 다른 작업이 깨끗한 화면을 받게 하려고 여기서도 닫는다). 정리 실패가 본작업을 막으면 안 된다.
                try:
                    당근_열린_팝업_모두_닫기(self.브라우저)
                except Exception as 정리_오류:
                    print(f"   [⚠️ 팝업 정리 실패 - {당근매물번호}] {정리_오류}")

    # [2026-11-12 신규 — 사용자 승낙, 493238 사례] 당근에서 숨김이 확인된 광고의 프로중개인 광고 기록(pr_externalad)을 "종료"로 정리한다.
    # 예전엔 이 워커가 당근에서만 숨기고 광고 기록은 그대로 둬서, 프로중개인 화면에는 종료일이 한참 남은 "광고중"으로 계속 보였다
    # (493238: 11/10 새벽에 당근 숨김 완료됐는데 광고 종료일 12/06·"통과 · 판매중"이 남음). 프로중개인 화면의 [숨기기] 버튼 경로
    # (obangtest core/lib/lib_external_ad.php::saveAdExposureOffResult)는 이미 이 정리를 하므로 같은 규칙을 따른다.
    # ⚠️ 동기화: 종료일 계산 규칙(어제로 정리, 이미 더 앞선 종료일이면 유지, 시작일이 더 늦으면 시작일)과 관리이력 문구("당근 광고숨김")는
    # 위 PHP 함수와 같아야 한다. 한쪽을 고치면 다른 쪽도 맞출 것.
    # 접속정보는 새로 적지 않고 auto.py::obang_data가 넘겨주는 DB연결 수단을 쓴다(삭제 경로와 같은 방식).
    # 검토했다가 버린 방법: PHP 엔드포인트를 호출해 그쪽 함수를 재사용 — 이 워커는 NAS에서 무인으로 돌고 PHP 세션·인증 없이 부를 입구가 없어
    # 새 엔드포인트를 만들어야 하는데, 이 워커가 pr_externalad를 직접 갱신하는 기존 방식(끌올 종료일 연장)과 맞지 않아 택하지 않았다.
    # 정리 실패가 본작업(다음 매물 처리)을 막으면 안 되므로 예외는 출력만 하고 삼킨다. 반복 실행해도 같은 결과(이미 종료면 건드리지 않음)다.
    def 광고기록_숨김으로_정리(self, 당근매물번호):
        연결생성 = self.데이터.get('DB연결')
        if 연결생성 is None:
            print(f"   [⚠️ 광고기록 정리 생략 - {당근매물번호}] DB 연결 수단이 없어 프로중개인 광고 기록을 고치지 못했습니다.")
            return
        연결고리 = None
        try:
            연결고리 = 연결생성()
            명령조수 = 연결고리.cursor()
            명령조수.execute(
                "SELECT ad_no, object_code_new, ad_start, ad_end FROM pr_externalad WHERE ad_code=%s AND ad_site='당근' AND ad_del='N' LIMIT 1",
                (str(당근매물번호),)
            )
            광고행 = 명령조수.fetchone()
            if not 광고행:
                print(f"   [⏭️ 광고기록 정리 건너뜀 - {당근매물번호}] 프로중개인에 연결된 당근 광고 기록이 없습니다.")
                return
            광고번호, 새홈번호, 시작일, 이전_종료일 = 광고행
            어제 = datetime.date.today() - datetime.timedelta(days=1)
            # 이미 어제 이전에 끝난 광고는 이미 종료로 보이므로 건드리지 않는다(매일 도는 실행에서 이력이 중복으로 쌓이지 않게)
            if 이전_종료일 and 이전_종료일 <= 어제:
                print(f"   [⏭️ 광고기록 정리 건너뜀 - {당근매물번호}] 광고 기록이 이미 종료({이전_종료일})로 되어 있습니다.")
                return
            새_종료일 = 어제
            if 시작일 and 시작일 > 새_종료일:
                새_종료일 = 시작일
            명령조수.execute(
                "UPDATE pr_externalad SET ad_end=%s, ad_udate=CURRENT_DATE, ad_utime=CURRENT_TIME WHERE ad_no=%s",
                (새_종료일, 광고번호)
            )
            명령조수.execute(
                "INSERT INTO pr_log (log_target, log_item, log_value, admin_id, log_wdate, log_wtime) VALUES ('object', %s, %s, 'SYSTEM', CURRENT_DATE, CURRENT_TIME)",
                (str(새홈번호), f"당근 광고숨김 — 자동업데이트가 거래완료 매물을 당근에서 숨김 · 광고 종료일 {새_종료일}로 정리")
            )
            연결고리.commit()
            print(f"   [💾 광고기록 정리 - {당근매물번호}] 프로중개인 광고 종료일 {이전_종료일} → {새_종료일} (매물 {새홈번호})")
        except Exception as 오류:
            print(f"   [⚠️ 광고기록 정리 실패 - {당근매물번호}] 당근에서는 숨겼지만 프로중개인 광고 기록은 못 고쳤습니다(무시하고 계속): {오류}")
        finally:
            if 연결고리:
                try: 연결고리.close()
                except Exception: pass

    def 거래완료_비공개_프로세스_총괄(self):
        """ 당근 완료 매물 비공개 처리 총괄 컨트롤러 """
        당근_완료_목록 = self.데이터.get('당근_거래완료목록', [])
        총_작업량 = len(당근_완료_목록)
        
        print(f"[🔎 디버그] 당근 비공개 처리 대상 데이터셋 목록: {당근_완료_목록}")
        if 총_작업량 == 0:
            print("[🔎 디버그] 당근부동산 비공개 처리 대상 매물이 없어 프로세스를 스킵합니다.")
            return

        for 현재_인덱스, 당근매물번호 in enumerate(당근_완료_목록, 1):
            try:
                print(f"\n👉 [당근비공개 사이클 {현재_인덱스}/{총_작업량}] 당근매물번호 {당근매물번호} 처리 시작")

                if self.진행상황_알림함수:
                    # 🎯 텍스트 가독성을 현재 처리 중인 순번으로 명확하게 일치시킵니다.
                    self.진행상황_알림함수(현재_인덱스 - 1, 총_작업량, f"🔒 당근 완료 매물 비공개 전환 중... ({현재_인덱스}/{총_작업량}번째 처리 중)", mode='indeterminate')

                당근매물번호_검색창_입력(self.브라우저, 당근매물번호)

                if self.검색결과_목록개수_확인(당근매물번호) == 1:
                    매물_행 = self.브라우저.find_element(By.CSS_SELECTOR, "div.flex.w-full.cursor-pointer.items-center.border-b")
                    # [버그 수정 - 2026-10-06] 이미 '숨김'인 매물은 점 세개 메뉴에 숨기기 항목이 없다
                    # (끌어올리기/집주인 인증 요청/게시글 복사/삭제만 있음 — 실제 화면으로 확인, 행에는
                    # 대신 '숨기기 해제' 버튼이 있다). 그대로 비공개를 시도하면 메뉴 항목을 못 찾아
                    # 목적이 이미 달성된 매물이 매번 '실패'로 집계되므로 실패가 아닌 건너뜀으로 센다.
                    if self.매물상태_확인(매물_행, 당근매물번호) == '숨김':
                        print(f"   [⏭️ 건너뜀 - {당근매물번호}] 이미 숨김(비공개) 상태라 별도 처리가 필요 없습니다.")
                        self.건너뜀_개수 += 1
                        # 당근은 이미 숨김이어도 프로중개인 광고 기록이 "광고중"으로 남아 있을 수 있다(숨김만 하고 기록은 안 고치던 때의 잔재)
                        self.광고기록_숨김으로_정리(당근매물번호)
                        continue
                    if self.비공개_완료처리_실행(매물_행, 당근매물번호):
                        self.비공개완료_성공_개수 += 1
                        # 클릭이 성공했다고 숨겨진 것은 아니므로 목록을 다시 읽어 '숨김'이 확인될 때만 광고 기록을 종료로 고친다
                        # (못 읽으면 기록은 그대로 두고, 다음 실행의 "이미 숨김" 분기에서 정리된다)
                        if self.노출복구_결과_확인(당근매물번호) == '숨김':
                            self.광고기록_숨김으로_정리(당근매물번호)
                        else:
                            print(f"   [⚠️ 광고기록 정리 보류 - {당근매물번호}] 숨김 상태를 다시 확인하지 못해 프로중개인 광고 기록은 건드리지 않았습니다.")
                    else:
                        # [처리결과 가시화] 비공개_완료처리_실행()이 예외 없이 False만 반환한 경우
                        # (내부에서 이미 실패 사유를 print함) — 예전엔 성공/건너뜀/실패 어디에도
                        # 안 잡히고 조용히 사라졌다.
                        self.오류_개수 += 1
                        print(f"   [❌ 처리 실패 - {당근매물번호}] 비공개 처리가 실패를 반환해 이 매물은 미완료로 남았습니다.")
                        self._거래완료삭제_실패.append({'당근번호': str(당근매물번호), '사유': '거래완료된 매물인데 당근에서 숨기기가 반영되지 않았습니다',
                                                    '조치': '당근 관리화면에서 해당 매물을 직접 숨기기 해 주세요'})
                else:
                    print(f"   [⚠️ 경고 - {당근매물번호}] 비공개 처리 대상 매물이 화면에 검색되지 않아 스킵합니다.")
                    self.건너뜀_개수 += 1
            except Exception as 예외:
                self.오류_개수 += 1
                print(f"   [❌ 처리 실패 - {당근매물번호}] 비공개 처리 중 예상치 못한 예외로 이 매물을 건너뜁니다: {예외}")
                self._거래완료삭제_실패.append({'당근번호': str(당근매물번호), '사유': '거래완료된 매물인데 당근에서 숨기는 중 오류가 났습니다',
                                            '조치': '당근 관리화면에서 해당 매물을 직접 숨기기 해 주세요'})

    def 사이트에서_삭제(self, 매물_행_객체, 당근매물번호):
        """
        당근 매물 하나를 사이트에서 삭제하는 동작만 한다(삭제 허용 판정은 호출부가 먼저 한다 — util/property_utils.py 머리말).
        점 세 개(...) 메뉴의 "삭제"(글자가 아니라 그 항목을 감싼 menuitem div를 클릭 — 비공개 클릭과 같은 이유, 위 비공개_완료처리_실행
        주석 참고)를 누르고, 뜨는 확인창에서 "삭제" 버튼을 누른다. 확인창이 예상한 모양이 아니면 아무것도 누르지 않고 실패로 돌려
        지우는 쪽으로 추측하지 않는다(확인창 구조는 처음 실제 삭제 때 확인된다).
        :return: (성공적으로 눌렀는지, 사유)
        """
        try:
            더보기_버튼 = 매물_행_객체.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
            try:
                더보기_버튼.click()
            except Exception:
                self.브라우저.execute_script("arguments[0].click();", 더보기_버튼)
            time.sleep(0.6)
            삭제_메뉴 = WebDriverWait(self.브라우저, 3).until(
                EC.element_to_be_clickable((By.XPATH, "//div[@role='menuitem'][normalize-space(.)='삭제']"))
            )
            try:
                삭제_메뉴.click()
            except Exception:
                self.브라우저.execute_script("arguments[0].click();", 삭제_메뉴)
            # [2026-11-03 시험용 매물(4913863)로 확인] 삭제 확인창은 role='alertdialog'이고 문구는 "정말 삭제할까요? 게시글을 삭제하면
            # 모든 데이터가 삭제되고 다시 볼 수 없어요."이며 버튼은 [삭제][취소] 둘이다(당근 삭제는 복구 불가). 사진 안내 팝업 같은 다른
            # 안내창이 먼저 잡혀 엉뚱한 버튼을 누르지 않도록 alertdialog만 보고, 문구에 '삭제'가 있는 창일 때만 진행한다.
            확인창 = WebDriverWait(self.브라우저, 4).until(
                EC.visibility_of_element_located((By.XPATH, "//*[@role='alertdialog']"))
            )
            확인창_문구 = (확인창.text or '').replace('\n', ' ')[:120]
            확인_버튼목록 = 확인창.find_elements(By.XPATH, ".//button[normalize-space(.)='삭제']") if '삭제' in 확인창_문구 else []
            if len(확인_버튼목록) != 1:
                # 예상한 확인창이 아니다 — 취소 쪽(닫기)으로만 빠져나오고 아무것도 지우지 않는다.
                try:
                    self.브라우저.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
                except Exception:
                    pass
                return False, f"삭제 확인창에서 '삭제' 버튼을 하나로 특정하지 못함(문구: {확인창_문구})"
            try:
                확인_버튼목록[0].click()
            except Exception:
                self.브라우저.execute_script("arguments[0].click();", 확인_버튼목록[0])
            time.sleep(1.5)
            return True, 확인창_문구
        except Exception as 오류:
            return False, f"{type(오류).__name__}: {str(오류)[:150]}"

    def 삭제_프로세스_총괄(self):
        """
        [2026-11-03 사용자 결정] 프로중개인에서 삭제된 매물을 당근에서도 삭제한다(복구는 고려하지 않음 — 원본은 프로중개인에 있다).
        대상은 auto.py::obang_data가 모은 '삭제매물' 중 당근 광고번호가 있는 것. 삭제는 되돌릴 수 없어서 매물마다 삭제 허용
        조건 4가지(util/property_utils.py 머리말)를 통과한 것만 지운다 — 당근 검색 결과가 정확히 1건일 때만(여러 건이면 어느 것인지
        모호해 보류), 그 카드의 주소(호실 포함)가 DB 주소와 같고, 그 광고번호를 쓰는 활성 매물이 DB에 없어야 한다.
        삭제 뒤에는 다시 검색해 사라졌는지 확인한다.
        """
        대상목록 = []
        for 항목 in (self.데이터.get('삭제매물') or []):
            for 당근코드 in (항목.get('당근코드목록') or []):
                if str(당근코드).strip():
                    대상목록.append((str(당근코드).strip(), 항목))
        if not 대상목록:
            return
        print(f"\n=== 당근 삭제 매물 정리 시작 ({len(대상목록)}건) ===")
        for 순번, (당근매물번호, 항목) in enumerate(대상목록, 1):
            새홈번호 = str(항목['object_code_new'])
            try:
                if self.진행상황_알림함수:
                    self.진행상황_알림함수(순번 - 1, len(대상목록), f"🗑️ 당근 삭제 매물 정리 중... ({순번}/{len(대상목록)}번째)", mode='indeterminate')
                당근매물번호_검색창_입력(self.브라우저, 당근매물번호)
                찾은개수 = self.검색결과_목록개수_확인(당근매물번호)
                if 찾은개수 == 0:
                    print(f"   [⏭️ 삭제 건너뜀 - {당근매물번호}] 당근에 이미 없음 — 삭제 목적은 달성된 상태입니다")
                    self.건너뜀_개수 += 1
                    continue
                if 찾은개수 != 1:
                    사유 = f"검색 결과가 {찾은개수}건이라 어느 매물인지 특정할 수 없음"
                    print(f"   [⏸️ 삭제 보류 - {당근매물번호}] {사유}")
                    삭제_기록_남기기('당근', 당근매물번호, 새홈번호, '', '', '삭제보류', 사유)
                    self.건너뜀_개수 += 1
                    continue
                매물_행 = self.브라우저.find_element(By.CSS_SELECTOR, "div.flex.w-full.cursor-pointer.items-center.border-b")
                행_문구 = (매물_행.text or '').replace('\n', ' ')
                # 카드 전체 문구를 사이트 주소로 넘긴다 — 판정 함수가 그 안에서 첫 동·지번과 호실을 읽는다.
                # DB 연결 수단은 auto.py::obang_data가 기존 연결에서 만들어 넘긴다(새 코드에 접속정보를 적지 않기 위함).
                허용, 사유 = 삭제_허용_판정(self.데이터.get('DB연결'), '당근', 당근매물번호, 새홈번호, 항목.get('주소'), 행_문구)
                if not 허용:
                    print(f"   [⏸️ 삭제 보류 - {당근매물번호}] {사유}")
                    삭제_기록_남기기('당근', 당근매물번호, 새홈번호, 행_문구[:150], '', '삭제보류', 사유)
                    self.건너뜀_개수 += 1
                    continue
                삭제_기록_남기기('당근', 당근매물번호, 새홈번호, 행_문구[:150], '', '삭제전')
                눌림, 눌림사유 = self.사이트에서_삭제(매물_행, 당근매물번호)
                if not 눌림:
                    self.오류_개수 += 1
                    print(f"   [❌ 삭제 처리 실패 - {당근매물번호}] {눌림사유}")
                    삭제_기록_남기기('당근', 당근매물번호, 새홈번호, 행_문구[:150], '', '삭제실패', 눌림사유)
                    self._거래완료삭제_실패.append({'당근번호': str(당근매물번호), '사유': '프로중개인에서 삭제된 매물인데 당근에서 삭제되지 않았습니다',
                                                '조치': '당근 관리화면에서 해당 매물을 직접 삭제해 주세요'})
                    continue
                당근매물번호_검색창_입력(self.브라우저, 당근매물번호)
                if self.검색결과_목록개수_확인(당근매물번호) == 0:
                    self.삭제완료_성공_개수 += 1
                    print(f"   [✅ 삭제 완료 - {당근매물번호}] {행_문구[:80]}")
                    삭제_기록_남기기('당근', 당근매물번호, 새홈번호, 행_문구[:150], '', '삭제완료', 눌림사유)
                else:
                    self.오류_개수 += 1
                    print(f"   [❌ 삭제 미반영 - {당근매물번호}] 삭제 확인창을 눌렀지만 삭제 뒤에도 검색됩니다")
                    삭제_기록_남기기('당근', 당근매물번호, 새홈번호, 행_문구[:150], '', '삭제실패', '삭제 뒤에도 검색됨')
                    self._거래완료삭제_실패.append({'당근번호': str(당근매물번호), '사유': '프로중개인에서 삭제된 매물인데 당근에서 삭제되지 않았습니다',
                                                '조치': '당근 관리화면에서 해당 매물을 직접 삭제해 주세요'})
            except Exception as 예외:
                self.오류_개수 += 1
                print(f"   [❌ 삭제 처리 실패 - {당근매물번호}] 예상치 못한 예외: {예외}")
                self._거래완료삭제_실패.append({'당근번호': str(당근매물번호), '사유': '프로중개인에서 삭제된 매물인데 당근에서 삭제 중 오류가 났습니다',
                                            '조치': '당근 관리화면에서 해당 매물을 직접 삭제해 주세요'})

    def run(self):
        """ 당근 일꾼 엔진 구동 제어 허브 """
        print("\n==================================================")
        print("▶ [당근부동산 일꾼] 자동화 제어 기동")
        print("==================================================")
        
        # 🔥 이식 완료: daangn.py의 주소 로드 및 실시간 세션 검증 프로세스 가동
        self.로그인확인_및_페이지로드_안정화()
        
        if self.모드 in ['all', 'update_only']:
            print("[🔎 디버그] 1단계: 당근 최신화 업데이트 프로세스 가동")
            self.업데이트_프로세스_총괄()
        # pyautogui.alert("비공개 프로세스 시작?")    
        if self.모드 in ['all', 'close_only']:
            print("\n[🔎 디버그] 2단계: 당근 거래완료 매물 비공개 일괄 처리 가동")
            self.거래완료_비공개_프로세스_총괄()
            # 프로중개인에서 삭제된 매물은 비공개가 아니라 삭제한다(2026-11-03 사용자 결정).
            self.삭제_프로세스_총괄()

        print("\n[🔎 디버그] 당근부동산 일꾼 할당 작업 최종 마감 완료.")

        # [2026-11-08] 사람이 직접 고쳐야 하는 매물을 한 목록으로 모은다. 업데이트 쪽은 노출 복구가 안 된 매물(사진이 없어 당근이
        # 노출을 막은 경우 등 — 사유 문장에 이미 고칠 곳이 들어 있다)만 담는다: 처리실패_목록의 일반 예외는 일시적 오류가 많아
        # 알림으로 보내면 소음이 되고 직원이 고칠 수 있는 것도 아니다.
        for 항목 in self._거래완료삭제_실패:
            self.조치필요_목록.append({'사이트': '당근', '외부번호': 항목['당근번호'], '구분': '거래완료삭제', '사유': 항목['사유'], '조치': 항목['조치']})
        for 항목 in self.노출복구_실패_목록:
            self.조치필요_목록.append({'사이트': '당근', '외부번호': 항목['당근번호'], '구분': '업데이트', '사유': 항목['사유'],
                                  '조치': '당근 관리화면에서 해당 매물을 확인해 주세요'})

        # [처리결과 무결성 검증] 이번에 실제로 순회한 매물 수와, 성공/비공개완료/건너뜀/실패로
        # 집계된 합계는 항상 정확히 같아야 한다(사용자 지침: "각 사이트마다 카운트된 것들의 합은
        # 항상 조회한 매물들의 숫자와 일치해야 한다"). 끌어올리기_성공_개수/수정업데이트_성공_개수/
        # 숨김해제_성공_개수는 최종완료_개수로 이미 집계된 같은 매물의 부가 지표일 뿐이라 제외한다.
        총대상 = 0
        if self.모드 in ['all', 'update_only']: 총대상 += len(self.데이터.get('당근_업데이트목록', []))
        if self.모드 in ['all', 'close_only']:
            총대상 += len(self.데이터.get('당근_거래완료목록', []))
            총대상 += sum(len([c for c in (x.get('당근코드목록') or []) if str(c).strip()]) for x in (self.데이터.get('삭제매물') or []))
        집계합계 = self.최종완료_개수 + self.비공개완료_성공_개수 + self.삭제완료_성공_개수 + self.건너뜀_개수 + self.오류_개수
        if 집계합계 != 총대상:
            print(f"   [🚨 집계 불일치 경고] 당근 총 대상 {총대상}건 vs 집계 합계 {집계합계}건 — 어딘가에서 매물이 결과 집계 없이 누락되고 있을 수 있습니다. 코드 점검이 필요합니다.")

        return (self.최종완료_개수, self.끌어올리기_성공_개수, self.수정업데이트_성공_개수, self.비공개완료_성공_개수, self.건너뜀_개수,
                self.숨김해제_성공_개수, self.오류_개수, self.삭제완료_성공_개수)