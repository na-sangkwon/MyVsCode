#!/bin/bash
# fileName: OBJECT_update/entrypoint.sh
#
# 가상 디스플레이(Xvfb)를 먼저 띄운 뒤 두 가지 모드로 분기한다.
# - 기본(인자 없음): 무인 모드로 auto.py를 한 번 실행하고 끝난다. 나스 작업 스케줄러가
#   예약 시각에 이 컨테이너를 실행하는 것을 전제로 한다.
# - "login" 인자: 자동화를 실행하지 않고 크롬만 당근 로그인 화면으로 띄운 채 대기한다.
#   VNC(5900) 또는 noVNC 웹뷰어(7900)로 접속해 사람이 직접 당근 로그인(문자/QR 인증)을
#   완료하면, 그 세션이 daangn_profile 볼륨에 저장되어 이후 무인 실행 때 재사용된다.
# - "exec" 인자: 뒤에 오는 명령을 그대로 실행하고 끝난다(예: exec python nas_deploy_check.py
#   check). 나스 코드 반영 폴링 스크립트(nas_deploy_poll.sh)가 이 이미지 안의 pymysql로
#   운영 DB를 확인/기록할 때 쓴다 — Xvfb 등 다른 준비가 필요 없는 가벼운 작업이라 별도
#   분기로 뺐다.
# - "obs-full-scan" / "obs-full-scan-apply" 인자: 오부사 수동 전체 점검(확인 모드 / 적용) — 아래 분기 주석 참고.
# - "unattended-test <새홈번호,...>" 인자: 지정한 새홈번호의 당근 광고만 새벽 실행과 같은 경로로 갱신해 본다(아래 분기 주석 참고).
# - "observe" 인자: 당근 목록 전체를 "보기만" 하고 pr_log에 기록한다(observe_carrot_exposure.py —
#   당근 노출 규칙 규명용 관측, 2026-10-03). 새벽 5시 자동업데이트와 같은 크롬 프로필을 쓰므로
#   DSM 작업 스케줄러에서 새벽 4~7시대를 피해 3시간마다 등록한다(겹치면 그 파일이 스스로 건너뛴다).
set -e

export DISPLAY=:99
Xvfb :99 -screen 0 1600x900x24 &
sleep 1

# pyautogui(obang_worker.py가 의존)가 마우스 위치 확인을 위해 X 디스플레이에 붙을 때
# ~/.Xauthority 파일이 없으면 FileNotFoundError로 죽는다(2026-08-30 실제로 재현).
# Xvfb를 인증 없이 띄웠으니(-auth 옵션 없음) 빈 파일만 있으면 충분하다.
export XAUTHORITY=/root/.Xauthority
touch "$XAUTHORITY"

# 크롬은 프로필 폴더에 Singleton* 잠금 파일을 만들고 정상 종료할 때 지운다. 컨테이너는 매번 호스트명이
# 달라서, 이전 컨테이너가 크롬을 정상 종료하지 못하고 사라지면(강제 종료 등) 새 컨테이너의 크롬은 그 잠금을
# "다른 컴퓨터가 쓰는 중"으로 보고 열리지 않는다(2026-12-04 실제 로그: process_singleton_posix.cc 오류).
# 크롬이 직접 해결해주지 않으므로 시작 전에 치운다 — 종료 시점에 치우는 방식은 강제 종료되면 실행되지 않아 못 쓴다.
# 단, 다른 컨테이너(새벽 자동업데이트·observe·로그인 모드)가 같은 프로필을 실제로 쓰는 중이라면 잠금을 지우면
# 그 크롬이 깨진다. 다른 컨테이너의 프로세스는 여기서 볼 수 없으므로, 잠금이 60분 넘게 묵었을 때만
# "주인이 죽은 잠금"으로 보고 지운다(자동업데이트 실행은 15분 안팎). 이 기준은 직접 측정한 값이 아니라 추정한 값이다.
# observe_carrot_exposure.py::프로필_사용중인지()는 같은 잠금 파일을 "쓰는 중이면 크롬을 띄우지 않는" 반대 용도로 본다.
# 로그인 모드와 새벽 자동업데이트(기본 모드) 두 곳이 같은 프로필을 쓰므로 함수 하나로 두고 둘 다 부른다.
PROFILE_DIR=/app/OBJECT_update/daangn_profile
clear_stale_chrome_lock() {
    if [ -n "$(find "$PROFILE_DIR" -maxdepth 1 -name SingletonLock 2>/dev/null)" ]; then
        if [ -n "$(find "$PROFILE_DIR" -maxdepth 1 -name SingletonLock -mmin +60 2>/dev/null)" ]; then
            echo "오래된 크롬 잠금 파일(60분 초과)을 지우고 크롬을 엽니다."
            find "$PROFILE_DIR" -maxdepth 1 -name 'Singleton*' -delete
        else
            echo "⚠️ 크롬 잠금 파일이 60분 안에 만들어졌습니다. 다른 크롬이 쓰는 중일 수 있어 지우지 않습니다."
            echo "   크롬이 열리지 않으면 다른 작업이 끝난 뒤 다시 실행하세요."
        fi
    fi
}

if [ "$1" = "exec" ]; then
    shift
    exec "$@"
elif [ "$1" = "login" ]; then
    echo "=== VNC 로그인 모드 ==="
    echo "브라우저에서 http://<나스IP>:7900 으로 접속해 당근마켓 로그인을 완료하세요."
    echo "로그인이 끝나면 이 컨테이너를 중지(docker compose down)하면 됩니다."
    x11vnc -display :99 -forever -shared -rfbport 5900 -nopw &
    websockify --web=/usr/share/novnc/ 7900 localhost:5900 &

    clear_stale_chrome_lock

    # 크롬을 백그라운드로 띄우고 종료 신호(컨테이너 중지)를 크롬에 직접 전달한다. 그냥 foreground로 두면 중지할 때
    # 크롬이 정리 시간을 못 받고 강제 종료되어, 잠금 파일이 남고 로그인 쿠키가 저장되기 전에 끊길 수 있다.
    google-chrome --no-sandbox --disable-dev-shm-usage --disable-gpu --disable-software-rasterizer --user-data-dir="$PROFILE_DIR" "https://realty.daangn.com/ceo/home" &
    CHROME_PID=$!
    trap 'kill -TERM "$CHROME_PID" 2>/dev/null; wait "$CHROME_PID" || true' TERM INT
    wait "$CHROME_PID" || true
elif [ "$1" = "unattended-test" ]; then
    # 지정한 새홈번호의 당근 광고만 새벽 실행과 같은 코드·같은 NAS 로그인으로 갱신해 본다(2026-12-23). 새로 올린 광고는 광고시작 14일 경과
    # 조건에 안 걸려 새벽 실행으로는 갱신되는지 볼 수 없어서 만들었다. 사용법: run_scheduled.sh unattended-test 561939,603169
    # 결과 로그는 새벽 실행 로그(unattended_run.log)와 섞이지 않게 별도 파일에 남기고, 운영 상태(결과 카드·거래완료 기준일·알림)는 바꾸지 않는다.
    # 새벽 실행과 같은 크롬 프로필을 쓰므로 같은 방식으로 묵은 잠금을 먼저 치운다 — 단, 새벽 4~7시대에는 돌리지 말 것(겹치면 서로의 크롬이 깨진다).
    if [ -z "$2" ]; then
        echo "사용법: unattended-test <새홈번호,새홈번호,...>  예) unattended-test 561939,603169" >&2
        exit 1
    fi
    clear_stale_chrome_lock
    python auto.py --unattended /app/OBJECT_update/logs/unattended_test_run.log --only-codes "$2"
elif [ "$1" = "observe" ]; then
    python observe_carrot_exposure.py
elif [ "$1" = "obs-full-scan" ]; then
    # 오부사 수동 전체 점검(확인 모드) — 기간 제한 없이 DB의 거래완료·삭제 매물 전체를 오부사와 대조해 처리 대상 목록만 로그로
    # 보여준다(사이트·DB에 아무것도 쓰지 않음). 매일 자동 실행은 설정 기간 내 변경분만 처리하므로 필요할 때만 사람이 돌린다.
    python auto.py --obs-full-scan
elif [ "$1" = "obs-full-scan-apply" ]; then
    # 위 확인 모드로 대상 목록을 본 뒤 실제로 처리(비공개·삭제)할 때만 돌린다.
    python auto.py --obs-full-scan --apply
else
    # 설정값은 이제 파일이 아니라 cafe24 환경설정 카드가 쓰는 pr_config(운영 DB)에서 직접 읽는다
    # (2026-08-30, web_config Flask 앱 폐기와 함께 전환).
    # 2026-12-13 새벽 실행이 크롬 시작 단계에서 멈춘 사례(전날 로그인 컨테이너가 강제 종료되어 잠금이 남음)를 막으려고 실행 전에 정리한다.
    clear_stale_chrome_lock
    python auto.py --unattended /app/OBJECT_update/logs/unattended_run.log
fi
