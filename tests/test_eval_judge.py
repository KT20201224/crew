"""Judge 평가 테스트 (mock)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from crew.eval.schemas import PhaseIO
from crew.eval.scoring.judge import (
    JUDGE_CRITERIA,
    JudgeConfig,
    judge_phase,
)


@pytest.fixture
def candidate_pio() -> PhaseIO:
    return PhaseIO(
        phase="phase_1_discussion",
        agent_name="김철수",
        input_description="테스트 입력",
        output_raw="1. [김철수네 고기집] - 삼겹살이 맛있습니다\n2. [갈비천국] - 갈비 추천",
    )


@pytest.fixture
def golden_pio() -> PhaseIO:
    return PhaseIO(
        phase="phase_1_discussion",
        agent_name="김철수",
        input_description="테스트 입력",
        output_raw="1. [김철수네 고기집] - 맛과 가성비 좋음\n2. [갈비천국] - 단체석 있음",
    )


def _mock_litellm_response(scores: dict[str, float]) -> MagicMock:
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = json.dumps(scores)
    return mock_response


class TestJudgeConfig:
    def test_defaults(self) -> None:
        cfg = JudgeConfig()
        assert cfg.model == "gpt-5"
        assert cfg.temperature == 0.0
        assert cfg.max_retries == 2

    def test_custom(self) -> None:
        cfg = JudgeConfig(
            model="claude-sonnet-4-5-20250929",
            api_key_env="ANTHROPIC_API_KEY",
            temperature=0.1,
        )
        assert cfg.model == "claude-sonnet-4-5-20250929"


class TestJudgePhase:
    def test_successful_evaluation(
        self, candidate_pio: PhaseIO, golden_pio: PhaseIO,
    ) -> None:
        scores = {
            "relevance": 4.5,
            "consistency": 4.0,
            "reasoning": 3.5,
            "korean_quality": 4.2,
            "completeness": 4.0,
        }
        mock_resp = _mock_litellm_response(scores)

        with patch("crew.eval.scoring.judge.litellm.completion", return_value=mock_resp):
            result = judge_phase(candidate_pio, golden_pio)

        assert len(result) == len(JUDGE_CRITERIA)
        assert result["relevance"] == 4.5
        assert result["consistency"] == 4.0
        for criterion in JUDGE_CRITERIA:
            assert criterion in result
            assert 1.0 <= result[criterion] <= 5.0

    def test_json_parse_failure_retries(
        self, candidate_pio: PhaseIO, golden_pio: PhaseIO,
    ) -> None:
        mock_bad = MagicMock()
        mock_bad.choices = [MagicMock()]
        mock_bad.choices[0].message.content = "이건 JSON이 아닙니다"

        with patch("crew.eval.scoring.judge.litellm.completion", return_value=mock_bad):
            config = JudgeConfig(max_retries=1)
            result = judge_phase(candidate_pio, golden_pio, config=config)

        # 파싱 실패 시 기본 3.0
        for criterion in JUDGE_CRITERIA:
            assert result[criterion] == 3.0

    def test_score_clamping(
        self, candidate_pio: PhaseIO, golden_pio: PhaseIO,
    ) -> None:
        scores = {
            "relevance": 10.0,
            "consistency": -1.0,
            "reasoning": 3.5,
            "korean_quality": 4.0,
            "completeness": 0.0,
        }
        mock_resp = _mock_litellm_response(scores)

        with patch("crew.eval.scoring.judge.litellm.completion", return_value=mock_resp):
            result = judge_phase(candidate_pio, golden_pio)

        assert result["relevance"] == 5.0
        assert result["consistency"] == 1.0
        assert result["completeness"] == 1.0

    def test_embedded_json_in_response(
        self, candidate_pio: PhaseIO, golden_pio: PhaseIO,
    ) -> None:
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = (
            '평가 결과입니다:\n{"relevance": 4.0, "consistency": 4.0, '
            '"reasoning": 3.0, "korean_quality": 4.5, "completeness": 4.0}\n끝.'
        )

        with patch("crew.eval.scoring.judge.litellm.completion", return_value=mock_resp):
            result = judge_phase(candidate_pio, golden_pio)

        assert result["relevance"] == 4.0
        assert result["korean_quality"] == 4.5
