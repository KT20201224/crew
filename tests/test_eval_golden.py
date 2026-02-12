"""Golden Set 생성 테스트 (mock)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from crew.config.agent_card import SAMPLE_PERSONAS
from crew.config.restaurant_card import SAMPLE_RESTAURANTS
from crew.eval.golden import generate_golden, load_golden
from crew.eval.schemas import GoldenRun, PhaseIO


@pytest.fixture
def _mock_exec_phase():
    """_exec_phase를 mock하여 실제 LLM 호출 방지."""
    with patch("crew.eval.golden._exec_phase") as mock:
        mock.return_value = ["mock output 1", "mock output 2"]
        yield mock


@pytest.fixture
def _mock_crew_kickoff():
    """Crew.kickoff을 mock."""
    mock_result = MagicMock()
    mock_result.raw = '{"restaurants": [], "participant_summary": "요약", "consensus_notes": "합의"}'
    mock_result.pydantic = None
    with patch("crew.eval.golden.Crew") as mock_crew_cls:
        instance = MagicMock()
        instance.kickoff.return_value = mock_result
        mock_crew_cls.return_value = instance
        yield mock_crew_cls


class TestGenerateGolden:
    def test_generates_golden_run(
        self, tmp_path: Path, _mock_exec_phase, _mock_crew_kickoff,
    ) -> None:
        personas = list(SAMPLE_PERSONAS[:2])
        restaurants = list(SAMPLE_RESTAURANTS[:3])

        golden = generate_golden(
            personas=personas,
            restaurants=restaurants,
            topic="테스트 회식",
            output_dir=tmp_path,
        )

        assert isinstance(golden, GoldenRun)
        assert golden.topic == "테스트 회식"
        assert golden.model_name == "gpt-4o"
        assert len(golden.personas) == 2
        assert len(golden.restaurants) == 3
        # Phase 1 (x2) + Phase 2 (x1) + Phase 2.5 (x1) + Phase 3 (x2) +
        # Phase 4 (x2) + Phase 5 (x1) + Phase 6 (x2) = 11
        assert len(golden.phases) == 11

    def test_saves_json_file(
        self, tmp_path: Path, _mock_exec_phase, _mock_crew_kickoff,
    ) -> None:
        personas = list(SAMPLE_PERSONAS[:2])
        restaurants = list(SAMPLE_RESTAURANTS[:3])

        golden = generate_golden(
            personas=personas,
            restaurants=restaurants,
            topic="테스트",
            output_dir=tmp_path,
        )

        json_path = tmp_path / f"{golden.run_id}.json"
        assert json_path.exists()
        data = json.loads(json_path.read_text(encoding="utf-8"))
        assert data["run_id"] == golden.run_id
        assert data["topic"] == "테스트"

    def test_phase_names_correct(
        self, tmp_path: Path, _mock_exec_phase, _mock_crew_kickoff,
    ) -> None:
        personas = list(SAMPLE_PERSONAS[:2])
        restaurants = list(SAMPLE_RESTAURANTS[:3])

        golden = generate_golden(
            personas=personas,
            restaurants=restaurants,
            topic="테스트",
            output_dir=tmp_path,
        )

        phase_names = [p.phase for p in golden.phases]
        assert "phase_1_discussion" in phase_names
        assert "phase_2_selection" in phase_names
        assert "phase_2_5_allergy_check" in phase_names
        assert "phase_3_scoring" in phase_names
        assert "phase_4_debate" in phase_names
        assert "phase_5_ranking" in phase_names
        assert "phase_6_vote" in phase_names


class TestLoadGolden:
    def test_load_from_file(self, tmp_path: Path) -> None:
        golden = GoldenRun(
            run_id="test123",
            personas=[{"name": "테스트"}],
            restaurants=[{"place_name": "식당"}],
            topic="테스트 주제",
            phases=[
                PhaseIO(
                    phase="phase_1_discussion",
                    agent_name="테스트",
                    input_description="입력",
                    output_raw="출력",
                ),
            ],
        )
        path = tmp_path / "test123.json"
        path.write_text(golden.model_dump_json(indent=2), encoding="utf-8")

        loaded = load_golden(path)
        assert loaded.run_id == "test123"
        assert loaded.topic == "테스트 주제"
        assert len(loaded.phases) == 1
