# Session State

Updated: 2026-12-04

## Execution profile

ENVIRONMENT: UNKNOWN
ROLE: CODEX
PHASE: IMPLEMENT
MODEL: claude-opus-5-5
REASONING: N/A_IF_UNOBSERVABLE
EXPECTED_USAGE: LOW
FAST_MODE: OFF
PROFILE_STATUS: READY
PROFILE_FALLBACK: NONE
COMPLEXITY: 1
AMBIGUITY: 1
RISK: 1
SCOPE: 1
WORKLOAD: 1
ESCALATION_COUNT: 0

## Current goal

매일 07:20 KST까지 카카오로 라디오를 받는다. 첫 end-to-end 성공(플레이어·오디오·카카오 버튼)을 확인한다.

## Current source state

- `main`(`6cc56af`, 2026-11-11): v0.1 파이프라인, 카카오 토큰 회전 저장, Gemini 재시도·타임아웃·하루 한도 비재시도, Gmail 전체 검색.
- Secrets 6종, `data/kakao_auth.json`(암호화), GitHub Pages(workflow 방식) 모두 설정됨.
- `feat/daily-schedule` 브랜치: 매일 22:45 UTC 예약 실행, 예약 실행 시 `source_mode` 기본값 `gmail`, 동시 실행 방지, Gemini 과부하 시 종료 코드 75 → 15분 뒤 재실행(최대 3번), 작업 제한 90분.

## Current source state (2026-12-04)

- `main`(`93bb2e3`): 모델 폴백(`feat/model-fallback`) 병합됨. 저장소 변수 `DIRECTOR_FALLBACK_MODELS=gemini-3.7-flash,gemini-3.5-flash,gemini-2.5-flash`, `TTS_FALLBACK_MODELS=gemini-3.8-flash-lite-tts,gemini-3.1-flash-tts-preview`(실행 로그로 확인).
- `claude/radio-0720` 브랜치(미병합): 단종 모델(404)은 건너뛰고 다음 모델로, 코드 기본 폴백 목록을 변수 뒤에 덧붙임, 마지막이 404여도 앞선 과부하를 보고해 종료 코드 75 유지, Director 타임아웃 600→300초, 예약 06:37 KST(21:37 UTC), 예약 실행은 world·morning 메일을 최대 20분 기다림, `SOURCE_MAX_AGE_HOURS=12`, 재실행 간격 15→5분.

## Pending

- `claude/radio-0720` 병합.
- Morning·World 브리핑 trigger를 06:00 KST 부근으로 이동(Apps Script 편집기에서 사용자가 수행).
- 첫 성공 실행에서 Pages 플레이어, 실제 오디오, 카카오 버튼 확인. 아직 한 번도 끝까지 성공하지 못했다.
- 계속 503이면 Gemini 유료 등급 또는 Director를 다른 제공자로 분리 검토.

## Known risks

- Gemini 무료 등급 Director 모델 하루 20회 한도. 과부하로 3번 재실행하면 Director 호출이 최대 15회까지 쓰일 수 있다.
- GitHub 예약 실행은 지연되거나 건너뛸 수 있다.
- 소스를 Gmail 제목으로 찾으므로 브리핑 메일 제목이 바뀌면 해당 소스가 실패한다.

## Last validated

- 2026-12-04: 예약 실행(run 47211057932) gemini-3.8-flash 503 3회 → 실패. 수동 실행(run 47233960467): 3.8-flash 503·타임아웃, 3.7-flash 429, 3.5-flash 503 후 gemini-2.5-flash 404(신규 사용자 미제공)로 비과부하 오류 종료. 로컬 pytest 33 passed(Linux Python venv).
- 예약 실행 run 47211057932는 cron 22:45 UTC인데 21:51 UTC에 생성됐다(원인 미확인).
- 2026-12-01: macOS Python 3.12 `.venv`에서 `python -m pytest -q` 22 passed. 수동 실행(run 46658010495): World·Morning 소스 정상, Director가 Gemini 503 과부하로 5회 재시도 후 실패.
- 2026-10-06: 수동 실행이 Gemini 무료 등급 하루 20회 한도로 실패. 모델명 `gemini-3.8-flash`는 유효함을 오류 메시지로 확인.

## Handoff

- Previous environment: 없음
- Previous role: 없음
- Next role: 없음
- Reason: 없음
- Exact resume point: `claude/radio-0720` 병합 후 다음 06:37 KST 예약 실행 결과를 확인한다.
