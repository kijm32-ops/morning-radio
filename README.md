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

- `GEMINI_API_KEY`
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

Gemini가 재시도 후에도 과부하(503 등)면 프로그램이 종료 코드 75로 끝나고, 워크플로가 15분 뒤 처음부터 다시 만듭니다(최대 3번). 하루 한도 소진은 다시 시도하지 않습니다.

### 오전 7시 20분 운영 확인

- 한국 시간 06:37 GitHub 예약을 유지합니다. `scheduler/`의 별도 Google Apps Script 프로젝트는 06:40~06:55에 워크플로를 확인하고, 오늘의 실행이 진행 중이거나 완료되지 않았다면 `morning_deadline` 입력으로 시작합니다.
- 같은 스케줄러가 04:00~04:30에 PTIS(`kijm32-ops/flight-bot`의 `schedule.yml`)를 `daily_once` 입력으로 시작해, 라디오가 당일 PTIS를 읽을 수 있게 합니다. flight-bot은 오늘 이미 성공했으면 늦게 온 GitHub 예약 실행을 건너뜁니다. 당일 PTIS가 없으면 라디오는 36시간 안의 전날 PTIS를 씁니다.
- 스크립트 속성 `GITHUB_ACTIONS_TOKEN`에는 이 저장소와 `flight-bot`의 Actions 읽기·쓰기 권한만 있는 GitHub 토큰을 등록합니다. 편집기에서 `checkRadioDispatchConnection`으로 연결을 확인하고 `installRadioDispatch`를 한 번 실행합니다. 토큰은 저장소에 추가하지 않습니다.
- 오전판은 오늘 KST 날짜의 메일만 수집하고, 06:55 이후에는 필수 메일을 추가로 기다리지 않습니다. 07:05 이전 시작분은 07:05까지 오디오 생성을 시도합니다. 오디오만 실패하고 대본이 완성됐다면 같은 플레이어 주소에 대본과 전용 카카오 링크를 게시합니다. 대본까지 실패하면 Actions에서 실패로 기록합니다.
- 운영 확인은 브리핑 Gmail 도착, Actions 시작, Pages 게시, 카카오 링크, 휴대폰의 당일 오디오 재생을 순서대로 확인합니다. 대본 게시만 성공한 날은 07:20 오디오 목표에서 제외합니다.
