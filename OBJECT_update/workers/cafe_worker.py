# fileName: OBJECT_update/workers/cafe_worker.py
"""
오산인 카페(네이버 카페 "오산사람들") 글 자동 삭제 — 거래완료·삭제된 매물의 카페 글을 자동업데이트가 지운다.

[왜 이 파일이 따로 있나] 오방·당근·오부사는 사이트별 워커 파일(obang_worker / carrot_worker / obs_worker)로 나뉘어 있어,
같은 구조로 카페 워커를 따로 둔다. 카페 글은 pr_externalad가 아니라 pr_log의 발행·삭제 이력으로만 관리되는 "내부 채널"이라(PHP
core/lib/lib_external_ad.php 의 getNaverCafePostHistory / listNaverCafePostsToDelete / saveNaverCafePostDeleteResult),
그 이력을 읽고 쓰는 규칙을 이 파일이 파이썬으로 따로 들고 있다.
⚠️ [동기화 주의] 아래 세 가지는 PHP와 같은 규칙을 공유한다 — 한쪽만 고치면 화면(광고관리)과 자동 삭제가 어긋난다:
  ① 이력 문구 형식 "네이버카페 올림/삭제 — 글주소 … / 광고번호 … / 카페 … · 게시판 … / 확인 …" (읽기: _살아있는_글_조회, 쓰기: _삭제_이력_남기기)
  ② 오산인 카페 번호 29228435 (PHP getOsaninCafeId)
  ③ 삭제 호출 방식(POST apis.naver.com/cafe-web/cafe-mobile/ArticleDelete.json, 조회 404로 삭제 확인 — 크롬확장 background.js navercafeDeleteOneArticleDirect)

[삭제 주체] NAS 크롬 프로필(daangn_profile)에 로그인돼 있는 네이버 계정이다. 코드에는 아이디·비밀번호를 두지 않는다 — 사람이 NAS 크롬에서
한 번 로그인해 두면 세션이 프로필에 남는 기존 방식(당근·오방 로그인)과 같다. 로그인이 안 돼 있으면 한 건도 지우지 않고 "보류"로 센다.
광고관리 화면의 수동 [글 삭제]는 "올린 담당자만" 규칙이 있지만, 자동 삭제는 거래완료·삭제된 매물의 글만 대상이라 그 규칙(실수로 남의 살아있는
매물 글을 지우는 사고 방지)이 필요 없다 — 대신 삭제 직전에 DB에서 매물이 여전히 거래완료·삭제 상태인지 다시 확인한다.
"""
import re
import time
import datetime

import pymysql

오산인_카페번호 = '29228435'
_글주소_패턴 = re.compile(r'^https://cafe\.naver\.com/ca-fe/cafes/(\d+)/articles/(\d+)$')
# 한 번의 실행에서 지우는 최대 글 수 — 처음 켠 날 쌓여 있던 글이 한꺼번에 지워지거나 네이버에 연속 호출이 몰리는 것을 막는다(남은 글은 다음 실행이 이어서 지운다).
한번에_지울_최대_글수 = 30


class OsaninCafeAutomationWorker:
    def __init__(self, driver, obangData, target_mode, progress_callback=None, unattended=False):
        self.driver = driver
        self.data = obangData
        self.target_mode = target_mode
        self.progress_callback = progress_callback or (lambda *a, **k: None)
        self.unattended = unattended
        self.조치필요_목록 = []   # 다른 워커와 같은 모양을 맞추기 위한 자리 — 카페 글 삭제 실패는 거래완료 처리 기준일을 막지 않는다(비공개와 달리 광고가 계속 노출되지 않음)
        self.삭제완료 = 0
        self.이미없음 = 0
        self.보류 = 0
        self.실패 = 0
        self.보류_사유 = ''
        self._로그인진단_완료 = False   # 실행당 한 번만 로그인 상태를 진단해 로그에 남긴다
        self._로그인쿠키_없음 = False

    # ── DB ────────────────────────────────────────────────────────────────────────────────────────
    def _DB연결(self):
        # 접속 정보는 auto.py::obang_data가 만들어 둔 연결 생성 함수를 쓴다(새 코드에 비밀번호를 또 적지 않기 위함).
        return self.data['DB연결']()

    def _삭제_대상_매물_조회(self, 연결):
        """
        카페 글이 남아 있을 수 있는 "거래완료 또는 삭제된" 매물의 새홈번호 목록.
        거래완료 = 내놓기 의뢰 상태가 '성공'·'실패'(auto.py::obang_data의 거래완료 조회와 같은 조건 — ⚠️ 동기화), 삭제 = 의뢰·매물이 모두 삭제 상태.
        기간 조건은 두지 않는다: 오방·당근 비공개는 "수정일이 기간 안인 건"만 잡아 며칠 놓치면 밀리지만, 카페 글은 "아직 지우지 않은 글이 있는 매물"
        (거래완료는 pr_object.cafe_live_cnt>0)이라는 조건 자체가 처리하면 사라지는 대기열이라 기간으로 자를 이유가 없다.
        삭제된 매물은 cafe_live_cnt를 갱신하지 않으므로(PHP refreshObjectCafeLiveCnt가 object_del='N'만 갱신) 카페 글 이력이 있는 것만 이력으로 걸러낸다.
        [2026-12-28 추가] 의뢰는 살아 있는데 매물만 숨겨진 채 성공·실패로 끝난 경우(필지 변경 뒤 방치)도 이력 쪽에서 함께 찾는다
        (auto.py::숨긴채_종료된_매물_조회와 같은 기준 — ⚠️ 동기화).
        """
        커서 = 연결.cursor()
        커서.execute("""SELECT DISTINCT o.object_code_new FROM pr_request p
                        JOIN pr_request_give c ON p.request_code = c.request_code
                        JOIN pr_object o ON o.object_del = 'N' AND o.land_group_code = c.land_group_code
                             AND o.building_group_code = c.building_group_code AND o.room_group_code = c.room_group_code
                        WHERE p.request_del = 'N' AND p.request_main <> '전체' AND p.tr_type = '내놓기'
                          AND p.request_status IN ('성공','실패') AND o.cafe_live_cnt > 0""")
        코드들 = {str(행[0]) for 행 in 커서.fetchall()}
        커서.execute("""SELECT DISTINCT l.log_item FROM pr_log l
                        JOIN pr_object o ON o.object_code_new = l.log_item
                        JOIN pr_request p ON p.request_code = o.request_code
                        WHERE l.log_target = 'object' AND l.log_value LIKE '네이버카페 올림%'
                          AND o.object_del = 'Y' AND (p.request_del = 'Y' OR (p.tr_type = '내놓기' AND p.request_status IN ('성공','실패')))""")
        코드들 |= {str(행[0]) for 행 in 커서.fetchall()}
        커서.close()
        return sorted(코드들)

    def _아직_거래완료_또는_삭제인가(self, 연결, 새홈번호):
        """삭제 직전 재확인 — 후보를 뽑은 뒤 그 사이에 매물이 되살아났으면(거래완료 취소·삭제 복구) 지우지 않는다."""
        커서 = 연결.cursor()
        커서.execute("""SELECT o.object_del, p.request_del, p.request_status FROM pr_object o
                        JOIN pr_request p ON p.request_code = o.request_code WHERE o.object_code_new = %s""", (새홈번호,))
        행 = 커서.fetchone()
        if not 행:
            커서.close()
            return False
        if 행[0] == 'Y' and (행[1] == 'Y' or 행[2] in ('성공', '실패')):
            커서.close()
            return True
        # 삭제가 아니면 거래완료(성공·실패)여야 한다. request_code가 같은 매물이 의뢰 하나에 묶이는 것은 아니라(여러 매물이 한 의뢰),
        # 위 후보 조회와 같은 그룹 조인으로 다시 확인한다.
        커서.execute("""SELECT COUNT(*) FROM pr_request p
                        JOIN pr_request_give c ON p.request_code = c.request_code
                        JOIN pr_object o ON o.object_del = 'N' AND o.land_group_code = c.land_group_code
                             AND o.building_group_code = c.building_group_code AND o.room_group_code = c.room_group_code
                        WHERE o.object_code_new = %s AND p.request_del = 'N' AND p.request_main <> '전체' AND p.tr_type = '내놓기'
                          AND p.request_status IN ('성공','실패')""", (새홈번호,))
        결과 = 커서.fetchone()[0] > 0
        커서.close()
        return 결과

    def _살아있는_글_조회(self, 연결, 새홈번호):
        """
        이 매물의 오산인 카페 글 중 아직 지우지 않은 것 — PHP getNaverCafePostHistory + listNaverCafePostsToDelete와 같은 규칙.
        "올림" 기록의 글주소 중, 같은 글주소의 "삭제 — "(실패 기록 "삭제 실패 — "는 제외) 기록이 없는 것.
        :return: [{'글주소','글번호','카페','게시판'}] 최신순
        """
        커서 = 연결.cursor()
        커서.execute("SELECT log_value FROM pr_log WHERE log_target='object' AND log_item=%s AND log_value LIKE '네이버카페 삭제 — %%' ORDER BY log_no DESC LIMIT 500", (새홈번호,))
        지운글주소 = set()
        for (값,) in 커서.fetchall():
            m = re.search(r'글주소 (\S+)', 값 or '')
            if m:
                지운글주소.add(m.group(1))
        커서.execute("SELECT log_value FROM pr_log WHERE log_target='object' AND log_item=%s AND log_value LIKE '네이버카페 올림%%' ORDER BY log_no DESC LIMIT 200", (새홈번호,))
        글들 = []
        for (값,) in 커서.fetchall():
            값 = 값 or ''
            주소 = re.search(r'글주소 (\S+)', 값)
            if not 주소 or 주소.group(1) in 지운글주소:
                continue
            m = _글주소_패턴.match(주소.group(1))
            if not m or m.group(1) != 오산인_카페번호:   # 다른 카페 글은 우리가 "내부 채널"로 관리하는 대상이 아니다
                continue
            위치 = re.search(r' / 카페 (.*?) · 게시판 (.*?) / 확인', 값)
            글들.append({'글주소': 주소.group(1), '글번호': m.group(2),
                        '카페': 위치.group(1) if 위치 else '', '게시판': 위치.group(2) if 위치 else ''})
        커서.close()
        return 글들

    def _삭제_이력_남기기(self, 연결, 새홈번호, 글, 이미없음):
        """PHP saveNaverCafePostDeleteResult가 남기는 "네이버카페 삭제" 기록과 같은 형식으로 남긴다(광고관리 화면의 글 상태·관리이력이 이것을 읽는다)."""
        지금 = datetime.datetime.now()
        정리 = lambda s: str(s or '').replace(' / ', ' ').replace(' — ', ' ').replace('\n', ' ').replace('\r', ' ').strip()
        값 = (f"네이버카페 삭제 — 글주소 {글['글주소']} / 광고번호 {글['글번호']} / 카페 {정리(글['카페'])} · 게시판 {정리(글['게시판'])} / 확인 {지금.strftime('%Y-%m-%d %H:%M')}"
              + (" / 이미 지워져 있었음" if 이미없음 else "") + " / 자동업데이트")
        커서 = 연결.cursor()
        커서.execute("""INSERT INTO pr_log (log_target, log_item, log_value, admin_id, log_wdate, log_wtime)
                        VALUES ('object', %s, %s, 'SYSTEM', %s, %s)""", (새홈번호, 값, 지금.date().isoformat(), 지금.strftime('%H:%M:%S')))
        # 목록 아이콘이 읽는 "오산인 카페 글 수"를 남은 글 수로 맞춘다. PHP와 달리 매물수정일(updateGiveObjectModifiedDate)은 올리지 않는다 —
        # 자동 정리가 수정일을 올리면 거래완료 대상 기간(수정일 기준)에 매번 다시 잡혀 오방·당근 처리 대상이 불필요하게 늘어난다.
        남은 = min(len(self._살아있는_글_조회(연결, 새홈번호)), 255)
        커서.execute("UPDATE pr_object SET cafe_live_cnt = %s WHERE object_del = 'N' AND object_code_new = %s AND cafe_live_cnt != %s", (남은, 새홈번호, 남은))
        연결.commit()
        커서.close()

    # ── 네이버 ────────────────────────────────────────────────────────────────────────────────────
    _조회_스크립트 = """
        const done = arguments[arguments.length - 1];
        fetch(arguments[0], {credentials: 'include'}).then(r => r.text().then(t => done([r.status, t.slice(0, 200)]))).catch(e => done([0, String(e)]));
    """
    _삭제_스크립트 = """
        const done = arguments[arguments.length - 1];
        fetch('https://apis.naver.com/cafe-web/cafe-mobile/ArticleDelete.json', {
            method: 'POST', credentials: 'include',
            headers: {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'},
            body: 'cafeId=' + arguments[0] + '&articleId=' + arguments[1] + '&requestFrom=A'
        }).then(r => r.text().then(t => done([r.status, t.slice(0, 300)]))).catch(e => done([0, String(e)]));
    """

    @staticmethod
    def _글조회주소(글번호):
        return f"https://apis.naver.com/cafe-web/cafe-articleapi/v2.1/cafes/{오산인_카페번호}/articles/{글번호}?query=&useCafeId=true&requestFrom=A"

    def _글_상태와_응답본문(self, 글번호):
        상태, 본문 = self.driver.execute_async_script(self._조회_스크립트, self._글조회주소(글번호))
        return 상태, re.sub(r'\s+', ' ', str(본문 or '')).strip()

    def _네이버_로그인_진단(self):
        """
        지금 열린 네이버 화면 기준으로 "로그인돼 있는가"를 근거와 함께 돌려준다. :return: (로그인됨, 진단문장)
        글 조회가 200이어도 로그인 증거가 아니다 — 공개 글은 로그인 없이도 읽히는데, 삭제만 거절돼 "삭제 호출 200인데 글이 남음"으로 나타났다(2026-12-11 실제 로그).
        그래서 네이버 로그인 쿠키(NID_AUT·NID_SES)의 유무로 판단한다. 값은 읽지도 남기지도 않고 이름의 유무만 쓴다.
        """
        쿠키이름들 = {c.get('name') for c in self.driver.get_cookies()}
        있음 = lambda 이름: '있음' if 이름 in 쿠키이름들 else '없음'
        로그인됨 = 'NID_AUT' in 쿠키이름들 and 'NID_SES' in 쿠키이름들
        제목 = re.sub(r'\s+', ' ', self.driver.title or '').strip()[:40]
        return 로그인됨, f"네이버 로그인 진단 — 로그인쿠키 NID_AUT {있음('NID_AUT')} · NID_SES {있음('NID_SES')} / 열린주소 {self.driver.current_url} / 화면제목 {제목!r}"

    def _카페_화면_열기(self, 글):
        # 확장프로그램과 같은 이유로 지울 글의 주소로 연다 — 카페 첫 화면은 다른 도메인(section.cafe.naver.com)으로 넘어가 같은 출처 요청이 안 된다.
        self.driver.get(글['글주소'])
        time.sleep(2)

    def _글_삭제(self, 글):
        """
        :return: ('deleted'|'already_gone'|'failed'|'login', 설명)  — 'login'은 네이버 로그인이 안 돼 있거나 권한이 없는 경우(이후 글도 같은 이유로 막히니 호출한 쪽이 멈춘다)
        """
        번호 = 글['글번호']
        앞, 앞본문 = self._글_상태와_응답본문(번호)
        if 앞 == 404:
            return 'already_gone', '이미 지워져 있었습니다'
        if 앞 in (401, 403):
            return 'login', f'글을 읽지 못했습니다(HTTP {앞}, 응답 {앞본문!r}) — NAS 크롬에 네이버 로그인이 안 돼 있거나 이 계정에 권한이 없습니다'
        if 앞 != 200:
            return 'failed', f'글 조회 실패(HTTP {앞}, 응답 {앞본문!r})'
        if self._로그인쿠키_없음:
            return 'login', '네이버 로그인 쿠키(NID_AUT·NID_SES)가 없어 삭제를 시도하지 않았습니다 — NAS 크롬에서 네이버 로그인이 필요합니다'
        삭제상태, 삭제본문 = self.driver.execute_async_script(self._삭제_스크립트, 오산인_카페번호, 번호)
        삭제본문 = re.sub(r'\s+', ' ', str(삭제본문 or '')).strip()
        뒤, 뒤본문 = self._글_상태와_응답본문(번호)
        if 뒤 == 404:
            return 'deleted', '삭제했습니다'
        # 응답 본문을 그대로 남기는 이유: 삭제가 거절돼도 HTTP는 200일 수 있어 상태코드만으로는 거절 사유(로그인·권한·형식 오류)를 구분할 수 없다.
        return 'failed', f'삭제 호출(HTTP {삭제상태}, 응답 {삭제본문!r}) 뒤에도 글이 남아 있습니다(조회 HTTP {뒤})'

    # ── 실행 ──────────────────────────────────────────────────────────────────────────────────────
    def _문제_알리기(self, 순번, 총, 문구):
        # print만 하면 NAS의 실행 로그 파일(unattended_run.log)에 남지 않는다 — 그 파일에는 진행 콜백(log)으로 보낸 줄만 들어간다.
        # 12/05~12/09 새벽 "실패 3 / 실패 2"의 사유가 로그에 없어 원인을 못 찾았던 일의 재발 방지: 실패·보류 사유는 콜백으로도 보낸다.
        print(문구)
        self.progress_callback(순번, 총, 문구)

    def run(self):
        """
        :return: (삭제완료, 이미없음, 보류, 실패) — 보류는 이번에 시도하지 못한 글 수(네이버 로그인 필요 · 한 번에 지울 수 상한 초과)
        """
        if self.target_mode not in ('all', 'close_only'):
            return 0, 0, 0, 0   # 거래완료·삭제를 안 도는 모드(업데이트만)에서는 카페 글도 건드리지 않는다
        self.driver.set_script_timeout(30)
        연결 = self._DB연결()
        try:
            새홈번호들 = self._삭제_대상_매물_조회(연결)
            대기_글 = []   # [(새홈번호, 글)]
            for 새홈번호 in 새홈번호들:
                for 글 in self._살아있는_글_조회(연결, 새홈번호):
                    대기_글.append((새홈번호, 글))
            print(f"\n=== 오산인 카페 글 삭제 시작 (대상 매물 {len(새홈번호들)}건 · 지울 글 {len(대기_글)}개) ===")
            if not 대기_글:
                return 0, 0, 0, 0
            if len(대기_글) > 한번에_지울_최대_글수:
                self.보류 += len(대기_글) - 한번에_지울_최대_글수
                print(f"   [⏸️ 카페 글 {self.보류}개는 다음 실행으로 미룸] 한 번에 지우는 상한({한번에_지울_최대_글수}개)을 넘었습니다")
                대기_글 = 대기_글[:한번에_지울_최대_글수]
            for 순번, (새홈번호, 글) in enumerate(대기_글, 1):
                self.progress_callback(순번, len(대기_글), f"🗑️ 오산인 카페 글 삭제 중... ({순번}/{len(대기_글)}번째)")
                try:
                    if not self._아직_거래완료_또는_삭제인가(연결, 새홈번호):
                        self.보류 += 1
                        self._문제_알리기(순번, len(대기_글), f"   [⏸️ 카페 글 삭제 보류 - 매물 {새홈번호}] 직전 재확인에서 거래완료·삭제 상태가 아님(되살아난 매물)")
                        continue
                    self._카페_화면_열기(글)
                    if not self._로그인진단_완료:
                        self._로그인진단_완료 = True
                        로그인됨, 진단문 = self._네이버_로그인_진단()
                        self._문제_알리기(순번, len(대기_글), f"   [🔎 {진단문}]")
                        self._로그인쿠키_없음 = not 로그인됨   # 이미 지워진 글(404)은 로그인 없이도 이력 정리가 되므로 여기서 멈추지 않고, 실제 삭제가 필요한 글에서만 멈춘다(_글_삭제)
                    결과, 설명 = self._글_삭제(글)
                    if 결과 in ('deleted', 'already_gone'):
                        self._삭제_이력_남기기(연결, 새홈번호, 글, 결과 == 'already_gone')
                        if 결과 == 'deleted':
                            self.삭제완료 += 1
                        else:
                            self.이미없음 += 1
                        print(f"   [✅ 카페 글 {설명} - 매물 {새홈번호}] {글['글주소']}")
                    elif 결과 == 'login':
                        # 로그인 문제는 글마다 같은 결과라 첫 건에서 멈춘다 — 남은 글은 모두 보류로 센다.
                        self.보류 += len(대기_글) - 순번 + 1
                        self.보류_사유 = '네이버 로그인 필요'
                        self._문제_알리기(순번, len(대기_글), f"   [⏸️ 카페 글 삭제 중단 - 매물 {새홈번호}] {설명}")
                        break
                    else:
                        self.실패 += 1
                        self._문제_알리기(순번, len(대기_글), f"   [❌ 카페 글 삭제 실패 - 매물 {새홈번호}] {설명} / {글['글주소']}")
                except Exception as 오류:
                    self.실패 += 1
                    self._문제_알리기(순번, len(대기_글), f"   [❌ 카페 글 삭제 오류 - 매물 {새홈번호}] {type(오류).__name__}: {str(오류)[:200]}")
                time.sleep(0.7)   # 연달아 보내지 않는다(확장과 같은 간격)
        finally:
            연결.close()
        return self.삭제완료, self.이미없음, self.보류, self.실패
