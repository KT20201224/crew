# Streamlit 협상 뷰어 사용 가이드

## 개요

CrewAI 식당 협상 과정을 브라우저에서 확인할 수 있는 Streamlit 앱이다. 두 가지 모드를 제공한다.

- **결과 뷰어**: 이미 실행한 Golden Set / Candidate 결과를 채팅 형태로 열람
- **실시간 실행**: 브라우저에서 직접 협상을 실행하며 Phase별 진행 상황을 확인

## 실행 방법

```bash
# Streamlit 설치 (최초 1회)
pip install streamlit

# 앱 실행
streamlit run app.py
```

브라우저에서 `http://localhost:8501`이 자동으로 열린다.

---

## 결과 뷰어 탭

저장된 JSON 파일을 채팅 UI로 열람하는 모드이다.

### 사용 방법

1. 앱 상단의 **"결과 뷰어"** 탭 클릭
2. **보기 유형** 선택:
   - `Candidate (로컬 모델)`: `data/candidate/` 디렉토리의 파일
   - `Golden (GPT-4o)`: `data/golden/` 디렉토리의 파일
3. **파일 선택** 드롭다운에서 보고 싶은 JSON 파일 선택
4. Phase별 대화 내용이 채팅 형태로 표시됨

### 기능

- **메타 정보**: 모델명, Run ID, Phase 수 표시
- **Phase 필터**: 특정 Phase만 골라서 볼 수 있음 (예: Discussion만, Vote만)
- **에이전트별 아바타**: 진행자(🎯), 알레르기 전문가(🏥), 참가자별 고유 아바타
- **JSON 원본**: 하단 expander에서 원본 JSON 데이터 확인 가능

### 예시

```bash
# 먼저 Golden Set과 Candidate를 생성해둔 상태에서
python -m crew.eval generate --topic "팀 회식 식당 정하기"
python -m crew.eval run \
  --golden data/golden/{run_id}.json \
  --model qwen-7b-local \
  --api-base http://34.47.68.72:4000/v1

# 앱에서 결과 확인
streamlit run app.py
```

---

## 실시간 실행 탭

브라우저에서 직접 CrewAI 협상을 실행하는 모드이다.

### 사용 방법

1. 앱 상단의 **"실시간 실행"** 탭 클릭
2. **사이드바**에서 설정:
   - 회의 주제 입력
   - 참가자 선택 (2~8명)
   - verbose 체크 (상세 로그)
3. **"협상 시작"** 버튼 클릭
4. Phase 1~6이 순차 실행되며 완료될 때마다 대화 내용이 표시됨

### 진행 표시

각 Phase는 `st.status`로 진행 상태를 표시한다:
- 실행 중: 스피너 + Phase 이름
- 완료: 체크마크 + "완료" 표시

Phase가 완료되면 해당 에이전트의 출력이 채팅 메시지로 바로 나타난다.

### 주의사항

- 실시간 실행은 OpenAI API를 호출하므로 `.env`에 `OPENAI_API_KEY`가 설정되어 있어야 함
- 4명 참가자 기준 전체 실행에 수 분 소요
- 실행 중 브라우저 탭을 닫거나 새로고침하면 진행이 중단됨

---

## 파일 구조

```
crew/
├── app.py                  # Streamlit 앱
├── data/
│   ├── golden/             # Golden Set 결과 (뷰어에서 열람)
│   │   └── {run_id}.json
│   └── candidate/          # Candidate 결과 (뷰어에서 열람)
│       └── {run_id}_{model}.json
```
