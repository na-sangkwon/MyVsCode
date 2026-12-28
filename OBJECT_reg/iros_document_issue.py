# repos_python/OBJECT_reg/iros_document_issue.py
# (2026-09-06 iros_address_lookup.py로 시작 → 2026-09-07 등기부등본 "발급"까지 확장하며 이 이름으로
#  변경 — 처음엔 "주소만 조회"하는 좁은 범위였지만, 지금은 결제·열람·다운로드까지 다루므로 파일명도
#  실제 범위(등기부등본 "발급")에 맞춰 넓혔다. 함수는 새로 창작하지 않고 전부 크롬확장
#  (chrome_extension/iros_autofill/content_iros.js)의 같은 이름 로직을 셀레니움으로 옮긴 것이다
#  (그 파일 자체가 "화면 구성이 다양하니 범용판별 우선" 원칙으로 이미 여러 차례 실사용 검증을 거쳤다
#  — 원본 deunggi.py보다 그쪽을 정본으로 삼는다).
#
# [이 파일의 진입점]
#   issue_real_estate_register(payload, credentials, options) — 로그인부터 결제·열람·다운로드까지 전체 발급.
#     options.lookup_only=True로 부르면 verify_register_target()까지만 하고 결제 없이 등기상
#     주소·고유번호만 조회한다 — 예전엔 이 용도로 find_register_address(payload)라는 별도
#     진입점(계정정보를 아예 안 받는, "조회는 로그인이 필요 없다"는 낡은 전제로 만든 경량 경로)이
#     따로 있었는데, 등기소가 조회 단계에도 캡차/로그인을 요구하기 시작하면서 그 전제가 깨졌다
#     (verify_register_target()의 _is_captcha_required() 관련 주석 참고). 두 경로가 결국 같은
#     verify_register_target()을 공유하면서도 한쪽만 계정정보를 받다 보니 "캡차 화면에서 아이디/
#     비번이 자동입력 안 됨" 같은 사고가 났었다(2026-09-19, 사용자 리포트) — find_register_address()를
#     걷어내고 lookup_only 옵션 하나로 합쳤다(local_helper/main.py::run_iros_address_lookup_headless()/
#     handle_iros_address_lookup(), web/_shared/external_ad_popup.js::exAdRequestRegisterAddressLookup(),
#     chrome_extension의 OBANG_IROS_ADDRESS_LOOKUP 중계도 함께 제거).
# 조회·발급 모두 verify_register_target(driver, payload, credentials) 하나를 공유한다 — "등기상주소·
# 소유주를 확인하는 과정"은 이 함수 하나뿐이고, 다른 곳에서 필요해지면 이 함수를 그대로 재사용하면
# 된다(사용자 요청, 2026-09-07 — 검증 로직을 두 곳에 따로 두면 한쪽만 고치는 사고로 이어지기 쉽다).
#
# 결제(열람수수료)는 크롬확장의 실사용 기본값과 동일하게 사람 확인 없이 자동으로 진행한다(사용자
# 확정, 2026-09-07) — 다만 auto_confirm=False로 부르면(예: 담당자가 "몰래작동"을 끄고 직접 지켜보는
# 테스트페이지 옵션) 결제 버튼을 직접 누르지 않고 **화면이 실제로 보이는 상태에서 사람이 누르길
# 기다렸다가** 그 이후(열람·다운로드)는 자동으로 이어간다 — content_iros.js의 "신청확인 자동 진행"
# 체크 여부와 동일한 설계다.
#
# [헤드리스 여부] "몰래(창 안 띄우고) 작동"이 켜지면 헤드리스로 돌리고, 이때는 auto_confirm/
# close_when_done도 항상 켜진 것으로 강제한다 — 창이 안 보이는데 사람이 누를 버튼이나 열어둘 창을
# 기다리는 건 앞뒤가 안 맞기 때문이다(document_issue_test.php의 "몰래 작동" 체크박스가 켜지면 나머지
# 두 옵션 줄을 통째로 숨기는 것과 같은 원칙 — 호출부인 local_helper/main.py에서 강제한다).
#
# [NAS 저장은 이 파일의 책임이 아니다] 다운로드는 이 스크립트가 관리하는 로컬 임시폴더로만 받는다.
# NAS로 옮기는 "쓰고 다시 읽어 검증"하는 로직은 이미 local_helper/main.py::handle_move_file()에
# 있으므로(정부 공적서류라 검증이 필요하다는 이유까지 이미 거기 문서화돼 있음) 여기서 새로 만들지
# 않는다 — 이 스크립트는 로컬 임시파일 경로만 돌려주고, 호출부(local_helper)가 그 함수로 옮긴다.
#
# ─────────────────────────────────────────────────────────────────────────────
# [deunggi.py와의 대응 — 2026-09-08, 사용자 요청 "내가 아는 deunggi.py 흐름으로 읽히게"]
# test.py의 '등기부등본' 버튼이 돌리는 deunggi.py::macro()와 같은 사이트·같은 화면을 다루므로 단계는
# 거의 1:1로 대응한다. 다른 점은 딱 하나 — deunggi.py는 갈림길마다 사람이 보고 눌러주고(pyautogui.alert/
# messagebox), 이 파일은 그 판단을 코드가 대신한다(숨김모드로 사람 없이 돌아야 하므로).
#
#   단계                       deunggi.py (행)                     이 파일
#   ① 홈 접속                  driver.get(index.jsp) (105)         _navigate_home() — 보안프로그램 설치페이지로 튕기면 재접속
#   ② 로그인                   접속 직후 헤더 로그인 드롭다운 (112)   결제 직전 로그인 팝업에서 _fill_login_popup_if_present()
#                                                                   (조회 단계는 로그인 없이 되므로 lookup_only가 가능해짐)
#   ③ 검색주소 만들기           검색주소값 조립 (30~67)              하지 않음 — 서버(getIrosIssuePayload)가 계산한 payload를 그대로 씀
#   ④ 부동산구분/시·도/동리·지번  테마별라디오선택() (72~96)           _verify_register_target_body() 앞부분 — 2분류(토지+건물)도 처리,
#                                                                   시/도는 WebSquare setValue, 글자칸은 _type_into_field()(진짜 타이핑+Tab)
#   ⑤ 검색결과에서 대상 고르기    사람이 확인 (299~306)               _visible_result_rows() + 부동산구분·시군구로 자동 특정
#   ⑥ [다음] 반복·화면 판별      h4 텍스트로 단계 판별 (348~411)      _visible_section_titles() + PASS_THROUGH_TITLES/PAYMENT_TITLES
#   ⑦ 결제대상 확인             사람이 체크 확인 alert (436, 452)     verify_register_target() — 등기상 주소·고유번호·소유자(마스킹) 자동 대조
#   ⑧ 중복결제 확인             중복결제확인 (444)                  _handle_duplicate_payment_screen()
#   ⑨ 선불전자지급수단 입력       하드코딩 번호 입력 (486~489)         credentials(서버 getirosservicecredentials)로 _type_into_field()
#   ⑩ 결제 → 확인 팝업          사람 askyesno (551)                 auto_confirm이면 자동, _finish_after_payment_confirm()
#   ⑪ 열람·저장                열람 후 최종 alert (623)             _view_and_save() → 임시폴더, NAS 이동은 main.py 책임
#   (추가) 보안프로그램 alert     사람이 닫음                          _dismiss_alert_if_present() — 클릭·폴링마다 흡수
#   (추가) 미결제 건 안내 팝업     -                                  _dismiss_cart_payment_reminder_popup_if_present() — run_search_once()
#                                                                   진입 직후 흡수(이전 실행이 결제 전에 멈춰 장바구니에 남긴 건)
#   (추가) 진행 로그             print                              print('[진행] …') → main.py가 파일로 받아 화면(테스트페이지)까지 전달
# ─────────────────────────────────────────────────────────────────────────────

import re
import sys
import pkgutil  # [2026-10-20] 셀레니움의 보이는지 판정 코드(isDisplayed.js) 읽기용 — _find_first_visible_element_by_text() 참고
import time
import os
import tempfile
import uuid
import json
import urllib.request
import urllib.parse
import pyautogui

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import (
    NoSuchElementException, UnexpectedAlertPresentException, WebDriverException,
    NoSuchWindowException, InvalidSessionIdException, StaleElementReferenceException,
    TimeoutException, ElementNotInteractableException, ElementClickInterceptedException,
)
import traceback  # [2026-11-28] "자동화 중 오류"에 예외가 난 함수·줄을 붙이는 _exception_location() 용

# [2026-09-12 추가 — 사용자 요청 "셀레니움 경로도 크롬확장처럼 사용자가 창을 닫은 경우를 구분해달라"]
# chrome_extension/background.js가 EAIS_TAB_ID_KEY용 chrome.tabs.onRemoved에서 쓰는 것과 동일한
# 문구 — 두 파이프라인의 사용자 화면 메시지·pr_log 기록을 일치시키기 위해 문구를 그대로 맞춘다.
# [2026-10-15 변경, 사용자 리포트 — 본섭 449655 "등기상 주소를 확인하지 못했습니다" 배너] 이 문구는 사람이 닫았는지
# 확인하고 쓰는 게 아니라 NoSuchWindowException/InvalidSessionIdException(창·세션이 사라짐)만 보고 쓴다 — 크롬이나
# 크롬드라이버가 비정상 종료돼도, PC 절전으로 끊겨도 같은 오류가 난다. 그래서 "직접 닫음"으로 단정하지 않는 문구로
# 바꿨다. 크롬확장(background.js)은 브라우저가 "탭이 닫혔다"고 직접 알려준 경우에만 쓰므로 그쪽 문구는 그대로 둔다
# (두 문구가 이제 다르다 — 의도한 차이). user_cancelled 판정(아래 사용처)은 문구가 아니라 플래그로 하므로 영향 없다.
USER_CLOSED_WINDOW_MESSAGE = '자동화 창이 완료 전에 닫힘(직접 닫았거나 크롬이 종료됐을 수 있음)'

# ⚠️ 동기화 경고(2026-10-23): 아래처럼 "캡차 입력 대기시간을 초과"가 들어간 실패 문구('로그인화면 캡차 입력 대기시간을 초과했습니다.' 등 3곳)는
# 서버(core/lib/lib_document_issue.php::isDocumentIssueFailureFromUnansweredCaptcha)가 이 문구로 "아무도 캡차를 처리하지 않은 중단"을 알아보고
# 오류로그에서 뺀다 — 이 문구를 바꾸면 그 함수도 맞춰야 한다(안 그러면 캡차 미응답이 다시 오류로그에 쌓인다).

# [2026-09-08 임시 진단 — 사용자 요청 "진짜 헤드리스로 다시 재현되는지 새 진행로그로 확인해보자"]
# 기본(False)은 일반 크롬 창을 보이는 위치에 띄우는 방식(아래 issue_real_estate_register 참고) — 실사용
# 동작은 이 값을 건드리지 않는 한 그대로다. True로 바꾸면 그 자리에 --headless=new를 대신 추가해서
# 진짜 헤드리스로 돌린다. 확인 끝나면 반드시 False로 되돌릴 것 — 진짜 헤드리스는 결제대상 확인
# 화면에서 등기소 보안프로그램에 막히는 게 이미 실측 확인돼 있다(위 커밋 사유 참고).
IROS_TRUE_HEADLESS_FOR_TEST = False

# [2026-09-07 추가 — "몰래 작동" 파이프라인이 불규칙하게 무응답으로 사라지는 문제 대응]
# 실측으로 확인된 핵심 차이: local_helper.exe를 콘솔이 있는 상태(사람이 터미널에서 직접 실행)로
# 돌리면 항상 끝까지 완료·보고되는데, local_helper/main.py::handle_iros_issue()가 발급용 자식
# 프로세스를 DETACHED_PROCESS(콘솔 자체가 없는 상태)로 띄우면 chromedriver가 응답 없이 사라진다.
# 셀레니움의 Service._start_process()는 chromedriver에 새 콘솔을 만들어줄 생각으로 STARTUPINFO에
# CREATE_NEW_CONSOLE을 넣는데, 그건 STARTUPINFO.dwFlags가 아니라 Popen의 creationflags로 넘겨야
# 실제로 적용되는 값이다(셀레니움 쪽 코드 자체의 실수로 보임 — 콘솔이 있는 프로세스에서는 그냥
# 부모 콘솔을 물려받아 우연히 정상 동작하고, 콘솔이 아예 없는 DETACHED_PROCESS에서는 물려받을
# 콘솔도 없어서 조용히 실패하는 것으로 추정). 그래서 여기서 creationflags에 CREATE_NEW_CONSOLE을
# 직접 얹어 chromedriver가 항상 자기만의 콘솔을 새로 받게 한다 — STARTUPINFO의 SW_HIDE 설정이
# 이미 그 새 콘솔창을 숨겨주므로 화면에 아무것도 안 뜬다. CREATE_BREAKAWAY_FROM_JOB은 별개로,
# chromedriver/chrome이 크롬의 프로세스 트리 정리에 함께 끌려가지 않도록 추가로 분리한다(이 가설
# 하나로 전부 설명되진 않았지만 확인된 구조적 약점이라 남겨둔다). main.py의 같은 상수와 값이
# 반드시 같아야 한다.
CREATE_NEW_CONSOLE = 0x00000010
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000

BASE = 'mf_wfm_potal_main_wfm_content'
# [2026-09-08 추가 — 실측으로 확인] "부동산 소재지번 선택" — 등기기록유형 선택 이후 화면 구성이
# 매번 똑같지 않고 이 확인 화면이 추가로 끼는 경우가 있다("외부사이트 화면 다양성" 원칙 — 특정
# 화면 순서를 고정으로 가정하지 않는다).
PASS_THROUGH_TITLES = ['용도 및 추가사항 선택', '등기기록유형 선택', '(주민)등록번호 공개여부 확인',
                       '등기신청사건 처리여부 확인', '부동산 소재지번 선택',
                       # [2026-09-19 추가 — 실사용 재현으로 확인, 매물 10385] 조회 대상이 이미 "결제대상"
                       # 으로 등록돼 있으면(반복 테스트 등으로) 등기기록유형 선택 직후 이 확인 화면이
                       # 끼어든다 — 화면 안내문 그대로("중복하여 열람·발급 하려면 '다음' 버튼을 선택")
                       # [다음]으로 통과시킨다. 결제 버튼을 누른 뒤에만 뜨는 것으로 알고 있던 같은 화면이
                       # 조회(verify_register_target) 도중에도 뜰 수 있다는 뜻 — 그쪽 화면(결제 이후)에서
                       # 쓰는 _handle_duplicate_payment_screen()의 "이동"(기존 결제건으로 갈아타기)은
                       # 여기서는 쓰지 않는다 — 지금 조회 중인 매물의 등기상주소·소유주를 못 읽게 될 수
                       # 있기 때문이다(이 함수는 결제 버튼 자체를 안 누르므로 "다음"으로 넘겨도 안전하다).
                       '중복결제 확인',
                       # [2026-09-20 추가 — 실사용 재현으로 확인, 매물 854687/909667] "이용하시기전
                       # 확인하세요" — 등기소가 보여주는 이용안내 화면으로, 나타나는 지점이 고정돼있지
                       # 않다(캡차 로그인 직후에도, 등록번호 공개여부 확인 이후에도 각각 관찰됨 —
                       # "외부사이트 화면 다양성" 원칙대로 특정 지점 하나로 가정하지 않는다). 처음
                       # 발견됐을 때(854687)는 이 목록에 없어 "예상하지 못한 화면"으로 실패했었다.
                       '이용하시기전 확인하세요']
PAYMENT_TITLES = ['결제대상 확인']

# [2026-09-07 신규] 결제 버튼을 누른 뒤 사람이 직접 누를 때까지 기다리는 최대 시간(초) —
# auto_confirm=False + 창이 보이는 상태에서만 쓰인다. 담당자가 자리를 비울 수도 있어 넉넉히 잡는다.
HUMAN_CONFIRM_TIMEOUT_SEC = 600

# [2026-10-14 신규 — 사용자 요청 "캡차 대기시간 10분"] 캡차 알림창을 아무도 확인하지 않을 때 기다리는 최대 시간(초).
# 알림창은 원래 확인을 누를 때까지 무한정 기다려서, 담당자가 못 보면 발급 프로세스가 몇 시간씩 멈춰 있었다
# (_wait_for_human_to_clear_captcha() 참고). 확인을 누른 뒤의 캡차 입력 대기(5분)는 이와 별개다.
CAPTCHA_NOTICE_TIMEOUT_SEC = 600


IROS_LOOPBACK_ALLOWED_ORIGINS = ('https://www.iros.go.kr', 'https://iros.go.kr')


def _launch_chrome(chrome_options):
    """Chrome을 띄우는 지점(단건/일괄 공용) — 실제 기동은 _start_chrome_process()가 하고, 이 함수는
    그 앞뒤에 등기소 "루프백 네트워크 권한" 팝업을 미리 허용해두는 처리만 얹는다.

    [2026-10-04 추가 — 사용자 리포트 "캡차칸에 포커스가 가 있는데 바로 타이핑이 안 된다"]
    등기소 페이지가 PC에 설치된 키보드보안 프로그램(127.0.0.1)에 접속하려 하면 크롬(146+)이
    "이 기기의 다른 앱 및 서비스에 액세스" 권한 팝업을 띄운다. 이 팝업은 브라우저와 별개의 최상위
    창이라, 팝업이 떠 있는 동안에는 OS 키보드 포커스가 그쪽으로 가서 입력칸에 커서가 보여도 타이핑이
    페이지에 전달되지 않았다(로컬 재현으로 확인 — 아래 _bring_chrome_window_to_foreground() 주석).
    자동화 크롬은 매번 새 임시 프로필이라 한 번 허용해도 기억되지 않으므로, 띄울 때마다 미리
    허용한다. 두 방법(프로필 설정 + CDP)을 함께 쓰는 이유는 크롬 버전이 올라가며 한쪽 이름이 바뀌어도
    다른 쪽이 막아주게 하기 위함이다 — 둘 다 로컬 재현에서 팝업이 사라지는 것을 개별로 확인했다
    (CDP는 'loopback-network'만 효과가 있고 'local-network-access'/'local-network'는 효과 없음).
    실패해도 발급 흐름 자체는 막지 않는다(팝업이 떠도 아래 포커스 처리가 한 번 더 막아준다)."""
    try:
        prefs = chrome_options.experimental_options.get('prefs')
        if prefs is None:
            chrome_options.add_experimental_option('prefs', {})
            prefs = chrome_options.experimental_options['prefs']
        loopback_exceptions = prefs.setdefault('profile.content_settings.exceptions.loopback_network', {})
        for origin in IROS_LOOPBACK_ALLOWED_ORIGINS:
            loopback_exceptions[origin + ',*'] = {'setting': 1}
    except Exception as e:
        print(f'[진행] 루프백 권한 사전허용(프로필 설정) 실패 — 무시하고 계속: {e}', flush=True)

    driver = _start_chrome_process(chrome_options)

    for origin in IROS_LOOPBACK_ALLOWED_ORIGINS:
        try:
            driver.execute_cdp_cmd('Browser.setPermission', {
                'permission': {'name': 'loopback-network'}, 'setting': 'granted', 'origin': origin,
            })
        except Exception as e:
            print(f'[진행] 루프백 권한 사전허용(CDP, {origin}) 실패 — 무시하고 계속: {e}', flush=True)
    return driver


def _start_chrome_process(chrome_options):
    """_launch_chrome() 공용 — Chrome을 띄우는 지점을 하나로
    모아, chromedriver에 새 콘솔을 명시적으로 준다(위 파일 상단 CREATE_NEW_CONSOLE 주석 참고 —
    콘솔 없는 DETACHED_PROCESS에서 chromedriver가 응답 없이 사라지던 문제의 핵심 원인으로 실측
    확인됨). Job 분리(CREATE_BREAKAWAY_FROM_JOB)가 거부되는 환경(handle_iros_issue()의 자기 자신
    breakaway와 같은 이유로 실패할 수 있다)이면 그 플래그 없이 한 번 더 시도한다."""
    try:
        service = Service(popen_kw={'creation_flags': CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB})
        return webdriver.Chrome(service=service, options=chrome_options)
    except (OSError, WebDriverException):
        try:
            service = Service(popen_kw={'creation_flags': CREATE_NEW_CONSOLE})
            return webdriver.Chrome(service=service, options=chrome_options)
        except (OSError, WebDriverException):
            return webdriver.Chrome(options=chrome_options)


# [2026-11-20 신규 — 실사용 로그로 원인 확인(일괄발급 bulk_80d1f136c2bc, 2번째 매물)] 도로명주소검색이 0건이라 간편검색 탭을 누르려는 순간 글자 없는 반투명 막
# (div#_modal.w2modal_popup, display:block)이 탭을 덮고 있었다. 표준 클릭은 "다른 요소가 가려서" 실패했고, 그 다음 ActionChains 클릭은 예외 없이 끝나
# (실제로는 그 막을 누른 것) 성공으로 오판돼 탭이 안 바뀐 채 진행했다. 막이 일시적인지 계속 남는지는 직접 확인하지 못했다(추정: 사이트 처리 중 막) —
# 그래서 고정 대기가 아니라 "막이 사라지는 신호"를 최대 max_seconds까지만 기다리고, 끝내 안 사라지면 그 사실을 로그에 남기고 예전처럼 계속 진행한다.
# [2026-11-20 수정 — 같은 날 실사용 로그로 확인] 처음엔 "화면에 막이 하나라도 보이면" 기다리게 했는데, 등기소는 안내창·열람창·결제확인창처럼 **정상 팝업 뒤에도 항상 막을
# 깐다** — 그 팝업 안의 버튼([저장]·[확인] 등)을 누를 때마다 5초씩 헛기다렸다(한 번 발급에 7회 ≈ 35초). 그래서 "누르려는 요소의 한가운데를 지금 막 자체가 받고 있을
# 때"(요소가 막 위에 있으면 해당 없음)만 가린 것으로 본다.
_ELEMENT_COVERED_BY_MODAL_MASK_JS = """
var e = arguments[0], r = e.getBoundingClientRect();
var t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
return !!(t && t !== e && !e.contains(t) && t.classList && t.classList.contains('w2modal_popup'));
"""


_modal_mask_diagnostic_capture_count = 0  # 이 프로세스(발급 한 번)에서 막 지속 증거를 남긴 횟수 — 같은 상황이 반복돼도 스크린샷이 쌓이지 않게


def _wait_for_modal_mask_to_clear(driver, el, max_seconds=5.0):
    """누르려는 요소 el을 막(.w2modal_popup)이 덮고 있으면 사라질 때까지 기다린다. 덮고 있지 않으면 즉시 돌아와 평소 속도는 그대로다."""
    try:
        if not driver.execute_script(_ELEMENT_COVERED_BY_MODAL_MASK_JS, el):
            return
    except Exception:
        return  # 가림 여부를 못 물어보면 예전 동작(바로 클릭)을 유지한다
    cleared, waited = _wait_until_ready(driver, lambda: not driver.execute_script(_ELEMENT_COVERED_BY_MODAL_MASK_JS, el), max_seconds, report_timeout=False)
    if cleared:
        print(f'[진행] 화면을 덮은 모달 막이 {waited:.1f}초 뒤 사라져 클릭을 이어감', flush=True)
    else:
        print(f'[진단] 화면을 덮은 모달 막이 {max_seconds:.0f}초가 지나도 안 사라짐 — 그대로 클릭을 시도함(가려서 실패할 수 있음)', flush=True)
        # [2026-11-20] 일괄발급 bulk_c963c3a0ab1a(도로명주소검색 0건 직후, 경기대로 213)에서 막이 20초 넘게 안 사라졌다 — 막 자체엔 글자가 없어 무엇이 막을 깔았는지(어떤 안내창이
        # 떠 있는지) 로그로는 알 수 없었다. 그 순간의 떠 있는 창 글자·스크린샷을 남긴다(진단 전용, 한 번 발급에 2번까지만).
        global _modal_mask_diagnostic_capture_count
        if _modal_mask_diagnostic_capture_count < 2:
            _modal_mask_diagnostic_capture_count += 1
            _capture_stall_diagnostics(driver, ['(모달 막이 안 사라짐)'], 0, stall_label=f'모달막_{_modal_mask_diagnostic_capture_count}번째')


def _click_with_fallback(driver, el):
    """클릭 공용 헬퍼. 먼저 Selenium 표준 클릭과 ActionChains 클릭을 시도하고,
    커스텀 위젯/가림 요소 때문에 실패할 때만 마지막 수단으로 DOM click을 사용한다.

    [2026-09-07 추가 — 본섭 데이터(999071)로 재현] "보안프로그램 설치" alert는 접속 초기뿐 아니라
    흐름 중 아무 클릭 뒤에나 뜰 수 있다는 게 실측으로 확인됐다 — 클릭마다 즉시 흡수해야 어디서
    뜨든 다음 동작이 막히지 않는다(페이지 자체가 설치 안내로 넘어간 경우는 여기서 못 잡고 그
    클릭의 호출부가 반환값/다음 화면 판정으로 알아채게 된다).

    [2026-09-19 추가 — 실사용 재현으로 확인] "결제할 등기사항증명서가 존재합니다" 안내창(장바구니에
    남은 미결제 건)도 화면 진입 시 한 번만이 아니라 탭 전환 등 흐름 중 아무 때나 다시 뜰 수 있는
    게 확인됐다 — 클릭을 시도하기 **전에** 이 안내창부터 치운다(이미 화면을 가리고 있는 요소라
    alert처럼 클릭 후 처리로는 늦다 — 클릭 자체가 가로막힌다)."""
    _dismiss_cart_payment_reminder_popup_if_present(driver)
    _dismiss_simple_search_unavailable_popup_if_present(driver)  # [2026-11-01] 637695 — 이 안내창이 소재지번검색 탭 클릭을 가렸다
    _dismiss_dong_ho_required_popup_if_present(driver)  # [2026-11-20] 이 안내창도 다음 탭 클릭을 가린다(아래 함수 주석 참고)
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
    except Exception:
        pass
    _wait_for_modal_mask_to_clear(driver, el)  # [2026-11-20] 안내창과 달리 닫을 버튼이 없는 처리 중 막 — 누를 요소를 덮고 있으면 사라질 때까지 기다린다(위 _ELEMENT_COVERED_BY_MODAL_MASK_JS 주석). 스크롤 뒤에 확인해야 가림 위치가 정확하다

    # [2026-11-20 추가 — 사용자 요청 "정확한 원인 진단"] 어떤 클릭 방식이 왜 실패해 다음 방식(결국 DOM click)으로 넘어갔는지 남긴다. 예전엔 예외를 삼켜서
    # "클릭이 안 먹혔다"는 사실만 있고 이유(가림 요소·창 닫힘·alert 등)가 로그에 없었다. 정상 클릭은 로그를 남기지 않아 평소 로그는 늘지 않는다.
    for click_index, clicker in enumerate((
        lambda: el.click(),
        lambda: ActionChains(driver).move_to_element(el).pause(0.1).click().perform(),
    ), start=1):
        try:
            clicker()
            _dismiss_alert_if_present(driver)
            return
        except UnexpectedAlertPresentException as alert_error:
            print(f'[진단] 클릭 방식 {click_index} 중 브라우저 알림창 발생 — 문구="{str(getattr(alert_error, "alert_text", "") or "").replace(chr(10), " ")[:300]}"', flush=True)
            _dismiss_alert_if_present(driver)
            return
        except Exception as click_error:
            first_line = (str(click_error).strip().splitlines() or [''])[0][:420]
            print(f'[진단] 클릭 방식 {click_index} 실패({type(click_error).__name__}) — {first_line} → 다음 방식으로 넘어감', flush=True)
            # [2026-11-20] 방식 1이 "다른 요소가 가려서" 실패했다면 방식 2(ActionChains)는 예외 없이 끝나도 그 가린 요소를 누르는 것이라 실제 클릭은 안 된다
            # (가짜 화면으로 재현 확인) — 이 경우를 로그만 보고 알 수 있게, 지금 버튼 한가운데를 실제로 받는 요소를 함께 남긴다.
            if click_index == 1:
                try:
                    covering = driver.execute_script(
                        "var e = arguments[0], r = e.getBoundingClientRect(); var t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
                        "if (!t) return null; if (t === e || e.contains(t)) return 'SELF';"
                        "var tx = (t.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 120);"
                        "return t.tagName + (t.id ? '#' + t.id : '') + (typeof t.className === 'string' && t.className ? '.' + t.className.trim().split(/\\s+/).slice(0, 3).join('.') : '') + ' 글자=' + tx;",
                        el)
                    print(f'[진단] 지금 그 버튼 한가운데를 받는 요소: {covering}', flush=True)
                except Exception:
                    pass

    print('[진단] 표준 클릭 두 가지가 모두 실패해 DOM click(마지막 수단)으로 누름', flush=True)
    driver.execute_script('arguments[0].click();', el)
    _dismiss_alert_if_present(driver)


def _type_into_field(driver, el, value):
    """[2026-09-08 추가 — 실측으로 새 원인 확인] 지금까지 결제수단 번호·비밀번호칸은 자바스크립트로
    값을 직접 꽂아넣었는데(_set_ws_value/execute_script), 실제 발급 시도에서 그 직후 등기소 사이트
    자체가 "선불전자지급수단 번호를 입력해 주십시오" 경고를 띄우는 게 확인됐다(2026-09-08 — 값은
    분명히 채워 넣었는데도 사이트가 "안 채워졌다"고 판단한 것). 인터넷등기소 같은 금융/공공기관
    사이트에서 흔히 쓰는 "키보드보안" 프로그램(AhnLab Safe Transaction, nProtect 등 — 이 PC에도
    설치·실행 중인 것 확인됨)은 정확히 이런 방식(진짜 키 입력이 아닌 값 주입)으로 채워진 입력을
    무효로 처리하도록 설계된 프로그램이라 이 증상과 정확히 들어맞는다. 그래서 결제 관련 입력칸은
    자바스크립트 주입 대신 실제 키 입력 이벤트가 문자마다 발생하도록 한 글자씩 타이핑한다.

    [2026-09-19 추가 — 실사용 재현으로 확인] 이 함수는 _click_with_fallback()과 달리 el.click()을
    직접 호출해서, "결제할 등기사항증명서가 존재합니다" 안내창이 입력칸을 가리고 있으면 위
    _click_with_fallback() 주석과 같은 이유로 ElementClickInterceptedException이 난다 — 클릭
    전에 먼저 안내창부터 치운다."""
    _dismiss_cart_payment_reminder_popup_if_present(driver)
    _dismiss_simple_search_unavailable_popup_if_present(driver)  # [2026-11-01] 637695 — _click_with_fallback()과 같은 이유
    el.click()
    el.send_keys(Keys.CONTROL, 'a')
    el.send_keys(Keys.DELETE)
    for ch in str(value):
        el.send_keys(ch)
    # [2026-09-08 추가 — 사용자 지적으로 재검토] 타이핑만 하고 포커스를 그대로 두면, 값 확정을
    # blur(포커스 이탈) 이벤트로 판단하는 사이트는 여전히 "미입력"으로 볼 수 있다 — Tab으로 포커스를
    # 옮겨서 blur를 명시적으로 발생시킨다.
    el.send_keys(Keys.TAB)


def _navigate_home(driver, attempts=3):
    """[2026-09-07 추가 — 라이브 재현, 본섭 데이터(998041)로 확인] "보안프로그램 설치" alert를
    dismiss()해도 그것만으로는 부족하다 — 페이지 자체가 이미 TouchEn nx 보안프로그램 설치 안내
    페이지(install_nxkey.html)로 넘어가 있는 경우가 실제로 있다(진단 스냅샷의 title="TouchEn nx
    제품 설치"로 확인). 이 페이지에 머문 채로는 이후 어떤 셀렉터도 못 찾으므로, alert를 닫은 뒤
    "설치 안내 페이지로 튕겼는지"까지 확인해서, 튕겼으면 홈 접속을 다시 시도한다(최대 attempts회).
    @return bool 최종적으로 정상 홈(설치 안내 페이지가 아님)에 도달했으면 True
    """
    for _ in range(attempts):
        try:
            driver.get('https://www.iros.go.kr/index.jsp')
        except Exception:
            if not _dismiss_alert_if_present(driver):
                raise
            continue
        _dismiss_alert_if_present(driver)
        try:
            stuck = 'install_nxkey' in (driver.current_url or '') or 'TouchEn' in (driver.title or '')
        except Exception:
            stuck = False
        if not stuck:
            return True
        time.sleep(0.5)
    return False


def _dismiss_alert_if_present(driver):
    """[2026-09-07 추가 — 라이브 테스트에서 실제로 재현] 인터넷등기소는 결제와 무관한 조회 단계에서도
    "고객님의 안전한 결제 위하여 보안프로그램 설치가 필요합니다" 같은 네이티브 alert()를 이따금 띄운다.
    이 alert가 떠 있으면 이후 모든 셀레니움 동작이 UnexpectedAlertPresentException으로 막힌다.
    [확인]을 누르면 설치 페이지로 이동하는데, 사람이 모르는 프로그램을 자동으로 설치 승인하면 안 되므로
    accept() 대신 dismiss()(취소/닫기)로 무시하고 원래 흐름을 계속 진행한다.
    @return bool alert가 있어서 닫았으면 True, 애초에 없었으면 False

    [2026-11-20 추가 — 사용자 요청 "일괄연장 중 등기부 발급 실패의 정확한 원인 진단"] 닫기 전에 alert의 문구를 진행 로그에 남긴다. 예전엔 문구를 읽지 않고 조용히
    닫아서, [다음]을 눌러도 화면이 안 넘어간 날(2026-11-20 11:04, 매물 668956)에 사이트가 어떤 안내를 띄웠는지 어디에도 남지 않았다 — 이 함수는 폴링 루프와 클릭마다
    불려서, alert가 있으면 거의 항상 여기서 먼저 걷히기 때문이다.
    """
    try:
        alert = driver.switch_to.alert
    except Exception:
        return False
    try:
        alert_text = (alert.text or '').replace('\n', ' ').strip()
    except Exception:
        alert_text = '(문구를 읽지 못함)'
    print(f'[진단] 브라우저 알림창을 닫음(취소) — 문구="{alert_text[:300]}"', flush=True)
    try:
        alert.dismiss()
        return True
    except Exception:
        return False


def _dismiss_cart_payment_reminder_popup_if_present(driver):
    """[2026-09-18 추가 — 실사용 재현으로 원인 확인] 이전 실행이 결제 전에 멈춘 채로 끝나면(예:
    "결제 전에 멈춤" 옵션으로 테스트) 인터넷등기소 장바구니에 미결제 등기사항증명서가 남는다. 이
    상태에서 "부동산 열람·발급" 화면에 들어가면 사이트가 "결제할 등기사항증명서가 존재합니다 —
    결제하려면 확인, 추가하려면 취소" 안내창을 화면 진입 직후 자동으로 띄운다. 네이티브 alert()가
    아니라 사이트 내부 HTML 팝업이라 위 _dismiss_alert_if_present()로는 못 닫고, 이 안내창에 가려
    주소 입력칸 클릭이 ElementClickInterceptedException으로 막히는 게 실사용 로그로 확인됐다.

    [동작 결정 — 사용자 확인, 2026-09-18] 이 자동화는 매 실행마다 요청받은 매물 하나만 조회·발급하는
    게 목적이라, 장바구니에 남은 예전 미결제 건을 지금 대신 결제하면 안 된다 — "취소"(추가) 버튼을
    눌러 그 미결제 건은 장바구니에 그대로 둔 채 지금 요청받은 조회를 계속 진행한다.
    @return bool 안내창이 있어서 닫았으면 True, 애초에 없었으면 False
    """
    popup_text = '결제할 등기사항증명서가 존재합니다'
    if not any(el.is_displayed() for el in driver.find_elements(By.XPATH, f'//*[contains(text(), "{popup_text}")]')):
        return False
    print('[진행] "결제할 등기사항증명서 존재" 안내창 발견 — 취소(추가) 클릭 후 계속 진행', flush=True)

    # [2026-09-19 수정 — 실사용 재현으로 원인 확인] 처음엔 안내창 텍스트의 조상 요소에서 "취소"라는
    # 정확한 텍스트를 가진 버튼을 찾았는데, 실사용에서 매번 "취소 버튼을 찾지 못함"으로 실패했다 —
    # 조상 탐색이 실제 팝업 컨테이너를 못 찾거나(WebSquare가 조상 id에 "message_popup"을 안 붙이는
    # 구조일 수 있음), 버튼의 렌더링 텍스트가 예상과 다를 가능성이 있다(직접 확인은 못 함 — 사이트
    # DOM을 코드에서 직접 들여다볼 수 없어 실패 로그로만 추정). 그래서 ①실패 시 클릭 전 예외로 뜬
    # 실제 버튼 id 패턴(message_popup<숫자>_wframe_btn_cancel2)을 우선 매칭하고, ②그래도 못 찾으면
    # 화면 전체에서 "취소"가 "포함된"(완전일치가 아니라) 보이는 버튼으로 폭을 넓히고, ③팝업이 막 뜬
    # 직후엔 버튼이 아직 안 붙어있을 수 있어 최대 2초 폴링한다.
    cancel_btn = None
    for _ in range(10):
        cancel_btn = _find_first_visible(driver, [
            'a[id*="message_popup"][id*="btn_cancel"]',
            'button[id*="message_popup"][id*="btn_cancel"]',
            'input[id*="message_popup"][id*="btn_cancel"]',
        ])
        if not cancel_btn:
            for el in driver.find_elements(By.CSS_SELECTOR, 'a, button, input'):
                if el.is_displayed() and '취소' in (el.text or el.get_attribute('value') or ''):
                    cancel_btn = el
                    break
        if cancel_btn:
            break
        time.sleep(0.2)

    if not cancel_btn:
        print('[진행] 안내창의 취소 버튼을 찾지 못해 그대로 진행', flush=True)
        return False

    # 여기서 _click_with_fallback()을 쓰지 않는다 — 그 함수 자체가 클릭 전에 이 함수를 먼저 부르도록
    # 아래에서 엮여 있어(재귀 방지), 이 함수 안에서는 최소한의 클릭만 직접 시도한다.
    try:
        cancel_btn.click()
    except Exception:
        try:
            driver.execute_script('arguments[0].click();', cancel_btn)
        except Exception:
            print('[진행] 안내창의 취소 버튼 클릭에 실패해 그대로 진행', flush=True)
            return False
    time.sleep(0.5)
    return True


def _dismiss_road_search_no_result_popup_if_present(driver):
    """도로명주소검색이 0건이면 등기소가 "도로명 등기부 검색결과가 존재하지 않습니다 … 아직 도로명으로
    전환되지 않은 등기기록일 수 있습니다 … 소재지번으로 재검색 하시기 바랍니다" 안내창을 띄운다
    (2026-10-04 화면 캡처로 확인, 매물 716318). 네이티브 alert가 아니라 사이트 내부 팝업이라 위
    _dismiss_alert_if_present()로는 안 닫히고, 열려 있으면 다음 탭 클릭을 가로막는다 — [확인]을 눌러 닫는다.
    @return bool 안내창이 있어서 닫았으면 True"""
    marker = '도로명 등기부 검색결과가 존재하지 않습니다'
    if not any(el.is_displayed() for el in driver.find_elements(By.XPATH, f'//*[contains(., "{marker}")]')):
        return False
    confirm_btn = None
    for _ in range(10):
        confirm_btn = _find_first_visible(driver, [
            'a[id*="message_popup"][id*="btn_confirm"]',
            'button[id*="message_popup"][id*="btn_confirm"]',
            'input[id*="message_popup"][id*="btn_confirm"]',
        ])
        if not confirm_btn:
            for el in driver.find_elements(By.CSS_SELECTOR, 'a, button, input'):
                if el.is_displayed() and (el.text or el.get_attribute('value') or '').strip() == '확인':
                    confirm_btn = el
                    break
        if confirm_btn:
            break
        time.sleep(0.2)
    if not confirm_btn:
        print('[진행] "도로명 등기부 검색결과 없음" 안내창의 확인 버튼을 찾지 못해 그대로 진행', flush=True)
        return False
    try:
        confirm_btn.click()
    except Exception:
        try:
            driver.execute_script('arguments[0].click();', confirm_btn)
        except Exception:
            print('[진행] "도로명 등기부 검색결과 없음" 안내창 확인 클릭에 실패해 그대로 진행', flush=True)
            return False
    time.sleep(0.5)
    return True


# [2026-11-20 신규 — 일괄발급 3회 연속 같은 매물(집합건물 원동 789-10, 도로명 경기대로 213)에서 실패, 스크린샷으로 확인] 동·호 정보가 없는 집합건물을 도로명주소검색에서
# 동/호 칸을 비운 채 [검색]하면 등기소가 "동, 호 중 하나는 반드시 입력하셔야 합니다." 안내창(+화면 전체 막)을 띄우고 검색 자체를 거절한다. 위 "도로명 등기부 검색결과가
# 존재하지 않습니다" 안내창과 문구가 달라 코드가 모르는 창이었고, 이 창이 남아 다음 탭(간편검색) 클릭을 계속 가렸다. 결과는 "0건"과 같은 취급이다(검색이 안 된 것이므로).
DONG_HO_REQUIRED_NOTICE_MARKER = '동, 호 중 하나는 반드시 입력하셔야 합니다'


def _dismiss_dong_ho_required_popup_if_present(driver):
    """"동, 호 중 하나는 반드시 입력하셔야 합니다" 안내창이 떠 있으면 [확인]으로 닫고 True, 없으면 False. 안내문 글자로 그 창만 가려내므로 다른 창은 건드리지 않는다.
    @return bool 안내창이 있어서 닫았으면 True"""
    try:
        button = _find_notice_popup_confirm_button(driver, DONG_HO_REQUIRED_NOTICE_MARKER)
    except UnexpectedAlertPresentException:
        _dismiss_alert_if_present(driver)
        return False
    if button is None:
        return False
    print('[진행] "동, 호 중 하나는 반드시 입력하셔야 합니다" 안내창 발견 — 동·호 정보 없이 도로명주소검색을 해서 등기소가 검색을 거절함, [확인]으로 닫고 다음 검색방법으로 넘어감', flush=True)
    try:
        button.click()
    except Exception:
        try:
            driver.execute_script('arguments[0].click();', button)
        except Exception:
            print('[진행] 동·호 필수 안내창의 [확인]을 누르지 못함 — 그대로 진행', flush=True)
            return False
    _wait_until_ready(driver, lambda: _find_notice_popup_confirm_button(driver, DONG_HO_REQUIRED_NOTICE_MARKER) is None, 2.0,
                      label='동·호 필수 안내창 닫힘')
    return True


def _reset_bulk_payment_cart(driver, _fail):
    """[2026-09-28 신규 — 사용자 요청 "등기부일괄발급"] 일괄발급을 시작하기 전, 결제대상(장바구니)에
    남아있을 수 있는 이전 항목을 모두 비운다.

    [왜 필요한가] 인터넷등기소는 결제대상에 등록된 부동산을 당일 24시까지 보관한다(사이트 자체 안내
    문구, 실측 확인). 즉 오늘 이미 실행한 적이 있으면 미결제 항목이 남아있을 수 있다.
    _dismiss_cart_payment_reminder_popup_if_present()는 단건 자동화 관점에서 그 항목을 "취소"
    (건드리지 않고 그대로 둔 채 새로 진행)로 처리하도록 설계됐는데 — 일괄발급은 "지금 몇 건을
    결제하는지"가 중요하므로, 남의(이전 실행의) 항목이 섞여 들어가면 안 된다. 그래서 일괄발급 시작
    지점에서는 아예 빈 상태에서 출발하도록 먼저 비운다.

    [진입 경로 — 실측 확인] "부동산 열람·발급" 화면(도로명주소검색 등 탭이 있는 그 화면)에 있는
    '결제대상목록' 버튼({BASE}_btn_bpay_obj_list)을 누르면 검색을 거치지 않고 바로 이 화면으로 간다.

    [전체선택 체크박스 id는 페이지를 새로 열 때마다 바뀐다 — 실측 확인] "wq_uuid_43720_header__..."
    처럼 숫자 부분이 로드마다 다르게 생성된다 — id 전체가 아니라 suffix(끝부분)로 찾는다.

    [삭제 시 뜨는 확인창은 브라우저 네이티브 confirm()이 아니라 사이트 커스텀 HTML 팝업(w2window)이다
    — 실측 확인, 처음엔 네이티브로 잘못 짐작했었다] "확인" 버튼(id 끝 "_wframe_btn_confirm2")을
    DOM에서 직접 클릭해야 한다 — 아래 코드 참고.

    [2026-09-28 수정 — 실사용 재현으로 확인] 처음엔 "호출 시점에 이미 '부동산 열람·발급' 검색
    화면에 있다"고 가정했는데, 실제로는 로그인 직후 안내 화면 등 다른 화면에서 호출될 수 있어
    "결제대상목록" 버튼을 못 찾고 바로 실패했다(이 프로젝트의 "외부사이트 화면 다양성 — 특정 화면
    하나만 가정하지 않는다" 원칙과 정확히 같은 종류의 문제). 그래서 버튼이 안 보이면 이 함수가
    스스로 홈 접속→"부동산 열람·발급" 진입까지 마친 뒤 한 번 더 찾는다 — 호출 시점 화면 상태에
    의존하지 않게 됐다.

    @return None(성공 — 비웠거나 애초에 비어있었음) 또는 _fail(...)의 반환값(실패)
    """
    print('[진행] 결제대상(장바구니) 초기화 시작', flush=True)
    list_btn = _find_first_visible(driver, [f'#{BASE}_btn_bpay_obj_list'])
    if not list_btn:
        print('[진행] "결제대상목록" 버튼이 현재 화면에 없음 — 홈을 거쳐 다시 진입 시도', flush=True)
        if not _navigate_home(driver):
            return _fail('"보안프로그램 설치" 안내 페이지에서 벗어나지 못했습니다(3회 재시도).')
        entry_btn = WebDriverWait(driver, 20).until(lambda d: _home_entry_button(d))
        _click_with_fallback(driver, entry_btn)
        time.sleep(0.5)
        _dismiss_cart_payment_reminder_popup_if_present(driver)
        list_btn = _find_first_visible(driver, [f'#{BASE}_btn_bpay_obj_list'])
        if not list_btn:
            return _fail('홈을 다시 거쳐도 "결제대상목록" 버튼을 찾지 못했습니다.')
    _click_with_fallback(driver, list_btn)
    time.sleep(0.8)

    try:
        pay_tbody = driver.find_element(By.ID, f'{BASE}_grd_bpay_obj_list_body_tbody')
    except NoSuchElementException:
        return _fail('결제대상 목록 표를 찾지 못했습니다.')
    pay_rows = [tr for tr in pay_tbody.find_elements(By.TAG_NAME, 'tr')
                if 'display: none' not in (tr.get_attribute('style') or '')]
    if not pay_rows:
        print('[진행] 결제대상이 이미 비어있음', flush=True)
        return None

    # [2026-09-28 수정 — 실사용 재현으로 확인] 처음엔 헤더의 "전체선택" 체크박스 하나를 눌렀는데,
    # 실측에서 그 헤더 체크박스를 못 찾아 실패했다(원인 불명 — 결제대상이 이미 있는 상태로 재진입할
    # 때 헤더 UI가 다르게 그려지는 것으로 추정, 직접 확인은 못 함). 헤더 하나에 기대는 대신, 아래
    # verify_register_target()의 결제대상 행 선택 로직(1324행 부근)과 같은 방식 — 행마다
    # td[data-col_id="chk_sel"] 안의 체크박스 상태를 보고, 안 켜져 있으면 그 옆 label을 클릭한다 —
    # 을 그대로 재사용한다. 헤더가 어떻게 그려지든 상관없이 항상 동작하는 더 직접적인 방법이다.
    for tr in pay_rows:
        try:
            checkbox = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] input[type="checkbox"]')
            if not checkbox.is_selected():
                _click_with_fallback(driver, tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] label'))
                time.sleep(0.3)
        except NoSuchElementException:
            continue

    del_btn = _find_first_visible(driver, [f'#{BASE}_btn_sel_del'])
    if not del_btn:
        return _fail('결제대상 "선택삭제" 버튼을 찾지 못했습니다.')
    # [2026-09-28 두 차례 수정 — 실사용 재현으로 확인] 처음엔 "브라우저 네이티브 confirm()"으로
    # 잘못 진단했었다(switch_to.alert.accept() 시도) — 실제로는 사이트 자체의 커스텀 HTML 팝업
    # (w2window, id 중간에 로드마다 바뀌는 숫자가 낌)이었다는 게 사용자가 캡처해준 실제 DOM으로
    # 확인됐다. "선택한 결제대상목록을 삭제하시겠습니까?" 문구에 "취소"/"확인" 두 버튼 중
    # "확인"(id 끝이 "_wframe_btn_confirm2")을 DOM에서 직접 찾아 클릭해야 한다 — 네이티브 alert가
    # 아니므로 _click_with_fallback()을 그대로 써도 무방하다(그 헬퍼의 _dismiss_alert_if_present()는
    # 네이티브 alert만 대상이라 이 HTML 팝업엔 영향이 없다).
    _click_with_fallback(driver, del_btn)
    time.sleep(0.5)
    confirm_btn = _find_first_visible(driver, ['a[id$="_wframe_btn_confirm2"]'])
    if not confirm_btn:
        return _fail('결제대상 삭제 확인 팝업의 "확인" 버튼을 찾지 못했습니다.')
    _click_with_fallback(driver, confirm_btn)
    time.sleep(0.5)
    print(f'[진행] 결제대상 {len(pay_rows)}건 삭제 완료', flush=True)
    return None


def _is_selection_required_popup_visible(driver):
    """"열람발급할 부동산을 선택하시기 바랍니다" 안내창이 떠 있는지 확인한다. [2026-09-19 추가 —
    실사용 재현으로 원인 확인] "부동산 소재지번 선택" 화면의 체크박스가 실제로 선택됐는지는 DOM
    선택자로 알아내려다 계속 어긋났다(td[data-col_id="rad_sel"] 안에서 input을 못 찾아 매번
    "선택 안 됨"으로 잘못 판단 → 이미 사이트가 자동 선택해둔 체크박스를 다시 눌러 꺼버리는 사고로
    이어짐, 매물 10385로 재현). DOM 구조를 더 정밀하게 추측하는 대신, [다음]을 누른 뒤 **사이트가
    스스로 이 안내창을 띄우는지**로 "정말 선택이 안 됐는지"를 판단한다 — 이게 선택 여부를 가장
    확실하게 알려주는 신호다(사이트 자신의 유효성 검사이므로).
    @return bool 안내창이 보이면 True
    """
    return any(el.is_displayed() for el in
               driver.find_elements(By.XPATH, '//*[contains(text(), "열람발급할 부동산을 선택하시기 바랍니다")]'))


def _dismiss_selection_required_popup(driver):
    """위 _is_selection_required_popup_visible()이 True일 때만 부른다 — "확인" 버튼 하나뿐인
    안내창을 닫는다(위 _dismiss_cart_payment_reminder_popup_if_present()와 같은 방식, 이쪽은
    버튼이 "취소"가 아니라 "확인" 하나뿐이라는 점만 다르다)."""
    for el in driver.find_elements(By.CSS_SELECTOR, 'a, button, input'):
        if el.is_displayed() and '확인' in (el.text or el.get_attribute('value') or ''):
            try:
                el.click()
            except Exception:
                try:
                    driver.execute_script('arguments[0].click();', el)
                except Exception:
                    return False
            time.sleep(0.3)
            return True
    return False


def _diag_snapshot(driver):
    """[2026-09-07 추가 — 사용자 요청 "진단 로그 강화"] 실패 시점의 화면 상태를 실패 메시지에 함께
    남긴다. 헤드리스(숨김모드)에서는 사람이 화면을 직접 볼 수 없어, 실패 메시지 텍스트 하나만으로도
    재현 없이 원인을 짐작할 수 있어야 한다(이 메시지는 그대로 pr_log/pr_object_document에 남는다) —
    URL·페이지제목·화면에 보이는 텍스트 앞부분을 남긴다. 각 항목은 서로 독립적으로 실패해도(예:
    alert가 떠 있어 본문을 못 읽음) 나머지 항목은 정상적으로 남도록 개별 try/except로 감싼다."""
    parts = []
    try:
        parts.append('url=' + driver.current_url)
    except Exception as e:
        parts.append(f'url=(확인불가:{e})')
    try:
        parts.append('title=' + driver.title)
    except Exception as e:
        parts.append(f'title=(확인불가:{e})')
    try:
        _dismiss_alert_if_present(driver)  # 본문을 읽기 전에 혹시 남아있는 alert부터 치운다
        # [2026-11-28 변경 — 사용자 요청 "무의미한 진단결과 말고 정확히 진단"] 예전엔 페이지 전체 글자의 앞 400자를 남겼는데, 등기소는 그 앞부분이 항상
        # 상단 메뉴("주 메뉴 바로가기 … 열람·발급 …")라서 어떤 화면에서 실패해도 같은 글자만 남았다(#2395: 정작 [다음]을 가린 확인창 문구는 없었다).
        # 라벨(본문앞부분=)은 error_logs.php 화면이 이 형식을 정규식으로 쪼개 보여주므로 그대로 둔다 — 안에 담는 내용만 바꿨다.
        parts.append('본문앞부분=' + _describe_screen_for_failure(driver))
    except Exception as e:
        parts.append(f'본문=(확인불가:{e})')
    return ' / '.join(parts)


# [2026-11-28 신규 — 사용자 요청 "무의미한 진단결과 말고 정확히 진단"] 실패 순간 "사람이 화면을 봤다면 알아챘을 것"을 글자로 옮긴다:
# ① 떠 있는 안내창(문구+버튼 이름) ② 화면을 가리는 막(#_modal)이 켜져 있는지 ③ 목록 선택칸이 몇 개 중 몇 개 체크됐는지 ④ 화면 구역 제목(=어느 단계인지)
# ⑤ 안내창이 없을 때만 본문 영역의 글자. 상단 메뉴·페이지 전체 글자는 일부러 뺀다(위 _diag_snapshot 주석). 모두 "보이는 것"만 읽는다.
# ⚠️ 목록 선택칸은 화면 구조를 직접 못 보고(캡처 미확인) 라벨 글자("전체선택"/"선택")로만 센다 — 구역별로 나누지 않는 이유다. 해석은 읽는 사람이 한다.
_DESCRIBE_SCREEN_JS = r"""
var base = arguments[0];
function vis(e) {
  if (!e) return false;
  var r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
}
function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
var out = {popups: [], mask: false, checks: null, main: null, hasBase: false};
// 떠 있는 안내창: 가장 바깥 w2window만 (안쪽 body/content/wframe은 같은 글자가 반복돼 노이즈)
Array.prototype.slice.call(document.querySelectorAll('div.w2window')).forEach(function (w) {
  if (!vis(w)) return;
  var p = w.parentElement;
  if (p && p.closest && p.closest('div.w2window')) return;
  var btns = [];
  w.querySelectorAll('a, button, input[type="button"]').forEach(function (b) {
    if (!vis(b)) return;
    var t = norm(b.innerText || b.value);
    if (t && t.length <= 12 && btns.indexOf(t) === -1) btns.push(t);
  });
  var text = norm(w.innerText);
  // 문구 끝에 붙은 버튼 글자("…하시겠습니까? 아니오예")를 모두 떼어낸다 — 버튼이 여러 개라 한 번만 훑으면 앞 버튼이 남는다
  var trimmed = true;
  while (trimmed) {
    trimmed = false;
    btns.forEach(function (b) { if (text.length > b.length && text.slice(-b.length) === b) { text = norm(text.slice(0, -b.length)); trimmed = true; } });
  }
  out.popups.push({text: text.slice(0, 220), buttons: btns});
});
var mask = document.getElementById('_modal');
out.mask = !!(mask && getComputedStyle(mask).display !== 'none');
var root = base ? document.getElementById(base) : null;
out.hasBase = !!root;
if (root) {
  var whole = 0, wholeOn = 0, item = 0, itemOn = 0;
  root.querySelectorAll('input[type="checkbox"]').forEach(function (c) {
    if (!vis(c) && !(c.parentElement && vis(c.parentElement))) return;
    var lab = norm((document.querySelector('label[for="' + c.id + '"]') || {}).textContent || (c.parentElement ? c.parentElement.textContent : ''));
    if (lab.indexOf('전체선택') !== -1) { whole++; if (c.checked) wholeOn++; }
    else if (lab === '선택') { item++; if (c.checked) itemOn++; }
  });
  if (whole + item > 0) out.checks = {whole: whole, wholeOn: wholeOn, item: item, itemOn: itemOn};
  if (!out.popups.length) out.main = norm(root.innerText).slice(0, 300);
}
return JSON.stringify(out);
"""


def _describe_screen_for_failure(driver):
    """실패 메시지에 붙일 "지금 화면에 무엇이 있나"를 한 줄 글자로 만든다(_DESCRIBE_SCREEN_JS 설명 참고).
    등기소 본문 영역(BASE)이 없는 화면(보안프로그램 설치 안내 등)이면 예전처럼 페이지 글자 앞부분으로 대신한다."""
    raw = driver.execute_script(_DESCRIBE_SCREEN_JS, BASE)
    info = json.loads(raw)
    pieces = []
    for pop in info.get('popups') or []:
        pieces.append(f'[떠 있는 안내창] "{pop.get("text", "")}" 버튼={"/".join(pop.get("buttons") or []) or "(없음)"}')
    if info.get('mask'):
        pieces.append('[화면 가림막 켜짐 — 뒤쪽 버튼은 눌러도 안 먹힘]')
    try:
        titles = _visible_section_titles(driver)
    except Exception:
        titles = []
    if titles:
        pieces.append(f'[화면 구역 제목] {titles}')
    checks = info.get('checks')
    if checks:
        pieces.append(f'[선택칸] 전체선택 {checks["wholeOn"]}/{checks["whole"]}개 체크, 항목선택 {checks["itemOn"]}/{checks["item"]}개 체크')
    if info.get('main'):
        pieces.append(f'[본문영역] {info["main"]}')
    if not info.get('hasBase'):
        body = driver.execute_script("return document.body ? document.body.innerText : '';") or ''
        pieces.append('[페이지 글자 앞부분] ' + body.strip()[:400].replace('\n', ' '))
    return ' '.join(pieces) if pieces else '(보이는 안내창·구역 제목·본문 없음)'


def _exception_location(exc, max_frames=3):
    """예외가 난 곳을 "함수:줄 ← 함수:줄"로 돌려준다(우리 코드 줄만, 셀레니움 내부 줄은 뺀다). [2026-11-28 신규] 예전엔 "자동화 중 오류(...)"에
    예외 종류·셀레니움 메시지만 있어서 #2394처럼 어느 단계에서 났는지 로그만으로 알 수 없었다. 못 구하면 빈 글자."""
    try:
        # 파일 이름만 비교한다 — exe(PyInstaller)로 묶여 돌 때는 기록된 경로와 __file__ 경로가 달라 전체 경로 비교는 항상 빗나간다
        here = os.path.basename(__file__)
        frames = [f for f in traceback.extract_tb(exc.__traceback__) if os.path.basename(f.filename) == here]
        return ' ← '.join(f'{f.name}:{f.lineno}' for f in reversed(frames[-max_frames:]))
    except Exception:
        return ''


# [2026-11-20 신규 — 사용자 요청 "일괄연장 중 등기부 발급 실패의 정확한 원인 진단"] [다음]을 눌렀는데 화면 제목이 안 바뀌는(정체) 순간의 증거를 남긴다.
# 배경: 2026-11-20 11:04 매물 668956이 "(주민)등록번호 공개여부 확인" 화면에서 [다음]을 5번 눌러도 안 넘어가 실패했는데, 같은 매물·같은 화면이 11:12에는 한 번에
# 통과해 원인을 확정하지 못했다(진행 로그에는 제목과 클릭 시간뿐이었다). 아래는 그 순간 화면이 어떤 상태였는지(팝업·버튼 상태·버튼을 가린 요소·스크린샷)를 남긴다.
# 이 함수는 진단 전용이라 어떤 오류가 나도 발급 흐름을 막지 않는다(호출부가 결과를 쓰지 않는다).
_STALL_DIAG_JS = r"""
var btnId = arguments[0];
function vis(e) {
  if (!e) return false;
  var r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0';
}
function desc(e) { return e ? (e.tagName + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).slice(0, 3).join('.') : '')) : null; }
var out = {url: location.href, ready: document.readyState, active: desc(document.activeElement)};
var btn = document.getElementById(btnId);
if (btn) {
  var r = btn.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  var top = document.elementFromPoint(cx, cy);
  out.btn = {visible: vis(btn), disabled: !!btn.disabled || btn.getAttribute('aria-disabled') || null, cls: String(btn.className).slice(0, 90),
             rect: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
             hit: desc(top), hitIsBtn: !!top && (top === btn || btn.contains(top)), viewport: [innerWidth, innerHeight]};
} else { out.btn = null; }
var pops = [];
var seenPopupTexts = {};
document.querySelectorAll('[role="dialog"], [id*="popup"], [id*="Popup"], [class*="popup"], [class*="layer"], [class*="alert"], [class*="modal"], [class*="w2window"], [class*="message"]').forEach(function (e) {
  if (!vis(e)) return;
  // [2026-11-28] html/body는 "[class*=modal]"(HTML.w2modalopenedbody)로 걸려 상단 메뉴 글자 전체를 안내창 문구처럼 남겼고(2026-11-26 #2395 로그),
  // 같은 안내창이 바깥→안쪽 5겹으로 똑같은 글자를 반복했다 — 둘 다 거른다(안내창 문구 자체는 _describe_screen_for_failure가 더 정확히 남긴다).
  if (e === document.documentElement || e === document.body) return;
  var t = (e.innerText || '').replace(/\s+/g, ' ').trim();
  if (!t || seenPopupTexts[t]) return;
  seenPopupTexts[t] = true;
  pops.push(desc(e) + ' : ' + t.slice(0, 220));
});
out.popups = pops.slice(0, 6);
var checks = [];
document.querySelectorAll('input[type="checkbox"], input[type="radio"]').forEach(function (e) {
  if (!vis(e) && !(e.parentElement && vis(e.parentElement))) return;
  var lab = (document.querySelector('label[for="' + e.id + '"]') || {}).textContent || (e.parentElement ? e.parentElement.textContent : '');
  checks.push((e.checked ? '[v] ' : '[ ] ') + String(lab || e.id).replace(/\s+/g, ' ').trim().slice(0, 40));
});
out.inputs = checks.slice(0, 12);
return JSON.stringify(out);
"""


def _capture_stall_diagnostics(driver, titles, stall_number, stall_label=None):
    # stall_label: 로그·파일명에 "N회째" 대신 쓸 이름(정체가 아닌 다른 순간의 증거를 남길 때 — 예: 모달 막이 안 사라질 때)
    label = stall_label or f'{stall_number}회째'
    try:
        raw = driver.execute_script(_STALL_DIAG_JS, f'{BASE}_btn_next')
        print(f'[진단-정체 {label}] 화면제목={titles} / 상태={raw}', flush=True)
        print(f'[진단-정체 {label}] 화면 설명: {_describe_screen_for_failure(driver)}', flush=True)
    except Exception as e:
        print(f'[진단-정체 {label}] 화면 상태를 읽지 못함({type(e).__name__}): {str(e).strip().splitlines()[0][:160] if str(e).strip() else ""}', flush=True)
    try:
        # 스크린샷은 이 자식 프로세스의 임시폴더(끝나면 지워짐)가 아니라 PC에 계속 남는 위치에 둔다 — 로컬도우미 PC 사본 폴더와 같은 이름 아래 iros_diag
        base_dir = os.path.join(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir(), 'Prorealtor', 'iros_diag')
        os.makedirs(base_dir, exist_ok=True)
        path = os.path.join(base_dir, f'정체_{time.strftime("%Y%m%d_%H%M%S")}_{label}.png')
        if driver.save_screenshot(path):
            print(f'[진단-정체 {label}] 화면 스크린샷 저장: {path}', flush=True)
        else:
            print(f'[진단-정체 {label}] 스크린샷 저장 실패(저장 함수가 False 반환)', flush=True)
    except Exception as e:
        print(f'[진단-정체 {label}] 스크린샷 저장 실패({type(e).__name__}): {str(e).strip().splitlines()[0][:160] if str(e).strip() else ""}', flush=True)


# [2026-10-20 신규 — 사용자 요청 "등기부등본 발급 속도 개선", 실측 근거] 화면의 버튼·링크(500여 개)를 웹드라이버로 하나씩
# "보이니? 글자가 뭐니?" 묻는 순회는 한 번에 0.3~2.8초가 걸렸다(등기소 실화면 실측: 홈 진입 버튼 찾기 0.9~2.8초, 열람 전 "닫기"
# 확인 2.6초, 검색 버튼 0.33초). 같은 판정을 브라우저 안에서 자바스크립트 한 번으로 하면 4ms 안팎이고, 같은 요소를 찾는 것도
# 실화면에서 확인했다. "보인다"의 판정은 셀레니움 is_displayed()가 실제로 브라우저에 넣어 돌리는 판정 코드(셀레니움 패키지의
# isDisplayed.js)를 그대로 가져다 쓴다 — 처음엔 크기·visibility·opacity·overflow 잘림을 직접 흉내 냈는데, 실화면 45종 버튼 전수비교에서
# 접힌 상단메뉴 "부동산"·"도움말" 링크가 한 건씩 계속 갈려서(흉내로는 끝차이가 남는다) 판정 코드 자체를 공유하는 쪽으로 바꿨다.
# 글자는 호출부가 원래 쓰던 순서대로 고른다(text_sources: 'text'=화면에 보이는 글자(innerText), 'value', 'title').
# 판정 코드를 못 불러오거나 자바스크립트가 실패하면 예전처럼 하나씩 묻는 방식으로 돌아간다(느리지만 결과는 같다).
_FIND_FIRST_VISIBLE_ELEMENT_BY_TEXT_JS = """
var css = arguments[0], exactText = arguments[1], pattern = arguments[2] ? new RegExp(arguments[2]) : null;
var root = arguments[3] ? document.getElementById(arguments[3]) : document, sources = arguments[4];
if (!root) return null;
var shown = (__SELENIUM_IS_DISPLAYED_ATOM__);
function textOf(e) {
  for (var i = 0; i < sources.length; i++) {
    var v = sources[i] === 'text' ? e.innerText : (sources[i] === 'value' ? (typeof e.value === 'string' ? e.value : '') : e.getAttribute(sources[i]));
    if (v) return String(v);
  }
  return '';
}
var els = root.querySelectorAll(css);
for (var i = 0; i < els.length; i++) {
  var e = els[i];
  if (!shown(e)) continue;
  var t = textOf(e).trim();
  if ((exactText !== null && t === exactText) || (pattern && pattern.test(t))) return e;
}
return null;
"""


_find_first_visible_element_by_text_script = None  # 판정 코드를 끼워 넣은 완성 스크립트(처음 한 번만 만든다), 못 만들면 ''


def _find_first_visible_element_by_text(driver, css_selector, exact_text=None, text_pattern=None, root_id=None,
                                        text_sources=('text', 'value', 'title')):
    """화면에 보이는 요소 중 글자가 exact_text와 같거나 text_pattern(정규식 문자열 — 자바스크립트·파이썬 공통 문법만 쓸 것)에 맞는 첫
    요소를 돌려준다(없으면 None). root_id를 주면 그 id 요소 안에서만 찾는다. 위 _FIND_FIRST_VISIBLE_ELEMENT_BY_TEXT_JS 설명 참고."""
    global _find_first_visible_element_by_text_script
    if _find_first_visible_element_by_text_script is None:
        try:
            # 셀레니움 자신이 is_displayed()용으로 읽는 것과 같은 파일·같은 방법(selenium/webdriver/remote/webelement.py의 _load_js)
            atom = pkgutil.get_data('selenium.webdriver.remote', 'isDisplayed.js').decode('utf8')
            _find_first_visible_element_by_text_script = _FIND_FIRST_VISIBLE_ELEMENT_BY_TEXT_JS.replace('__SELENIUM_IS_DISPLAYED_ATOM__', atom)
        except Exception as e:
            print(f'[진행] 보이는지 판정 코드를 불러오지 못해 예전 방식(하나씩 확인)으로 버튼을 찾음: {e}', flush=True)
            _find_first_visible_element_by_text_script = ''
    if _find_first_visible_element_by_text_script:
        try:
            return driver.execute_script(_find_first_visible_element_by_text_script, css_selector, exact_text, text_pattern,
                                         root_id, list(text_sources))
        except (StaleElementReferenceException, UnexpectedAlertPresentException, NoSuchWindowException, InvalidSessionIdException):
            raise  # 호출부가 원래 이 예외들을 처리하던 그대로 둔다(창이 닫힌 경우 = 사용자 취소 판정 포함)
        except Exception as e:
            print(f'[진행] 버튼 찾기 자바스크립트 실패({type(e).__name__}) — 예전 방식(하나씩 확인)으로 다시 찾음', flush=True)
    # 예전 방식 — 위 자바스크립트와 같은 판정을 웹드라이버로 하나씩 묻는다
    pattern = re.compile(text_pattern) if text_pattern else None
    if root_id:
        css_selector = ', '.join(f'#{root_id} {part.strip()}' for part in css_selector.split(','))
    for el in driver.find_elements(By.CSS_SELECTOR, css_selector):
        try:
            if not el.is_displayed():
                continue
            text = ''
            for source in text_sources:
                text = el.text if source == 'text' else el.get_attribute(source)
                if text:
                    break
            text = (text or '').strip()
            if (exact_text is not None and text == exact_text) or (pattern and pattern.search(text)):
                return el
        except StaleElementReferenceException:
            continue
    return None


# [2026-10-24 신규 — 사용자 지적 "임의로 시간을 줄이거나 늘리지 말고 다음 단계 준비가 될 때까지 대기하게 하는 게 근본 수정" / 682343 실패]
# 폴링 루프("준비될 때까지 확인")가 "요소 찾기 → 보이는지 묻기" 두 단계인데, 그 사이에 등기소가 화면을 다시 그리면 찾은 요소가 낡은 참조가
# 되어 StaleElementReferenceException으로 자동화 전체가 죽었다(682343: 로그인 버튼을 누른 순간 캡차 칸 확인 중 사망, 10/20 확인 간격을
# 0.25초로 줄인 뒤 걸릴 확률이 커졌지만 간격과 무관하게 원래 있던 결함). 낡은 참조는 오류가 아니라 "화면이 바뀌는 중 = 아직 준비 안 됨"
# 신호이므로, 새 화면에서 다시 찾아보고(StaleElement일 때만 즉시 재시도 — 시간을 기다리지 않는다), 그래도 안 되면 None(=준비 안 됨)으로
# 돌려준다. 호출부의 폴링 루프가 최대 대기 안에서 계속 다시 본다. 시간 값은 호출부의 "최대 대기"(안전장치)만 남는다.
STALE_REFIND_ATTEMPTS = 5   # 한 번 확인하는 동안 화면이 이만큼 연달아 다시 그려지는 일은 없다고 본다 — 넘으면 이번 확인은 "아직 준비 안 됨"


def _find_visible_or_none(driver, by, selector):
    """find_element + is_displayed를 한 묶음으로. 보이는 요소를 돌려주고, 없음·숨겨짐·찾는 사이 화면이 다시 그려져 낡은 참조가 됨은
    모두 None(= 아직 준비 안 됨). 알림창(UnexpectedAlertPresentException)·창 닫힘(NoSuchWindow 등)은 호출부가 원래 처리하던 대로 그대로 던진다."""
    for _ in range(STALE_REFIND_ATTEMPTS):
        try:
            element = driver.find_element(by, selector)
            return element if element.is_displayed() else None
        except NoSuchElementException:
            return None
        except StaleElementReferenceException:
            continue  # 찾은 직후 화면이 다시 그려짐 — 새 화면에서 다시 찾는다
    return None


# [2026-10-24 신규 — 사용자 지시 "임의로 시간을 줄이거나 늘리지 말고 다음 단계 준비가 될 때까지 대기"] 고정 대기(time.sleep) 대신 "준비 신호가 참이
# 될 때까지" 기다린다. 신호가 참이 되는 즉시 돌아오고, max_seconds는 신호가 끝내 안 올 때의 안전장치일 뿐이다(그때는 예전처럼 그냥 계속 진행하고
# 진행로그에 남긴다 — 신호 선택이 틀렸는지 로그로 알아볼 수 있게). 확인 중 화면이 다시 그려져 요소가 사라지거나 낡아지는 것(NoSuchElement·
# StaleElement)은 "아직 준비 안 됨"이고, 알림창이 떠 있으면 걷어낸 뒤 다시 확인한다.
def _wait_until_ready(driver, condition, max_seconds, label='', poll_seconds=0.1, report_timeout=True):
    """@return (준비됐는가, 걸린 초)"""
    started_at = time.time()
    while True:
        try:
            if condition():
                return True, time.time() - started_at
        except (NoSuchElementException, StaleElementReferenceException):
            pass
        except UnexpectedAlertPresentException:
            try:
                _dismiss_alert_if_present(driver)
            except Exception:
                pass
        if time.time() - started_at >= max_seconds:
            break
        time.sleep(poll_seconds)
    if report_timeout:
        print(f'[진행] 준비 신호 없이 최대 대기({max_seconds}초)가 지나 계속 진행 — {label}', flush=True)
    return False, time.time() - started_at



# WebSquare 컴포넌트가 가진 "값"(화면 글자가 아니라 사이트 내부 모델의 값)이 기대값과 같은지. 입력칸에 글자를 쳐도 사이트가 그 값을 내부에 확정하기
# 전에는 검색 버튼이 옛 값을 쓸 수 있어서, 예전엔 입력 뒤 0.3~0.6초를 고정으로 쉬었다 — 그 확정 여부를 직접 물어본다.
# 'ok' 같음 / 'diff' 다름(아직 확정 전이거나 사이트가 값을 다듬어 저장) / 'nocomp' 컴포넌트를 못 찾음(이 방법으로는 판단 불가).
_WEBSQUARE_VALUE_STATE_JS = """
var c = window.$p && window.$p.getComponentById(arguments[0]);
if (!c || typeof c.getValue !== 'function') return 'nocomp';
return String(c.getValue()) === String(arguments[1]) ? 'ok' : 'diff';
"""


def _wait_for_typed_value_committed(driver, element, expected, label, fallback_sleep, max_seconds=1.5):
    """입력칸에 친 값이 사이트 내부에 확정될 때까지 기다린다. 확정 여부를 물어볼 수 없는 칸이면(nocomp) 예전처럼 fallback_sleep만큼 쉰다.
    @return bool 확정을 확인했으면 True"""
    try:
        element_id = element.get_attribute('id') or ''
    except Exception:
        element_id = ''
    comp_id = re.sub(r'___input$', '', element_id)
    first_state = driver.execute_script(_WEBSQUARE_VALUE_STATE_JS, comp_id, expected) if comp_id else 'nocomp'
    if first_state == 'nocomp':
        time.sleep(fallback_sleep)
        return False
    ready, _ = _wait_until_ready(driver, lambda: driver.execute_script(_WEBSQUARE_VALUE_STATE_JS, comp_id, expected) == 'ok', max_seconds,
                                 label=f'{label} 값 확정')
    return ready


def _find_first_visible(driver, css_selectors):
    for sel in css_selectors:
        try:
            el = driver.find_element(By.CSS_SELECTOR, sel)
            if el.is_displayed():
                return el
        except NoSuchElementException:
            continue
    return None


def _visible_section_titles(driver):
    # 이 함수는 흐름 곳곳의 폴링 루프에서 반복 호출된다 — 여기서 alert 방어를 해두면 자동화 도중
    # 언제 alert가 떠도(위 _dismiss_alert_if_present() 주석 참고) 다음 폴링에서 자연히 걷힌다.
    #
    # [2026-09-28 추가 — 일괄발급 실사용 재현으로 확인] driver.find_elements()로 section 목록을 가져온
    # "직후"에 화면이 다음 단계로 넘어가면서 WebSquare가 그 DOM을 통째로 교체하는 경우가 있다 —
    # 그 사이에 낀 s.is_displayed()/s.find_elements() 호출이 StaleElementReferenceException으로
    # 죽어서 함수 전체가 예외를 던졌다(등기기록유형 선택 직후 재현). 호출부는 이미 "제목을 하나도
    # 못 읽으면 아직 로딩 중"으로 보고 재시도하는 구조라(PASS_THROUGH_TITLES 폴링 루프 참고),
    # 그 관례에 맞춰 stale이 뜬 요소만 조용히 건너뛴다 — 화면이 막 바뀌는 중이라는 신호일 뿐이므로
    # 함수를 죽이는 대신 지금까지 읽은 제목만이라도 돌려준다.
    _dismiss_alert_if_present(driver)
    titles = []
    try:
        sections = driver.find_elements(By.CSS_SELECTOR, f'#{BASE} section')
    except StaleElementReferenceException:
        return titles
    for s in sections:
        try:
            if not s.is_displayed():
                continue
            for h4 in s.find_elements(By.TAG_NAME, 'h4'):
                t = h4.text.strip()
                if t:
                    titles.append(t)
        except StaleElementReferenceException:
            continue
    return titles


def _wait_for_section_titles_to_change(driver, titles_before_click, max_seconds=1.5, settle_seconds=0.3):
    """[2026-10-20 신규 — 사용자 요청 "등기부등본 발급 속도 개선"] [다음]을 누른 뒤의 대기. 예전엔 무조건 1.5초를 쉬고 다음 화면을
    봤다(정상 흐름에서 2번 — 등기기록유형 선택 → 공개여부 확인 → 결제대상 확인). 대신 화면 제목이 클릭 전과 달라지는지(빈 제목 =
    로딩 중으로 바뀐 것도 포함) 0.2초마다 보다가, 바뀌면 settle_seconds만 더 쉬고 돌아온다 — 새 화면의 버튼이 막 붙는 사이에 누르지
    않게 하기 위한 여유다. max_seconds(예전 고정값 1.5초) 안에 안 바뀌면 예전과 똑같이 그냥 돌아와서, 호출부 루프가 화면을 다시
    판별한다 — 그래서 예전보다 늦어지거나 흐름이 달라지는 경우는 없다.
    @return float 제목이 바뀌기까지 걸린 초(안 바뀌었으면 None) — 진행로그·측정용"""
    started_at = time.time()
    while time.time() - started_at < max_seconds:
        time.sleep(0.2)
        if _visible_section_titles(driver) != titles_before_click:
            changed_after = time.time() - started_at
            time.sleep(settle_seconds)
            return changed_after
    return None


def _home_entry_button(driver):
    _dismiss_alert_if_present(driver)  # 접속 직후에도 alert가 뜬 사례가 실측됨(2026-09-07)
    # [2026-10-20 변경 — 속도 개선] 링크·버튼 528개를 하나씩 묻던 순회(0.9~2.8초)를 자바스크립트 1회로 바꿨다 —
    # 판정(보이는 a/button 중 화면 글자가 "부동산 열람·발급" 패턴)은 그대로다(_find_first_visible_element_by_text 설명 참고).
    try:
        return _find_first_visible_element_by_text(driver, 'a, button', text_pattern=r'부동산\s*열람.?발급', text_sources=('text',))
    except Exception:
        return None  # 페이지가 막 바뀌는 중 등 — 호출부(wait.until)가 다시 부른다


def _next_button(driver):
    _dismiss_alert_if_present(driver)
    return _find_visible_or_none(driver, By.ID, f'{BASE}_btn_next')  # [2026-10-24] 화면이 다시 그려져도 죽지 않게 — _find_visible_or_none 설명 참고


# [2026-11-25] 등기소 "용도 및 추가사항 선택" 화면의 추가사항 체크박스 3종(2026-11-25 실화면 확인 — 같은 화면, id는
# ..._chk_rgs_mttr_cls_input_0/1/2, 라벨 글자는 아래 키와 같음). 값은 라벨을 찾는 정규식이다 — id가 아니라 라벨 글자로 찾는다(id 순서가
# 사이트 개편으로 바뀔 수 있어서). 키 이름은 화면 글자 그대로 쓴다(프로중개인 payload의 extra_lists 값과 같음).
# ⚠️ chrome_extension/iros_autofill/content_iros.js의 REGISTER_EXTRA_LIST_PATTERNS와 같은 목록 — 하나를 고치면 반드시 다른 하나도 맞출 것.
REGISTER_EXTRA_LIST_PATTERNS = {
    '공동담보/전세목록': r'공동담보|전세목록',
    '매매목록': r'매매목록',
    '영구보존문서목록': r'영구보존',
}
# 직원이 아무것도 고르지 않은(payload에 extra_lists가 없는 자동 발급 등) 경우의 기본값 — 2026-11-19부터 항상 체크해 온 공동담보만 유지한다.
DEFAULT_REGISTER_EXTRA_LISTS = ['공동담보/전세목록']
# [2026-11-29] 항목을 직접 골라야 하는 추가사항 목록 → 등기소 화면의 구역(<section><h4>) 제목 글자. 이 두 목록을 체크하면 등기소가 다음 화면에서 목록 항목을 고르게 하고,
# 하나도 안 고르면 "매매목록 선택되지 않았습니다. 그대로 진행하시겠습니까?" 안내창을 띄운다(272628 실패 — 2026-11-29 진행로그·스크린샷으로 확인).
# 공동담보/전세목록은 같은 화면에 구역이 있어도 안내창이 뜨지 않았다(항목을 고르게 하지 않는 것으로 보임 — 이번 로그로는 거기까지만 확인).
EXTRA_LISTS_NEEDING_ITEM_SELECTION = {'매매목록': '매매목록', '영구보존문서목록': '영구보존문서목록'}
# 등기소 열람수수료(원) — 결제 전 결제대상 화면의 줄 금액이 이 값과 다르면 자동으로 결제하지 않고 멈춘다(추가사항 목록·항목 선택이 금액에 영향을 주는지 모르기 때문).
# 2026-11 인상 후 1,100원(2026-11-25 실측).
# ⚠️ web/_shared/document_issue_request.js의 IROS_VIEW_FEE_WON, chrome_extension/iros_autofill/content_iros.js의 같은 이름 상수와 같은 값 — 또 바뀌면 셋 다 고칠 것.
IROS_VIEW_FEE_WON = 1100


def _ensure_register_extra_lists_checked(driver, wanted_lists):
    """[2026-11-25 변경 — 사용자 요청] 직원이 고른 추가사항 목록(공동담보/전세목록·매매목록·영구보존문서목록)을 모두 체크한다.

    [원래: _ensure_joint_collateral_list_checked — 2026-11-19, 공동담보(전세)목록만 항상 체크]
    [왜 공동담보를 항상 체크했나] 이 옵션을 한 번도 체크하지 않아, 공동담보 근저당이 있는 등기부도 PDF에 【공동담보목록】 표가
    빠져 있었다(NAS 등기부 31건 중 30건 — 전세 안전성 판정이 근저당을 과대 집계할 수 있었음). 공동담보가
    없는 등기부에서는 체크해도 목록이 안 나올 뿐이라, 있을 때만 체크하는 조건 판단 대신 "항상 체크"로 했다.
    [왜 선택식으로 바꿨나] 매매목록·영구보존문서목록도 필요할 때가 있어 직원이 발급 때 고르게 했다. 체크하지 않은 목록은 건드리지 않는다
    (이미 체크돼 있어도 끄지 않음 — 등기소가 기본으로 체크해 둔 것을 임의로 끄지 않기 위함).
    [확인된 사실] 3개 체크박스는 등기기록유형 선택과 같은 화면에 있다(2026-11-25 실화면). 공동담보만 체크했을 때 열람수수료는 1,100원이었다.
    [추정 — 직접 확인 필요] 매매목록·영구보존문서목록이 PDF에 실제로 붙는지는 결제·열람까지 가지 않아 확인하지 못했다.
    못 찾거나 못 눌러도 여기서는 멈추지 않고 결과만 돌려준다 — 직원이 명시적으로 고른 경우에 중단할지는 호출부가 정한다.
    ⚠️ 이 로직은 chrome_extension/iros_autofill/content_iros.js의 ensureRegisterExtraListsChecked()와 같은 동작을
    한다 — 하나를 고치면 반드시 다른 하나도 맞출 것.

    @param wanted_lists  체크할 목록 이름 리스트(REGISTER_EXTRA_LIST_PATTERNS의 키)
    @return {목록이름: 'checked'|'already'|'notfound'|'failed'|'error'}
    """
    results = {}
    try:
        boxes = []  # (체크박스, 라벨 요소, 라벨 글자)
        for box in driver.find_elements(By.CSS_SELECTOR, 'input[type="checkbox"]'):
            box_id = box.get_attribute('id') or ''
            labels = driver.find_elements(By.CSS_SELECTOR, f'label[for="{box_id}"]') if box_id else []
            text = (labels[0].text if labels else '') or (box.find_element(By.XPATH, '..').text or '')
            boxes.append((box, labels[0] if labels else None, text))
        for name in wanted_lists:
            pattern = REGISTER_EXTRA_LIST_PATTERNS.get(name)
            found = next(((b, l) for (b, l, t) in boxes if pattern and re.search(pattern, t)), None)
            if found is None:
                print(f'[진행] 추가사항 "{name}" 체크박스를 찾지 못했습니다', flush=True)
                results[name] = 'notfound'
                continue
            box, label = found
            if box.is_selected():
                print(f'[진행] 추가사항 "{name}"은 이미 체크돼 있습니다', flush=True)
                results[name] = 'already'
                continue
            # WebSquare 체크박스는 input을 직접 누르면 안 먹히는 경우가 있어 라벨(없으면 input)을 누른다
            _click_with_fallback(driver, label or box)
            _wait_until_ready(driver, box.is_selected, 2.0, label=f'추가사항 {name} 체크')
            if box.is_selected():
                print(f'[진행] 추가사항 "{name}" 체크 완료', flush=True)
                results[name] = 'checked'
            else:
                print(f'[진행] 추가사항 "{name}"을 체크하지 못했습니다', flush=True)
                results[name] = 'failed'
    except Exception as e:
        # 이 옵션은 부가 기능이라 어떤 오류가 나도 여기서 예외를 밖으로 내지 않는다(남은 목록은 'error'로 표시)
        print(f'[진행] 추가사항 체크 중 오류({type(e).__name__})', flush=True)
        for name in wanted_lists:
            results.setdefault(name, 'error')
    return results


# 제목(<h4>) 바로 뒤 ~ 다음 제목 앞 사이의 체크박스를 "전체선택(머리)"과 "항목(선택)"으로 가른다 — 라벨 글자 기준은 _DESCRIBE_SCREEN_JS(실화면에서 전체선택 2·항목 5로 읽힌 것 확인)와 같다.
# [2026-11-29 수정 — 실화면 재시험으로 확인] 처음엔 제목이 든 <section> 안에서 체크박스를 찾았는데, 실제 화면에서는 항목 표가 제목 구역 안이 아니라 그 바깥에 있어 하나도 못 찾았다("고를 항목이 없어 그대로 진행"
# → 등기소가 "매매목록 선택되지 않았습니다"로 다시 막음). 그래서 DOM 안팎과 무관하게 문서 순서로 "이 제목 다음에 나오는 체크박스"를 그 제목의 것으로 본다.
_LIST_SECTION_CHECKBOXES_JS = r"""
var target = arguments[0];
var base = document.getElementById(arguments[1]);
function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
function vis(e) {
  if (!e) return false;
  var r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
}
var titles = Array.prototype.slice.call(base.querySelectorAll('section h4')).filter(vis);
var idx = titles.indexOf(target);
var next = idx >= 0 ? titles[idx + 1] : null;
var headers = [], items = [];
base.querySelectorAll('input[type="checkbox"]').forEach(function (c) {
  if (!(target.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING)) return;          // 이 제목보다 앞에 있는 칸
  if (next && (next.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING)) return;     // 다음 제목 뒤에 있는 칸
  if (!vis(c) && !(c.parentElement && vis(c.parentElement))) return;
  var lab = norm((document.querySelector('label[for="' + c.id + '"]') || {}).textContent || (c.parentElement ? c.parentElement.textContent : ''));
  if (lab.indexOf('전체선택') !== -1) headers.push(c);
  else if (lab === '선택') items.push(c);
});
return [headers, items];
"""


def _current_popup_texts(driver):
    """지금 떠 있는 등기소 안내창들의 문구를 읽는다(없으면 빈 리스트). _DESCRIBE_SCREEN_JS가 안내창 글자(버튼 글자는 뗀 것)를 이미 만들어 주므로 그 결과의 popups만 쓴다.
    화면을 막 갈아끼우는 중이라 읽지 못하면 빈 리스트 — 호출부는 "안내창 없음"으로 보고 원래 흐름을 이어간다."""
    try:
        info = json.loads(driver.execute_script(_DESCRIBE_SCREEN_JS, BASE))
        return [str(p.get('text') or '') for p in (info.get('popups') or [])]
    except Exception:
        return []


# ─────────────────────────────────────────────────────────────────────────────────────────────
# [2026-11-29 신규 — 사용자 요청] 영구보존문서(도면·신탁원부 등)의 사전음영화 신청 자동화.
# [실측한 흐름 — 매물 272628, 본섭 계정, 결제 없이 진행] 영구보존문서목록의 항목을 고르고 [다음]을 누르면 등기소가 "사전음영화 신청을 계속하시겠습니까?"(취소/확인)를 띄운다. [확인]을 누르면 결제가 아니라
# 별도의 "음영화 신청" 화면(제목 "영구보존문서 음영화 신청대상목록"·"음영화 신청인 정보입력")으로 넘어가고, 거기서 [신청] → "신청인 정보가 없거나…"(휴대폰 미입력 때만, 확인/취소) → "음영화신청이 완료되었습니다.
# 음영화 요청결과 화면으로 이동합니다."(확인) → "음영화 요청결과" 탭에 [처리중]으로 올라온다. 이 탭의 [상세]에서 신청번호·완료예정일시를 읽는다(272628: 일요일 접수에 완료예정 3일 뒤).
# 접수는 무료이고, 처리완료 뒤 같은 탭에서 열람수수료(1,100원)를 [결제]해 열람한다(수령은 아래 수령 함수 참고 — 이 파일은 접수까지).
# 휴대폰번호(선택 입력)를 넣고 SMS 수신 동의에 체크하면 완료 즉시 통지된다 — 번호는 호출부(payload.pre_imaging_phone)가 정한다. 비우면 통지 없이 접수된다.
# ─────────────────────────────────────────────────────────────────────────────────────────────
PRE_IMAGING_POPUP_KEY = '사전음영화'
_PRE_IMAGING_NO_NOTICE_POPUP_KEY = '신청인 정보가 없거나'
_PRE_IMAGING_DONE_POPUP_KEY = '음영화신청이 완료되었습니다'
_PRE_IMAGING_FORM_TITLE = '음영화 신청인 정보입력'

_FIND_POPUP_BUTTON_JS = r"""
var key = arguments[0], label = arguments[1];
function vis(e) { if (!e) return false; var r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }
var wins = Array.prototype.slice.call(document.querySelectorAll('div.w2window')).filter(vis).filter(function (w) {
  var p = w.parentElement; return !(p && p.closest && p.closest('div.w2window')); });
for (var i = 0; i < wins.length; i++) {
  var w = wins[i];
  if ((w.innerText || '').indexOf(key) === -1) continue;
  var cands = Array.prototype.slice.call(w.querySelectorAll('a, button, input[type="button"]')).filter(vis).filter(function (b) {
    return String(b.innerText || b.value || '').replace(/\s+/g, ' ').trim() === label; });
  if (cands.length) return cands[0];
}
return null;
"""

# 음영화 요청결과 표에서 이 부동산(고유번호)의 줄들 — 신청일시가 가장 늦은 줄의 [상세] 버튼을 함께 돌려준다
_PRE_IMAGING_ROWS_JS = r"""
var root = document.getElementById(arguments[0]), uniq = arguments[1];
function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
function vis(e) { var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }
var rows = [];
root.querySelectorAll('tr').forEach(function (tr) {
  var t = norm(tr.innerText);
  if (t.indexOf(uniq) === -1 || !vis(tr)) return;
  var btn = Array.prototype.slice.call(tr.querySelectorAll('a, button, input[type="button"]')).filter(function (b) {
    return norm(b.innerText || b.value) === '상세' && vis(b); })[0];
  if (!btn) return;
  var m = t.match(/(\d{4}-\d{2}-\d{2} \d{2}:\d{2})/);
  var st = t.match(/(접수|처리중|처리완료)/);
  rows.push({text: t, requested_at: m ? m[1] : '', status: st ? st[1] : '', btn: btn});
});
rows.sort(function (a, b) { return a.requested_at < b.requested_at ? 1 : (a.requested_at > b.requested_at ? -1 : 0); });
return rows;
"""


def _click_popup_button_by_text(driver, popup_key, button_label):
    """popup_key 글자가 든 안내창 안의 button_label 버튼을 누른다 — 창 안에서만 찾아 다른 "확인" 버튼을 잘못 누르지 않는다. 눌렀으면 True."""
    el = driver.execute_script(_FIND_POPUP_BUTTON_JS, popup_key, button_label)
    if el is None:
        return False
    _click_with_fallback(driver, el)
    return True


def _wait_for_popup_containing(driver, key, timeout):
    """key 글자가 든 안내창이 뜰 때까지(최대 timeout초) 기다린다. 떴으면 그 문구, 아니면 None."""
    end = time.time() + timeout
    while time.time() < end:
        for text in _current_popup_texts(driver):
            if key in text:
                return text
        time.sleep(0.2)
    return None


def _fill_pre_imaging_phone(driver, phone_digits):
    """신청인 정보(휴대폰번호)를 넣고 SMS 수신 동의에 체크한다 — 완료 즉시 통지를 받기 위함. 화면 칸 구성은 2026-11-29 실화면 확인: 식별번호 선택(010 등) + 나머지 번호 입력칸 + 'SMS 수신 동의' 체크박스."""
    digits = re.sub(r'[^0-9]', '', phone_digits or '')
    if len(digits) < 10 or not digits.startswith('01'):
        return False
    prefix, rest = digits[:3], digits[3:]
    Select(driver.find_element(By.ID, f'{BASE}_sel_ptbl_telno_idn_no_input_0')).select_by_visible_text(prefix)
    field = driver.find_element(By.ID, f'{BASE}_sbx_ptbl_telno_dtl___input')
    field.clear()
    field.send_keys(rest)
    consent = driver.find_element(By.ID, f'{BASE}_chk_sms_recv_yn_input_0')
    if not consent.is_selected():
        _click_checkbox_via_label_or_box(driver, consent)
        _wait_until_ready(driver, consent.is_selected, 2.0, label='SMS 수신 동의 체크')
    return bool(field.get_attribute('value')) and consent.is_selected()


def _read_pre_imaging_request_detail(driver, unique_no):
    """"음영화 요청결과" 탭에서 이 부동산의 가장 최근 신청 줄을 찾아 [상세]를 열어 신청번호·완료예정일시를 읽고 상세창을 닫는다(아무것도 바꾸지 않는다).
    @return {'request_no','expected_at','status','requested_at'} 또는 None"""
    rows = driver.execute_script(_PRE_IMAGING_ROWS_JS, BASE, unique_no) or []
    if not rows:
        return None
    newest = rows[0]
    _click_with_fallback(driver, newest['btn'])
    detail = _wait_for_popup_containing(driver, '음영화 신청내역', 6)
    # [2026-11-29 실제 시험으로 확인] 상세창은 제목이 먼저 뜨고 신청번호·완료예정일시 칸은 조금 뒤에 채워진다 — 제목만 보고 읽으면 신청번호가 비어 "접수는 됐는데 번호를 못 읽음"으로 실패했다(신청번호 2026-0254879).
    # 번호가 읽힐 때까지 최대 6초 더 기다려 다시 읽는다.
    if detail:
        fill_deadline = time.time() + 6
        while not re.search(r'신청번호\s*(\d{4}-\d+)', detail) and time.time() < fill_deadline:
            time.sleep(0.25)
            detail = next((x for x in _current_popup_texts(driver) if '음영화 신청내역' in x), detail)
    info = {'request_no': '', 'expected_at': '', 'status': newest.get('status', ''), 'requested_at': newest.get('requested_at', '')}
    if detail:
        m_no = re.search(r'신청번호\s*(\d{4}-\d+)', detail)
        m_at = re.search(r'완료예정일시\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})', detail)
        info['request_no'] = m_no.group(1) if m_no else ''
        info['expected_at'] = re.sub(r'\s+', ' ', m_at.group(1)) if m_at else ''
        _click_popup_button_by_text(driver, '음영화 신청내역', '창닫기')
    return info


def _request_pre_imaging(driver, phone=''):
    """[2026-11-29 신규] 지금 떠 있는 "사전음영화 신청을 계속하시겠습니까?" 안내창에서 시작해 영구보존문서 음영화 신청을 접수하고, 접수 결과(신청번호·완료예정일시)를 읽어 돌려준다. 결제는 하지 않는다.

    각 단계는 화면이 실제로 그 상태가 됐을 때만 다음으로 간다 — 예상과 다르면 멈추고 사유를 돌려준다(창은 호출부가 열어 둔다).
    @return {'ok': True, 'request_no','expected_at','status','requested_at','unique_no','notice_phone': bool} 또는 {'ok': False, 'message'}"""
    try:
        if not _click_popup_button_by_text(driver, PRE_IMAGING_POPUP_KEY, '확인'):
            return {'ok': False, 'message': '사전음영화 안내창의 [확인] 버튼을 찾지 못했습니다.'}
        # 음영화 신청 화면(대상 목록 + 신청인 정보 입력)
        _, _w = _wait_until_ready(driver, lambda: any(_PRE_IMAGING_FORM_TITLE in t for t in _visible_section_titles(driver)), 10.0, label='음영화 신청 화면', report_timeout=False)
        if not any(_PRE_IMAGING_FORM_TITLE in t for t in _visible_section_titles(driver)):
            return {'ok': False, 'message': f'음영화 신청 화면으로 넘어가지 않았습니다 — 화면: {_visible_section_titles(driver)}'}
        page_text = driver.execute_script("var r=document.getElementById(arguments[0]); return r ? r.innerText : '';", BASE) or ''
        m_unique = re.search(r'\d{4}-\d{4}-\d{6}', page_text)
        unique_no = m_unique.group(0) if m_unique else ''
        print(f'[진행] 음영화 신청 화면 도달 — 고유번호={unique_no or "읽지 못함"}', flush=True)
        notice_phone = False
        if phone:
            notice_phone = _fill_pre_imaging_phone(driver, phone)
            print(f'[진행] 음영화 신청인 휴대폰·SMS 수신동의 입력 {"완료" if notice_phone else "실패 — 통지 없이 진행"}', flush=True)
        apply_btn = driver.find_element(By.ID, f'{BASE}_btn_appl')
        _click_with_fallback(driver, apply_btn)
        # [신청] 뒤에는 휴대폰을 안 넣었을 때만 "신청인 정보가 없거나…" 확인창이 뜨고, 이어서 "음영화신청이 완료되었습니다" 안내가 뜬다 — 먼저 오는 쪽을 따른다.
        end = time.time() + 12
        done_text = None
        while time.time() < end:
            texts = _current_popup_texts(driver)
            if any(_PRE_IMAGING_DONE_POPUP_KEY in t for t in texts):
                done_text = next(t for t in texts if _PRE_IMAGING_DONE_POPUP_KEY in t)
                break
            if any(_PRE_IMAGING_NO_NOTICE_POPUP_KEY in t for t in texts):
                if phone and notice_phone:
                    return {'ok': False, 'message': '휴대폰번호를 넣었는데도 "신청인 정보가 없거나" 안내가 떴습니다 — 번호 입력이 반영되지 않았습니다(접수하지 않고 멈춤).'}
                _click_popup_button_by_text(driver, _PRE_IMAGING_NO_NOTICE_POPUP_KEY, '확인')   # 통지 없이 진행
            time.sleep(0.25)
        if done_text is None:
            return {'ok': False, 'message': f'"음영화신청이 완료되었습니다" 안내가 뜨지 않았습니다 — 접수 여부를 등기소 [음영화 요청결과]에서 확인해주세요. | {_diag_snapshot(driver)}'}
        _click_popup_button_by_text(driver, _PRE_IMAGING_DONE_POPUP_KEY, '확인')
        # 음영화 요청결과 탭 — 방금 접수한 줄이 보이길 기다린다
        _wait_until_ready(driver, lambda: bool(unique_no) and bool(driver.execute_script(_PRE_IMAGING_ROWS_JS, BASE, unique_no)), 12.0,
                          label='음영화 요청결과 줄', report_timeout=False)
        info = _read_pre_imaging_request_detail(driver, unique_no) if unique_no else None
        if not info or not info.get('request_no'):
            return {'ok': False, 'message': f'음영화 신청은 접수됐지만 신청번호를 읽지 못했습니다 — 등기소 [음영화 요청결과]에서 확인해주세요. | {_diag_snapshot(driver)}'}
        info.update({'ok': True, 'unique_no': unique_no, 'notice_phone': notice_phone})
        print(f'[진행] 음영화 신청 접수 완료 — 신청번호={info["request_no"]}, 완료예정={info["expected_at"]}, 처리상태={info["status"]}', flush=True)
        return info
    except Exception as e:
        return {'ok': False, 'message': f'음영화 신청 중 오류({type(e).__name__}): {e}'}


def _click_checkbox_via_label_or_box(driver, box):
    """WebSquare 체크박스는 input을 직접 누르면 안 먹히는 경우가 있어 라벨(없으면 input)을 누른다(_ensure_register_extra_lists_checked와 같은 방식)."""
    box_id = box.get_attribute('id') or ''
    labels = driver.find_elements(By.CSS_SELECTOR, f'label[for="{box_id}"]') if box_id else []
    _click_with_fallback(driver, labels[0] if labels else box)


def _select_all_items_of_extra_list_sections(driver, wanted_lists):
    """[2026-11-29 신규 — 사용자 요청 "선택된 목록들을 모두 함께 발급"] 직원이 고른 매매목록·영구보존문서목록의 항목을 전부 체크한다.

    [왜] 이 목록을 체크하면 등기소가 다음 화면에서 목록 항목을 고르게 하고, 하나도 안 고르면 "그대로 진행하시겠습니까?" 안내창으로 막아 발급이 실패했다(272628).
    "목록을 함께 받는다"는 선택의 뜻이 그 건물의 목록 전부이므로 머리의 [전체선택]을 누르고, 안 먹히면 항목을 하나씩 누른다.
    [확인 못 한 점] 항목을 골랐을 때 열람수수료가 달라지는지는 모른다 — 그래서 결제 전에 금액을 다시 확인해 기준(IROS_VIEW_FEE_WON)과 다르면 결제하지 않는다.
    @return {목록이름: 'all_selected'|'no_items'|'already_imaging'|'section_not_found'|'partial'|'error'}
    """
    results = {}
    for name in wanted_lists:
        key = EXTRA_LISTS_NEEDING_ITEM_SELECTION.get(name)
        if not key:
            continue
        try:
            target_title = None
            for h4 in driver.find_elements(By.CSS_SELECTOR, f'#{BASE} section h4'):
                try:
                    if h4.is_displayed() and key in (h4.text or ''):
                        target_title = h4
                        break
                except StaleElementReferenceException:
                    continue
            if target_title is None:
                results[name] = 'section_not_found'
                continue
            headers, items = driver.execute_script(_LIST_SECTION_CHECKBOXES_JS, target_title, BASE)
            if not items and not headers:
                results[name] = 'no_items'   # 고를 항목이 없는 목록 — 등기소도 안내창을 띄우지 않을 것으로 보지만, 그 부분은 진행하며 확인한다
                try:
                    all_checks = json.loads(driver.execute_script(_DESCRIBE_SCREEN_JS, BASE)).get('checks')
                except Exception:
                    all_checks = None
                print(f'[진행] 추가사항 "{name}": 고를 항목이 없어 그대로 진행 (화면 전체 선택칸 현황={all_checks})', flush=True)
                continue
            # [2026-11-29 실제 시험으로 확인] 이미 음영화 신청이 접수돼 처리 중인 영구보존문서는 등기소가 항목 체크박스를 비활성으로 두고 "체크박스가 비활성화된 영구보존문서는 현재 음영화 처리 중으로
            # 선택이 불가합니다"라고 안내한다(272628 — 같은 부동산에 다시 신청하려던 시험). 고를 수 없는 건 실패가 아니라 "이미 접수돼 기다리는 중"이므로, 고를 수 있는 항목만 고르고
            # 전부 비활성이면 'already_imaging'으로 알린다(음영화가 아닌 이유로 비활성이면 예전처럼 partial).
            selectable_items = [i for i in items if i.is_enabled()]
            if items and not selectable_items:
                section_text = driver.execute_script("var s=arguments[0].closest('section')||arguments[0].parentElement;return s?s.innerText:'';", target_title) or ''
                results[name] = 'already_imaging' if '음영화' in section_text else 'partial'
                print(f'[진행] 추가사항 "{name}" 항목 {len(items)}개가 모두 비활성 — ' + ('등기소가 음영화 처리 중이라고 안내함(이미 접수된 신청이 있음)' if results[name] == 'already_imaging' else '이유 불명'), flush=True)
                continue
            if headers and not all(i.is_selected() for i in selectable_items):
                _click_checkbox_via_label_or_box(driver, headers[0])
                _wait_until_ready(driver, lambda: all(i.is_selected() for i in selectable_items), 2.0, label=f'{name} 전체선택')
            for item_box in selectable_items:
                if not item_box.is_selected():
                    _click_checkbox_via_label_or_box(driver, item_box)
                    _wait_until_ready(driver, item_box.is_selected, 1.5, label=f'{name} 항목 선택')
            items = selectable_items
            selected_count = sum(1 for i in items if i.is_selected())
            results[name] = 'all_selected' if items and selected_count == len(items) else 'partial'
            print(f'[진행] 추가사항 "{name}" 항목 선택 — {selected_count}/{len(items)}개 체크 (전체선택 칸 {len(headers)}개)', flush=True)
            if results[name] == 'partial':
                # [2026-11-29] 항목을 다 못 골랐을 때 왜인지 바로 알 수 있게 칸의 비활성 여부와 목록 구역 글자를 남긴다(이미 음영화를 신청한 부동산에서 0/4로 막힌 사례 — 원인 미확인).
                try:
                    detail = driver.execute_script("var t=arguments[0];var s=t.closest('section')||t.parentElement;return JSON.stringify({disabled:Array.prototype.map.call(arguments[1],function(c){return !!c.disabled||c.getAttribute('aria-disabled')==='true'}),text:(s?s.innerText:'').replace(/\\s+/g,' ').slice(0,400)});", target_title, items)
                    print(f'[진단] "{name}" 항목 선택 미완료 상세: {detail}', flush=True)
                except Exception as diag_error:
                    print(f'[진단] "{name}" 미완료 상세 읽기 실패: {diag_error}', flush=True)
        except Exception as e:
            results[name] = 'error'
            print(f'[진행] 추가사항 "{name}" 항목 선택 중 오류({type(e).__name__}): {e}', flush=True)
    return results


def _read_row_view_fee_won(tr):
    """결제대상 표 한 줄의 열람수수료(원)를 읽는다 — 칸(td[data-col_id="view_fee"])을 못 찾거나 숫자가 없으면 None.
    (chrome_extension/iros_autofill/content_iros.js가 같은 칸을 cell(tr, 'view_fee')로 읽는다.)"""
    try:
        cell = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="view_fee"]')
        digits = re.sub(r'[^0-9]', '', cell.text or '')
        return int(digits) if digits else None
    except (NoSuchElementException, StaleElementReferenceException):
        return None


def _visible_result_rows(driver):
    tbody = None
    for cid in (f'{BASE}_grd_loc_srch_rslt_body_tbody', f'{BASE}_grd_smpl_srch_rslt_body_tbody'):
        try:
            el = driver.find_element(By.ID, cid)
        except NoSuchElementException:
            continue
        if el.is_displayed():
            tbody = el
            break
        if tbody is None:
            tbody = el
    if tbody is None:
        return []
    rows = []
    for tr in tbody.find_elements(By.TAG_NAME, 'tr'):
        style = tr.get_attribute('style') or ''
        if 'display: none' in style or 'display:none' in style:
            continue
        if tr.text.strip() == '':
            continue
        rows.append(tr)
    return rows


def _row_category_text(tr):
    for col in ('real_cls_name', 'real_cls_cd'):
        try:
            return tr.find_element(By.CSS_SELECTOR, f'td[data-col_id="{col}"]').text.strip()
        except NoSuchElementException:
            continue
    return ''


def _find_row_addr_cell(tr):
    """[2026-09-18 추가 — 실사용 재현으로 확인] 검색결과 줄에서 주소가 적힌 칸을 찾는다. 소재지번검색
    결과는 data-col_id="real_addr_prt"인데, 간편검색 결과는 같은 자리가 "rd_addr_prt"로 이름이
    다르다(직접 DOM으로 확인, 2026-09-18) — 매물 400603(간편검색 경로)에서 시/군/구·지번 좁히기가
    조용히 아무것도 못 찾아 그냥 통과되던 원인이었다. _row_category_text()가 이미 쓰던 것과 같은
    방식(여러 후보 이름을 순서대로 시도)으로 두 검색 방식 모두 지원한다."""
    for col in ('real_addr_prt', 'rd_addr_prt'):
        try:
            return tr.find_element(By.CSS_SELECTOR, f'td[data-col_id="{col}"]')
        except NoSuchElementException:
            continue
    return None


def _squash(s):
    return re.sub(r'\s', '', s or '')


# [2026-11-20 신규 — 매물 111613 실화면 진단으로 확인] 집합건물 도로명주소검색 결과는 "한 줄이 곧 선택할 대상"이 아닐 수 있다 — 같은 도로명주소에 건물이 여러 개
# (예: 오산로 379의 궐동 9-3·9-21·9-22·9-23·9-27)면 건물마다 한 줄씩만 나오는데, 이 건물 줄에는 선택 라디오가 없고 [전유] 버튼만 있다. 호실 줄(제3층 제302호 등)은
# [전유]를 눌러 펼쳐야 나타나고, 라디오는 호실 줄에만 있다. 예전엔 건물 줄의 선택칸을 눌러 [전유]만 열고 호실은 고르지 않은 채 [다음]을 눌러 "열람발급할 부동산을
# 선택하시기 바랍니다" 안내창이 계속 떴다(재시도도 같은 [전유]만 또 눌렀다). 그래서 "줄이 실제로 제공하는 것(라디오/[전유] 버튼)"으로 종류를 판별하고, 건물 줄이면
# 펼쳐서 호실 줄을 고르는 일을 이 두 함수가 맡는다. 호실 줄이 바로 나오는 기존 경로(라디오 있는 줄)는 이 함수들을 거치지 않는다.
def _is_building_row_needing_unit_expansion(tr):
    """선택 라디오가 없고 [전유] 버튼만 있는 줄(= 펼쳐야 호실이 나오는 건물 줄)이면 True. 줄 종류를 가정하지 않고 선택칸 안에 실제로 있는 입력으로 판별한다."""
    try:
        cell = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="rad_sel"]')
    except (NoSuchElementException, StaleElementReferenceException):
        return False
    if cell.find_elements(By.CSS_SELECTOR, 'input[type="radio"]'):
        return False
    if not cell.find_elements(By.CSS_SELECTOR, 'input[type="button"]'):
        return False
    # [2026-11-24 수정 — 하얀빌 202호(내삼미동 209)·죽담안로 4-28 제101호 실패로 확인, 위 11-20 판별이 너무 넓었다] [전유] 버튼이 있어도 부동산표시에 이미 "제2층 제202호"처럼 호실이 들어 있으면
    # 그 줄 자체가 호실 단위 등기다 — 결제대상 확인 화면에 같은 고유번호·같은 호실 표시로 나온 것을 실화면으로 확인했다. 이런 줄은 펼칠 호실이 없어(눌러도 호실 줄이 안 나온다) 기존처럼 처리해야 한다
    # (결과 1건이면 사이트가 자동 선택하므로 클릭하지 않는다 — 호출부 참고). 건물 줄(예: 오산로 379 [궐동 9-27])은 부동산표시에 호실이 없다.
    # ⚠️ [미확인] 호실이 표시된 줄이 여러 건이면서 [전유]만 있는 경우는 직접 보지 못했다. 부동산표시를 못 읽으면 예전처럼 건물 줄로 본다.
    addr_cell = _find_row_addr_cell(tr)
    if addr_cell is not None and re.search(r'제\S*층\s*제\S+?호', addr_cell.text or ''):
        return False
    return True


def _unit_name_from_row_address(addr_text):
    """호실 줄 주소("제3층 제302호")에서 호 이름("302")만 뽑는다. 층("제3층")은 '호'로 끝나지 않으므로 걸리지 않는다. 못 뽑으면 ''."""
    m = re.search(r'제(\S+?)호', addr_text or '')
    return _squash(m.group(1)) if m else ''


def _resolve_unit_row_under_building_row(driver, building_row, loc):
    """건물 줄의 [전유]를 눌러 호실을 펼치고, 찾는 호(loc['room_no'])와 이름이 같은 호실 줄을 **정확히 한 줄** 골라 돌려준다.

    호실 줄은 펼친 건물 줄 바로 아래부터 다음 건물 줄(= 선택 라디오 없는 줄) 전까지다(실화면 DOM 순서로 확인). 층은 비교하지 않는다 — 이 함수가 받는 조건에 층이
    없고, 호 앞자리로 층을 추정하면 지하·동별 번호 체계에서 틀릴 수 있어서다. 같은 호 이름이 두 줄 이상이면 어느 쪽인지 알 수 없으므로 고르지 않고 실패시킨다.
    @return (호실 줄, '') 성공 / (None, 실패 사유) 실패 — 사유에 건물 주소와 후보 호실 이름들을 담아 로그만으로 원인을 알 수 있게 한다."""
    want = _squash(str(loc.get('room_no') or ''))
    want = re.sub(r'^제', '', want)
    want = re.sub(r'호$', '', want)
    addr_cell = _find_row_addr_cell(building_row)
    building_addr = addr_cell.text.strip() if addr_cell is not None else ''
    unique_in_row = re.search(r'\d{4}-\d{4}-\d{6}', building_row.text or '')
    building_unique_no = unique_in_row.group(0) if unique_in_row else ''
    if not want:
        return None, f'건물 줄({building_addr})만 나오고 찾을 호 정보가 없어 호실을 고르지 못했습니다.'
    if not building_unique_no:
        return None, f'건물 줄({building_addr})의 고유번호를 읽지 못해 호실 줄의 위치를 특정하지 못했습니다.'

    def _unit_rows_under_building():
        """건물 줄 아래 호실 줄들. 펼쳐지는 순간 화면이 다시 그려져 줄 요소가 낡을 수 있으므로 고유번호로 건물 줄을 매번 새로 찾는다."""
        rows = _visible_result_rows(driver)
        units = []
        inside = False
        for tr in rows:
            is_building = _is_building_row_needing_unit_expansion(tr)
            if not inside:
                if is_building and building_unique_no in (tr.text or ''):
                    inside = True
                continue
            if is_building:
                break
            units.append(tr)
        return units

    if not _unit_rows_under_building():
        button = building_row.find_element(By.CSS_SELECTOR, 'td[data-col_id="rad_sel"] input[type="button"]')
        print(f'[진행] 건물 줄({building_addr}) — 선택 라디오가 없고 [전유] 버튼만 있어 호실을 펼침', flush=True)
        _click_with_fallback(driver, button)
        _wait_until_ready(driver, lambda: bool(_unit_rows_under_building()), 5.0, label='[전유] 호실 펼침')
    units = _unit_rows_under_building()
    if not units:
        return None, f'건물 줄({building_addr})의 [전유]를 눌렀지만 호실 줄이 나타나지 않았습니다.'

    candidates = []
    matched_units = []
    for tr in units:
        uaddr = _find_row_addr_cell(tr)
        utext = uaddr.text.strip() if uaddr is not None else (tr.text or '').strip()
        name = _unit_name_from_row_address(utext)
        candidates.append(name or f'({utext[:20]})')
        if name and name == want:
            matched_units.append(tr)
    if len(matched_units) != 1:
        return None, (f'건물 줄({building_addr})의 호실 {len(units)}개 중 호 "{want}"와 같은 줄이 {len(matched_units)}건입니다(정확히 1건이어야 합니다). '
                      f'호실 이름들={candidates[:30]}')
    print(f'[진행] 호실 줄 특정 — 건물 {building_addr}의 {want}호 (호실 {len(units)}개 중 1건)', flush=True)
    return matched_units[0], ''


# [2026-09-13 추가 — 사용자 발견 "검색어로 숫자와 한글만 사용 가능하다는 게 핵심"] 인터넷등기소
# 간편검색은 주소에 영문자가 섞이면 검색결과 0건을 낸다(매물 490302로 재현 — "F2418A호" 그대로
# 넣으면 0건, 발음 그대로 한글로 바꾼 "에프2418에이호"로 넣으면 1건 정확히 매칭). core/lib/
# lib_request.php::convert_alphabet_to_korean()이 이미 같은 변환표(건물명 매칭용)를 갖고 있어서
# 그대로 옮겼다 — 용도는 다르지만(건물명 유사판단 vs 등기소 검색어), 매핑 자체는 동일해야 하므로
# ⚠️ [동기화 경고] 저 PHP 함수의 매핑을 고칠 일이 있으면 이 함수도 반드시 같이 맞출 것.
_ALPHABET_TO_KOREAN = {
    'A': '에이', 'B': '비', 'C': '씨', 'D': '디', 'E': '이', 'F': '에프', 'G': '지', 'H': '에이치',
    'I': '아이', 'J': '제이', 'K': '케이', 'L': '엘', 'M': '엠', 'N': '엔', 'O': '오', 'P': '피',
    'Q': '큐', 'R': '알', 'S': '에스', 'T': '티', 'U': '유', 'V': '브이', 'W': '더블유', 'X': '엑스',
    'Y': '와이', 'Z': '제트',
}


def _convert_alphabet_to_korean_for_search(text):
    return ''.join(_ALPHABET_TO_KOREAN.get(ch, ch) for ch in (text or '').upper())


def _row_matches_target(addr_text, payload):
    """content_iros.js::rowMatchesTarget()과 동일한 판정 — 결제 이후 화면(미열람/재열람 목록)에서
    이번 물건에 해당하는 줄을 고를 때도 재사용한다.

    [2026-09-28 추가 — 실사용 재현으로 확인, 매물 633337] verify_register_target()의 "결제대상 표"
    최종 대조와 완전히 같은 이유로, 도로명주소를 대조 후보로 함께 쓴다 — 등기부상 실제 동/리 표기가
    location_search와 다르면(예: 저장된 값은 "원동"인데 실제는 "원리") 이 열람목록 대조도 똑같이
    실패해서 "엉뚱한 문서를 열람하지 않도록 멈춘다"는 안전장치가 오히려 정상 건을 막아버렸다(이미
    결제까지 끝난 뒤라 더 위험한 실패 — 결제는 됐는데 열람을 못 해 미열람 상태로 남음)."""
    addr = _squash(addr_text)
    loc = payload.get('location_search') or {}
    dong_jibun = _squash(loc.get('dong_or_li')) + _squash(loc.get('jibun'))
    road_loc = payload.get('road_search') or {}
    road_name_no = _squash(road_loc.get('road_name')) + _squash(road_loc.get('road_building_no'))

    if dong_jibun == '' and not road_name_no:
        base = _squash(re.sub(r'\S*호\s*$', '', str(payload.get('search_address') or '')))
        if base == '' or base not in addr:
            return False
    else:
        sigungu = _squash(loc.get('sigungu'))
        if sigungu != '' and sigungu not in addr:
            return False
        if dong_jibun not in addr and not (road_name_no and road_name_no in addr):
            return False

    room_digits = _squash(loc.get('room_no'))
    if room_digits == '':
        return True
    # [2026-11-20 수정 — 일괄발급 bulk_4c2427938bc5 3번째 매물(101동 B102호)로 확인] 등기소는 영문 호수를 한글로 표기한다("B102" → "제비102호") —
    # 결제까지 끝난 뒤 열람 목록에서 "이번 물건을 찾지 못했습니다"로 멈췄다(원본 영문만 찾았기 때문, 추정 — 실제 목록 줄 글자는 로그에 없어 직접 확인 못 함).
    # 간편검색 입력 때와 같은 변환표(_convert_alphabet_to_korean_for_search)로 한글 표기도 함께 대조한다. 영문이 없으면 두 값이 같아 동작 변화 없음.
    # ⚠️ [동기화 경고] chrome_extension/iros_autofill/content_iros.js::rowMatchesTarget()도 같은 호수 대조를 한다 — 하나 고치면 다른 하나도 맞출 것.
    room_candidates = {room_digits, _convert_alphabet_to_korean_for_search(room_digits)}
    return any(('제' + room + '호') in addr or (room + '호') in addr for room in room_candidates)


def _is_stuck_on_security_page(driver):
    """_navigate_home()의 판별 로직과 동일 — 지금 화면이 TouchEn nx 설치 안내 페이지인지 확인한다."""
    try:
        return 'install_nxkey' in (driver.current_url or '') or 'TouchEn' in (driver.title or '')
    except Exception:
        return False


class _StuckOnSecurityPage(Exception):
    """[2026-09-07 추가 — 실측으로 원인 확인] alert 없이 페이지 자체가 설치 안내로 넘어간 경우, 이후
    코드가 있지도 않은 셀렉터를 계속 찾다가 WebDriverWait(20초)·8회 폴링(2.5초씩) 같은 긴 대기를 전부
    소진한 뒤에야 실패를 반환한다 — 그 사이 로컬도우미 자식 프로세스가 응답 없이 오래 도는 게, 이
    프로세스가 통째로 사라지고 아무 결과도 안 남는 문제로 이어질 수 있다는 게 실측으로 확인됐다(999071로
    재현 중, breakaway 자식 스폰이 실패해 크롬 프로세스 트리에 자식이 묶인 이 PC 환경에서 — 짧게 끝나는
    실행은 항상 정상 완료됐지만, 길게 도는 실행은 pr_log에 아무 기록도 안 남긴 채 사라졌다. 정확한
    강제종료 메커니즘은 직접 확인 못 했고 정황상 추정이지만, "가능한 한 빨리 실패를 확정한다"가 유일한
    안전한 대응이라 판단함 — 전체 흐름을 다시 시도하는 방식은 오히려 실행시간을 몇 배로 늘려 문제를
    악화시켰다(2026-09-07 실측, 재시도 도입 버전에서 2회 연속 무응답으로 사라짐 확인 후 되돌림)).
    그래서 긴 대기에 들어가기 전마다 "설치 안내 페이지에 이미 와 있는지"를 먼저 빠르게 확인해서, 맞다면
    그 대기를 다 소진하지 않고 즉시 실패로 확정한다 — 재시도는 하지 않는다(사용자는 화면에서 다시
    누르면 되고, 매번 새 프로세스로 시작하므로 이전 실행의 지연을 물려받지 않는다)."""
    pass


def _guard_not_stuck_on_security_page(driver):
    if _is_stuck_on_security_page(driver):
        raise _StuckOnSecurityPage()


def verify_register_target(driver, payload, credentials=None):
    """
    [재사용 가능한 핵심 함수 — 사용자 요청, 2026-09-07] 로그인이 필요 없는 단계까지만 진행해서
    등기상주소·소유주(마스킹)·고유번호를 확인한다. 결제 버튼은 절대 누르지 않는다.

    driver는 호출부가 만들어서 넘긴다(생성·quit 여부는 호출부 책임) — issue_real_estate_register()가
    lookup_only=True(주소만 필요한 호출)든 결제까지 이어가든 이 함수 하나를 공유한다.

    payload: {
        'property_category': '토지'|'건물'|'집합건물',
        'location_search': {sido, sigungu, dong_or_li, jibun, building_dong_no, room_no},
        'register_record_type': '현재유효사항'|'말소사항포함',
    }
    (core/lib/lib_document_issue.php::getIrosIssuePayload()가 실제로 계산해 내려주는 값 그대로 —
    주소 파싱 로직을 여기서 새로 만들지 않는다.)

    [2026-09-07] "보안프로그램 설치" alert/리다이렉트로 중간에 막히면 재시도하지 않고 즉시 실패로
    확정한다 — 위 _StuckOnSecurityPage 주석 참고(전체 흐름 재시도는 실행시간을 늘려 로컬도우미 자식
    프로세스가 응답 없이 사라지는 더 나쁜 결과로 이어졌다). 대신 alert/리다이렉트를 최대한 빨리
    감지해서 불필요한 긴 대기를 건너뛴다.

    credentials: [2026-09-18 신규, 선택값] 검색이 로그인화면(캡차 포함)으로 튕겼을 때 아이디/비번을
        미리 채워주는 용도로만 쓴다({'iros_id','iros_pw'}) — 안 넘기면 캡차가 떠도 자동채움 없이
        기존처럼 담당자가 전부 입력한다.

    @return {'ok': bool, 'address': str, 'unique_no': str, 'owner_masked': str, 'message': str}
    """
    property_category = payload.get('property_category') or ''
    loc = payload.get('location_search') or {}
    if not loc.get('dong_or_li') or not loc.get('jibun'):
        return {'ok': False, 'address': '', 'unique_no': '', 'owner_masked': '', 'message': '동·리 또는 지번 정보가 없습니다.'}

    # [2026-09-07 추가] 이 함수 안의 모든 실패 반환이 공유하는 진단 스냅샷 첨부 — _diag_snapshot() 참고.
    def _fail(message, owner_masked=''):
        return {'ok': False, 'address': '', 'unique_no': '', 'owner_masked': owner_masked,
                'message': f'{message} | {_diag_snapshot(driver)}'}

    print(f'[진행] verify_register_target 시작 — 부동산구분={property_category}, 동/리={loc.get("dong_or_li")}, 지번={loc.get("jibun")}', flush=True)
    try:
        result = _verify_register_target_body(driver, payload, property_category, loc, _fail, credentials)
        print(f'[진행] verify_register_target 종료 — ok={result.get("ok")}, message={result.get("message")}', flush=True)
        return result
    except UnexpectedAlertPresentException as e:
        print(f'[오류] "보안프로그램 설치" alert 발생: {e}', flush=True)
        _dismiss_alert_if_present(driver)
        return _fail('"보안프로그램 설치" 알림이 떠서 조회를 중단했습니다.')
    except _StuckOnSecurityPage:
        print('[오류] "보안프로그램 설치" 페이지로 전환됨', flush=True)
        return _fail('"보안프로그램 설치" 페이지로 전환돼 조회를 중단했습니다.')


def _pick_kind_cls_radio(driver, radio_id_fragment, property_category, _fail):
    """부동산구분 라디오(집합건물/토지/건물)를 라벨 텍스트로 찾아 클릭한다 — 소재지번검색
    (rad_loc_kind_cls)과 간편검색(rad_smpl_kind_cls)이 각자 부르는 공용 로직(2026-09-14 정리,
    로직은 기존과 동일 — 두 검색 방식으로 갈라지면서 중복될 뻔한 걸 공용 함수로 뺐다).

    [2026-09-20 재설계 — 사용자 실측 재현으로 확인, 매물 909667] 예전엔 라디오를 DOM 순서대로 하나씩
    보면서 "정확히 일치"와 "토지+건물 통합 폴백"을 같은 우선순위로 검사해, 화면에 "토지"가 정확히
    있는데도 그보다 먼저 나온 "토지+건물"을 먼저 찾으면 그대로 선택하고 멈췄다(라이브 화면 캡처로
    확인 — 실제로는 토지+건물/집합건물/토지/건물 4개가 다 있었는데 첫 번째 것을 집어버림). 화면에
    있는 라디오를 전부 먼저 모아본 뒤, ①정확히 일치하는 라벨을 최우선으로 찾고, ②그런 라벨이 화면에
    아예 없을 때만(2026-09-08에 실측된, 토지/건물이 "토지+건물"로 합쳐져 나오는 화면) 통합 라벨로
    폴백하는 2단계로 바꾼다."""
    _dismiss_alert_if_present(driver)
    candidates = []  # [(radio_element, label_element, label_text), ...]
    for r in driver.find_elements(By.CSS_SELECTOR, f'#{BASE} input[type="radio"]'):
        rid = r.get_attribute('id') or ''
        if radio_id_fragment not in rid:
            continue
        try:
            label = driver.find_element(By.CSS_SELECTOR, f'label[for="{rid}"]')
        except NoSuchElementException:
            continue
        candidates.append((r, label, label.text.strip()))
    seen_labels = [c[2] for c in candidates]

    target = None
    for r, label, label_text in candidates:
        if label_text == property_category:
            target = (r, label, label_text)
            break
    if target is None and property_category in ('토지', '건물'):
        for r, label, label_text in candidates:
            if label_text == '토지+건물':
                target = (r, label, label_text)
                break
    if target is None:
        screen_note = ''
        if not seen_labels:
            # [2026-11-01] 항목이 하나도 없다 = 탭이 안 바뀌었거나 안내창이 가린 상태 — 상단 메뉴 글자만 남던 이전 실패 메시지로는 원인을 알 수 없어(637695) 그 순간 떠 있는 창의 글을 남긴다
            try:
                screen_note = f' [화면] {_describe_payment_result_screen_for_diagnosis(driver)}'
            except Exception:
                screen_note = ''
        return _fail(f'부동산구분 "{property_category}" 항목을 찾지 못했습니다 — 실제 화면에 있던 항목: {seen_labels}{screen_note}')

    r, label, label_text = target
    # [2026-09-19 추가 — 실사용 재현으로 확인] 아래 클릭이 예외 없이 끝나도 실제로 라디오가 선택됐는지
    # 확인 안 하고 넘어갔다 — 부동산 선택 체크박스(rad_sel)에서 같은 유형의 문제가 실측으로 확인된
    # 적이 있어(주석 참고, 클릭은 "성공한 것처럼" 끝나도 그리드 내부 선택 상태가 안 바뀔 때가 있음)
    # 여기도 클릭 후 확인·재시도를 추가한다. 새 클릭 방식을 따로 만들지 않고 _click_with_fallback()을
    # 그대로 다시 쓴다 — 그 함수는 항상 진짜 마우스 이벤트(표준 click → ActionChains)를 먼저 쓰고
    # execute_script는 최후의 수단으로만 써서, 반복 호출해도 기계적인 강제 클릭이 새로 늘어나지 않는다.
    for _ in range(2):
        _click_with_fallback(driver, label)
        # [2026-10-24] 고정 0.3초 대신 "선택 상태가 될 때까지"(최대 1초) — 이 확인이 원래 이 대기의 목적이었다
        _wait_until_ready(driver, r.is_selected, 1.0, label=f'부동산구분 "{property_category}" 라디오 선택', report_timeout=False)
        if r.is_selected():
            break
    if not r.is_selected():
        return _fail(f'부동산구분 "{property_category}" 라디오를 클릭했지만 선택 상태가 되지 않았습니다.')
    print(f'[진행] 부동산구분 "{property_category}" 선택 완료 (화면 항목: {seen_labels}, 실제 선택: {label_text})', flush=True)
    time.sleep(0.2)
    return None


# 행정구역 개편으로 시/도 명칭이 바뀐 경우의 별칭 목록 — 매물 주소 데이터는 개편 전 명칭을 그대로
# 쓸 수 있는데, 등기소 드롭다운은 개편 후 명칭만 제공해서 정확히 일치하지 않으면 못 찾는다
# (2026-09-28, 전라북도→전북특별자치도 매물로 실제 발생 확인). 주소 데이터 자체는 고치지 않고
# 여기서 후보를 넓혀서 찾는다.
SIDO_NAME_ALIASES = {
    '전라북도': ['전북특별자치도'],
    '강원도': ['강원특별자치도'],
    '제주도': ['제주특별자치도'],
}


def _select_sido_via_websquare(driver, sel_id, sido_text, _fail):
    """시/도 드롭다운을 WebSquare setValue()로 선택한다 — 소재지번검색·간편검색 공용(2026-09-14
    정리). [2026-09-08 실측으로 원인 확인] 네이티브 <select> 조작(Select(), 옵션 클릭)은 화면에
    "선택해주세요"로 그대로 남고 "시/도를 선택하시기 바랍니다" 팝업까지 뜬다 — 즉 실제로는
    WebSquare가 자기 내부 상태로 다시 감싸고 있어서, 그 프레임워크의 setValue() API를 거쳐야 실제로
    반영된다(드롭다운 "선택"이라 키보드보안 프로그램 검사 대상이 아니라 이 방식이 안전하다)."""
    _dismiss_alert_if_present(driver)
    candidates = [sido_text] + SIDO_NAME_ALIASES.get(sido_text, [])

    def _find_option():
        sido_el = driver.find_element(By.ID, sel_id)
        for candidate in candidates:
            for opt in sido_el.find_elements(By.TAG_NAME, 'option'):
                if opt.text.strip() == candidate:
                    return opt.get_attribute('value'), candidate
        return None, None

    # [2026-10-24] 시군구 목록은 시/도를 고른 뒤 사이트가 불러오는 의존 목록이라, 필요한 이 시점에 우리 값이 목록에 들어올 때까지 기다린다
    # (예전엔 시/도 선택 직후 고정 0.6초를 쉬어서 이 목록이 늦으면 "옵션을 찾지 못했습니다"로 실패했다). 최대 5초 안에 안 오면 아래에서 예전처럼 실패.
    _wait_until_ready(driver, lambda: _find_option()[0] is not None, 5.0, label=f'"{sido_text}" 옵션 목록 로딩', report_timeout=False)
    sido_value, matched_text = _find_option()
    if sido_value is None:
        return _fail(f'시/도 "{sido_text}" 옵션을 찾지 못했습니다 (별칭 후보 {candidates}도 없음).')
    if matched_text != sido_text:
        print(f'[진행] 시/도 "{sido_text}"는 개편된 명칭 "{matched_text}"로 매칭됨', flush=True)
    comp_id = re.sub(r'___input$', '', sel_id)
    ok = driver.execute_script(
        """
        var comp = window.$p && window.$p.getComponentById(arguments[0]);
        if (comp && typeof comp.setValue === 'function') { comp.setValue(arguments[1]); return true; }
        return false;
        """,
        comp_id, sido_value,
    )
    print(f'[진행] 시/도 "{sido_text}" 선택 완료 (setValue 성공={ok})', flush=True)
    # [2026-10-24] 고정 0.6초 대신 "선택한 값이 사이트 내부에 반영될 때까지"(최대 1.5초). 반영된 값은 위 setValue와 같은 컴포넌트에서 읽는다.
    # 컴포넌트를 못 찾으면(ok가 False) 확인할 수 없으니 예전처럼 0.6초 쉰다.
    if ok:
        _wait_until_ready(driver, lambda: driver.execute_script(_WEBSQUARE_VALUE_STATE_JS, comp_id, sido_value) == 'ok', 1.5,
                          label=f'시/도 "{sido_text}" 값 반영')
    else:
        time.sleep(0.6)
    return None


def _click_search_button(driver, _fail):
    """검색 버튼을 찾아 클릭한다 — 소재지번검색·간편검색 공용(2026-09-14 정리)."""
    # [2026-10-20 변경 — 속도 개선] 본문 요소를 하나씩 묻던 순회(0.33초)를 자바스크립트 1회로 바꿨다 — 판정(본문 안 보이는
    # input/button/a 중 value 또는 화면 글자가 "검색")은 그대로다(_find_first_visible_element_by_text 설명 참고).
    search_btn = _find_first_visible_element_by_text(driver, 'input, button, a', exact_text='검색', root_id=BASE,
                                                     text_sources=('value', 'text'))
    if not search_btn:
        return _fail('검색 버튼을 찾지 못했습니다.')
    print('[진행] 검색 버튼 클릭', flush=True)
    click_started_at = time.time()
    _click_with_fallback(driver, search_btn)
    # [2026-10-20 측정용 기록 — 사용자 요청 "정확히 개선됐는지 확인"] "[측정]" 줄은 동작을 바꾸지 않는다 — 클릭 자체에 걸린 시간(=등기소가
    # 클릭을 처리하는 동안 응답이 멈춘 시간)과 우리 코드가 기다린 시간을 갈라 남겨, 한 번 실행으로 예전 코드 대비 단축을 계산하기 위함.
    print(f'[측정] 검색 클릭 {time.time() - click_started_at:.2f}초(등기소 처리) · 이후 고정 대기 0.5초(변경 없음)', flush=True)
    time.sleep(0.5)
    return None


def _search_via_simple_search(driver, wait, payload, property_category, loc, _fail):
    """[2026-09-22 현재 — 호출부 없음, 의도적으로 남겨둠] 집합건물 검색은 _search_via_road_address()
    (도로명주소검색)로 바뀌어서 지금은 어디서도 이 함수를 안 부른다 — 등기부상 건물명이 대장상
    건물명과 달라(예: "포트센트럴시티") 이 간편검색이 0건을 내는 문제가 발견됐기 때문. 도로명주소
    검색으로 못 푸는 경우가 나중에 생기면(예: 도로명주소 자체가 등기부에 병기 안 된 물건) 대안으로
    다시 쓸 수 있어 지우지 않고 남겨둔다(사용자 확인, 2026-09-22).

    [2026-09-13 추가 — 사용자 발견, 실사용 재현으로 확인] "간편검색"으로 주소 한 줄을 통째로
    검색한다. 집합건물 중 건물동(동) 정보가 없는 매물(건축물대장 데이터 부재)은 소재지번검색(동/리+
    지번+동/호를 각 칸에 나눠 입력)으로는 지번만으로 검색결과가 여러 건으로 갈려 자동으로 못 골랐다
    (매물 490302로 재현). 간편검색은 주소 한 줄을 등기소 자체 DB(도로명주소·건물명 연계)로 해석해
    좁혀주므로, 동 정보가 없어도 대부분 유일하게 특정된다.

    [2026-09-14 추가 — 사용자 발견, 재현 확인] 집합건물이 아닌 경우(토지/일반건물)에는 반대로
    문제가 된다 — 지번에 부번이 없으면 같은 본번 지번 위의 여러 건물을 한꺼번에 찾아버린다. 그래서
    이 함수는 property_category가 '집합건물'일 때만 호출한다(호출부인 _verify_register_target_body
    참고) — 토지/건물은 기존 소재지번검색(_search_via_location_search)을 그대로 쓴다."""
    def _find_smpl_srch_tab(d):
        _dismiss_alert_if_present(d)
        return d.find_element(By.ID, f'{BASE}_tac_rlrg_appl_tab_tab_smpl_srch_tabHTML')
    tab = wait.until(_find_smpl_srch_tab)
    print('[진행] 간편검색 탭 찾음, 클릭', flush=True)

    # [2026-11-20] 도로명주소검색 탭(_search_via_road_name)과 같은 방식 — 클릭이 막에 가려 헛돌아도 예외 없이 끝나는 경우가 실제로 있었으므로(위 _VISIBLE_MODAL_MASK_JS
    # 주석), 고정 0.5초 대신 "간편검색 주소 입력칸이 나타났는지"로 탭 전환을 확인하고 안 됐으면 재클릭한다. 신호가 오면 즉시 진행하므로 평소엔 더 빠르다.
    smpl_input_selector = f'#{BASE}_sbx_smpl_swrd___input'
    for attempt in range(3):
        _click_with_fallback(driver, tab)
        _wait_until_ready(driver, lambda: bool(_find_first_visible(driver, [smpl_input_selector])), 1.5,
                          label='간편검색 탭 전환', report_timeout=False)
        _guard_not_stuck_on_security_page(driver)
        if _find_first_visible(driver, [smpl_input_selector]):
            break
        print(f'[진행] 간편검색 탭 전환이 안 된 것으로 보임({attempt + 1}/3) — 안내창 확인 후 재시도', flush=True)
        _dismiss_cart_payment_reminder_popup_if_present(driver)
        tab = wait.until(_find_smpl_srch_tab)
    else:
        return _fail('간편검색 탭으로 전환하지 못했습니다(재시도 3회 소진).')
    print('[진행] 간편검색 탭 진입 확인', flush=True)

    # search_address(원본 주소 문자열)는 core/lib/lib_document_issue.php::getIrosIssuePayload()와
    # 직접입력(buildManualIrosPayload()) 양쪽 다 이미 payload에 담아 보낸다 — 여기서 새로 조립하지
    # 않는다. 혹시라도 없는 예외적인 경우에만 있는 조각으로 최소한이라도 구성해본다(방어적 fallback).
    search_address = (payload.get('search_address') or '').strip()
    if not search_address:
        parts = [loc.get('sido', ''), loc.get('dong_or_li', ''), loc.get('jibun', '')]
        if loc.get('building_dong_no'):
            parts.append(f"{loc['building_dong_no']}동")
        if loc.get('room_no'):
            parts.append(f"{loc['room_no']}호")
        search_address = ' '.join(p for p in parts if p)

    # [2026-09-13 추가 — 실사용 재현으로 확인] search_address는 "F2418A호"처럼 원본 영문 표기를
    # 그대로 갖고 있는데, 간편검색은 영문이 섞이면 0건을 낸다(위 _convert_alphabet_to_korean_for_search
    # 주석 참고) — 등기소에 넣기 직전에만 변환하고, payload 자체나 반환값(address)에는 원본을 그대로
    # 쓴다(변환은 검색용 임시값일 뿐, 실제 등기부상 주소로 오인되면 안 되므로).
    search_address_for_search = _convert_alphabet_to_korean_for_search(search_address)

    addr_el = _find_first_visible(driver, [f'#{BASE}_sbx_smpl_swrd___input'])
    if not addr_el:
        return _fail('간편검색 주소 입력칸을 찾지 못했습니다.')
    _type_into_field(driver, addr_el, search_address_for_search)
    print(f'[진행] 간편검색 주소 입력 완료 — {search_address_for_search}', flush=True)
    time.sleep(0.3)

    fail = _pick_kind_cls_radio(driver, 'rad_smpl_kind_cls', property_category, _fail)
    if fail is not None:
        return fail

    fail = _select_sido_via_websquare(driver, f'{BASE}_sel_smpl_admin_regn1', loc.get('sido', ''), _fail)
    if fail is not None:
        return fail

    return _click_search_button(driver, _fail)


def _search_via_location_search(driver, wait, payload, property_category, loc, _fail):
    """[기존 방식 — 2026-09-14부터 토지/건물 전용] "소재지번검색" 탭에서 시/도+동/리+지번(+집합건물이면
    동/호)을 각 칸에 정확히 대조해 검색한다. 집합건물의 "동 정보 공백" 문제(_search_via_simple_search
    주석 참고)는 없었던 원래 방식 — 토지/일반건물은 지번 자체가 곧 유일 식별자라 간편검색으로
    바꿀 이유가 없었고, 오히려 부번 없는 지번에서 간편검색이 여러 건을 한꺼번에 찾아버리는 문제가
    새로 생겨서(2026-09-14 재현) 이 방식으로 되돌렸다."""
    def _find_loc_srch_tab(d):
        _dismiss_alert_if_present(d)
        return d.find_element(By.ID, f'{BASE}_tac_rlrg_appl_tab_tab_loc_srch_tabHTML')
    tab = wait.until(_find_loc_srch_tab)
    print('[진행] 소재지번검색 탭 찾음, 클릭', flush=True)
    _click_with_fallback(driver, tab)
    # [2026-10-24] 고정 0.5초 대신 "소재지번검색 탭의 부동산구분 라디오가 나타날 때까지"(최대 3초) — 바로 아래 _pick_kind_cls_radio()가 필요로 하는 바로 그것
    _wait_until_ready(driver, lambda: bool(driver.find_elements(By.CSS_SELECTOR, f'#{BASE} input[type="radio"][id*="rad_loc_kind_cls"]')), 3.0,
                      label='소재지번검색 탭 전환')
    _guard_not_stuck_on_security_page(driver)
    print('[진행] 소재지번검색 탭 진입 확인', flush=True)

    fail = _pick_kind_cls_radio(driver, 'rad_loc_kind_cls', property_category, _fail)
    if fail is not None:
        return fail

    fail = _select_sido_via_websquare(driver, f'{BASE}_sel_loc_admin_regn1', loc.get('sido', ''), _fail)
    if fail is not None:
        return fail

    jibun_el = _find_first_visible(driver, [
        f'#{BASE}_sbx_agrg_buld_loc_no___input',
        f'#{BASE}_sbx_loc_no___input',
    ])
    dongli_el = driver.find_element(By.ID, f'{BASE}_sbx_loc_admin_regn3___input')
    if not jibun_el:
        return _fail('지번 입력칸을 찾지 못했습니다.')

    # [2026-10-24] 입력 뒤 고정 0.3초 대신 "입력값이 사이트 내부에 확정될 때까지" — _wait_for_typed_value_committed 설명 참고
    _type_into_field(driver, dongli_el, loc['dong_or_li'])
    _wait_for_typed_value_committed(driver, dongli_el, loc['dong_or_li'], '동/리', fallback_sleep=0.3)
    _type_into_field(driver, jibun_el, loc['jibun'])
    _wait_for_typed_value_committed(driver, jibun_el, loc['jibun'], '지번', fallback_sleep=0.3)
    print(f'[진행] 동/리·지번 입력 완료 — {loc["dong_or_li"]} {loc["jibun"]}', flush=True)

    if property_category == '집합건물' and (loc.get('building_dong_no') or loc.get('room_no')):
        mode_index = 0 if (loc.get('building_dong_no') and loc.get('room_no')) else (1 if loc.get('building_dong_no') else 2)
        # [2026-09-07 추가 — 본섭 데이터(999071)로 재현] 이 지점 직전에 "보안프로그램 설치" alert가
        # 뜨어있으면 바로 다음 줄의 find_element()가 UnexpectedAlertPresentException으로 죽는다 —
        # 클릭 뒤(_click_with_fallback 안)만이 아니라 클릭 **전** DOM 조회 시점에도 alert가 열려있을 수 있다.
        _dismiss_alert_if_present(driver)
        radio_id = f'{BASE}_rad_loc_dong_room_sel_input_{mode_index}'
        try:
            mode_label = driver.find_element(By.CSS_SELECTOR, f'label[for="{radio_id}"]')
            mode_radio = driver.find_element(By.ID, radio_id)
        except NoSuchElementException:
            mode_label = None
            mode_radio = None
        if mode_label is not None and mode_radio is not None:
            # [2026-09-19 추가 — 위 _pick_kind_cls_radio()와 같은 이유] 클릭 후 실제로 선택됐는지
            # 확인 안 하고 넘어갔다 — 확인·재시도를 추가하되, 이 라디오는 부동산구분과 달리 "정확히
            # 좁히기 위한" 보조 입력이라(못 찾으면 원래도 그냥 넘어가던 곳) 그래도 안 되면 경고만
            # 남기고 계속 진행한다(검색결과가 여러 건으로 남으면 뒤에서 이미 "자동으로 고르지 않음"
            # 으로 걸러진다).
            for _ in range(2):
                _click_with_fallback(driver, mode_label)
                _wait_until_ready(driver, mode_radio.is_selected, 1.0, label='동/호수 입력모드 라디오 선택', report_timeout=False)  # [2026-10-24] 고정 0.5초 → 선택 상태 신호
                if mode_radio.is_selected():
                    break
            if not mode_radio.is_selected():
                print('[진행] 동/호수 입력모드 라디오를 클릭했지만 선택 상태를 확인하지 못함 — 그대로 진행', flush=True)
        if loc.get('building_dong_no'):
            dong_el = _find_first_visible(driver, [f'#{BASE}_sbx_loc_buld_no_buld___input'])
            if dong_el:
                _type_into_field(driver, dong_el, loc['building_dong_no'])
                _wait_for_typed_value_committed(driver, dong_el, loc['building_dong_no'], '동', fallback_sleep=0.3)  # [2026-10-24] 고정 0.6초 → 값 확정 신호
        if loc.get('room_no'):
            room_el = _find_first_visible(driver, [f'#{BASE}_sbx_loc_buld_no_room___input'])
            if room_el:
                _type_into_field(driver, room_el, loc['room_no'])
                _wait_for_typed_value_committed(driver, room_el, loc['room_no'], '호', fallback_sleep=0.3)
        print(f'[진행] 동/호수 입력 완료 — 동={loc.get("building_dong_no")}, 호={loc.get("room_no")}', flush=True)

    return _click_search_button(driver, _fail)


def _search_via_road_address(driver, wait, payload, property_category, road_loc, _fail):
    """[2026-09-22 신규 — 사용자 발견, 실사용 재현으로 확인] "도로명주소검색" 탭에서 시/군/구+도로명+
    건물번호(+집합건물이면 동/호)를 각 칸에 대조해 검색한다. 집합건물은 원래 간편검색(담당자가 등록한
    건물명, db_building_name)을 썼는데, 등기부상 건물명이 대장상 건물명과 달라(예: "포트센트럴시티")
    간편검색이 0건을 내는 사례가 발견됐다 — 대장명은 담당자 직접입력/국가 API 응답 중 하나일 뿐이라
    등기부와 어긋날 수 있는 반면, 도로명주소는 국가가 부여하는 고정값이라 이런 불일치가 없다. 그래서
    집합건물은 이 함수로 바꾸고, 토지/일반건물은 그대로 소재지번검색(_search_via_location_search)을
    쓴다(지번이 이미 유일 식별자라 바꿀 이유가 없음).

    road_loc: core/lib/lib_document_issue.php::getIrosIssuePayload()의 payload.road_search —
    {sido, sigungu, road_name, road_building_no, building_dong_no, room_no}."""
    def _find_rd_srch_tab(d):
        _dismiss_alert_if_present(d)
        return d.find_element(By.ID, f'{BASE}_tac_rlrg_appl_tab_tab_rd_srch_tabHTML')
    tab = wait.until(_find_rd_srch_tab)
    print('[진행] 도로명주소검색 탭 찾음, 클릭', flush=True)

    # [2026-09-28 추가 — 실사용 재현으로 확인, 매물 400603] 여러 매물을 연달아 조회할 때, 탭 클릭
    # "전"에는 없던 "결제할 등기사항증명서 존재" 안내창이 클릭 "직후"에 뒤늦게 나타나 클릭 자체를
    # 가로막는 경우가 실제로 있었다 — 로그에는 "탭 클릭"이 찍혔지만 실제로는 간편검색 탭 그대로
    # 남아 부동산구분 라디오가 하나도 안 잡혔다(화면 캡처로 확인). 탭 전환이 실제로 됐는지(부동산
    # 구분 라디오가 나타났는지)로 검증하고, 안 됐으면 안내창을 한 번 더 닫고 재클릭한다.
    for attempt in range(3):
        _click_with_fallback(driver, tab)
        # [2026-10-24] 고정 0.5초 대신 "도로명주소검색 탭의 부동산구분 라디오가 나타날 때까지"(최대 1초) — 아래 확인과 같은 신호. 안 나타나면 아래 재시도가 이어받는다
        _wait_until_ready(driver, lambda: bool(driver.find_elements(By.CSS_SELECTOR, f'#{BASE} input[type="radio"][id*="rad_rd_kind_cls"]')), 1.0,
                          label='도로명주소검색 탭 전환', report_timeout=False)
        _guard_not_stuck_on_security_page(driver)
        if driver.find_elements(By.CSS_SELECTOR, f'#{BASE} input[type="radio"][id*="rad_rd_kind_cls"]'):
            break
        print(f'[진행] 도로명주소검색 탭 전환이 안 된 것으로 보임({attempt + 1}/3) — 안내창 확인 후 재시도', flush=True)
        _dismiss_cart_payment_reminder_popup_if_present(driver)
        tab = wait.until(_find_rd_srch_tab)
    else:
        return _fail('도로명주소검색 탭으로 전환하지 못했습니다(안내창 재시도 3회 소진).')
    print('[진행] 도로명주소검색 탭 진입 확인', flush=True)

    fail = _pick_kind_cls_radio(driver, 'rad_rd_kind_cls', property_category, _fail)
    if fail is not None:
        return fail

    fail = _select_sido_via_websquare(driver, f'{BASE}_sel_rd_admin_regn1', road_loc.get('sido', ''), _fail)
    if fail is not None:
        return fail
    # 시/군/구는 시/도에 딸린 두 번째 드롭다운 — 같은 WebSquare setValue() 방식을 값만 바꿔 재사용한다
    # (실측 DOM 확인: sel_rd_admin_regn2, 2026-09-22).
    fail = _select_sido_via_websquare(driver, f'{BASE}_sel_rd_admin_regn2', road_loc.get('sigungu', ''), _fail)
    if fail is not None:
        return fail

    road_name_el = _find_first_visible(driver, [f'#{BASE}_sbx_rd_name___input'])
    road_no_el = _find_first_visible(driver, [f'#{BASE}_sbx_rd_buld_no___input'])
    if not road_name_el or not road_no_el:
        return _fail('도로명·건물번호 입력칸을 찾지 못했습니다.')
    # [2026-10-24] 입력 뒤 고정 0.3초 대신 "입력값이 사이트 내부에 확정될 때까지" — _wait_for_typed_value_committed 설명 참고
    _type_into_field(driver, road_name_el, road_loc.get('road_name', ''))
    _wait_for_typed_value_committed(driver, road_name_el, road_loc.get('road_name', ''), '도로명', fallback_sleep=0.3)
    _type_into_field(driver, road_no_el, road_loc.get('road_building_no', ''))
    _wait_for_typed_value_committed(driver, road_no_el, road_loc.get('road_building_no', ''), '건물번호', fallback_sleep=0.3)
    print(f'[진행] 도로명·건물번호 입력 완료 — {road_loc.get("road_name")} {road_loc.get("road_building_no")}', flush=True)

    # 입력선택(동+호/동/호) 라디오 — 소재지번검색의 rad_loc_dong_room_sel과 같은 순서 관례
    # (0=동+호, 1=동, 2=호)를 그대로 따른다(실측 DOM 확인).
    if property_category == '집합건물' and (road_loc.get('building_dong_no') or road_loc.get('room_no')):
        mode_index = 0 if (road_loc.get('building_dong_no') and road_loc.get('room_no')) else (1 if road_loc.get('building_dong_no') else 2)
        _dismiss_alert_if_present(driver)
        radio_id = f'{BASE}_rad_rd_input_sel_input_{mode_index}'
        try:
            mode_label = driver.find_element(By.CSS_SELECTOR, f'label[for="{radio_id}"]')
            mode_radio = driver.find_element(By.ID, radio_id)
        except NoSuchElementException:
            mode_label = None
            mode_radio = None
        if mode_label is not None and mode_radio is not None:
            for _ in range(2):
                _click_with_fallback(driver, mode_label)
                _wait_until_ready(driver, mode_radio.is_selected, 1.0, label='입력선택(동/호) 라디오 선택', report_timeout=False)  # [2026-10-24] 고정 0.5초 → 선택 상태 신호
                if mode_radio.is_selected():
                    break
            if not mode_radio.is_selected():
                print('[진행] 입력선택(동/호) 라디오를 클릭했지만 선택 상태를 확인하지 못함 — 그대로 진행', flush=True)
        if road_loc.get('building_dong_no'):
            dong_el = _find_first_visible(driver, [f'#{BASE}_sbx_rd_buld_no_buld___input'])
            if dong_el:
                _type_into_field(driver, dong_el, road_loc['building_dong_no'])
                _wait_for_typed_value_committed(driver, dong_el, road_loc['building_dong_no'], '동', fallback_sleep=0.3)  # [2026-10-24] 고정 0.6초 → 값 확정 신호
        if road_loc.get('room_no'):
            room_el = _find_first_visible(driver, [f'#{BASE}_sbx_rd_buld_no_room___input'])
            if room_el:
                _type_into_field(driver, room_el, road_loc['room_no'])
                _wait_for_typed_value_committed(driver, room_el, road_loc['room_no'], '호', fallback_sleep=0.3)
        print(f'[진행] 동/호수 입력 완료 — 동={road_loc.get("building_dong_no")}, 호={road_loc.get("room_no")}', flush=True)

    return _click_search_button(driver, _fail)


# [2026-11-20 신규 — 사용자 결정 "A안", 일괄발급 원동 789-10 효성빌딩(집합건물, 호 정보 없는 건물 단위 매물)] 집합건물 등기부는 호마다 따로 있어서, 호 정보 없이 검색하면
# 같은 건물의 호들(제101호·제201호·…)이 후보로 줄줄이 나온다(실제 5건 확인). 어느 호든 건물 표시(표제부)는 같으므로, 건물 단위 매물이면 사람에게 묻지 않고
# 가장 낮은 호를 자동 선택한다. ⚠️ 이 판단은 "건물 표시 확인용이라 어느 호든 같다"는 사용자 전제에 의존한다 — 호별로 소유자가 다르므로 소유자 확인이 목적인 호출에는 쓰면 안 된다.
# 반드시 아래를 모두 만족할 때만 고른다: ①호 정보(room_no)가 없음 ②후보 전부가 층·호 표기를 뺀 주소(도로명·건물명·지번)가 똑같음 — 하나라도 다른 건물이 섞이면 None(=사람이 선택).
_UNIT_FLOOR_PATTERN = re.compile(r'제(지)?(\d+)층')
_UNIT_ROOM_PATTERN = re.compile(r'제[A-Za-z가-힣]{0,3}(\d+)호')


def _pick_lowest_unit_when_all_same_building(address_texts):
    """검색결과 주소 문자열들(예: "경기도 오산시 경기대로 213 효성빌딩 제2층 제201호 [원동 789-10]")이 전부 같은 건물의 서로 다른 호이면, 가장 낮은(층, 호 순) 호의
    인덱스를, 아니면 None. 층·호 표기를 못 읽는 후보가 하나라도 있으면 None — 근거 없이 고르지 않는다."""
    if len(address_texts) < 2:
        return None
    building_keys = set()
    unit_orders = []
    for text in address_texts:
        squashed = _squash(text)
        floor_match = _UNIT_FLOOR_PATTERN.search(squashed)
        room_match = _UNIT_ROOM_PATTERN.search(squashed)
        if not floor_match or not room_match:
            return None
        building_keys.add(_UNIT_ROOM_PATTERN.sub('', _UNIT_FLOOR_PATTERN.sub('', squashed)))
        floor_number = int(floor_match.group(2)) * (-1 if floor_match.group(1) else 1)  # "제지1층"(지하)은 음수로 — 가장 낮은 층으로 취급
        unit_orders.append((floor_number, int(room_match.group(1))))
    if len(building_keys) != 1 or len(set(unit_orders)) != len(unit_orders):
        return None  # 건물이 섞였거나, 같은 호가 중복(같은 호를 구분할 근거가 없음)이면 사람이 고른다
    return unit_orders.index(min(unit_orders))


def _wait_for_human_to_pick_property(driver, candidate_count, timeout_seconds=300):
    """검색결과가 여러 건이라 좁히기(시군구·지번·동 표시)로도 하나로 못 골랐을 때, 사람이 브라우저
    창에서 직접 체크박스를 선택하고 [다음]을 눌러 다음 화면(등기기록유형 선택)으로 넘어가길 기다린다.

    [2026-09-19 신규 — 사용자 지적 "여러 건이면 조용히 실패하고 끝나는 게 문제"] 그동안은 이 경우
    바로 실패 처리하고 끝났다 — 캡차·결제확인처럼 사람 판단이 필요한 상황인데도 사람에게 알리지
    않고 조용히 죽는 셈이었다. 실제로 겪은 사례(매물 278720)에서 확인했듯, 어느 물건이 맞는지는
    저장된 정보(소유자 등)만으로 구분이 안 될 수 있어(건축물대장이 이름미확인이거나, 두 후보의
    차이가 저장 안 해둔 정보일 때) 사람이 직접 판단해야 한다 — 자동으로 아무거나 고르면 안 된다.

    화면 전환 감지는 등기기록유형 선택 화면 대기 로직(_verify_register_target_body() 안의
    record_select_el 폴링)과 같은 신호를 쓴다 — 사람이 직접 체크+[다음]까지 마치면 그 신호가
    똑같이 나타나므로, 호출부는 이 함수가 True를 반환하면 곧장 그 폴링 루프로 이어가면 된다
    (선택 과정 자체를 다시 자동화하지 않는다)."""
    print(f'[진행] 검색결과 {candidate_count}건 — 담당자 직접 선택 대기', flush=True)
    try:
        _show_always_on_top_notice(   # [2026-10-07 변경] 캡차 알림창과 같은 이유로 항상 맨 앞에 뜨는 알림창을 쓴다
            f'검색결과가 {candidate_count}건이라 자동으로 고르지 못했습니다.\n\n'
            '이 창을 닫고, 열려있는 등기소 창에서 정확한 부동산을 직접 선택(체크)한 뒤 [다음]을 눌러주세요.\n'
            '다음 화면으로 넘어가면 자동으로 이어서 진행됩니다.',
            '[인터넷등기소] 부동산 선택 필요',
        )
    except Exception:
        pass
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            driver.find_element(By.ID, f'{BASE}_sel_cpab_kncd_input_0')
            print('[진행] 담당자가 부동산을 선택하고 다음 화면으로 넘어감 — 이어서 진행', flush=True)
            return True
        except NoSuchElementException:
            pass
        time.sleep(1)
    print('[진행] 부동산 선택 대기시간을 초과함', flush=True)
    return False


def _verify_register_target_body(driver, payload, property_category, loc, _fail, credentials=None):
    """verify_register_target()의 실제 로직 — 위 함수가 alert/설치페이지 예외를 잡아 즉시 실패로
    확정할 수 있도록 try 블록으로 감쌀 본체만 분리했다(로직 자체는 기존과 동일).
    credentials는 캡차화면에서 아이디/비번을 미리 채우는 용도로만 쓴다(2026-09-18 신규) — 안
    넘기면(예: 계정정보 조회 자체가 실패한 경우) 자동채움 없이 기존처럼 사람이 전부 입력한다."""
    wait = WebDriverWait(driver, 20)

    # [2026-09-18 추가 — 사용자 발견, 실사용 재현으로 확인] 등기소가 반복된 자동화 접속을 감지해
    # 검색 버튼을 누르면 결과 대신 로그인화면(캡차 포함)으로 튕기기 시작했다(원래 조회 단계는 로그인이
    # 필요 없었다 — 위 함수 안내 주석 ② 참고). 홈 접속부터 검색 제출까지를 한 덩어리로 묶어, 캡차를
    # 만나면 사람이 로그인을 마친 뒤 이어갈 수 있게 한다.
    def run_search_dispatch():
        # [2026-09-14 변경 — 사용자 발견, 실사용 재현으로 확인] 간편검색은 집합건물의 "동 정보 공백"
        # 문제는 풀어주지만, 토지·일반건물에서는 부번 없는 지번일 때 오히려 여러 건물을 한꺼번에 찾아버려
        # 새 문제가 됐다 — "간편검색이 항상 더 낫다"가 아니라 "집합건물만 간편검색이 필요"했던 것.
        # 부동산구분에 따라 검색 방식 자체를 가른다.
        # [2026-09-22 변경 — 사용자 발견, 실사용 재현으로 확인] 집합건물은 간편검색(_search_via_simple_search)
        # 대신 도로명주소검색(_search_via_road_address)을 쓴다 — 간편검색은 담당자가 등록한 건물명에
        # 의존하는데, 등기부상 건물명이 그와 달라 0건이 나온 사례가 발견됐다(위 함수 docstring 참고).
        # 도로명주소는 국가 부여값이라 이 불일치가 없다.
        # [2026-09-22 추가 — 실사용 재현으로 확인] road_search가 비어있는 경로가 실제로 있다
        # (예: document_issue_test.php의 "주소 직접입력" 모드는 지번주소만 파싱해서 넘기고
        # road_search 자체를 계산하지 않는다 — 그 경로를 고치는 건 이 자동화 스크립트의 책임 밖이다).
        # 도로명 정보가 없는 채로 도로명주소검색을 시도하면 "시/도 옵션을 찾지 못했습니다"처럼
        # 엉뚱한 지점에서 알아보기 힘든 에러로 죽는다 — road_name/road_building_no가 둘 다 있을
        # 때만 도로명주소검색을 쓰고, 없으면 예전에 쓰던 간편검색으로 안전하게 돌아간다.
        if property_category == '집합건물':
            road_loc = payload.get('road_search') or {}
            if road_loc.get('road_name') and road_loc.get('road_building_no'):
                return _search_via_road_address(driver, wait, payload, property_category, road_loc, _fail)
            print('[진행] road_search 데이터 없음 — 간편검색으로 대체', flush=True)
            return _search_via_simple_search(driver, wait, payload, property_category, loc, _fail)
        # [2026-09-28 추가 — 사용자 발견, 실사용 재현으로 확인] 일반건물(건물)도 소재지번검색이 쓰는
        # "동/리" 표기가 등기부상 실제 표기(예: "원동" vs 실제는 "원리")와 어긋나면 0건이 나올 수
        # 있다(매물 633337로 재현) — 도로명주소는 국가 부여값이라 이런 동/리 표기 불일치가 없다.
        # getIrosIssuePayload()는 집합건물뿐 아니라 건물이 있는 매물이면 이미 road_search를 항상
        # 계산해 내려주므로(pr_building.building_road 기반), _search_via_road_address() 자체도
        # 이미 완전히 범용이라(집합건물 전용 동/호 입력만 그 함수 안에서 따로 분기돼 있음) 여기서
        # 조건만 넓히면 된다. 폴백은 반드시 소재지번검색이어야 한다 — 간편검색은 부번 없는 지번일
        # 때 여러 건물을 한꺼번에 찾아버리는 문제가 토지·일반건물에서 이미 확인돼 있다(위 2026-09-14
        # 주석 참고, 간편검색은 집합건물 전용으로 남겨둔다).
        if property_category == '건물':
            road_loc = payload.get('road_search') or {}
            if road_loc.get('road_name') and road_loc.get('road_building_no'):
                return _search_via_road_address(driver, wait, payload, property_category, road_loc, _fail)
        return _search_via_location_search(driver, wait, payload, property_category, loc, _fail)

    def run_search_once():
        print('[진행] 등기소 홈 접속 시도', flush=True)
        if not _navigate_home(driver):
            return _fail('"보안프로그램 설치" 안내 페이지에서 벗어나지 못했습니다(3회 재시도).')
        print(f'[진행] 홈 접속 완료 — url={driver.current_url}', flush=True)
        find_started_at = time.time()
        btn = wait.until(lambda d: _home_entry_button(d))
        print('[진행] "부동산 열람·발급" 버튼 찾음, 클릭', flush=True)
        click_started_at = time.time()
        _click_with_fallback(driver, btn)
        # [2026-10-20 측정용 기록] _click_search_button()의 "[측정]" 설명 참고 — 버튼 찾기는 예전 방식이면 0.9~2.8초(실측) 걸리던 곳
        print(f'[측정] 진입 버튼 찾기 {click_started_at - find_started_at:.2f}초(화면 그려질 때까지 포함) · '
              f'클릭 {time.time() - click_started_at:.2f}초(등기소 처리)', flush=True)
        # [2026-10-24] 고정 0.5초 대신 "로그인(캡차) 화면 또는 검색 탭이 나타날 때까지"(최대 3초) — 바로 아래에서 확인하는 두 가지 화면
        _wait_until_ready(driver, lambda: _is_captcha_required(driver) or bool(_find_first_visible(driver, [
            f'#{BASE}_tac_rlrg_appl_tab_tab_smpl_srch_tabHTML', f'#{BASE}_tac_rlrg_appl_tab_tab_loc_srch_tabHTML',
            f'#{BASE}_tac_rlrg_appl_tab_tab_rd_srch_tabHTML'])), 3.0, label='부동산 열람·발급 진입 화면')
        _guard_not_stuck_on_security_page(driver)  # [2026-09-07] 홈 진입 클릭 뒤에도 튕길 수 있다 — 다음 20초 대기 전에 먼저 확인
        print(f'[진행] 부동산 열람·발급 화면 진입 확인 — url={driver.current_url}', flush=True)
        _dismiss_cart_payment_reminder_popup_if_present(driver)
        if _is_captcha_required(driver):
            if not _wait_for_human_to_clear_captcha(driver, credentials):
                return _fail('로그인화면 캡차 입력 대기시간을 초과했습니다.')
            titles = _visible_section_titles(driver)
            print(f'[진행] 캡차 해소 직후 화면 제목={titles}, url={driver.current_url}', flush=True)
            # [2026-09-20 재설계 — 사용자 요청 "이어서 진행"] 예전엔 여기서 무조건 처음부터 다시
            # 시작했다(그리고 재귀호출 뒤에도 return 없이 아래로 흘러내려가 검색을 또 한 번 더
            # 실행하는 버그까지 있었다 — 로그에 탭클릭→입력→검색 전체가 두 번 찍히는 걸로 실측
            # 확인됨). 실측해보니 캡차 해소 직후 화면은 "이용하시기전 확인하세요" 같은 통과 가능한
            # 안내 화면(PASS_THROUGH_TITLES)이었다 — 그 화면들만 [다음]으로 넘겨서 검색 탭이 다시
            # 보이면 그 자리에서 바로 이어가고, 안 보이면(다른 화면이거나 몇 번 넘겨도 안 됨) 그때만
            # 안전하게 처음부터 다시 시도한다(계속 확실하게 성공해온 경로라 안전망으로 남긴다).
            for _ in range(5):
                titles = _visible_section_titles(driver)
                if not titles or not any(t in PASS_THROUGH_TITLES for t in titles):
                    break
                nb = _next_button(driver)
                if not nb:
                    break
                print(f'[진행] 캡차 이후 안내 화면 통과 시도 — {titles}', flush=True)
                _click_with_fallback(driver, nb)
                _wait_for_section_titles_to_change(driver, titles, max_seconds=2.5)  # [2026-10-24] 고정 1.2초 → 화면 제목이 바뀔 때까지(최대 2.5초)
            if _find_first_visible(driver, [
                f'#{BASE}_tac_rlrg_appl_tab_tab_smpl_srch_tabHTML',
                f'#{BASE}_tac_rlrg_appl_tab_tab_loc_srch_tabHTML',
            ]):
                print('[진행] 안내 화면을 통과해 검색 화면으로 바로 이어감 — 처음부터 다시 시작하지 않음', flush=True)
                return run_search_dispatch()
            print('[진행] 검색 화면으로 바로 이어가지 못함 — 처음부터 다시 시도', flush=True)
            return run_search_once()
        return run_search_dispatch()

    fail = run_search_once()
    if fail is not None:
        return fail

    rows = _visible_result_rows(driver)
    if not rows:
        # 검색 직후 5초 대기로 결과가 아직 안 그려졌을 가능성에 대비해 한 번만 더 기다렸다가 재확인한다.
        # (2026-09-08에 겪은 "0건"의 실제 원인은 시/도 미선택이었지만, 대기 한 번 더는 비용이 없어 남겨둔다.)
        print('[진행] 검색결과 0건 — 3초까지 더 기다리며 재확인', flush=True)
        _wait_until_ready(driver, lambda: bool(_visible_result_rows(driver)), 3.0, label='검색결과 표', report_timeout=False)  # [2026-10-24] 고정 3초 → 줄이 나타나는 즉시(최대 3초)
        rows = _visible_result_rows(driver)

    # [2026-10-04 추가 — 사용자 리포트 + 로컬 재현, 매물 716318] 도로명주소검색이 0건인데 사실은 등기가
    # 있는 경우가 있다. 이 건물은 등기부상 소재지번이 택지개발지구 임시 지번("청학동 세교2택지개발지구
    # 알에이4-64")이라 정식 지번(290-5)으로는 소재지번검색이 안 되고, 도로명이 등기에 병기되지 않아
    # 도로명주소검색도 0건이었다 — 등기소도 이 경우를 "도로명으로 전환되지 않은 등기기록일 수 있다"고
    # 안내한다. 그런데 같은 도로명 주소 한 줄을 **간편검색**에 넣으면 정확히 이 등기 1건이 잡혔다
    # (간편검색은 주소 한 줄을 국가주소정보와 연결해 해석해서 등기부상 표기와 무관하게 찾는다 —
    # 그렇게 동작하는 것으로 확인됨, 내부 원리는 추정). 그래서 도로명주소검색이 0건이면 ①간편검색(도로명
    # 주소 한 줄) → ②소재지번검색 순으로 자동 재시도한다. 간편검색을 토지·일반건물에 못 쓰게 했던
    # 2026-09-14 결정은 "지번"으로 검색할 때 이웃 필지까지 섞여 나오는 문제였고, 여기는 건물번호가 붙은
    # 도로명 주소라 그 문제가 없다(그래도 여러 건이면 아래 좁히기가 도로명+번호로 한 번 더 걸러낸다).
    road_loc_used = payload.get('road_search') or {}
    road_search_was_used = (property_category in ('건물', '집합건물')
                            and road_loc_used.get('road_name') and road_loc_used.get('road_building_no'))
    if not rows and road_search_was_used:
        _dismiss_road_search_no_result_popup_if_present(driver)
        _dismiss_dong_ho_required_popup_if_present(driver)  # [2026-11-20] 동·호 없는 집합건물은 "0건" 안내창 대신 이 창이 뜬다(위 DONG_HO_REQUIRED_NOTICE_MARKER 주석)
        road_address_text = ' '.join(p for p in [road_loc_used.get('sido'), road_loc_used.get('sigungu'),
                                                 road_loc_used.get('road_name'), road_loc_used.get('road_building_no')] if p)
        if property_category == '집합건물':
            if road_loc_used.get('building_dong_no'):
                road_address_text += f" {road_loc_used['building_dong_no']}동"
            if road_loc_used.get('room_no'):
                road_address_text += f" {road_loc_used['room_no']}호"
        fallbacks = [
            ('간편검색(도로명 주소 한 줄)', lambda: _search_via_simple_search(
                driver, wait, dict(payload, search_address=road_address_text), property_category, loc, _fail)),
            ('소재지번검색', lambda: _search_via_location_search(driver, wait, payload, property_category, loc, _fail)),
        ]
        for label, run_fallback in fallbacks:
            print(f'[진행] 도로명주소검색 0건 — {label}으로 재시도 (등기소 안내: 도로명으로 전환되지 않은 등기기록일 수 있음)', flush=True)
            fail = run_fallback()
            if fail is not None:
                return fail
            rows = _visible_result_rows(driver)
            if not rows:
                _wait_until_ready(driver, lambda: bool(_visible_result_rows(driver)), 3.0, label='검색결과 표', report_timeout=False)  # [2026-10-24] 고정 3초 → 줄이 나타나는 즉시(최대 3초)
                rows = _visible_result_rows(driver)
            if rows:
                print(f'[진행] {label}으로 {len(rows)}건 찾음', flush=True)
                break
            _dismiss_simple_search_unavailable_popup_if_present(driver)  # [2026-11-01] 간편검색 장애 안내창이면 여기서 닫는다(다음 검색방법 클릭이 가려지지 않게)
            print(f'[진행] {label}도 0건', flush=True)
    print(f'[진행] 검색결과 {len(rows)}건 확인', flush=True)
    matched = [tr for tr in rows if _row_category_text(tr) == property_category]

    if len(matched) > 1 and loc.get('sigungu'):
        narrowed = []
        for tr in matched:
            addr_td = _find_row_addr_cell(tr)
            if addr_td is None:
                continue
            if loc['sigungu'] in addr_td.text:
                narrowed.append(tr)
        if 0 < len(narrowed) < len(matched):
            matched = narrowed

    # [2026-09-18 추가 — 사용자 발견, 실사용 재현으로 확인] 간편검색은 지번을 느슨하게 매칭한다 —
    # "수청동 620-1"로 검색했는데 바로 옆 필지(620-3/620-4/620-5)의 건물까지 결과에 섞여 나온 사례
    # (매물 400603, 4건 중 3건이 다른 지번)로 재현·확인했다. 검색결과 주소란에는 실제 지번이 그대로
    # 찍혀 있으므로("[ 수청동 620-1 ]" 형식), 동/리+지번을 붙인 문자열이 그대로 포함된 줄로 좁힌다 —
    # 854687(동일 지번, 동만 다른 경우)과는 반대 상황이라 이 좁히기로는 안 줄어들 수 있는데, 그때는
    # 그대로 두고 아래 동 표시 좁히기가 마저 처리한다(순서상 서로 방해되지 않음). "620"이 "620-1"의
    # 앞부분으로 잘못 걸리지 않도록(둘 다 우리 지번보다 긴 지번의 일부일 수 있음) 뒤에 "-숫자" 또는
    # 숫자가 더 이어지지 않는지 확인한다(위 동 표시 좁히기와 같은 이유의 경계 확인).
    if len(matched) > 1 and loc.get('dong_or_li') and loc.get('jibun'):
        dongJibun = _squash(loc['dong_or_li'] + loc['jibun'])
        dongJibunPattern = re.compile(r'(?<!\d)' + re.escape(dongJibun) + r'(?!-?\d)')
        narrowed = []
        for tr in matched:
            addr_td = _find_row_addr_cell(tr)
            if addr_td is None:
                continue
            if dongJibunPattern.search(_squash(addr_td.text)):
                narrowed.append(tr)
        if 0 < len(narrowed) < len(matched):
            print(f'[진행] 검색결과 {len(matched)}건 — 지번("{loc["jibun"]}")으로 {len(narrowed)}건으로 좁힘', flush=True)
            matched = narrowed

    # [2026-10-04 추가] 위 도로명주소검색 0건 → 간편검색 재시도로 얻은 결과는 등기부상 지번이 우리 지번과
    # 다를 수 있어(위 지번 좁히기가 못 거름) 도로명+건물번호로 한 번 더 좁힌다. "14-8"이 "14-80"/"14-8-1"의
    # 앞부분으로 잘못 걸리지 않도록 뒤에 숫자가 더 이어지지 않는지 확인한다(위 지번 좁히기와 같은 경계 확인).
    road_name_no_for_narrow = _squash(road_loc_used.get('road_name', '')) + _squash(road_loc_used.get('road_building_no', ''))
    if len(matched) > 1 and road_name_no_for_narrow:
        roadPattern = re.compile(re.escape(road_name_no_for_narrow) + r'(?!-?\d)')
        narrowed = []
        for tr in matched:
            addr_td = _find_row_addr_cell(tr)
            if addr_td is None:
                continue
            if roadPattern.search(_squash(addr_td.text)):
                narrowed.append(tr)
        if 0 < len(narrowed) < len(matched):
            print(f'[진행] 검색결과 {len(matched)}건 — 도로명+건물번호("{road_name_no_for_narrow}")로 {len(narrowed)}건으로 좁힘', flush=True)
            matched = narrowed

    # [2026-09-17 추가 — 사용자 발견, 실사용 재현·웹 조사로 확인] 한 지번 위에 일반건물이 2동 이상이면
    # 「건축물대장의 기재 및 관리 등에 관한 규칙」 제5조에 따라 총괄표제부에 "제1동"/"제2동"처럼 동
    # 단위로 구분 표기하는 게 법정 표준이다(매물 854687로 재현: 소재지번검색·도로명주소검색 둘 다
    # "...외 1필지 1동"/"...외 1필지 2동" 2건으로 갈렸고, 소유자도 마스킹돼 같아서 구분 불가였다 —
    # 도로명주소도 두 건물이 완전히 동일해서 소용없었음, 이 함수 docstring/커밋이력 참고). 이 동
    # 번호는 매물번호 기반 payload는 'brtit_dong_name'("제1동" 형식, getIrosIssuePayload()가 채움)에,
    # 직접입력 payload는 location_search.building_dong_no(숫자만, buildManualIrosPayload() 참고)에
    # 있다 — 둘 다 값의 출처만 다를 뿐 검색결과 주소란 텍스트와 대조하는 용도는 같으므로 나란히
    # 확인한다. "1동"이 "21동"의 부분 문자열로 잘못 걸리지 않도록 숫자 경계를 확인한다(정규식 음성
    # 전방탐색).
    if len(matched) > 1:
        dongName = re.sub(r'^제\s*', '', str(payload.get('brtit_dong_name') or '').strip())
        if not dongName:
            buildingDongNo = str(loc.get('building_dong_no') or '').strip()
            if buildingDongNo:
                dongName = buildingDongNo + '동'
        if dongName and re.match(r'^\d+동$', dongName):
            dongPattern = re.compile(r'(?<!\d)' + re.escape(dongName))
            narrowed = []
            for tr in matched:
                addr_td = _find_row_addr_cell(tr)
                if addr_td is None:
                    continue
                if dongPattern.search(_squash(addr_td.text)):
                    narrowed.append(tr)
            if 0 < len(narrowed) < len(matched):
                print(f'[진행] 검색결과 {len(matched)}건 — 동 표시("{dongName}")로 {len(narrowed)}건으로 좁힘', flush=True)
                matched = narrowed

    # [2026-11-20] 호 정보 없는 건물 단위 집합건물 매물 — 후보가 전부 같은 건물의 호들이면 가장 낮은 호를 자동 선택한다(위 _pick_lowest_unit_when_all_same_building 주석 참고).
    # 어느 호를 골랐는지는 아래 결제대상 표 확인 줄("등기상 주소 … 확인 완료")에 그 호가 그대로 찍힌다.
    if len(matched) > 1 and property_category == '집합건물' and not loc.get('room_no'):
        candidate_addresses = [(_find_row_addr_cell(tr).text if _find_row_addr_cell(tr) is not None else '') for tr in matched]
        lowest_index = _pick_lowest_unit_when_all_same_building(candidate_addresses)
        if lowest_index is not None:
            print(f'[진행] 검색결과 {len(matched)}건이 모두 같은 건물의 서로 다른 호 — 호 정보가 없는 건물 단위 매물이라 가장 낮은 호를 자동 선택: {candidate_addresses[lowest_index].strip()}', flush=True)
            matched = [matched[lowest_index]]

    if len(matched) == 0:
        # [2026-10-07 진단 추가 — 오류로그 #2103/#2110] 이 지점은 "검색결과는 있는데 부동산구분이 찾는 구분과 다른
        # 줄뿐"일 때 도달한다(위 matched 계산). 구분이 어긋난 이유(예: 집합건물로 찾았는데 등기소엔 일반건물로
        # 등재)를 로그만으로 알 수 있도록 찾는 구분·결과의 구분·결과 주소 일부를 메시지에 남긴다. 구분이 어긋난
        # 줄을 자동으로 고르게 하지는 않는다 — 다른 물건을 결제하는 사고가 되기 때문.
        found_categories = sorted({_row_category_text(tr) or '(빈값)' for tr in rows})
        sample_addresses = []
        for tr in rows[:3]:
            addr_td = _find_row_addr_cell(tr)
            sample_addresses.append((addr_td.text.strip() if addr_td is not None else '(주소칸 못찾음)')[:80])
        return _fail(f'검색결과에서 일치하는 부동산을 찾지 못했습니다. (찾는 구분={property_category}, '
                     f'결과 {len(rows)}건의 구분={found_categories}, 결과 주소 예={sample_addresses})')

    owner_masked = ''
    selected_unique_no = ''  # 검색결과에서 특정한 1건의 부동산 고유번호 — 아래 결제대상 표 대조에 쓴다
    if len(matched) > 1:
        # [2026-09-19 재설계 — 사용자 지적 "여러 건이면 조용히 실패하고 끝나는 게 문제"] 예전엔 여기서
        # 바로 실패 처리했다 — 캡차·결제확인처럼 사람 판단이 필요한 상황인데 사람에게 알리지도 않고
        # 조용히 죽는 셈이었다(매물 278720 실사용 재현 — 저장된 정보만으로는 두 후보를 구분할 수
        # 없었다). 대신 사람에게 알리고, 브라우저 창에서 직접 체크+[다음]까지 마치고 넘어가길 기다린다
        # (_wait_for_human_to_pick_property() 참고) — 성공하면 아래 등기기록유형 선택 대기 루프로
        # 곧장 이어간다(사람이 이미 선택·[다음]까지 마쳤으므로 자동 선택 코드는 건너뛴다).
        if not _wait_for_human_to_pick_property(driver, len(matched)):
            return _fail(f'검색결과가 {len(matched)}건이라 자동으로 고르지 못했고, 담당자 선택도 시간 내에 끝나지 않았습니다.')
    else:
        row = matched[0]
        # [2026-11-20 추가 — 매물 111613] 고른 줄이 [전유] 버튼만 있는 건물 줄이면 호실을 펼쳐 찾는 호의 줄로 바꾼다 — 이후 선택·고유번호 대조는 전부 그 호실 줄 기준이다.
        # 건물 줄은 라디오가 없어 "클릭하지 않음"(아래 len(rows)==1 판단)이 성립하지 않으므로 호실 줄로 바뀐 경우엔 반드시 직접 선택한다.
        resolved_unit_row_from_building = False
        if _is_building_row_needing_unit_expansion(row):
            unit_row, unit_fail_reason = _resolve_unit_row_under_building_row(driver, row, loc)
            if unit_row is None:
                return _fail(unit_fail_reason, owner_masked)
            row = unit_row
            resolved_unit_row_from_building = True
        # [2026-09-07 추가 — 사용자 요청] 소유자 대조 — 등기소는 소유자를 "지**"처럼 가려서 보여준다
        # (content_iros.js에서 라이브로 확인된 사실, 2026-08-23). 완전일치 검사는 애초에 불가능하므로,
        # 담당자가 눈으로 대조할 수 있게 값만 그대로 돌려준다(자동 판정/중단에는 쓰지 않는다).
        try:
            owner_masked = row.find_element(By.CSS_SELECTOR, 'td[data-col_id="nomprs_name"]').text.strip()
        except NoSuchElementException:
            owner_masked = ''
        print(f'[진행] 대상 부동산 1건 특정 — 소유자(마스킹)={owner_masked}', flush=True)
        unique_in_row = re.search(r'\d{4}-\d{4}-\d{6}', row.text or '')
        selected_unique_no = unique_in_row.group(0) if unique_in_row else ''

        # [2026-09-19 수정 — 실사용 재현으로 원인 확인, 매물 10385] 예전엔 이 줄 선택 칸(WebSquare 그리드)
        # 안에서 <input>을 찾아 "이미 체크됐는지" 확인한 뒤에만 클릭했는데, 그 선택자가 실제로는 input을
        # 못 찾아(NoSuchElementException) 매번 "체크 안 됨"으로 잘못 판단했다 — 그 결과 검색결과가 1건이라
        # 사이트가 이미 자동으로 체크해둔 행을(위쪽 "검색결과 0건" 처리 부분 참고, 매물 490302/861597로
        # 이미 확인된 사이트 동작) 다시 눌러서 꺼버리는 사고로 이어졌다(담당자가 화면에서 체크 해제되는
        # 걸 직접 목격 — 예전에 고쳤다고 여겼던 매물 400603과 같은 유형의 사고가 감지 실패로 재발).
        #
        # DOM 선택자를 더 정밀하게 맞추려고 또 추측하는 대신, 이미 확실히 알고 있는 사실 두 가지로
        # 접근을 바꾼다: ①원본 검색결과(len(rows), 위에서 이미 구함)가 1건이면 사이트가 자동 선택하므로
        # 아예 클릭하지 않는다 — 여러 건 중 우리가 동/지번으로 좁혀 1건만 골랐을 때(len(rows) > 1)만
        # 사이트가 선택을 안 해주므로 그때만 클릭한다. ②"진짜 선택됐는지"는 DOM 상태를 우리가 추측하지
        # 않고, [다음]을 누른 뒤 사이트 자신이 "열람발급할 부동산을 선택하시기 바랍니다" 안내창을
        # 띄우는지로 판단한다 — 이게 선택 여부를 가장 확실하게 알려주는 신호다.
        sel_cell = row.find_element(By.CSS_SELECTOR, 'td[data-col_id="rad_sel"]')

        def _click_selection_cell():
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", sel_cell)
            try:
                ActionChains(driver).move_to_element(sel_cell).click().perform()
            except Exception as e:
                print(f'[진행] 부동산 선택 클릭 실패({type(e).__name__}) — execute_script 방식으로 재시도', flush=True)
                _click_with_fallback(driver, sel_cell)
            time.sleep(0.5)
            # [2026-11-20 추가 — 매물 111613] 라디오가 실제로 체크됐는지 직접 읽는다(실화면 실험으로 체크 전 False → 클릭 후 True로 읽히는 것 확인). 안 됐으면 라디오 자체를
            # 한 번 더 누른다 — 안내창은 [다음] 뒤에야 알려주므로, 선택 자체가 실패한 경우를 그 전에 잡는다. 이미 체크된 라디오를 다시 눌러도 체크는 유지된다.
            try:
                radio_in_cell = sel_cell.find_element(By.CSS_SELECTOR, 'input[type="radio"]')
                if not radio_in_cell.is_selected():
                    print('[진행] 부동산 선택 클릭 뒤에도 라디오가 체크되지 않아 라디오를 직접 한 번 더 누름', flush=True)
                    _click_with_fallback(driver, radio_in_cell)
            except (NoSuchElementException, StaleElementReferenceException):
                pass

        if len(rows) == 1 and not resolved_unit_row_from_building:
            print('[진행] 부동산 선택 — 검색결과 원본이 1건이라 사이트가 이미 선택한 상태로 보고 클릭하지 않음', flush=True)
        else:
            print(f'[진행] 부동산 선택 — 원본 검색결과 {len(rows)}건 중 조건에 맞는 1건을 좁혔으므로 직접 클릭', flush=True)
            _click_selection_cell()

        nb = _next_button(driver)
        if not nb:
            return _fail('[다음] 버튼을 찾지 못했습니다(부동산 선택 후).', owner_masked)
        click_started_at = time.time()
        _click_with_fallback(driver, nb)
        click_seconds = time.time() - click_started_at
        # [2026-10-24] 고정 0.6초 대신 "'부동산을 선택하시기 바랍니다' 안내창이 뜨거나, 다음 화면(등기기록유형 선택)이 나타날 때까지"(최대 2초) —
        # 바로 아래에서 확인하는 두 가지 결과. 안내창이 뜨는지가 이 대기의 목적이다(선택이 안 됐을 때만 뜬다).
        _, ready_seconds = _wait_until_ready(driver, lambda: _is_selection_required_popup_visible(driver)
                                             or bool(driver.find_elements(By.ID, f'{BASE}_sel_cpab_kncd_input_0')), 2.0,
                                             label='부동산 선택 [다음] 이후 화면')
        print(f'[측정] 부동산 선택 [다음] 클릭 {click_seconds:.2f}초(등기소 처리) · 다음 화면/안내창 신호까지 {ready_seconds:.2f}초(예전 고정 0.6초)', flush=True)  # [2026-10-20 측정용]

        if _is_selection_required_popup_visible(driver):
            # 예상과 반대로 선택이 안 돼 있었던 경우(또는 반대로 이미 선택된 걸 눌러 꺼버린 경우) —
            # 사이트가 직접 알려준 신호이므로 추측 없이 그대로 따른다: 안내창을 닫고 체크박스를 눌러
            # 다시 선택한 뒤 [다음]을 한 번 더 시도한다.
            print('[진행] "열람발급할 부동산을 선택하시기 바랍니다" 안내창 발견 — 다시 선택 후 재시도', flush=True)
            _dismiss_selection_required_popup(driver)
            _click_selection_cell()
            nb2 = _next_button(driver)
            if not nb2:
                return _fail('[다음] 버튼을 찾지 못했습니다(부동산 재선택 후).', owner_masked)
            _click_with_fallback(driver, nb2)
            time.sleep(0.6)
            if _is_selection_required_popup_visible(driver):
                return _fail('부동산을 선택했지만 "열람발급할 부동산을 선택하시기 바랍니다" 안내창이 계속 뜹니다.', owner_masked)

        print('[진행] 부동산 선택 완료, 다음 화면으로 이동', flush=True)

    record_select_el = None
    for _ in range(20):
        try:
            record_select_el = driver.find_element(By.ID, f'{BASE}_sel_cpab_kncd_input_0')
            break
        except NoSuchElementException:
            # [2026-09-07] 이 루프는 최악의 경우 20초를 통째로 소진한다 — 설치 안내 페이지로
            # 튕긴 상태라면 그 20초를 다 기다릴 필요 없이 바로 포기하고 재시도로 넘어간다.
            _guard_not_stuck_on_security_page(driver)
            titles = _visible_section_titles(driver)
            if any('소재지번 선택' in t for t in titles):
                nb2 = _next_button(driver)
                if nb2:
                    _click_with_fallback(driver, nb2)
            time.sleep(0.5)
    if record_select_el is None:
        return _fail('등기기록유형 선택 화면에 도달하지 못했습니다.', owner_masked)
    print('[진행] 등기기록유형 선택 화면 도달', flush=True)

    wanted = payload.get('register_record_type') or '현재유효사항'
    try:
        Select(record_select_el).select_by_visible_text(wanted)
        print(f'[진행] 등기기록유형 "{wanted}" 선택 완료', flush=True)
    except Exception:
        pass  # 기본값 그대로 진행 — 조회에는 영향 없다
    # [2026-11-25] 직원이 발급 때 고른 추가사항(payload.extra_lists)을 체크한다. 자동 발급처럼 값이 없으면 예전과 같이 공동담보만 체크한다.
    # 직원이 명시적으로 고른 목록을 체크하지 못했는데 그대로 결제하면 돈만 내고 원하는 목록이 없는 등기부를 받게 되므로, 이 경우만 결제 전에 중단한다
    # (기본값의 공동담보는 예전처럼 못 체크해도 진행 — 부가 기능이라는 기존 판단 유지).
    explicit_extra_lists = payload.get('extra_lists')
    extra_list_results = _ensure_register_extra_lists_checked(
        driver, explicit_extra_lists if isinstance(explicit_extra_lists, list) else DEFAULT_REGISTER_EXTRA_LISTS)
    if isinstance(explicit_extra_lists, list):
        unchecked = [n for n, r in extra_list_results.items() if r not in ('checked', 'already')]
        if unchecked:
            return _fail('선택한 추가사항을 체크하지 못해 결제 전에 중단했습니다: ' + ', '.join(unchecked), owner_masked)
    # [2026-10-24 일부러 고정 대기로 유지] 위 select 선택이 사이트에 반영되기 전에 [다음]을 누르면 **다른 종류의 등기부(현재유효사항 ↔ 말소사항포함
    # 등)를 결제**하게 된다 — 돈이 나가는 문서 종류를 정하는 값이라, 반영 여부를 확실히 알 수 있는 신호를 실제 화면에서 확인하기 전에는
    # 고정 대기를 신호 대기로 바꾸지 않는다(신호 후보: 컴포넌트 값 확인 — 검증되면 바꿀 것).
    time.sleep(0.6)

    reached = None
    last_titles = []
    # 12회×2.5초(최악 30초) — 이 한도 안에서 "로딩 중 대기"와 "[다음] 화면 넘김"을 함께 소화한다.
    # 보안프로그램 설치페이지로 튕긴 경우는 _guard_not_stuck_on_security_page()가 먼저 끊으므로
    # 이 한도를 다 쓰는 일은 정말로 화면이 안 바뀔 때뿐이다.
    # [2026-10-20 변경 — 속도 개선] 고정 대기(로딩 중 1.5초·[다음] 뒤 1.5초)를 줄이면서 횟수(12회)로 세던 한도를 시간(18초)으로
    # 바꿨다 — 확인 간격이 짧아져도 등기소가 느린 순간을 견디는 최대 시간은 예전과 같게 유지하기 위함. 위 주석의 "최악 30초"가
    # 아니라 18초인 이유: 예전 루프는 매 바퀴 1.5초씩 12바퀴라 실제로는 약 18초 만에 끝났다(시뮬레이션 실측 19.7초) — 30초로
    # 잡으면 화면이 정말 안 넘어갈 때 실패를 알리는 시점이 예전보다 늦어진다. 진행로그는 제목이 바뀔 때만 남긴다(같은 줄 반복 방지).
    titles_deadline = time.time() + 18
    printed_titles = None
    was_loading = False
    stall_count_in_loop = 0   # [2026-11-20] [다음] 뒤 제목이 안 바뀐 횟수 — 아래 진단 기록용
    item_selection_done = set()  # [2026-11-29] 항목 전체선택을 이미 마친 목록(같은 화면에서 [다음]을 여러 번 눌러도 다시 누르지 않게)
    click_timeline = []       # [2026-11-28] [다음] 클릭마다 "어느 화면에서 눌렀고 넘어갔나" — 실패 메시지에 요약해 붙이려고(진행로그를 안 열어도 정체 양상을 알 수 있게)
    while time.time() < titles_deadline:
        _guard_not_stuck_on_security_page(driver)
        titles = _visible_section_titles(driver)
        if titles != printed_titles:
            print(f'[진행] 현재 화면 제목={titles}', flush=True)
            printed_titles = titles
        # [2026-09-08 변경 — 실측으로 원인 확인] 제목이 하나도 안 잡히는 건 "모르는 화면"이 아니라 대개
        # 아직 로딩 중인 상태다(WebSquare가 화면 내용을 갈아끼우는 사이 h4가 없거나 "처리 중입니다"
        # 레이어). 예전엔 1.5초 한 번 더 보고 곧바로 "예상하지 못한 화면"으로 실패시켰는데, 같은 매물이
        # 다른 시각엔 같은 지점을 통과했으므로 등기소 응답이 느린 순간을 실패로 오판한 것(994214,
        # 2026-09-08 17:18 진행로그) — 비어 있으면 [다음]을 누르지 않고 이 루프 안에서 다시 기다린다.
        if not titles:
            time.sleep(0.3)  # [2026-10-20] 1.5초 → 0.3초 간격으로 다시 본다(최대 대기는 위 30초 그대로)
            was_loading = True
            continue
        if was_loading:
            # [2026-10-20] 로딩(빈 제목)이 끝나 제목이 막 나타난 순간이면, [다음]을 누르기 전에 한 번 더 쉬었다가 다시 본다 —
            # _wait_for_section_titles_to_change()의 settle_seconds와 같은 이유(새 화면 버튼이 막 붙는 사이에 누르지 않게).
            was_loading = False
            time.sleep(0.3)
            continue
        last_titles = titles
        if any(k in t for t in titles for k in PAYMENT_TITLES):
            reached = 'payment'
            break
        if not any(k in t for t in titles for k in PASS_THROUGH_TITLES):
            return _fail(f'예상하지 못한 화면입니다 — {titles}', owner_masked)
        # [2026-11-29] 등기소 안내창이 [다음]을 가리고 있으면 눌러 봐야 안 먹힌다 — 예전엔 "가림막이 5초 안 사라짐"을 두 번 기다리고서야(약 13초) 막연한 실패로 끝났다.
        # 아는 두 안내창은 바로 사유를 밝히고 멈춘다(창은 호출부가 열어 둔다). 어느 쪽도 사람이 뜻을 모르는 채 [예]/[확인]을 자동으로 누르지 않는다.
        for popup_text in _current_popup_texts(driver):
            if '사전음영화' in popup_text and payload.get('pre_imaging_request'):
                # [2026-11-29] 영구보존문서 음영화 신청을 접수한다(무료) — 등기부 열람을 결제대상에 담지 않고 여기서 끝난다. 접수 결과는 호출부가 서버에 기록한다.
                imaging = _request_pre_imaging(driver, phone=str(payload.get('pre_imaging_phone') or ''))
                if not imaging.get('ok'):
                    return _fail(imaging.get('message', '음영화 신청에 실패했습니다.'), owner_masked)
                return {'ok': True, 'address': '', 'unique_no': imaging.get('unique_no', ''), 'owner_masked': owner_masked, 'message': '', 'pre_imaging': imaging, 'view_fee_won': None}
            if '사전음영화' in popup_text:
                # [2026-11-29 실제 시험으로 확인한 사실] 영구보존문서(도면·신탁원부 등)는 등기부와 별개의 문서(문서구분 "영구보존문서")라서 등기소의 음영화(스캔) 작업이 끝나야 받을 수 있다 —
                # 이 안내의 [확인]은 결제가 아니라 별도의 "음영화 신청"(무료 접수) 화면으로 넘어간다. 접수 뒤 "음영화 요청결과" 탭에 [처리중]으로 올라오고 완료예정일시가 정해지며(시험 건은 3일 뒤),
# 처리완료가 되면 그 탭에서 열람수수료(1,100원)를 결제해 열람한다. 이 흐름의 자동화는 아직 없어 여기서 멈춘다.
                return _fail('영구보존문서(도면·신탁원부 등)는 등기소의 음영화(스캔) 작업이 끝나야 받을 수 있어 즉시 발급되지 않습니다 — 등기소가 "사전음영화 신청" 안내를 띄워 멈췄습니다. '
                             '[확인]을 누르면 별도의 음영화 신청(접수는 무료, 완료예정일시가 안내되고 완료 뒤 열람수수료 결제)으로 넘어갑니다. 자동 신청은 아직 지원하지 않습니다. '
                             '지금 바로 받으려면 영구보존문서목록을 빼고 다시 신청하고, 영구보존문서가 필요하면 열린 등기소 창에서 직접 음영화 신청을 진행해주세요.', owner_masked)
            if '선택되지 않았습니다' in popup_text:
                return _fail(f'등기소가 "{popup_text[:60]}" 안내를 띄워 멈췄습니다 — 고른 목록의 항목이 선택되지 않은 상태입니다. 열린 등기소 창에서 항목을 선택해 진행해주세요.', owner_masked)
        # [2026-11-29] 직원이 고른 매매목록·영구보존문서목록의 구역이 보이면 [다음] 전에 항목을 전부 체크한다(안 하면 등기소가 "그대로 진행하시겠습니까?"로 막는다 — 위 상수 설명 참고).
        if isinstance(explicit_extra_lists, list):
            pending_lists = [n for n in explicit_extra_lists
                             if n in EXTRA_LISTS_NEEDING_ITEM_SELECTION and n not in item_selection_done
                             and any(EXTRA_LISTS_NEEDING_ITEM_SELECTION[n] in t for t in titles)]
            if pending_lists:
                selection_results = _select_all_items_of_extra_list_sections(driver, pending_lists)
                item_selection_done.update(pending_lists)
                # [2026-11-29] 영구보존문서가 이미 음영화 처리 중이면(등기소가 항목을 비활성으로 둠) 새로 접수할 것도, 선택할 것도 없다 — 음영화 접수 요청이면 "이미 접수됨"으로 끝낸다
                # (신청번호는 이 화면에 없어 모른다 — 호출부는 새로 기록하지 않는다). 일반 발급이면 그 목록만 빠진 채 계속 진행한다.
                if payload.get('pre_imaging_request') and selection_results.get('영구보존문서목록') == 'already_imaging':
                    print('[진행] 영구보존문서가 이미 음영화 처리 중이라 새로 접수하지 않고 종료', flush=True)
                    return {'ok': True, 'address': '', 'unique_no': '', 'owner_masked': owner_masked, 'message': '',
                            'pre_imaging': {'ok': True, 'already_in_progress': True}, 'view_fee_won': None}
                not_done = [n for n, r in selection_results.items() if r in ('partial', 'error', 'section_not_found')]
                if not_done:
                    return _fail('선택한 추가사항의 항목을 모두 선택하지 못해 결제 전에 중단했습니다: ' + ', '.join(not_done)
                                 + ' — 열린 등기소 창에서 직접 선택한 뒤 진행하거나, 해당 목록을 빼고 다시 신청해주세요.', owner_masked)
        nb3 = _next_button(driver)
        if not nb3:
            return _fail(f'[다음] 버튼을 찾지 못했습니다 — {titles}', owner_masked)
        click_started_at = time.time()
        _click_with_fallback(driver, nb3)
        click_seconds = time.time() - click_started_at
        wait_started_at = time.time()
        changed_after = _wait_for_section_titles_to_change(driver, titles)  # [2026-10-20] 예전 고정 1.5초 대기 — 함수 설명 참고
        click_timeline.append(f'{len(click_timeline) + 1}번째 {titles} → ' + ('안 넘어감' if changed_after is None else f'{changed_after:.1f}초 만에 넘어감')
                              + f'(클릭 {click_seconds:.1f}초)')
        if changed_after is None:
            # [2026-11-20] 제목이 안 바뀌었다 = 이번 [다음]이 안 먹혔을 수 있다 — 첫 두 번만 그 순간의 화면 증거를 남긴다(_capture_stall_diagnostics 참고).
            stall_count_in_loop += 1
            if stall_count_in_loop <= 2:
                _capture_stall_diagnostics(driver, titles, stall_count_in_loop)
        # [2026-10-20 측정용 기록] 예전 코드는 클릭 뒤 무조건 1.5초를 기다렸다 — 이번에 실제로 기다린 시간과 나란히 남긴다
        print(f'[측정] {titles} [다음] 클릭 {click_seconds:.2f}초(등기소 처리) · 제목 변화 '
              f'{"없음(1.5초 기다림)" if changed_after is None else f"{changed_after:.2f}초 뒤"} · '
              f'이번 대기 {time.time() - wait_started_at:.2f}초(예전 고정 1.5초)', flush=True)

    if reached != 'payment':
        # [2026-11-28] 18초 동안 [다음]을 몇 번 눌렀고 각각 어떻게 됐는지를 함께 남긴다 — 화면 상태(떠 있는 안내창 등)는 _fail이 붙이는 _diag_snapshot이 맡는다.
        return _fail(f'결제대상 확인 화면에 도달하지 못했습니다(마지막으로 본 화면 제목={last_titles}). [다음] 클릭 기록: '
                     + ('; '.join(click_timeline[-6:]) if click_timeline else '(한 번도 못 눌렀음)'), owner_masked)
    print('[진행] 결제대상 확인 화면 도달', flush=True)

    # [2026-10-07 수정 — 오류로그 #2111/#2112] 화면 제목이 먼저 바뀐 뒤 표가 그려지는 데 시간이 걸리는 PC에서
    # 0.5초 대기 후 곧바로 찾으면 NoSuchElementException이 그대로 터져 "자동화 중 오류"로 보고됐다(같은 파일의
    # 결제대상목록 조회 두 곳은 이미 이 예외를 잡아 정상 실패로 처리한다). 최대 10초까지 표가 나타나길 기다리고,
    # 그래도 없으면 같은 방식으로 정상 실패 처리한다. 왜 이 두 번에서만 늦었는지(PC 속도/등기소 지연)는 확인 못 함.
    # [2026-10-20 변경 — 속도 개선] 고정 0.5초를 빼고, 표 자체가 아니라 "표에 내용 있는 줄이 보일 때"까지 기다린다(최대 10초 그대로) —
    # 위 사례처럼 표가 늦게 그려지는 경우 표 틀만 먼저 생기고 줄이 아직 없는 순간에 읽어 "일치하는 줄 없음"으로 끝나지 않게 하기 위함.
    def _pay_tbody_with_filled_row(d):
        tbody = d.find_element(By.ID, f'{BASE}_grd_bpay_obj_list_body_tbody')
        for tr in tbody.find_elements(By.TAG_NAME, 'tr'):
            if 'display: none' not in (tr.get_attribute('style') or '') and tr.text.strip() != '':
                return tbody
        return False
    try:
        pay_tbody = WebDriverWait(driver, 10, poll_frequency=0.25,
                                  ignored_exceptions=(NoSuchElementException, StaleElementReferenceException)).until(_pay_tbody_with_filled_row)
    except TimeoutException:
        return _fail('결제대상 확인 화면의 결제대상 표를 10초 안에 찾지 못했습니다.', owner_masked)
    pay_rows = [tr for tr in pay_tbody.find_elements(By.TAG_NAME, 'tr')
                if 'display: none' not in (tr.get_attribute('style') or '')]

    dong_jibun = _squash(loc['dong_or_li']) + _squash(loc['jibun'])
    # [2026-09-28 추가 — 실사용 재현으로 확인, 매물 633337] 검색 자체(소재지번검색/도로명주소검색
    # 어느 쪽이든)는 성공해도, 이 최종 대조 단계는 지금까지 location_search의 동/리 표기(loc)만 보고
    # 있었다 — 등기부상 실제 표기가 다르면(예: 저장된 값은 "원동"인데 실제는 "원리") 검색결과가
    # 1건이라 이미 올바른 물건이 선택된 상태인데도 "일치하는 줄을 찾지 못했습니다"로 잘못 실패
    # 처리됐다. 도로명주소는 국가 부여값이라 이런 표기 불일치가 없으므로(run_search_dispatch()가
    # 도로명주소검색을 우선하는 이유와 동일), road_search 데이터가 있으면 대조 후보로 함께 쓴다 —
    # 동/리 표기 또는 도로명 표기 둘 중 하나만 일치해도 통과시킨다.
    road_loc = payload.get('road_search') or {}
    road_name_no = _squash(road_loc.get('road_name', '')) + _squash(road_loc.get('road_building_no', ''))
    # [2026-10-04 추가 — 로컬 재현으로 발견, 매물 716318] 아래 주소 대조만으로는 같은 지번의 **다른 문서**를
    # 구분하지 못한다 — 결제대상(장바구니)에 같은 "청학동 290-5"의 토지 등기가 남아 있으면(이전 테스트·이전
    # 신청의 잔여물은 "취소(추가)"로 일부러 안 비운다) 건물을 조회했는데도 그 토지 줄이 먼저 걸려 체크까지
    # 눌러버렸다(건물 고유번호 1348-2021-029049 대신 토지 1348-2023-029852을 확정으로 돌려줌) — 결제로
    # 이어지면 엉뚱한 문서에 돈을 쓰는 사고다. 검색결과에서 이미 확정한 1건의 고유번호가 있으면(위
    # selected_unique_no) 그 번호가 적힌 줄만 대상으로 삼는다 — 주소 표기(동/리·지번·도로명) 불일치와도
    # 무관하게 가장 확실한 식별자다. 고유번호를 못 읽은 예외(사람이 직접 고른 경우 등)에만 예전처럼
    # 주소로 대조한다.
    for tr in pay_rows:
        addr_td = _find_row_addr_cell(tr)
        if addr_td is None:
            continue
        addr_text = addr_td.text.strip()
        squashed_addr = _squash(addr_text)
        if selected_unique_no:
            if selected_unique_no not in (tr.text or ''):
                continue
        else:
            if loc.get('sigungu') and _squash(loc['sigungu']) not in squashed_addr:
                continue
            if dong_jibun not in squashed_addr and not (road_name_no and road_name_no in squashed_addr):
                continue
        try:
            checkbox = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] input[type="checkbox"]')
            if not checkbox.is_selected():
                _click_with_fallback(driver, tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] label'))
                # [2026-10-24] 고정 0.8초 대신 "체크 상태가 될 때까지"(최대 2초) — 결제는 체크된 줄 전부에 나가므로 체크 반영 여부가 이 대기의 본래 목적이다
                _wait_until_ready(driver, checkbox.is_selected, 2.0, label='결제대상 줄 체크')
        except NoSuchElementException:
            pass
        # [2026-10-04 추가] 결제는 "체크된 줄 전부"에 나가므로, 장바구니에 남아있던 다른 줄(이전 테스트·신청의
        # 잔여물 — "취소(추가)"로 일부러 안 비운다)이 미리 체크돼 있으면 같이 결제될 수 있다. 대상 줄 외에
        # 체크된 줄은 해제한다(일괄발급은 이후 단계에서 전체선택을 다시 하므로 영향 없다).
        for other in pay_rows:
            if other is tr:
                continue
            try:
                other_checkbox = other.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] input[type="checkbox"]')
                if other_checkbox.is_selected():
                    _click_with_fallback(driver, other.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] label'))
                    _wait_until_ready(driver, lambda: not other_checkbox.is_selected(), 2.0, label='다른 결제대상 줄 체크 해제')  # [2026-10-24] 고정 0.5초 → 해제 상태 신호
                    print('[진행] 대상이 아닌 다른 결제대상 줄이 체크돼 있어 해제함', flush=True)
            except NoSuchElementException:
                continue
        unique_no = ''
        m = re.search(r'\d{4}-\d{4}-\d{6}', tr.text)
        if m:
            unique_no = m.group(0)
        print(f'[진행] 등기상 주소·고유번호 확인 완료 — 주소={addr_text}, 고유번호={unique_no}', flush=True)
        # 여기서 반드시 멈춘다 — [결제] 버튼은 절대 누르지 않는다(원본 크롬확장의 확고한 원칙).
        # [2026-11-29] 이 줄의 열람수수료 — 결제로 이어가는 호출부(issue_real_estate_register/일괄)가 기준(IROS_VIEW_FEE_WON)과 다르면 결제 전에 멈추는 데 쓴다. 조회만 하는 호출은 쓰지 않는다.
        row_view_fee = _read_row_view_fee_won(tr)
        print(f'[진행] 결제대상 줄 열람수수료 = {("%s원" % format(row_view_fee, ",")) if row_view_fee is not None else "읽지 못함"} (기준 {IROS_VIEW_FEE_WON:,}원)', flush=True)
        return {'ok': True, 'address': addr_text, 'unique_no': unique_no, 'owner_masked': owner_masked, 'message': '', 'view_fee_won': row_view_fee}

    return _fail('결제대상 표에서 일치하는 줄을 찾지 못했습니다.', owner_masked)


# ────────────────────────────────────────────────────────────────────────
# [2026-09-07 신규] 등기부등본 전체 발급(로그인 → 결제 → 열람 → 다운로드) — 크롬확장
# content_iros.js의 같은 이름 함수들을 그대로 옮겼다(proceedToPaymentScreen/routeAfterPaymentClick/
# fillLoginPopupIfPresent/handleDuplicatePaymentScreen/preparePaymentScreen/finishAfterPaymentConfirm/
# viewAndSaveFromListRows).
# ────────────────────────────────────────────────────────────────────────

def _is_duplicate_payment_popup_visible(driver):
    """content_iros.js::isDuplicatePaymentPopupVisible() 이식 — "중복결제 확인"은 본문 섹션 h4로
    뜰 때도, body 바로 밑 별도 팝업창(id 중간에 열 때마다 바뀌는 숫자가 낌)으로 뜰 때도 있다."""
    if any('중복결제 확인' in t for t in _visible_section_titles(driver)):
        return True
    for el in driver.find_elements(By.CSS_SELECTOR, '[id$="_header_title"]'):
        try:
            if el.is_displayed() and '중복결제 확인' in el.text:
                return True
        except StaleElementReferenceException:
            continue  # [2026-10-24] 나열한 뒤 화면이 다시 그려져 낡은 항목 — 아직 아님으로 보고 다음 확인 때 다시 본다
    return False


def _handle_duplicate_payment_screen(driver):
    """이미 결제된 건이 있으면 [이동]으로 그 건을 쓴다(중복 결제 방지) — 여러 건이면 첫 줄."""
    try:
        tbody = driver.find_element(
            By.CSS_SELECTOR, '[id^="mf_wfm_potal_main_wfm_content"][id$="grd_dup_bpay_list_body_tbody"]')
    except NoSuchElementException:
        return False
    rows = [tr for tr in tbody.find_elements(By.TAG_NAME, 'tr') if 'display: none' not in (tr.get_attribute('style') or '')]
    if not rows:
        return False
    move_btn = None
    for e in rows[0].find_elements(By.CSS_SELECTOR, 'a, button, input'):
        text = (e.text or e.get_attribute('value') or '').strip()
        if '이동' in text:
            move_btn = e
            break
    if not move_btn:
        return False
    _click_with_fallback(driver, move_btn)
    time.sleep(1)
    return True


# [2026-11-20 신규 — 일괄연장 실패(bulk_95fbea3f2981)로 확인, 등기소 실화면 3회 관찰] 일괄발급은 결제대상 여러 건을 한 번에 [결제]하는데, 그중 일부가 오늘 이미 결제만 하고
# 열람 못 한 건이면 등기소가 "중복결제 확인" 팝업을 띄운다: "[이동](중단하고 그 처리 화면으로) / 팝업창을 닫기(중복되는 건을 삭제하고 다시 결제) / [결제계속](중복 그대로 결제)".
# 실제로 관찰한 사실: ①팝업을 [X]로 닫아도 결제대상 표의 줄은 그대로 남는다(자동으로 안 빠진다 — 안내문과 다름) ②[결제계속]은 같은 문서에 돈이 두 번 나간다(절대 안 누른다)
# ③단건용 처리([이동])는 첫 줄만 보고 나머지 건을 버린다. 그래서 일괄은 이미 결제된 건의 체크를 풀고 나머지 건만 결제한다 — 이미 결제된 건은 결제 뒤 열람 단계에서
# 미열람 목록으로 받는다(그 목록에 함께 나오는지는 실화면 확인 전 — 안 나오면 그 건만 열람 실패로 남고 결제는 정상).
_UNIQUE_NO_PATTERN = re.compile(r'\d{4}-\d{4}-\d{6}')


def _read_duplicate_payment_popup_unique_nos(driver):
    """열려 있는 "중복결제 확인" 팝업이 이미 결제됐다고 알려 주는 부동산 고유번호 집합(못 읽으면 빈 집합)."""
    try:
        tbody = driver.find_element(By.CSS_SELECTOR, '[id^="mf_wfm_potal_main_wfm_content"][id$="grd_dup_bpay_list_body_tbody"]')
    except NoSuchElementException:
        return set()
    unique_nos = set()
    for tr in tbody.find_elements(By.TAG_NAME, 'tr'):
        if 'display: none' in (tr.get_attribute('style') or ''):
            continue
        unique_nos.update(_UNIQUE_NO_PATTERN.findall(tr.text or ''))
    return unique_nos


def _close_duplicate_payment_popup(driver):
    """"중복결제 확인" 팝업을 [X 창닫기]로 닫는다(결제계속·이동이 아님). 닫혔으면 True. 닫기 버튼은 a.w2window_close(실화면에서 확인) — 헤더 감싸개(_header_control)는
    눌러도 안 닫혔다(2026-11-20 관찰)."""
    for el in driver.find_elements(By.CSS_SELECTOR, 'a.w2window_close'):
        try:
            if not el.is_displayed():
                continue
        except StaleElementReferenceException:
            continue
        _click_with_fallback(driver, el)
        closed, _ = _wait_until_ready(driver, lambda: not _is_duplicate_payment_popup_visible(driver), 4.0, label='중복결제 확인 팝업 닫힘')
        if closed:
            return True
    return False


def _split_cart_into_already_paid_and_unpaid(driver, already_paid_unique_nos):
    """결제대상 표에서 이미 결제된 건의 체크를 풀고(삭제하지 않는다 — 되돌릴 수 있게), 결제 대상으로 남은 건의 고유번호 목록을 돌려준다. 표를 못 읽으면 None.
    체크 상태를 실제로 확인해서(풀었다고 가정하지 않음) 돌려주므로, 호출부는 이 값으로 "정말 결제 안 된 건만 체크됐는지" 검증한 뒤에만 결제한다."""
    try:
        tbody = driver.find_element(By.ID, f'{BASE}_grd_bpay_obj_list_body_tbody')
    except NoSuchElementException:
        return None
    still_checked_unique_nos = []
    for tr in tbody.find_elements(By.TAG_NAME, 'tr'):
        if 'display: none' in (tr.get_attribute('style') or ''):
            continue
        found = _UNIQUE_NO_PATTERN.search(tr.text or '')
        if not found:
            continue
        unique_no = found.group(0)
        try:
            checkbox = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] input[type="checkbox"]')
            label = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] label')
        except NoSuchElementException:
            return None
        should_be_checked = unique_no not in already_paid_unique_nos
        if checkbox.is_selected() != should_be_checked:
            _click_with_fallback(driver, label)
            time.sleep(0.3)
        if checkbox.is_selected() != should_be_checked:
            return None   # 체크를 원하는 상태로 못 바꿨다 — 호출부가 중단한다(잘못 결제하지 않게)
        if should_be_checked:
            still_checked_unique_nos.append(unique_no)
    return still_checked_unique_nos


def _is_captcha_required(driver):
    """로그인화면에 캡차(자동입력 방지문자)가 나타났는지 확인한다. [2026-09-18 신규 — 실사용 중
    발견] 등기소가 반복된 자동화 접속을 감지해 로그인에 캡차를 요구하기 시작했다(매물 400603/854687
    반복 테스트 중 재현). 캡차는 사람이 직접 읽고 입력해야 하는 값이라 자동으로 풀 수 없다(정책상
    시도하지 않음) — 이 함수는 캡차가 나타났는지만 판별해서 사람에게 알리고 기다리는 용도로만 쓴다.
    선택자는 실제 로그인화면 HTML로 확인한 값(2026-09-18, 사용자 제공)."""
    # [2026-10-24 수정 — 682343] 로그인 버튼을 누르면 등기소가 로그인 화면을 통째로 지워, 칸을 찾은 직후 is_displayed()를 묻는 사이에 낡은
    # 참조가 되어 StaleElementReferenceException으로 죽었다. 새 화면에서 다시 찾아본다(StaleElement일 때만 즉시 재시도). 칸이 정말 없으면
    # 캡차가 끝난 것(False)이고, 재시도 한도까지 계속 다시 그려지면 화면 전환이 아직 안 끝난 것이라 "아직 캡차 화면"(True)으로 본다 —
    # 캡차가 끝났다고 잘못 판단해 다음 단계로 넘어가는 것보다, 호출부의 대기 루프가 한 번 더 확인하는 쪽이 안전하다.
    for _ in range(STALE_REFIND_ATTEMPTS):
        try:
            answer_input = driver.find_element(By.CSS_SELECTOR, 'input[id$="_answer___input"]')
            return answer_input.is_displayed()
        except NoSuchElementException:
            return False
        except StaleElementReferenceException:
            continue
    return True


def _wait_until_page_has_focus(driver, timeout_seconds=3.0):
    """크롬 창이 앞으로 와서 페이지가 실제로 키보드 포커스를 받을 때까지(document.hasFocus()) 기다린다.
    창이 활성화되는 중에 보낸 키 입력은 앞쪽이 유실된다(_prefill_login_page_credentials() 주석 참고).
    @return bool 포커스를 받았으면 True, 시간 안에 못 받았으면 False"""
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            if driver.execute_script('return document.hasFocus();'):
                return True
        except Exception:
            return False
        time.sleep(0.1)
    return False


# [2026-11-28 신규 — 사용자 요청 "무의미한 진단결과 말고 정확히 진단", 오류로그 #2394·#2380] 로그인화면의 아이디·비번칸이 "element not interactable"로 안 눌린 사례가
# 4일 새 두 번 났는데(크롬 157·158 모두), 예외가 삼켜지거나 종류만 남아 왜 안 눌렸는지(숨김·크기 0·가려짐·막 그려지는 중) 알 수 없었다. 아래는 칸의 그 순간 상태를 읽어
# 로그에 남기고, 눌릴 수 있게 될 때까지 짧게 기다리는 데 쓴다. 원인은 아직 확정하지 못했다 — 이 기록이 쌓여야 확정할 수 있다.
_FIELD_STATE_JS = r"""
var e = document.querySelector(arguments[0]);
if (!e) return JSON.stringify({exists: false});
try { e.scrollIntoView({block: 'center'}); } catch (x) {}
var r = e.getBoundingClientRect(), s = getComputedStyle(e);
var sized = r.width > 0 && r.height > 0;
var top = sized ? document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
function desc(x) { return x ? (x.tagName + (x.id ? '#' + x.id : '') + (typeof x.className === 'string' && x.className ? '.' + x.className.trim().split(/\s+/).slice(0, 2).join('.') : '')) : null; }
return JSON.stringify({exists: true, sized: sized, hidden: s.visibility === 'hidden' || s.display === 'none', opacity: s.opacity,
  disabled: !!e.disabled, readOnly: !!e.readOnly, rect: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
  viewport: [innerWidth, innerHeight], onTop: !!top && (top === e || e.contains(top)), coveredBy: (top && !(top === e || e.contains(top))) ? desc(top) : null,
  pageHasFocus: document.hasFocus(), readyState: document.readyState});
"""


def _read_field_state(driver, selector):
    """칸의 지금 상태를 dict로. 읽지 못하면 {'error': ...}(진단 전용이라 예외를 밖으로 내지 않는다)."""
    try:
        return json.loads(driver.execute_script(_FIELD_STATE_JS, selector))
    except Exception as e:
        return {'error': f'{type(e).__name__}'}


def _field_state_is_interactable(state):
    return bool(state.get('exists') and state.get('sized') and not state.get('hidden') and not state.get('disabled')
                and not state.get('readOnly') and state.get('onTop'))


def _describe_field_state(state):
    """_read_field_state() 결과를 로그·실패 메시지용 한 줄로(눌릴 수 없는 이유가 앞에 오게)."""
    if state.get('error'):
        return f'칸 상태 읽기 실패({state["error"]})'
    if not state.get('exists'):
        return '칸이 화면에 없음'
    reasons = []
    if not state.get('sized'):
        reasons.append('크기 0')
    if state.get('hidden'):
        reasons.append('숨김')
    if state.get('disabled'):
        reasons.append('비활성')
    if state.get('readOnly'):
        reasons.append('읽기전용')
    if state.get('sized') and not state.get('onTop'):
        reasons.append(f'다른 요소가 가림({state.get("coveredBy") or "화면 밖/판별불가"})')
    return (('눌릴 수 없는 이유=' + ','.join(reasons)) if reasons else '눌릴 수 있는 상태') + \
        f' / 위치·크기={state.get("rect")} 화면={state.get("viewport")} 투명도={state.get("opacity")} 페이지포커스={state.get("pageHasFocus")} 로딩={state.get("readyState")}'


def _wait_until_field_interactable(driver, selector, timeout_seconds=5.0):
    """칸이 눌릴 수 있는 상태(크기 있음·보임·활성·다른 요소가 안 가림)가 될 때까지 기다린다. 시간 안에 안 되어도 예외 없이 마지막 상태를 돌려준다
    (호출부가 예전처럼 그대로 입력을 시도한다 — 이 대기는 막 그려지는 중이던 경우만 구제하고, 아니면 왜 안 눌렸는지 상태를 남기는 것이 목적).
    @return (눌릴 수 있게 됐는가, 마지막으로 읽은 상태 dict)"""
    deadline = time.time() + timeout_seconds
    state = _read_field_state(driver, selector)
    while not _field_state_is_interactable(state) and time.time() < deadline:
        time.sleep(0.2)
        state = _read_field_state(driver, selector)
    return _field_state_is_interactable(state), state


def _type_login_id_with_verification(driver, selector, value, attempts=3):
    """로그인 아이디칸에 입력하고, 칸의 값이 실제로 입력값과 같은지 읽어서 확인한다. 다르면(앞쪽 글자 유실 등)
    다시 입력한다. 요소는 시도마다 새로 찾는다(그 사이 화면이 다시 그려져도 낡은 참조로 실패하지 않게).
    @return bool 값이 맞게 들어간 것을 확인했으면 True"""
    for attempt_no in range(1, attempts + 1):
        try:
            el = driver.find_element(By.CSS_SELECTOR, selector)
            _type_into_field(driver, el, value)
            time.sleep(0.2)
            if (driver.find_element(By.CSS_SELECTOR, selector).get_attribute('value') or '') == value:
                return True
            print(f'[진단] 아이디 입력 {attempt_no}번째 시도 — 입력은 됐지만 칸의 값이 입력값과 다름(앞쪽 글자 유실 등)', flush=True)
        except WebDriverException as e:
            # [2026-11-28] 예전엔 여기서 예외를 조용히 삼켜 3번 다 실패해도 이유가 로그에 없었다(#2394) — 예외 종류와 그 순간 칸 상태를 남긴다
            first_line = (str(e).strip().splitlines() or [''])[0][:160]
            print(f'[진단] 아이디 입력 {attempt_no}번째 시도 실패({type(e).__name__}) {first_line} / {_describe_field_state(_read_field_state(driver, selector))}', flush=True)
            time.sleep(0.5)
            continue
    return False


def _prefill_login_page_credentials(driver, credentials):
    """검색이 로그인화면(독립 페이지, 결제 팝업과는 다른 화면)으로 튕겼을 때 아이디/비번칸을
    미리 채운다 — 담당자는 캡차만 입력하면 된다. [2026-09-18 신규 — 사용자 요청] 로그인 버튼은
    누르지 않는다(_fill_login_popup_if_present()와 다른 점) — 캡차를 아직 안 입력한 상태라 눌러도
    실패하므로, 로그인 자체는 사람이 캡차 입력 후 직접 완료한다. 선택자는 실제 로그인화면 HTML로
    확인한 값(2026-09-18, 사용자 제공) — 결제 팝업의 popup_user_id_g/popup_mbr_pw_g와는 다른
    네임스페이스(sbx_user_id_g/sct_mbr_pw_g)를 쓰는 별개의 화면이다.

    [2026-09-28 추가 — 사용자 요청] 아이디/비번을 채운 뒤 캡차 입력칸에 포커스까지 옮겨둔다 —
    담당자가 화면을 클릭할 필요 없이 캡차 문자만 보고 바로 타이핑을 시작할 수 있게 하기 위함이다."""
    iros_id = (credentials or {}).get('iros_id') or ''
    iros_pw = (credentials or {}).get('iros_pw') or ''
    if not iros_id or not iros_pw:
        return
    # [2026-10-04 수정 — 사용자 리포트 "간헐적으로 아이디는 입력 안 되고 비번만 입력된다", 로컬 재현으로
    # 원인 확정] 캡차 알림창을 닫는 순간 크롬이 막 앞으로 오는 중이라 페이지가 아직 포커스를 받지
    # 못한 상태(document.hasFocus()=false)인데, 그 상태에서 곧바로 아이디를 치면 앞쪽 글자가 유실됐다
    # (다른 프로그램을 앞에 둔 채 같은 순서로 8번 재현: "testid1234"가 "234"/"4"/"1234"로 남음 — 8/8).
    # 아이디가 가장 먼저 입력되고 비밀번호는 그 뒤라 비번만 멀쩡해 보인 것이다. 활성화 속도가 알림창을
    # 닫는 시점마다 달라 간헐적이었다. 그래서 ①페이지가 실제로 포커스를 받을 때까지 기다린 뒤 채우고,
    # ②아이디는 일반 입력칸이라 값을 읽어 확인할 수 있으니 다르면 지우고 다시 입력한다. 비밀번호는 보안
    # 입력칸이라 값을 읽어도 믿을 수 없어(읽을 때마다 일부만/빈 값으로 나옴) 확인하지 않고, 포커스를 확보한
    # 뒤에 입력하는 것으로 유실을 막는다.
    if not _wait_until_page_has_focus(driver):
        print('[진행] 페이지가 3초 안에 포커스를 받지 못함 — 그대로 아이디/비번 입력 시도', flush=True)
    id_selector = 'input[id$="sbx_user_id_g___input"]'
    pw_selector = 'input[id$="sct_mbr_pw_g"]'
    try:
        id_input = driver.find_element(By.CSS_SELECTOR, id_selector)
        if id_input.is_displayed() and not id_input.get_attribute('value'):
            # [2026-11-28] 칸이 막 그려지는 중이거나 가려져 있으면 눌릴 때까지 최대 5초 기다린다(#2394·#2380 — _FIELD_STATE_JS 위 주석). 시간 안에 안 돼도 예전처럼 그대로 시도한다.
            id_ready, id_state = _wait_until_field_interactable(driver, id_selector)
            if not id_ready:
                print(f'[진단] 아이디칸이 5초 안에 눌릴 수 있는 상태가 되지 않음 — {_describe_field_state(id_state)}', flush=True)
            if _type_login_id_with_verification(driver, id_selector, iros_id):
                print('[진행] 아이디 입력 확인됨', flush=True)
            else:
                print('[진행] 아이디 입력을 3번 시도했지만 값이 맞게 들어갔는지 확인하지 못함 — 직접 확인 필요', flush=True)
    except NoSuchElementException:
        pass
    try:
        pw_input = driver.find_element(By.CSS_SELECTOR, pw_selector)
        if pw_input.is_displayed() and not pw_input.get_attribute('value'):
            pw_ready, pw_state = _wait_until_field_interactable(driver, pw_selector)
            if not pw_ready:
                print(f'[진단] 비밀번호칸이 5초 안에 눌릴 수 있는 상태가 되지 않음 — {_describe_field_state(pw_state)}', flush=True)
            try:
                _type_into_field(driver, pw_input, iros_pw)
            except (ElementNotInteractableException, ElementClickInterceptedException) as e:
                # [2026-11-28] 셀레니움 예외 글자("element not interactable")만으로는 왜인지 알 수 없어(#2394), 그 순간 칸 상태를 붙여 실패 사유에 남긴다.
                # 창 닫힘·세션 끊김(NoSuchWindow 등)은 호출부가 따로 구분하므로 이 둘만 바꾼다. 흐름은 예전과 같이 실패로 끝난다.
                raise RuntimeError(f'로그인화면 비밀번호칸 입력 실패({type(e).__name__}) — {_describe_field_state(_read_field_state(driver, pw_selector))}') from e
    except NoSuchElementException:
        pass
    try:
        captcha_input = driver.find_element(By.CSS_SELECTOR, 'input[id$="_answer___input"]')
        if captcha_input.is_displayed():
            # [2026-10-04 변경 — 사용자 리포트 "포커스가 가 있는데 바로 타이핑이 안 된다"] 예전엔 Selenium
            # 클릭(브라우저 안에서 만든 합성 클릭)만 썼는데, 이건 DOM 포커스(커서 깜빡임)만 줄 뿐
            # OS 키보드 포커스·키보드보안 프로그램에는 진짜 사람 클릭으로 보이지 않는다. 진짜 마우스
            # 클릭(OS 입력)으로 바꾸고, 어떤 이유로든 실패하면 예전 방식으로 대체한다.
            if not _focus_with_real_mouse_click(driver, captcha_input):
                _click_with_fallback(driver, captcha_input)
    except NoSuchElementException:
        pass


def _find_chrome_main_window(driver):
    """셀레니움이 띄운 크롬의 "메인 브라우저 창" 핸들을 찾는다. 크롬 권한 팝업·툴팁 등도 같은
    프로세스 소속의 별도 최상위 창(Chrome_WidgetWin_1)으로 잡히기 때문에, 맨 처음 발견한 창을 쓰면
    팝업을 집을 수 있다(2026-10-04 실제로 그렇게 오작동한 것을 재현으로 확인) — 화면 면적이 가장 큰
    창을 메인으로 본다(팝업은 항상 메인 창보다 훨씬 작다). 못 찾으면 None."""
    import psutil
    import win32gui
    import win32process

    driver_pid = driver.service.process.pid
    target_pids = {driver_pid}
    try:
        for child in psutil.Process(driver_pid).children(recursive=True):
            target_pids.add(child.pid)
    except Exception:
        pass

    candidates = []

    def _enum_handler(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid in target_pids:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            candidates.append(((right - left) * (bottom - top), hwnd))
        # [2026-09-29 수정 — 실측으로 원인 확인] 찾자마자 False를 반환해 순회를 일찍 멈추면
        # pywin32 EnumWindows가 (18, 'EnumWindows', '더 이상 파일이 없습니다.') 예외를 던졌다 —
        # 그래서 항상 끝까지 순회하고(True 반환), 선택은 순회가 끝난 뒤에 한다.
        return True

    win32gui.EnumWindows(_enum_handler, None)
    return max(candidates)[1] if candidates else None


def _list_notice_windows(title):
    """[2026-10-12 신규 — 사용자 신고 "캡차 알림창이 아직도 항상 위로 안 뜸"] 같은 제목의 윈도우 메시지 상자(#32770)를 전부 모은다.
    각 항목은 (창 번호, 그 창을 만든 프로세스 번호, 보임, 맨위 고정 여부). 알림창 고정이 어느 창에 적용됐는지 로그에 남기려는 진단용이다.
    숨김 모드 실행에서만 "맨위=False"로 찍히는 원인을 가리기 위해 필요했다(제목만으로 찾으면 다른 프로세스·이전 실행의 같은 제목 창을 집었을 가능성을
    로그만으로는 구분할 수 없었다)."""
    import win32con
    import win32gui
    import win32process

    found = []

    def _collect(hwnd, _):
        try:
            if win32gui.GetClassName(hwnd) == '#32770' and win32gui.GetWindowText(hwnd) == title:
                owner_pid = win32process.GetWindowThreadProcessId(hwnd)[1]
                is_topmost = bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)
                found.append((hwnd, owner_pid, bool(win32gui.IsWindowVisible(hwnd)), is_topmost))
        except Exception:
            pass
        return True

    win32gui.EnumWindows(_collect, None)
    return found


def _show_always_on_top_notice(text, title, timeout_seconds=None):
    """[2026-10-07 신규 — 사용자 요청 "캡차 입력 필요 확인창이 숨겨져서 표시되지 않게 항상 위로 보이게"] 사람이 직접 처리해야 하는
    상황(캡차·부동산 선택·결제 버튼)을 알리는 알림창을 어떤 창에도 가려지지 않게 맨 앞에 띄운다. 확인을 누를 때까지 돌아오지 않는다.

    [왜 pyautogui.alert()로는 부족한가] pyautogui.alert()는 윈도우 기본 메시지 상자에 맨 위 표시(MB_TOPMOST)·앞으로 가져오기
    (MB_SETFOREGROUND) 옵션을 이미 주는데도 실사용 PC에서는 크롬 같은 다른 창 뒤에 깔리거나 숨어 보이지 않았다.
    이 자동화는 도우미가 "화면에 안 보이게"(SW_HIDE) 띄운 자식 프로세스에서 돌고, 윈도우는 백그라운드 프로세스가 창을 앞으로
    가져오는 것(포그라운드 잠금)을 막기 때문으로 보이지만 정확한 원인은 확정하지 못했다(추정). 옵션을 믿지 않고 창이 뜬 뒤에 직접
    ① 숨겨져 있으면 보이게 하고 ② 모든 창 위에 고정하고 ③ 포그라운드로 가져오고 ④ 작업표시줄을 깜빡이게 한다.

    메시지 상자는 확인을 누를 때까지 이 스레드를 붙잡아 두므로, 창을 붙드는 일은 별도 스레드가 한다. 포그라운드로 가져오는 것은
    처음 한 번만 한다 — 반복하면 담당자가 캡차를 입력하려고 크롬을 누르는 순간마다 포커스를 도로 빼앗는다. 맨 위 고정만 포커스를
    가져가지 않는 방식으로 주기적으로 다시 건다(다른 창이 맨 위를 가로챘을 때를 대비).
    윈도우 API를 못 쓰는 환경이면 예전 방식(pyautogui.alert)으로 그대로 띄운다 — 이 함수는 편의 기능이지 안전장치가 아니다.

    [2026-10-12 변경 — 사용자 신고 "아직도 항상 위로 안 뜸", 로컬도우미 로그로 확인] 로그에 "알림창을 맨 앞에 고정함 — 맨위=False, 포그라운드=False"가
    찍힌 실행이 있었다(숨김 모드 headless=True 실행 10-10 18:28·10-12 14:34·17:28 — 화면이 보이는 실행은 True). 고정 코드는 돌았는데 효과가 없었던 것이다.
    원인은 확정하지 못했고(추정: ① 제목만으로 찾아 다른 프로세스·이전 실행의 같은 제목 창을 집었거나 ② 숨김 모드 자식 프로세스의 맨 위 고정 요청을
    윈도우가 무시), 그래서 두 가지를 바꿨다.
      · [진단] 같은 제목 창을 전부 찾아 소유 프로세스 번호와 함께 로그에 남기고, 고정 요청의 오류코드·결과를 처음 몇 번 남긴다 — 다음 실패 때 원인이 확정된다.
      · [동작] ⓐ 이 프로세스가 만든 창만 고정 대상으로 삼는다(다른 프로세스 창 오인 방지). ⓑ 맨 위로 고정한 보이지 않는 창을 메시지 상자의 소유 창(owner)으로
        준다 — 소유된 창은 소유 창 위에 놓이므로 소유 창이 맨 위면 상자도 맨 위 층에 들어가고, 포그라운드 규칙에 덜 기대게 된다(naver.py 최상단알림창이 쓰는
        "맨 위 부모" 방식과 같은 발상). ⓒ MB_SYSTEMMODAL을 함께 준다.
    ⚠️ 이 변경이 숨김 모드에서 실제로 통하는지는 로컬 재현 시험으로 확인했다(시험 방법은 결과 보고 참고) — 사용자 PC에서 한 번 더 확인 필요.

    [2026-10-14 추가 — 사용자 요청 "캡차 대기시간 10분"] timeout_seconds를 주면 그 시간이 지나 저절로 닫힌다 — 반환값 True는
    사람이 확인을 누름, False는 시간이 지나 닫힘. 안 주면 예전처럼 확인을 누를 때까지 기다린다(다른 알림창은 그대로).
    시간 제한은 MessageBoxTimeoutW로 건다 — 공식 문서에 없는 윈도우 함수지만 XP 이후 user32에 계속 들어 있다(2026-10-14 개발 PC
    Windows 11에서 존재·동작 확인, 시간초과 판정 방식은 아래 호출부 주석 참고). 검토했다가 버린 방법: 맨위 고정 스레드가 시간이 되면 WM_CLOSE를 보내는 방식 — 사람이 누른 것과
    시간이 지나 닫힌 것을 반환값으로 구분할 수 없어 별도 표시가 필요하고 스레드 감시 한도(600초)와도 얽힌다."""
    import ctypes
    import threading

    try:
        import win32api
        import win32con
        import win32gui
        import win32process
    except Exception:
        import pyautogui
        if timeout_seconds:
            # pymsgbox(pyautogui.alert의 실체)는 시간이 지나 닫히면 'Timeout' 문자열을 돌려준다
            return pyautogui.alert(text, title, timeout=int(timeout_seconds * 1000)) != 'Timeout'
        pyautogui.alert(text, title)
        return True

    own_pid = os.getpid()
    stop_pinning = threading.Event()

    def _pin_notice_window():
        pinned_once = False
        attempt = 0
        reported_windows = False
        deadline = time.time() + 600   # 알림창이 안 닫혀도 감시가 영원히 도는 일이 없게 한다(캡차 대기 한도와 비슷하게)
        while not stop_pinning.is_set() and time.time() < deadline:
            try:
                windows = _list_notice_windows(title)
                own_windows = [w for w in windows if w[1] == own_pid]
                if windows and not reported_windows:
                    # 제목이 같은 창이 몇 개이고 누가 만든 것인지 — 고정이 엉뚱한 창에 걸리는지 가리는 근거
                    print(f'[진단] 알림창 후보 {len(windows)}개 — (창,소유PID,보임,맨위)={windows}, 내 PID={own_pid}, 내 창 {len(own_windows)}개', flush=True)
                    reported_windows = True
                hwnd = own_windows[0][0] if own_windows else 0
                if hwnd:
                    if not pinned_once:
                        # 숨겨졌거나 최소화돼 있으면 먼저 보이게 한다
                        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE if win32gui.IsIconic(hwnd) else win32con.SW_SHOW)
                    is_topmost = bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)
                    if not pinned_once or not is_topmost or not win32gui.IsWindowVisible(hwnd):
                        attempt += 1
                        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
                        if attempt <= 3:   # 로그가 쌓이지 않게 처음 몇 번만
                            after_topmost = bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)
                            print(f'[진단] 맨위 고정 요청 {attempt}번째 — 요청 전 맨위={is_topmost}, 요청 후 맨위={after_topmost}, '
                                  f'마지막오류코드={win32api.GetLastError()}', flush=True)
                    if not pinned_once:
                        foreground_window = win32gui.GetForegroundWindow()
                        foreground_thread = win32process.GetWindowThreadProcessId(foreground_window)[0] if foreground_window else 0
                        current_thread = win32api.GetCurrentThreadId()
                        attached = False
                        try:
                            if foreground_thread and foreground_thread != current_thread:
                                win32process.AttachThreadInput(current_thread, foreground_thread, True)
                                attached = True
                            try:
                                win32gui.SetForegroundWindow(hwnd)
                            except Exception:
                                pass   # 윈도우가 거부해도 아래에서 실제 결과를 확인해 로그에 남긴다
                        finally:
                            if attached:
                                win32process.AttachThreadInput(current_thread, foreground_thread, False)
                        try:
                            win32gui.FlashWindowEx(hwnd, win32con.FLASHW_ALL | win32con.FLASHW_TIMERNOFG, 5, 0)
                        except Exception:
                            pass
                        pinned_once = True
                        print(f'[진행] 알림창을 맨 앞에 고정함({title}) — 보임={bool(win32gui.IsWindowVisible(hwnd))}, '
                              f'맨위={bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)}, '
                              f'포그라운드={win32gui.GetForegroundWindow() == hwnd}', flush=True)
            except Exception as e:
                print(f'[진행] 알림창 고정 중 오류(무시하고 계속): {e}', flush=True)
            stop_pinning.wait(0.3)

    # 맨 위로 고정한 보이지 않는 소유 창 — 메시지 상자가 이 창 위에 놓이게 해 맨 위 층에 들어가게 한다. 만들지 못해도(0) 예전처럼 소유 창 없이 띄운다.
    owner_hwnd = 0
    try:
        owner_hwnd = win32gui.CreateWindowEx(win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW, 'Static', '', win32con.WS_POPUP,
                                             0, 0, 0, 0, 0, 0, 0, None)
        win32gui.SetWindowPos(owner_hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
    except Exception as e:
        print(f'[진단] 알림창 소유 창을 만들지 못함 — 소유 창 없이 띄움: {e}', flush=True)
        owner_hwnd = 0

    pin_thread = threading.Thread(target=_pin_notice_window, daemon=True)
    pin_thread.start()
    try:
        MB_OK, MB_ICONWARNING, MB_SYSTEMMODAL, MB_SETFOREGROUND, MB_TOPMOST = 0x0, 0x30, 0x1000, 0x10000, 0x40000
        notice_flags = MB_OK | MB_ICONWARNING | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
        if timeout_seconds:
            # [실측 2026-10-14, 개발 PC Windows 11] 확인 버튼 하나뿐인 상자는 시간이 지나 닫혀도 MB_TIMEDOUT(32000)이 아니라
            # 확인을 누른 것과 같은 IDOK(1)를 돌려줬다 — 반환값만으로는 구분이 안 돼서, 제한 시간을 거의 다 채우고
            # 닫혔는지(걸린 시간)로 함께 판단한다. 마지막 1초 안에 사람이 누른 경우만 시간초과로 오인될 수 있다(무시 가능).
            MB_TIMEDOUT = 32000
            started_at = time.time()
            ret = ctypes.windll.user32.MessageBoxTimeoutW(owner_hwnd or 0, text, title, notice_flags, 0, int(timeout_seconds * 1000))
            timed_out = ret == MB_TIMEDOUT or (time.time() - started_at) >= timeout_seconds - 1
            return not timed_out
        ctypes.windll.user32.MessageBoxW(owner_hwnd or 0, text, title, notice_flags)
        return True
    finally:
        stop_pinning.set()
        if owner_hwnd:
            try:
                win32gui.DestroyWindow(owner_hwnd)
            except Exception:
                pass


# ────────────────────────────────────────────────────────────────────────
# [2026-10-20 신규 — 사용자 요청 "등기소 창 이어 쓰기"] 낱건 발급이 끝난 등기소 크롬을 닫지 않고 숨겨 두었다가 다음 발급에 다시
# 꺼내 쓴다(로그인·캡차를 건너뛰기 위함 — 일괄발급 기록 3건에서 같은 창이면 두 번째 매물부터 캡차 없이 이어지는 것을 확인).
# 보관(대기·만료·다음 요청 받기)은 local_helper/main.py::_keep_iros_browser_until_next_issue()가 하고, 여기는 창을 숨기고 꺼내는 일만 한다.
# 최소화·화면 밖 이동은 작업표시줄에 버튼이 남아(사용자 지적 "보이지도 않는데 표시돼 있으면 불편") 창 자체를 숨긴다(SW_HIDE) — 숨긴
# 창은 작업표시줄·Alt+Tab에 나오지 않는다. 메인 창만 숨기면 등기소가 따로 띄운 공지 팝업 창이 작업표시줄에 남는 것을 실측으로 확인해서
# (2026-10-20, "시스템 점검 및 변경 관련 서비스 중단안내" 창), 그 크롬에 속한 보이는 창을 전부 숨긴다.
# ────────────────────────────────────────────────────────────────────────

def _visible_top_windows_of_iros_browser(driver):
    """셀레니움이 띄운 크롬(chromedriver와 그 자식 프로세스들)에 속한, 지금 보이는 최상위 창 목록 [(넓이, hwnd, 제목), ...]."""
    import psutil
    import win32gui
    import win32process
    driver_pid = driver.service.process.pid
    target_pids = {driver_pid}
    try:
        for child in psutil.Process(driver_pid).children(recursive=True):
            target_pids.add(child.pid)
    except Exception:
        pass
    found = []

    def _enum_handler(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] in target_pids:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            found.append(((right - left) * (bottom - top), hwnd, win32gui.GetWindowText(hwnd)))
        return True  # 끝까지 순회 — _find_chrome_main_window()의 EnumWindows 예외 주석과 같은 이유

    win32gui.EnumWindows(_enum_handler, None)
    return found


def _hide_all_windows_of_iros_browser(driver):
    """그 크롬의 보이는 창을 전부 숨긴다. 처음 숨길 때 메인 창(제목 있는 가장 큰 창)과 그 탭을 기억해 두어 _show_iros_browser_main_window()가
    다시 꺼낼 수 있게 한다(숨긴 창은 _find_chrome_main_window()의 "보이는 창" 검색에 안 잡히기 때문).
    보관 중 등기소가 새 창을 띄워도 보관 루프가 이 함수를 반복 호출해 다시 숨긴다. @return 이번에 숨긴 창 수"""
    import win32gui
    import win32con
    windows = _visible_top_windows_of_iros_browser(driver)
    if not getattr(driver, '_obang_iros_main_hwnd', None):
        titled = [w for w in windows if w[2]]
        if titled:
            driver._obang_iros_main_hwnd = max(titled)[1]
            try:
                driver._obang_iros_main_handle = driver.current_window_handle
            except Exception:
                driver._obang_iros_main_handle = None
    for _, hwnd, _ in windows:
        win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
    return len(windows)


def _show_iros_browser_main_window(driver):
    """숨겨 둔 크롬의 메인 창만 다시 보이게 하고(공지 팝업 창들은 숨긴 채로 둔다) 처음 발급 때와 같은 위치·크기로 놓는다 — 결제 단계의
    보안프로그램 확인은 실제로 보이는 창이 있어야 통과하므로(이 파일 상단 headless 주석 참고) 발급을 이어 가기 전에 반드시 부른다.
    @return bool 메인 창을 다시 보이게 했으면 True"""
    import win32gui
    import win32con
    hwnd = getattr(driver, '_obang_iros_main_hwnd', None)
    if not hwnd or not win32gui.IsWindow(hwnd):
        return False
    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    main_handle = getattr(driver, '_obang_iros_main_handle', None)
    if main_handle:
        try:
            driver.switch_to.window(main_handle)  # 숨겨 둔 사이 등기소가 새 창을 띄웠어도 원래 탭으로 돌아온다
        except Exception:
            pass
    try:
        driver.set_window_size(1280, 1000)
        driver.set_window_position(80, 40)
    except Exception:
        pass
    _bring_chrome_window_to_foreground(driver)
    return True


def _bring_chrome_window_to_foreground(driver):
    """[2026-09-29 추가 — 사용자 리포트 "캡차 확인을 눌러도 바로 타이핑이 안 되고, 화면을 직접
    클릭해야만 입력된다"] pyautogui.alert()는 셀레니움 크롬 창과 무관한 OS 레벨 별도 창이라, 사람이
    "확인"을 눌러 닫아도 윈도우가 키보드 포커스를 크롬 창으로 돌려준다는 보장이 없다.
    _prefill_login_page_credentials()가 캡차칸을 클릭해 주는 것은 브라우저 내부(DOM) 포커스일
    뿐이라(커서가 보이는 이유), 정작 키보드 입력이 어디로 가는지를 정하는 크롬 창 자체의 OS 레벨
    포커스는 그대로 방치돼 있었다(실사용 재현으로 확인) — 그래서 포커스가 간 것처럼 보여도 실제
    타이핑은 안 먹혔다. 셀레니움이 띄운 크롬 프로세스(chromedriver의 자식 프로세스)를 정확히 찾아
    그 창만 강제로 앞에 가져온다 — 화면에 다른 크롬 창이 떠 있어도 혼동하지 않도록.
    pywin32/psutil은 이미 개발환경에 설치돼 있어 새 의존성이 아니다. 실패해도(창을 못 찾음 등)
    캡차 자체는 계속 진행 가능하므로 무시하고 넘어간다 — 이 단계는 편의 기능이지 안전장치가 아니다.

    [2026-10-04 수정 — 사용자 리포트로 재발 확인, 로컬 재현으로 원인 확정] 위 처리를 넣었는데도
    증상이 그대로였다. 크롬이 띄우는 권한 팝업("이 기기의 다른 앱 및 서비스에 액세스")이 브라우저와
    별개의 최상위 창이라, 예전 코드가 "맨 처음 발견한 창"을 집다가 이 팝업을 앞으로 가져오고 있었다
    — 그러면 DOM상으로는 캡차칸에 포커스가 있는데(document.activeElement/hasFocus 모두 정상) OS
    키보드 입력은 팝업으로 가서 페이지에 글자가 안 들어갔다(같은 조건으로 재현: 입력 결과 빈 값).
    로그에 "앞으로 가져옴"이 찍혔어도 엉뚱한 창이었던 것이다. 그래서 (1) 메인 브라우저 창만 정확히
    고르고(_find_chrome_main_window), (2) 윈도우의 포그라운드 잠금 때문에 호출이 조용히 무시되는
    경우를 AttachThreadInput으로 우회하며, (3) 실제로 포그라운드가 됐는지 확인해서 로그에 남긴다.
    @return bool 메인 창이 실제로 포그라운드가 됐으면 True"""
    try:
        import win32api
        import win32con
        import win32gui
        import win32process

        hwnd = _find_chrome_main_window(driver)
        if not hwnd:
            print('[진행] 크롬 메인 창을 찾지 못함(무시하고 계속)', flush=True)
            return False
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        if win32gui.GetForegroundWindow() != hwnd:
            current_thread = win32api.GetCurrentThreadId()
            foreground_window = win32gui.GetForegroundWindow()
            foreground_thread = win32process.GetWindowThreadProcessId(foreground_window)[0] if foreground_window else 0
            attached = False
            try:
                if foreground_thread and foreground_thread != current_thread:
                    win32process.AttachThreadInput(current_thread, foreground_thread, True)
                    attached = True
                try:
                    win32gui.BringWindowToTop(hwnd)
                except Exception:
                    pass
                try:
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    pass  # 윈도우가 거부해도 아래에서 실제 결과를 확인한다
            finally:
                if attached:
                    win32process.AttachThreadInput(current_thread, foreground_thread, False)
        is_foreground = win32gui.GetForegroundWindow() == hwnd
        print(f'[진행] 크롬 메인 창을 앞으로 가져옴(캡차 입력 준비) — 포그라운드 확인={is_foreground}', flush=True)
        return is_foreground
    except Exception as e:
        print(f'[진행] 크롬 창을 앞으로 가져오지 못함(무시하고 계속): {e}', flush=True)
        return False


def _focus_with_real_mouse_click(driver, el):
    """입력칸을 "진짜 마우스 클릭(OS 입력)"으로 포커스한다. Selenium의 el.click()은 브라우저 안에서
    만든 합성 이벤트라 DOM 포커스(커서 깜빡임)만 줄 뿐이고, OS 키보드 포커스나 키보드보안 프로그램에는
    사람이 누른 클릭으로 보이지 않는다 — 사람이 직접 클릭하면 되는 이유가 이것이다.

    창 안의 위치 → 화면 좌표 변환은 브라우저 주소창/테두리 크기 때문에 계산만으로는 오차가 날 수
    있어, 먼저 계산한 위치로 마우스를 움직여 페이지가 받은 실제 마우스 좌표(mousemove)를 읽고 그
    오차만큼 보정하는 방식으로 맞춘다(DPI 배율·창 위치와 무관하게 동작). 클릭 직전에 그 지점이 정말
    이 입력칸인지(다른 요소가 덮고 있지 않은지)도 확인하고, 클릭 후 실제 포커스를 검증한다.
    @return bool 진짜 클릭으로 포커스가 확인되면 True (False면 호출부가 기존 방식으로 대체한다)"""
    try:
        _bring_chrome_window_to_foreground(driver)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
        driver.execute_script("""
            if (!window.__obangMouseWatch) {
              window.__obangMouseWatch = true;
              window.__obangLastMouse = null;
              window.addEventListener('mousemove', function (e) {
                window.__obangLastMouse = [e.clientX, e.clientY];
              }, true);
            }
            window.__obangLastMouse = null;
        """)
        # [2026-10-04 보강 — 실사용에서 "계산된 위치가 화면 밖"으로 한 번 대체 처리된 사례] 로컬에서는 창
        # 최소화·스크롤 위치 등으로 재현되지 않아 원인을 확정하지 못했다. 그래서 (1) 창 복원·레이아웃
        # 변화 같은 일시적 요인에 대비해 잠깐 기다렸다가 한 번 더 계산하고, (2) 그래도 실패하면 어떤 숫자
        # 때문이었는지 로그에 남기며, (3) 화면 경계는 주 모니터만이 아니라 보조 모니터까지 포함한 가상
        # 화면 기준으로 판단한다(pyautogui.size()는 주 모니터만 알려줘 보조 모니터의 창을 잘못 거부할 수 있다).
        import win32api
        import win32con
        virtual_left = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
        virtual_top = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
        virtual_right = virtual_left + win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
        virtual_bottom = virtual_top + win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)

        def _read_geometry():
            g = driver.execute_script("""
                var r = arguments[0].getBoundingClientRect();
                return {cx: r.left + r.width / 2, cy: r.top + r.height / 2,
                        dpr: window.devicePixelRatio || 1,
                        sx: window.screenX, sy: window.screenY,
                        ow: window.outerWidth, oh: window.outerHeight,
                        iw: window.innerWidth, ih: window.innerHeight};
            """, el)
            g['ox'] = g['sx'] + (g['ow'] - g['iw']) / 2
            g['oy'] = g['sy'] + (g['oh'] - g['ih']) - (g['ow'] - g['iw']) / 2
            g['screen_x'] = (g['ox'] + g['cx']) * g['dpr']
            g['screen_y'] = (g['oy'] + g['cy']) * g['dpr']
            return g

        def _on_screen(g):
            return virtual_left <= g['screen_x'] < virtual_right and virtual_top <= g['screen_y'] < virtual_bottom

        geometry = _read_geometry()
        if not _on_screen(geometry):
            time.sleep(0.6)
            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'center'});", el)
            geometry = _read_geometry()
        if not _on_screen(geometry):
            print(f'[진행] 캡차칸 진짜 클릭 불가 — 계산된 위치가 화면 밖(기존 방식으로 대체) — 진단: {geometry}, 가상화면=({virtual_left},{virtual_top})~({virtual_right},{virtual_bottom})', flush=True)
            return False
        cx, cy, dpr = geometry['cx'], geometry['cy'], geometry['dpr']
        screen_x, screen_y = geometry['screen_x'], geometry['screen_y']

        for _ in range(5):
            if not (virtual_left <= screen_x < virtual_right and virtual_top <= screen_y < virtual_bottom):
                print('[진행] 캡차칸 진짜 클릭 불가 — 위치 보정 중 화면 밖으로 벗어남(기존 방식으로 대체)', flush=True)
                return False
            # 같은 자리로의 이동은 mousemove가 안 생기므로 살짝 비켜 갔다가 들어온다.
            pyautogui.moveTo(int(screen_x) + 3, int(screen_y) + 3)
            pyautogui.moveTo(int(screen_x), int(screen_y), duration=0.1)
            time.sleep(0.15)
            seen = driver.execute_script('return window.__obangLastMouse;')
            if not seen:
                print('[진행] 캡차칸 진짜 클릭 불가 — 페이지가 마우스 이동을 받지 못함(기존 방식으로 대체)', flush=True)
                return False
            dx, dy = cx - seen[0], cy - seen[1]
            if abs(dx) <= 2 and abs(dy) <= 2:
                break
            screen_x += dx * dpr
            screen_y += dy * dpr
            driver.execute_script('window.__obangLastMouse = null;')
        else:
            print('[진행] 캡차칸 진짜 클릭 불가 — 마우스 위치 보정이 수렴하지 않음(기존 방식으로 대체)', flush=True)
            return False

        on_target = driver.execute_script(
            'var t = document.elementFromPoint(arguments[1], arguments[2]); return t === arguments[0] || arguments[0].contains(t);',
            el, cx, cy)
        if not on_target:
            print('[진행] 캡차칸 진짜 클릭 불가 — 그 위치를 다른 요소가 덮고 있음(기존 방식으로 대체)', flush=True)
            return False

        pyautogui.click(int(screen_x), int(screen_y))
        time.sleep(0.2)
        focused = driver.execute_script(
            'return document.activeElement === arguments[0] && document.hasFocus();', el)
        print(f'[진행] 캡차칸을 진짜 마우스 클릭으로 포커스함 — 포커스 확인={bool(focused)}', flush=True)
        return bool(focused)
    except Exception as e:
        print(f'[진행] 캡차칸 진짜 클릭 중 오류(기존 방식으로 대체): {e}', flush=True)
        return False


def _wait_for_human_to_clear_captcha(driver, credentials=None, timeout_seconds=300):
    """캡차가 화면에서 사라질 때까지(=사람이 캡차를 직접 입력하고 로그인을 완료할 때까지) 기다린다.
    [2026-09-18 신규 — 사용자 요청] 알림창은 발견 시 한 번만 띄운다 — 담당자가 그 창을 닫기 전에
    이미 캡차를 입력해뒀을 수도 있으므로, 창을 띄우자마자 폴링을 시작해 그런 경우 곧바로 이어간다.

    [2026-09-28 수정 — 사용자 발견] 아이디/비번 채움 + 캡차칸 포커스(_prefill_login_page_credentials())를
    예전엔 이 함수를 부르기 "전"에 호출부가 먼저 했는데, 그러면 순서가 [포커스] → [알림창]이 되어
    알림창(pyautogui, OS 레벨 창)이 뜨는 순간 방금 준 포커스를 곧바로 뺏어가 버렸다(실사용 재현으로
    확인). 알림창이 사람이 직접 닫아야 하는 블로킹 호출이므로, 그 "다음"에 채움+포커스를 해야
    사람이 알림창을 닫자마자 캡차칸에 커서가 있는 상태를 보게 된다 — credentials를 이 함수가 직접
    받아서 순서를 강제한다(호출부가 순서를 매번 맞게 지키도록 기대하는 대신)."""
    print('[진행] 로그인화면에 캡차(자동입력 방지문자) 발견 — 담당자 입력 대기', flush=True)
    # [2026-10-07 변경] pyautogui.alert → _show_always_on_top_notice() — 기본 알림창은 다른 창에 가려져 보이지 않는 일이 있었다.
    # [2026-10-14 추가 — 사용자 요청 "캡차 대기시간 10분"] 알림창은 확인을 누를 때까지 제한 없이 기다렸고, 아래 5분 대기는
    # 알림창이 닫힌 "뒤"에야 시작돼서 아무도 안 누르면 영원히 멈춰 있었다(10/13 직원 PC 2건이 1시간 넘게 방치됨). 알림창에
    # CAPTCHA_NOTICE_TIMEOUT_SEC 제한을 둔다. 시간이 지나도 곧바로 실패로 보지 않고 캡차가 아직 있는지 한 번 확인한다 —
    # 알림창이 가려져 못 봤어도 담당자가 크롬 화면에서 직접 캡차를 풀고 로그인했을 수 있기 때문이다.
    notice_acknowledged = True   # 알림창을 아예 못 띄운 경우(아래 except)는 예전처럼 5분 대기로 넘어간다
    try:
        notice_acknowledged = _show_always_on_top_notice(
            '인터넷등기소 로그인에 자동입력 방지문자(캡차)가 나타났습니다.\n\n'
            '확인을 누르면 아이디/비밀번호가 자동 입력되고 캡차칸에 커서가 놓입니다 — 캡차만 입력하고 로그인해주세요.\n'
            '로그인이 완료되면 자동으로 이어서 진행됩니다.\n\n'
            f'{CAPTCHA_NOTICE_TIMEOUT_SEC // 60}분 안에 확인을 누르지 않으면 발급을 중단합니다.',
            '[인터넷등기소] 캡차 입력 필요',
            timeout_seconds=CAPTCHA_NOTICE_TIMEOUT_SEC,
        )
    except Exception:
        pass
    if not notice_acknowledged:
        if not _is_captcha_required(driver):
            print('[진행] 캡차 알림창은 아무도 누르지 않았지만 캡차 화면이 이미 사라짐 — 로그인 완료로 보고 이어서 진행', flush=True)
            return True
        print(f'[진행] 캡차 알림창을 {CAPTCHA_NOTICE_TIMEOUT_SEC // 60}분 동안 아무도 확인하지 않음 — 발급 중단', flush=True)
        return False
    _bring_chrome_window_to_foreground(driver)
    _prefill_login_page_credentials(driver, credentials)
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if not _is_captcha_required(driver):
            print('[진행] 캡차 화면이 사라짐 — 로그인 완료로 보고 이어서 진행', flush=True)
            return True
        time.sleep(0.25)  # [2026-10-20 변경 — 속도 개선] 1초 → 0.25초(캡차칸 확인 1회 9ms 실측 — 자주 봐도 부담 없음)
    print('[진행] 캡차 입력 대기시간을 초과함', flush=True)
    return False


def _fill_login_popup_if_present(driver, credentials):
    """content_iros.js::fillLoginPopupIfPresent() 이식. 팝업 id에 열 때마다 바뀌는 숫자가 껴서
    끝부분으로만 찾는다."""
    try:
        id_input = driver.find_element(By.CSS_SELECTOR, 'input[id$="popup_user_id_g___input"]')
    except NoSuchElementException:
        return {'shown': False}
    if not id_input.is_displayed():
        return {'shown': False}

    iros_id = credentials.get('iros_id') or ''
    iros_pw = credentials.get('iros_pw') or ''
    if not iros_id or not iros_pw:
        return {'shown': True, 'ok': False, 'message': '등기소 로그인 정보가 없습니다.'}

    # [2026-09-18 수정 — 사용자 요청 "캡차 떠도 아이디/비번은 자동으로 채워주자"] 캡차가 있든
    # 없든 아이디/비번은 먼저 채운다 — 이 둘은 캡차와 무관하게 항상 채울 수 있는 값이라, 담당자가
    # 캡차만 입력하면 되게 한다.
    _type_into_field(driver, id_input, iros_id)
    try:
        pw_input = driver.find_element(By.CSS_SELECTOR, 'input[id$="popup_mbr_pw_g"]')
    except NoSuchElementException:
        return {'shown': True, 'ok': False, 'message': '비밀번호 입력칸을 찾지 못했습니다.'}
    _type_into_field(driver, pw_input, iros_pw)

    # 캡차가 떠 있으면 로그인 버튼은 누르지 않는다 — 캡차 없이 제출하면 실패한다. 담당자가 캡차만
    # 입력하고 직접 로그인 버튼을 누르면 된다.
    if _is_captcha_required(driver):
        if _wait_for_human_to_clear_captcha(driver):
            return {'shown': True, 'ok': True}
        return {'shown': True, 'ok': False, 'message': '캡차 입력 대기시간을 초과했습니다.'}

    try:
        login_btn = driver.find_element(By.CSS_SELECTOR, 'input[id$="btn_popup_login_g"]')
    except NoSuchElementException:
        return {'shown': True, 'ok': False, 'message': '로그인 버튼을 찾지 못했습니다.'}
    _click_with_fallback(driver, login_btn)
    deadline = time.time() + 2
    while time.time() < deadline:
        _dismiss_alert_if_present(driver)
        try:
            if not id_input.is_displayed():
                break
        except Exception:
            break
        try:
            pay_tab = driver.find_element(By.ID, f'{BASE}_tac_bpay_mthd_tab_tab_pp_tabHTML')
            if pay_tab.is_displayed():
                break
        except NoSuchElementException:
            pass
        time.sleep(0.2)
    return {'shown': True, 'ok': True}


def _route_after_payment_click(driver, credentials, wait_seconds=15, leave_duplicate_popup_open=False):
    """content_iros.js::routeAfterPaymentClick() 이식 — [결제] 클릭 후 나타나는 화면을 판별해
    분기한다. 로그인 팝업 → 결제 준비 화면 순으로 이어질 수 있어 재귀적으로 부른다.
    leave_duplicate_popup_open: [2026-11-20 신규] True면 "중복결제 확인" 팝업을 [이동]으로 처리하지 않고 열어 둔 채 'duplicate-popup-open'을 돌려준다 —
        일괄발급은 여러 건 중 일부만 이미 결제된 경우가 있어 호출부가 직접 처리해야 한다(아래 _split_cart_into_already_paid_and_unpaid 설명). 단건 발급은 기본값(False) 그대로.
    @return 'payment-prep' | 'duplicate-handled' | 'duplicate-popup-open' | None(예상 못한 화면)
    """
    deadline = time.time() + wait_seconds
    screen = None
    while time.time() < deadline:
        if _is_duplicate_payment_popup_visible(driver):
            screen = 'duplicate'
            break
        # [2026-10-24] 결제 클릭 뒤 화면이 바뀌는 중에 요소 참조가 낡아져도 죽지 않게 — _find_visible_or_none 설명 참고(없음·숨겨짐·낡음 = 아직 아님)
        if _find_visible_or_none(driver, By.ID, f'{BASE}_tac_bpay_mthd_tab_tab_pp_tabHTML') is not None:
            screen = 'payment-prep'
            break
        if _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="popup_user_id_g___input"]') is not None:
            screen = 'login'
            break
        time.sleep(0.25)  # [2026-10-20 변경 — 속도 개선] 0.5초 → 0.25초(판별 조건은 그대로)

    if screen == 'login':
        login_result = _fill_login_popup_if_present(driver, credentials)
        if not login_result.get('ok'):
            return None
        return _route_after_payment_click(driver, credentials, wait_seconds=15, leave_duplicate_popup_open=leave_duplicate_popup_open)
    if screen == 'duplicate':
        if leave_duplicate_popup_open:
            return 'duplicate-popup-open'
        if _handle_duplicate_payment_screen(driver):
            return 'duplicate-handled'
        return None
    if screen == 'payment-prep':
        return 'payment-prep'
    return None


def _prepare_payment_screen(driver, credentials):
    """content_iros.js::preparePaymentScreen()의 준비 단계(①~③)만 이식 — 결제수단 탭 선택,
    이용동의 체크, 선불전자지급수단 번호·비밀번호 입력까지. 실제 [결제] 클릭은 호출부(auto_confirm
    여부)가 판단하므로 여기서 하지 않는다.
    @return {'ready': bool, 'message': str}
    """
    try:
        tab = driver.find_element(By.ID, f'{BASE}_tac_bpay_mthd_tab_tab_pp_tabHTML')
        if tab.is_displayed():
            _click_with_fallback(driver, tab)
            # [2026-10-24] 고정 0.2초 대신 "이용동의 항목이 나타날 때까지"(최대 3초) — 바로 아래에서 찾는 그 항목
            _wait_until_ready(driver, lambda: bool(driver.find_elements(By.CSS_SELECTOR, f'#{BASE}_chk_whl_agree input[type="checkbox"]')), 3.0,
                              label='결제수단 탭의 이용동의 항목')
    except NoSuchElementException:
        return {'ready': False, 'message': '결제수단(선불전자지급수단) 탭을 찾지 못했습니다.'}

    try:
        agree_label = driver.find_element(By.CSS_SELECTOR, f'#{BASE}_chk_whl_agree li label')
        agree_input = driver.find_element(By.CSS_SELECTOR, f'#{BASE}_chk_whl_agree input[type="checkbox"]')
        if not agree_input.is_selected():
            _click_with_fallback(driver, agree_label)
            _wait_until_ready(driver, agree_input.is_selected, 2.0, label='이용동의 체크')  # [2026-10-24] 고정 0.6초 → 체크 상태 신호
    except NoSuchElementException:
        return {'ready': False, 'message': '이용동의 항목을 찾지 못했습니다.'}

    emoney_no = str(credentials.get('iros_emoney_no') or '').replace(' ', '')
    emoney_pw = str(credentials.get('iros_emoney_pw') or '')
    if not emoney_no or not emoney_pw:
        return {'ready': False, 'message': '선불전자지급수단 정보가 없습니다.'}
    if len(emoney_no) < 12:
        return {'ready': False, 'message': f'선불전자지급수단 번호가 12자리가 아닙니다({len(emoney_no)}자).'}

    try:
        no1_el = driver.find_element(By.ID, f'{BASE}_sbx_emoney_code1___input')
        no2_el = driver.find_element(By.ID, f'{BASE}_sbx_emoney_code2___input')
        pw_el = driver.find_element(By.ID, f'{BASE}_sct_emoney_pwd')
    except NoSuchElementException:
        return {'ready': False, 'message': '선불전자지급수단 입력칸을 찾지 못했습니다.'}

    # [2026-09-08 변경] 자바스크립트 값 주입 대신 진짜 타이핑으로 — 위 _type_into_field() 주석 참고.
    _type_into_field(driver, no1_el, emoney_no[:8])
    _type_into_field(driver, no2_el, emoney_no[-4:])
    _type_into_field(driver, pw_el, emoney_pw)
    time.sleep(0.4)
    return {'ready': True, 'message': ''}


def _finish_after_payment_confirm(driver):
    """content_iros.js::finishAfterPaymentConfirm() 이식 — 결제요청 확인 팝업 [확인] → 결제결과
    확인(있으면) 까지."""
    confirm_wait_started_at = time.time()  # [2026-10-20 측정용]
    deadline = time.time() + 15
    confirm_btn = None
    result_popup_came_first = False
    while time.time() < deadline:
        _dismiss_alert_if_present(driver)  # 다른 폴링 루프와 같은 이유 — 대기 중 alert가 떠도 다음 바퀴에서 걷힌다
        el = _find_visible_or_none(driver, By.CSS_SELECTOR, 'a[id$="_wframe_btn_confirm2"]')  # [2026-10-24] 낡은 참조도 "아직 아님" — 설명은 _find_visible_or_none
        if el is not None:
            confirm_btn = el
            break
        # [2026-12-03 실제 확인] "결제요청 확인" 팝업 없이 곧바로 "결제결과확인(승인 완료)" 창이 뜨는 경우가 있었다(영구보존문서 수령 결제) — 그때 이 함수는 확인 팝업을 못 찾았다고 실패를 돌려줬다.
        # 결과 창의 [확인](_btn_cfrm)이 먼저 보이면 확인 팝업 단계는 이미 지나간 것이므로 건너뛰고 아래 결과 창 처리로 넘어간다.
        if _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="_btn_cfrm"]') is not None:
            result_popup_came_first = True
            break
        time.sleep(0.25)  # [2026-10-20 변경 — 속도 개선] 0.5초 → 0.25초(찾는 조건은 그대로)
    if not confirm_btn and not result_popup_came_first:
        return {'ok': False, 'message': f'결제요청 확인 팝업의 [확인] 버튼을 찾지 못했습니다. | {_diag_snapshot(driver)}'}
    confirm_seen_seconds = time.time() - confirm_wait_started_at
    click_started_at = time.time()
    if confirm_btn:
        _click_with_fallback(driver, confirm_btn)
    # [2026-10-20 측정용 기록] 확인 간격(예전 0.5초 → 0.25초)의 효과와 클릭 자체(등기소 결제 처리)에 걸린 시간을 남긴다
    print(f'[측정] 결제요청 확인 팝업 {confirm_seen_seconds:.2f}초 만에 감지(확인 간격 0.25초, 예전 0.5초) · '
          f'[확인] 클릭 {time.time() - click_started_at:.2f}초(등기소 처리)', flush=True)

    # [2026-10-18 진단 추가] 결제 뒤 "열람 목록을 찾지 못함" 실패(오류로그 #2216·#2221)의 원인 후보 중 하나가 "결제결과 확인 창이 1.5초보다
    # 늦게 떠서 못 눌렀다"는 것이라, 이 시점에 그 버튼이 어땠는지 진행로그에 남긴다(동작은 그대로).
    # [2026-10-20 원인 확정·수정 — 사용자 요청] 위 후보가 실제 원인이었다: 2026-10-20 17:10 실패(170177) 진단 기록에 "1.5초 뒤 결과 버튼: 없음"
    # 다음, 60초 내내 "결제결과확인(요청하신 결제에 대한 승인이 완료되었습니다)" 창이 열린 채 열람 목록이 끝내 안 나타났다 — 이 창은 [확인]을
    # 눌러야 목록이 나오는데, 1.5초 시점에 한 번만 보고 지나가서 늦게 뜬 창을 아무도 누르지 않았다(같은 날 정상 건은 1.7초에 떴다).
    # 그래서 "결과 버튼이 보이면 누르고 끝 / 열람 목록이 먼저 보이면(결과 창 없이 바로 목록이 나온 경우) 그냥 끝"을 최대 10초까지 기다린다 —
    # 둘 중 먼저 오는 쪽에서 바로 끝나므로 평소에는 느려지지 않는다. 10초 안에 둘 다 안 오면 예전처럼 그대로 넘어가고, 열람 단계의 목록
    # 대기·진단(_view_and_save)이 이어서 처리한다.
    result_btn_state = '없음'
    result_wait_started_at = time.time()
    while True:
        result_btn = _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="_btn_cfrm"]')  # [2026-10-24] 낡은 참조도 "아직 아님"
        if result_btn is not None:
            _click_with_fallback(driver, result_btn)
            result_btn_state = f'{time.time() - result_wait_started_at:.1f}초에 보여서 누름'
            # [2026-10-24 측정용 — 동작 변화 없음, 총 1초 그대로] 결과 창 [확인] 뒤 열람 목록이 처음 보이는 시점을 잰다(고정 1초를 줄일 수 있는지 판단 자료)
            after_result_click = time.time()
            list_first_seen = None
            while time.time() - after_result_click < 1.0:
                if list_first_seen is None and _visible_target_list_rows(driver):
                    list_first_seen = time.time() - after_result_click
                time.sleep(0.05)
            result_btn_state += f' · 열람 목록이 처음 보인 시점 {"1초 안에 안 보임" if list_first_seen is None else f"{list_first_seen:.2f}초 뒤"}'
            break
        result_btn_state = '없거나 안 보임'
        if _visible_target_list_rows(driver):
            result_btn_state += f' — 그 사이 {time.time() - result_wait_started_at:.1f}초에 열람 목록이 먼저 보여 그대로 진행'
            break
        if time.time() - result_wait_started_at >= RESULT_POPUP_OR_VIEW_LIST_WAIT_SEC:
            result_btn_state += f' — {RESULT_POPUP_OR_VIEW_LIST_WAIT_SEC}초 동안 결과 버튼·열람 목록 둘 다 안 보임'
            break
        time.sleep(0.25)
    print(f'[진단] 결제 확인 뒤 "결제결과 확인" 버튼: {result_btn_state}', flush=True)
    return {'ok': True, 'message': ''}


# [2026-10-20] 결제 확인 뒤 "결제결과 확인 창" 또는 "열람 목록" 중 하나가 나타나길 기다리는 최대 시간 — _finish_after_payment_confirm() 설명 참고.
# 실측: 정상 건 1.7초, 실패 건(170177)은 1.5초 이후 언젠가(정확한 시점은 미확인). 그보다 늦는 경우를 대비해 여유를 크게 잡았다.
RESULT_POPUP_OR_VIEW_LIST_WAIT_SEC = 10

# [2026-10-24] [열람] 클릭 뒤 저장 버튼이 나타나길 기다리는 최대 시간(안전장치). 실측 ~2초 — _view_and_save() 설명 참고.
VIEW_SAVE_BUTTON_WAIT_SEC = 20

# [2026-10-24 신규 — 760841/10594 실패, 사용자 결정 "A: 자동으로 [확인]"] 등기신청이 접수돼 처리 중인 부동산은 [열람]을 누르면 등기소가 이 확인창을 띄운다:
# "등기신청사건이 접수되어, 등기기록상에 변경이 있을 예정입니다. 지금 열람·발급하시는 등기사항증명서의 내용은, 변경 사항이 반영되지 않은 것이므로 불이익이 있으실
# 수 있습니다. 열람·발급을 원하지 않으면 취소 버튼을 선택하시기 바랍니다."([취소][확인]). [확인]을 눌러야 열람이 이어지는데 코드가 이 창을 몰라 저장 버튼만 기다리다
# 실패했다(실제 등기소에서 열람 클릭 뒤 25초 넘게 이 창이 떠 있는 것을 확인). 앞 단계의 같은 사유 안내("등기신청사건 처리여부 확인" 화면)는 이미 자동으로 통과시키고
# 있고 결제도 끝난 문서라, 여기서도 [확인]으로 이어 가되 변경 반영 전 내용임을 진행로그에 경고로 남긴다 — [취소]하면 돈만 쓰고 파일이 없다.
PENDING_FILING_NOTICE_MARKER = '등기신청사건이 접수되어'


def _find_notice_popup_confirm_button(driver, marker):
    """안내문에 marker 글자가 든, 지금 보이는 안내창(id에 message_popup) 안의 [확인] 버튼을, 없으면 None. 창 안에서만 찾는다 — 화면의 다른 "확인" 글자
    버튼을 잘못 누르지 않게. 안내문 글자로 그 창만 가려내므로 다른 안내창은 건드리지 않는다."""
    # 확인하는 사이 화면이 다시 그려져 낡은 참조가 나오면 이번 확인을 "없음"으로 끝내지 않고 새 화면에서 처음부터 다시 본다(_find_visible_or_none과 같은 원칙) —
    # 그냥 건너뛰면 안내창이 떠 있는데도 못 보고 지나가 클릭이 가려진다.
    for _ in range(STALE_REFIND_ATTEMPTS):
        saw_stale = False
        for box in driver.find_elements(By.CSS_SELECTOR, '[id*="message_popup"]'):
            try:
                if not box.is_displayed() or marker not in (box.text or ''):
                    continue
                for button in box.find_elements(By.CSS_SELECTOR, 'a, button, input'):
                    if button.is_displayed() and (button.text or button.get_attribute('value') or '').strip() == '확인':
                        return button
            except StaleElementReferenceException:
                saw_stale = True
                continue
        if not saw_stale:
            return None
    return None


def _find_pending_filing_notice_confirm_button(driver):
    """"등기신청사건 접수" 확인창의 [확인] 버튼(없으면 None) — 위 PENDING_FILING_NOTICE_MARKER 설명 참고."""
    return _find_notice_popup_confirm_button(driver, PENDING_FILING_NOTICE_MARKER)


# [2026-11-01 신규 — 637695 외부광고관리 "발급 후 등록" 실패, 사용자 승낙] 간편검색이 불안정할 때 등기소가 띄우는 안내창:
# "현재 간편검색 서비스가 원활하지 않습니다. 잠시 후 이용하시거나 '소재지번검색' 등 다른 검색방법을 이용하시기 바랍니다. [확인]". [확인]만 있는 알림인데 코드가 닫지
# 않아, 도로명 검색 0건 → 간편검색 → 소재지번검색으로 넘어가는 경로에서 이 창이 소재지번검색 탭 클릭을 가렸다(el.click이 "가려져서 막힘", 다음 시도는 "성공"처럼
# 끝나도 탭이 안 바뀜 → 부동산구분 라디오 0개 → "항목을 찾지 못했습니다 — 화면 항목: []"로 실패). 같은 경로가 간편검색 상태에 따라 성공(21:02 테스트페이지)과
# 실패(13:33·21:15 광고관리)로 갈렸다 — 경로의 코드는 같고 그 시각 등기소 상태만 달랐다. 이 창이 떴다는 것은 간편검색의 "0건"이 실제 0건이 아니라 서비스 오류라는
# 뜻이기도 하다(그래서 다음 검색방법으로 넘어가는 지금 흐름이 맞다).
SIMPLE_SEARCH_UNAVAILABLE_NOTICE_MARKER = '간편검색 서비스가 원활하지 않습니다'


def _dismiss_simple_search_unavailable_popup_if_present(driver):
    """간편검색 장애 안내창이 떠 있으면 [확인]으로 닫고 True, 없으면 False. _click_with_fallback()·_type_into_field()가 클릭 직전에 부르므로(재귀가 되지 않게)
    여기서는 _click_with_fallback()을 쓰지 않고 직접 누른다.
    @return bool 안내창이 있어서 닫았으면 True"""
    try:
        button = _find_notice_popup_confirm_button(driver, SIMPLE_SEARCH_UNAVAILABLE_NOTICE_MARKER)
    except UnexpectedAlertPresentException:
        _dismiss_alert_if_present(driver)
        return False
    if button is None:
        return False
    print('[진행] "간편검색 서비스가 원활하지 않습니다" 안내창 발견 — [확인]으로 닫음 (이 안내가 뜨면 간편검색의 "0건"은 실제 0건이 아니라 서비스 오류)', flush=True)
    try:
        button.click()
    except Exception:
        try:
            driver.execute_script('arguments[0].click();', button)
        except Exception:
            print('[진행] 간편검색 장애 안내창의 [확인]을 누르지 못함 — 그대로 진행', flush=True)
            return False
    _wait_until_ready(driver, lambda: _find_notice_popup_confirm_button(driver, SIMPLE_SEARCH_UNAVAILABLE_NOTICE_MARKER) is None, 2.0,
                      label='간편검색 장애 안내창 닫힘')
    return True


def _visible_target_list_rows(driver):
    """"미열람"/"재열람" 목록에 지금 보이는 내용 있는 줄들(없으면 빈 목록) — 한 번만 확인한다. 아래 _wait_for_target_list_rows()가
    이걸 반복하고, _finish_after_payment_confirm()이 결과 창 대기 중 "목록이 이미 나왔는지" 확인하는 데도 쓴다(2026-10-20 분리)."""
    for tbody_id in (f'{BASE}_grd_nview_nissue_list_body_tbody', f'{BASE}_grd_rview_list_body_tbody'):
        # [2026-10-24] 표를 찾은 뒤 줄을 읽는 사이 화면이 다시 그려져 낡은 참조가 되면 오류가 아니라 "아직 목록 없음"으로 본다 —
        # 호출부(_wait_for_target_list_rows 등)가 다시 확인한다. 목록이 다 그려진 뒤에야 줄이 잡히므로 반쯤 그려진 목록을 쓰는 일도 없다.
        try:
            tbody = driver.find_element(By.ID, tbody_id)
            if not tbody.is_displayed():
                continue
            rows = [tr for tr in tbody.find_elements(By.TAG_NAME, 'tr')
                    if 'display: none' not in (tr.get_attribute('style') or '') and tr.text.strip() != '']
        except (NoSuchElementException, StaleElementReferenceException):
            continue
        if rows:
            return rows
    return []


def _wait_for_target_list_rows(driver, timeout=15):
    """content_iros.js::advanceToPaymentScreen()의 목록 대기 부분 이식 — "미열람"/"재열람" 목록은
    h4 제목이 없어 제목 판별이 아니라 행 유무로만 알아본다."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = _visible_target_list_rows(driver)
        if rows:
            return rows
        time.sleep(0.25)  # [2026-10-20 변경 — 속도 개선] 1초 → 0.25초(확인하는 조건은 그대로, 목록이 뜬 뒤 알아채는 지연만 준다)
    return []


def _close_document_viewer_if_present(driver, timeout=5):
    """[2026-09-28 신규 — 사용자 확인, 일괄발급 실사용 재현으로 원인 확인] 열람([열람] 버튼) 시 뜨는
    미리보기는 새 창/탭이 아니라 **같은 화면 안의 팝업(모달)**이고, 우측 하단에 "닫기" 버튼이 있다
    (사용자 직접 확인, 2026-09-28). 이 창을 안 닫고 다음 매물을 처리하면, 그다음 _view_and_save()가
    부르는 'input[id$="_btn_download"]' 조회가 페이지 전체에서 찾다가 **안 닫힌 이전 문서의 저장
    버튼**을 다시 찾아 눌러버린다 — 실제로 두 번째 매물(10514) 대신 첫 번째 매물(10521)이 두 번
    다운로드되는 사고로 재현·확인됐다(2026-09-28). 단건 자동화는 열람이 한 번뿐이라 이 문제가
    드러난 적이 없었다.
    @return bool 닫았거나 애초에 없었으면 True, 시간 안에 못 닫았으면 False"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        # [2026-10-20 변경 — 속도 개선] 화면 전체 544개 요소를 하나씩 묻던 순회(실측 2.6초 — 단건 발급은 열람 직전 매번 이 순회를
        # 한 바퀴 다 돌고 "없음"으로 끝났다)를 자바스크립트 1회로 바꿨다. 판정(보이는 a/button/input 중 화면 글자·value·title이
        # "닫기")은 그대로다(_find_first_visible_element_by_text 설명 참고).
        try:
            close_btn = _find_first_visible_element_by_text(driver, 'a, button, input', exact_text='닫기')
        except StaleElementReferenceException:
            close_btn = None
        if not close_btn:
            return True  # 이미 닫혀있음(또는 애초에 열린 적 없음)
        _click_with_fallback(driver, close_btn)
        time.sleep(0.5)
    return False


# [2026-10-18 신규 — 사용자 요청 "추정만으로 고치지 말고 정확한 원인을 진단할 수 있게"] 결제 뒤 열람 목록이 정해진 시간(15초) 안에
# 안 보였을 때, 고치지 않고 이만큼 더 지켜보기만 한다 — 목록이 늦게 뜨는 것(대기시간 부족)인지, 다른 창에 가려져 끝내 안 보이는
# 것인지를 가르기 위함. 지켜보는 동안 아무것도 누르지 않으며 결과는 그대로 실패다(재시도하면 추가 결제 없이 이어서 받는다 —
# 오류로그 #2221 재시도에서 확인).
VIEW_LIST_LATE_OBSERVE_SEC = 45


def _describe_payment_result_screen_for_diagnosis(driver):
    # 결제 뒤 열람 목록이 안 보일 때 그 순간의 화면을 설명한다 — _diag_snapshot()의 "본문앞부분"은 상단 메뉴 글자로 채워져
    # 실제로 무엇이 떠 있었는지 알 수 없었다(#2216·#2221 실측). 화면 제목·두 목록의 상태·떠 있는 창·본문 영역의 버튼 이름을 남긴다.
    # 각 항목은 서로 독립적으로 실패해도 나머지는 남도록 개별로 감싼다(_diag_snapshot과 같은 원칙).
    parts = []
    try:
        parts.append(f'화면제목={_visible_section_titles(driver)}')
    except Exception as e:
        parts.append(f'화면제목=(확인불가:{type(e).__name__})')
    for label, tbody_id in (('미열람목록', f'{BASE}_grd_nview_nissue_list_body_tbody'), ('재열람목록', f'{BASE}_grd_rview_list_body_tbody')):
        try:
            tbody = driver.find_element(By.ID, tbody_id)
            trs = tbody.find_elements(By.TAG_NAME, 'tr')
            filled = [tr for tr in trs if 'display: none' not in (tr.get_attribute('style') or '') and tr.text.strip() != '']
            parts.append(f'{label}=있음(보임={tbody.is_displayed()}, 줄 {len(trs)}개 중 내용있는 줄 {len(filled)}개)')
        except NoSuchElementException:
            parts.append(f'{label}=없음')
        except Exception as e:
            parts.append(f'{label}=(확인불가:{type(e).__name__})')
    try:
        popups = driver.execute_script(
            "var out=[];"
            "document.querySelectorAll('[class*=\"w2popup\"],[class*=\"w2window\"],[role=\"dialog\"],[id*=\"popup\"],[id*=\"Popup\"]').forEach(function(e){"
            "  if(out.length>=5) return; var r=e.getBoundingClientRect(); if(r.width<80||r.height<40) return;"
            "  var s=getComputedStyle(e); if(s.display==='none'||s.visibility==='hidden') return;"
            "  var t=(e.innerText||'').replace(/\\s+/g,' ').trim(); if(t) out.push((e.id||String(e.className)).slice(0,40)+': '+t.slice(0,150));"
            "});"
            "return out;")
        parts.append(f'떠있는창={popups}')
    except Exception as e:
        parts.append(f'떠있는창=(확인불가:{type(e).__name__})')
    try:
        buttons = driver.execute_script(
            "var root=document.getElementById(arguments[0])||document.body; var out=[];"
            "root.querySelectorAll('a,button,input[type=button],input[type=submit]').forEach(function(e){"
            "  var r=e.getBoundingClientRect(); if(r.width===0||r.height===0) return;"
            "  var t=(e.innerText||e.value||e.title||'').replace(/\\s+/g,' ').trim();"
            "  if(t && t.length<=20 && out.indexOf(t)<0) out.push(t);"
            "});"
            "return out.slice(0,25);", BASE)
        parts.append(f'본문버튼={buttons}')
    except Exception as e:
        parts.append(f'본문버튼=(확인불가:{type(e).__name__})')
    return ' / '.join(parts)


def _view_and_save(driver, payload, download_dir):
    """content_iros.js::viewAndSaveFromListRows() 이식 — 목록에서 이번 물건 줄을 대조해 찾은 뒤
    [열람] → [저장]까지. 첫 줄을 무조건 열람하지 않는다(열람은 되돌릴 수 없다 — 결제취소 불가).

    [2026-09-28 추가] 시작하자마자 이전 문서의 미리보기 팝업이 남아있으면 먼저 닫는다 — 위
    _close_document_viewer_if_present() 주석 참고. 이 함수를 호출하는 어디서든(지금은 일괄발급
    루프뿐이지만 나중에 다른 곳에서도) 안전하도록 함수 자신이 방어한다."""
    close_check_started_at = time.time()  # [2026-10-20 측정용]
    _close_document_viewer_if_present(driver)
    close_check_seconds = time.time() - close_check_started_at
    list_wait_started_at = time.time()
    rows = _wait_for_target_list_rows(driver)
    # [2026-10-20 측정용 기록] "닫기" 확인은 예전 방식(하나씩 묻기)이면 실화면 실측 약 2초 걸리던 곳, 목록 확인 간격은 예전 1초 → 0.25초
    print(f'[측정] 열람 전 "닫기" 확인 {close_check_seconds:.2f}초(예전 방식 실측 약 2초) · '
          f'열람 목록 {time.time() - list_wait_started_at:.2f}초 만에 감지(확인 간격 0.25초, 예전 1초)', flush=True)
    if not rows:
        # [2026-10-18 진단 추가 — 오류로그 #2216·#2221] 원인을 추정으로 고치지 않고 확정하기 위해, 그 순간의 화면을 남기고 아무것도
        # 누르지 않은 채 VIEW_LIST_LATE_OBSERVE_SEC만큼 더 지켜본다. 목록이 늦게 나타나면 "대기시간 부족", 끝내 안 나타나면 마지막 화면이
        # 무엇에 가로막혔는지 알려준다. 결과는 예전과 같이 실패로 돌려준다(동작 변경 없음).
        screen_at_timeout = _describe_payment_result_screen_for_diagnosis(driver)
        print(f'[진단] 열람 목록이 {int(time.time() - list_wait_started_at)}초 안에 안 보임 — 그 순간 화면: {screen_at_timeout}', flush=True)
        late_rows = _wait_for_target_list_rows(driver, timeout=VIEW_LIST_LATE_OBSERVE_SEC)
        if late_rows:
            late_note = f'목록이 대기 시작 {int(time.time() - list_wait_started_at)}초 뒤에 나타남 — 기다리는 시간이 짧았던 것'
        else:
            late_note = (f'{VIEW_LIST_LATE_OBSERVE_SEC}초 더 지켜봐도 목록이 안 나타남 — 마지막 화면: '
                         f'{_describe_payment_result_screen_for_diagnosis(driver)}')
        print(f'[진단] {late_note}', flush=True)
        return {'ok': False, 'message': (f'열람 목록을 찾지 못했습니다(결제는 완료됨 — 다시 신청하면 추가 결제 없이 이어서 받습니다). '
                                         f'[진단] 대기 종료 시 화면: {screen_at_timeout} / {late_note} | {_diag_snapshot(driver)}')}

    target_row = None
    for tr in rows:
        try:
            td = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="real_indi_cont"]')
        except NoSuchElementException:
            continue
        if _row_matches_target(td.text, payload):
            target_row = tr
            break
    if target_row is None:
        return {'ok': False, 'message': f'열람 목록에서 이번 물건을 찾지 못했습니다 — 엉뚱한 문서를 열람하지 않도록 멈춥니다. | {_diag_snapshot(driver)}'}

    view_btn = None
    try:
        view_btn = target_row.find_element(By.ID, 'btn_issue')
    except NoSuchElementException:
        for e in target_row.find_elements(By.CSS_SELECTOR, 'a, button, input'):
            text = (e.text or e.get_attribute('value') or e.get_attribute('title') or '')
            if '열람' in text:
                view_btn = e
                break
    if not view_btn:
        return {'ok': False, 'message': f'목록에서 [열람] 버튼을 찾지 못했습니다. | {_diag_snapshot(driver)}'}
    click_started_at = time.time()
    _click_with_fallback(driver, view_btn)
    click_seconds = time.time() - click_started_at
    # [2026-10-24 수정 — 760841 실패] 결제·열람까지 끝났는데 [열람] 뒤 고정 1초만 기다리고 저장 버튼을 찾아, 버튼이 1초 안에 안 뜬 날 "저장 버튼을
    # 찾지 못했습니다"로 멈췄다(실측: 저장 버튼은 [열람] 클릭 뒤 약 2초에 뜬다 — 682343에서 고정 1초가 통과한 것은 브라우저가 바빠 확인 명령이 막혀 있던
    # 우연이었다). "저장 버튼이 보일 때까지" 기다린다. 버튼이 보이는 것은 예전 코드가 find_element로 찾던 것(DOM에 있음)보다 엄격한 조건이다.
    # 안 뜨면 최대 VIEW_SAVE_BUTTON_WAIT_SEC 뒤 아래에서 예전과 같은 실패(이때도 결제는 된 상태 — 다시 신청하면 추가 결제 없이 이어서 받는다).
    # [2026-10-24 추가 — 760841/10594] 저장 버튼 대신 "등기신청사건 접수" 확인창이 먼저 뜰 수 있다 — 위 PENDING_FILING_NOTICE_MARKER 설명 참고. 둘 중 먼저 오는 쪽에 반응한다.
    first_signal = {}

    def _save_button_or_pending_filing_notice_ready():
        if _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="_btn_download"]') is not None:
            first_signal['what'] = 'save'
            return True
        notice_confirm_button = _find_pending_filing_notice_confirm_button(driver)
        if notice_confirm_button is not None:
            first_signal['what'] = 'notice'
            first_signal['button'] = notice_confirm_button
            return True
        return False

    _, save_wait_seconds = _wait_until_ready(
        driver, _save_button_or_pending_filing_notice_ready, VIEW_SAVE_BUTTON_WAIT_SEC, label='[열람] 뒤 저장 버튼', report_timeout=False)
    notice_seen = first_signal.get('what') == 'notice'
    if notice_seen:
        print('[진행] [경고] 등기신청사건이 접수된 부동산 — 이 등기부는 접수된 변경이 반영되기 전 내용입니다. 안내창의 [확인]을 눌러 열람을 이어 갑니다.', flush=True)
        _click_with_fallback(driver, first_signal['button'])
        _, after_notice_seconds = _wait_until_ready(
            driver, lambda: _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="_btn_download"]') is not None,
            VIEW_SAVE_BUTTON_WAIT_SEC, label='안내창 [확인] 뒤 저장 버튼', report_timeout=False)
        save_wait_seconds += after_notice_seconds
    print(f'[측정] [열람] 클릭 {click_seconds:.2f}초(등기소 처리) · 저장 버튼이 보이기까지 {save_wait_seconds:.2f}초'
          f'{"(등기신청사건 안내창 확인 포함)" if notice_seen else ""}(예전 고정 1초)', flush=True)

    try:
        save_btn = driver.find_element(By.CSS_SELECTOR, 'input[id$="_btn_download"]')
    except NoSuchElementException:
        # 저장 버튼이 끝내 안 뜨면 그때 화면에 떠 있던 창의 글을 남긴다 — 이번 실패는 상단 메뉴 글자만 남아 원인(안내창)을 알 수 없어 현장 재현까지 필요했다.
        try:
            screen_description = _describe_payment_result_screen_for_diagnosis(driver)
        except Exception:
            screen_description = '(화면 설명 실패)'
        return {'ok': False, 'message': f'저장 버튼을 {save_wait_seconds:.0f}초 기다렸지만 나타나지 않았습니다 — 열람까지는 진행됐습니다(결제취소 불가 상태, 다시 신청하면 추가 결제 없이 이어서 받습니다). [화면] {screen_description} | {_diag_snapshot(driver)}'}
    click_started_at = time.time()
    _click_with_fallback(driver, save_btn)
    save_click_seconds = time.time() - click_started_at

    download_wait_started_at = time.time()
    downloaded = _wait_for_download(download_dir, timeout=60)
    # [2026-10-20 측정용 기록] 다운로드 완료 판정은 예전 "1초 간격·두 번 같은 크기" → "0.25초 간격·0.5초 이상 같은 크기"
    print(f'[측정] [저장] 클릭 {save_click_seconds:.2f}초 · 다운로드 완료 판정까지 {time.time() - download_wait_started_at:.2f}초'
          f'(예전 방식은 파일이 생긴 뒤 약 1~2초 더 걸림)', flush=True)
    if not downloaded:
        return {'ok': False, 'message': f'다운로드가 완료되지 않았습니다(60초 대기) — 열람까지는 진행됐습니다. | {_diag_snapshot(driver)}'}
    # [2026-12-28, 사용자 승낙] 접수 중인 신청사건 안내가 떴는지를 호출부로 올린다 — 예전엔 여기서 끝나 직원 화면에 전해지지 않았다.
    # local_helper/main.py가 'pending_filing'으로 서버에 보고해 pr_object_document.pending_filing에 남는다.
    return {'ok': True, 'file_path': downloaded, 'message': '', 'pending_filing': notice_seen}


def _wait_for_download(download_dir, timeout=60):
    """download_dir에 새 파일이 완전히 받아질 때까지 기다린다. 크롬은 받는 동안 .crdownload
    확장자를 붙이므로 그게 사라지고 크기가 두 번 연속 같을 때 완료로 본다."""
    # [2026-10-20 변경 — 속도 개선] 1초 간격으로 "크기가 두 번 연속 같음"을 보던 것을 0.25초 간격으로 보되, 크기가 0.5초 이상
    # 그대로일 때 완료로 본다 — 간격만 줄이면 "같은 크기"를 판정하는 시간 폭이 1초에서 0.25초로 좁아져 덜 보수적이 되므로, 최소 0.5초는
    # 지켜본다. 파일이 다 받아진 뒤 알아채기까지의 지연은 약 2초에서 0.5~0.75초로 준다(시뮬레이션: 1.0초에 완료된 파일을 예전 3.0초 → 1.5초에 알아챔).
    deadline = time.time() + timeout
    size_unchanged_since = {}  # 파일명 → (크기, 그 크기를 처음 본 시각)
    while time.time() < deadline:
        names = [n for n in os.listdir(download_dir) if not n.endswith('.crdownload') and not n.startswith('.')]
        if names:
            path = os.path.join(download_dir, names[0])
            size = os.path.getsize(path)
            seen = size_unchanged_since.get(names[0])
            if seen is None or seen[0] != size:
                size_unchanged_since[names[0]] = (size, time.time())
            elif size > 0 and time.time() - seen[1] >= 0.5:
                return path
        time.sleep(0.25)
    return None


def _alert_stop_before_view(driver, reason):
    """[2026-09-08 추가 — 사용자 요청] stop_before_view로 멈출 때, 결과값만 조용히 반환하는 대신
    화면에 실제로 보이는 알림창을 띄운다 — 담당자가 지켜보다가 "여기서 멈췄다"를 놓치지 않게 하기
    위함(테스트용 안전장치이므로 close_when_done=False와 함께 쓰는 걸 전제로 한다 — 창을 닫아버리면
    이 알림도 같이 사라진다)."""
    try:
        driver.execute_script("alert(arguments[0]);", f'[테스트] {reason} — 열람(인쇄)은 하지 않고 여기서 멈췄습니다.')
    except Exception:
        pass


def _alert_failure_and_keep_window_open(driver, message):
    """[2026-09-13 추가 — 사용자 요청 "오류가 발생하면 조용히 죽는데, 숨김모드가 아니면 알림창을
    띄워서 왜 멈췄는지 알 수 있게 하고 싶다"] 지금까지는 실패 사유가 진행로그 파일에만 남아서,
    창이 보이는 상태로 지켜보고 있어도 창이 그냥 닫혀버리면 왜 멈췄는지 그 자리에서 알 방법이
    없었다. _alert_stop_before_view()와 같은 방식(alert 대화상자)을 실패 상황에도 적용한다.

    driver.execute_script("alert(...)")는 대화상자가 뜨는 즉시 반환된다(모달이 막는 건 페이지의
    JS 실행이지, 이 커맨드 자체가 아니다) — 그래서 알림을 띄운 직후 창을 닫아버리면 사람이 읽기도
    전에 알림이 창과 함께 사라진다. issue_real_estate_register()의 finally에서 이 함수를 부른
    직후 close_when_done을 강제로 꺼서, "완료 후 창 모두 닫기"가 켜져 있었어도
    이번 실패 건만은 창이 남아 담당자가 알림을 직접 확인·해제할 수 있게 한다."""
    try:
        driver.execute_script("alert(arguments[0]);", f'[오류] {message}\n\n이 창은 자동으로 닫히지 않습니다 — 확인 후 직접 닫아주세요.')
    except Exception:
        pass


# 실패한 등기소 창을 직원이 닫을 때까지 열어 두는 최대 시간(초) — 이 시간이 지나면 정리를 위해 닫는다
FAILED_WINDOW_HOLD_MAX_SEC = 2 * 60 * 60


def hold_failed_window_open_until_user_closes(driver, max_wait_sec=FAILED_WINDOW_HOLD_MAX_SEC):
    """[2026-11-29 신규 — 사용자 요청 "오류가 났을 때 창을 강제로 닫지 말고 내가 확인할 수 있게"] 실패한 등기소 창을 직원이 닫을 때까지 이 프로세스가 붙들고 있는다.

    [왜 필요한가 — 2026-11-29 실험으로 확인] _alert_failure_and_keep_window_open()이 "창을 열어 둔다"고 했지만, 이 프로그램은 실패 결과를 돌려주고 곧바로 끝났다.
    selenium으로 띄운 크롬은 파이썬 프로세스가 끝나면 함께 닫힌다(알림을 띄운 크롬을 quit() 없이 종료하자 5초 뒤 크롬이 하나도 안 남았다) — 그래서 오류 알림과 등기소 안내창이
    "잠깐 떴다가 사라졌다"(매물 272628). 호출부(local_helper/main.py)가 실패를 서버에 보고한 **뒤에** 이 함수를 불러, 창이 닫힐 때까지 기다리게 한다.
    직원이 창을 닫으면(창 목록이 비거나 연결이 끊김) 바로 끝난다. 끝날 때 quit()으로 크롬·드라이버 프로세스를 정리한다.
    """
    print(f'[진행] 실패한 등기소 창을 직원이 닫을 때까지 열어 둠(최대 {max_wait_sec // 60}분)', flush=True)
    deadline = time.time() + max_wait_sec
    timed_out = True
    while time.time() < deadline:
        try:
            if not driver.window_handles:
                timed_out = False
                break
        except Exception:
            timed_out = False   # 창이나 연결이 사라짐 — 직원이 닫은 것
            break
        time.sleep(2)
    print('[진행] ' + ('최대 대기 시간이 지나 실패한 창을 닫음' if timed_out else '직원이 실패한 창을 닫음'), flush=True)
    try:
        driver.quit()
    except Exception:
        pass


# ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# [2026-12-03 신규 — 사용자 요청 "영구보존문서 수령 자동화"] 음영화(사전 스캔)가 끝난 영구보존문서를 결제·열람해 PDF로 받는다.
#
# 흐름(2026-12-03 실제 등기소에서 272628로 손으로 확인한 그대로): 신청결과 확인 > "음영화 요청결과" 탭에서 [처리완료] 줄을 찾고 → [결제] → 결제 화면(1,100원·1건) → 선불전자지급수단 입력 → 실제 [결제] →
# 결제결과 창 → "미열람·미발급" 목록의 [열람] → [저장](_view_and_save). 받은 PDF는 등기부 2쪽 + 전산도면 변경내역표·간지 + 층별 도면 스캔 이미지(텍스트 없음)였다(15쪽).
#
# 돈이 걸린 단계라 안전장치를 겹쳤다: ① 신청번호로 줄을 정확히 고른다(다른 부동산 줄을 결제하지 않는다 — [결제]는 체크된 줄을 전부 결제하므로 대상 줄만 체크하고 나머지는 해제한다)
# ② 결제 전 총액이 열람수수료(IROS_VIEW_FEE_WON) 한 건과 정확히 같을 때만 진행 ③ 결제 승인이 실패하면 자동으로 다시 누르지 않는다(선불수단 비밀번호 반복 오류 잠김·이중결제 방지).
# ⚠️ [미검증] 이 흐름 전체를 코드로 자동 실행한 실제 등기소 시험은 아직 없다(손으로 한 확인 + 아래 단계별 모의시험만 있음) — 결제 단계에서 예상 못한 화면이 나오면 멈추고 사유를 돌려준다.
# ────────────────────────────────────────────────────────────────────────────────────────────────────────────────

_IMAGING_RESULT_TAB_TEXT = '음영화요청결과'
_PRE_IMAGING_STATUS_DONE = '처리완료'

# 음영화 요청결과 표의 줄들 — 줄마다 체크박스(결제 대상 선택)·상세 버튼·처리상태. 표 id는 화면마다 달라질 수 있어 "행 선택 체크박스"(chk_sel)를 가진 줄만 본다(2026-12-03 실화면 확인: chk_sel_0 …).
_IMAGING_RESULT_ROWS_JS = r"""
var root = document.getElementById(arguments[0]);
function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
function vis(e) { var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }
var out = [];
Array.prototype.slice.call(root.querySelectorAll('input[type="checkbox"][id*="chk_sel"]')).forEach(function (cb) {
  var tr = cb.closest('tr');
  if (!tr || !vis(tr)) return;
  var t = norm(tr.innerText);
  var st = t.match(/(접수|처리중|처리완료)/);
  var at = t.match(/(\d{4}-\d{2}-\d{2} \d{2}:\d{2})/);
  var detail = Array.prototype.slice.call(tr.querySelectorAll('a, button, input[type="button"]')).filter(function (b) { return norm(b.innerText || b.value) === '상세' && vis(b); })[0] || null;
  out.push({tr: tr, checkbox: cb, text: t, status: st ? st[1] : '', requested_at: at ? at[1] : '', detail: detail});
});
return out;
"""


def _close_iros_notice_windows(driver):
    """결제 단계에서 등기소가 따로 여는 "시스템 점검·서비스 중단 안내" 같은 새 창을 닫고 본 창으로 돌아온다(2026-12-03 실제로 확인: [결제] 뒤 점검 안내 새 창이 떴다)."""
    try:
        handles = list(driver.window_handles)
        if len(handles) <= 1:
            return
        main_handle = handles[0]
        for h in handles[1:]:
            try:
                driver.switch_to.window(h)
                title = driver.title or ''
                if '점검' in title or '서비스 중단' in title or '안내' in title:   # 결제 화면은 본 창 안에서 열렸다(2026-12-03) — 알려진 안내창 제목일 때만 닫는다
                    driver.close()
            except Exception:
                pass
        driver.switch_to.window(main_handle)
    except Exception:
        pass


def _iros_overlay_busy(driver):
    """등기소의 "처리 중입니다" 가림막(w2modal)이 떠 있는지 — 떠 있으면 뒤쪽 버튼이 안 눌린다(2026-12-03 느린 날 1~2분씩 떠 있었다)."""
    try:
        return int(driver.execute_script("var n=0;document.querySelectorAll('.w2modal').forEach(function(x){var s=getComputedStyle(x);if(s.display!=='none'&&s.visibility!=='hidden'&&x.getBoundingClientRect().width>0)n++;});return n;") or 0) > 0
    except Exception:
        return False


def _wait_iros_overlay_gone(driver, max_seconds=150):
    """가림막이 사라질 때까지 기다린다(최대 max_seconds) — 고정 대기가 아니라 가림막 신호를 본다. 못 사라지면 False."""
    end = time.time() + max_seconds
    while time.time() < end:
        if not _iros_overlay_busy(driver):
            return True
        time.sleep(1.0)
    return False


def _ensure_iros_logged_in_via_home(driver, credentials):
    """홈 → "부동산 열람·발급" 진입으로 로그인 상태를 만든다 — 로그인이 안 돼 있으면 캡차 로그인 화면이 나와 사람이 입력한다(발급 흐름과 같은 진입 방식).
    @return (ok: bool, message: str)"""
    if not _navigate_home(driver):
        return False, '"보안프로그램 설치" 안내 페이지에서 벗어나지 못했습니다(3회 재시도).'
    btn = WebDriverWait(driver, 20).until(lambda d: _home_entry_button(d))
    _click_with_fallback(driver, btn)
    _wait_until_ready(driver, lambda: _is_captcha_required(driver) or bool(_find_first_visible(driver, [
        f'#{BASE}_tac_rlrg_appl_tab_tab_smpl_srch_tabHTML', f'#{BASE}_tac_rlrg_appl_tab_tab_loc_srch_tabHTML',
        f'#{BASE}_tac_rlrg_appl_tab_tab_rd_srch_tabHTML'])), 3.0, label='부동산 열람·발급 진입 화면')
    _guard_not_stuck_on_security_page(driver)
    _dismiss_cart_payment_reminder_popup_if_present(driver)
    if _is_captcha_required(driver):
        if not _wait_for_human_to_clear_captcha(driver, credentials):
            return False, '로그인화면 캡차 입력 대기시간을 초과했습니다.'
    return True, ''


def _open_imaging_request_results_tab(driver, attempts=3):
    """신청결과 확인 > 열람·발급 > "음영화 요청결과" 탭을 연다. 메뉴는 마우스를 올려야 펼쳐지고 "신청결과 확인"은 다시 펼침 그룹이라(2026-12-03 실제 확인) 순서가 정해져 있다:
    상단 "열람·발급"에 호버 → 그룹 "신청결과 확인"을 눌러 펼침 → 하위 "열람·발급"을 마우스로 클릭 → 탭 클릭. 가림막이 걸려 있으면 사라질 때까지 기다리고, 안 되면 새로고침해 처음부터 다시 한다.
    @return True/False"""
    for attempt in range(attempts):
        try:
            _wait_iros_overlay_gone(driver, 60)
            driver.execute_script('window.scrollTo(0,0)')
            time.sleep(0.4)
            top = driver.execute_script("""
var c=Array.prototype.slice.call(document.querySelectorAll('a,button')).filter(function(e){var t=(e.innerText||'').replace(/\\s+/g,' ').trim();var r=e.getBoundingClientRect();return t==='열람·발급'&&r.width>0&&r.y>=0&&r.y<120;});
return c.length?c[0]:null;""")
            if top is not None:
                grp = driver.find_element(By.CSS_SELECTOR, 'a[id$="gen_depth1_0_gen_depth2_0_gen_depth3_6_btn_top_menu3b"]')
                sub = driver.find_element(By.CSS_SELECTOR, 'a[id$="gen_depth1_0_gen_depth2_0_gen_depth3_6_gen_depth4_0_btn_top_menu4"]')
                ActionChains(driver).move_to_element(top).pause(1.5).perform()
                driver.execute_script('arguments[0].click()', grp)
                time.sleep(1.5)
                ActionChains(driver).move_to_element(sub).pause(0.6).click().perform()
                time.sleep(4)
            tab = None
            for _ in range(10):
                tab = driver.execute_script("""
var root=document.getElementById(arguments[0]); if(!root) return null;
var c=Array.prototype.slice.call(root.querySelectorAll('a,li,button,span')).filter(function(e){var t=(e.innerText||'').replace(/\\s+/g,'').trim();var r=e.getBoundingClientRect();return t===arguments[1]&&r.width>0&&r.height>0;});
return c.length?c[0]:null;""".replace('arguments[1]', "'" + _IMAGING_RESULT_TAB_TEXT + "'"), BASE)
                if tab is not None:
                    break
                time.sleep(1.5)
            if tab is not None:
                _wait_iros_overlay_gone(driver, 60)
                _click_with_fallback(driver, tab)
                return True
        except Exception as e:
            print(f'[진행] 음영화 요청결과 탭 열기 {attempt + 1}번째 실패({type(e).__name__}): {e}', flush=True)
        try:
            driver.refresh()
            time.sleep(6)
        except Exception:
            pass
    return False


def _read_imaging_result_rows(driver, wait_seconds=60):
    """음영화 요청결과 표의 줄들을 읽는다 — 목록이 느리게 올라오는 날이 있어(2026-12-03 처음엔 0건으로 보이다 1분 넘어 나타남) 줄이 보일 때까지 기다린다. 끝내 없으면 빈 목록."""
    end = time.time() + wait_seconds
    rows = []
    while time.time() < end:
        _wait_iros_overlay_gone(driver, 30)
        try:
            rows = driver.execute_script(_IMAGING_RESULT_ROWS_JS, BASE) or []
        except Exception:
            rows = []
        if rows:
            return rows
        time.sleep(2.0)
    return []


def _read_request_no_of_imaging_row(driver, row):
    """줄의 [상세]를 열어 신청번호를 읽고 상세창을 닫는다(아무것도 바꾸지 않는다). 상세창은 제목이 먼저 뜨고 값이 조금 뒤에 채워진다(_read_pre_imaging_request_detail 주석 참고).
    @return 신청번호 문자열 또는 ''"""
    if row.get('detail') is None:
        return ''
    _click_with_fallback(driver, row['detail'])
    detail = _wait_for_popup_containing(driver, '음영화 신청내역', 8)
    request_no = ''
    if detail:
        end = time.time() + 8
        while time.time() < end:
            m_no = re.search(r'신청번호\s*(\d{4}-\d+)', detail)
            if m_no:
                request_no = m_no.group(1)
                break
            time.sleep(0.25)
            detail = next((x for x in _current_popup_texts(driver) if '음영화 신청내역' in x), detail)
        _click_popup_button_by_text(driver, '음영화 신청내역', '창닫기')
        time.sleep(0.5)
    return request_no


def _select_only_imaging_row(driver, target_index):
    """[결제]는 체크된 줄을 전부 결제하므로, 대상 줄만 체크하고 나머지는 해제한다(머리글 전체선택 포함). 체크 상태를 다시 읽어 확인한다.
    @return (ok: bool, checked_count: int)"""
    count = len(driver.execute_script(_IMAGING_RESULT_ROWS_JS, BASE) or [])
    for i in range(count):
        current = driver.execute_script(_IMAGING_RESULT_ROWS_JS, BASE) or []   # 체크를 바꾸면 표가 다시 그려질 수 있어 줄마다 다시 읽는다
        if i >= len(current):
            break
        box = current[i]['checkbox']
        want = (i == target_index)
        if bool(box.is_selected()) != want:
            _click_checkbox_via_label_or_box(driver, box)
            _wait_until_ready(driver, lambda b=box, w=want: bool(b.is_selected()) == w, 2.0, label='음영화 줄 체크 상태', report_timeout=False)
    rows = driver.execute_script(_IMAGING_RESULT_ROWS_JS, BASE) or []
    states = [bool(r['checkbox'].is_selected()) for r in rows]
    return (len(states) > target_index and states[target_index] and sum(states) == 1), sum(states)


def _read_imaging_total(driver):
    """음영화 요청결과 표 아래 합계("총 1통 1,100원")에서 (통수, 원)을 읽는다. 못 읽으면 (None, None)."""
    try:
        text = driver.execute_script("var r=document.getElementById(arguments[0]); return r ? r.innerText : '';", BASE) or ''
    except Exception:
        return None, None
    m_total = re.search(r'총\s*([0-9,]+)\s*통\s*([0-9,]+)\s*원', text)
    if not m_total:
        return None, None
    return int(m_total.group(1).replace(',', '')), int(m_total.group(2).replace(',', ''))


def _wait_for_payment_result_or_failure(driver, timeout=150):
    """실제 [결제]를 누른 뒤의 결과를 기다린다. 등기소는 두 모양으로 답한다(2026-12-03 실제 확인): ① "결제요청 확인" 팝업([확인]을 눌러야 함) → 그다음 "결제결과확인" 창 ② 바로 "결제결과확인(승인완료)" 창.
    그리고 실패하면 "결제실패확인 … 승인이 실패하였습니다" 창이 뜬다 — 이 경우 다시 누르지 않고 사유를 돌려준다.
    @return {'state': 'confirm'|'result'|'failed'|'timeout', ...}"""
    end = time.time() + timeout
    while time.time() < end:
        _dismiss_alert_if_present(driver)
        for text in _current_popup_texts(driver):
            if '승인이 실패' in text or '결제실패' in text:
                return {'state': 'failed', 'message': text[:200]}
        if _find_visible_or_none(driver, By.CSS_SELECTOR, 'a[id$="_wframe_btn_confirm2"]') is not None:
            return {'state': 'confirm'}
        if _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="_btn_cfrm"]') is not None:
            return {'state': 'result'}
        time.sleep(0.5)
    return {'state': 'timeout'}


def _receive_permanent_archive(driver, payload, credentials, download_dir, spec):
    """로그인된(또는 로그인할) 등기소 창에서 영구보존문서 한 건을 결제·열람·저장한다. 위 큰 주석의 안전장치를 따른다.
    @param spec {'request_no': '2026-0254879'} — 음영화 접수 때 받은 신청번호(상세창에서 읽어 줄을 정확히 고른다)
        'stop_before_payment': True면(시험용) 줄 고르기·체크·합계 가드·결제 화면 금액 가드까지 하고, 결제수단 입력과 실제 결제는 하지 않고 멈춘다 — 돈이 안 드는 실등기소 점검용.
    @return {'ok': bool, 'file_path': str, 'message': str, 'not_ready': bool, 'paid': bool, 'stopped_before_payment': bool}"""
    request_no = str(spec.get('request_no') or '').strip()
    out = {'ok': False, 'file_path': '', 'message': '', 'not_ready': False, 'paid': False, 'stopped_before_payment': False}
    if not request_no:
        out['message'] = '음영화 신청번호가 없어 수령할 줄을 정할 수 없습니다.'
        return out

    ok, message = _ensure_iros_logged_in_via_home(driver, credentials)
    if not ok:
        out['message'] = message
        return out
    if not _open_imaging_request_results_tab(driver):
        out['message'] = '"음영화 요청결과" 탭을 열지 못했습니다(등기소가 응답하지 않았거나 메뉴 구조가 바뀜).'
        return out

    rows = _read_imaging_result_rows(driver)
    if not rows:
        # 화면이 "전체 0건"이라고 답한 건지(목록이 정말 비어 있음 — 결제를 마친 건은 이 목록에서 사라지는 것으로 보임, 2026-12-03 실측) 표를 못 읽은 건지 구분하려고 화면의 건수 글자를 함께 남긴다
        try:
            page_text = driver.execute_script("var r=document.getElementById(arguments[0]); return r ? r.innerText : '';", BASE) or ''
        except Exception:
            page_text = ''
        count_match = re.search(r'전체\s*([0-9]+)\s*건', page_text)
        out['message'] = ('음영화 요청결과에 신청이 하나도 보이지 않습니다(화면 표시: ' + (f'전체 {count_match.group(1)}건' if count_match else '건수 글자를 못 읽음')
                          + ') — 이미 결제를 마쳤거나 1개월이 지났거나 취소됐을 수 있습니다. 등기소 [미열람·미발급]과 결제내역에서 직접 확인하세요.')
        return out
    target_index = None
    status_of_target = ''
    for i in range(len(rows)):
        current = driver.execute_script(_IMAGING_RESULT_ROWS_JS, BASE) or []   # 상세창을 열고 닫으면 줄 참조가 낡을 수 있어 줄마다 다시 읽는다
        if i >= len(current):
            break
        row = current[i]
        if row['status'] not in ('접수', '처리중', _PRE_IMAGING_STATUS_DONE):
            continue
        if _read_request_no_of_imaging_row(driver, row) == request_no:
            target_index = i
            status_of_target = row['status']
            break
    if target_index is None:
        out['message'] = f'신청번호 {request_no} 줄을 음영화 요청결과에서 찾지 못했습니다(취소됐거나 1개월이 지났을 수 있음).'
        return out
    if status_of_target != _PRE_IMAGING_STATUS_DONE:
        out['not_ready'] = True
        out['message'] = f'아직 음영화가 끝나지 않았습니다(처리상태 {status_of_target}) — 결제하지 않았습니다.'
        return out

    only_ok, checked = _select_only_imaging_row(driver, target_index)
    if not only_ok:
        out['message'] = f'대상 줄만 체크하지 못했습니다(체크된 줄 {checked}개) — 다른 줄이 함께 결제되지 않도록 결제하지 않고 멈춥니다.'
        return out
    pieces, won = _read_imaging_total(driver)
    if pieces != 1 or won != IROS_VIEW_FEE_WON:
        out['message'] = f'결제 전 합계가 기준과 다릅니다(통수={pieces}, 금액={won}원, 기준 1통·{IROS_VIEW_FEE_WON:,}원) — 결제하지 않고 멈춥니다.'
        return out

    print(f'[진행] 영구보존문서 수령 — 신청번호 {request_no} 줄만 체크, 합계 1통 {IROS_VIEW_FEE_WON:,}원 확인 → [결제]', flush=True)
    _click_with_fallback(driver, driver.find_element(By.CSS_SELECTOR, 'a[id$="wfm_content_btn_bpay"]'))
    on_payment_screen = False
    end = time.time() + 120
    while time.time() < end:
        _close_iros_notice_windows(driver)
        routed = _route_after_payment_click(driver, credentials, wait_seconds=5)
        if routed == 'payment-prep':
            on_payment_screen = True
            break
        if routed == 'duplicate-handled':
            out['message'] = '등기소가 이미 결제된 건이라고 안내해 중복결제 화면으로 넘어갔습니다 — 미열람·미발급에서 확인하세요.'
            return out
        time.sleep(1.0)
    if not on_payment_screen:
        out['message'] = f'결제 화면에 도달하지 못했습니다. | {_diag_snapshot(driver)}'
        return out
    screen_text = driver.execute_script("var r=document.getElementById(arguments[0]); return r ? r.innerText : '';", BASE) or ''
    flat = re.sub(r'\s+', ' ', screen_text)
    if f'결제요청금액 {IROS_VIEW_FEE_WON:,} 원' not in flat or '결제요청건수 1 건' not in flat:
        out['message'] = f'결제 화면의 금액·건수가 기준과 다릅니다(기준 {IROS_VIEW_FEE_WON:,}원·1건) — 결제하지 않고 멈춥니다. | {_diag_snapshot(driver)}'
        return out
    if spec.get('stop_before_payment'):
        out['ok'] = True
        out['stopped_before_payment'] = True
        out['message'] = '결제 화면 금액 확인까지 하고 결제수단 입력·실제 결제는 하지 않고 멈췄습니다(stop_before_payment).'
        return out
    prep = _prepare_payment_screen(driver, credentials)
    if not prep.get('ready'):
        out['message'] = f'{prep.get("message", "결제 준비를 마치지 못했습니다.")} | {_diag_snapshot(driver)}'
        return out

    pay_btn = driver.find_element(By.ID, f'{BASE}_btn_bpay')
    try:
        pay_btn.click()   # 진짜 마우스 이벤트(issue_real_estate_register의 실제 결제 클릭과 같은 이유)
    except Exception:
        _click_with_fallback(driver, pay_btn)
    outcome = _wait_for_payment_result_or_failure(driver)
    if outcome['state'] == 'failed':
        # 승인 실패는 자동으로 다시 누르지 않는다 — 원인(잔액·계정·등기소 지연)을 사람이 확인해야 한다(2026-12-03 실제로 등기소 지연 중 한 번 실패했고 청구는 없었다).
        out['message'] = f'결제 승인이 실패했습니다("{outcome.get("message", "")}") — 자동으로 다시 시도하지 않습니다. 등기소 결제내역에서 청구 여부를 확인하세요.'
        return out
    if outcome['state'] == 'timeout':
        out['message'] = f'결제 결과 창이 150초 안에 뜨지 않았습니다 — 결제 여부를 등기소 결제내역에서 확인하세요(중복 결제를 막으려고 다시 누르지 않았습니다). | {_diag_snapshot(driver)}'
        return out
    if outcome['state'] == 'confirm':
        finish = _finish_after_payment_confirm(driver)
        if not finish.get('ok'):
            out['message'] = finish.get('message', '결제 마무리에 실패했습니다.')
            return out
    else:   # 'result' — 결제결과 창이 바로 떴다: [확인]으로 닫으면 미열람·미발급 목록으로 간다
        result_confirm_btn = _find_visible_or_none(driver, By.CSS_SELECTOR, 'input[id$="_btn_cfrm"]')
        if result_confirm_btn is not None:
            _click_with_fallback(driver, result_confirm_btn)
    out['paid'] = True
    print('[진행] 영구보존문서 결제 승인 완료 — 미열람·미발급 목록에서 열람합니다', flush=True)

    save_result = _view_and_save(driver, payload, download_dir)
    if not save_result.get('ok'):
        out['message'] = f'결제는 완료됐지만 열람·저장에 실패했습니다(미열람·미발급에 남아 있음 — 다시 수령하면 추가 결제 없이 이어서 받을 수 있게 하려면 등기소에서 직접 열람하세요): {save_result.get("message", "")}'
        return out
    out['ok'] = True
    out['file_path'] = save_result.get('file_path', '')
    return out



def issue_real_estate_register(payload, credentials, options=None):
    """
    [2026-09-07 신규] 등기부등본을 로그인부터 결제·열람·다운로드까지 전체 발급한다.

    payload: getIrosIssuePayload()가 계산한 값 + save.filename(저장할 파일명, 확장자 포함).
    credentials: {'iros_id','iros_pw','iros_emoney_no','iros_emoney_pw'} — api/get_api_lib.php의
        fn=getirosservicecredentials 로 받아온 값을 그대로 넘기면 된다.
    options: {
        'auto_confirm': bool = True,    # "신청확인 자동 진행" — 꺼지면 결제 버튼을 사람이 누르길 기다림
        'close_when_done': bool = True, # "완료 후 사용된 창 모두 닫기"
        'lookup_only': bool = False,    # [2026-09-07 추가 — 사용자 요청] "조회만 진행(결제 안 함)".
            # 켜면 verify_register_target()까지만 하고 반환한다 — 결제 버튼 자체를 누르지 않는다.
            # 조회 전용 진입점이었던 옛 find_register_address()가 하던 일을 이 옵션 하나로 대체했다
            # (2026-09-19, 위 파일 상단 주석 참고). 창 닫기 여부는 이 함수의 다른 옵션을 그대로 따른다.
        'stop_before_view': bool = False,  # [2026-09-08 추가 — 사용자 요청, 실결제 검증용 안전장치]
            # 결제(열람수수료)는 실제로 진행하되, [열람] 버튼은 누르지 않고 멈춘다 — 등기소는 열람 전까지는
            # 결제취소가 가능하므로, 결제 자체가 정상적으로 되는지만 안전하게 확인하고 싶을 때 쓴다.
        'kept_driver': WebDriver = None,  # [2026-10-20 추가 — "등기소 창 이어 쓰기"] 직전 발급에서 숨겨 보관해 둔 크롬. 주면 새로
            # 띄우지 않고 그 창을 다시 꺼내 같은 흐름을 그대로 탄다 — 로그인이 살아 있으면 캡차 단계만 자연히 건너뛰고, 만료됐으면
            # 지금처럼 캡차 화면이 나온다. 다운로드 폴더는 크롬을 띄울 때 정해진 폴더를 비우고 그대로 쓴다(아래 본문 주석 참고).
        'keep_browser_after_success': bool = False,  # [2026-10-20 추가] 성공했고 close_when_done이면 닫는 대신 창을 전부 숨기고
            # result['kept_driver']로 돌려준다(보관은 호출부 책임). 실패·사용자 취소·stop_before_view는 지금과 똑같이 처리한다 —
            # 실패는 사유를 읽도록 창을 열어 두고, stop_before_view는 결제 후 화면을 사람이 보는 시험용이라 보관하지 않는다.
    }
    [2026-10-14 변경 — 사용자 지적 "옵션 이름이 실제 동작과 다르다"] 예전엔 'headless'(몰래 작동) 옵션이
    있어서, 켜면 auto_confirm/close_when_done을 True로 강제하고 실패 알림창도 생략했다. 그런데 2026-09-18에
    캡차를 사람이 풀도록 창을 보이는 위치(80,40)에 두게 바뀐 뒤로는 창이 숨겨지지 않는데도 옵션 이름과
    기본값(True)만 그대로 남아, 이름("몰래")과 실제 동작(창이 보임)이 어긋나 있었다. 그래서 옵션을 없애고
    그 옵션이 한꺼번에 묶어 하던 일을 각각 풀었다 — 신청확인·창닫기는 위 두 옵션이 독립적으로 정하고,
    실패 알림은 이제 누가 시작했든 항상 띄운다(사람이 직접 창을 닫은 경우만 제외). 옛 호출부가 보내는
    'headless' 키는 그냥 무시된다. lookup_only는 auto_confirm과 무관하게 항상 우선한다 — 결제 자체를
    안 하므로 "결제를 자동으로 할지"는 애초에 의미가 없다.

    @return {'ok': bool, 'file_path': str(로컬 임시경로, NAS 저장은 호출부 책임 — lookup_only면 항상 빈 값),
             'address': str, 'unique_no': str, 'owner_masked': str, 'message': str,
             'user_cancelled': bool(담당자가 자동화 창을 완료 전에 직접 닫은 경우에만 True —
                 2026-09-12 추가, local_helper/main.py가 이 값을 보고 오류로그 대신 취소로 기록한다)}
    """
    options = dict(options or {})
    lookup_only = bool(options.get('lookup_only', False))
    stop_before_view = bool(options.get('stop_before_view', False))
    auto_confirm = bool(options.get('auto_confirm', True))
    close_when_done = bool(options.get('close_when_done', True))
    if lookup_only:
        close_when_done = True  # 조회만 하고 끝나므로 창을 열어둘 이유가 없다

    download_dir = os.path.join(tempfile.gettempdir(), f'obang_iros_issue_{uuid.uuid4().hex}')
    os.makedirs(download_dir, exist_ok=True)

    chrome_options = Options()
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    # [2026-09-08 변경 — 실측으로 원인 확인] 진짜 헤드리스(--headless=new)로 돌리면, 검색 단계는
    # 전부 통과하고도 "결제대상 확인" 화면에 들어가는 바로 그 순간 등기소가 "보안프로그램 설치가
    # 필요합니다" alert를 띄우며 막힌다(오늘 새로 추가한 진행로그로 직접 확인 — 보임모드로는 같은
    # 매물이 결제까지 성공했었다). 결제 단계에서만 이 alert가 뜨는 패턴으로 보아, 등기소(TouchEn
    # 보안프로그램)가 결제 진입 시점에 "진짜 렌더링 창이 있는지"를 확인하는 것으로 보인다 — 그래서
    # 창 자체는 진짜로 띄우되(headless 아님), 당시엔 화면 밖 좌표로 옮겨 직원 모니터에는 보이지 않게 했다.
    # [2026-09-18 변경] 캡차를 사람이 풀어야 해서 보이는 위치(80,40)로 바꿨고, [2026-10-14] 그 뒤로 "창이
    # 안 보인다"는 뜻만 남아 있던 'headless' 옵션 자체를 없앴다(이 함수 docstring 참고).
    # [2026-09-19] 조회 전용으로 이 화면을 따로 거치던 find_register_address()는 제거되고
    # lookup_only 옵션으로 이 함수에 합쳐졌다 — 창 숨김 방식을 두 곳에서 따로 맞춰야 했던 동기화
    # 부담도 함께 없어졌다.
    if IROS_TRUE_HEADLESS_FOR_TEST:
        chrome_options.add_argument('--headless=new')
        # [2026-09-08 임시 진단 — 실측으로 시도했으나 원인이 아닌 것으로 확인됨] 화면밖-창(보임)과
        # 진짜 헤드리스를 로컬에서 직접 비교했을 때 눈에 띄게 다른 값이 두 가지였다: User-Agent에
        # "HeadlessChrome"이 그대로 노출되는 것, screen.width/height가 가짜 800x600인 것
        # (webdriver/플러그인개수/WebGL은 이미 동일했음). 이 둘을 아래 CDP 설정과 함께 보임모드
        # 값으로 위장해서 재현했지만 **결제대상 확인 화면에서 여전히 똑같이 막혔다** — 즉 등기소
        # (TouchEn)의 판별 근거는 User-Agent나 화면크기 같은 JS로 조작 가능한 값이 아니다(반증
        # 완료). 다음에 이 값들을 다시 건드려볼 필요는 없다 — 남은 후보는 JS로 흉내 낼 수 없는
        # 더 근본적인 신호(예: 실제 GPU 합성 여부, CDP 프로토콜 자체 감지 등)로 보인다(추정).
        chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36')
    chrome_options.add_experimental_option('prefs', {
        'download.default_directory': download_dir,
        'download.prompt_for_download': False,
        'download.directory_upgrade': True,
        'plugins.always_open_pdf_externally': True,  # PDF 뷰어로 열지 않고 그대로 다운로드
        # [2026-10-20 추가 — "등기소 창 이어 쓰기"] 같은 창으로 두 번째 등기부를 받을 때 크롬의 "이 사이트가 여러 파일을 다운로드하려고
        # 합니다" 확인에 막히지 않게 미리 허용한다(실측: 스크립트로 연달아 내려받으면 두 번째가 저장되지 않았다). 실제 [저장] 클릭은 사람 클릭과
        # 같은 입력이라 막히지 않을 가능성이 높지만(일괄발급이 한 창에서 2건을 연달아 받은 기록 있음), 보관 창은 여러 발급을 거치므로 확실히 해 둔다.
        'profile.default_content_setting_values.automatic_downloads': 1,
    })
    # [2026-10-20 추가 — "등기소 창 이어 쓰기"] 보관해 둔 크롬이 있으면 그 창을 다시 꺼내 쓴다(위 options 'kept_driver' 설명 참고).
    # 다운로드 폴더는 크롬을 띄울 때 정한 첫 발급의 폴더로 고정돼 있다 — 그 폴더(driver._obang_iros_download_dir)를 비우고 그대로 쓴다.
    # 지난 발급 파일은 이미 NAS로 옮겨져(handle_move_file) 남아 있지 않은 게 정상이고, 혹시 남은 게 있어도 비워야 _wait_for_download()가
    # 이번 파일만 본다. 처음엔 CDP Browser.setDownloadBehavior로 새 폴더를 지정했는데, 그러면 크롬이 스스로 내려받는 확장 꾸러미(CRX,
    # "downloads.htm")까지 그 폴더로 들어와 등기부 파일로 착각할 위험이 실측으로 확인돼(2026-10-20) 버렸다.
    # 꺼내지 못하면(창이 사라짐 등) 보관 크롬은 닫고 지금처럼 새로 띄운다(이어 쓰기는 실패해도 예전 방식으로 돌아갈 뿐 발급을 막지 않는다).
    kept_driver = options.get('kept_driver')
    keep_browser_after_success = bool(options.get('keep_browser_after_success', False))
    driver = None
    reused_kept_browser = False
    if kept_driver is not None:
        try:
            kept_download_dir = getattr(kept_driver, '_obang_iros_download_dir', '')
            if not kept_download_dir or not os.path.isdir(kept_download_dir):
                raise RuntimeError('보관 창의 다운로드 폴더를 모름')
            for leftover_name in os.listdir(kept_download_dir):
                leftover_path = os.path.join(kept_download_dir, leftover_name)
                if os.path.isfile(leftover_path):
                    os.remove(leftover_path)
            if _show_iros_browser_main_window(kept_driver):
                download_dir = kept_download_dir
                driver = kept_driver
                reused_kept_browser = True
                print('[진행] 보관 중인 등기소 창을 다시 꺼내 이어서 발급 — 크롬 기동·로그인 생략(로그인이 만료됐으면 캡차 화면이 나옴)', flush=True)
            else:
                print('[진행] 보관 중인 등기소 창의 메인 창을 찾지 못해 새 창으로 시작', flush=True)
        except Exception as e:
            print(f'[진행] 보관 중인 등기소 창을 쓰지 못해 새 창으로 시작: {type(e).__name__}: {e}', flush=True)
        if driver is None:
            try:
                kept_driver.quit()
            except Exception:
                pass
    if driver is None:
        driver = _launch_chrome(chrome_options)
        driver._obang_iros_download_dir = download_dir  # [2026-10-20] 이 크롬을 보관했다가 이어 쓸 때 같은 폴더를 비우고 쓰기 위함(위 설명 참고)
    # [2026-09-13 추가 — 사용자 리포트로 발견된 버그 수정] stop_before_view=True로 멈춘 경우
    # ok=True인데도 file_path가 항상 빈 값이다(원래 설계 — 결제만 하고 열람·다운로드는 일부러
    # 안 함). 그런데 호출부(local_helper/main.py)가 이 둘을 구분하지 않고 ok=True면 무조건 파일을
    # NAS로 옮기려 시도해서, "옮길 파일 경로가 없습니다"라는 엉뚱한 이유로 "발급 실패"가 오류로그에
    # 잘못 남았다(실사용 재현, object_code_new=490302). 호출부가 "파일이 없는 게 정상인 멈춤"과
    # "진짜 실패"를 구분할 수 있도록 플래그를 추가한다.
    result = {'ok': False, 'file_path': '', 'address': '', 'unique_no': '', 'owner_masked': '', 'message': '',
              'user_cancelled': False, 'stopped_before_view': False}
    try:
        print(f'[진행] issue_real_estate_register 시작 — true_headless_test={IROS_TRUE_HEADLESS_FOR_TEST}, lookup_only={lookup_only}, auto_confirm={auto_confirm}, stop_before_view={stop_before_view}, 보관창이어쓰기={reused_kept_browser}', flush=True)
        if not reused_kept_browser:  # 이어 쓰는 창은 _show_iros_browser_main_window()가 이미 같은 위치·크기로 놓았다
            driver.set_window_size(1280, 1000)
        if not IROS_TRUE_HEADLESS_FOR_TEST and not reused_kept_browser:
            driver.set_window_position(80, 40)  # 사용자 확인이 가능하도록 보이는 위치에서 실행
        if IROS_TRUE_HEADLESS_FOR_TEST:
            # --window-size 플래그로는 안 바뀌던 screen.width/height(가짜 800x600)를 CDP로 직접
            # 덮어쓴다 — 보임모드 실측값(1920x1080)에 맞춘다.
            driver.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {
                'width': 1280, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False,
                'screenWidth': 1920, 'screenHeight': 1080,
            })

        if options.get('receive_permanent_archive'):
            # [2026-12-03] 영구보존문서 수령 — 등기부 검색·결제대상 담기 흐름이 아니라 "음영화 요청결과"에서 시작하는 별도 흐름이다(_receive_permanent_archive 설명 참고).
            # 창 보관·실패 시 창 유지·NAS 이동은 아래 finally와 호출부(local_helper/main.py)가 그대로 맡는다.
            received = _receive_permanent_archive(driver, payload, credentials, download_dir, options['receive_permanent_archive'])
            result['ok'] = bool(received.get('ok'))
            result['file_path'] = received.get('file_path', '')
            result['message'] = received.get('message', '')
            result['not_ready'] = bool(received.get('not_ready'))
            result['paid'] = bool(received.get('paid'))
            result['stopped_before_payment'] = bool(received.get('stopped_before_payment'))
            return result
        target = verify_register_target(driver, payload, credentials)
        result['address'] = target.get('address', '')
        result['unique_no'] = target.get('unique_no', '')
        result['owner_masked'] = target.get('owner_masked', '')
        if not target.get('ok'):
            result['message'] = target.get('message', '')
            return result
        if target.get('pre_imaging'):
            # [2026-11-29] 영구보존문서 음영화 신청을 접수하고 끝난 경우 — 결제·열람은 없다(완료 뒤 수령은 별도). 호출부가 접수 결과를 서버에 기록한다.
            result['ok'] = True
            result['pre_imaging'] = target['pre_imaging']
            print('[진행] 영구보존문서 음영화 신청만 접수하고 종료(결제 없음)', flush=True)
            return result
        if lookup_only:
            # 여기서 반드시 멈춘다 — [결제] 버튼은 절대 누르지 않는다(옛 find_register_address()가
            # 지키던 원칙 그대로).
            print('[진행] lookup_only — 조회만 하고 종료', flush=True)
            result['ok'] = True
            return result

        # [2026-11-29] 결제 전 수수료 확인 — 추가사항 목록(매매목록·영구보존문서목록)과 그 항목 선택이 열람수수료에 영향을 주는지 모르므로, 금액이 기준과 다르면 자동으로 결제하지 않고 멈춘다.
        # 금액을 못 읽은 경우도 항목을 고르는 목록을 선택했다면 멈춘다(돈이 걸린 확인을 건너뛰지 않기 위함). 멈춘 창은 위 finally가 열어 두므로 직원이 화면에서 보고 직접 진행할 수 있다.
        view_fee = target.get('view_fee_won')
        chosen_lists = payload.get('extra_lists') if isinstance(payload.get('extra_lists'), list) else []
        if view_fee is not None and view_fee != IROS_VIEW_FEE_WON:
            result['message'] = (f'열람수수료가 {view_fee:,}원으로 기준({IROS_VIEW_FEE_WON:,}원)과 달라 결제하지 않고 멈췄습니다 — 고른 추가사항({", ".join(chosen_lists) or "없음"})이 '
                                 f'금액에 영향을 줬을 수 있습니다. 화면에서 금액을 확인한 뒤 직접 진행하거나 목록을 빼고 다시 신청해주세요.')
            return result
        if view_fee is None and any(n in EXTRA_LISTS_NEEDING_ITEM_SELECTION for n in chosen_lists):
            result['message'] = '열람수수료를 읽지 못해 결제하지 않고 멈췄습니다 — 매매목록·영구보존문서목록을 고른 경우 금액 확인이 필요합니다. 화면에서 금액을 확인한 뒤 직접 진행해주세요.'
            return result
        # [결제대상 확인] 화면의 [결제] — 아직 청구되지 않는다(로그인 팝업/결제 준비 화면으로 이어질
        # 뿐인 버튼, content_iros.js::proceedToPaymentScreen() 주석 참고).
        print('[진행] [결제] 버튼(첫 번째) 클릭 — 아직 청구되지 않음', flush=True)
        pay_btn = driver.find_element(By.ID, f'{BASE}_btn_bpay')
        click_started_at = time.time()
        _click_with_fallback(driver, pay_btn)
        pay_click_seconds = time.time() - click_started_at
        # [2026-10-20 변경 — 속도 개선] 1초 → 0.3초. 바로 아래 _route_after_payment_click()이 다음 화면(결제 준비 탭·로그인 팝업·
        # 중복결제 안내)이 "보이는지"를 0.25초마다 최대 15초 확인하므로 고정 대기가 길 필요가 없다 — 그 세 화면 요소는 클릭 전
        # 결제대상 확인 화면에는 보이지 않으므로 일찍 확인해도 잘못 판별하지 않는다.
        time.sleep(0.3)

        route_started_at = time.time()
        routed = _route_after_payment_click(driver, credentials)
        print(f'[진행] 결제 클릭 후 라우팅 결과 = {routed}', flush=True)
        # [2026-10-20 측정용 기록] 예전엔 클릭 뒤 고정 1초 + 0.5초 간격 확인이었다
        print(f'[측정] [결제](첫 번째) 클릭 {pay_click_seconds:.2f}초(등기소 처리) · 고정 대기 0.3초(예전 1초) · '
              f'다음 화면 판별 {time.time() - route_started_at:.2f}초(확인 간격 0.25초, 예전 0.5초 — 로그인 팝업 처리 포함 시 그 시간도 포함)', flush=True)
        if routed == 'duplicate-handled':
            if stop_before_view:
                result['ok'] = True
                result['stopped_before_view'] = True
                result['message'] = '(stop_before_view) 이미 결제된 건으로 연결됨 — 열람 전에 멈췄습니다.'
                _alert_stop_before_view(driver, '이미 결제된 건으로 연결됨')
                return result
            save_result = _view_and_save(driver, payload, download_dir)
            result.update({'ok': save_result.get('ok', False), 'file_path': save_result.get('file_path', ''),
                            'message': save_result.get('message', ''), 'pending_filing': save_result.get('pending_filing', False)})
            return result
        if routed != 'payment-prep':
            result['message'] = f'결제 화면 진입 중 예상하지 못한 화면이 나타났습니다. | {_diag_snapshot(driver)}'
            return result

        prep_started_at = time.time()  # [2026-10-20 측정용]
        prep = _prepare_payment_screen(driver, credentials)
        if not prep.get('ready'):
            result['message'] = f'{prep.get("message", "결제 준비를 마치지 못했습니다.")} | {_diag_snapshot(driver)}'
            return result
        print('[진행] 결제수단(선불전자지급수단) 정보 입력 완료', flush=True)
        print(f'[측정] 결제수단 탭·동의·번호 입력 {time.time() - prep_started_at:.2f}초(고정 대기 1.2초 포함, 변경 없음)', flush=True)

        if auto_confirm:
            print('[진행] [결제] 버튼(두 번째, 실제 결제) 클릭 — 진짜 마우스 클릭 시도', flush=True)
            pay_btn2 = driver.find_element(By.ID, f'{BASE}_btn_bpay')
            # [2026-09-08 변경 — 실측으로 원인 확인] 다른 버튼들은 execute_script로 클릭해야
            # ElementNotInteractable 문제를 피할 수 있었지만(다른 요소에 가려지는 경우 등), 이
            # "실제 결제" 버튼을 누르는 바로 그 순간에만 셀레니움 연결(DevTools) 자체가 끊기는 게
            # 실측 확인됐다 — 자바스크립트로 흉내낸 클릭이 아니라 진짜 마우스 이벤트인지까지 이 PC의
            # 보안프로그램(AhnLab Safe Transaction 등, 실거래 감지가 목적인 프로그램)이 검사하고
            # 있을 가능성이 있어, 이 클릭만큼은 셀레니움 표준 click()(진짜 마우스 이벤트)으로
            # 시도한다. 다른 버튼과 달리 이 버튼은 화면에 가려질 일이 없어 표준 click()으로도
            # 문제없이 눌릴 것으로 본다 — 혹시 실패하면(가려짐 등) 기존 방식으로 한 번 더 시도한다.
            click_started_at = time.time()
            try:
                pay_btn2.click()
            except Exception as e:
                print(f'[진행] 표준 click() 실패({type(e).__name__}) — execute_script 방식으로 재시도', flush=True)
                _click_with_fallback(driver, pay_btn2)
            print(f'[측정] [결제](두 번째, 실제 결제) 클릭 {time.time() - click_started_at:.2f}초(등기소 처리, 재시도 포함)', flush=True)  # [2026-10-20 측정용]
        else:
            # [2026-09-07 신규 — 사용자 요청] "신청확인 자동 진행"이 꺼져 있으면(창이 실제로 보이는
            # 상태다) 결제 버튼을 직접 누르지
            # 않는다. 화면이 진짜로 사람 눈앞에 떠 있으므로, 담당자가 자기 마우스로 직접 눌러도 된다
            # — 그동안 이 스크립트는 결제요청 확인 팝업이 뜨는지만 기다린다(content_iros.js가
            # auto_pay_registry_fee===false일 때 버튼만 남겨두고 사람 클릭을 기다리는 것과 같은 방식).
            # [2026-09-18 추가 — 사용자 요청] 캡차 대기(_wait_for_human_to_clear_captcha)와 같은 방식으로
            # 알림창을 띄운다 — 화면이 보임모드라도 담당자가 다른 일을 하다 놓칠 수 있으므로, [결제]를
            # 직접 눌러야 한다는 것과 최대 대기시간을 명시적으로 알려준다.
            print(f'[진행] 사람이 직접 [결제] 누르길 최대 {HUMAN_CONFIRM_TIMEOUT_SEC}초 대기 중...', flush=True)
            try:
                _show_always_on_top_notice(   # [2026-10-07 변경] 캡차 알림창과 같은 이유로 항상 맨 앞에 뜨는 알림창을 쓴다
                    '인터넷등기소 화면에서 [결제] 버튼을 직접 눌러주세요.\n\n'
                    f'확인 후 최대 {HUMAN_CONFIRM_TIMEOUT_SEC}초({HUMAN_CONFIRM_TIMEOUT_SEC // 60}분) 동안 기다립니다.',
                    '[인터넷등기소] 결제 버튼 확인 필요',
                )
            except Exception:
                pass
            confirm_appears = False
            deadline = time.time() + HUMAN_CONFIRM_TIMEOUT_SEC
            while time.time() < deadline:
                try:
                    el = driver.find_element(By.CSS_SELECTOR, 'a[id$="_wframe_btn_confirm2"]')
                    if el.is_displayed():
                        confirm_appears = True
                        break
                except NoSuchElementException:
                    pass
                time.sleep(1)
            if not confirm_appears:
                result['message'] = (f'{HUMAN_CONFIRM_TIMEOUT_SEC}초 동안 결제 확인을 기다렸지만 진행되지 않았습니다 '
                                      f'— 화면에서 직접 진행해주세요. | {_diag_snapshot(driver)}')
                return result
            print('[진행] 결제요청 확인 팝업 감지됨', flush=True)

        finish = _finish_after_payment_confirm(driver)
        if not finish.get('ok'):
            result['message'] = f'{finish.get("message", "")} | {_diag_snapshot(driver)}'
            return result
        print('[진행] 결제 확정 완료', flush=True)

        if stop_before_view:
            # 여기서 멈춘다 — 결제는 이미 완료됐지만 [열람]은 아직 안 눌렀으므로 결제취소가 가능하다.
            print('[진행] stop_before_view — 열람 전에 멈춤', flush=True)
            result['ok'] = True
            result['stopped_before_view'] = True
            result['message'] = '(stop_before_view) 결제까지 완료, 열람 전에 멈췄습니다.'
            _alert_stop_before_view(driver, '결제까지 완료')
            return result

        print('[진행] 열람·다운로드 시작', flush=True)
        save_result = _view_and_save(driver, payload, download_dir)
        print(f'[진행] 열람·다운로드 결과 — ok={save_result.get("ok")}, file_path={save_result.get("file_path")}', flush=True)
        result.update({'ok': save_result.get('ok', False), 'file_path': save_result.get('file_path', ''),
                        'message': save_result.get('message', ''), 'pending_filing': save_result.get('pending_filing', False)})
        return result

    except (NoSuchWindowException, InvalidSessionIdException):
        # [2026-09-12 추가 — 사용자 요청] 담당자가 자동화 창을 완료 전에 직접 닫은 경우다. 아래 일반
        # except의 "자동화 중 오류(...)" 문구는 시스템 버그로 오인되고 오류로그(pr_error_log)에도
        # 남는데, 이건 사람이 스스로 취소한 정상 동작이라 chrome_extension/background.js의
        # chrome.tabs.onRemoved 처리와 같은 기준으로 구분한다 — local_helper/main.py가
        # user_cancelled를 보고 오류로그를 건너뛴다(_report_document_issue_status 참고).
        print('[진행] 사용자가 자동화 창을 직접 닫음 — 정상 취소로 처리', flush=True)
        result['message'] = USER_CLOSED_WINDOW_MESSAGE
        result['user_cancelled'] = True
        return result
    except Exception as e:
        print(f'[오류] issue_real_estate_register 중 예외 발생: {type(e).__name__}: {e}', flush=True)
        # [2026-11-28] 예외가 난 함수·줄(_exception_location)을 종류 바로 뒤에 붙인다 — 셀레니움 Stacktrace는 심볼이 없어 어느 단계인지 알 수 없었다(#2394)
        result['message'] = f'자동화 중 오류({type(e).__name__}, 위치={_exception_location(e) or "확인불가"}): {e} | {_diag_snapshot(driver)}'
        return result
    finally:
        # [2026-09-13 추가 — 사용자 요청] 실패(result['ok']=False)했는데 사람이 스스로 창을 닫은
        # 경우(user_cancelled)가 아니면, 사유를 알림창으로 띄우고 이번 실패
        # 건만은 close_when_done 설정과 무관하게 창을 열어둔다 — 담당자가 왜 멈췄는지 그 자리에서
        # 바로 읽을 수 있게 하기 위함(_alert_failure_and_keep_window_open() 참고).
        # [2026-10-14 변경] 예전엔 'headless'(몰래 작동)일 때 이 알림을 건너뛰었다. 그런데 그 상태에서도
        # 창은 보였고, 캡차 등에서 멈춘 담당자가 이유를 읽을 방법이 없어 1시간 넘게 방치된 사례(10/13)가 있어
        # 조건에서 뺐다 — 실패하면 항상 사유를 보여준다.
        if not result['ok'] and not result.get('user_cancelled') and not result.get('not_ready'):   # [2026-12-03] 아직 음영화 중(수령 시기 아님)은 실패가 아니라 알림창·창 유지가 필요 없다
            _alert_failure_and_keep_window_open(driver, result['message'])
            close_when_done = False
            # [2026-11-29] 이 함수가 끝나면 프로세스(와 크롬)도 곧 끝나므로, 호출부가 실패를 보고한 뒤 hold_failed_window_open_until_user_closes()로 창을 붙들 수 있게 드라이버를 넘긴다.
            result['driver_left_open'] = driver
        if close_when_done:
            # [2026-10-20 추가 — "등기소 창 이어 쓰기"] 성공했고 호출부가 보관을 원하면 닫지 않고 창을 전부 숨겨 돌려준다(위 options
            # 'keep_browser_after_success' 설명 참고). 숨기다 실패하면 보관하지 않고 예전처럼 닫는다.
            # 여기서 result에 넣는 값은 try 안의 return result와 같은 객체라 호출부에 그대로 전달된다.
            kept_for_next_issue = False
            if keep_browser_after_success and result['ok'] and not result.get('stopped_before_view'):
                try:
                    hidden_count = _hide_all_windows_of_iros_browser(driver)
                    result['kept_driver'] = driver
                    kept_for_next_issue = True
                    print(f'[진행] 성공 — 창 {hidden_count}개를 숨겨 다음 발급을 위해 보관(닫지 않음)', flush=True)
                except Exception as e:
                    print(f'[진행] 창을 숨기지 못해 보관하지 않고 닫음: {type(e).__name__}: {e}', flush=True)
            # [2026-09-12 추가] 사용자가 이미 창을 닫은 상태면 quit()도 예외를 낼 수 있다 — 위에서
            # 막 만든 result가 이 예외로 덮여 함수 자체가 크래시하지 않도록 보호한다.
            if not kept_for_next_issue:
                try:
                    driver.quit()
                except Exception:
                    pass
        # close_when_done=False면 창을 열어둔다 — 담당자가 화면을 보고 남은 절차를 직접 마칠 수 있게.


def issue_real_estate_registers_bulk(items, credentials, options=None):
    """
    [2026-09-28 신규 — 사용자 요청 "등기부일괄발급"] 여러 매물의 등기부등본을 결제 1회(장바구니
    방식)로 묶어 로그인부터 결제·열람·다운로드까지 순차 발급한다. issue_real_estate_register()의
    "여러 건" 버전 — 두 함수가 공유하는 조각(verify_register_target/_route_after_payment_click/
    _prepare_payment_screen/_finish_after_payment_confirm/_view_and_save)은 전부 그대로 재사용하고,
    이 함수는 장바구니 초기화(_reset_bulk_payment_cart)와 "여러 건 순차 처리" 순서만 새로 엮는다.
    실제로 실비용 결제까지 포함해 __main__ 테스트 블록에서 검증을 마친 흐름을 그대로 함수로
    옮긴 것이다(로직 변경 없음).

    [단건과 다른 점] 일괄발급은 "완료까지 자동 진행" 하나만 지원한다(사용자 확정, 2026-09-28) —
    단건의 auto_confirm=False(사람이 결제 버튼을 직접 누름)/lookup_only(조회만)/stop_before_view
    (결제까지만) 같은 중간 단계 선택지는 없다. 여러 건 중 일부만 결제하다 멈추는 시나리오는 아직
    검증되지 않은 별도 복잡도라 지금 범위에 넣지 않았다.

    @param items  [{property_category, location_search, road_search(선택), register_record_type,
        save: {folder_parts, filename}}, ...] — 단건 payload와 완전히 같은 모양의 딕셔너리 리스트.
        object_code_new 같은 상태보고용 부가정보는 이 함수가 전혀 모른다(issue_real_estate_register()와
        같은 경계 — 등기소 자동화만 책임지고, "이 결과를 어느 매물 DB에 반영할지"는 호출부 책임).
    @param credentials {'iros_id','iros_pw','iros_emoney_no','iros_emoney_pw'}.
    @param options {
        'close_when_done': bool = True, # "완료 후 사용된 창 모두 닫기" — issue_real_estate_register()와 동일
    }
    @return {'ok': bool, 'message': str, 'user_cancelled': bool,
             'results': [{'ok': bool, 'file_path': str(로컬 임시경로, NAS 저장은 호출부 책임),
                          'address': str, 'unique_no': str, 'owner_masked': str, 'message': str}, ...]}
        최상위 ok=False는 "결제 전 단계(장바구니 초기화·매물 추가·결제 자체)에서 중단됨" 또는
        "자동화 도중 예외 발생"을 뜻한다 — 이 경우 results는 그 시점까지 확인된 매물만 담고 있다.
        결제가 일단 성사되면 최상위는 항상 ok=True이고, 개별 건 다운로드 성공/실패는 results 각
        항목의 ok로만 구분한다 — 단건(issue_real_estate_register())은 결제와 다운로드가 사실상
        한 묶음이라 다운로드 실패도 최상위 실패로 보지만, 일괄은 결제 1번에 다운로드가 N번이라
        한 건의 다운로드 실패가 이미 성공한 결제 전체를 가리면 안 된다(실패한 건은 담당자가
        "신청결과 확인" 화면에서 나중에 개별 재열람 가능 — 이미 결제됐으므로 데이터가 사라지지 않음).
    """
    options = dict(options or {})
    close_when_done = bool(options.get('close_when_done', True))

    if not items:
        return {'ok': False, 'message': '발급할 매물이 없습니다.', 'user_cancelled': False, 'results': []}

    download_dir = os.path.join(tempfile.gettempdir(), f'obang_bulk_issue_{uuid.uuid4().hex}')
    os.makedirs(download_dir, exist_ok=True)

    chrome_options = Options()
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    # [issue_real_estate_register()와 동일한 이유 — 그 함수 주석 참고] 결제 진입 시점에 등기소가
    # "진짜 렌더링 창이 있는지"를 확인하는 것으로 보여, 진짜 헤드리스를 쓰지 않고 일반 창을 띄운다.
    if IROS_TRUE_HEADLESS_FOR_TEST:
        chrome_options.add_argument('--headless=new')
        chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36')
    chrome_options.add_experimental_option('prefs', {
        'download.default_directory': download_dir,
        'download.prompt_for_download': False,
        'download.directory_upgrade': True,
        'plugins.always_open_pdf_externally': True,
    })
    driver = _launch_chrome(chrome_options)

    results = [{'ok': False, 'file_path': '', 'address': '', 'unique_no': '', 'owner_masked': '', 'message': ''}
               for _ in items]
    failure_message = ''
    failed_result_holder = {}  # [2026-11-29] 최상위 실패 결과를 담아 두었다가 finally에서 "열어 둔 창"(driver_left_open)을 얹는다 — 단건과 같은 이유

    def _fail_all(message):
        nonlocal failure_message
        failure_message = message
        print(f'[오류] {message}', flush=True)
        failed = {'ok': False, 'message': message, 'user_cancelled': False, 'results': results}
        failed_result_holder['result'] = failed
        return failed

    try:
        print(f'[진행] issue_real_estate_registers_bulk 시작 — {len(items)}건', flush=True)
        driver.set_window_size(1280, 1000)
        if not IROS_TRUE_HEADLESS_FOR_TEST:
            driver.set_window_position(80, 40)  # 사용자 확인이 가능하도록 보이는 위치에서 실행
        if IROS_TRUE_HEADLESS_FOR_TEST:
            driver.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {
                'width': 1280, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False,
                'screenWidth': 1920, 'screenHeight': 1080,
            })

        # [등기소 홈 진입 + 캡차 대기] _reset_bulk_payment_cart()는 verify_register_target()과 달리
        # 캡차를 자체적으로 처리하지 않으므로(그 함수는 홈 화면 요소만 찾는다), 첫 진입 시점의 캡차는
        # 여기서 미리 해소해둔다 — __main__ 테스트 블록에서 실측 검증된 순서를 그대로 옮겼다.
        wait = WebDriverWait(driver, 20)
        print('[진행] 등기소 홈 접속 시도', flush=True)
        _navigate_home(driver)
        entry_btn = wait.until(lambda d: _home_entry_button(d))
        print('[진행] "부동산 열람·발급" 버튼 찾음, 클릭', flush=True)
        _click_with_fallback(driver, entry_btn)
        time.sleep(0.5)
        _dismiss_cart_payment_reminder_popup_if_present(driver)
        if _is_captcha_required(driver):
            print('[진행] 캡차 필요 — 아이디/비번 자동입력, 담당자는 캡차만 입력하면 됩니다', flush=True)
            # [2026-09-28 추가 — 사용자 요청] 이 시점엔 결제용 실제 계정정보(credentials)가 이미
            # 함수 인자로 들어와 있으므로(단건 issue_real_estate_register()와 달리 매물 검색 단계
            # (verify_register_target)에는 일부러 빈 값을 넘기지만, 이 최초 로그인화면은 그 제약과
            # 무관하다), _verify_register_target_body()의 같은 처리와 동일하게 미리 채워준다 —
            # 채움 순서는 _wait_for_human_to_clear_captcha()가 알림창 다음으로 보장한다(그 함수
            # 주석 참고 — 여기서 미리 채우면 알림창이 포커스를 도로 뺏어간다).
            if not _wait_for_human_to_clear_captcha(driver, credentials):
                return _fail_all('캡차 입력 대기시간을 초과했습니다.')
            for _ in range(5):
                titles = _visible_section_titles(driver)
                if not titles or not any(t in PASS_THROUGH_TITLES for t in titles):
                    break
                nb = _next_button(driver)
                if not nb:
                    break
                print(f'[진행] 캡차 이후 안내 화면 통과 시도 — {titles}', flush=True)
                _click_with_fallback(driver, nb)
                time.sleep(1.2)

        def _fail(msg):
            print(f'[오류] {msg}', flush=True)
            return {'ok': False, 'message': msg}

        reset_result = _reset_bulk_payment_cart(driver, _fail)
        if reset_result is not None and not reset_result.get('ok', True):
            return _fail_all(f'결제대상(장바구니) 초기화 실패 — {reset_result.get("message", "")}')

        # [매물별 결제대상 추가] 하나라도 실패하면 결제 전이라 안전하게 전체 중단한다(비용 발생 전
        # 검증 — __main__ 테스트 블록에서 확정한 방식 그대로).
        for i, item in enumerate(items):
            print(f'[진행] === 매물 {i + 1}/{len(items)} 결제대상 추가 시도 ===', flush=True)
            add_result = verify_register_target(driver, item, credentials={})
            results[i] = {'ok': False, 'file_path': '', 'address': add_result.get('address', ''),
                          'unique_no': add_result.get('unique_no', ''), 'owner_masked': add_result.get('owner_masked', ''),
                          'message': add_result.get('message', '')}
            if not add_result.get('ok'):
                return _fail_all(f'{i + 1}번째 매물 결제대상 추가 실패 — {add_result.get("message", "")} (돈이 걸리기 전이라 안전합니다)')
            # [2026-11-29] 단건과 같은 결제 전 수수료 확인 — 기준과 다르거나 못 읽은 줄이 있으면 결제 전에 전체 중단한다(돈이 걸리기 전).
            add_fee = add_result.get('view_fee_won')
            if add_fee is not None and add_fee != IROS_VIEW_FEE_WON:
                return _fail_all(f'{i + 1}번째 매물의 열람수수료가 {add_fee:,}원으로 기준({IROS_VIEW_FEE_WON:,}원)과 달라 결제하지 않고 멈췄습니다 (돈이 걸리기 전이라 안전합니다)')

        # [전체선택 → 결제] 결제(열람수수료x건수)는 아직 청구되지 않는다(로그인 팝업/결제 준비 화면으로
        # 이어질 뿐인 버튼 — issue_real_estate_register()와 동일).
        print('[진행] === 결제대상 전체선택 → 결제 진입 ===', flush=True)
        try:
            pay_tbody = driver.find_element(By.ID, f'{BASE}_grd_bpay_obj_list_body_tbody')
        except NoSuchElementException:
            return _fail_all('결제대상 표를 찾지 못했습니다.')
        pay_rows = [tr for tr in pay_tbody.find_elements(By.TAG_NAME, 'tr')
                    if 'display: none' not in (tr.get_attribute('style') or '')]
        for tr in pay_rows:
            try:
                checkbox = tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] input[type="checkbox"]')
                if not checkbox.is_selected():
                    _click_with_fallback(driver, tr.find_element(By.CSS_SELECTOR, 'td[data-col_id="chk_sel"] label'))
                    time.sleep(0.3)
            except NoSuchElementException:
                continue
        print(f'[진행] {len(pay_rows)}건 전체선택 완료', flush=True)

        pay_btn = driver.find_element(By.ID, f'{BASE}_btn_bpay')
        print('[진행] [결제] 버튼 클릭 — 아직 청구되지 않음', flush=True)
        _click_with_fallback(driver, pay_btn)
        time.sleep(1)

        routed = _route_after_payment_click(driver, credentials=credentials, leave_duplicate_popup_open=True)
        print(f'[진행] 결제 클릭 후 라우팅 결과 = {routed}', flush=True)

        # [2026-11-20 신규] 일부(또는 전부)가 오늘 이미 결제된 건이면 "중복결제 확인" 팝업이 뜬다 — 이미 결제된 건은 다시 결제하지 않고, 나머지만 결제한다(위 _read_duplicate_payment_popup_unique_nos 설명).
        # 돈이 걸린 분기라, 체크 상태·결제 대상 구성을 모두 확인한 뒤에만 진행하고 조금이라도 어긋나면 결제 전에 중단한다.
        payment_needed = True
        if routed == 'duplicate-popup-open':
            already_paid_unique_nos = _read_duplicate_payment_popup_unique_nos(driver)
            print(f'[진행] 중복결제 확인 — 이미 결제된 건 {sorted(already_paid_unique_nos)}', flush=True)
            if not already_paid_unique_nos:
                return _fail_all(f'중복결제 확인 팝업의 이미 결제된 건을 읽지 못했습니다(돈이 걸리기 전이라 안전합니다) | {_diag_snapshot(driver)}')
            item_unique_nos = [r.get('unique_no') or '' for r in results]
            expected_unpaid_unique_nos = sorted({u for u in item_unique_nos if u and u not in already_paid_unique_nos})
            if '' in item_unique_nos:
                return _fail_all('일부 매물의 부동산 고유번호를 확인하지 못해 이미 결제된 건과 구분할 수 없습니다(돈이 걸리기 전이라 안전합니다).')
            if not expected_unpaid_unique_nos:
                # 전부 이미 결제된 건 — 새로 결제할 게 없다. [이동]으로 그 처리 화면(미열람 목록)으로 가서 열람·저장만 한다.
                print('[진행] 모든 건이 이미 결제돼 있음 — 결제 없이 [이동]으로 열람 단계로 감', flush=True)
                if not _handle_duplicate_payment_screen(driver):
                    return _fail_all(f'이미 결제된 건의 [이동]을 누르지 못했습니다 | {_diag_snapshot(driver)}')
                payment_needed = False
            else:
                if not _close_duplicate_payment_popup(driver):
                    return _fail_all(f'중복결제 확인 팝업을 닫지 못했습니다(돈이 걸리기 전이라 안전합니다) | {_diag_snapshot(driver)}')
                remaining = _split_cart_into_already_paid_and_unpaid(driver, already_paid_unique_nos)
                if remaining is None or sorted(set(remaining)) != expected_unpaid_unique_nos or len(remaining) != len(set(remaining)):
                    return _fail_all(f'이미 결제된 건의 체크를 풀지 못했거나 결제 대상 구성이 예상과 다릅니다(예상 {expected_unpaid_unique_nos}, 실제 {remaining}) — 돈이 걸리기 전이라 안전합니다 | {_diag_snapshot(driver)}')
                print(f'[진행] 이미 결제된 건은 제외하고 {len(remaining)}건만 결제합니다 — {remaining}', flush=True)
                _click_with_fallback(driver, driver.find_element(By.ID, f'{BASE}_btn_bpay'))
                time.sleep(1)
                routed = _route_after_payment_click(driver, credentials=credentials, leave_duplicate_popup_open=True)
                print(f'[진행] 결제 클릭 후 라우팅 결과(이미 결제된 건 제외) = {routed}', flush=True)
        if payment_needed and routed != 'payment-prep':
            return _fail_all(f'결제 화면 진입 중 예상하지 못한 화면이 나타났습니다 — {routed} | {_diag_snapshot(driver)}')

        if payment_needed:
            prep = _prepare_payment_screen(driver, credentials)
            if not prep.get('ready'):
                return _fail_all(f'{prep.get("message", "결제 준비를 마치지 못했습니다.")} | {_diag_snapshot(driver)}')
            print('[진행] 결제수단(선불전자지급수단) 정보 입력 완료', flush=True)

            # [실제 결제 클릭 — issue_real_estate_register()와 동일한 이유로 표준 click() 우선 시도]
            print('[진행] [결제] 버튼(실제 결제) 클릭 — 진짜 마우스 클릭 시도', flush=True)
            pay_btn2 = driver.find_element(By.ID, f'{BASE}_btn_bpay')
            try:
                pay_btn2.click()
            except Exception as e:
                print(f'[진행] 표준 click() 실패({type(e).__name__}) — execute_script 방식으로 재시도', flush=True)
                _click_with_fallback(driver, pay_btn2)

            finish = _finish_after_payment_confirm(driver)
            print('[진행] 결제 확정 처리 결과 —', finish, flush=True)
            if not finish.get('ok'):
                return _fail_all(f'결제확정 처리 실패 — {finish.get("message", "")} | {_diag_snapshot(driver)}')
            print('[진행] 결제 확정 완료', flush=True)

        # [열람·다운로드] 결제는 이미 끝났으므로 여기부터는 개별 건 실패가 있어도 최상위 실패로 보지
        # 않는다(위 docstring 참고). _wait_for_download()는 "다운로드 폴더 안의 파일 아무거나 하나"를
        # 완료로 보는 구조라(기존에 이미 알려진 제약), 모든 매물이 같은 폴더를 쓰면 이전 매물 파일이
        # 아직 남아있는 채로 다음 매물을 받을 때 그 파일을 자기 것으로 잘못 집는다 — NAS 이동은 이제
        # 호출부(local_helper)가 이 함수 전체가 끝난 뒤 한꺼번에 하므로(이 함수는 NAS를 모른다), 예전
        # __main__ 테스트처럼 "받자마자 옮겨서 폴더를 비운다"에 기대는 방식은 더 이상 안전하지 않다
        # (2026-09-28 실사용 재현으로 확인 — 2건째가 1건째와 완전히 같은 파일 경로를 돌려줌).
        # 그래서 매물마다 크롬의 다운로드 경로 자체를 CDP로 바꿔 물리적으로 분리한다 — 폴더가 겹치지
        # 않으므로 NAS 이동 시점과 무관하게 이 문제가 원천적으로 재발하지 않는다.
        print('[진행] === 매물별 순차 열람·다운로드 ===', flush=True)
        for i, item in enumerate(items):
            print(f'[진행] --- {i + 1}/{len(items)}건째 열람·다운로드 시도 ---', flush=True)
            item_download_dir = os.path.join(download_dir, f'item_{i}_{uuid.uuid4().hex[:8]}')
            os.makedirs(item_download_dir, exist_ok=True)
            driver.execute_cdp_cmd('Page.setDownloadBehavior', {'behavior': 'allow', 'downloadPath': item_download_dir})
            save_result = _view_and_save(driver, item, item_download_dir)
            print(f'[{i + 1}번째 다운로드 결과]', save_result, flush=True)
            results[i] = dict(results[i], ok=bool(save_result.get('ok')),
                               file_path=save_result.get('file_path', ''),
                               message=save_result.get('message', ''),
                               pending_filing=save_result.get('pending_filing', False))

        print('[진행] 일괄발급 완료', flush=True)
        return {'ok': True, 'message': '', 'user_cancelled': False, 'results': results}

    except (NoSuchWindowException, InvalidSessionIdException):
        # [issue_real_estate_register()와 동일한 이유] 담당자가 자동화 창을 완료 전에 직접 닫은
        # 경우 — 오류로그에 남기지 않고 정상 취소로 구분한다.
        print('[진행] 사용자가 자동화 창을 직접 닫음 — 정상 취소로 처리', flush=True)
        return {'ok': False, 'message': USER_CLOSED_WINDOW_MESSAGE, 'user_cancelled': True, 'results': results}
    except Exception as e:
        print(f'[오류] issue_real_estate_registers_bulk 중 예외 발생: {type(e).__name__}: {e}', flush=True)
        failure_message = f'자동화 중 오류({type(e).__name__}, 위치={_exception_location(e) or "확인불가"}): {e} | {_diag_snapshot(driver)}'  # 위치: 위 단건 발급의 같은 줄 주석 참고(2026-11-28)
        failed = {'ok': False, 'message': failure_message, 'user_cancelled': False, 'results': results}
        failed_result_holder['result'] = failed
        return failed
    finally:
        # [issue_real_estate_register()와 동일] 실패했는데 사람이 스스로 창을 닫은 경우가 아니면,
        # 사유를 알림창으로 띄우고 창을 열어둔다 — 담당자가 왜 멈췄는지 그 자리에서 바로 읽을 수
        # 있게 하기 위함(2026-10-14: 'headless' 옵션 제거로 항상 적용).
        if failure_message:
            _alert_failure_and_keep_window_open(driver, failure_message)
            close_when_done = False
            if 'result' in failed_result_holder:
                failed_result_holder['result']['driver_left_open'] = driver  # [2026-11-29] 호출부가 실패 보고 뒤 창을 붙들게 한다(단건과 같은 이유)
        if close_when_done:
            try:
                driver.quit()
            except Exception:
                pass


if __name__ == '__main__':
    # [2026-09-28 재작성 — issue_real_estate_registers_bulk() 신설로 정리] 예전엔 1~5단계 로직이
    # 전부 이 블록 안에 직접 풀려 있었다(단계별로 구현하며 실측 검증하던 시절의 흔적) — 검증이
    # 끝난 지금은 그 로직을 재사용 함수로 옮겼으므로(로직 변경 없음), 이 블록은 그 함수를 호출하는
    # 얇은 테스트 하네스로 줄었다. local_helper를 거치지 않고 이 파일을 직접 실행하면 된다(예:
    # VSCode 실행) — 계정정보 조회·NAS 이동은 local_helper/main.py가 실제로 하는 역할을 그대로
    # 흉내 낸다(아래 import 이유는 issue_real_estate_registers_bulk() 신설 시점 주석과 동일).
    _local_helper_dir = os.path.normpath(os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Atomprojected', 'obangtest', 'local_helper'))
    if _local_helper_dir not in sys.path:
        sys.path.append(_local_helper_dir)
    import main as local_helper_main

    # 값은 core/lib/lib_document_issue.php::getIrosIssuePayload()로 직접 조회해 확인한 실제 payload
    # 그대로다(2026-09-28, 본섭 스크래치 조회) — 재테스트할 땐 오늘 이미 결제한 매물(중복결제 위험)이
    # 아닌 새 매물번호로 바꿔서 확인할 것.
    test_properties = [
        {  # 오부사 644957 — 전라북도 완주군 봉동읍 제내리 산37-11, 토지
            'property_category': '토지',
            'location_search': {'sido': '전라북도', 'sigungu': '완주군', 'dong_or_li': '제내리', 'jibun': '산37-11', 'building_dong_no': '', 'room_no': ''},
            'register_record_type': '말소사항포함',
            'search_address': '전라북도 완주군 봉동읍 제내리 산37-11',
            'save': {'folder_parts': ['전라북도', '완주군', '봉동읍', '제내리', '산37-11', '공적장부'],
                     'filename': '20260928_등기부등본_토지_봉동읍제내리산37-11.pdf'},
        },
        {  # 오부사 237142 — 경기도 오산시 궐동 611-6, 집합건물(104호)
            'property_category': '집합건물',
            'location_search': {'sido': '경기도', 'sigungu': '오산시', 'dong_or_li': '궐동', 'jibun': '611-6', 'building_dong_no': '', 'room_no': '104'},
            'register_record_type': '말소사항포함',
            'road_search': {'sido': '경기도', 'sigungu': '오산시', 'road_name': '대호로', 'road_building_no': '135', 'building_dong_no': '', 'room_no': '104'},
            'search_address': '경기도 오산시 궐동 611-6 에스아이프라자 104호',
            'save': {'folder_parts': ['경기도', '오산시', '궐동', '611-6', '에스아이프라자', '1층', '104호', '공적장부'],
                     'filename': '20260928_등기부등본_집합건물_궐동611-6 에스아이프라자 104호.pdf'},
        },
    ]

    # 계정정보(선불전자지급수단 포함) 조회 — local_helper/main.py::_fetch_iros_credentials()와 동일.
    # issue_real_estate_registers_bulk()는 credentials를 파라미터로만 받고(경계 원칙 — 위 함수
    # docstring 참고) 직접 조회하지 않으므로, 실제 운영에서 local_helper가 먼저 조회해 넘기는 것과
    # 같은 순서를 이 테스트 블록도 그대로 따른다.
    IROS_SERVICE_TOKEN = '51b5f2f355a2e3958e6d5e9a744ab00b53cd181c3a9864ac'
    IROS_STARTED_FROM = 'https://obangkr.cafe24.com'
    body = urllib.parse.urlencode({'fn': 'getirosservicecredentials', 'service_token': IROS_SERVICE_TOKEN}).encode('utf-8')
    req = urllib.request.Request(f'{IROS_STARTED_FROM}/api/get_api_lib.php', data=body, method='POST')
    with urllib.request.urlopen(req, timeout=10) as resp:
        parsed = json.loads(resp.read().decode('utf-8'))
    if not parsed.get('ok'):
        print(f'[오류] 등기소 계정정보 조회 실패: {parsed.get("message", "")}', flush=True)
        raise SystemExit(1)
    iros_credentials = parsed.get('data') or {}
    print('[진행] 계정정보 조회 완료(값은 로그에 남기지 않음)', flush=True)

    bulk_result = issue_real_estate_registers_bulk(
        test_properties, iros_credentials,
        options={'close_when_done': False},
    )
    print('[전체 결과]', {'ok': bulk_result.get('ok'), 'message': bulk_result.get('message')})

    for i, (test_payload, item_result) in enumerate(zip(test_properties, bulk_result.get('results') or []), start=1):
        print(f'[{i}번째 결과]', item_result)
        if not item_result.get('ok') or not item_result.get('file_path'):
            continue
        save = test_payload.get('save') or {}
        moved = local_helper_main.handle_move_file({
            'source_path': item_result['file_path'],
            'folder_parts': save.get('folder_parts') or [],
            'filename': save.get('filename') or os.path.basename(item_result['file_path']),
        })
        print(f'[{i}번째 NAS 이동 결과]', moved, flush=True)

    print('[진행] 전체 완료 — 위 "NAS 이동 결과"의 full_path에서 각 파일을 확인해주세요.', flush=True)
    input('확인했으면 Enter를 눌러 브라우저를 닫으세요...')
