# 로컬 LLM 평가 파이프라인 사용 가이드

## 개요

GPT-4o의 출력을 Golden Set으로 삼고, GPU 인스턴스(`34.47.68.72`)에서 vLLM + LiteLLM 프록시로 서빙하는 로컬 모델(Qwen2.5-7B 등)의 출력 품질을 Phase별로 비교 평가하는 파이프라인이다.

```
Golden Set 생성 (GPT-4o)
        │
        ▼
Candidate 실행 (로컬 모델)
        │
        ▼
채점 (Rule-based + LLM-as-Judge)
        │
        ▼
리포트 (터미널 + JSON + Langfuse)
```

---

## 사전 준비

### 환경변수

`.env` 파일에 다음을 설정한다.

```bash
# 필수
OPENAI_API_KEY=sk-...          # Golden Set 생성 시 GPT-4o 호출용
OPENAI_MODEL_NAME=gpt-4o

# 선택 — LiteLLM 프록시 인증 (프록시에 master key 설정된 경우)
LITELLM_API_KEY=sk-litellm-...  # --api-key CLI 옵션으로도 지정 가능

# 선택 — LLM-as-Judge 사용 시
JUDGE_API_KEY=sk-...           # Judge 모델 API 키 (미설정 시 OPENAI_API_KEY 사용)
JUDGE_MODEL=gpt-5                      # Judge 모델명 (--judge-model 미지정 시 이 값 사용)

# 선택 — Langfuse 점수 업로드 시
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_HOST=https://cloud.langfuse.com
```

### 의존성 설치

```bash
pip install -e ".[dev]"
```

---

## 사용 방법

### 1단계: Golden Set 생성

GPT-4o로 전체 협상(Phase 1~6)을 실행하고, 각 Phase의 입력/출력을 JSON으로 저장한다.

```bash
# 기본 (SAMPLE_PERSONAS 4명 사용)
python -m crew.eval generate --topic "팀 회식 식당 정하기"

# persona ID 지정
python -m crew.eval generate --topic "팀 회식" --persona-ids p1 p2 p3 p4

# 저장 경로 지정
python -m crew.eval generate --topic "팀 회식" --output-dir ./my_golden

# 디버그 로깅
python -m crew.eval -v generate --topic "팀 회식"
```

결과 파일: `data/golden/{run_id}.json`

### 2단계: Candidate 실행

Golden Set과 동일한 입력으로 로컬 모델을 실행한다. GPU 인스턴스(`34.47.68.72`)에서 LiteLLM 프록시 서버가 OpenAI-compatible API를 제공한다.

```bash
# GPU 인스턴스의 LiteLLM 프록시를 통해 실행
python -m crew.eval run \
  --golden data/golden/{run_id}.json \
  --model qwen-7b-local \
  --api-base http://34.47.68.72:4000/v1

# Phase별 독립 평가 (각 Phase에서 Golden context 사용)
python -m crew.eval run \
  --golden data/golden/{run_id}.json \
  --model qwen-7b-local \
  --api-base http://34.47.68.72:4000/v1 \
  --isolated
```

| 옵션 | 설명 |
|------|------|
| `--golden` | Golden Set JSON 파일 경로 |
| `--model` | LiteLLM 프록시에 등록된 모델명 (아래 주의사항 참고) |
| `--api-base` | LiteLLM 프록시 API 엔드포인트 (기본: `http://localhost:4000/v1`) |
| `--api-key` | LiteLLM 프록시 API 키 (프록시에 master key 인증이 설정된 경우 필요) |
| `--isolated` | Phase별 독립 평가 모드. Golden context를 사용하여 각 Phase를 독립적으로 평가 |

**`--model` 이름 주의사항:**

`--model` 값은 LiteLLM 프록시의 `litellm_config.yaml`에 등록된 `model_name`과 **정확히 일치**해야 한다. HuggingFace 모델명(`Qwen/Qwen2.5-7B-Instruct`)이 아닌, LiteLLM에 설정한 별칭(예: `qwen-7b-local`)을 사용한다. 내부적으로 `openai/` 접두사가 자동 추가되어 LiteLLM 프록시로 라우팅된다.

```
# LiteLLM config의 model_name이 "qwen-7b-local"이면:
--model qwen-7b-local    (O) 올바름
--model Qwen/Qwen2.5-7B  (X) LiteLLM에서 모델을 찾지 못함
```

**`--isolated` 모드 차이점:**

- **기본 모드**: candidate 모델의 이전 Phase 출력을 다음 Phase 입력으로 사용 (연쇄 효과 평가)
- **isolated 모드**: Golden Set의 이전 Phase 출력을 다음 Phase 입력으로 사용 (Phase별 독립 품질 측정)

결과 파일: `data/candidate/{run_id}_{model_name}.json`

### 3단계: 채점

Golden Set과 Candidate 출력을 비교하여 점수를 산출한다.

```bash
# Rule-based + LLM Judge (환경변수 JUDGE_MODEL 사용)
python -m crew.eval score \
  --golden data/golden/{run_id}.json \
  --candidate data/candidate/{run_id}_qwen-7b-local.json

# Judge 모델을 CLI에서 직접 지정 (환경변수보다 우선)
python -m crew.eval score \
  --golden data/golden/{run_id}.json \
  --candidate data/candidate/{run_id}_qwen-7b-local.json \
  --judge-model gpt-4.5-preview

# Rule-based만 (Judge 건너뛰기, 빠른 평가)
python -m crew.eval score \
  --golden data/golden/{run_id}.json \
  --candidate data/candidate/{run_id}_qwen-7b-local.json \
  --skip-judge

# 결과 저장 경로 지정
python -m crew.eval score \
  --golden data/golden/{run_id}.json \
  --candidate data/candidate/{run_id}_qwen-7b-local.json \
  --output-dir ./my_eval
```

**Judge 모델 우선순위:** `--judge-model` CLI 옵션 > `JUDGE_MODEL` 환경변수 > 기본값 (`gpt-5`)

결과 파일: `data/eval/{model_name}_{timestamp}.json`

### 4단계: 리포트 출력

채점 결과를 터미널에 테이블로 출력하고, 선택적으로 Langfuse에 업로드한다.

```bash
# 터미널 출력
python -m crew.eval report --eval data/eval/{eval_file}.json

# Langfuse에 점수 업로드
python -m crew.eval report \
  --eval data/eval/{eval_file}.json \
  --langfuse

# 특정 trace에 연결
python -m crew.eval report \
  --eval data/eval/{eval_file}.json \
  --langfuse \
  --trace-id abc123
```

터미널 출력 예시:

```
══════════════════════════════════════════════════
 평가 리포트: qwen-7b-local
 Golden Set: run_id=efd051ab7f44
══════════════════════════════════════════════════

Phase                          |   Rule |   Judge |  Total
───────────────────────────────┼────────┼─────────┼────────
Phase 1: Discussion (x4)      |   0.87 |  3.8/5  |   0.83
Phase 2: Selection             |   0.92 |  4.1/5  |   0.89
Phase 2.5: Allergy Check       |   0.95 |  4.0/5  |   0.88
Phase 3: Scoring (x4)          |   0.78 |  3.5/5  |   0.74
Phase 4: Debate (x4)           |   0.80 |  3.6/5  |   0.76
Phase 5: Final Ranking         |   1.00 |  4.3/5  |   0.92
Phase 6: Virtual Vote (x4)     |   0.85 |  3.7/5  |   0.80
───────────────────────────────┼────────┼─────────┼────────
Overall                        |   0.87 |  3.9/5  |   0.83
```

---

## 평가 지표

### Rule-based 지표

모든 Phase에 적용되는 공통 지표:

| 지표 | 설명 | 점수 범위 |
|------|------|-----------|
| `korean_ratio` | 한글 문자 비율 (80% 이상 목표) | 0.0~1.0 |
| `format_compliance` | expected_output 형식 일치 여부 | 0.0~1.0 |
| `min_length` | 최소 출력 길이 충족 여부 | 0 or 1 |
| `no_hallucination_names` | 식당명이 입력 목록에 존재하는지 | 0.0~1.0 |

Phase별 특수 지표:

| Phase | 지표 | 설명 |
|-------|------|------|
| Phase 1 | `restaurant_count` | 추천 식당 수 3~5개 여부 |
| Phase 2 | `candidate_count` | 후보 10곳 선정 여부 |
| Phase 2.5 | `allergy_table_present` | 알레르기 표 형식 존재 여부 |
| Phase 3 | `score_range_valid` | 1~5점 범위 내 점수 부여 여부 |
| Phase 3 | `score_consistency` | 알레르기 위험 식당에 낮은 점수 부여 여부 |
| Phase 4 | `top5_present` | 최종 Top 5 존재 여부 |
| Phase 5 | `pydantic_parse` | `RankedRestaurantList` JSON 파싱 성공 여부 |
| Phase 5 | `rank_order_valid` | rank 1~5 순서 정합성 |
| Phase 6 | `vote_emoji_present` | 👍/👎 이모지 포함 여부 |
| Phase 6 | `vote_count_match` | 투표 수 = Top 5 식당 수 일치 여부 |

### LLM-as-Judge 지표

GPT-4o보다 상위 모델(GPT-5 등)이 1~5점 척도로 평가:

| 지표 | 설명 |
|------|------|
| `relevance` | 태스크 지시에 맞는 내용인가 |
| `consistency` | 페르소나 특성과 일치하는가 |
| `reasoning` | 선택/점수 부여의 논리적 근거가 있는가 |
| `korean_quality` | 자연스러운 한국어인가 |
| `completeness` | 요구된 모든 항목이 포함되었는가 |

### 종합 점수 계산

```
total = rule_avg * 0.4 + (judge_avg / 5.0) * 0.6
```

Judge 평가를 건너뛴 경우 `total = rule_avg`로 계산한다.

---

## 데이터 디렉토리 구조

```
data/
├── golden/              # Golden Set (GPT-4o 실행 결과)
│   └── {run_id}.json
├── candidate/           # Candidate 실행 결과 (로컬 모델)
│   └── {run_id}_{model_name}.json
└── eval/                # 평가 리포트
    └── {model_name}_{timestamp}.json
```

---

## LiteLLM 프록시 서버 설정 (GPU 인스턴스: `34.47.68.72`)

GPU 인스턴스(L4)에서 vLLM 백엔드 + LiteLLM 프록시를 구성한다.

### 1. vLLM 백엔드 시작

```bash
python -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen2.5-7B-Instruct \
  --port 8000
```

L4(24GB VRAM) 1장에 7B 모델은 여유 있게 올라간다.

### 2. LiteLLM 프록시 설정 (`litellm_config.yaml`)

```yaml
model_list:
  - model_name: qwen-7b-local          # <-- CLI의 --model 값과 일치해야 함
    litellm_params:
      model: openai/Qwen/Qwen2.5-7B-Instruct
      api_base: http://localhost:8000/v1
      api_key: dummy  # vLLM 로컬은 키 불필요
```

`model_name`은 자유롭게 지정할 수 있는 별칭이다. CLI에서 `--model` 옵션에 이 값을 그대로 전달한다.

### 3. LiteLLM 프록시 시작

```bash
litellm --config litellm_config.yaml --port 4000
```

프록시가 `http://34.47.68.72:4000/v1`에서 실행되면, 로컬 머신에서 `--api-base http://34.47.68.72:4000/v1`로 접근한다.

### LLM 라우팅 구조

```
로컬 머신 (crew eval run)
  │  --model qwen-7b-local
  │  --api-base http://34.47.68.72:4000/v1
  │
  │  내부: LLM(model="openai/qwen-7b-local", base_url="http://34.47.68.72:4000/v1")
  │
  ▼
LiteLLM 프록시 (34.47.68.72:4000)
  │  model_name: qwen-7b-local → openai/Qwen/Qwen2.5-7B-Instruct
  ▼
vLLM 백엔드 (34.47.68.72:8000)
  │  Qwen/Qwen2.5-7B-Instruct
  ▼
GPU (L4 24GB VRAM)
```

---

## 전체 워크플로우 예시

```bash
# 1. Golden Set 생성 (로컬 머신에서 GPT-4o로 실행)
python -m crew.eval generate --topic "팀 회식 식당 정하기"
# 출력: Golden Set 생성 완료: run_id=efd051ab7f44

# 2. GPU 인스턴스의 LiteLLM 프록시를 통해 로컬 모델 실행
python -m crew.eval run \
  --golden data/golden/efd051ab7f44.json \
  --model qwen-7b-local \
  --api-base http://34.47.68.72:4000/v1

# 3. 채점 (빠른 평가: rule-based만)
python -m crew.eval score \
  --golden data/golden/efd051ab7f44.json \
  --candidate data/candidate/efd051ab7f44_qwen-7b-local.json \
  --skip-judge

# 4. 리포트
python -m crew.eval report \
  --eval data/eval/qwen-7b-local_20260211_143000.json

# 3-alt. 채점 (전체 평가: rule + judge, JUDGE_MODEL 환경변수 사용)
python -m crew.eval score \
  --golden data/golden/efd051ab7f44.json \
  --candidate data/candidate/efd051ab7f44_qwen-7b-local.json

# 4-alt. 리포트 + Langfuse 업로드
python -m crew.eval report \
  --eval data/eval/qwen-7b-local_20260211_143500.json \
  --langfuse
```

---

## 테스트

```bash
# eval 테스트만
pytest tests/test_eval_*.py -v

# 전체 테스트 (기존 + eval)
pytest tests/ -v --ignore=tests/test_integration.py

# 커버리지
pytest tests/test_eval_*.py --cov=src/crew/eval --cov-report=term-missing
```
