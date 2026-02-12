"""Runner 테스트 (mock)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from crew.config.agent_card import SAMPLE_PERSONAS
from crew.config.restaurant_card import SAMPLE_RESTAURANTS
from crew.eval.runner import PhaseRunner, load_candidate
from crew.eval.schemas import GoldenRun, PhaseIO


@pytest.fixture
def golden_run() -> GoldenRun:
    personas = [dict(p) for p in SAMPLE_PERSONAS[:2]]
    restaurants = [dict(r) for r in SAMPLE_RESTAURANTS[:3]]
    phases = [
        PhaseIO(
            phase="phase_1_discussion",
            agent_name=SAMPLE_PERSONAS[0]["name"],
            input_description="phase1 input 0",
            output_raw="golden discussion output 0",
        ),
        PhaseIO(
            phase="phase_1_discussion",
            agent_name=SAMPLE_PERSONAS[1]["name"],
            input_description="phase1 input 1",
            output_raw="golden discussion output 1",
        ),
        PhaseIO(
            phase="phase_2_selection",
            agent_name="facilitator",
            input_description="phase2 input",
            output_raw="golden selection output",
        ),
        PhaseIO(
            phase="phase_2_5_allergy_check",
            agent_name="allergy_checker",
            input_description="phase2.5 input",
            output_raw="golden allergy output",
        ),
        PhaseIO(
            phase="phase_3_scoring",
            agent_name=SAMPLE_PERSONAS[0]["name"],
            input_description="phase3 input 0",
            output_raw="golden scoring output 0",
        ),
        PhaseIO(
            phase="phase_3_scoring",
            agent_name=SAMPLE_PERSONAS[1]["name"],
            input_description="phase3 input 1",
            output_raw="golden scoring output 1",
        ),
        PhaseIO(
            phase="phase_4_debate",
            agent_name=SAMPLE_PERSONAS[0]["name"],
            input_description="phase4 input 0",
            output_raw="golden debate output 0",
        ),
        PhaseIO(
            phase="phase_4_debate",
            agent_name=SAMPLE_PERSONAS[1]["name"],
            input_description="phase4 input 1",
            output_raw="golden debate output 1",
        ),
        PhaseIO(
            phase="phase_5_ranking",
            agent_name="facilitator",
            input_description="phase5 input",
            output_raw="golden ranking output",
        ),
        PhaseIO(
            phase="phase_6_vote",
            agent_name=SAMPLE_PERSONAS[0]["name"],
            input_description="phase6 input 0",
            output_raw="golden vote output 0",
        ),
        PhaseIO(
            phase="phase_6_vote",
            agent_name=SAMPLE_PERSONAS[1]["name"],
            input_description="phase6 input 1",
            output_raw="golden vote output 1",
        ),
    ]
    return GoldenRun(
        run_id="test_golden_123",
        personas=personas,
        restaurants=restaurants,
        topic="테스트 회식",
        phases=phases,
    )


@pytest.fixture
def _mock_runner_exec_phase():
    with patch.object(PhaseRunner, "_exec_phase") as mock:
        mock.return_value = ["candidate output 1", "candidate output 2"]
        yield mock


@pytest.fixture
def _mock_runner_llm():
    with (
        patch.object(PhaseRunner, "_build_llm", return_value=MagicMock()),
        patch("crew.eval.runner.Agent", return_value=MagicMock()),
        patch("crew.eval.runner.Task", return_value=MagicMock()),
    ):
        yield


@pytest.fixture
def _mock_runner_crew():
    mock_result = MagicMock()
    mock_result.raw = '{"test": true}'
    mock_result.pydantic = None
    with patch("crew.eval.runner.Crew") as mock_cls:
        instance = MagicMock()
        instance.kickoff.return_value = mock_result
        mock_cls.return_value = instance
        yield mock_cls


class TestPhaseRunner:
    def test_run_all_phases(
        self,
        tmp_path: Path,
        golden_run: GoldenRun,
        _mock_runner_exec_phase,
        _mock_runner_llm,
        _mock_runner_crew,
    ) -> None:
        runner = PhaseRunner(
            model_name="Qwen/Qwen2.5-14B",
            api_base="http://localhost:4000/v1",
        )
        phases = runner.run_all_phases(
            golden=golden_run,
            output_dir=tmp_path,
        )

        # 2 personas: phase1(2) + phase2(1) + phase2.5(1) + phase3(2) +
        # phase4(2) + phase5(1) + phase6(2) = 11
        assert len(phases) == 11

    def test_saves_candidate_file(
        self,
        tmp_path: Path,
        golden_run: GoldenRun,
        _mock_runner_exec_phase,
        _mock_runner_llm,
        _mock_runner_crew,
    ) -> None:
        runner = PhaseRunner(
            model_name="Qwen/Qwen2.5-14B",
            api_base="http://localhost:4000/v1",
        )
        runner.run_all_phases(golden=golden_run, output_dir=tmp_path)

        files = list(tmp_path.glob("*.json"))
        assert len(files) == 1
        data = json.loads(files[0].read_text(encoding="utf-8"))
        assert data["golden_run_id"] == "test_golden_123"
        assert data["model_name"] == "Qwen/Qwen2.5-14B"

    def test_build_llm_config(self) -> None:
        runner = PhaseRunner(
            model_name="qwen-7b-local",
            api_base="http://34.47.68.72:4000/v1",
        )
        with patch("crew.eval.runner.LLM") as mock_llm:
            runner._build_llm()
            mock_llm.assert_called_once_with(
                model="openai/qwen-7b-local",
                base_url="http://34.47.68.72:4000/v1",
                api_key="test-key",
            )


class TestLoadCandidate:
    def test_load(self, tmp_path: Path) -> None:
        data = {
            "golden_run_id": "run123",
            "model_name": "test-model",
            "api_base": "http://localhost:4000/v1",
            "isolated": False,
            "phases": [
                {
                    "phase": "phase_1_discussion",
                    "agent_name": "김철수",
                    "input_description": "입력",
                    "output_raw": "출력",
                    "output_pydantic": None,
                },
            ],
        }
        path = tmp_path / "candidate.json"
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        run_id, model, phases = load_candidate(path)
        assert run_id == "run123"
        assert model == "test-model"
        assert len(phases) == 1
        assert phases[0].agent_name == "김철수"
