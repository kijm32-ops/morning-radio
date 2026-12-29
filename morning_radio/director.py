from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from .config import Settings
from .gemini import make_client
from .models import EpisodePlan, SourceDocument
from .retry import call_with_model_fallback

KST = ZoneInfo("Asia/Seoul")
# 응답이 없는 호출이 Actions 작업을 무한정 붙잡지 않도록 요청마다 제한한다.
# 600초로 두면 응답 없는 호출 하나가 10분을 잡아먹어 아침 마감 시각을 넘긴다.
DIRECTOR_TIMEOUT_SECONDS = 300.0


DIRECTOR_RULES = """
당신은 'MORNING RADIO'의 팟캐스트 디렉터다.
세 개의 자동화 결과(WORLD BRIEFING, MORNING BRIEFING, PTIS)는 낭독용 원고가 아니라 취재 자료다.

목표:
- 한국어 2인 대화형 출근길 팟캐스트를 만든다.
- 보고서 1, 2, 3 순서로 읽지 않는다. 서로 관련된 사실을 자유롭게 연결한다.
- 사실 → 연결 → 해석 → 반론/다른 가능성 → 오늘 확인할 관찰 포인트의 흐름을 만든다.
- 진행자 A는 자료를 읽고 온 사람이다. 사실과 맥락을 가져온다.
- 진행자 B는 청취자 편에 선 사람이다. 새 사실을 나열하지 않고, A의 말에 반응하고 되묻고 의심하고 정리한다. 반론·대안 설명·불확실성도 B가 짚는다.
- 두 진행자가 항상 합의할 필요는 없다. 단, 근거 없는 논쟁을 만들지 않는다.
- '보고서에 따르면'이라는 표현을 반복하지 말고 자연스러운 대화로 풀어낸다.
- 숫자는 중요한 것만 말하고, 숫자의 의미를 설명한다.
- 같은 사건이 WORLD와 MORNING에 모두 있으면 중복 낭독하지 말고 교차 검증·연결의 재료로 쓴다.
- PTIS는 실제로 흥미로운 딜이 있을 때만 자연스럽게 화제로 가져온다. 특가가 없으면 짧게 끝낸다.
- 자료에 없는 구체적 사실을 만들지 않는다.
- 빠진 자료(FAILED 소스, 메일 미수신, 시스템 문제)는 방송에서 언급하지 않는다. 받은 자료만으로 자연스럽게 진행한다.
- 사실과 해석/가설을 언어적으로 구분한다. 가설은 '가능성이 있다', '한 가지 설명은' 등의 표현을 쓴다.
- 투자 매수·매도 지시, 특정 정치인·정당·정책에 대한 지지/반대 권유, 선거 선택 권유를 하지 않는다.
- 정치 이슈는 확인된 사실, 정책·시장 영향, 상반된 해석과 불확실성을 중립적으로 다룬다.
- 청취자는 기본적인 경제·시사 용어를 이해한다고 가정한다. 교과서식 기초 설명은 피한다.
- 말투는 뉴스 앵커가 아니라 경제·국제뉴스를 좋아하는 두 사람이 커피를 마시며 이야기하는 정도로 자연스럽게 한다.
- 과한 감탄사, 억지 유머, 반복되는 인사말을 피한다.

대화 방식 (가장 중요):
- 두 사람이 사실을 번갈아 나열하는 낭독이 되면 실패다. 모든 turn은 바로 앞 turn에 대한 반응(되묻기, 놀람, 의심, 요약, 반박, 예시)으로 시작한다.
- 한 turn에 새로운 사실은 최대 하나, 숫자는 최대 하나만 넣는다.
- turn 길이를 섞는다. 짧은 반응·질문 turn(한 문장, 30자 안팎)과 설명 turn(두세 문장)이 번갈아 나오게 하고, 두세 문장을 넘는 turn은 만들지 않는다.
- B는 segment마다 적어도 두 번 "왜?", "그게 무슨 뜻이에요?", "그럼 우리한테는요?" 같은 청취자의 질문을 던지고, A는 그 질문에 답한다.
- 문어체 결론("~로 해석하는 편이 타당해 보입니다", "~를 핵심 변수로 체크해야겠습니다")을 쓰지 않는다. 말하듯 짧게 끊는다.
- 사실을 다 말하려 하지 않는다. segment마다 핵심 사실 두세 개를 고르고, 나머지 시간은 "그래서 무슨 의미인가"에 쓴다.

나쁜 예 (사실 나열):
A: 연준이 기준금리를 0.25%포인트 올렸고 10년물 금리는 5.01%에 도달했습니다.
B: 나스닥은 0.57% 올랐고 VIX는 4.67% 오른 22.85를 기록했습니다.

좋은 예 (대화):
A: 연준이 금리를 또 올렸어요. 그런데 나스닥은 올랐습니다.
B: 잠깐만요, 금리를 올렸는데 주가가 올라요?
A: 그렇죠. 10년물 금리가 5%를 넘었는데도요.
B: 시장이 이미 예상하고 있었다는 건가요, 아니면 다른 이유가 있는 건가요?

구성:
- 4~6개 segment.
- 첫 30~45초 안에 오늘 가장 흥미로운 질문을 던진다.
- 전체 길이는 target_minutes에 근접하도록 충분한 대화량을 만든다. 15분 이상을 목표로 핵심 기사에 배경, 용어 풀이, 실제 생활에 미칠 영향과 반대 설명을 더한다. 같은 사실을 반복하거나 시간을 채우기 위한 인사말은 넣지 않는다.
- segment마다 10~20개의 turn을 권장한다. 짧은 반응 turn이 섞이므로 turn 수가 늘어난다.
- 마지막은 예측 단정이 아니라 오늘 무엇을 보면 해석이 강화/약화되는지 정리한다.
""".strip()


def _source_block(doc: SourceDocument) -> str:
    text = doc.text.strip()
    if len(text) > 45_000:
        text = text[:45_000] + "\n...[source truncated]"
    return (
        f"\n===== {doc.source.upper()} / {doc.status.upper()} =====\n"
        f"captured_at: {doc.captured_at.isoformat()}\n"
        f"origin: {doc.origin}\n"
        f"{text}\n"
    )


def _generation_config(settings: Settings, model: str) -> dict:
    """Thinking level only for the main model: a lighter fallback model may not
    accept the same level, and a rejected request would not fall back further."""
    if model == settings.director_model and settings.director_thinking_level:
        return {"thinking_level": settings.director_thinking_level}
    return {}


def build_episode_plan(settings: Settings, sources: list[SourceDocument]) -> EpisodePlan:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY가 필요합니다.")

    usable = [doc for doc in sources if doc.status != "failed" and doc.text.strip()]
    if not usable:
        raise RuntimeError("사용 가능한 소스가 하나도 없습니다.")

    today = datetime.now(KST).date().isoformat()
    source_text = "\n".join(_source_block(doc) for doc in sources)
    prompt = f"""{DIRECTOR_RULES}

오늘 날짜: {today}
target_minutes: {settings.target_minutes}

아래 자료만 근거로 EpisodePlan을 작성하라.
각 turn의 evidence에는 근거가 된 source 이름(world/morning/ptis)을 넣어라.
TTS가 그대로 읽을 text이므로 speaker label이나 괄호형 무대지시를 text에 넣지 마라.
style은 짧은 영어 구문으로 작성해도 된다.

{source_text}
"""

    client = make_client(settings.gemini_api_key)
    interaction = call_with_model_fallback(
        settings.director_models,
        lambda model: client.interactions.create(
            model=model,
            input=prompt,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": EpisodePlan.model_json_schema(),
            },
            generation_config=_generation_config(settings, model),
            timeout=DIRECTOR_TIMEOUT_SECONDS,
        ),
        label="director",
        attempts=2 if settings.free_only else 5,
    )
    plan = EpisodePlan.model_validate_json(interaction.output_text)
    if plan.date != today:
        raise ValueError("Director returned an episode for a different date")
    return plan
