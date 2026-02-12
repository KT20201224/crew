# Langfuse 트레이싱 트러블슈팅

CrewAI + Langfuse 모니터링을 붙이면서 겪은 문제와 해결 과정을 기록한다.

---

## 문제 1: Input이 너무 길어서 Langfuse 대시보드를 읽을 수 없음

### 증상

Langfuse 대시보드에서 각 span의 Input 필드가 수천 자에 달했다.
CrewAI의 `context` 체인 특성상 이전 태스크 출력이 다음 태스크 입력에 누적되기 때문이다.

예를 들어 Phase 4(Debate) 태스크의 Input에는 시스템 프롬프트 + Phase 1~3의 모든 출력이 합쳐져 들어온다.

```
Input (4,000자+)
├── 시스템 프롬프트 (에이전트 role/goal/backstory)
├── Phase 1 discussion 출력 전체 (N명분)
├── Phase 2 selection 출력
├── Phase 2.5 allergy check 출력
└── Phase 3 scoring 출력 전체 (N명분)
```

### 원인

OpenInference CrewAI Instrumentor가 모든 LLM 호출의 input/output을 그대로 캡처한다. CrewAI는 `context` 필드로 이전 태스크 출력을 다음 태스크 프롬프트에 자동 주입하므로, 태스크가 진행될수록 input이 기하급수적으로 길어진다.

### 해결

`openinference.instrumentation.TraceConfig(hide_inputs=True)`를 적용했다.

```python
# src/crew/observability.py
from openinference.instrumentation import TraceConfig

config = TraceConfig(hide_inputs=True)
CrewAIInstrumentor().instrument(skip_dep_check=True, config=config)
```

**결과:**

| 항목 | Before | After |
|------|--------|-------|
| Input | 수천 자 (시스템 프롬프트 + 누적 context) | `__REDACTED__` |
| Output | 에이전트 응답 원문 | 변화 없음 |
| 메타데이터 | 태스크명, 토큰 수 등 | 변화 없음 |

Output만 보면 각 에이전트가 뭐라고 했는지 바로 파악 가능하다.

### 디버깅 시 원복 방법

`.env`에서 환경변수를 제거하거나 `false`로 설정하면 input이 다시 전부 표시된다. `TraceConfig`는 환경변수를 자동으로 읽으므로 코드 변경 불필요.

```env
# input 숨김 (기본)
OPENINFERENCE_HIDE_INPUTS=true

# input 표시 (디버깅 시)
OPENINFERENCE_HIDE_INPUTS=false
```

---

## 문제 2: Trace가 flat하게 나열되어 Phase 구분이 안 됨

### 증상

Langfuse 대시보드에서 모든 LLM 호출이 한 레벨에 나열되었다.

```
restaurant-negotiation
├── CrewAI Task (participant 김철수 - discussion)
├── CrewAI Task (participant 이영희 - discussion)
├── CrewAI Task (facilitator - selection)
├── CrewAI Task (allergy_checker)
├── CrewAI Task (participant 김철수 - scoring)
├── ...  (15개 태스크가 전부 같은 레벨)
```

Phase 1~5 구분이 없어서 어떤 태스크가 어느 단계인지 한눈에 파악이 어려웠다.

### 원인

기존 구현은 `Crew.kickoff()` 한 번으로 모든 태스크를 실행했다. OpenInference instrumentor는 각 태스크/LLM 호출마다 span을 생성하지만, 모두 동일한 부모 span 아래에 flat하게 배치된다.

```python
# Before: 단일 kickoff — flat trace
with langfuse.start_as_current_observation(name="restaurant-negotiation"):
    crew.kickoff()  # 15개 태스크가 전부 같은 레벨
```

### 해결

Phase별로 별도의 mini-Crew를 생성하고, 각 Phase를 `langfuse.start_as_current_observation()` 중첩으로 감쌌다.

**핵심 변경점:**

1. **Phase별 mini-Crew 분리**: 단일 Crew 대신 Phase마다 독립 Crew를 생성·실행
2. **Langfuse span 중첩**: 각 Phase를 `start_as_current_observation`으로 감싸서 계층 구조 생성
3. **Phase 간 context 수동 전달**: CrewAI의 `context` 필드 대신 `_inject_context()`로 이전 Phase 출력을 description에 주입

```python
# After: Phase별 분리 — 계층 trace
with langfuse.start_as_current_observation(name="restaurant-negotiation"):
    with langfuse.start_as_current_observation(name="Phase 1: Discussion"):
        discussion_outputs = self._exec_phase(phase1_tasks, participants)

    with langfuse.start_as_current_observation(name="Phase 2: Selection"):
        selection_output = self._exec_phase([selection_task], [facilitator])

    # ... Phase 2.5, 3, 4, 5, 6
```

**Phase 간 context 전달:**

CrewAI의 `context` 필드는 같은 Crew 내 태스크 간에만 동작한다. Phase를 분리하면서 이전 Phase 출력을 다음 Phase 태스크의 `description`에 직접 주입하는 방식으로 대체했다.

```python
def _inject_context(self, description: str, context_outputs: list[str]) -> str:
    context_str = "\n\n".join(
        f"[Result {i}]\n{output}"
        for i, output in enumerate(context_outputs, 1)
    )
    return f"{description}\n\nThis is the context you're working with:\n{context_str}"
```

**결과 — Langfuse 대시보드 구조:**

```
restaurant-negotiation
├── Phase 1: Discussion
│   ├── participant 김철수 LLM call
│   ├── participant 이영희 LLM call
│   ├── participant 박민준 LLM call
│   └── participant 최수연 LLM call
├── Phase 2: Selection
│   └── facilitator LLM call
├── Phase 2.5: Allergy Check
│   └── allergy_checker LLM call
├── Phase 3: Scoring
│   ├── participant 김철수 LLM call
│   └── ...
├── Phase 4: Debate
│   ├── participant 김철수 LLM call
│   └── ...
├── Phase 5: Final Ranking
│   └── facilitator LLM call
└── Phase 6: Virtual Vote
    ├── participant 김철수 LLM call
    └── ...
```

### 트레이드오프

| 항목 | 단일 Crew (Before) | Phase별 Crew (After) |
|------|-------------------|---------------------|
| Langfuse 계층 | flat | Phase별 중첩 |
| Phase 1/3 병렬 실행 | `async_execution=True` | 순차 실행 (Phase 내) |
| context 전달 | CrewAI 내부 자동 | `_inject_context()` 수동 |
| Langfuse 비활성화 시 | 단일 Crew 실행 | 단일 Crew 실행 (변화 없음) |

Phase 1/3의 participant 태스크가 병렬이 아닌 순차로 실행된다. 다만 출력물 자체는 동일하고 소요 시간만 차이난다 (순차: ~N배). API 모드에서는 동시 HTTP 요청이라 병렬이 유리하지만, 로컬 모델(GPU 1장)에서는 어차피 큐잉되므로 순차와 실질 차이가 적다. Langfuse 비활성화 시에는 기존과 동일하게 단일 Crew로 실행된다.

---

## 문제 3: Langfuse 대시보드에 Tokens / Total Cost가 표시되지 않음

### 증상

Langfuse 대시보드에서 Observation Levels, Latency는 정상 출력되지만 **Tokens**, **Total Cost**, **Scores** 컬럼이 전부 비어 있었다.

```
| Observation Levels | Latency | Tokens | Total Cost | Scores |
|--------------------|---------|--------|------------|--------|
| 67                 | 3m 41s  |        |            |        |
| 3                  | 5.25s   |        |            |        |
```

### 원인

두 가지 문제가 동시에 존재했다.

**1) OTEL exporter 미설정**

`CrewAIInstrumentor().instrument()`는 OpenTelemetry span을 생성하지만, span 데이터를 Langfuse로 전송할 exporter가 없었다. Langfuse 대시보드에 보이던 trace 구조는 Langfuse SDK의 `start_as_current_observation()`이 만든 observation이고, OpenInference가 캡처한 LLM 호출의 상세 데이터(토큰 수 등)는 전송되지 않고 있었다.

**2) OpenAI instrumentor 미설치**

CrewAI instrumentor는 태스크/에이전트 레벨의 span만 생성한다. 실제 OpenAI API 호출의 토큰 사용량(`prompt_tokens`, `completion_tokens`)을 캡처하려면 OpenAI 클라이언트 레벨의 instrumentor가 별도로 필요하다.

```
CrewAI Instrumentor    → 태스크명, 에이전트 역할, 실행 시간
OpenAI Instrumentor    → prompt_tokens, completion_tokens, model_name  ← 이게 없었음
OTEL Exporter          → 위 데이터를 Langfuse로 전송                   ← 이것도 없었음
```

### 해결

`observability.py`를 3개 함수로 분리하여 OTEL 파이프라인을 구성했다.

**1) `_setup_otel_exporter()` — OTEL → Langfuse 전송 경로 구축**

```python
import base64
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

public_key = os.environ["LANGFUSE_PUBLIC_KEY"]
secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
host = os.environ.get("LANGFUSE_HOST", "https://cloud.langfuse.com")

auth = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()

exporter = OTLPSpanExporter(
    endpoint=f"{host}/api/public/otel/v1/traces",
    headers={"Authorization": f"Basic {auth}"},
)

provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(exporter))
trace.set_tracer_provider(provider)
```

- OTLP HTTP exporter가 span 데이터를 Langfuse의 OTEL 엔드포인트(`/api/public/otel/v1/traces`)로 전송
- Basic Auth로 Langfuse 인증 (public_key:secret_key base64 인코딩)
- `BatchSpanProcessor`로 배치 전송 (성능 최적화)

**2) `_setup_instrumentors()` — CrewAI + OpenAI 이중 계측**

```python
from openinference.instrumentation import TraceConfig
from openinference.instrumentation.crewai import CrewAIInstrumentor
from openinference.instrumentation.openai import OpenAIInstrumentor

config = TraceConfig(hide_inputs=True)
CrewAIInstrumentor().instrument(skip_dep_check=True, config=config)
OpenAIInstrumentor().instrument(config=config)
```

- CrewAI instrumentor: 태스크/에이전트 계층 구조
- OpenAI instrumentor: LLM API 호출의 토큰 사용량, 모델명 캡처
- 둘 다 `hide_inputs=True` 적용

**3) `shutdown_langfuse()` — OTEL provider도 같이 종료**

```python
from opentelemetry import trace

provider = trace.get_tracer_provider()
if hasattr(provider, "shutdown"):
    provider.shutdown()  # 미전송 span flush

from langfuse import get_client
get_client().flush()
```

### 데이터 흐름 (After)

```
OpenAI API 호출
    │
    ▼
OpenAI Instrumentor ─── prompt_tokens, completion_tokens, model_name
    │
    ▼
CrewAI Instrumentor ─── task_name, agent_role, execution_time
    │
    ▼
TracerProvider + BatchSpanProcessor
    │
    ▼
OTLPSpanExporter ──── HTTP POST ──→ Langfuse OTEL Endpoint
                                     /api/public/otel/v1/traces
```

### 로컬 모델 전환 시

vLLM, Ollama 등 OpenAI-compatible API를 사용하면 동일한 OpenAI instrumentor가 토큰을 캡처한다. OTEL exporter 경로도 그대로 동작하므로 코드 변경 불필요.

```env
# .env — 로컬 모델 예시
OPENAI_API_BASE=http://localhost:8000/v1
OPENAI_MODEL_NAME=Qwen/Qwen2.5-14B
```

### 추가 의존성

```toml
# pyproject.toml
"openinference-instrumentation-openai>=0.1.0",
"opentelemetry-exporter-otlp-proto-http>=1.20.0",
```

---

## 수정된 파일 요약

| 파일 | 변경 내용 |
|------|----------|
| `src/crew/observability.py` | OTEL exporter + OpenAI instrumentor 추가, 3개 함수 분리 |
| `src/crew/crew.py` | Phase별 계층 트레이싱, Phase 6 Virtual Vote 추가, `NegotiationResult` 반환 |
| `src/crew/models.py` | `PersonaVoteOutput`, `NegotiationResult` 모델 추가 |
| `src/crew/config/tasks.yaml` | `vote_task` (Phase 6) 정의 추가 |
| `src/crew/main.py` | `NegotiationResult` 출력 대응, 투표 결과 표시 |
| `.env.example` | `OPENINFERENCE_HIDE_INPUTS=true` 추가 |
| `pyproject.toml` | `openinference-instrumentation-openai`, `opentelemetry-exporter-otlp-proto-http` 의존성 추가 |
| `tests/test_observability.py` | OTEL exporter, instrumentors, shutdown 테스트 추가 |
| `tests/test_crew.py` | Phase 6 태스크 수/context 검증, `_inject_context()` 테스트 |
| `tests/test_models.py` | `NegotiationResult` 모델 테스트 추가 |

## 검증

```bash
pytest tests/test_crew.py tests/test_models.py tests/test_observability.py -v
```
