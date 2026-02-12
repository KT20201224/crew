"""평가 파이프라인 데이터 모델."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field


class PhaseIO(BaseModel):
    """단일 Phase의 입력/출력 쌍."""

    phase: str = Field(description="phase_1_discussion, phase_2_selection 등")
    agent_name: str = Field(description="김철수, facilitator, allergy_checker 등")
    input_description: str = Field(description="태스크 description (context 주입 후)")
    output_raw: str = Field(description="에이전트 원문 출력")
    output_pydantic: dict | None = Field(
        default=None,
        description="Phase 5만: RankedRestaurantList dict",
    )


class GoldenRun(BaseModel):
    """GPT-4o 1회 실행의 전체 기록."""

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    model_name: str = Field(default="gpt-4o")
    personas: list[dict] = Field(description="PersonaCard 목록")
    restaurants: list[dict] = Field(description="RestaurantCard 목록")
    topic: str = Field(description="회의 주제")
    phases: list[PhaseIO] = Field(description="Phase 1~6 전체 출력")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class EvalScore(BaseModel):
    """단일 Phase x 단일 에이전트의 평가 점수."""

    phase: str
    agent_name: str
    model_name: str = Field(description="평가 대상 모델명")
    rule_scores: dict[str, float] = Field(
        default_factory=dict,
        description="rule-based 점수 (예: format_compliance, pydantic_parse)",
    )
    judge_scores: dict[str, float] = Field(
        default_factory=dict,
        description="LLM-as-Judge 점수 (예: relevance, consistency)",
    )
    total_score: float = Field(default=0.0)
    golden_run_id: str = Field(description="비교 대상 Golden Set run_id")


class EvalReport(BaseModel):
    """모델 1개의 전체 평가 리포트."""

    model_name: str
    golden_run_id: str
    phase_scores: list[EvalScore] = Field(default_factory=list)
    overall_score: float = Field(default=0.0)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
