"""리포트 생성 테스트."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from crew.eval.reporter import (
    build_report,
    compute_scores,
    print_report,
    save_report,
    upload_to_langfuse,
)
from crew.eval.schemas import EvalReport, EvalScore, GoldenRun, PhaseIO


@pytest.fixture
def golden_and_candidates() -> tuple[GoldenRun, list[PhaseIO]]:
    golden_phases = [
        PhaseIO(
            phase="phase_1_discussion",
            agent_name="김철수",
            input_description="입력1",
            output_raw="1. [김철수네 고기집] - 삼겹살 맛있음\n2. [갈비천국] - 갈비 추천\n3. [마라탕 천국] - 매운맛 좋아함\n" + "추가설명 " * 20,
        ),
        PhaseIO(
            phase="phase_2_selection",
            agent_name="facilitator",
            input_description="입력2",
            output_raw="## 후보 10곳\n" + "\n".join(f"{i}. 식당{i}" for i in range(1, 11)) + "\n" + "설명 " * 50,
        ),
    ]
    golden = GoldenRun(
        run_id="test_golden",
        personas=[{"name": "김철수"}],
        restaurants=[
            {"place_name": "김철수네 고기집"},
            {"place_name": "갈비천국"},
            {"place_name": "마라탕 천국"},
        ],
        topic="테스트",
        phases=golden_phases,
    )
    candidate_phases = [
        PhaseIO(
            phase="phase_1_discussion",
            agent_name="김철수",
            input_description="입력1",
            output_raw="1. [김철수네 고기집] - 삼겹살이 정말 맛있어서 추천합니다\n2. [갈비천국] - 갈비가 훌륭합니다\n3. [마라탕 천국] - 매운 음식 좋아해서\n" + "추가내용 " * 20,
        ),
        PhaseIO(
            phase="phase_2_selection",
            agent_name="facilitator",
            input_description="입력2",
            output_raw="## 후보 10곳\n" + "\n".join(f"{i}. 식당{i}" for i in range(1, 11)) + "\n" + "내용 " * 50,
        ),
    ]
    return golden, candidate_phases


class TestComputeScores:
    def test_compute_with_skip_judge(
        self,
        golden_and_candidates: tuple[GoldenRun, list[PhaseIO]],
    ) -> None:
        golden, candidates = golden_and_candidates
        scores = compute_scores(
            golden=golden,
            candidate_phases=candidates,
            model_name="test-model",
            skip_judge=True,
        )
        assert len(scores) == 2
        for s in scores:
            assert s.model_name == "test-model"
            assert s.golden_run_id == "test_golden"
            assert len(s.rule_scores) > 0
            assert len(s.judge_scores) == 0
            assert 0.0 <= s.total_score <= 1.0

    def test_compute_with_judge(
        self,
        golden_and_candidates: tuple[GoldenRun, list[PhaseIO]],
    ) -> None:
        golden, candidates = golden_and_candidates
        mock_judge_scores = {
            "relevance": 4.0,
            "consistency": 4.0,
            "reasoning": 3.5,
            "korean_quality": 4.5,
            "completeness": 4.0,
        }
        with patch("crew.eval.reporter.judge_phase", return_value=mock_judge_scores):
            scores = compute_scores(
                golden=golden,
                candidate_phases=candidates,
                model_name="test-model",
            )
        assert len(scores) == 2
        for s in scores:
            assert len(s.judge_scores) == 5
            assert s.total_score > 0.0


class TestBuildReport:
    def test_build_empty(self) -> None:
        report = build_report("test", "run1", [])
        assert report.overall_score == 0.0
        assert len(report.phase_scores) == 0

    def test_build_with_scores(self) -> None:
        scores = [
            EvalScore(
                phase="phase_1_discussion",
                agent_name="김철수",
                model_name="test",
                rule_scores={"kr": 0.9},
                total_score=0.85,
                golden_run_id="run1",
            ),
            EvalScore(
                phase="phase_2_selection",
                agent_name="facilitator",
                model_name="test",
                rule_scores={"kr": 0.95},
                total_score=0.90,
                golden_run_id="run1",
            ),
        ]
        report = build_report("test", "run1", scores)
        assert report.overall_score == 0.875
        assert len(report.phase_scores) == 2


class TestPrintReport:
    def test_print_output(self) -> None:
        scores = [
            EvalScore(
                phase="phase_1_discussion",
                agent_name="김철수",
                model_name="test",
                rule_scores={"korean_ratio": 0.9, "format_compliance": 0.8},
                judge_scores={"relevance": 4.0, "consistency": 3.5},
                total_score=0.82,
                golden_run_id="run1",
            ),
        ]
        report = EvalReport(
            model_name="Qwen/Qwen2.5-14B",
            golden_run_id="run1",
            phase_scores=scores,
            overall_score=0.82,
        )
        output = print_report(report)
        assert "Qwen/Qwen2.5-14B" in output
        assert "Phase 1" in output
        assert "Overall" in output

    def test_print_without_judge(self) -> None:
        scores = [
            EvalScore(
                phase="phase_1_discussion",
                agent_name="김철수",
                model_name="test",
                rule_scores={"korean_ratio": 0.9},
                total_score=0.9,
                golden_run_id="run1",
            ),
        ]
        report = EvalReport(
            model_name="test",
            golden_run_id="run1",
            phase_scores=scores,
            overall_score=0.9,
        )
        output = print_report(report)
        assert "N/A" in output


class TestSaveReport:
    def test_saves_json(self, tmp_path: Path) -> None:
        report = EvalReport(
            model_name="test/model",
            golden_run_id="run1",
            overall_score=0.85,
        )
        path = save_report(report, output_dir=tmp_path)
        assert path.exists()
        assert "test_model" in path.name
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["model_name"] == "test/model"
        assert data["overall_score"] == 0.85


class TestUploadToLangfuse:
    def test_upload_success(self) -> None:
        report = EvalReport(
            model_name="test",
            golden_run_id="run1",
            phase_scores=[
                EvalScore(
                    phase="phase_1",
                    agent_name="김철수",
                    model_name="test",
                    rule_scores={"kr": 0.9},
                    judge_scores={"relevance": 4.0},
                    total_score=0.85,
                    golden_run_id="run1",
                ),
            ],
            overall_score=0.85,
        )
        mock_client = MagicMock()
        with patch("langfuse.get_client", return_value=mock_client):
            upload_to_langfuse(report)

        assert mock_client.score.called
        assert mock_client.flush.called

    def test_upload_without_langfuse(self) -> None:
        report = EvalReport(
            model_name="test",
            golden_run_id="run1",
            overall_score=0.0,
        )
        with patch(
            "langfuse.get_client",
            side_effect=Exception("no langfuse"),
        ):
            # Should not raise
            upload_to_langfuse(report)
