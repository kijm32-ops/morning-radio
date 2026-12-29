# MORNING RADIO

WORLD BRIEFING + MORNING BRIEFING + PTIS 결과를 바탕으로, 두 AI 진행자가 연결·해석·반론을 주고받는 출근길 팟캐스트를 생성합니다.

## Pipeline

`Gmail → Gemini Director → 2인 대화 → Gemini TTS → MP3 → mobile player → Kakao`

기존 WORLD/MORNING/PTIS 프로젝트는 수정하지 않습니다. 한 소스가 실패해도 나머지 소스로 부분 성공하며, 세 소스가 모두 실패할 때만 생성하지 않습니다.

## Models

- Director: `gemini-3.8-flash`, high thinking
- Voice: `gemini-3.8-flash-tts`
- TTS: conversational, 2 speakers
- Host A: Puck
- Host B: Kore

## GitHub Actions secrets

필수:

- `MORNING_RADIO_FREE_API_KEY` (아래 무료 전용 프로젝트의 키; 기존 유료 키와 분리)
- `GMAIL_USER`
- `GMAIL_APP_PASSWORD`
- `KAKAO_REST_API_KEY`
- `KAKAO_CLIENT_SECRET`
- `KAKAO_TOKEN_ENCRYPTION_KEY`

`KAKAO_REFRESH_TOKEN`은 GitHub Secret에 저장하지 않습니다. `data/kakao_auth.json`에 Fernet으로 암호화해 저장하며, Actions가 카카오 토큰 회전 시 암호화 파일을 자동 갱신·커밋합니다.

Actions Variables는 v0.1에서 필수가 없습니다.

## Kakao one-time setup

MORNING RADIO 전용 Kakao Developers 앱 사용을 권장합니다.

앱 설정:

1. Kakao Login 활성화
2. REST API key Redirect URI에 `http://127.0.0.1:8765/callback` 등록
3. Consent items에서 `talk_message` 활성화
4. REST API key의 Client Secret 활성화
5. Product Link web domain에 실제 플레이어 도메인 등록

로컬 설정:

```powershell
python -m pip install -r requirements.txt
python setup_kakao.py --print-encryption-key
```

출력된 Fernet key는 GitHub Secret `KAKAO_TOKEN_ENCRYPTION_KEY`로 저장합니다. 같은 값을 아래 로컬 환경변수에도 사용합니다.

```powershell
$env:KAKAO_REST_API_KEY="..."
$env:KAKAO_CLIENT_SECRET="..."
$env:KAKAO_TOKEN_ENCRYPTION_KEY="..."
$env:KAKAO_REDIRECT_URI="http://127.0.0.1:8765/callback"
python setup_kakao.py
```

브라우저에서 MORNING RADIO가 카카오톡 메시지를 보낼 수 있도록 동의하면 `data/kakao_auth.json`이 생성됩니다. 이 파일은 암호화된 토큰만 포함합니다.

```powershell
git add data/kakao_auth.json
git commit -m "chore: initialize Kakao OAuth state"
git push
```

평문 refresh token, Client Secret, encryption key는 절대 커밋하지 않습니다.

## Gmail collection

최근 메일에서 제목 조각으로 세 소스를 찾습니다.

- WORLD: `WORLD BRIEFING`
- Morning: `모닝 브리핑`
- PTIS: `[PTIS]`

첨부 PDF가 있으면 PDF를 읽고, Gmail 본문에 Drive PDF 링크가 있으면 해당 PDF를 내려받습니다. PTIS처럼 HTML 본문에 결과가 있으면 본문을 사용합니다.

## First run

1. GitHub Actions Secrets를 등록합니다.
2. Kakao one-time setup으로 `data/kakao_auth.json`을 생성·push합니다.
3. GitHub Pages를 활성화합니다.
4. Actions → Build Morning Radio → Run workflow를 실행합니다.
5. Pages 플레이어, 실제 오디오, Kakao `▶ 출근길에 듣기` 버튼을 확인합니다.

매일 **07:45 KST**(22:45 UTC)에 자동 실행됩니다. Morning(07:10쯤)·World(07:27쯤) 브리핑 메일이 도착한 뒤이고, GitHub 예약 실행은 몇 분 늦게 시작될 수 있습니다. PTIS는 오전 늦게 실행되므로 전날 결과가 들어갑니다.

### 무료 한도 우선 / 비용 안전장치

- AI Studio에서 기존 모닝 라디오 전용 프로젝트(2026년 12월 29일 기준 무료 등급 확인)를 선택하거나, 없다면 새 프로젝트를 만들고 **Free tier** 및 결제 계정 미연결 상태를 확인한다. 기존 My First Project와 다른 프로젝트의 결제 연결은 바꾸지 않는다. [AI Studio 프로젝트](https://aistudio.google.com/projects), [요금표](https://aistudio.google.com/docs/pricing).
- 전용 API 키를 GitHub Actions Secret `MORNING_RADIO_FREE_API_KEY`로 저장한다. API 키 원문을 코드, 로그, PR에 넣지 않는다. 워크플로는 이 키가 없으면 Gmail/생성 전 중단하며 기존 `GEMINI_API_KEY`로 자동 전환하지 않는다. 코드만으로 키의 실제 결제 연결 여부를 조회/보증할 수 없으므로 Free tier 확인이 필수다.
- 무료 전용 설정은 Director 3.8 Flash(중간 추론), Voice 3.8 Flash TTS(필요 시 3.8 Flash Lite TTS)만 사용하며, 각 호출의 재시도는 최대 한 번이다. 확인된 무료 TTS 한도(모델당 분당 3회·일 10회)에 맞춰 요청 시작을 21초 이상 간격으로 조절하고 실행당 모델별 10회 상한을 둔다. 유료 API 호출, 충전, 자동 충전, 별도 제공자 전환은 하지 않는다. 계정 결제 오류(402)에서는 다른 모델도 호출하지 않는다.
- GitHub Actions는 당일(KST) 실제 Kakao 전송 단계 성공만 발송 완료로 본다. Pages/카카오 실패 뒤에는 이전 실행의 검증된 당일 artifact(대본, 날짜/제목/길이/MP3 해시 일치 또는 게시 가능한 텍스트)를 복구해 재게시/재전송한다. API 키 없이도 복구 가능하다. artifact 누락/손상 시 자동 재생성하지 않는다. 통신 중 응답을 잃은 경우 실제 카카오 수신을 확인한 뒤 수동 재전송 여부를 판단한다.
- 당일 이전 생성 시도가 실패한 뒤 복구할 완성본이 없다면 자동 재생성하지 않는다. 명시적인 수동 실행에서 `allow_regeneration`을 선택한 경우에만 새 **무료** 시도를 허용한다. 대본까지 실패하면 게시/발송하지 않고, TTS 실패 시 완성 대본만 게시한다.
- 목표는 15분 이상, 기본 18분이다. 실제 오디오 초수를 manifest에 기록하며 900초 미만은 경고하되 생성한 오디오를 폐기하거나 추가 호출로 시간을 채우지 않는다. 07:05 오디오 마감과 기존 07:20까지 전달 목표는 유지한다.

### 오전 7시 20분 운영 확인

- 한국 시간 06:37 GitHub 예약을 유지합니다. `scheduler/`의 별도 Google Apps Script 프로젝트는 06:40~06:55에 워크플로를 확인하고, 오늘의 실행이 진행 중이거나 완료되지 않았다면 `morning_deadline` 입력으로 시작합니다.
- 같은 스케줄러가 04:00~04:30에 PTIS(`kijm32-ops/flight-bot`의 `schedule.yml`)를 `daily_once` 입력으로 시작해, 라디오가 당일 PTIS를 읽을 수 있게 합니다. flight-bot은 오늘 이미 성공했으면 늦게 온 GitHub 예약 실행을 건너뜁니다. 당일 PTIS가 없으면 라디오는 36시간 안의 전날 PTIS를 씁니다.
- 스크립트 속성 `GITHUB_ACTIONS_TOKEN`에는 이 저장소와 `flight-bot`의 Actions 읽기·쓰기 권한만 있는 GitHub 토큰을 등록합니다. 편집기에서 `checkRadioDispatchConnection`으로 연결을 확인하고 `installRadioDispatch`를 한 번 실행합니다. 토큰은 저장소에 추가하지 않습니다.
- 오전판은 오늘 KST 날짜의 메일만 수집하고, 06:55 이후에는 필수 메일을 추가로 기다리지 않습니다. 07:05 이전 시작분은 07:05까지 오디오 생성을 시도합니다. 오디오만 실패하고 대본이 완성됐다면 같은 플레이어 주소에 대본과 전용 카카오 링크를 게시합니다. 대본까지 실패하면 Actions에서 실패로 기록합니다.
- 운영 확인은 브리핑 Gmail 도착, Actions 시작, Pages 게시, 카카오 링크, 휴대폰의 당일 오디오 재생을 순서대로 확인합니다. 대본 게시만 성공한 날은 07:20 오디오 목표에서 제외합니다.
