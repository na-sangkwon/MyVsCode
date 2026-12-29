# fileName: util/property_utils.py
import os
import re
import json
import traceback
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
import time
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import messagebox
import pymysql

def 로그저장(log_target, log_item, log_value, admin_id):
    """
    [소장님 설계 원칙 반영 - 범용 시스템 로그 적재 엔진]
    특정 플랫폼이나 비즈니스 로직에 절대 종속되지 않는 순수 유틸리티 함수입니다.
    log_target(client, request, object, system 등) 종류와 관계없이, 던져주는 값 그대로
    pr_log 테이블의 표준 6대 컬럼에 1:1 대입하여 영구 적재합니다.
    """
    # 호출된 시점의 날짜와 시간을 실시간으로 마스킹 수집
    current_date = datetime.now().strftime("%Y-%m-%d")
    current_time = datetime.now().strftime("%H:%M:%S")
    conn = None
    
    try:
        conn = pymysql.connect(
            host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8'
        )
        cursor = conn.cursor()
        
        # 🎯 소장님 데이터베이스 pr_log 테이블의 표준 구조와 1:1 자석 매칭 쿼리
        insert_query = """
            INSERT INTO pr_log (
                log_target, log_item, log_value, admin_id, log_wdate, log_wtime
            ) VALUES (%s, %s, %s, %s, %s, %s)
        """
        
        cursor.execute(insert_query, (
            str(log_target),     # 2. 출처 대상 (예: client, request, object, system 등)
            str(log_item),       # 3. 로그 대상 식별 ID/코드 (예: 매물 고유번호)
            str(log_value),      # 4. 저장할 순수 알맹이 기록 내용 (Text)
            str(admin_id),       # 5. 작업을 수행한 사용자 고유 ID
            current_date,        # 6. log_wdate (자동 생성 날짜)
            current_time         # 7. log_wtime (자동 생성 시간)
        ))
        
        conn.commit()
        print(f"   [💾 범용 로그 적재 완수] [{log_target} ➡️ {log_item}] 히스토리가 pr_log 테이블에 기록되었습니다.")
        return True
        
    except Exception as db_err:
        if conn:
            conn.rollback()
        print(f"   [❌ 범용 로그 적재 실패] 데이터베이스 쿼리 크래시 원인 ➡️ {db_err}")
        return False
        
    finally:
        if conn:
            conn.close()

# =====================================================================================================
# 삭제 매물 처리 공용 판정 (오방·당근·오부사 공통) — 2026-11-03 신규, 사용자 승낙
#
# 프로중개인에서 삭제한 매물은 각 사이트에서도 삭제한다(복구는 고려하지 않음 — 원본은 프로중개인에 있다).
# 삭제는 되돌릴 수 없으므로 "총 몇 건까지"라는 총량 상한이 아니라, 지우는 매물마다 아래 4가지 증거를 갖춘
# 경우에만 실행한다(사용자 지적: 총량 상한은 사후 땜질이라 근본 기준이 아니다):
#   ① 대상 사실  — DB에서 의뢰 삭제(request_del='Y')와 매물 삭제(object_del='Y')가 모두 기록돼 있고, 삭제 시각이
#                   설정 기간 안(수동 전체 스캔은 기간 제한 없음)                          → 삭제대상_후보_조회
#   ② 동일 매물 증명 — 사이트 매물 주소가 DB 매물 주소와 일치(동·지번, 양쪽에 호실이 있으면 호실까지)  → 삭제용_주소_일치_판정
#   ③ 번호 단독 소유 — 그 사이트 번호(오방코드·당근 광고번호·오부사 번호)를 가진 활성 매물이 DB에 없다  → 삭제_직전_재확인
#   ④ 직전 재확인 → 삭제 → 사후 검증 → 기록 — 삭제 직전에 ①③을 DB에서 다시 확인하고, 삭제 후 사이트에서
#                   사라졌는지 확인하며, 지운 매물 정보를 pr_log에 남긴다(복구용이 아니라 추적용)     → 삭제_기록_남기기
# 사이트별 실제 삭제 동작과 사후 검증은 각 워커(obang_worker.py / carrot_worker.py / obs_worker.py)가 한다.
# ⚠ 오부사의 주소 확인(obs_worker.py::주소_일치_여부)과 같은 동·지번 판정을 따로 들고 있다 — 동·지번 해석
#   규칙(_삭제_지번 패턴)을 고치면 그쪽도 맞출 것.
# =====================================================================================================
# DB 접속 정보는 이 함수들 안에 적지 않는다(새 코드에 자격증명을 하드코딩하지 않는 원칙) — 호출하는 쪽이 이미 가진 연결 방식을
# "연결 생성 함수"(인자 없이 부르면 pymysql 연결을 돌려주는 함수)로 넘겨준다: 오부사 워커는 self._DB연결, 오방·당근 워커는
# auto.py::obang_data가 기존 연결에서 만들어 obangData['DB연결']로 넘긴다.
_삭제_지번 = r'산?\d+(?:-\d+)?'
_삭제_동지번_패턴 = re.compile(rf'([가-힣0-9]+(?:동|리|가))\s*({_삭제_지번}(?:\s*,\s*{_삭제_지번})*)')
_삭제_호실_패턴 = re.compile(r'(\d+)\s*호')


def 오부사번호_조회식(커서, 별칭='o'):
    """
    SQL에서 오부사 매물번호를 읽는 식을 돌려준다(없으면 빈 문자열).
    [2026-12-28] 관리번호(object_code_new)와 오부사 번호(object_code_obs)가 나뉘었다. 칸이 아직 없는 DB에서는 예전 규칙(관리번호가
    5자리면 그 번호가 곧 오부사 번호)으로 읽어, 이 코드가 DB보다 먼저 배포돼도 처리 대상이 달라지지 않는다.
    ⚠ 웹의 core/lib/lib_external_ad.php::objectCodeObsValueSql()과 같은 규칙이다 — 하나를 고치면 다른 쪽도 맞출 것.
    커서 종류(튜플/딕셔너리)와 무관하게 쓰도록 조회 결과의 행 유무만 본다.
    """
    커서.execute("SHOW COLUMNS FROM pr_object LIKE 'object_code_obs'")
    if 커서.fetchone():
        return f"{별칭}.object_code_obs"
    return f"(CASE WHEN CHAR_LENGTH({별칭}.object_code_new) = 5 THEN {별칭}.object_code_new ELSE '' END)"


def 삭제대상_후보_조회(연결생성, 시작일=None, 종료일=None):
    """
    [삭제 허용 조건 ①] DB에서 삭제된 매물 후보를 찾는다 — 의뢰와 매물이 모두 삭제 상태(request_del='Y', object_del='Y')이고
    삭제 시각(pr_request.request_udate)이 [시작일, 종료일] 안인 것. 시작일이 None이면 기간 제한 없이 전체(수동 전체 스캔용).
    삭제 시각을 request_udate로 보는 근거: 프로중개인의 주요 삭제 경로(lib_client.php, lib_request.php 2곳)는 의뢰를 삭제하며
    request_udate를 삭제 시각으로 갱신한다(코드 확인). 기간 만료 의뢰를 지우는 자동삭제(deleteRequestsAutomatically)도 2026-12-28 수정부터
    날짜를 남긴다 — 그 수정이 서버에 반영되기 전에 자동삭제된 건은 수동 전체 스캔으로만 잡힌다.
    :return: [{'object_code_new','object_code_obang','object_address','request_code','request_udate'}]
    """
    sql = """SELECT o.object_code_new, o.object_code_obang, o.object_address, o.request_code, p.request_udate
             FROM pr_object o JOIN pr_request p ON p.request_code = o.request_code
             WHERE o.object_del = 'Y' AND p.request_del = 'Y'"""
    인자 = []
    if 시작일 is not None:
        sql += " AND p.request_udate BETWEEN %s AND %s"
        인자 += [시작일, 종료일 or datetime.now().date()]
    conn = 연결생성()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(sql, 인자)
        return cur.fetchall()
    finally:
        conn.close()


def 삭제_직전_재확인(연결생성, 사이트, 외부번호, object_code_new):
    """
    [삭제 허용 조건 ①③ 재확인] 삭제 직전에 DB를 다시 읽어, 후보를 뽑은 뒤 그 사이에 복구되거나(①) 같은 번호를 쓰는 활성
    매물이 있는지(③) 확인한다. 사이트는 '오방' | '당근' | '오부사'. :return: (허용 여부, 불허 사유)
    """
    외부번호 = str(외부번호 or '').strip()
    if not 외부번호:
        return False, '사이트 번호가 비어 있음'
    conn = 연결생성()
    try:
        cur = conn.cursor()
        cur.execute("""SELECT o.object_del, p.request_del FROM pr_object o JOIN pr_request p ON p.request_code = o.request_code
                       WHERE o.object_code_new = %s""", (str(object_code_new),))
        행 = cur.fetchone()
        if not 행 or 행[0] != 'Y' or 행[1] != 'Y':
            return False, '직전 재확인에서 DB의 의뢰·매물 삭제 상태가 확인되지 않음(복구됐거나 삭제 기록이 한쪽뿐)'
        if 사이트 == '오방':
            cur.execute("SELECT COUNT(*) FROM pr_object WHERE object_code_obang = %s AND object_del = 'N'", (외부번호,))
        elif 사이트 == '당근':
            cur.execute("""SELECT COUNT(*) FROM pr_externalad a JOIN pr_object o ON o.object_code_new = a.object_code_new
                           WHERE a.ad_site = '당근' AND a.ad_code = %s AND a.ad_del = 'N' AND o.object_del = 'N'""", (외부번호,))
        elif 사이트 == '오부사':
            # 지우려는 매물에 지금도 그 오부사 번호가 적혀 있어야 하고(그 사이 연결이 바뀌었으면 지울 근거가 없다), 그 번호의 활성
            # 매물이 있으면 다른 매물이다.
            오부사번호식 = 오부사번호_조회식(cur)
            cur.execute(f"SELECT COUNT(*) FROM pr_object o WHERE o.object_code_new = %s AND {오부사번호식} = %s", (str(object_code_new), 외부번호))
            if len(외부번호) != 5 or cur.fetchone()[0] == 0:
                return False, '오부사 번호 규칙(5자리, 삭제된 매물에 적힌 오부사 번호와 동일)에 맞지 않음'
            cur.execute(f"SELECT COUNT(*) FROM pr_object o WHERE {오부사번호식} = %s AND o.object_del = 'N'", (외부번호,))
        else:
            return False, f"알 수 없는 사이트 '{사이트}'"
        if cur.fetchone()[0] > 0:
            return False, f"{사이트} 번호 {외부번호}를 쓰는 활성 매물이 DB에 있음(번호 충돌 위험)"
        return True, ''
    finally:
        conn.close()


def 삭제용_주소_일치_판정(db주소, 사이트주소):
    """
    [삭제 허용 조건 ②] 사이트 매물이 DB의 삭제된 그 매물과 같은지 주소로 증명한다. 같은 동이고 지번이 하나라도 겹쳐야 하고
    (여러 필지 묶음 주소 대응), 양쪽 주소에 호실(예: '304호')이 모두 있으면 호실도 같아야 한다 — 같은 번지의 다른 호실을
    지우는 사고를 막기 위함. 한쪽에만 호실이 있으면(오부사 목록은 호실을 안 보여준다) 호실은 비교하지 않는다.
    :return: (일치 여부, 불일치 사유)
    """
    def 동지번(주소):
        m = _삭제_동지번_패턴.search(주소 or '')
        return (m.group(1), {x.strip() for x in m.group(2).split(',')}) if m else None
    db, site = 동지번(db주소), 동지번(사이트주소)
    if not db or not site:
        return False, f"주소에서 동·지번을 못 읽음(DB:{db주소!r} / 사이트:{사이트주소!r})"
    if db[0] != site[0] or not (db[1] & site[1]):
        return False, f"동·지번 불일치(DB:{db주소!r} / 사이트:{사이트주소!r})"
    db호, site호 = set(_삭제_호실_패턴.findall(db주소 or '')), set(_삭제_호실_패턴.findall(사이트주소 or ''))
    if db호 and site호 and not (db호 & site호):
        return False, f"호실 불일치(DB:{sorted(db호)} / 사이트:{sorted(site호)})"
    return True, ''


def 삭제_허용_판정(연결생성, 사이트, 외부번호, object_code_new, db주소, 사이트주소):
    """
    삭제 직전에 부르는 최종 판정 — ②(동일 매물 증명)와 ①③ 재확인(DB 직전 재확인)을 모두 통과해야 True.
    연결생성이 없으면(DB를 다시 확인할 수단이 없으면) 허용하지 않는다 — 증거 없이 지우지 않는다.
    :return: (허용 여부, 불허 사유)
    """
    if 연결생성 is None:
        return False, 'DB 연결 수단이 없어 직전 재확인을 할 수 없음'
    ok, 사유 = 삭제용_주소_일치_판정(db주소, 사이트주소)
    if not ok:
        return False, 사유
    return 삭제_직전_재확인(연결생성, 사이트, 외부번호, object_code_new)


def 삭제_기록_남기기(사이트, 외부번호, object_code_new, 사이트주소, 사이트가격, 단계, 사유=''):
    """
    [삭제 허용 조건 ④의 기록] 무엇을 지웠는지(또는 왜 못 지웠는지) pr_log에 남긴다 — 복구용이 아니라 추적용.
    단계: '삭제전'(삭제 직전 사이트 매물 정보) | '삭제완료' | '삭제실패' | '삭제보류'. 기록 실패는 본작업을 막지 않는다.
    """
    try:
        로그저장(
            log_target=str(object_code_new),
            log_item='삭제처리기록',
            log_value=json.dumps({'사이트': 사이트, '번호': str(외부번호), '단계': 단계, '사이트주소': 사이트주소,
                                  '사이트가격': 사이트가격, '사유': 사유}, ensure_ascii=False),
            admin_id='SYSTEM'
        )
    except Exception as 오류:
        print(f"   [⚠️ 삭제기록 실패 - {사이트} {외부번호}] {오류}")


# =====================================================================================================
# [2026-11-08] 거래완료·삭제 처리 기간의 "따라잡기" + 사람이 직접 고쳐야 할 매물의 담당자 알림
#
# 거래완료 비공개·삭제는 "설정 기간(기본 어제~오늘) 안에 바뀐 건"만 매일 처리한다. 그런데 자동업데이트가 며칠 빠지거나 매물 하나가
# 처리에 실패하면 그 건은 기간 밖으로 밀려 영영 안 잡혔다(당근 833272 등). 그래서 마지막으로 "거래완료·삭제를 한 건도 실패 없이 마친
# 실행일"을 pr_config에 저장해 두고, 다음 실행은 [그 날짜 ~ 오늘]을 처리 기간으로 삼는다 — 평소엔 어제~오늘이라 예전과 같고, 빠지거나
# 실패한 날이 있으면 그날부터 따라잡는다(처리 대상을 찾는 기준은 그대로 "상태가 바뀐 시기"라 매번 전체를 훑지 않는다).
# 검토했다가 버린 방법: 거래완료된 광고를 날짜 없이 매번 전부 조회 — 당근은 거래완료 광고가 하루 1.3건꼴로 쌓이고(삭제 처리 0건)
# 건당 약 2.7초라 시간이 계속 늘어난다.
# =====================================================================================================
_거래완료_처리_기준일_키 = ('auto_update', 'closure_last_clean_date')
_거래완료_처리_최대_거슬러올라갈_일수 = 30   # 설정이 지워지는 등 이상 상황에서 기간이 한없이 늘어나지 않게 하는 상한


def 거래완료_처리_시작일_계산(연결, 오늘, 기본_기준일수):
    """
    거래완료·삭제 처리 기간의 시작일을 정한다 = min(오늘 - 기본_기준일수, 마지막으로 실패 없이 마친 실행일). 저장된 값이 없거나
    못 읽으면 기본값을 쓴다. 상한(30일)을 넘으면 상한으로 자른다.
    :param 연결: 열려 있는 pymysql 연결(pr_config 읽기용)
    :return: (시작일, 상한적용여부, 저장된_기준일 또는 None)
    """
    기본_시작일 = 오늘 - timedelta(days=기본_기준일수)
    저장값 = None
    try:
        커서 = 연결.cursor()
        커서.execute("SELECT config_value FROM pr_config WHERE config_group=%s AND config_key=%s", _거래완료_처리_기준일_키)
        행 = 커서.fetchone()
        커서.close()
        if 행 and 행[0]:
            저장값 = datetime.strptime(str(행[0])[:10], '%Y-%m-%d').date()
    except Exception as 오류:
        print(f"   [⚠️ 처리 기준일 조회 실패 — 기본 기간 사용] {오류}")
    시작일 = min(기본_시작일, 저장값) if 저장값 else 기본_시작일
    상한 = 오늘 - timedelta(days=_거래완료_처리_최대_거슬러올라갈_일수)
    if 시작일 < 상한:
        return 상한, True, 저장값
    return 시작일, False, 저장값


def 거래완료_처리_기준일_저장(연결생성, 날짜):
    """ '이 날짜까지는 거래완료·삭제를 실패 없이 마쳤다'를 pr_config에 남긴다(없으면 새로 만들고 있으면 덮어쓴다). 실패는 본작업을 막지 않는다. """
    try:
        연결 = 연결생성()
        try:
            커서 = 연결.cursor()
            커서.execute("SELECT config_no FROM pr_config WHERE config_group=%s AND config_key=%s", _거래완료_처리_기준일_키)
            행 = 커서.fetchone()
            지금 = datetime.now()
            if 행:
                커서.execute("UPDATE pr_config SET config_value=%s, config_udate=%s, config_utime=%s WHERE config_no=%s",
                           (날짜.strftime('%Y-%m-%d'), 지금.strftime('%Y-%m-%d'), 지금.strftime('%H:%M:%S'), 행[0]))
            else:
                커서.execute("INSERT INTO pr_config (config_group, config_key, config_value, config_desc, config_udate, config_utime) VALUES (%s, %s, %s, %s, %s, %s)",
                           (_거래완료_처리_기준일_키[0], _거래완료_처리_기준일_키[1], 날짜.strftime('%Y-%m-%d'),
                            '거래완료·삭제 처리를 실패 없이 마친 마지막 실행일(다음 실행은 이 날짜부터 따라잡음)', 지금.strftime('%Y-%m-%d'), 지금.strftime('%H:%M:%S')))
            연결.commit()
            커서.close()
        finally:
            연결.close()
    except Exception as 오류:
        print(f"   [⚠️ 처리 기준일 저장 실패 — 다음 실행이 더 거슬러 올라가 다시 처리합니다] {오류}")


def 자동업데이트_담당자_알림_보내기(연결생성, 서비스토큰, 조치목록, 오방센터_알림=None, 서버주소='obangkr.cafe24.com'):
    """
    사람이 직접 고쳐야 하는 매물을 그 의뢰 담당자에게 알린다(기존 sendPushAlarm — 앱 푸시 + 알림함 — 를 부르는 서버 API 사용:
    api/get_api_lib.php 'sendautoupdatealarm'). 알림 문구는 "어떤 매물인지(사이트·번호·주소) / 무엇이 문제인지 / 어디를 고칠지".
    받는 사람은 의뢰 담당자(pr_request.admin_id) — 오방·오부사는 광고 행이 없어 광고 등록자 정보가 없고, 광고 등록자는 의뢰 담당자와
    거의 같은 계정이라 의뢰 담당자 기준으로 통일했다. 담당자가 비었거나 '미지정'이면 오방센터 담당자 전원에게 보낸다.
    같은 매물·같은 제목 알림은 서버가 최근 2일 안이면 건너뛴다(처음 즉시, 해결 안 되면 3일마다).
    :param 조치목록: [{'사이트': '오방'|'당근'|'오부사', '외부번호', '구분', '사유', '조치'}]
    :param 오방센터_알림: (제목, 내용) — 주면 매물 알림과 별개로 오방센터 담당자 전원에게 한 건 보낸다(자동업데이트가 빠졌던 경우 등).
    알림 실패는 본작업(거래완료 비공개 등)을 막지 않는다. 시험할 때 실제 담당자에게 가지 않게 하려면 환경변수
    AUTOUPDATE_ALARM_ONLY_TO=관리자아이디 를 주면 모든 알림이 그 사람에게만 간다. 서버주소는 시험용(테섭) 외엔 기본값(본섭)을 쓴다.
    :return: {'보냄','중복','실패','대상수'}
    """
    import urllib.request, urllib.parse
    결과 = {'보냄': 0, '중복': 0, '실패': 0, '대상수': len(조치목록 or [])}
    if not 조치목록 and not 오방센터_알림:
        return 결과
    시험_수신자 = os.environ.get('AUTOUPDATE_ALARM_ONLY_TO', '').strip()

    def 보내기(관리자, 의뢰코드, 제목, 내용):
        if 시험_수신자:
            관리자 = 시험_수신자
        본문 = urllib.parse.urlencode({'fn': 'sendautoupdatealarm', 'service_token': 서비스토큰, 'admin_id': 관리자,
                                     'related_code': 의뢰코드 or '', 'title': 제목, 'content': 내용}).encode('utf-8')
        try:
            요청 = urllib.request.Request(f'https://{서버주소}/api/get_api_lib.php', data=본문, method='POST')
            with urllib.request.urlopen(요청, timeout=30) as 응답:
                값 = json.loads(응답.read().decode('utf-8'))
            if not 값.get('ok'):
                결과['실패'] += 1
            elif (값.get('data') or {}).get('sent'):
                결과['보냄'] += 1
            else:
                결과['중복'] += 1
        except Exception as 오류:
            결과['실패'] += 1
            print(f"   [⚠️ 담당자 알림 전송 실패 - {관리자}] {type(오류).__name__}: {str(오류)[:150]}")

    try:
        연결 = 연결생성()
    except Exception as 오류:
        print(f"   [⚠️ 담당자 알림 건너뜀 — DB 연결 실패] {오류}")
        결과['실패'] += 결과['대상수']
        return 결과
    try:
        커서 = 연결.cursor()
        커서.execute("SELECT admin_id FROM pr_admin WHERE admin_del='N' AND admin_part='오방센터'")
        오방센터_목록 = [행[0] for 행 in 커서.fetchall()]
        조회문 = {
            '오방': ("SELECT o.object_code_new, o.request_code, o.object_address, r.admin_id FROM pr_object o "
                    "LEFT JOIN pr_request r ON r.request_code=o.request_code WHERE o.object_code_obang=%s AND o.object_del='N' "
                    "ORDER BY o.object_udate DESC LIMIT 1"),
            '당근': ("SELECT o.object_code_new, o.request_code, o.object_address, r.admin_id FROM pr_externalad a "
                    "JOIN pr_object o ON o.object_code_new=a.object_code_new LEFT JOIN pr_request r ON r.request_code=o.request_code "
                    "WHERE a.ad_site='당근' AND a.ad_code=%s ORDER BY a.ad_no DESC LIMIT 1"),
            '오부사': ("SELECT o.object_code_new, o.request_code, o.object_address, r.admin_id FROM pr_object o "
                     f"LEFT JOIN pr_request r ON r.request_code=o.request_code WHERE {오부사번호_조회식(커서)}=%s AND o.object_del='N' LIMIT 1"),
        }
        for 항목 in (조치목록 or []):
            try:
                커서.execute(조회문[항목['사이트']], (항목['외부번호'],))
                행 = 커서.fetchone()
                새홈번호, 의뢰코드, 주소, 담당자 = (행 if 행 else ('', '', '', ''))
                수신자들 = [담당자] if 담당자 and 담당자 != '미지정' else 오방센터_목록
                제목 = f"{항목['사이트']} 확인 필요 · {항목['외부번호']}"
                내용 = f"{(주소 or '주소 미확인')} — {항목['사유']}. {항목['조치']}"
                for 수신자 in 수신자들:
                    보내기(수신자, 의뢰코드, 제목, 내용)
            except Exception as 오류:
                결과['실패'] += 1
                print(f"   [⚠️ 담당자 알림 준비 실패 - {항목.get('사이트')} {항목.get('외부번호')}] {오류}")
        if 오방센터_알림:
            for 수신자 in 오방센터_목록:
                보내기(수신자, '', 오방센터_알림[0], 오방센터_알림[1])
        커서.close()
    finally:
        연결.close()
    return 결과


def 최상단알림창(notice_text, title="알림"):
    """
    [소장님 기획 반영] 크롬 뒤로 숨지 않는 최상단 강제고정형 일반 안내창입니다.
    터미널 콘솔창에 알림 문구를 동시에 출력해 주는 편의 기능이 내장되어 있습니다.
    """
    print(f"\nℹ️  [시스템 알림] {notice_text}\n")
    
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)   # 🚀 최상단 레이어 강제 고정
    messagebox.showinfo(title, notice_text)
    root.destroy()                      # 메모리 청소
    return True

def 최상단에러창(error_text, title="🚨 에러 발생"):
    """
    [소장님 기획 반영] 매크로 구동 중 치명적 예외/오류 발생 시 작동하는 강제 고정 경고창입니다.
    터미널 콘솔창에 빨간 엑스박스 표식과 함께 에러 원인을 동시 리포팅합니다.
    """
    print(f"\n❌ [시스템 에러] {error_text}\n")
    
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        messagebox.showerror(title, error_text)
        root.destroy()
    except:
        # 시스템 GUI 환경 크래시 발생을 대비한 2중 백업 가드레일 기동
        import pyautogui
        pyautogui.alert(text=error_text, title=title)
    return False

def 최상단_예아니오_창(question_text, title="확인"):
    """
    [소장님 천재적 기획 반영] 질문 문구만 매개변수로 던져주면 크롬 뒤로 숨지 않는 
    최상단 예/아니오 창을 띄우고, 사용자의 최종 선택 결과(True / False)를 반환하는 범용 헬퍼 함수
    """
    
    root = tk.Tk()
    root.withdraw()                     # 빈 주창 숨김
    root.attributes("-topmost", True)   # 🚀 화면 최상단 레이어 강제 고정
    
    # 사용자가 [예]를 누르면 True, [아니오]를 누르면 False가 담깁니다.
    result = messagebox.askyesno(title, question_text)
    
    root.destroy()                      # 메모리 청소 및 팝업 폐쇄
    return result

def 공용에러_실시간_더블리포터(error_title, error_message):
    """
    [신설] 에러 발생 시 콘솔창 출력과 최상단 강제 고정 팝업 알림을 동시에 수행하는 엔진
    """
    # 1. 콘솔창 에러 로그 출력
    print(f"\n❌ {error_message}\n")
    
    # 2. 윈도우 최상단 레이어 강제 고정 팝업 알림창 기동
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        messagebox.showerror(error_title, error_message)
        root.destroy()
    except:
        # 혹시 모를 GUI 크래시 발생 시 pyautogui로 2중 백업 방어
        import pyautogui
        pyautogui.alert(text=error_message, title=error_title)


def 건축법상건축물용도로변환(building_purpose, area_private, debug='false'):
    """
    대한민국 건축법 및 중개 실무 기준에 맞추어 대장상 건축물용도를 정제하는 공용 함수
    :param building_purpose: DB에서 가져온 대장상 용도 원본 (문자열)
    :param area_private: 매물의 전용면적 (숫자 또는 문자열)
    :param debug: 디버깅 로그 출력 여부 ('true' 또는 True 입력 시 터미널 관제 모드 가동)
    :return: 정제된 건축물용도 명칭 (매칭 실패 시 None 반환)
    """
    # 🚀 [치료 핵심] 문자열 'true', 'True' 및 순수 Boolean True까지 모두 안전하게 판독하는 스위치
    is_debug = (debug is True or str(debug).lower() == 'true')

    if is_debug:
        print(f"\n   [🔎 건축물용도변환 디버그 시작] 원본 용도문자: '{building_purpose}' | 입력 면적: '{area_private}'")

    if not building_purpose:
        if is_debug:
            print("   [⚠️ 디버그] 원본 건축물 용도 데이터가 비어있어 즉시 None을 반환하고 스킵합니다.")
        return None

    # 1. 전용면적 데이터를 연산 가능한 float 타입으로 안전하게 변환
    try:
        target_area = float(area_private) if area_private else 0.0
    except:
        target_area = 0.0

    if is_debug:
        print(f"   [🔎 디버그 - 1단계] 전용면적 연산용 float 변환 완료 ➡️ {target_area}㎡")

    # 2. 텍스트 정제 및 구분자 분리 (공백 제거 후 특수문자 및 괄호 기준으로 조각냄)
    raw_purpose = str(building_purpose).replace(" ", "")
    parts = re.split(r'[./,|+~()\s]', raw_purpose)
    parts = [p.strip() for p in parts if p.strip()]

    if is_debug:
        print(f"   [🔎 디버그 - 2단계] 공백 제거 및 특수문자 기준 토큰 분리 파싱 결과 ➡️ {parts}")

    mapped_purpose = None

    # 3. 🎯 [건축법 시행령 별표1 기준] 면적에 따라 법적 용도가 갈리는 핵심 키워드 선행 판별
    for part in parts:
        if "사무" in part or "오피스" in part:
            mapped_purpose = "업무시설" if target_area >= 500 else "제2종 근린생활시설"
            if is_debug:
                print(f"   [🎯 면적 분기 매칭 - 3단계] '사무/오피스' 계열 키워드 [{part}] 포획!")
                print(f"      👉 판정 근거: 현재 면적 {target_area}㎡ (500㎡ 미만이므로 [제2종 근린생활시설] 적용)")
            break
        elif "카페" in part or "커피" in part or "휴게" in part:
            mapped_purpose = "제2종 근린생활시설" if target_area >= 300 else "제1종 근린생활시설"
            if is_debug:
                print(f"   [🎯 면적 분기 매칭 - 3단계] '카페/커피/휴게' 계열 키워드 [{part}] 포획!")
                print(f"      👉 판정 근거: 현재 면적 {target_area}㎡ ({'300㎡ 이상이므로 [제2종]' if target_area >= 300 else '300㎡ 미만이므로 [제1종]'} 근린생활시설 적용)")
            break

    # 4. 1:N 마스터 매핑 사전 구동 (기존 네이버/당근 사전의 키워드를 완벽하게 통합)
    if not mapped_purpose:
        if is_debug:
            print("   [🔎 디버그] 3단계 면적 우선순위 조건 통과 ➡️ 4단계 마스터 매핑 사전 전수 스캔 시동")
            
        keyword_mapping = {
            "제1종 근린생활시설": ["소매", "마트", "근린", "의원", "미용", "소형매장", "근린생활시설", "소매점", "제1종근린생활시설"],
            "제2종 근린생활시설": ["식당", "음식", "일반음식", "주점", "학원", "체육", "독서실", "제2종근린생활시설"],
            "판매시설": ["판매", "백화점", "쇼핑", "아울렛"],
            "공장": ["제조", "공장", "작업장", "정비공장", "제조업소"],
            "창고시설": ["창고", "물류", "보관소"],
            "공동주택": ["아파트", "빌라", "다세대", "연립", "다세대주택", "공동주택"],
            "단독주택": ["단독", "다가구", "전원주택", "다가구주택", "단독주택외"],
            "노유자(老幼者: 노인 및 어린이)시설": ["노유자", "노유자시설"],
            "위락시설": ["위락", "여관"],
            "교정(矯正) 및 군사 시설": ["교정", "군사", "교정군사시설"],
            "자동차 관련 시설": ["자동차", "자동차관련시설"],
        }
        
        for part in parts:
            for target_name, keywords in keyword_mapping.items():
                if any(kw in part for kw in keywords):
                    mapped_purpose = target_name
                    if is_debug:
                        print(f"   [✅ 사전 매핑 성공 - 4단계] 단어 [{part}] 내 키워드 매칭 성공 ➡️ 최종 용도: [{mapped_purpose}]")
                    break
            if mapped_purpose:
                break

    if is_debug:
        final_display = f"[{mapped_purpose}]" if mapped_purpose else "None (매칭 실패)"
        print(f"   [🏁 용도변환 디버그 종료] 변환 필터 파이프라인 최종 출력값 ➡️ {final_display}\n")

    return mapped_purpose

def 만원단위숫자금액을한글금액으로(amount_man):

    if amount_man is None or str(amount_man).strip() in ["", "0", "None"]:
        return ""

    try:
        val = int(re.sub(r'\D', '', str(amount_man)))
    except:
        return str(amount_man)

    if val == 0:
        return "0"

    eok = val // 10000
    man = val % 10000

    result = ""

    if eok > 0:
        result += f"{eok}억"

    if man > 0:
        result += f"{man}만"

    return result


def 확인창클릭(driver, 선택='확인', timeout=1, unattended=False):
    """
    브라우저 자바스크립트 기본 confirm 창 및 HTML 기반 크롬 커스텀 레이어 확인창을 교차 탐색하여 제어하는 범용 함수
    :param driver: Selenium WebDriver 객체
    :param 선택: '확인' 또는 '취소' (기본값 '확인')
    :param timeout: 동적 타겟 검속 제한 시간 (초). [2026-09-23 수정 — 사용자 요청] 기본값을
        3초→1초로 낮춤 — 실제 팝업/확인창은 뜬다면 클릭 직후 거의 즉시 나타나므로, 통상적인
        출현 시간에 맞춰 대기를 짧게 잡는다(기존 호출부는 대부분 이미 timeout=1을 직접 넘기고
        있어 실제 동작 변화는 없고, 인자를 생략하는 새 호출부의 기본 대기만 짧아진다).
    :param unattended: 나스 무인 실행 등 사람이 없는 경우 True — 실패 시 최상단알림창(사람 클릭 대기)
        대신 콘솔 로그로만 남기고 넘어간다. 기존 호출부(다른 프로젝트 포함)는 인자를 안 넘기면
        기존과 동일하게 동작한다.
    :return: 처리 성공 여부 (True / False)
    """
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.common.by import By
    import time

    # 1단계 대책: 브라우저 원초적 크롬 시스템 Alert/Confirm 팝업창 체크
    # [2026-09-23 수정 — 사용자 요청] 1.2초→0.5초로 단축 — 크롬 네이티브 Alert/Confirm은 뜬다면
    # 클릭 직후 브라우저가 직접 그리는 것이라 지연 없이 거의 즉시 나타난다. 통상적인 출현 시간
    # 대비 과했던 대기를 줄인다.
    try:
        시스템_알림창 = WebDriverWait(driver, 0.5).until(EC.alert_is_present())
        알림_텍스트 = 시스템_알림창.text.replace('\n', ' ')
        if 선택 == '확인':
            시스템_알림창.accept()
        else:
            시스템_알림창.dismiss()
        print(f"   [⚙️ 공용 유틸] 크롬 시스템 기본 확인창 탐지 성공 ➡️ [{선택}] 제어 완료 (문구: {알림_텍스트[:20]}...)")
        return True
    except:
        pass # 자바스크립트 Alert창이 아니라면 웹 페이지 커스텀 모달창 감시 모드로 바통 터치

    # 2단계 대책: 리액트 돔(DOM) 기반 커스텀 다이얼로그 레이어 모달창 저격
    try:
        # 사장님의 확장성을 고려해 '확인', '예', '동의', '끌어올리기' 등 범용 글자 매칭 구조 설계
        if 선택 == '확인':
            타겟_XPATH = "//div[@role='dialog' or @class='z-modal']//button[text()='확인' or text()='예' or text()='동의' or contains(., '확인')]"
        else:
            타겟_XPATH = "//div[@role='dialog' or @class='z-modal']//button[text()='취소' or text()='아니오' or text()='닫기' or contains(., '취소')]"
            
        버튼_요소 = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((By.XPATH, 타겟_XPATH))
        )
        
        # 일반 click()은 간혹 포커스 미스로 씹힐 수 있어 자바스크립트 직통 주입 클릭으로 확실하게 격파합니다.
        driver.execute_script("arguments[0].click();", 버튼_요소)
        print(f"   [⚙️ 공용 유틸] 웹 화면 커스텀 팝업 모달 상자 탐지 성공 ➡️ [{선택}] 버튼 강제 클릭 완수")
        time.sleep(0.5)
        return True
        
    except Exception as 오류:
        print(f"   [❌ 공용 유틸 에러] 최종 확인창 [{선택}] 제어 단추를 화면에서 찾지 못했습니다.")
        print(f"원인: {오류}")
        if not unattended:
            # 최상단알림창("292")  # [2026-09-23] "292"는 실제 안내문구가 아니라 방치된 자리표시 텍스트로 확인됨 —
            # 원인을 알 수 없는 채 사람이 데스크탑에서 무작정 [확인]을 눌러야 했던 문제. 아래로 교체.
            최상단알림창(f"확인창 [{선택}] 버튼을 화면에서 찾지 못했습니다.\n\n원인: {오류}")
        return False
    







#당근전용유틸
def 당근_조건부_동적대기(driver, 조건_xpath_목록, timeout=5):
    """
    [2026-09-23 추출 — 공용화, OBJECT_reg/daangn.py의 검증된 패턴 재사용]
    "일단 N초 무조건 대기(time.sleep)" 대신, 넘겨받은 XPath 후보들(OR로 묶임) 중 하나라도
    화면에 나타나면 즉시 통과하고, 끝내 하나도 안 나타나면 timeout초까지만 기다리고 넘어간다.
    당근은 리액트 SPA라 클릭/타이핑 직후 화면이 비동기로 다시 그려지는데, 고정 sleep은 실제
    갱신 소요시간과 무관하게 항상 그 시간을 통으로 쓰거나(갱신이 더 빠른 경우 낭비), 반대로
    응답이 늦으면 갱신 전 상태를 읽어버리는(모자란 경우) 위험이 있다.

    [출처] OBJECT_reg/daangn.py의 주소검색 팝업 대기 로직이 이미 "무조건 2초 대기"를 이 방식으로
    바꾼 전례가 있다(해당 코드는 검증된 채 잘 동작 중이라 그대로 두고 건드리지 않았다) — 이번에
    같은 문제를 겪은 당근매물번호_검색창_입력()이 그 동일한 뼈대를 공용 함수로 뽑아 재사용한다.
    앞으로 당근 쪽에서 같은 유형의 "타이핑/클릭 후 목록 갱신 대기"가 또 필요해지면 이 함수를
    재사용할 것 — 또 각자 고정 sleep으로 새로 만들지 말 것.

    :param 조건_xpath_목록: 하나라도 나타나면 통과할 XPath 문자열의 리스트(내부적으로 '|'로 묶어 OR 처리)
    :param timeout: 최대 대기 초
    :return: 조건이 실제로 나타나 통과했으면 True, 타임아웃으로 그냥 넘어갔으면 False
    """
    combined_xpath = " | ".join(조건_xpath_목록)
    try:
        WebDriverWait(driver, timeout).until(EC.presence_of_element_located((By.XPATH, combined_xpath)))
        return True
    except TimeoutException:
        print(f"   [⏳ 동적대기 초과] {timeout}초 내에 기대한 화면 변화가 감지되지 않아 그대로 진행합니다.")
        return False


def 당근매물번호_검색창_입력(driver, 매물번호):
    """
    당근마켓 메인 대시보드 화면에서 검색창에 매물번호를 정밀 입력하고 필터링하는 공용 함수
    """
    try:
        검색창_xpath = "//form//input[contains(@placeholder, '지번')]"
        검색창 = WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.XPATH, 검색창_xpath))
        )

        # [2026-09-23 디버깅 강화 — 원인 특정용] "element not interactable"가 실사용에서 자주
        # 재현되는 지점이다(이 검색 실패가 그 매물의 처리 전체를 연쇄로 어긋나게 만든다). 클릭
        # 자체가 막힌 건지, 클릭은 됐는데 그 사이 포커스가 다른 요소로 빠져 send_keys가 막힌
        # 건지를 구분하기 위해 상태를 남긴다. 진단 실패가 본작업을 막지 않도록 예외는 무시.
        try:
            rect = 검색창.rect
            중심_x = rect['x'] + rect['width'] / 2
            중심_y = rect['y'] + rect['height'] / 2
            그_지점의_최상단요소 = driver.execute_script(
                "return document.elementFromPoint(arguments[0], arguments[1]);", 중심_x, 중심_y
            )
            검색창이_최상단인지 = driver.execute_script(
                "return arguments[0] === arguments[1];", 검색창, 그_지점의_최상단요소
            )
            print(f"   [🔎 디버그] 검색창 클릭 전 진단: displayed={검색창.is_displayed()} "
                  f"enabled={검색창.is_enabled()} 검색창이_최상단인지={검색창이_최상단인지}")
        except Exception as 진단_오류:
            print(f"   [🔎 디버그] 검색창 클릭 전 진단 실패(무시하고 계속): {진단_오류}")

        # [2026-09-16 실사용 중 재현된 버그] 당근 대시보드에 새로 뜨는 프로모션 배너 이미지가
        # 검색창을 덮어서 네이티브 click()이 "element click intercepted"로 실패했다(실사용
        # 로그로 확인 — 배너 src가 .../performance-*.png). 이 파일 다른 곳(당근_끌어올리기_
        # 마스터_통합엔진 등)과 동일하게 JS 강제클릭으로 우회한다.
        try:
            검색창.click()
            print("   [🔎 디버그] 검색창: 네이티브 클릭 성공")
        except Exception as 네이티브클릭_오류:
            print(f"   [🔎 디버그] 검색창: 네이티브 클릭 실패({네이티브클릭_오류}) → JS 강제클릭으로 전환")
            driver.execute_script("arguments[0].click();", 검색창)

        try:
            검색창.send_keys(Keys.CONTROL + "a")
            검색창.send_keys(Keys.BACKSPACE)
            time.sleep(0.3)
            # 실시간 돔 반영을 위해 엔터 없이 값만 주입
            검색창.send_keys(str(매물번호))
        except Exception as 입력_오류:
            # [2026-09-23 디버깅 강화] send_keys가 "element not interactable"로 막히는 순간
            # 실제로 포커스가 어디 가있었는지(검색창 본인인지, 엉뚱한 다른 요소인지) 남긴다.
            try:
                활성_요소 = driver.execute_script(
                    "var e = document.activeElement; return e ? (e.tagName + '#' + e.id) : null;"
                )
            except Exception:
                활성_요소 = '(조회 실패)'
            print(f"   [🔎 디버그] 검색창 입력 실패: {입력_오류} | 현재 포커스 요소={활성_요소}")
            raise
        print(f"   [⚙️ 공용 유틸] 당근 검색창에 번호 [{매물번호}] 입력 및 필터링 완료")
        # [2026-09-23 수정 — 사용자 요청] 무조건 2초 고정대기 대신, 목록 행(row)에 이 매물번호가
        # 실제로 나타날 때까지만 기다린다(당근_조건부_동적대기). 갱신이 빠르면 더 빨리 다음 단계로
        # 넘어가고, 느려도 이전과 비슷한 수준(최대 3초)까지는 안전하게 기다린다. 검색 결과가 0건인
        # 매물번호(당근에 존재하지 않는 경우)는 이 조건이 끝내 안 맞아 타임아웃까지 기다리는데,
        # 이는 기존에도 호출자가 검색결과_목록개수_확인()으로 걸러내던 경우라 결과는 동일하다.
        당근_조건부_동적대기(
            driver,
            ["//div[contains(@class,'cursor-pointer') and contains(@class,'border-b')]"
             f"[contains(., '{매물번호}')]"],
            timeout=3,
        )
        return True
    except Exception as 오류:
        print(f"   [❌ 공용 유틸 에러] 당근 검색창 제어 실패 -> 원인: {오류}")
        return False
    
def 검색결과_목록개수_확인(driver):
    """
    현재 당근마켓 화면에 노출된 검색 결과 매물 행(Row)의 총 개수를 반환하는 공용 함수
    """
    try:
        # 당근 대시보드 리스트의 카드 행(Row) 고유 셀렉터 추적
        item_elements = driver.find_elements(By.CSS_SELECTOR, "div.flex.w-full.cursor-pointer.items-center.border-b")
        return len(item_elements)
    except Exception as e:
        print(f"   [❌ 공용 유틸 에러] 목록 개수 확인 중 예외 발생: {e}")
        return 0

# [2026-11-22 신규 — 당근 일괄연장 22건 연쇄 실패(7/29건만 처리)의 근본 수정] 한 매물에서 안내창이 닫히지 않고 남으면 그 창이 다음 매물의 검색창을 막고, 검색이 안 바뀐 화면에서
# 이전 매물 줄의 [끌어올리기]를 또 눌러 새 창이 쌓이면서 뒤의 모든 매물이 같은 방식으로 실패했다(실화면 DOM 조회: 열린 창 21개, 스크린샷: 목록 첫 줄이 계속 이전 매물).
# 그래서 "매물 하나가 끝날 때·다음 매물을 시작할 때 화면을 깨끗이 만든다"를 이 한 함수로 보장한다(carrot_worker.py::업데이트_프로세스_총괄에서 호출).
# ⚠️ 누르는 버튼은 닫기 계열(아래 글자)뿐이다 — [광고로 바로 노출하기](쿨타임 강제무시, 자동 클릭 절대 금지)·[가격만 변경하기]·[끌어올리기]·[인증 요청하기]·[삭제]는 어떤 경우에도 누르지 않는다.
_당근_팝업_닫기_허용_글자 = ('다음에 할게요', '나중에 할게요', '닫기', '취소')

_당근_열린_팝업_닫기_시도_JS = """
function visible(e) { var r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }
var dialogs = Array.prototype.filter.call(document.querySelectorAll('[role="dialog"]'), visible);
if (!dialogs.length) return JSON.stringify({n: 0});
var top = dialogs[dialogs.length - 1];   // DOM에서 가장 나중에 붙은 창이 가장 위에 있다
var allowed = arguments[0];
var buttons = Array.prototype.filter.call(top.querySelectorAll('button'), visible);
var pick = buttons.filter(function (b) { return b.getAttribute('aria-label') === '닫기'; })[0]
        || buttons.filter(function (b) { return allowed.indexOf((b.textContent || '').trim()) !== -1; })[0];
var h2 = top.querySelector('h2');
var title = h2 ? h2.textContent.trim().slice(0, 40) : '';
if (!pick) return JSON.stringify({n: dialogs.length, clicked: false, title: title, buttons: buttons.map(function (b) { return (b.getAttribute('aria-label') || b.textContent || '').trim().slice(0, 12); })});
pick.click();
return JSON.stringify({n: dialogs.length, clicked: true, title: title, label: (pick.getAttribute('aria-label') || pick.textContent || '').trim()});
"""


def 당근_열린_팝업_개수(driver):
    """지금 화면에 보이는 팝업(role=dialog) 개수. 조회 실패면 -1."""
    try:
        return int(driver.execute_script(
            "return Array.prototype.filter.call(document.querySelectorAll('[role=\"dialog\"]'), function (e) {"
            " var r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }).length;"))
    except Exception:
        return -1


def 당근_열린_팝업_모두_닫기(driver, 최대시도=30):
    """화면에 열린 팝업을 가장 위의 것부터 닫기 계열 버튼으로 하나씩 닫아 모두 없앤다.
    JS로만 조회·클릭해 암묵적 대기(implicitly_wait)에 걸리지 않는다 — 팝업이 없으면 즉시 돌아온다.
    @return bool 모두 닫았으면 True, 닫을 수 있는 버튼이 없거나 안 닫히는 창이 남았으면 False(호출부가 대시보드를 새로 연다)"""
    for _ in range(최대시도):
        try:
            결과 = json.loads(driver.execute_script(_당근_열린_팝업_닫기_시도_JS, list(_당근_팝업_닫기_허용_글자)))
        except Exception as 오류:
            print(f"   [⚠️ 팝업 정리 중 화면 조회 실패] {오류}")
            return False
        if 결과.get('n', 0) == 0:
            return True
        if not 결과.get('clicked'):
            print(f"   [⚠️ 팝업 정리 — 닫을 버튼이 없는 창] 제목='{결과.get('title', '')}' 버튼={결과.get('buttons')}")
            return False
        print(f"   [🧹 팝업 정리] '{결과.get('title', '')}' 창을 [{결과.get('label')}]으로 닫음 (열려 있던 창 {결과['n']}개)")
        # 닫혔는지 신호로 확인한다(고정 대기 아님) — 개수가 줄 때까지 최대 1.5초
        기존개수 = 결과['n']
        deadline = time.time() + 1.5
        while time.time() < deadline:
            현재 = 당근_열린_팝업_개수(driver)
            if 0 <= 현재 < 기존개수:
                break
            time.sleep(0.1)
        else:
            try: driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
            except Exception: pass
            time.sleep(0.3)
            if 0 <= 당근_열린_팝업_개수(driver) >= 기존개수:
                print(f"   [⚠️ 팝업 정리 — 닫기를 눌러도 창이 안 닫힘] '{결과.get('title', '')}'")
                return False
    return 당근_열린_팝업_개수(driver) == 0


def 당근_안내창_출현_대기(driver, 제목_포함_글자들, 최대초=2.5):
    """제목(h2)에 주어진 글자 중 하나가 든 팝업이 나타날 때까지 기다린다 — 나타나는 즉시 True, 끝내 안 나타나면 False(그냥 진행). 고정 대기가 아니라 화면 신호를 기다린다."""
    deadline = time.time() + 최대초
    while time.time() < deadline:
        try:
            if driver.execute_script(
                "var needles = arguments[0];"
                "return Array.prototype.some.call(document.querySelectorAll('[role=\"dialog\"] h2'), function (h) {"
                " var t = h.textContent || ''; var r = h.getBoundingClientRect();"
                " return r.width > 0 && r.height > 0 && needles.some(function (n) { return t.indexOf(n) !== -1; }); });",
                list(제목_포함_글자들)):
                return True
        except Exception:
            return False
        time.sleep(0.1)
    return False


def 당근_검색결과_첫행_매물번호_확인(driver, 매물번호):
    """검색 후 목록 첫 줄이 정말 이 매물번호의 줄인지 확인한다 — 줄 수만 보면 검색이 안 바뀐 채 이전 매물 한 줄이 남아 있어도 통과해 엉뚱한 매물의 [끌어올리기]를 누르게 된다.
    @return (상태, 첫줄에서 읽은 7~8자리 번호들, 첫줄 글자 앞부분)  상태: 'OK'(일치) / '없음'(줄이 하나도 없음) / '불일치'(첫 줄이 다른 매물) / '조회실패'"""
    try:
        행글자 = driver.execute_script(
            "var r = document.querySelector('div.flex.w-full.cursor-pointer.items-center.border-b'); return r ? (r.innerText || r.textContent || '') : null;")
    except Exception as 오류:
        return '조회실패', [], str(오류)[:60]
    if 행글자 is None:
        return '없음', [], ''
    정리 = ' '.join(str(행글자).split())
    읽은번호 = re.findall(r'(?<!\d)\d{7,8}(?!\d)', 정리)
    if re.search(r'(?<!\d)' + re.escape(str(매물번호)) + r'(?!\d)', 정리):
        return 'OK', 읽은번호, 정리[:60]
    return '불일치', 읽은번호, 정리[:60]


def 리액트_입력창_값_강제주입(driver, element, text):
    """
    [소장님 피드백 반영 - 하이브리드 열쇠 매칭 버전]
    리액트 가상돔(State)의 압착을 무력화하고 input/textarea 값을 완벽하게 동기화 주입하는 공용 함수
    """
    try:
        react_script = """
        var el = arguments[0];
        var txt = arguments[1];
        
        // 🚀 [치료 핵심] 타겟 요소의 태그 이름이 TEXTAREA인지 INPUT인지 명확히 판별하여 알맞은 프로토타입 열쇠를 장착합니다.
        var targetPrototype = el.nodeName.toUpperCase() === 'TEXTAREA' 
            ? window.HTMLTextAreaElement.prototype 
            : window.HTMLInputElement.prototype;
            
        var valueSetter = Object.getOwnPropertyDescriptor(targetPrototype, "value").set;
        valueSetter.call(el, txt);
        
        // 리액트 가상 메모리에 입력 신호를 동기화시키는 동적 이벤트 발송
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        """
        driver.execute_script(react_script, element, str(text))
        return True
    except Exception as e:
        print(f"   [❌ 공용 유틸 에러] 리액트 강제 주입 실패 -> {e}")
        return False


def 당근_매물상태_확인(row_element):
    """
    당근마켓 매물 목록의 단일 행(Row) 객체에서 현재 표시 상태값('숨김', '판매중', '미노출' 등)을 수집
    """
    try:
        status_el = row_element.find_element(By.CSS_SELECTOR, "div[class*='w-[82px]'] span")
        return status_el.text.strip()
    except Exception as 오류:
        # [2026-09-06 추가] 매 사이클마다 호출되는 함수인데 실패해도 조용히 빈 문자열만
        # 반환하고 있었다 — 호출부(carrot_worker.py)는 이 빈 값을 그대로 로그에 찍긴 하지만
        # "왜 못 읽었는지"는 알 수 없었다. 원인 파악을 위해 출력한다.
        print(f"   [❌ 공용 유틸 에러] 매물 상태값 읽기 실패 -> 원인: {오류}")
        return ""


def 당근_날짜및_끌어올리기_가능여부_확인(row_element):
    """
    당근마켓 매물 목록의 단일 행(Row) 객체에서 등록 날짜 텍스트와 [끌어올리기] 버튼 활성화 여부를 판별
    """
    try:
        date_col_el = row_element.find_element(By.CSS_SELECTOR, "div[class*='w-[100px]']")
        full_text = date_col_el.text.strip()
        date_text = full_text.split('\n')[0] if '\n' in full_text else full_text
        
        up_buttons = date_col_el.find_elements(By.XPATH, ".//button[text()='끌어올리기']")
        can_up = len(up_buttons) > 0
        return date_text, can_up
    except Exception as 오류:
        # [2026-09-06 추가] 위 함수(당근_매물상태_확인)와 동일한 이유로 원인을 출력한다.
        print(f"   [❌ 공용 유틸 에러] 날짜/끌어올리기 버튼 여부 읽기 실패 -> 원인: {오류}")
        return "", False
    
# fileName: util/property_utils.py

def 텍스트창_값검속_및_신규업데이트판정(driver, field_name, db_value, label, xpath_target=None):
    """
    일반 입력창(input) 및 상세설명(textarea)의 현재 화면 값을 스캔 및 동기화 (에러 더블 리포팅 탑재)
    """
    result_log = {"status": "유지(패스)", "before": "", "after": str(db_value).strip()}
    try:
        if xpath_target:
            element = WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.XPATH, xpath_target)))
        else:
            element = WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.NAME, field_name)))
            
        current_ui_value = str(element.get_attribute("value")).strip()
        current_ui_value = "" if current_ui_value in ["None", "null"] else current_ui_value
        result_log["before"] = current_ui_value

        if not db_value or str(db_value).strip() in ["", "None", "0"]:
            return result_log

        if current_ui_value == str(db_value).strip():
            return result_log
            
        if current_ui_value == "":
            result_log["status"] = "신규입력"
        else:
            result_log["status"] = "업데이트"

        리액트_입력창_값_강제주입(driver, element, db_value)
        print(f"   [⚙️ 공용 검속 - {label}] 판정: [{result_log['status']}] | '{current_ui_value}' ➡️ '{db_value}'")
        
    except Exception as error_msg:
        result_log["status"] = "실패"
        summary_msg = f"[텍스트 입력창 제어 에러 - {label}]\n\n화면에서 요소를 찾지 못했거나 주입에 실패했습니다.\n\n해당 필드명: {field_name}\n원인: {error_msg}"
        최상단에러창(summary_msg, "🚨 공용 유틸리티 에러 알림")
        
    return result_log


# [2026-09-10 신설] 위 `_검속_및_신규업데이트판정` 계열 함수들은 전부 "화면 현재값 vs DB값" 2단
# 비교라, 다르면 무조건 DB값으로 덮어쓴다 — 가격처럼 'DB가 항상 정답'인 항목엔 맞지만, 상세설명처럼
# 담당자가 외부 광고사이트 화면에 직접 들어가 손으로 고쳤을 수 있는 항목엔 위험하다(그 사람의 편집을
# 자동으로 밀어버리게 된다). 이 함수는 그런 "사람이 직접 편집했을 수 있는 텍스트 항목"을 위해
# "화면 현재값 vs 우리가 마지막으로 실제로 써넣은 값 vs 새로 만들어질 목표값" 3단 비교로 판정만
# 담당한다(화면 조작은 하지 않음 — 호출자가 결과를 보고 실제 주입 여부를 결정한다). 아직 이 함수를
# 실제로 쓰는 동기화 항목은 없다(상세설명 자동동기화는 별도 승인 후 추가 예정) — 항목이 늘어날 때
# 재사용할 수 있도록 구조만 먼저 준비해둔다.
def 수동편집_보호_텍스트_동기화_판정(현재_화면값, 마지막_자동동기화값, 새로운_목표값):
    """
    담당자가 외부 광고사이트 화면에서 직접 편집했을 수 있는 텍스트 항목(예: 상세설명)을 위한
    3단 비교 판정기.

    - 마지막_자동동기화값이 None(이 매물은 아직 보호 이력이 없음, 예: 이 기능 도입 이전 데이터) →
      바로 덮어쓰지 않고 지금 화면값을 기준선으로 처음 기록만 한다.
    - 현재_화면값이 마지막_자동동기화값과 다르면 → 우리가 마지막으로 써넣은 뒤 누군가 화면에서
      직접 고쳤다는 뜻이므로, 새 목표값이 있어도 절대 덮어쓰지 않고 그대로 둔다(기준선도 갱신하지
      않는다 — 우리가 쓴 값이 아니므로. 그래야 한 번 사람이 고친 뒤로는 계속 보호되고, 자동화가
      다시 건드리려면 사람이 명시적으로 "자동 문구로 초기화"를 요청해야 한다).
    - 위 두 경우가 아니면(사람이 손대지 않았음이 확인됨) → 새 목표값으로 안전하게 덮어써도 되고,
      기준선도 새 목표값으로 갱신한다.

    반환값(dict): status(유지/베이스라인기록/수동편집감지_건너뜀/갱신), value_to_write(화면에
    실제로 써넣어야 할 값, 없으면 None), new_snapshot(호출자가 저장해야 할 새 기준선, 없으면 None)
    """
    if 마지막_자동동기화값 is None:
        return {"status": "베이스라인기록", "value_to_write": None, "new_snapshot": 현재_화면값}

    if 현재_화면값 != 마지막_자동동기화값:
        return {"status": "수동편집감지_건너뜀", "value_to_write": None, "new_snapshot": None}

    if 현재_화면값 == 새로운_목표값:
        return {"status": "유지", "value_to_write": None, "new_snapshot": None}

    return {"status": "갱신", "value_to_write": 새로운_목표값, "new_snapshot": 새로운_목표값}


def 체크박스_상태검속_및_신규업데이트판정(driver, xpath_target, target_state, label):
    """
    다중 선택 체크박스의 현재 선택 여부를 스캔 및 제어 (에러 더블 리포팅 탑재)
    """
    result_log = {"status": "유지(패스)", "before": "미체크", "after": "체크" if target_state else "미체크"}
    try:
        checkbox_label = WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.XPATH, xpath_target)))
        is_checked = checkbox_label.get_attribute("data-checked") is not None
        result_log["before"] = "체크" if is_checked else "미체크"

        if is_checked == target_state:
            return result_log

        if not is_checked and target_state:
            result_log["status"] = "신규입력"
            driver.execute_script("arguments[0].click();", checkbox_label)
        elif is_checked and not target_state:
            result_log["status"] = "업데이트"
            driver.execute_script("arguments[0].click();", checkbox_label)

        print(f"   [⚙️ 공용 검속 - {label}] 판정: [{result_log['status']}] | '{result_log['before']}' ➡️ '{result_log['after']}'")
        time.sleep(0.1)
        
    except Exception as error_msg:
        result_log["status"] = "실패"
        summary_msg = f"[체크박스 제어 에러 - {label}]\n\n지정된 체크박스를 UI 화면에서 조작할 수 없습니다.\n\n타겟 XPATH: {xpath_target}\n원인: {error_msg}"
        최상단에러창(summary_msg, "🚨 공용 유틸리티 에러 알림")
        
    return result_log


def 라디오버튼_선택검속_및_신규업데이트판정(driver, base_xpath_container, target_option_text, label):
    """
    단일 선택 라디오 그룹(부과방식, 주차 등) 내 활성화 명찰을 스캔하여 
    목표 명찰과 비교 후 [신규입력/업데이트/유지] 상태를 판정하고 강제 클릭 전환합니다. (태그 무관형 업그레이드)
    """
    result_log = {"status": "유지(패스)", "before": "미선택", "after": target_option_text}
    try:
        # 🚀 [치료 1] span에 의존하지 않고 data-checked 속성을 가진 라벨 단추 자체를 조준하여 현재 UI 선택값 수집
        active_xpath = f"{base_xpath_container}//label[@data-checked or @aria-checked='true' or contains(@class, 'checked') or contains(@class, 'active')]"
        active_elements = driver.find_elements(By.XPATH, active_xpath)
        
        current_ui_text = active_elements[0].text.strip() if active_elements else ""
        result_log["before"] = current_ui_text if current_ui_text else "미선택"

        # 이미 화면 선택값과 DB 목표값이 같다면 불필요한 클릭 연산 없이 프리패스 자석 방어
        if current_ui_text == target_option_text:
            return result_log

        if current_ui_text == "" or current_ui_text == "미선택":
            result_log["status"] = "신규입력"
        else:
            result_log["status"] = "업데이트"

        # 🚀 [치료 2] span 태그 유무와 상관없이 목표 글자를 포함하는 label 또는 요소를 하이브리드로 정밀 타격합니다.
        target_button_xpath = f"{base_xpath_container}//label[contains(., '{target_option_text}')] | {base_xpath_container}//*[text()='{target_option_text}']"
        click_target = driver.find_element(By.XPATH, target_button_xpath)
        
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", click_target)
        time.sleep(0.1)
        driver.execute_script("arguments[0].click();", click_target)
        
        print(f"   [⚙️ 공용 검속 - {label}] 판정: [{result_log['status']}] | '{result_log['before']}' ➡️ '{target_option_text}'")
        time.sleep(0.1)

    except Exception as error_msg:
        result_log["status"] = "실패"
        summary_msg = f"[라디오 버튼 제어 에러 - {label}]\n\n선택하려는 옵션 명찰 단추를 타격하지 못했습니다.\n\n목표 옵션명: {target_option_text}\n원인: {error_msg}"
        최상단에러창(summary_msg, "🚨 공용 유틸리티 에러 알림")
        
    return result_log


def 드롭다운_선택검속_및_신규업데이트판정(driver, trigger_name, target_text, label, current_value_xpath=None):
    """
    선택 드롭다운 메뉴 겉면 단어 스캔 및 목록 매칭 전환 (에러 더블 리포팅 탑재)
    """
    result_log = {"status": "유지(패스)", "before": "", "after": target_text}
    try:
        if not current_value_xpath:
            current_value_xpath = f"//button[@name='{trigger_name}']/following-sibling::div"
            
        value_element = WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.XPATH, current_value_xpath)))
        current_ui_text = value_element.text.strip()
        result_log["before"] = current_ui_text

        if current_ui_text == target_text:
            return result_log

        if current_ui_text in ["", "선택", "선택하세요"]:
            result_log["status"] = "신규입력"
        else:
            result_log["status"] = "업데이트"

        trigger_button = driver.find_element(By.NAME, trigger_name)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", trigger_button)
        driver.execute_script("arguments[0].click();", trigger_button)
        time.sleep(0.3)

        clean_target = target_text.replace(" ", "")
        option_xpath = f"//div[@role='listbox' or @role='dialog' or contains(@class, 'popover')]//button[contains(., '{target_text}')] | //button[translate(text(), ' ', '')='{clean_target}' and not(@name='{trigger_name}')]"
        
        option_button = driver.find_element(By.XPATH, option_xpath)
        driver.execute_script("arguments[0].click();", option_button)
        
        print(f"   [⚙️ 공용 검속 - {label}] 판정: [{result_log['status']}] | '{current_ui_text}' ➡️ '{target_text}'")
        time.sleep(0.2)

    except Exception as error_msg:
        result_log["status"] = "실패"
        summary_msg = f"[드롭다운 드래그 제어 에러 - {label}]\n\n메뉴 목록을 열거나 내부 항목을 매칭하는 데 실패했습니다.\n\n드롭다운 이름: {trigger_name} ➡️ 목표: {target_text}\n원인: {error_msg}"
        최상단에러창(summary_msg, "🚨 공용 유틸리티 에러 알림")
        
    return result_log


def 제목기준_다중체크박스_통합검속엔진(driver, section_title, target_options):
    """
    [소장님 피드백 반영 - 가로 행 전체 스캔 업그레이드 버전]
    대제목 명찰을 찾은 후, 좁은 타이틀 div wrapper를 건너뛰고 
    우측 체크박스들까지 완벽히 포함하는 행(Row) 컨테이너를 타겟팅하여 실시간 스캔 및 조작을 완수합니다.
    """
    result_log = {"status": "유지(패스)", "before": "", "after": ""}
    try:
        # 1. 🎯 [정공법] 대제목 텍스트 요소를 명중 타격
        title_xpath = f"//*[text()='{section_title}' or contains(text(), '{section_title}')]"
        title_element = WebDriverWait(driver, 4).until(
            EC.presence_of_element_located((By.XPATH, title_xpath))
        )
        
        # 화면 중앙으로 스크롤하여 동적 컴포넌트 렌더링 강제 활성화
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", title_element)
        time.sleep(0.4)
        
        # 2. 🚀 [치료 핵심] w-[110px] 미니 상자에 갇히지 않도록 items-start 또는 flex-col을 가진 행 전체 컨테이너 div로 역추적 확장
        container_xpath = "./ancestor::div[contains(@class, 'items-start') or contains(@class, 'flex-col') or contains(@class, 'max-w-')][1]"
        container_element = title_element.find_element(By.XPATH, container_xpath)
        
        print(f"   [⚙️ 공용 엔진 - {section_title}] 행 전체 레이아웃 포커싱 성공 ➡️ 실시간 수집 가동")
        
        # 3. 행 내부 전체 공간에서 활성화된 체크박스/라디오 명찰 요소 전수 수집
        label_elements = container_element.find_elements(
            By.XPATH, 
            ".//span[contains(@class, 'seed-checkbox__label') or contains(@class, 'seed-radio__label') or contains(@class, 'label')]"
        )
        
        discovered_options = []
        before_list = []
        after_list = []
        
        for element in label_elements:
            option_name = element.text.strip()
            if not option_name:
                continue
            if option_name not in discovered_options:
                discovered_options.append(option_name)
            
            checkbox_label = element.find_element(By.XPATH, "./parent::label")
            is_checked = checkbox_label.get_attribute("data-checked") is not None
            if is_checked:
                before_list.append(option_name)
        
        if isinstance(target_options, str):
            clean_targets = [t.strip() for t in target_options.split(',') if t.strip()]
        else:
            clean_targets = [str(t).strip() for t in target_options]

        for option_name in discovered_options:
            should_be_checked = option_name in clean_targets
            if should_be_checked:
                after_list.append(option_name)
            
            try:
                checkbox_label = container_element.find_element(By.XPATH, f".//span[text()='{option_name}']/parent::label")
                is_currently_checked = checkbox_label.get_attribute("data-checked") is not None
                
                if is_currently_checked != should_be_checked:
                    driver.execute_script("arguments[0].click();", checkbox_label)
                    time.sleep(0.05)
            except:
                pass

        before_str = ", ".join(sorted(before_list))
        after_str = ", ".join(sorted(after_list))
        
        result_log["before"] = before_str
        result_log["after"] = after_str
        
        if before_str == after_str:
            result_log["status"] = "유지(패스)"
        elif before_str == "":
            result_log["status"] = "신규입력"
        else:
            result_log["status"] = "업데이트"
            
        print(f"   [⚙️ 공용 엔진 - {section_title}] 스캔 완료 ➡️ [{result_log['status']}] '{before_str}' ➡️ '{after_str}'")
        
    except Exception as error_msg:
        result_log["status"] = "실패"
        summary_msg = f"[만능 다중 체크박스 엔진 에러]\n\n대제목 부모 상자 탐색 및 실시간 스크래핑 무너짐.\n\n요청 대제목: {section_title}\n원인: {error_msg}"
        최상단에러창(summary_msg, "🚨 공용 유틸리티 에러 알림")
        
    return result_log

def 텍스트기준_버튼_클릭(driver, button_text, timeout=5):
    """
    [소장님 천재적 기획 반영] 화면에 보이는 버튼의 글자 이름(명찰)만 넘겨주면
    태그 종류에 상관없이 찾아내어 중앙 스크롤 및 자바스크립트 강제 클릭을 수행하는 만능 엔진
    """
    try:
        # 하이브리드 그물망 XPath (정통 button 태그뿐만 아니라, 버튼 역할을 수행하는 div/span/a 태그까지 일괄 포획)
        button_xpath = f"//button[text()='{button_text}' or contains(., '{button_text}')] | //*[(@role='button' or contains(@class, 'button') or contains(@class, 'btn')) and (text()='{button_text}' or contains(., '{button_text}'))]"
        
        button_element = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((By.XPATH, button_xpath))
        )
        
        # 화면 가려짐 에러 방지를 위해 뷰포트 중앙 정렬 스크롤
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button_element)
        time.sleep(0.2)
        
        # 물리 클릭 씹힘 현상을 원천 차단하는 JS 강제 타격 클릭
        driver.execute_script("arguments[0].click();", button_element)
        print(f"   [⚙️ 공용 버튼엔진] 명찰 [{button_text}] 단추 타격 성공!")
        return True
    except Exception as error_msg:
        print(f"   [❌ 공용 버튼엔진 에러] [{button_text}] 단추를 화면에서 찾지 못했거나 클릭에 실패했습니다. -> {error_msg}")
        return False
    
def 당근_팝업창_가격_동기화_처리_엔진(driver, popup_element, ad_code, price_specs):
    """
    [소장님 원본 디버깅로그 100% 복원 버전]
    팝업창 내부의 카드들을 DB 가격 명세 스펙에 맞춰 실시간으로 신설/수정/소거하고
    변동 여부 데이터 리포트 및 소장님 원본 디버그 출력을 완벽히 수행합니다.
    """
    db_required_types = [x['종류'] for x in price_specs]
    completed_target_types = set()
    is_price_changed = False
    change_report_list = []

    # 🔄 [1단계]: 기존 카드 재사용 및 실시간 금액 최신화 (덮어쓰기)
    current_popup_cards = popup_element.find_elements(By.XPATH, ".//span[contains(@class, 't5-bold')]/ancestor::div[contains(@class, 'rounded-r3')]")
    print(f"   [🔎 1단계: 기존카드 검속 - {ad_code}] 팝업창 내 기존 생성 카드 {len(current_popup_cards)}개 감지")
    
    for card in current_popup_cards:
        card_text = card.find_element(By.XPATH, ".//span[contains(@class, 't5-bold')]").get_attribute("textContent").strip()
        clean_type = "월세" if "월세" in card_text else "전세" if "전세" in card_text else "매매" if "매매" in card_text else "단기" if "단기" in card_text else ""
        
        if clean_type in db_required_types:
            db_item = next(x for x in price_specs if x['종류'] == clean_type)
            card_value_updated = False
            
            if clean_type in ["월세", "단기"]:
                ui_deposit = card.find_element(By.NAME, "deposit").get_attribute("value")
                ui_rent = card.find_element(By.NAME, "monthlyPay").get_attribute("value")
                if ui_deposit != str(db_item["보증금"]) or ui_rent != str(db_item["월세"]):
                    change_report_list.append(f" 🔄 [{clean_type} 수정] 기존: {ui_deposit}/{ui_rent} ➡️ 완료: {db_item['보증금']}/{db_item['월세']}")
                    리액트_입력창_값_강제주입(driver, card.find_element(By.NAME, "deposit"), str(db_item["보증금"]))
                    리액트_입력창_값_강제주입(driver, card.find_element(By.NAME, "monthlyPay"), str(db_item["월세"]))
                    card_value_updated = True
                    
            elif clean_type == "전세":
                ui_deposit = card.find_element(By.NAME, "deposit").get_attribute("value")
                if ui_deposit != str(db_item["보증금"]):
                    change_report_list.append(f" 🔄 [{clean_type} 수정] 기존: {ui_deposit} ➡️ 완료: {db_item['보증금']}")
                    리액트_입력창_값_강제주입(driver, card.find_element(By.NAME, "deposit"), str(db_item["보증금"]))
                    card_value_updated = True
                    
            elif clean_type == "매매":
                try: price_input = card.find_element(By.NAME, "price")
                except: price_input = card.find_element(By.XPATH, ".//input[@type='number']")
                ui_trade_price = price_input.get_attribute("value")
                if ui_trade_price != str(db_item["매매가"]):
                    change_report_list.append(f" 🔄 [{clean_type} 수정] 기존: {ui_trade_price} ➡️ 완료: {db_item['매매가']}")
                    리액트_입력창_값_강제주입(driver, price_input, str(db_item["매매가"]))
                    card_value_updated = True
            
            if card_value_updated:
                print(f"   [✍️ 금액 업데이트 - {ad_code}] 구형 [{clean_type}] 카드 가격 변동 검지 ➡️ 최신 금액 덮어쓰기 완수")
                is_price_changed = True
            else:
                print(f"   [ 동결 - {ad_code}] 구형 [{clean_type}] 카드 데이터 완전 일치 ➡️ 수정 스킵")
                
            completed_target_types.add(clean_type)

    # ➕ [2단계]: 누락된 거래 종류 스마트 신설 (정밀 추적 트랩 탑재)
    for db_item in price_specs:
        target_type = db_item["종류"]
        if target_type in completed_target_types:
            continue

        check_cards = popup_element.find_elements(By.XPATH, ".//span[contains(@class, 't5-bold')]/ancestor::div[contains(@class, 'rounded-r3')]")
        
        if len(check_cards) == 0:
            print(f"   [➕ 방식 직통신설 - {ad_code}] 청정 공실 상태 확인 ➡️ 대형 직통 [{target_type}] 단추 직접 클릭")
            try:
                direct_btn = popup_element.find_element(By.XPATH, f".//div[contains(@class, 'gap-x2_5')]/button[text()='{target_type}']")
                driver.execute_script("arguments[0].click();", direct_btn)
                time.sleep(0.8)
            except Exception as e:
                print(f"   [❌ 단계 실패] 빈 화면 직통 [{target_type}] 단추를 클릭하지 못했습니다: {e}")
                raise e
        else:
            print(f"   [➕ 방식 레이어신설 - {ad_code}] 팝업창 내 [{target_type}] 누락 확인 ➡️ 다른 거래 방식 메뉴 가동")
            try:
                scroll_container = popup_element.find_element(By.XPATH, ".//div[contains(@class, 'overflow-y-auto')]")
                driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight;", scroll_container)
                time.sleep(0.5)
                
                add_btn = popup_element.find_element(By.XPATH, ".//span[contains(text(), '다른 거래 방식 추가')]/ancestor::button")
                dynamic_menu_id = add_btn.get_attribute("aria-controls")
                
                driver.implicitly_wait(0)
                dropdown_menus = driver.find_elements(By.XPATH, "//div[@role='menuitem'] | //div[contains(@class, 'menu')]//button")
                is_menu_visible = any(menu.is_displayed() for menu in dropdown_menus)
                driver.implicitly_wait(5)
                
                if not is_menu_visible:
                    print(f"   [🔎 디버그 - {ad_code}] 추가 메뉴가 물리적으로 열려있지 않으므로 무조건 클릭 탈환!")
                    try: add_btn.click()
                    except: driver.execute_script("arguments[0].click();", add_btn)
                    time.sleep(0.6)
                
                control_layer_id = dynamic_menu_id if dynamic_menu_id else "radix-_r_53_"
                option_xpath = f"//*[@id='{control_layer_id}']//*[contains(text(), '{target_type}')] | //div[@role='menuitem' and contains(., '{target_type}')] | //button[contains(., '{target_type}') and not(ancestor::div[@role='dialog'])]"
                option_target = WebDriverWait(driver, 4).until(EC.presence_of_element_located((By.XPATH, option_xpath)))
                driver.execute_script("arguments[0].click();", option_target)
                time.sleep(0.8)
            except Exception as e:
                print(f"   [❌ 단계 실패] '다른 거래 방식 추가' 버튼 및 스크롤바 제어 실패: {e}")
                raise e
                
        new_target_card = popup_element.find_element(By.XPATH, f".//span[contains(@class, 't5-bold') and contains(text(), '{target_type}')]/ancestor::div[contains(@class, 'rounded-r3')]")
        if target_type in ["월세", "단기"]:
            리액트_입력창_값_강제주입(driver, new_target_card.find_element(By.NAME, "deposit"), str(db_item["보증금"]))
            리액트_입력창_값_강제주입(driver, new_target_card.find_element(By.NAME, "monthlyPay"), str(db_item["월세"]))
        elif target_type == "전세":
            리액트_입력창_값_강제주입(driver, new_target_card.find_element(By.NAME, "deposit"), str(db_item["보증금"]))
        elif target_type == "매매":
            try: price_input = new_target_card.find_element(By.NAME, "price")
            except: price_input = new_target_card.find_element(By.XPATH, ".//input[@type='number']")
            리액트_입력창_값_강제주입(driver, price_input, str(db_item["매매가"]))
            
        print(f"   [✍️ 금액 신설완료 - {ad_code}] 신설 배치된 [{target_type}] 카드에 타겟 금액 기입 완료")
        new_price_str = f"{db_item['보증금']}/{db_item['월세']}" if target_type in ["월세", "단기"] else f"{db_item['보증금']}" if target_type == "전세" else f"{db_item['매매가']}"
        change_report_list.append(f" ➕ [{target_type} 신설] ➡️ 입력금액: {new_price_str}")
        is_price_changed = True

    # 🗑️ [3단계]: DB 요구사항 스펙에 전혀 없는 껍데기 구형 카드 최종 철거
    while True:
        cleanup_cards = popup_element.find_elements(By.XPATH, ".//span[contains(@class, 't5-bold')]/ancestor::div[contains(@class, 'rounded-r3')]")
        is_deleted_this_turn = False
        
        for card in cleanup_cards:
            card_text = card.find_element(By.XPATH, ".//span[contains(@class, 't5-bold')]").get_attribute("textContent").strip()
            clean_type = "월세" if "월세" in card_text else "전세" if "전세" in card_text else "매매" if "매매" in card_text else "단기" if "단기" in card_text else ""
            
            if clean_type not in db_required_types:
                print(f"   [🗑️ 최종 소거 - {ad_code}] DB에 없는 불필요 카드 완전 박멸 ➡️ 유형:[{card_text}] 휴지통 격파")
                try: old_val = card.find_element(By.NAME, "price").get_attribute("value") if clean_type == "매매" else f"{card.find_element(By.NAME, 'deposit').get_attribute('value')}/{card.find_element(By.NAME, 'monthlyPay').get_attribute('value') if clean_type in ['월세','단기'] else ''}".rstrip('/')
                except: old_val = "확인불가"
                change_report_list.append(f" 🗑️ [{clean_type} 삭제] 기존에 적혀있던 금액: {old_val}")
                
                delete_btn = card.find_element(By.XPATH, ".//button[@aria-label='삭제']")
                driver.execute_script("arguments[0].click();", delete_btn)
                time.sleep(0.8)
                is_deleted_this_turn = True
                is_price_changed = True
                break
                
        if not is_deleted_this_turn:
            break

    return is_price_changed, change_report_list


# fileName: util/property_utils.py

def 당근_쿨타임_문구에서_남은시간_파싱(title_text):
    """
    [2026-09-17 신규 — 사용자 요청] 당근의 끌올 쿨타임 팝업 제목("8일 17시간 53분 뒤에
    끌어올릴 수 있어요." 같은 형식)에서 남은 시간을 timedelta로 파싱한다.

    일/시간/분 중 없는 단위는 0으로 취급한다(예: "45분 뒤에 끌어올릴 수 있어요."도 인식).
    쿨타임 문구가 아니거나(예: "가격을 낮추고 게시글을 끌어올려 보세요") 형식이 달라 셋 다
    못 찾으면 None을 반환 — 호출부가 이 값의 유무로 "이번 관측에서 절대시각을 계산할 근거가
    있었는지"를 판단한다(파싱 실패를 0분 남음으로 착각해 엉뚱한 시각을 저장하면 안 되므로).
    """
    if not title_text or '뒤에' not in title_text:
        return None
    일_매치 = re.search(r'(\d+)\s*일', title_text)
    시간_매치 = re.search(r'(\d+)\s*시간', title_text)
    분_매치 = re.search(r'(\d+)\s*분', title_text)
    if not (일_매치 or 시간_매치 or 분_매치):
        return None
    return timedelta(
        days=int(일_매치.group(1)) if 일_매치 else 0,
        hours=int(시간_매치.group(1)) if 시간_매치 else 0,
        minutes=int(분_매치.group(1)) if 분_매치 else 0,
    )


def 당근_사진필수팝업_감지시_게시글수정_탈출(driver, ad_code):
    """
    [2026-09-23 추출 — 공용화] 당근에서 '숨김' 상태 매물을 되살리는 조작(더보기>숨기기 해제, 또는
    행의 [숨기기 해제] 버튼) 직후, 매물에 사진이 없으면 당근이 자체적으로 '사진을 추가해 주세요'
    팝업을 띄워 노출을 막는다. 이 팝업을 감지하지 못하고 그냥 다음 매물로 넘어가면 팝업의 배경
    (backdrop)이 화면에 남아, 이후 모든 매물의 버튼 클릭이 이 배경에 가로막혀 연쇄 실패한다.

    [왜 공용 함수로 뽑았나] 원래 이 아래 당근_끌어올리기_마스터_통합엔진()에만 있던 로직이었는데,
    OBJECT_update/workers/carrot_worker.py의 수정방식_업데이트_실행() 시나리오 C(숨김→구출)에도
    같은 '숨기기 해제' 조작이 있고 이 팝업이 뜨는 게 실사용 라이브 테스트로 확인됐다(2026-09-23).
    같은 로직을 두 파일에 복붙하면 나중에 한쪽만 고치고 잊어버리기 쉬워서, 여기 하나로 합치고
    두 호출부가 이 함수를 같이 쓰도록 했다 — 이 함수를 고칠 땐 두 호출부 모두 영향받는다는 것을
    염두에 둘 것.

    :return: 사진팝업을 감지해 '게시글 수정' 탈출을 시도했으면 True, 애초에 팝업이 없었으면 False.
        (탈출 시퀀스 자체가 중간에 실패하면 예외를 그대로 호출자에게 전파한다 — 화면이 수정폼
        등 비정상 상태에 멈췄을 수 있으므로, 복구는 각 호출자가 자기 문맥에 맞게 책임진다.)
    """
    # [2026-10-02 버그 수정 — 당근 비즈니스센터에서 직접 재현해 확인] 이 팝업의 제목이 실제로는
    # <h2 class="seed-dialog__title">(팝업 자체는 role="alertdialog")인데 예전 탐지는 <span>만
    # 찾아서 항상 0건이었다 — 팝업을 못 알아보고 "숨기기 해제 완수"로 넘어가 배경(backdrop)이
    # 남았고, 다음 매물 3건의 검색창 클릭이 막혀 연쇄 실패했다(2026-10-02 나스 실행).
    # 9월 23일엔 <span>이었다가 당근 UI 개편으로 바뀐 것으로 추정(직접 확인 불가). 같은 개편이
    # 또 있어도 버티도록 태그를 span/h2 둘 다 허용한다.
    photo_popup_xpath = "//*[(self::span or self::h2) and (text()='사진을 추가해 주세요' or contains(text(), '사진을 추가'))]"
    # [2026-09-23 수정 — 실사용 라이브 테스트로 확인] find_elements()는 "그 순간" 화면에 있는지만
    # 1회 확인해서, 팝업이 호출자의 고정 sleep보다 늦게 뜨면 매번 놓쳤다(놓친 뒤 다음 매물의
    # [수정] 버튼이 이 팝업의 배경(backdrop)에 막혀 연쇄 실패). 당근_조건부_동적대기로 최대 2초까지
    # 능동적으로 기다려 이 타이밍 놓침을 없앤다 — 애초에 안 뜨는 경우는 기존과 비슷하게 빠르게 지나간다.
    당근_조건부_동적대기(driver, [photo_popup_xpath], timeout=2)
    photo_popups = driver.find_elements(By.XPATH, photo_popup_xpath)
    if not photo_popups:
        return False

    print(f"   [🛑 사진 누락 관문 진입 - {ad_code}] 사진 누락 절대 차단 락 감지 ➡️ '게시글 수정' 탈출 팩토리 기동")

    # 1) 팝업 내부의 '게시글 수정' 버튼을 찾아 자바스크립트로 강제 격파
    fix_article_btn = driver.find_element(By.XPATH, "//button[text()='게시글 수정']")
    driver.execute_script("arguments[0].click();", fix_article_btn)

    # 2) 당근마켓의 공식 수정 양식 폼 페이지가 완전히 로딩될 때까지 홀딩 대기
    WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.NAME, "salesType")))
    time.sleep(1.0)

    # 3) 양식 최하단 마감 저장 단추인 '매물 수정'을 원격 리클릭하여 승인 제출
    print(f"   [✍️ 양식 강제마감 - {ad_code}] 수정 화면 진입 성공 ➡️ 하단 [매물 수정] 버튼 강제 터치 마감...")
    final_submit_btn = WebDriverWait(driver, 5).until(
        EC.element_to_be_clickable((By.XPATH, "//button[text()='매물 수정' or contains(text(), '수정 완료') or text()='수정']"))
    )
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", final_submit_btn)
    time.sleep(0.3)
    driver.execute_script("arguments[0].click();", final_submit_btn)

    # 4) 대시보드 목록 메인 화면으로 바운드되어 안전 복귀할 때까지 최종 대기
    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "form input[placeholder*='지번']"))
    )
    time.sleep(1.5)
    print(f"   [✅ 구출 성공 - {ad_code}] 사진 누락 제한 락 완벽 격파 ➡️ 대시보드 리스트 원대복귀 완수 V")
    return True


def 당근_끌어올리기_마스터_통합엔진(driver, row_element, ad_code, current_status, price_specs, unattended=False, 끌올관측_수집함=None):
    """
    [소장님 지시 반영 - 숨김해제 독립 분리 버전]
    쿨타임 여부와 관계없이 원래 매물이 '숨김' 상태였다면 일반 끌올/수정과 철저히 분리된
    RESCUE_BUMP_SUCCESS 사인을 최종 반환하여 카운터 누수를 원천 봉쇄합니다.
    :param unattended: 나스 무인 실행 등 사람이 없는 경우 True — 내부에서 호출하는 확인창클릭이
        실패해도 사람 클릭을 기다리지 않고 로그만 남기도록 그대로 전달한다.
    :param 끌올관측_수집함: 팝업에서 읽은 관측값을 담아 호출자에게 돌려줄 dict(선택).
        [왜 반환값이 아니라 dict인가 — 2026-09-05]
        이 함수의 반환값(결과 코드 문자열)을 호출자들이 == 비교로 분기하고 있어, 반환 형태를 바꾸면
        호출자 두 곳(carrot_worker.py·daangn.py)이 모두 깨진다. 그래서 기존 반환은 그대로 두고,
        필요한 쪽만 이 dict를 건네받아 가져가는 방식으로 넓혔다. 안 건네면 아무 일도 일어나지 않는다.
        [무엇을 담나] 팝업 제목(당근이 알려주는 남은 쿨타임 원문)과 쿨타임 여부, 그리고
        [2026-09-17 추가] 그 원문을 미리 절대시각으로 환산한 '다음끌올가능시각'(파싱 실패 시 None) —
        나중에 알고리즘을 분석할 때마다 한국어 문구를 다시 파싱하지 않아도 되고, carrot_worker.py가
        이 값을 ad_end 최소보장 갱신에도 그대로 쓴다(끌어올리기_실행() 참고).
        '다음 끌올 가능 시각'을 우리가 상수로 추정하지 않고 당근이 준 값 그대로 쓰기 위한 것이다 —
        쿨타임은 고정값이 아니다(2026-09-05 실측 14일, 과거 5일이던 시기가 있었다는 사용자 확인).
    """
    try:
        # 1. 목록의 1차 끌어올리기 단추 타격
        print(f"   [🔎 디버그 - {ad_code}] 1단계: 목록의 [끌어올리기] 버튼 클릭 시도...")
        click_btn = WebDriverWait(row_element, 5).until(
            EC.visibility_of_element_located((By.XPATH, ".//button[text()='끌어올리기']"))
        )

        # [2026-09-23 디버깅 강화 — 원인 특정용] 클릭 직전 시점에 이 버튼이 실제로 최상단에
        # 노출돼 있는지(다른 요소가 겹쳐서 가리고 있는 건 아닌지)를 좌표 기준으로 먼저 찍어둔다 —
        # 사용자가 직접 클릭했을 때는 거의 즉시 팝업이 떴는데 자동화에서만 간헐적으로 늦게 뜨는
        # 현상의 원인 후보(네이티브 클릭 실패→JS 강제클릭 폴백 시 렌더링 우선순위가 낮아지는 것
        # 아닌가 하는 가설)를 다음 재현 때 바로 확인하기 위함. 진단 자체의 실패가 본작업을
        # 막으면 안 되므로 예외는 무시하고 넘어간다.
        try:
            rect = click_btn.rect
            중심_x = rect['x'] + rect['width'] / 2
            중심_y = rect['y'] + rect['height'] / 2
            그_지점의_최상단요소 = driver.execute_script(
                "return document.elementFromPoint(arguments[0], arguments[1]);", 중심_x, 중심_y
            )
            버튼이_최상단인지 = driver.execute_script(
                "return arguments[0] === arguments[1];", click_btn, 그_지점의_최상단요소
            )
            print(f"   [🔎 디버그 - {ad_code}] 클릭 전 진단: displayed={click_btn.is_displayed()} "
                  f"enabled={click_btn.is_enabled()} 중심좌표=({중심_x:.0f},{중심_y:.0f}) "
                  f"그_지점의_최상단요소가_버튼자신인지={버튼이_최상단인지}")
        except Exception as 진단_오류:
            print(f"   [🔎 디버그 - {ad_code}] 클릭 전 진단 실패(무시하고 계속): {진단_오류}")

        # [버그 수정 - 2026-09-23] 남아있는 안내 팝업 등 다른 배경(backdrop)이 이 버튼을 가로채면
        # 일반 click()이 ElementClickInterceptedException으로 죽는다(실측: 처리 대상 15건 전부
        # 이 지점에서 실패). 이 파일 다른 곳(당근_팝업창_가격_동기화_처리_엔진 등)과 동일한
        # 패턴으로 자바스크립트 강제클릭을 폴백으로 둔다.
        # [2026-09-23 디버깅 강화] 네이티브 클릭이 성공했는지 JS 강제클릭으로 전환됐는지, 그리고
        # 클릭 시각을 남긴다 — "JS 강제클릭일 때만 팝업이 늦게 뜨는가"를 다음 재현 때 실제 로그로
        # 검증하기 위함(추정만으로 고치지 않기 위해).
        클릭_시각 = time.time()
        try:
            click_btn.click()
            print(f"   [🔎 디버그 - {ad_code}] 끌어올리기 버튼: 네이티브 클릭 성공")
        except Exception as 네이티브클릭_오류:
            print(f"   [🔎 디버그 - {ad_code}] 끌어올리기 버튼: 네이티브 클릭 실패({네이티브클릭_오류}) → JS 강제클릭으로 전환")
            driver.execute_script("arguments[0].click();", click_btn)

        # 2. 가격 조정 팝업창 출현 정밀 대기
        # 🎯 [2026-09-06 수정 — 실사용 중 재현된 버그] 실제 팝업은 뜨고 있었는데, 코드가 기다리던
        # @data-state='open' 속성이 아니라 @data-open(값 없는 boolean 속성)을 쓰는 다른 다이얼로그
        # 컴포넌트였다(새홈 541535/당근 3629260, '숨김' 매물 끌어올리기 라이브 재현으로 확인 —
        # 스크린샷/DOM 덤프로 실제 마크업 <div data-open="" role="dialog" ...> 확인함). 두 방식을
        # 모두 인정하도록 조건을 넓힌다.
        try:
            dialog_popup = WebDriverWait(driver, 5).until(
                EC.visibility_of_element_located((By.XPATH, "//div[@role='dialog' and (@data-state='open' or @data-open)]"))
            )
            대기_소요초 = time.time() - 클릭_시각
            print(f"   [✅ 팝업 확정 - {ad_code}] 실제 작동 팝업창 고유 ID ➡️ '{dialog_popup.get_attribute('id')}' "
                  f"(클릭 후 {대기_소요초:.2f}초 만에 감지)")
        except TimeoutException:
            # [2026-09-23 디버깅 강화 — 원인 특정용] "팝업이 아예 안 뜨는 것"과 "떴는데 우리 조건
            # (visibility + data-open/data-state)을 못 맞춰서 못 찾는 것"은 완전히 다른 원인이다.
            # 타임아웃 직후 조건을 느슨하게(role=dialog만) 다시 조회해서 실제로 뭐가 있었는지
            # 화면 상태를 남긴다 — 다음 재현 때 이 로그만 보고 바로 원인을 좁히기 위함.
            경과초 = time.time() - 클릭_시각
            print(f"   [🔎 디버그 - {ad_code}] 팝업 대기 {경과초:.2f}초 경과 후 타임아웃 — 화면 상태 정밀 진단 시작")
            try:
                느슨한_매치_목록 = driver.find_elements(By.XPATH, "//div[@role='dialog']")
                print(f"   [🔎 디버그 - {ad_code}] role=dialog 요소(상태 무관) {len(느슨한_매치_목록)}개 발견")
                for idx, el in enumerate(느슨한_매치_목록):
                    try:
                        print(f"      - [{idx}] id={el.get_attribute('id')!r} "
                              f"data-state={el.get_attribute('data-state')!r} "
                              f"data-open={el.get_attribute('data-open')!r} displayed={el.is_displayed()}")
                    except Exception as el_오류:
                        print(f"      - [{idx}] 속성 조회 실패: {el_오류}")
            except Exception as 진단_오류2:
                print(f"   [🔎 디버그 - {ad_code}] 진단용 느슨한 조회 자체도 실패: {진단_오류2}")
            raise
        time.sleep(0.5)

        # 3. H2 제목 파싱 및 쿨타임 검지
        try:
            h2_element = dialog_popup.find_element(By.XPATH, ".//h2")
            title_text = h2_element.get_attribute("textContent").strip()
        except:
            title_text = ""
            
        print(f"   [🔎 팝업 제목 분석 - {ad_code}] ➡️ '{title_text}'")
        is_cooldown_active = "뒤에 끌어올릴 수 있어요" in title_text or "뒤에" in title_text

        # 관측값 전달 — 호출자가 이 순간의 쿨타임 원문을 기록해 시계열로 쌓는다(위 파라미터 설명 참고).
        # 지금까지 이 문구는 여기서 판정에만 쓰고 그대로 버려졌다.
        if 끌올관측_수집함 is not None:
            끌올관측_수집함['팝업제목'] = title_text
            끌올관측_수집함['쿨타임여부'] = is_cooldown_active
            # [2026-09-17 추가 — 사용자 요청] "N일 M시간 L분 뒤에"를 이 순간(지금) 기준 절대시각으로
            # 미리 계산해 함께 남긴다. 파싱 실패(쿨타임 문구가 아니거나 형식이 다름)면 None.
            남은시간 = 당근_쿨타임_문구에서_남은시간_파싱(title_text)
            끌올관측_수집함['다음끌올가능시각'] = (
                (datetime.now() + 남은시간).isoformat(timespec='minutes') if 남은시간 is not None else None
            )

        if is_cooldown_active:
            print(f"   [⚠️ 쿨타임 제한 검지 - {ad_code}] 쿨타임 락이 걸려있지만, 금액 조율을 위해 스킵하지 않고 계속 전진합니다.")

        if not price_specs:
            print(f"   [⚠️ 경고 - {ad_code}] 유효한 DB 가격 스펙 정보가 누락되어 창을 닫고 취소 처리합니다.")
            try: dialog_popup.find_element(By.XPATH, ".//button[@aria-label='닫기']").click()
            except: pass
            return "FAIL"

        # 4. 하부 가격 조율 팩토리 구동
        is_changed, reports = 당근_팝업창_가격_동기화_처리_엔진(driver, dialog_popup, ad_code, price_specs)

        # 5. 🏁 [이원화 트랙] 쿨타임 여부에 따른 대마감 공정
        if is_cooldown_active:
            final_action_code = "NO_CHANGE_SKIP"
            if is_changed:
                try:
                    print(f"   [🔎 디버그 - {ad_code}] 3단계(쿨타임형): '[가격만 변경하기]' 마감 버튼 터치...")
                    price_only_btn = dialog_popup.find_element(By.XPATH, ".//button[text()='가격만 변경하기']")
                    driver.execute_script("arguments[0].click();", price_only_btn)
                    # [2026-09-23 수정 — 사용자 실사용 관찰] 이 버튼을 누르면 별도의 [확인] 버튼이 있는
                    # 창이 뜨는 게 아니라, 토스트 메시지만 뜨고 팝업이 스스로 닫힌다. 그런데 예전 코드는
                    # (존재하지도 않는) [확인] 버튼을 확인창클릭()으로 찾아 헤맸다 — 최대 2.2초(크롬
                    # 네이티브 확인창 1.2초 + 커스텀 팝업 버튼 1초)를 매번 허탕치며 낭비했다(지난번
                    # "292" 알림의 원인이 됐던 바로 그 호출). "없는 확인 버튼을 찾기" 대신 "팝업창
                    # 자체가 실제로 사라졌는지"만 확인해서, 닫히는 즉시 다음 단계로 넘어간다.
                    # [2026-09-23 디버깅 강화] 이 대기도 위 끌어올리기 팝업 감지와 같은 스로틀링
                    # 영향을 받는지 아직 실측이 없다 — 소요시간을 남겨 다음 재현 때 바로 비교할 수
                    # 있게 한다(2초 설정인데 실제로 더 걸리면 여기도 같은 현상임을 확인하는 근거).
                    닫힘대기_시작 = time.time()
                    try:
                        WebDriverWait(driver, 2).until(EC.invisibility_of_element(dialog_popup))
                        print(f"   [🔎 디버그 - {ad_code}] 가격변경 팝업 닫힘 감지까지 "
                              f"{time.time() - 닫힘대기_시작:.2f}초 소요")
                    except TimeoutException:
                        print(f"   [🔎 디버그 - {ad_code}] 가격변경 팝업 닫힘 미감지 — "
                              f"{time.time() - 닫힘대기_시작:.2f}초 경과 후 타임아웃(그냥 진행)")

                    # [2026-09-30 버그 수정 — 당근 비즈니스센터에서 직접 재현해 확인] '가격만
                    # 변경하기' 처리로 실제 가격이 바뀌면, 당근이 위 dialog_popup과는 완전히 별개인
                    # '가격 변경 완료! 집주인 인증하면 상단에 더 오래 노출돼요' 프로모션 팝업을 새로
                    # 띄운다. 이건 dialog_popup의 invisibility만 보는 위 대기로는 감지가 안 되고,
                    # 안 닫고 넘어가면 그 배경(backdrop)이 화면에 남아 다음 매물의 모든 클릭을
                    # 가로막아 연쇄 실패한다(2026-09-30 나스 실행에서 실제 재현: 매물 1건 처리 후
                    # 나머지 3건 연쇄 실패 — 직접 재현 테스트로 원인 확정). '다음에 할게요'를 눌러
                    # 인증 절차 없이 닫는다 — 안 뜨는 경우가 더 흔해서 실패를 정상으로 취급한다.
                    try:
                        인증유도_닫기 = WebDriverWait(driver, 2).until(
                            EC.element_to_be_clickable((By.XPATH, "//div[@role='dialog']//button[text()='다음에 할게요']"))
                        )
                        driver.execute_script("arguments[0].click();", 인증유도_닫기)
                        print(f"   [🔎 디버그 - {ad_code}] '집주인 인증' 유도 팝업 감지 → 닫음")
                    except TimeoutException:
                        pass
                except Exception as button_err:
                    print(f"   [⚠️ 경고 - {ad_code}] '가격만 변경하기' 저장 버튼 작동 실패: {button_err}")
                final_action_code = "PRICE_UPDATE_SUCCESS"
            
            # 잔존 팝업 레이어 닫기(X) 클리어
            try:
                close_x = dialog_popup.find_element(By.XPATH, ".//button[@aria-label='닫기']")
                driver.execute_script("arguments[0].click();", close_x)
                time.sleep(0.5)
            except: pass

            # 🔓 [구출 작전] 쿨타임 제한 매물인데 '숨김' 상태라면 '판매중'으로 반전 구출
            if current_status == "숨김":
                try:
                    print(f"   [🔓 숨김해제 개시 - {ad_code}] 쿨타임 락 상태이나 기존 '숨김' 매물이므로 구출을 위해 더보기(...) 타격")
                    more_btn = row_element.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
                    try: more_btn.click()
                    except: driver.execute_script("arguments[0].click();", more_btn)
                    time.sleep(0.8)
                    
                    # [2026-09-06 수정] 위 가격조정 팝업과 같은 이유로 @data-open도 함께 인정한다 —
                    # 이 메뉴가 실제로 어느 방식인지 라이브로 확인은 못 했지만(재현 당시엔 여기까지
                    # 못 왔음), 같은 컴포넌트 라이브러리 갱신의 영향을 받았을 가능성에 미리 대비한다.
                    unhide_option = WebDriverWait(driver, 3).until(
                        EC.element_to_be_clickable((By.XPATH, "//div[@role='menu' and (@data-state='open' or @data-open)]//*[contains(text(),'숨기기 해제')]"))
                    )
                    driver.execute_script("arguments[0].click();", unhide_option)
                    time.sleep(0.5) # 기습 팝업 전개 대기 버퍼 마진

                    # 사진 필수 제한 기습 팝업이 뜨면 공용 함수가 '게시글 수정' 탈출까지 처리한다
                    # (당근_사진필수팝업_감지시_게시글수정_탈출 정의부 주석 참고 — carrot_worker.py의
                    # 수정방식_업데이트_실행()과 이 로직을 공유하므로 고칠 때 그쪽도 함께 확인할 것).
                    if not 당근_사진필수팝업_감지시_게시글수정_탈출(driver, ad_code):
                        # ---------------------------------------------------------
                        # 상황 B: 사진이 정상적으로 들어있는 청정 매물일 때 (기존 정통 선로 유지)
                        # ---------------------------------------------------------
                        # [2026-09-23 수정] 위와 같은 이유로 이 보조 확인창도 무인 실행과 동일하게 취급.
                        확인창클릭(driver, 선택='확인', timeout=1, unattended=True)
                        print(f"   [✅ 숨김해제 완료 - {ad_code}] 유령 숨김 상태 탈출 ➡️ '판매중' 활성 트랙으로 강제 원대복귀 완수 V")
                        time.sleep(1.0)
                    
                    # 🚀 [오류 해결] 가격수정 여부와 상관없이 '숨김해제'가 수행되었다면 독립 코드를 최우선 반환합니다!
                    return "RESCUE_BUMP_SUCCESS"
                except Exception as ex_err:
                    print(f"   [⚠️ 숨김해제 실패 - {ad_code}] 분리 레이어 메뉴 제어 중 예외 발생: {ex_err}")
                    # [2026-09-23 추가] 위 '사진 필수 제한 기습 팝업 우회 탈출 엔진'이 중간에 실패하면
                    # (셀렉터 드리프트, 타임아웃 등) 화면이 "게시글 수정" 폼 페이지나 잔여 팝업에
                    # 멈춰있을 수 있다. 이 상태를 정리하지 않고 다음 매물로 넘어가면, 다음 매물의
                    # [끌어올리기] 강제클릭(위 '1. 목록의 1차 끌어올리기 단추 타격' 단계, JS 강제클릭
                    # 폴백)이 이 잔여 배경(backdrop)을 무시하고 클릭에 성공해버려 새 다이얼로그가
                    # 그 위에 또 열리는 중첩(스태킹) 사고로 이어진다 — 2026-09-23 나스 라이브
                    # 테스트에서 실제로 재현(쿨타임 팝업 2개 + 사진추가 팝업 1개가 동시에 쌓인 상태
                    # 스크린샷으로 확인). 오방 쪽 _검색화면으로_복귀()와 동일한 원리로, 대시보드
                    # 목록 화면으로 강제 복귀시켜 다음 매물이 깨끗한 화면에서 시작하도록 만든다.
                    try:
                        driver.get('https://realty.daangn.com/ceo/home')
                        WebDriverWait(driver, 10).until(
                            EC.presence_of_element_located((By.XPATH, "//form//input[contains(@placeholder, '지번')]"))
                        )
                    except Exception as 복구_오류:
                        print(f"   [❌ 목록화면 복귀 실패 - {ad_code}] 다음 매물도 연쇄 실패할 수 있습니다: {복구_오류}")

            return final_action_code

        else:
            # 🟢 쿨타임이 없는 상태: 정통 마스터 끌어올리기 완수 공정
            time.sleep(0.3)
            print(f"   [🔎 디버그 - {ad_code}] 3단계: 1차 가격 팝업창의 [끌어올리기] 실행 단추 터치...")
            final_bump_btn = dialog_popup.find_element(By.XPATH, ".//button[text()='끌어올리기']")
            driver.execute_script("arguments[0].click();", final_bump_btn)
            time.sleep(0.5)

            # 🚀 [소장님 피드백 반영] 시스템 확인창 돌파 모듈
            try:
                WebDriverWait(driver, 1.5).until(EC.alert_is_present())
                print(f"   [🛑 시스템창 포획 - {ad_code}] 크롬 기본 시스템 확인창('숨기기 해제' 등) 감지 ➡️ 즉시 격파 기동")
                확인창클릭(driver, 선택='확인', timeout=1, unattended=unattended)
                time.sleep(0.5)
            except TimeoutException:
                try:
                    # [2026-09-06 수정] 위 가격조정 팝업 대기와 동일한 이유로 @data-open도 인정한다.
                    opened_dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog' and (@data-state='open' or @data-open)]")
                    if opened_dialogs:
                        top_dialog = opened_dialogs[-1]
                        try: top_title = top_dialog.find_element(By.XPATH, ".//h2").get_attribute("textContent").strip()
                        except: top_title = ""
                        
                        if "거래중인 매물" in top_title or "허위 매물" in top_title:
                            text_span = top_dialog.find_element(By.XPATH, ".//span[text()='거래중인 매물이에요']")
                            driver.execute_script("arguments[0].click();", text_span)
                            time.sleep(0.4)
                            sub_bump_btn = top_dialog.find_element(By.XPATH, ".//button[text()='끌어올리기']")
                            WebDriverWait(driver, 3).until(lambda d: sub_bump_btn.get_attribute("disabled") is None)
                            driver.execute_script("arguments[0].click();", sub_bump_btn)
                            time.sleep(0.5)
                        elif "집주인" in top_title or "인증" in top_title:
                            pass_btn = top_dialog.find_element(By.XPATH, ".//button[contains(text(), '다음에') or contains(text(), '나중에') or contains(text(), '닫기') or @aria-label='닫기']")
                            driver.execute_script("arguments[0].click();", pass_btn)
                            time.sleep(0.5)
                        else:
                            확인창클릭(driver, 선택='확인', timeout=1, unattended=unattended)
                    else:
                        확인창클릭(driver, 선택='확인', timeout=1, unattended=unattended)
                except:
                    확인창클릭(driver, 선택='확인', timeout=1, unattended=unattended)

            # 🧹 4단계 연쇄 팝업 잔해 최종 청소 세션
            print(f"   [🔎 디버그 - {ad_code}] 4단계: 화면에 남은 모든 팝업창 및 배경 레이어 증발 대기...")
            # [2026-11-22 추가 — 일괄연장 연쇄 실패 근본 수정] "끌어올리기 완료! 집주인 인증하면…" 안내창은 서버가 끌올을 마친 뒤에 비동기로 뜬다. 위에서 고정 0.5초+1.5초만 기다리고 한 번 확인하는 방식은
            # 안내창이 그보다 늦게 뜨면 놓치고, 놓친 창이 다음 매물의 검색창을 막았다(7번째 매물 직후 실제 발생 — 스크린샷·DOM 조회로 확인, 늦게 뜬 이유 자체는 직접 재현 못 함).
            # 그래서 안내창이 나타나는 신호를 최대 2.5초 기다린다(나타나면 즉시 다음으로 — 안 뜨는 매물은 이 시간만큼만 더 걸린다). 닫기는 아래 정리와 마지막 전체 정리가 맡는다.
            당근_안내창_출현_대기(driver, ('집주인', '끌어올리기 완료'), 최대초=2.5)
            time.sleep(0.3)
            try:
                # [2026-09-06 수정] 위와 동일한 이유로 @data-open도 인정한다.
                final_dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog' and (@data-state='open' or @data-open)]")
                if final_dialogs:
                    last_dialog = final_dialogs[-1]
                    try: last_title = last_dialog.find_element(By.XPATH, ".//h2").get_attribute("textContent").strip()
                    except: last_title = ""
                    if "집주인" in last_title or "인증" in last_title:
                        last_pass_btn = last_dialog.find_element(By.XPATH, ".//button[contains(text(), '다음에') or contains(text(), '나중에') or contains(text(), '닫기')]")
                        driver.execute_script("arguments[0].click();", last_pass_btn)
                        time.sleep(0.5)
            except: pass

            driver.implicitly_wait(0)
            for _ in range(2):
                try:
                    ghost_close_btn = driver.find_element(By.XPATH, "//div[@role='dialog']//button[@aria-label='닫기'] | //button[@aria-label='닫기']")
                    driver.execute_script("arguments[0].click();", ghost_close_btn)
                    time.sleep(0.4)
                except: break

            try: WebDriverWait(driver, 1).until(EC.invisibility_of_element_located((By.XPATH, "//div[contains(@class, 'bg-bg-overlay')]")))
            except:
                try: driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                except: pass
                time.sleep(0.3)
                
            driver.implicitly_wait(10)
            # [2026-11-22] 위 개별 정리가 한 창만 보고 끝나므로, 남은 창이 하나라도 있으면 전부 닫는다(닫기 계열 버튼만 누른다 — 당근_열린_팝업_모두_닫기 설명 참고).
            당근_열린_팝업_모두_닫기(driver)

            # 🚀 [치료 핵심] 정통 끌올 트랙에서도 원래 매물이 '숨김' 상태였다면 숨김해제 성공 명찰을 달아 내보냅니다!
            if current_status == "숨김":
                return "RESCUE_BUMP_SUCCESS"
            return "BUMP_SUCCESS"

    except Exception as global_error:
        # 🎯 [2026-09-06 수정 — 실사용 중 재현된 버그] 이 함수 전체를 감싸는 마지막 안전망인데
        # 아무것도 출력하지 않고 "FAIL"만 반환하고 있었다 — 실제 어느 단계에서 왜 실패했는지
        # 알 방법이 전혀 없어서, 새홈 541535(당근 3629260)가 '숨김' 상태로 방치된 원인을
        # 추적하다가 이 지점 자체가 문제라는 걸 발견했다. 원인 파악이 가능하도록 실제 예외와
        # 전체 traceback을 남긴다(호출자에게 보이는 반환값 "FAIL"은 그대로 유지 — 기존 분기
        # 로직을 건드리지 않는다).
        print(f"   [❌ 치명적 오류 - {ad_code}] 끌어올리기 마스터 엔진 전체 실패: {global_error}")
        print(traceback.format_exc())
        # [처리결과 가시화] 이 실패가 정말 예상 밖의 상황인지(예: 확인 팝업이 끝내 안 뜸), 아니면
        # 화면엔 뭔가 다른 게 떠 있었는데 코드가 못 알아본 건지 — 지금까지는 예외/traceback만
        # 남고 그 순간 화면이 어땠는지는 기록이 없어 매번 추정만 해야 했다(2026-09-22 실사용
        # 중 실제로 겪음). 실패 순간 화면을 저장해 다음엔 바로 확인할 수 있게 한다. 스크린샷
        # 저장 자체가 실패해도(드라이버 세션이 이미 죽은 경우 등) 원래 오류 보고를 막지 않는다.
        try:
            screenshot_dir = os.path.join('logs', 'screenshots')
            os.makedirs(screenshot_dir, exist_ok=True)
            screenshot_path = os.path.join(
                screenshot_dir,
                f"carrot_bump_dialog_timeout_{ad_code}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            )
            driver.save_screenshot(screenshot_path)
            print(f"   [🔍 실패 화면 저장 완료] {screenshot_path}")
        except Exception as 스크린샷_오류:
            print(f"   [❌ 실패 화면 저장도 실패] {스크린샷_오류}")
        return "FAIL"
    
def 데이터베이스_다중_가격스펙_전수조회(item_code, ad_site=None):
    """
    [소장님 기획 반영 - 다중 가격 스펙 범용 조회 엔진]
    광고사이트명(ad_site) 유무에 따라 매물번호(item_code)를 플랫폼 광고번호(ad_code) 혹은 
    내부 대표 매물번호(object_code_new)로 자동 판별하여 의뢰서의 모든 가격 사양을 분석 후 리턴합니다.
    """
    import pymysql
    import re
    
    유효가격목록 = []
    conn = None
    
    try:
        conn = pymysql.connect(
            host='obangkr.cafe24.com', user='obangkr', password='Ddhqkd!1', database='obangkr', charset='utf8'
        )
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        
        # 기본 마스터 조인 베이스 쿼리문 준비
        base_query = """
            SELECT o.object_ttype, c.request_term1,
                   c.request_deposit1, c.request_rent1, 
                   c.request_deposit2, c.request_rent2, 
                   c.request_deposit3, c.request_rent3, 
                   c.request_trading 
            FROM pr_externalad AS e
            JOIN pr_object AS o ON e.object_code_new = o.object_code_new
            JOIN pr_request_give AS c ON c.request_code = o.request_code AND c.give_del = 'N'
        """
        # [2026-11-08 수정] 예전엔 토지·건물·호실 그룹코드가 같은 의뢰 행을 "아무거나 1건(LIMIT 1)" 집었다.
        # 같은 호실에 삭제된 옛 의뢰(give_del='Y', 가격 빈칸)가 남아 있으면 그 행이 먼저 잡혀 가격이 있는데도
        # "유효한 가격 정보 없음"으로 연장이 취소됐다(당근 4639802 / 드라마타워 801호, 본섭 DB로 직접 확인:
        # 같은 호실그룹에 삭제 의뢰 221212_0700과 현재 의뢰 230211_0400이 함께 있었음).
        # 웹 화면(lib_external_ad.php의 pr_object.request_code = pr_request_give.request_code, give_del='N')과
        # 같은 기준으로 맞춘다 — 그룹코드 조인은 "같은 호실의 다른 의뢰"를 섞을 수 있어 쓰지 않는다.
        
        # 🎯 [소장님 지시 규칙] ad_site 존재 여부에 따른 동적 관문 분기 생성
        if ad_site and str(ad_site).strip():
            # 사이트명이 명시된 경우 (예: '당근') -> 기존의 외부 광고 코드 대조
            query = base_query + " WHERE e.ad_code = %s AND e.ad_site = %s LIMIT 1"
            cursor.execute(query, (str(item_code), str(ad_site)))
            log_label = f"{ad_site} 광고번호:{item_code}"
        else:
            # 사이트명이 없는 경우 -> 대표 내부 새홈 매물번호 직통 타격
            query = base_query + " WHERE e.object_code_new = %s LIMIT 1"
            cursor.execute(query, (str(item_code),))
            log_label = f"새홈 대표번호:{item_code}"
            
        row = cursor.fetchone()
        
        if row:
            term_months = int(re.sub(r'\D', '', str(row['request_term1']))) if row['request_term1'] else 12
            
            # ① 매매 금액 조건 추적 (0원 제외)
            if row.get('request_trading') and str(row['request_trading']).isdigit() and int(row['request_trading']) > 0:
                유효가격목록.append({"종류": "매매", "보증금": 0, "월세": 0, "매매가": int(row['request_trading'])})
            
            # ② 3쌍의 보증금/월세 임대료 다차원 전수 검사 (0원 제외)
            for i in range(1, 4):
                raw_deposit = row.get(f'request_deposit{i}')
                raw_rent = row.get(f'request_rent{i}')
                
                if raw_deposit or raw_rent:
                    deposit_val = int(raw_deposit) if str(raw_deposit).isdigit() else 0
                    rent_val = int(raw_rent) if str(raw_rent).isdigit() else 0
                    
                    if deposit_val > 0 or rent_val > 0:
                        if rent_val > 0 and term_months < 12 and deposit_val < (rent_val * 3):
                            유효가격목록.append({"종류": "단기", "보증금": deposit_val, "월세": rent_val, "매매가": 0})
                        elif rent_val > 0:
                            유효가격목록.append({"종류": "월세", "보증금": deposit_val, "월세": rent_val, "매매가": 0})
                        else:
                            유효가격목록.append({"종류": "전세", "보증금": deposit_val, "월세": 0, "매매가": 0})
                            
        cursor.close()
        print(f"   [🔎 DB 수집 스펙 완수 - {log_label}] 교차 대조용 유효 목표 가격 그룹: {유효가격목록}")
        return 유효가격목록
        
    except Exception as db_err:
        print(f"   [❌ 오류 - {item_code}] 다중 가격 DB 조회 실패: {db_err}")
        return 유효가격목록
    finally:
        if conn:
            conn.close()    

def 당근_끌어올리기_실행():
    print("당근_끌어올리기_실행")