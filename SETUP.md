# 프로젝트 세팅 가이드

## 1. 사전 요구사항

| 항목 | 버전 | 필수 여부 | 비고 |
|------|------|----------|------|
| Python | 3.10 ~ 3.12 | 필수 | 3.13 이상 미지원 |
| MongoDB | 4.4+ | 선택 | 없으면 샘플 데이터로 자동 폴백 |
| OpenAI API Key | - | **실행 시 필수** | 단위 테스트에는 불필요 |

---

## 2. 설치

```bash
# 프로젝트 루트에서
pip install -e ".[dev]"
```

`[dev]`를 붙여야 pytest, pytest-cov 등 테스트 의존성이 함께 설치됩니다.

---

## 3. 환경변수 설정

```bash
cp .env.example .env
```

`.env` 파일을 열고 아래 값을 설정합니다.

| 환경변수 | 필수 여부 | 기본값 | 설명 |
|---------|----------|--------|------|
| `OPENAI_API_KEY` | **실행 시 필수** | 없음 | OpenAI API 키. 단위 테스트에서는 mock되므로 불필요 |
| `OPENAI_MODEL_NAME` | 선택 | `gpt-4o` | 사용할 OpenAI 모델 |
| `MONGO_URI` | 선택 | `mongodb://localhost:27017` | MongoDB 연결 URI |
| `MONGO_DB_NAME` | 선택 | `restaurant_crew` | MongoDB 데이터베이스 이름 |
| `LANGFUSE_PUBLIC_KEY` | 선택 | 없음 | Langfuse Public Key. 미설정 시 트레이싱 비활성화 |
| `LANGFUSE_SECRET_KEY` | 선택 | 없음 | Langfuse Secret Key |
| `LANGFUSE_BASE_URL` | 선택 | `https://cloud.langfuse.com` | Langfuse 서버 URL |

### 최소 설정 (단위 테스트만 실행할 경우)

`.env` 파일 없이도 단위 테스트는 동작합니다. 테스트 코드의 `conftest.py`에서 환경변수를 자동으로 mock합니다.

### 최소 설정 (실제 실행할 경우)

```env
OPENAI_API_KEY=sk-proj-여기에-실제-키를-입력
```

이것만 있으면 MongoDB 없이도 샘플 데이터(페르소나 4명, 식당 20곳)로 실행 가능합니다.

---

## 4. MongoDB 세팅 (선택)

MongoDB를 사용하려면:

```bash
# macOS (Homebrew)
brew services start mongodb-community

# Docker
docker run -d -p 27017:27017 --name mongo mongo:7
```

샘플 데이터 시딩:

```bash
python scripts/seed_mongo.py
```

실행 결과:
```
restaurants: 20건 삽입 완료
restaurants 인덱스 생성 완료
personas: 4건 삽입 완료
personas 인덱스 생성 완료
시딩 완료: restaurant_crew 데이터베이스
```

> MongoDB가 꺼져 있거나 연결 실패해도 프로그램은 **샘플 데이터로 자동 폴백**되어 정상 동작합니다.

---

## 5. 테스트 실행

### 단위 테스트 (MongoDB, API 키 불필요)

```bash
# 전체 단위 테스트
pytest tests/ -v --ignore=tests/test_integration.py

# 커버리지 포함
pytest tests/ -v --cov=src --cov-report=term-missing --ignore=tests/test_integration.py
```

- 총 48개 테스트
- MongoDB 연결은 `unittest.mock.patch`로 mock
- OpenAI API 호출 없음

### 개별 테스트 파일 실행

```bash
pytest tests/test_models.py -v              # Pydantic 모델 검증
pytest tests/test_mongo_client.py -v        # MongoDB 싱글톤 테스트
pytest tests/test_restaurant_search.py -v   # 식당 검색 도구 테스트
pytest tests/test_persona_loader.py -v      # 데이터 로딩/폴백 테스트
pytest tests/test_crew.py -v                # Crew 조립 검증
pytest tests/test_observability.py -v      # Langfuse 트레이싱 테스트
```

### 통합 테스트 (MongoDB + API 키 필요)

```bash
RUN_INTEGRATION_TESTS=1 pytest tests/test_integration.py -v -s
```

| 환경변수 | 설명 |
|---------|------|
| `RUN_INTEGRATION_TESTS=1` | 이 값이 없으면 통합 테스트는 자동 skip |

통합 테스트는 실제 LLM을 호출하므로 **API 비용이 발생**합니다 (2명 참가자 기준 약 9개 태스크 실행).

---

## 6. 프로그램 실행

### 기본 실행

```bash
crew
```

샘플 페르소나 4명 + 샘플 식당 20곳으로 협상을 진행합니다.

### CLI 옵션

```bash
crew --topic "팀 회식 식당 정하기" --persona-ids p1 p2 p3 --restaurant-limit 15 --verbose
```

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--topic` | `팀 회식 식당 정하기` | 회의 주제 |
| `--persona-ids` | 전체 | 참가할 페르소나 ID (예: `p1 p2 p3`) |
| `--restaurant-limit` | `30` | 로드할 최대 식당 수 |
| `--verbose` | off | CrewAI 상세 로그 출력 |

### python -m 으로 실행

```bash
python -m crew.main --topic "송년회 회식" --verbose
```

---

## 7. Langfuse 모니터링 (선택)

LLM 호출의 latency, 토큰 사용량, input/output, 비용 등을 추적하려면 [Langfuse](https://langfuse.com)를 연동할 수 있습니다.

### 설정 방법

1. [Langfuse Cloud](https://cloud.langfuse.com) 가입 (무료 플랜 제공)
2. Project 생성 후 **Settings → API Keys** 에서 Public/Secret Key 확인
3. `.env` 파일에 키 추가:

```env
LANGFUSE_PUBLIC_KEY=pk-lf-your-public-key
LANGFUSE_SECRET_KEY=sk-lf-your-secret-key
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

> `LANGFUSE_PUBLIC_KEY`가 미설정이면 트레이싱은 자동으로 비활성화되며, 프로그램은 정상 동작합니다.

Self-hosted Langfuse를 사용하는 경우 `LANGFUSE_BASE_URL`을 해당 서버 주소로 변경하세요 (예: `http://localhost:3000`).

### 비용 추적 설정

Langfuse에서 정확한 비용 계산을 위해:

1. Langfuse 대시보드 → **Project Settings → Models**
2. `gpt-4o` 모델 추가:
   - Input: $2.50 / 1M tokens
   - Output: $10.00 / 1M tokens
3. 저장 후 이후 trace에 자동 비용 산출

### 대시보드에서 확인 가능한 항목

| 탭 | 내용 |
|----|------|
| **Traces** | 각 실행의 전체 타임라인 (Phase 1~5 흐름) |
| **Generations** | 개별 LLM 호출의 input/output, 토큰 수, latency |
| **Cost** | 실행당/일별 비용 추이 |
| **Metrics** | 평균 latency, 총 토큰, 에이전트별 사용량 비교 |

---

## 8. 트러블슈팅

### "ModuleNotFoundError: No module named 'crew'"

```bash
pip install -e ".[dev]"
```

editable 모드로 재설치하세요.

### "openai.AuthenticationError"

`.env` 파일에 유효한 `OPENAI_API_KEY`가 설정되어 있는지 확인하세요.

### "ServerSelectionTimeoutError" (MongoDB)

MongoDB가 실행 중이 아닙니다. 하지만 **프로그램은 샘플 데이터로 자동 폴백**되므로 정상 실행됩니다. MongoDB를 사용하려면 서비스를 시작하세요.

### "Langfuse 인증 실패" 경고 로그

`LANGFUSE_PUBLIC_KEY`와 `LANGFUSE_SECRET_KEY`가 올바른지 확인하세요. Langfuse Cloud 대시보드 → **Settings → API Keys** 에서 키를 재확인할 수 있습니다. 인증 실패해도 프로그램은 **트레이싱 없이 정상 실행**됩니다.

### 테스트 시 "connection refused" 경고 로그

정상입니다. 폴백 테스트에서 의도적으로 MongoDB 연결 실패를 시뮬레이션합니다.
