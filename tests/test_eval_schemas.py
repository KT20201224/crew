"""eval schemas 단위 테스트."""

from datetime import datetime, timezone

import pytest

from crew.eval.schemas import EvalReport, EvalScore, GoldenRun, PhaseIO


class TestPhaseIO:
    def test_create_minimal(self) -> None:
        pio = PhaseIO(
            phase="phase_1_discussion",
            agent_name="김철수",
            input_description="테스트 입력",
            output_raw="테스트 출력",
        )
        assert pio.phase == "phase_1_discussion"
        assert pio.agent_name == "김철수"
        assert pio.output_pydantic is None

    def test_create_with_pydantic_output(self) -> None:
        pio = PhaseIO(
            phase="phase_5_ranking",
            agent_name="facilitator",
            input_description="랭킹 입력",
            output_raw='{"restaurants": []}',
            output_pydantic={"restaurants": []},
        )
        assert pio.output_pydantic == {"restaurants": []}

    def test_serialization_roundtrip(self) -> None:
        pio = PhaseIO(
            phase="phase_2_selection",
            agent_name="facilitator",
            input_description="선택 입력",
            output_raw="선택 결과",
        )
        data = pio.model_dump()
        restored = PhaseIO.model_validate(data)
        assert restored == pio


class TestGoldenRun:
    def test_defaults(self) -> None:
        gr = GoldenRun(
            personas=[{"name": "김철수"}],
            restaurants=[{"place_name": "테스트 식당"}],
            topic="팀 회식",
            phases=[],
        )
        assert gr.model_name == "gpt-4o"
        assert len(gr.run_id) == 12
        assert isinstance(gr.created_at, datetime)

    def test_custom_run_id(self) -> None:
        gr = GoldenRun(
            run_id="custom123",
            personas=[],
            restaurants=[],
            topic="테스트",
            phases=[],
        )
        assert gr.run_id == "custom123"

    def test_with_phases(self) -> None:
        phases = [
            PhaseIO(
                phase="phase_1_discussion",
                agent_name="김철수",
                input_description="입력",
                output_raw="출력",
            ),
        ]
        gr = GoldenRun(
            personas=[],
            restaurants=[],
            topic="테스트",
            phases=phases,
        )
        assert len(gr.phases) == 1
        assert gr.phases[0].agent_name == "김철수"

    def test_json_roundtrip(self) -> None:
        gr = GoldenRun(
            personas=[{"name": "테스트"}],
            restaurants=[{"place_name": "식당"}],
            topic="회식",
            phases=[],
        )
        json_str = gr.model_dump_json()
        restored = GoldenRun.model_validate_json(json_str)
        assert restored.run_id == gr.run_id
        assert restored.topic == gr.topic


class TestEvalScore:
    def test_create(self) -> None:
        score = EvalScore(
            phase="phase_1_discussion",
            agent_name="김철수",
            model_name="Qwen/Qwen2.5-14B",
            rule_scores={"korean_ratio": 0.9, "format_compliance": 0.8},
            judge_scores={"relevance": 4.0, "consistency": 3.5},
            total_score=0.82,
            golden_run_id="abc123",
        )
        assert score.rule_scores["korean_ratio"] == 0.9
        assert score.judge_scores["relevance"] == 4.0
        assert score.total_score == 0.82

    def test_defaults(self) -> None:
        score = EvalScore(
            phase="phase_1",
            agent_name="test",
            model_name="test-model",
            golden_run_id="run1",
        )
        assert score.rule_scores == {}
        assert score.judge_scores == {}
        assert score.total_score == 0.0


class TestEvalReport:
    def test_create_empty(self) -> None:
        report = EvalReport(
            model_name="Qwen/Qwen2.5-14B",
            golden_run_id="abc123",
        )
        assert report.phase_scores == []
        assert report.overall_score == 0.0
        assert isinstance(report.created_at, datetime)

    def test_create_with_scores(self) -> None:
        scores = [
            EvalScore(
                phase="phase_1",
                agent_name="김철수",
                model_name="test",
                total_score=0.85,
                golden_run_id="run1",
            ),
            EvalScore(
                phase="phase_2",
                agent_name="facilitator",
                model_name="test",
                total_score=0.90,
                golden_run_id="run1",
            ),
        ]
        report = EvalReport(
            model_name="test",
            golden_run_id="run1",
            phase_scores=scores,
            overall_score=0.875,
        )
        assert len(report.phase_scores) == 2
        assert report.overall_score == 0.875
