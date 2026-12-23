# 인계 — StockFlowMonitor 작업을 LG 노트북으로 옮김 (2026-12-12 10:25, RAONX-JWAHN360 세션)

LG 노트북의 새 Claude 세션은 이 파일부터 읽는다. 저장소 두 개:

> **📢 클라우드 세션 알림 — 2026-12-23, 0.9.14 화면 고침 올림 (빌드 안 함). 두 PC 모두 손대기 전에 두 저장소 `git pull` 부터.**
> - [타점 목록] 위에 현재 상태 줄 (며칠째 · 다음 매수 / 손절 조건). 두 판 `index.html` 같음. 자세히 `dev\NEXT_RELEASE.md` 0.9.14.
> - 확인 조건 3 가지 · 보조지표 ADX · ATR · CMF · 백테스트 다음 거래일 시가 + 왕복 비용 (`sfm_core.py` · `engine.rs` · `chart.js` · `index.html`). 백테스트 숫자가 0.9.13 과 다른 것이 정상.
> - 판 번호 (VERSION 등) · README '지금 올라간 판' · `release\*_latest.*` 는 0.9.13 그대로 → 빌드할 때 0.9.14 (versionCode 25 · 9014) 로 올린다.

> **📢 옛 PC(RAONX-JWAHN360) 알림 — 2026-12-14 00:07, v0.9.13 올림. LG 에서 손대기 전에 두 저장소 모두 `git pull` 부터.**
> - 커밋: Python `70ff9a1` · Rust `4c3b545` (그 앞 Python `858c101` = 옛 PC 에서 Python PC exe v0.9.12 · Setup · zip 을 `release\*_latest.*` 로 올림).
> - 판: Python APK 0.9.13 (versionCode **24**) · Rust APK 0.9.13 (**9013**) · Rust PC 0.9.13 · Python PC 0.9.13 (Setup + zip). 다음 빌드는 25 · 9014 부터.
> - 고친 것 (화면 `bin\ui\index.html` · `chart.js`, 두 판 같음):
>   ① 차트 높이 끌기 — 아래 날짜 띠를 끌다 화면 아래 끝 56 px 안에 대면 화면이 자동으로 내려가며 계속 커짐 (`rsAuto` · `scrollBox`), 4 배 한도 없앰, 끄는 중 '차트 높이 n px' 표시. 사용자 신고 "드래그로 차트 높이가 더이상 커지지 않네 버튼으로는 커지는데".
>   ② [타점 목록] · [백테스트] 표 위 기준 줄 (`asOfHTML`) — 자료 기준일 (요일) · 받은 시각 · 마지막 타점과 그 뒤 거래일 수 / 보유 여부 · 마지막 종가 · 외인평단 괴리. 사용자 신고 "데이터가 업데이트가 안되는데" (자료는 12/11 까지 왔는데 표가 타점 난 날만 보여 12/07 에 멈춘 것처럼 보였음).
>   ③ 차트 x 축 오른쪽 끝에 마지막 날짜를 늘 굵게.
> - **bat 줄 끝**: LG 에서 올린 Rust `dev\build_apk.bat` 이 LF 라 옛 PC 에서 빌드가 깨졌음 → CRLF 로 고치고 두 저장소에 `.gitattributes` (`*.bat text eol=crlf`) 넣음. pull 뒤 bat 이 바뀐 것으로 보이면 정상.
> - Python PC exe 빌드: `work\StockFlowMonitor.spec` hiddenimports 에 `sfm_core` · `sfm_market` 이 있어야 함 (spec 은 `work\` 라 저장소에 없음). ISCC 를 Git Bash 에서 돌리면 `MSYS_NO_PATHCONV=1`.
> - 발견 (안 고침): `tests\test_review_fix.py` 의 `test_p1_server_token` 이 고치기 전 코드에서도 실패 — 토큰 없는 POST 에 403 대신 연결 끊김 (ConnectionResetError 10054). 서버가 본문을 읽지 않고 거절해서로 보임. 사용자가 고칠지 정할 것.
> - 내려받기 `_latest` 주소는 README 표 그대로 (내용만 0.9.13).

- Python 판 (PC pywebview + 안드로이드 APK, Chaquopy): https://github.com/jwahn1977-gif/StockFlowMonitor
- Rust 판 (Tauri, PC exe + APK): https://github.com/jwahn1977-gif/StockFlowMonitor_Rust
두 저장소는 서로의 폴더를 경로로 읽지 않는다. 같은 부모 폴더 아래에 나란히 받는 것을 권한다.
**LG 작업 폴더 (사용자 지정, 2026-12-12)** — 부모 폴더 `C:\JWAHN\Development\CLAUDE_WORK\StockFlowMonitor` 아래 두 저장소:
- Python 판: `C:\JWAHN\Development\CLAUDE_WORK\StockFlowMonitor\StockFlowMonitor`
- Rust 판: `C:\JWAHN\Development\CLAUDE_WORK\StockFlowMonitor\StockFlowMonitor_Rust`
받기: 부모 폴더에서 `git clone https://github.com/jwahn1977-gif/StockFlowMonitor.git` · `git clone https://github.com/jwahn1977-gif/StockFlowMonitor_Rust.git`.
두 PC (옛 PC RAONX-JWAHN360 · LG) 에서 모두 고칠 수 있다 — **고치기 전에 `git pull`, 끝나면 `git push`**, 한 번에 한 곳에서만 고친다. versionCode 는 받은 값에서 하나씩 올린다.

## 지금 판
| 판 | 결과물 (저장소에 없음, 만든 PC 에만) | versionCode |
|---|---|---|
| Python v0.9.10 (2026-12-12 LG) | LG `release\StockFlowMonitor_v0.9.10.apk` (21.4 MB) | 21 |
| Rust 0.9.10-RS (2026-12-12 LG) | LG `release\StockFlowMonitorRS_v0.9.10-RS.apk` (10.5 MB) + `release\StockFlowMonitorRS\` PC exe | 9010 |
| Python v0.9.11 (2026-12-12 LG, 검토 고침) | LG `release\StockFlowMonitor_v0.9.11.apk` (21.4 MB) | 22 |
| Rust 0.9.11-RS (2026-12-12 LG, 검토 고침) | LG `release\StockFlowMonitorRS_v0.9.11-RS.apk` (10.5 MB), PC exe 는 0.9.10 그대로 (다음 배포) | 9011 |
| (옛 PC) Python v0.9.9 · Rust 0.9.9-RS | 옛 PC `release\` | 20 · 9009 |
두 APK 모두 공용 서명 키 (인증서 SHA-256 `3f012bd9…`) 로 서명됨 → 휴대폰 옛 앱 위에 업데이트.
변경 내역: Python 판 `dev\NEXT_RELEASE.md` (0.9.2 ~ 0.9.9).

## 저장소에 없는 것 (사용자 결정 2026-12-12 10:30)
- **서명 키는 옛 PC 것을 두 PC 공통으로 쓴다** — 사용자가 `config\android_keystore\` (`stockflow.jks` · `keystore.properties`) 를 USB 로
  `C:\JWAHN\Development\CLAUDE_WORK\StockFlowMonitor\StockFlowMonitor\config\android_keystore\` 에 넣는다 (Rust 판 `SFM_KEYSTORE` = 그 안 `keystore.properties`). 이 키로 만들면 휴대폰 앱 위에 그대로 업데이트된다.
  키 파일은 읽기만 하고, 비밀번호를 화면 · 로그 · 커밋에 쓰지 않는다. 새 키를 만들지 않는다.
- 관심 종목 `settings.json` · 그림 `drawings\` 는 옮기지 않음 (휴대폰은 시험만 했고 남길 자료 없음, 계좌 기록도 없음).
- `data\` · `release\` · `work\` · `send\` — 다시 만들 수 있거나 옛 결과물.

## (키 파일이 안 왔을 때만) 새 서명 키 만들기
- 새 키로 만든 APK 는 휴대폰의 옛 앱 위에 업데이트가 안 된다 — 옛 앱을 지우고 설치해야 하며, 옛 PC 에서 만든 APK 와도 서로 업데이트가 안 된다. 사용자에게 먼저 묻는다.
- 키가 없으면 Python 판 gradle 은 서명 없는 APK, Rust 판 `build_apk.bat` 은 서명을 건너뛴다 — 둘 다 휴대폰에 안 깔림.
- `StockFlowMonitor\config\android_keystore\` 를 만들고, JDK 의 `keytool` 로 `stockflow.jks` 를 만든다 (RSA 2048, 유효 10000 일, 별칭 예 `stockflow`).
  비밀번호는 **사용자가 직접 정해 입력**하게 하고 (Claude 가 정하지 않음), 화면 · 로그 · 이 파일 · 커밋에 쓰지 않는다.
- 같은 폴더에 `keystore.properties` (키: `storeFile=stockflow.jks` · `storePassword` · `keyAlias` · `keyPassword`) — Python 판 `dev\android\app\build.gradle` 이 이 파일을 읽는다.
- Rust 판은 `SFM_KEYSTORE` 를 이 `keystore.properties` 전체 경로로 정하고 `dev\build_apk.bat` 을 돌린다.
- `config\` 는 `.gitignore` 에 있어 올라가지 않는다. 키 파일은 LG 안에서 따로 백업해 두라고 알린다 (잃으면 다시 '지우고 새로 설치').

## LG 노트북에 깔 도구 (옛 PC 기준 판)
| 도구 | 판 | 옛 PC 위치 |
|---|---|---|
| Python | 3.14 | PATH |
| Node | 24 | PATH |
| JDK | 21.0.12.1 | `D:\tools\jdk-21.0.12.1+1` |
| Android SDK · build-tools 35 · NDK 28.2.13676358 | — | `D:\tools\android` (3.4 GB) |
| Gradle | 8.10.2 | `D:\tools\gradle\gradle-8.10.2` |
| Rust | rustc 1.100.1 (+ aarch64-linux-android 대상) | `D:\tools\rust` |
`D:\tools` 와 같은 구조로 두면 빌드 배치를 안 고쳐도 된다. 다른 곳이면 `SFM_TOOLS` 를 그 폴더로.
Python 판 안드로이드: `dev\android\local.properties` 가 저장소에 없음 — 빌드 배치가 `ANDROID_HOME` 을 잡는다.

## 빌드 · 시험 명령
- Python PC 실행: `StockFlowMonitor_실행.vbs` (pywebview 필요: `pip install pywebview`)
- Python APK: `dev\android\build_apk.bat` → `release\StockFlowMonitor_v<판>.apk`
- Python 시험: `python -m pytest tests -q`
- Rust PC: `dev\build_pc.bat` · Rust APK: `dev\build_apk.bat` (먼저 `dev\app` 에서 `npm ci`). 자세히 Rust 판 `dev\README_RS.md`.
- APK 확인: `aapt2 dump badging <apk>` (판 · versionCode), assets/ui 가 개발 원본과 같은지 md5.

## 지켜 온 원칙
- 투자 권유가 아니다 (화면에 '투자 판단 참고용이며 투자 권유가 아닙니다'). 이 앱은 계산 · 기록 · 증권사 앱 열기까지만, **실제 주문은 내지 않는다.** 주문 연결은 사용자가 하지 말라고 함.
- 작은 고침은 세션을 나누지 말고 한 세션에서 (나눴더니 고치는 시간보다 오래 걸렸음).
- 두 판의 화면 `bin\ui\index.html` · `chart.js` 는 같아야 한다 — 한쪽을 고치면 다른 쪽에 복사.

## 2026-12-12 LG 세션에서 한 것 (v0.9.10)
- LG 도구: `D:` 여유 3 GB 라 `C:\tools` 에 설치 (Gradle 8.10.2 · Rust 1.100.1 + aarch64 · Android SDK build-tools 35 · NDK 28.2 · JDK `jdk-21.0.13+9` · VS Build Tools MSVC 14.44).
  빌드 때 `set SFM_TOOLS=C:\tools` (Rust APK 는 `SFM_KEYSTORE=<Python 판>\config\android_keystore\keystore.properties` 도). 배치는 JDK 를 `jdk-21*` 폴더에서 찾게 고침 (SFM_JDK 로 바꿀 수 있음).
- [현재가] 체결 (1 분 단위) 칸 = 다음 금융 `trades_1m` (두 판, 실제 응답 3 종목 × 30 줄 값 같음) · [5 호가 | 10 호가] 단추 (10 호가 공개 출처 없음 → '자료 없음' 안내).
- 두 판 `index.html` 같게 맞춤 (Tauri 연결 3 줄을 Python 판에도). Python 시험 46 개 통과 (pytest 는 `pip install --user pytest`, `python -I` 로는 안 보임).
- 코드 검토 30 건 (Python 15 · Rust 15, 높음 1 = 휴대폰 앱 안 서버 인증 없음) → `dev\REVIEW_20261212.md`. **아직 안 고침 — 사용자가 고를 것.**
- 휴대폰 확인 전: 두 APK 설치 뒤 [현재가] 체결 칸 · 호가 단추, Rust 판 상단 메뉴 · 상태 표시줄 겹침 (`MainActivity.kt` insets, 코드 검토로는 맞음).

## (지난) 다음에 할 것 (2026-12-11 요청 — 위 '가' 안을 2026-12-12 에 함 "코드 다시 검토해서 알려주고, 실시간 체결, 5호가, 10호가창 추가해줘")
조사 결과 (2026-12-11 18:42 삼성전자로 실측):
- 5 호가: 이미 있음 — `bin\sfm_news.py` `quote_board` (네이버 `m.stock.naver.com/api/stock/<코드>/askingPrice`, 5 단계만 줌), 화면 [현재가] 호가창, 장중 7 초.
- 10 호가: 공개 출처 못 찾음 (네이버 모바일 · PC, 다음 금융 주소 7 개 시험 — 5 단계 또는 404).
- 건별 체결: 공개 출처 못 찾음 (404 · 410). **1 분 단위 체결은 됨**: 다음 금융 `https://finance.daum.net/api/quote/A<코드>/times?symbolCode=A<코드>&page=1&perPage=20&pagination=true` (Referer `https://finance.daum.net/quotes/A<코드>` 필요) — 시각 · 체결가 · 그 1 분 거래량 · 누적 거래량.
- 안: 가 (추천) 코드 검토 + 1 분 단위 체결 칸 + [5 호가 | 10 호가] 단추 (10 호가 출처 30 분 더 찾고 없으면 '자료 없음'), 약 2 시간 30 분, v0.9.10 · 나 증권사 API (키 · 계좌 사용자 입력, 시세 읽기만), 약 반나절 · 다 코드 검토만, 30 분.
- Rust 판 v0.9.9 상단 메뉴가 휴대폰 상태 표시줄과 겹치던 것: 고쳤으나 실제 휴대폰 확인 전 (`MainActivity.kt` insets).

- (2026-12-12 오후) 검토 높음 · 중간 고침 (P1~P7 · R1 · R2 · R5 · R8) - 자세히 dev\REVIEW_20261212.md '고친 것'. 빌드는 다음 배포 (NEXT_RELEASE 0.9.11).
- (2026-12-12 15:43) v0.9.11 APK 두 판 만듦 (versionCode 22 · 9011, 서명 키 SHA-256 3f012bd9… v0.9.10 과 같음 → 덮어 설치). 주의: Git Bash sed -i 가 CRLF bat 를 LF 로 바꾸면 cmd 가 한글 줄을 잘못 읽어 실패 → bat 는 CRLF 유지.
- (2026-12-13 19:00) 검토 낮음 19 건 고침 (P8~P15 · R3~R15, dev\REVIEW_20261212.md '고친 것 - 낮음'), 두 판 비교 220 / 220, 빌드 안 함 (NEXT_RELEASE 0.9.12). 다음: 호가창 배치 (옛 PC 명세 SPEC_호가_체결_v0910.md - 그림 2 장은 아직 GitHub 에 없음).
- (2026-12-13 19:10) 호가창 3 칸 배치 구현 (글 명세대로, 그림 2 장은 아직 없음 → 올라오면 맞춰 고침). quote_more API 두 판, 시험 tests\test_hoga_v0912.py, 두 판 비교 223 / 223. 폭 375 · 768 · 1280 · 글자 70 · 100 · 150 % · 색상 모드 4 개 잘림 없음. 빌드 안 함. 주의: v0.9.11-RS APK 머리글은 v0.9.10-RS 로 보임 (calls.rs VERSION 빠뜨림, 고쳐 둠 → 다음 빌드).
- (2026-12-13 20:45) 0.9.12 APK 두 판 만듦 (versionCode 23 · 9012, 서명 SHA-256 3f012bd9… 같음) · 저장소 release\ 에 올림 (release\ 는 .gitignore 라 `git add -f`).
- (2026-12-13 21:55) 늘 최신판 내려받기: 고정 이름 release\*_latest.apk · StockFlowMonitorRS_PC_latest.zip 만 저장소에 올림 (.gitignore 예외), 저장소 맨 위 README.md = 내려받기 표. 빌드 bat 이 _latest 도 만듦. 배포 때: 빌드 → README "지금 올라간 판" 줄 고침 → git add release README.md → push.
