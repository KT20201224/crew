# crew - 페르소나 기반 식당 협상 시스템

## 프로젝트 개요

CrewAI 기반의 멀티 에이전트 시스템으로, 1~8명의 페르소나(참가자)가 MongoDB의 실제 식당 데이터를 기반으로 토론·점수평가·투표하여 **Top 5 식당 랭킹**을 반환하는 협상 시뮬레이션이다.

## 기술 스택

- **Python** 3.11+
- **CrewAI** 1.9.x (`crewai[tools]`)
- **LLM**: OpenAI GPT-4o
- **DB**: MongoDB (pymongo)
- **데이터 검증**: Pydantic v2
- **환경변수**: python-dotenv

## 디렉토리 구조

```
crew/
├── CLAUDE.md
├── pyproject.toml
├── .env.example          # OPENAI_API_KEY, OPENAI_MODEL_NAME, MONGO_URI, MONGO_DB_NAME
├── src/crew/
│   ├── __init__.py
│   ├── main.py           # 엔트리포인트 (run, main with argparse)
│   ├── crew.py           # RestaurantNegotiationCrew 클래스
│   ├── models.py          # Pydantic 출력 모델 (RankedRestaurantList 등)
│   ├── config/
│   │   ├── agents.yaml   # 에이전트 정의 (facilitator, allergy_checker, participant)
│   │   ├── tasks.yaml    # 태스크 정의 (5단계 협상 플로우)
│   │   ├── agent_card.py # PersonaCard 타입 + 샘플 페르소나 + persona_to_agent_vars()
│   │   └── restaurant_card.py  # RestaurantCard 타입 + 포맷팅 함수 + 샘플 식당 20곳
│   └── tools/
│       ├── __init__.py
│       ├── mongo_client.py      # MongoDB 연결 싱글톤
│       ├── restaurant_search.py # CrewAI BaseTool (에이전트용 식당 검색)
│       └── persona_loader.py    # 유틸리티 (페르소나/식당 로딩 + 폴백)
├── tests/
│   ├── conftest.py
│   ├── test_mongo_client.py
│   ├── test_restaurant_search.py
│   ├── test_persona_loader.py
│   ├── test_models.py
│   ├── test_crew.py
│   └── test_integration.py      # 실제 LLM 호출 E2E (RUN_INTEGRATION_TESTS=1 필요)
└── scripts/
    └── seed_mongo.py     # 샘플 데이터 MongoDB 시딩 + 인덱스 생성
```

## 아키텍처

### 에이전트 설계 (3종)

| 에이전트 | 역할 | 인스턴스 수 | 특징 |
|---------|------|-----------|------|
| `facilitator` | 진행 조정자 | 1 (고정) | 데이터 기반 합의, 알레르기 안전 원칙 |
| `allergy_checker` | 알레르기 전문가 | 1 (고정) | 메뉴 분석, O/△/X 등급 부여 |
| `participant` | 식사 모임 참가자 | N (1~8, 동적) | PersonaCard 기반 템플릿 변수 바인딩 |

- `@CrewBase` 데코레이터 미사용 — 동적 에이전트 수에 맞지 않으므로 `Agent()` 직접 생성
- 모든 에이전트 `allow_delegation=False`

### 5단계 태스크 플로우

```
Phase 1: discussion_task (participant × N, 병렬)
  │  각 참가자가 식당 목록 + restaurant_search 도구로 선호 3~5곳 선정
  ▼
Phase 2: selection_task (facilitator × 1)
  │  토론 결과 종합 → 후보 10곳 선정
  │  context: [모든 discussion_task]
  ▼
Phase 2.5: allergy_check_task (allergy_checker × 1)
  │  10곳의 메뉴 분석 → 안전(O)/주의(△)/위험(X) 등급 부여
  │  context: [selection_task]
  ▼
Phase 3: scoring_task (participant × N, 병렬)
  │  1~5점 척도로 점수 평가
  │  context: [selection_task, allergy_check_task]
  ▼
Phase 4: debate_task (participant × N, 병렬)
  │  다른 참가자 점수 확인 후 재고, 최종 개인 Top 5 확정
  │  context: [모든 scoring_task]
  ▼
Phase 5: final_ranking_task (facilitator × 1)
     점수 합산 + 알레르기 위험 제외 → Top 5 랭킹
     context: [모든 debate_task, allergy_check_task]
     output_pydantic: RankedRestaurantList
```

총 태스크 수: `3N + 3` (N=참가자 수). Phase 1/3/4는 `async_execution=True`로 병렬 실행.

### 데이터 모델

**PersonaCard** (`agent_card.py`):
```
id, name, gender, age, allergies, like_categories, like_ingredients, extra_info
```

**RestaurantCard** (`restaurant_card.py`): MongoDB 스키마 매칭
```
place_name, category_detail, menus[{title, price, description}], amenities,
business_hour, road_address_name, review_count, location, rating
```

**RankedRestaurantList** (`models.py`): Pydantic 구조화 출력
```
restaurants[{rank, place_name, category_detail, address, representative_menus,
            total_score, pros, cons, allergy_warnings}],
participant_summary, consensus_notes
```

## 개발 규칙

### CrewAI 패턴

- 에이전트 정의는 **`config/agents.yaml`** 에서만 관리
- 태스크 정의는 **`config/tasks.yaml`** 에서만 관리
- `context` 필드로 태스크 간 의존성 연결
- MongoDB 연결 실패 시 SAMPLE 데이터로 폴백

### 코드 작성 시 주의사항

- `.env` 파일은 절대 커밋하지 않음
- CrewAI Agent/Task 생성 로직은 `crew.py`에 집중
- `main.py`는 엔트리포인트로서 입력 처리와 Crew 실행만 담당
- 참가자 최대 8명 제한 (토큰 사용량 관리)

## 실행 방법

```bash
# 환경 설정
cp .env.example .env
# .env에 OPENAI_API_KEY 설정

# 의존성 설치
pip install -e ".[dev]"

# MongoDB 시딩 (선택)
python scripts/seed_mongo.py

# 실행 (기본)
crew

# CLI 옵션
crew --topic "팀 회식 식당 정하기" --persona-ids p1 p2 p3 --verbose

# 또는
python -m crew.main
```

## 테스트

```bash
# 단위 테스트
pytest tests/ -v --ignore=tests/test_integration.py

# 커버리지
pytest tests/ --cov=src --cov-report=term-missing --ignore=tests/test_integration.py

# 통합 테스트 (실제 LLM 호출, API 키 필요)
RUN_INTEGRATION_TESTS=1 pytest tests/test_integration.py -v -s
```
