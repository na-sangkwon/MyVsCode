import sys
print(sys.executable)
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QPushButton, QTextEdit, QVBoxLayout, QLineEdit, QHBoxLayout, QGridLayout, QMessageBox, QRadioButton, QButtonGroup, QComboBox
from PyQt5.QtCore import QSettings, Qt, QEvent, pyqtSignal
import obang, obs, hanbang, naver, zigbang, register, deunggi, dabang, daangn
import object_data, threading
import pyautogui
import time

# [2026-09-08 추가 — 사용자 요청] '등기부등본' 버튼이 deunggi.py 대신 iros_document_issue.py(웹
# 테스트페이지 "셀레니움으로 발급"과 동일한 로직)를 타도록 통합 — 로그인/발급값조회/결과기록에 필요.
import iros_document_issue
import urllib.request
import urllib.parse
import http.cookiejar
import json
import traceback
import datetime
import os

# core/config.php의 $CFG['local_helper']['service_token'], local_helper/main.py의
# IROS_SERVICE_TOKEN, test_iros_manual.py의 같은 이름 상수와 반드시 같은 값이어야 한다
# (하나를 바꾸면 넷 다 같이 바꿀 것).
IROS_SERVICE_TOKEN = '51b5f2f355a2e3958e6d5e9a744ab00b53cd181c3a9864ac'

from PyQt5.QtWidgets import QMessageBox
from naver import NaverThread

class MyApp(QWidget):
  # # 시그널 정의
  # show_confirmation_signal = pyqtSignal()
  
  def __init__(self):
    super().__init__()
    self.queryData = {}
    self.initUI() #인터페이스를 초기화
    self.user = { #딕셔너리를 생성하여 사용자 ID와 PW를 저장
      'id':self.idInput.text(),
      'pw':self.pwInput.text()
    }

  def obangThread(self):
    objectNumbers = self.objectInput.text()
    print(f"objectNumbers: {objectNumbers}")
    objectNumber = objectNumbers.split(',')

    # objectNumber 배열의 길이 확인
    최대등록가능개수 = "30"
    if len(objectNumber) > int(최대등록가능개수):
        pyautogui.alert(f"등록요청 매물개수: {len(objectNumber)}개\n\n최대 {최대등록가능개수}개의 매물만 일괄등록 가능합니다.")
        return  # 함수 종료
    threads = []
    for object_code in objectNumber:
      # print(f"object_code: {object_code}")
      if len(objectNumber) != 1 : #일괄등록
        thread_o = threading.Thread(target=self.onObang, args=(object_code,'Y'))  # 필요한 인자를 args 튜플로 전달
        thread_o.daemon = True
        threads.append(thread_o)
        thread_o.start()
        time.sleep(10)
      else: #단일등록
        self.onObjectClick()
        thread_o = threading.Thread(target=self.onObang) #새로운 스레드 객체를 생성
        thread_o.daemon = True
        threads.append(thread_o)
        thread_o.start()
    
    if len(objectNumber) != 1 :    
      # 모든 스레드의 완료를 기다립니다.
      for t in threads:
          t.join()
      pyautogui.alert("모든 매물 등록이 완료되었습니다.")  # 모든 스레드 완료 후 메시지 표시

  def obsThread(self):
    thread_n = threading.Thread(target=self.onObs)
    thread_n.daemon = True
    thread_n.start()

  # naver.py에서 NaverThread 가져오기
  def naverThread(self):
    # thread_n = threading.Thread(target=self.onNaver)
    # thread_n.daemon = True
    # thread_n.start()
    self.onObjectClick()

    # NaverThread 생성
    self.thread = NaverThread(self.queryData, self.user)
    self.thread.ask_confirmation.connect(self.show_confirmation)
    self.thread.finished.connect(self.on_naver_finished)
    self.thread.start()

  def show_confirmation(self, message):
      # 메인 스레드에서 확인 메시지 띄우기
      response = QMessageBox.question(
          self,
          "확인",
          message,
          QMessageBox.Yes | QMessageBox.No
      )
      # 사용자 응답을 스레드로 전달
      self.thread.send_response(response == QMessageBox.Yes)

  def on_naver_finished(self, success):
      # 스레드 작업 완료 후 처리
      try:
          if success:
              if self.objectInput.text().strip(): #특정매물번호로 네이버등록시
                  QMessageBox.information(self, "완료", "네이버 매물 등록이 완료되었습니다.")
          else:
              QMessageBox.warning(self, "중단", "네이버 매물 등록이 중단되었습니다.")
      except Exception as e:
          print(f"on_naver_finished 예외 발생: {e}")      
      # if success:
      #     if self.objectInput.text().strip(): #특정매물번호로 네이버등록시
      #       QMessageBox.information(self, "완료", "네이버 매물 등록이 완료되었습니다.")
      # else:
      #     QMessageBox.warning(self, "중단", "네이버 매물 등록이 중단되었습니다.")


  def hanbangThread(self):
    thread_n = threading.Thread(target=self.onHanbang)
    thread_n.daemon = True
    thread_n.start()

  def zigbangThread(self):
    thread_n = threading.Thread(target=self.onZigbang)
    thread_n.daemon = True
    thread_n.start()

  def dabangThread(self):
    thread_n = threading.Thread(target=self.onDabang)
    thread_n.daemon = True
    thread_n.start()

  def daangnThread(self):
    thread_n = threading.Thread(target=self.onDaangn)
    thread_n.daemon = True
    thread_n.start()  

  def BuildingRegisterThread(self):
    thread_n = threading.Thread(target=self.onBuildingRegister)
    thread_n.daemon = True
    thread_n.start()

  def RegistrationCertThread(self):
    thread_n = threading.Thread(target=self.onRegistrationCert)
    thread_n.daemon = True
    thread_n.start()

  def initUI(self):
    
    settings = QSettings('NSGMacro', 'nsg') # 'NSGMacro' 앱의 설정 파일을 로드
    userId = settings.value('userId')
    userPw = settings.value('userPw')
    # userId = 'lode' #테스트용 아이디
    # userPw = '1052!'

    self.objectLabel = QLabel('새홈 번호: ')
    self.objectInput = QLineEdit(self)
    self.objectInput.setText('10385') # 10172 745958 705914
    # self.objectInput.setText('670983,343799,248831') # 10172 543937
    self.objectInput.textChanged.connect(self.update_button_state) #self.objectInput의 textChanged 시그널을 self.update_button_state 슬롯에 연결
    self.objectInput.selectAll() #모든 텍스트를 선택
    self.objectInput.mousePressEvent = self.focusObjInput #self.objectInput 위젯의 mousePressEvent 이벤트를 재정의하여 클릭 시 모든 텍스트를 선택하도록 설정

    self.objectInput.setFocus()  # objectInput 위젯에 초기 포커스 설정

    self.objectBtn = QPushButton('불러오기',self)
    self.objectBtn.clicked.connect(self.onObjectClick) #self.objectBtn 위젯의 clicked 시그널을 self.onObjectClick 슬롯에 연결합니다.

    self.idLabel = QLabel('프로중개인ID: ')
    self.idInput = QLineEdit(self)
    self.idInput.setText(userId) #self.idInput 위젯의 초기 텍스트를 userId로 설정
    self.idInput.textChanged.connect(self.updateId) #self.idInput 위젯의 textChanged 시그널을 self.updateId 슬롯에 연결

    self.pwLabel = QLabel('PW: ')
    self.pwInput = QLineEdit(self)
    self.pwInput.setEchoMode(QLineEdit.Password) # 패스워드 입력 시 별표 표시
    self.pwInput.setText(userPw)
    self.pwInput.textChanged.connect(self.updatePw)

    # [2026-09-08 추가 — 사용자 요청] '등기부등본' 버튼(iros_document_issue.py)이 발급값을 어느
    # 서버(테섭/본섭)에서 조회할지 — 프로중개인ID/PW 로그인도 이 서버로 보낸다. 실사용은 실제
    # 데이터가 있는 본섭이 기본이다.
    self.serverLiveRadio = QRadioButton('본섭')
    self.serverLiveRadio.setChecked(True)
    self.serverTestRadio = QRadioButton('테섭')
    self.serverRadioGroup = QButtonGroup(self)
    self.serverRadioGroup.addButton(self.serverLiveRadio)
    self.serverRadioGroup.addButton(self.serverTestRadio)

    # [2026-09-09 추가 — 사용자 요청] '등기부등본' 버튼의 진행 단계를 고르는 드롭다운 — 웹
    # 테스트페이지(document_issue_test.php)의 체크박스 3개(신청확인 자동 진행/조회만 진행/결제까지만
    # 진행)와 같은 의미를 하나로 합쳤다. 각 항목의 데이터는 (lookup_only, stop_before_view, auto_confirm)
    # 튜플이며, RegistrationCertThread()가 그대로 옵션에 넣는다. 기본 선택(2번째 항목)은 이전에
    # 하드코딩돼 있던 값(auto_confirm=False)과 동일해서, 아무것도 안 바꾸면 지금까지와 똑같이 동작한다.
    self.stopStageCombo = QComboBox(self)
    self.stopStageCombo.addItem('조회만 진행 (결제 안 함)', (True, False, False))
    self.stopStageCombo.addItem('결제 전에 멈춤 (결제는 직접 클릭)', (False, False, False))
    self.stopStageCombo.addItem('결제까지만 진행 (열람 안 함)', (False, True, True))
    self.stopStageCombo.addItem('완료까지 자동 진행 (결제·열람까지)', (False, False, True))
    self.stopStageCombo.setCurrentIndex(1)

    self.startBtn = QPushButton('오방', self)
    self.startBtn.clicked.connect(self.obangThread) #self.startBtn 위젯의 clicked 시그널을 self.startThread 슬롯에 연결

    # [2026-09-14 신규 — 사용자 요청 "공적장부처럼 한 곳에서 관리되는 셀레니움 파이프라인"] 위 '오방'
    # 버튼(obang.macro — DB 직접 조회 + 자체 업무로직)과 별개로, 웹과 **완전히 같은 함수**
    # (obang.automate_from_payload)를 부르는 버튼. 값은 웹 서버(external_ad_register.php)가 계산한 걸
    # 받아온다 — '등기부등본' 버튼이 iros_document_issue.py를 웹과 공유하는 것과 같은 구조.
    # 여기서 VSCode로 디버깅해 고치면 웹 버튼(로컬도우미 경유)에서도 똑같이 돈다.
    self.obangPipelineBtn = QPushButton('오방(파이프라인)', self)
    self.obangPipelineBtn.clicked.connect(self.ObangPipelineThread)

    self.obsBtn = QPushButton('오부사', self)  # '오부사' 버튼 생성
    self.obsBtn.clicked.connect(self.obsThread)
    # [2026-12-28 막음 — 사용자 요청] obs.py는 번호가 5자리가 아니면 무조건 신규 등록으로 본다. 관리번호(6자리)와 오부사
    # 매물번호가 분리되면 이미 올린 매물도 6자리라 같은 매물이 두 번 등록될 수 있다. 쓰는 직원이 없어 obs.py를 고치는
    # 대신 막았다. 다시 쓰려면 obs.py가 오부사 매물번호(object_code_obs)로 신규/수정을 가르게 먼저 고칠 것.
    self.obsBtn.setEnabled(False)
    self.obsBtn.setToolTip('오부사는 프로중개인 웹의 [외부광고 관리] 창에서 등록하세요.')

    self.hanbangBtn = QPushButton('한방', self)  # '한방' 버튼 생성
    self.hanbangBtn.clicked.connect(self.hanbangThread)

    self.naverBtn = QPushButton('네이버', self)  # '네이버' 버튼 생성
    self.naverBtn.clicked.connect(self.naverThread)

    self.zigbangBtn = QPushButton('직방', self)  # '직방' 버튼 생성
    self.zigbangBtn.clicked.connect(self.zigbangThread)

    self.dabangBtn = QPushButton('다방', self)  # '다방' 버튼 생성
    self.dabangBtn.clicked.connect(self.dabangThread)

    self.daangnBtn = QPushButton('당근부동산', self)  # '당근부동산' 버튼 생성
    self.daangnBtn.clicked.connect(self.daangnThread)

    self.BuildingRegisterBtn = QPushButton('건축물대장', self)  # '건축물대장' 버튼 생성
    self.BuildingRegisterBtn.clicked.connect(self.BuildingRegisterThread)

    self.RegistrationCertBtn = QPushButton('등기부등본', self)  # '등기부등본' 버튼 생성
    self.RegistrationCertBtn.clicked.connect(self.RegistrationCertThread)
    
    self.msgLabel = QLabel('제목 15글자 이상, 제목과 연관지어서 상세설명 60자 이상 작성 할 것!!')

    self.statusLabel = QLabel('상태:',self)  # QLabel을 생성하여 상태 표시 메시지를 표시할 위젯으로 사용합니다.
    # self.statusBar().addWidget(self.statusLabel)  # QMainWindow의 상태 표시줄에 QLabel을 배치합니다.

    # 'ENTER' key로 시작하기 버튼 클릭하기
    self.objectInput.returnPressed.connect(self.startBtn.click) #self.objectInput 위젯의 returnPressed 시그널을 self.startBtn 위젯의 click 슬롯에 연결

    self.objectInput.textChanged.connect(self.update_button_state) # 매물번호 입력란이 공백일 경우 특정 등록버튼 비활성화

    #ID와 비밀번호 입력에 대한 레이아웃
    userBox = QHBoxLayout()
    userBox.addWidget(self.idLabel)
    userBox.addWidget(self.idInput)
    userBox.addWidget(self.pwLabel)
    userBox.addWidget(self.pwInput)
    userBox.addWidget(self.serverLiveRadio)
    userBox.addWidget(self.serverTestRadio)
    userBox.addWidget(self.stopStageCombo)

    #새홈 번호 입력에 대한 레이아웃
    hbox = QHBoxLayout()
    hbox.addStretch(1) #외쪽공백
    hbox.addWidget(self.objectLabel)
    hbox.addWidget(self.objectInput)
    hbox.addWidget(self.objectBtn)
    hbox.addStretch(1) #오른쪽공백

    #오방등록버튼,한방등록버튼에 대한 레이아웃
    hbox3 = QHBoxLayout()
    hbox3.addStretch(1)
    hbox3.addWidget(self.startBtn)
    hbox3.addWidget(self.obangPipelineBtn)
    hbox3.addWidget(self.obsBtn)
    hbox3.addWidget(self.hanbangBtn)  # '한방등록' 버튼
    hbox3.addWidget(self.naverBtn)
    hbox3.addWidget(self.zigbangBtn)
    hbox3.addWidget(self.dabangBtn)
    hbox3.addWidget(self.daangnBtn)
    hbox3.addStretch(1)
    
    hbox4 = QHBoxLayout()
    # hbox4.addWidget(self.msgLabel)
    hbox4.addWidget(self.statusLabel)
    hbox4.addStretch(1)
    
    hbox5 = QHBoxLayout()
    # hbox5.addWidget(self.msgLabel)
    hbox5.addWidget(self.BuildingRegisterBtn)
    hbox5.addWidget(self.RegistrationCertBtn)
    hbox5.addStretch(1)
    

    vbox = QVBoxLayout()
    vbox.addStretch(1) #상단공백
    vbox.addLayout(userBox)
    vbox.addLayout(hbox)
    vbox.addLayout(hbox3)
    vbox.addStretch(1) #하단공백
    vbox.addWidget(self.msgLabel)
    vbox.addStretch(1) #하단공백
    vbox.addLayout(hbox4)
    vbox.addStretch(1) #하단공백
    vbox.addLayout(hbox5)
    vbox.addStretch(1) #하단공백
    self.setLayout(vbox) #전체 레이아웃을 설정

    #MyApp 위젯의 창 설정과 초기 표시를 관리
    self.setWindowTitle('매물등록관리') #창 제목설정
    self.setGeometry(300, 300, 700, 50) #창의 위치와 크기를 설정(첫 번째 인자는 창의 x좌표, 두 번째 인자는 창의 y좌표, 세 번째 인자는 창의 너비, 네 번째 인자는 창의 높이)
    self.show() #창을 화면에 표시

    self.resultLabel = QLabel(self)
    vbox.addWidget(self.resultLabel) #self.resultLabel을 vbox 레이아웃에 추가

    #위젯들 간의 탭 순서를 설정
    self.setTabOrder(self.idInput, self.pwInput)
    self.setTabOrder(self.pwInput, self.objectInput)
    self.setTabOrder(self.objectInput, self.objectBtn)
    self.setTabOrder(self.objectBtn, self.startBtn)


    # # 버튼들을 그리드 형태로 배치
    # gridLayout = QGridLayout()
    # gridLayout.addWidget(self.startBtn, 0, 0)  # 첫 번째 줄, 첫 번째 열
    # gridLayout.addWidget(self.obsBtn, 0, 1)  # 첫 번째 줄, 두 번째 열
    # gridLayout.addWidget(self.hanbangBtn, 1, 0)  # 두 번째 줄, 첫 번째 열
    # gridLayout.addWidget(self.naverBtn, 1, 1)  # 두 번째 줄, 두 번째 열
    # gridLayout.addWidget(self.zigbangBtn, 1, 2)  # 두 번째 줄, 세 번째 열

    # vbox.addLayout(gridLayout)  # 그리드 레이아웃을 vbox에 추가

  def focusObjInput(self, event): # objectInput 위젯에 대한 포커스 이벤트를 처리(마우스 버튼이 눌릴 때 objectInput 위젯이 선택되고, 모든 텍스트가 선택되도록 설정)
    if event.type() == QEvent.MouseButtonPress:
        if event.button() == Qt.LeftButton:
            self.objectInput.selectAll()
  
  def onObjectClick(self, 버튼이름=None): # "불러오기" 버튼 클릭 시 수행되는 동작을 정의

    if self.objectInput.text().strip():
      getData = object_data.getData(self.objectInput.text(), self.idInput.text(), self.pwInput.text()) # objectInput에 입력된 텍스트에 대한 데이터를 가져옵니다.
    else:
      sender = self.sender()  # 현재 클릭된 버튼 객체 가져오기
      if sender:
        광고사이트명 = sender.text()
        # pyautogui.alert("클릭된 광고사이트명:"+광고사이트명)      
        getData = object_data.getAdData(광고사이트명, self.idInput.text(), self.pwInput.text())    
    # 매물번호가 있을 때만 데이터 불러오기
    if getData:
      if self.objectInput.text().strip():
        print("매물번호가 존재하는 경우 폴더경로 표시")
        self.resultLabel.setText(getData['folderPath']) #getData에서 folderPath 값을 가져와 resultLabel에 텍스트로 표시
      self.queryData = getData #queryData에 getData 값을 저장

  def update_button_state(self): #버튼상태 업데이트
      """ 매물번호 입력 상태에 따라 버튼 활성화/비활성화 설정 """
      is_empty = not self.objectInput.text().strip()  # 공백 여부 확인

      # '네이버' 버튼을 제외한 버튼 리스트 ('오부사'는 막아 둔 버튼이라 여기서 다시 켜지지 않게 뺐다)
      buttons = [
          self.startBtn, self.obangPipelineBtn, self.hanbangBtn, self.zigbangBtn, self.dabangBtn,
          self.BuildingRegisterBtn, self.RegistrationCertBtn, self.daangnBtn
      ]

      for btn in buttons:
          btn.setEnabled(not is_empty)  # 매물번호가 비어 있으면 False (비활성화), 있으면 True (활성화)


  def onObang(self, objectNumber = '', group='N'):
      print(f"onObang({objectNumber})")
      self.group = group
      if objectNumber != '':
        getData = object_data.getData(objectNumber, self.idInput.text(), self.pwInput.text())
        if getData:
            self.queryData = getData
      # print("getData:", getData)
      if self.queryData:
        obang.macro(data=self.queryData, user=self.user, group=self.group)  # 매물 등록 처리   
      
  def onObs(self): #"오부사" 버튼 클릭 시 수행되는 동작을 정의
    self.onObjectClick()
    print("오부사 매물등록을 시작합니다.")
    obs.macro(data = self.queryData, user = self.user)
  
  def onHanbang(self): #"한방" 버튼 클릭 시 수행되는 동작을 정의
    self.onObjectClick()
    print("한방 매물등록을 시작합니다.")
    hanbang.macro(data = self.queryData, user = self.user)
  
  def onNaver(self): #"네이버" 버튼 클릭 시 수행되는 동작을 정의
    self.onObjectClick()
    print("네이버 매물등록을 시작합니다.")
    naver.macro(data = self.queryData, user = self.user)
  
  def onZigbang(self): #"직방" 버튼 클릭 시 수행되는 동작을 정의
    self.onObjectClick()
    print("직방 매물등록을 시작합니다.")
    zigbang.macro(data = self.queryData, user = self.user)
  
  def onDabang(self):
    self.onObjectClick()
    print("다방 매물등록을 시작합니다.")
    dabang.macro(data = self.queryData, user = self.user)

  def onDaangn(self):
    self.onObjectClick()
    print("당근부동산 매물등록을 시작합니다.")
    daangn.macro(data = self.queryData, user = self.user)

  def onBuildingRegister(self): #"건축물대장" 버튼 클릭 시 수행되는 동작을 정의
    self.onObjectClick()
    print("건축물대장발급을 시작합니다.")
    register.macro(data = self.queryData, user = self.user)
    # BuildingRegister.macro(data = self.queryData, user = self.user)
  
  def selected_iros_server(self):
    """등기부등본 발급값을 어느 서버에서 조회할지 — '본섭'/'테섭' 라디오버튼 상태를 URL로 변환."""
    return 'https://obangtest.cafe24.com' if self.serverTestRadio.isChecked() else 'https://obangkr.cafe24.com'

  def login_and_fetch_iros_payload(self, server, object_code_new):
    """
    [2026-09-08 신규] 화면의 프로중개인ID/PW로 실제 로그인해서(fn=login) 세션쿠키를 확보한 뒤,
    같은 쿠키로 document_issue_request.php(mode=payload)를 불러 등기부등본 발급값을 받아온다.
    브라우저가 로그인 후 이어서 요청을 보내는 것과 완전히 같은 방식(파이썬 표준 쿠키저장소 사용) —
    서버 쪽(document_issue_request.php)은 세션 로그인만 확인하므로 이 파일을 손댈 필요가 없다.
    """
    cookie_jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))

    login_body = urllib.parse.urlencode({
        'fn': 'login', 'login_id': self.idInput.text(), 'login_pw': self.pwInput.text(),
    }).encode('utf-8')
    login_req = urllib.request.Request(f'{server}/api/get_api_lib.php', data=login_body, method='POST')
    with opener.open(login_req, timeout=15) as resp:
        login_res = json.loads(resp.read().decode('utf-8'))
    login_data = login_res.get('data') or {}
    if not login_res.get('ok') or login_data.get('status') != 'success':
        raise RuntimeError(f'로그인 실패: {login_data.get("message") or login_res}')

    payload_body = urllib.parse.urlencode({
        'mode': 'payload', 'document_type': 'real_estate_register',
        'object_code_new': object_code_new, 'give_code': '',
    }).encode('utf-8')
    payload_req = urllib.request.Request(f'{server}/web/_shared/document_issue_request.php', data=payload_body, method='POST')
    with opener.open(payload_req, timeout=15) as resp:
        payload_res = json.loads(resp.read().decode('utf-8'))
    if not payload_res.get('ok'):
        raise RuntimeError(f'발급값 조회 실패: {payload_res.get("message") or payload_res}')
    return payload_res['payload']

  def fetch_iros_credentials(self, server):
    """등기소 로그인/선불전자지급수단 정보 — test_iros_manual.py의 같은 이름 함수와 동일."""
    body = urllib.parse.urlencode({'fn': 'getirosservicecredentials', 'service_token': IROS_SERVICE_TOKEN}).encode('utf-8')
    req = urllib.request.Request(f'{server}/api/get_api_lib.php', data=body, method='POST')
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode('utf-8'))
    if not res.get('ok'):
        raise RuntimeError(f'등기소 계정정보 조회 실패: {res}') 
    return res['data']

  def login_and_fetch_external_ad_payload(self, server, site_key, object_code_new):
    """[2026-09-14 신규] login_and_fetch_iros_payload()와 같은 방식(실제 로그인 → 세션쿠키)으로
    web/_shared/external_ad_register.php(mode=payload)를 불러 등록값을 받아온다 — 크롬확장이 쓰는 것과
    완전히 같은 엔드포인트라 값 계산은 서버 한 곳뿐이다. res 전체(payload/missing/admin_id …)를 돌려준다."""
    cookie_jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))
    login_body = urllib.parse.urlencode({
        'fn': 'login', 'login_id': self.idInput.text(), 'login_pw': self.pwInput.text(),
    }).encode('utf-8')
    login_req = urllib.request.Request(f'{server}/api/get_api_lib.php', data=login_body, method='POST')
    with opener.open(login_req, timeout=15) as resp:
        login_res = json.loads(resp.read().decode('utf-8'))
    login_data = login_res.get('data') or {}
    if not login_res.get('ok') or login_data.get('status') != 'success':
        raise RuntimeError(f'로그인 실패: {login_data.get("message") or login_res}')
    payload_body = urllib.parse.urlencode({
        'mode': 'payload', 'site_key': site_key, 'object_code_new': object_code_new,
    }).encode('utf-8')
    payload_req = urllib.request.Request(f'{server}/web/_shared/external_ad_register.php', data=payload_body, method='POST')
    with opener.open(payload_req, timeout=30) as resp:
        res = json.loads(resp.read().decode('utf-8'))
    if not res.get('ok'):
        raise RuntimeError(f'등록값 조회 실패: {res.get("message") or res}')
    return res

  def fetch_obang_credentials(self, server, admin_id):
    """오방 로그인정보 — fetch_iros_credentials()와 같은 토큰 인증(fn=getobangservicecredentials)."""
    body = urllib.parse.urlencode({'fn': 'getobangservicecredentials', 'service_token': IROS_SERVICE_TOKEN,
                                   'admin_id': admin_id}).encode('utf-8')
    req = urllib.request.Request(f'{server}/api/get_api_lib.php', data=body, method='POST')
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode('utf-8'))
    if not res.get('ok'):
        raise RuntimeError(f'오방 계정정보 조회 실패: {res}')
    return res['data']

  def ObangPipelineThread(self): #"오방(파이프라인)" 버튼 — 웹과 같은 obang.automate_from_payload()를 직접 실행
    object_code_new = self.objectInput.text().strip()
    if not object_code_new:
        pyautogui.alert('새홈 번호를 입력하세요.')
        return
    server = self.selected_iros_server()
    print(f'[진단] test.py에서 오방 파이프라인 시작 (매물={object_code_new}) python={sys.executable!r} server={server!r}')
    try:
        res = self.login_and_fetch_external_ad_payload(server, 'obang', object_code_new)
        if res.get('missing'):
            pyautogui.alert('필수항목이 비어 있어 시작하지 않았습니다:\n\n' + ', '.join(res['missing']), '[오방 파이프라인]')
            return
        credentials = self.fetch_obang_credentials(server, res.get('admin_id') or self.idInput.text())
        payload = dict(res['payload'])
        payload['started_from'] = server
        options = {'headless': False, 'close_when_done': False}   # 직접 실행은 창을 보면서 디버깅한다
        result = obang.automate_from_payload(payload, credentials, options)
        print('=== 결과 ===')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get('ok'):
            body = urllib.parse.urlencode({
                'fn': 'reportexternaladautomationresult', 'service_token': IROS_SERVICE_TOKEN,
                'object_code_new': object_code_new, 'site_key': 'obang', 'status': 'success',
                'ad_code': result.get('ad_code', ''),
            }).encode('utf-8')
            with urllib.request.urlopen(urllib.request.Request(f'{server}/api/get_api_lib.php', data=body, method='POST'), timeout=15) as resp:
                saved = json.loads(resp.read().decode('utf-8'))
            print('프로중개인 저장:', saved)
            pyautogui.alert(f"오방매물번호 {result.get('ad_code')} — {result.get('message')}\n프로중개인 저장: {'성공' if saved.get('ok') else saved}", '[오방 파이프라인]')
        else:
            pyautogui.alert(f"오방 파이프라인 실패:\n\n{result.get('message', '')}", '[오방 파이프라인]')
    except Exception as e:
        print(traceback.format_exc())
        pyautogui.alert(f'오방 파이프라인 중 예외가 발생했습니다:\n\n{type(e).__name__}: {e}', '[오방 파이프라인]')


  def RegistrationCertThread(self): #"등기부등본" 버튼 클릭 시 수행되는 동작을 정의
    # [2026-09-08 변경 — 사용자 요청] deunggi.py 대신 iros_document_issue.py(웹 테스트페이지
    # "셀레니움으로 발급"과 동일한 로직)를 탄다 — 오늘 세션에서 검증한 헤드리스 우회·blur 처리·
    # WebSquare setValue 구분·화면판별 재시도 등이 이 버튼에도 그대로 적용된다.
    # 문제가 생기면 아래 두 줄만 되돌리면 즉시 예전 방식(deunggi.py)으로 복원된다:
    #   self.onObjectClick()
    #   deunggi.macro(data=self.queryData, user=self.user)
    object_code_new = self.objectInput.text().strip()
    if not object_code_new:
        pyautogui.alert('새홈 번호를 입력하세요.')
        return
    server = self.selected_iros_server()
    # [2026-09-08 추가 — 사용자 요청 "웹 콘솔·VSCode 콘솔을 비교하기 편하게"] local_helper/main.py의
    # run_iros_issue_headless()가 자식 진입 직후 남기는 [진단] 줄과 같은 취지 — 어느 파이썬/서버로
    # 시작했는지 로그 맨 앞에 남겨서, 웹 테스트페이지 콘솔과 이 콘솔의 "시작 지점"을 눈으로 맞춰볼 수
    # 있게 한다. 완전히 같은 문장은 아니다(웹 쪽엔 tempdir 등 local_helper 전용 진단이 더 있음).
    print(f'[진단] test.py에서 등기부등본 발급 시작 (매물={object_code_new}) python={sys.executable!r} server={server!r}')
    print(f'등기부등본 발급을 시작합니다 — 서버={server}, 새홈번호={object_code_new}')
    try:
        payload = self.login_and_fetch_iros_payload(server, object_code_new)
        credentials = self.fetch_iros_credentials(server)
        lookup_only, stop_before_view, auto_confirm = self.stopStageCombo.currentData()
        print(f'[진행] 진행 단계 선택 — {self.stopStageCombo.currentText()!r} (lookup_only={lookup_only}, stop_before_view={stop_before_view}, auto_confirm={auto_confirm})')
        options = {
            'auto_confirm': auto_confirm,
            'close_when_done': True,
            'lookup_only': lookup_only,
            'stop_before_view': stop_before_view,
        }
        result = iros_document_issue.issue_real_estate_register(payload, credentials, options)
        print('=== 결과 ===')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result.get('ok'):
            pyautogui.alert(f'등기부등본 발급 실패:\n\n{result.get("message", "")}', '[인터넷등기소]')
    except Exception as e:
        # [2026-09-08 추가 — 사용자 요청 "원인도 모르게 죽어버리면 곤란하다"] 콘솔에 이미 traceback이
        # 찍히지만(파이썬 기본 동작), 콘솔을 놓쳐도 나중에 확인할 수 있게 파일로도 같이 남긴다.
        tb = traceback.format_exc()
        print(tb)
        try:
            log_dir = os.path.dirname(os.path.abspath(__file__))
            log_path = os.path.join(log_dir, f'등기부발급_오류_{datetime.datetime.now().strftime("%Y%m%d_%H%M%S")}_{object_code_new}.txt')
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write(tb)
            print(f'오류 상세를 파일로 남겼습니다: {log_path}')
        except Exception:
            pass
        pyautogui.alert(f'등기부등본 발급 중 예외가 발생했습니다:\n\n{type(e).__name__}: {e}', '[인터넷등기소]')

  def closeEvent(self, event): #창을 닫을 때 수행되는 동작을 정의
    self.save_value() #사용자 설정을 저장
    event.accept() #이벤트를 수락하고 창을 닫습니다.

  def save_value(self): #사용자 설정을 저장하는 동작을 정의
    settings = QSettings('NSGMacro', 'nsg') # 'NSGMacro' 앱의 설정 파일을 업데이트
    settings.setValue('userId', self.idInput.text())
    settings.setValue('userPw', self.pwInput.text())
  
  # def update_button_state(self): #버튼 상태를 업데이트하는 동작을 정의
  #   """ 매물번호 입력 상태에 따라 버튼 활성화/비활성화 설정 """
  #   is_empty = not self.objectInput.text().strip()  # 공백 여부 확인

  #   # '네이버' 버튼을 제외한 버튼 리스트
  #   buttons = [
  #       self.startBtn, self.obsBtn, self.hanbangBtn, self.zigbangBtn, self.dabangBtn,
  #       self.BuildingRegisterBtn, self.RegistrationCertBtn
  #   ]

  #   for btn in buttons:
  #       btn.setEnabled(not is_empty)  # 매물번호가 비어 있으면 False (비활성화), 있으면 True (활성화)
  #   # if self.objectInput.text() == "": #objectInput에 텍스트가 비어있으면
  #   #   self.startBtn.setEnabled(False) #startBtn을 비활성화
  #   # else:
  #   #   self.startBtn.setEnabled(True) #startBtn을 활성화

  def updateId(self, text):
    self.user['id'] = text #text 매개변수로 전달된 텍스트 값을 사용하여 self.user 딕셔너리의 'id' 키에 해당하는 값을 업데이트

  def updatePw(self, text):
    self.user['pw'] = text

  def keyPressEvent(self, event): #키 이벤트를 처리하는 동작을 정의
    if event.key() == Qt.Key_Return and self.objectInput.hasFocus():
      self.startBtn.click()

  def focusInEvent(self, event): #위젯에 포커스가 들어올 때 발생하는 이벤트를 처리하는 동작을 정의
    if event.reason() == Qt.TabFocusReason: #위젯에 탭 키로 이동하여 포커스를 가져올 때, 기존의 텍스트가 선택된 상태로 입력을 시작할 수 있습니다.
      self.objectInput.selectAll()




if __name__ == '__main__': #이 스크립트 파일이 직접 실행되었는지 확인, 모듈로 임포트될 때는 실행되지 않습니다.
  app = QApplication(sys.argv) #QApplication을 생성하여 app 변수에 저장
  ex = MyApp() #MyApp 위젯을 생성하여 ex 변수에 저장
  ex.show() # MyApp 위젯을 화면에 표시
  sys.exit(app.exec_()) #app.exec_()를 호출하여 이벤트 루프를 실행하고 애플리케이션을 정상적으로 종료