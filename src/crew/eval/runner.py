"""Phase별 Candidate 실행: LiteLLM 프록시를 통해 로컬 모델로 Golden Set 입력에 대해 출력 생성."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import yaml
from crewai import LLM, Agent, Crew, Process, Task

from crew.config.agent_card import PersonaCard, persona_to_agent_vars
from crew.config.restaurant_card import RestaurantCard, format_restaurant_list
from crew.eval.schemas import GoldenRun, PhaseIO
from crew.models import RankedRestaurantList

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).parent.parent / "config"
DATA_DIR = Path(__file__).parent.parent.parent.parent / "data" / "candidate"


def _load_yaml(filename: str) -> dict[str, Any]:
    path = CONFIG_DIR / filename
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _interpolate(template: str, variables: dict[str, str]) -> str:
    result = template
    for key, value in variables.items():
        result = result.replace(f"{{{key}}}", value)
    return result


def _truncate(text: str, max_chars: int) -> str:
    """텍스트를 max_chars 이하로 잘라낸다."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n... (truncated)"


def _inject_context(
    description: str,
    context_outputs: list[str],
    max_context_chars: int = 0,
) -> str:
    if not context_outputs:
        return description

    if max_context_chars > 0 and context_outputs:
        per_output = max_context_chars // len(context_outputs)
        context_outputs = [_truncate(o, per_output) for o in context_outputs]

    context_str = "\n\n".join(
        f"[Result {i}]\n{output}"
        for i, output in enumerate(context_outputs, 1)
    )
    return (
        f"{description}\n\n"
        f"This is the context you're working with:\n{context_str}"
    )


class PhaseRunner:
    """Phase별로 candidate 모델 출력을 생성."""

    def __init__(
        self,
        model_name: str,
        api_base: str = "http://localhost:4000/v1",
        api_key: str | None = None,
        max_context_tokens: int = 0,
        verbose: bool = False,
    ) -> None:
        self.model_name = model_name
        self.api_base = api_base
        self.api_key = api_key
        # 0 = 제한 없음. 한국어 기준 1 토큰 ≈ 1.5자로 환산
        self._max_context_chars = int(max_context_tokens * 1.5) if max_context_tokens > 0 else 0
        self.verbose = verbose
        self._agents_config = _load_yaml("agents.yaml")
        self._tasks_config = _load_yaml("tasks.yaml")

    def _build_llm(self) -> LLM:
        """LiteLLM 프록시를 가리키는 LLM 객체 생성."""
        key = self.api_key or os.environ.get("LITELLM_API_KEY") or os.environ.get("OPENAI_API_KEY", "dummy")
        return LLM(
            model=f"openai/{self.model_name}",
            base_url=self.api_base,
            api_key=key,
        )

    def _exec_phase(
        self, tasks: list[Task], agents: list[Agent],
    ) -> list[str]:
        crew = Crew(
            agents=agents,
            tasks=tasks,
            process=Process.sequential,
            verbose=self.verbose,
        )
        crew.kickoff()
        return [t.output.raw for t in tasks]

    def run_all_phases(
        self,
        golden: GoldenRun,
        isolated: bool = False,
        output_dir: Path | None = None,
    ) -> list[PhaseIO]:
        """Golden Set과 동일한 입력으로 모든 Phase를 실행.

        Args:
            golden: Golden Set 데이터
            isolated: True면 Golden context 사용, False면 자체 context 연쇄
            output_dir: 결과 저장 디렉토리
        """
        personas: list[PersonaCard] = [
            PersonaCard(**p) for p in golden.personas  # type: ignore[typeddict-item]
        ]
        restaurants: list[RestaurantCard] = [
            RestaurantCard(**r) for r in golden.restaurants  # type: ignore[typeddict-item]
        ]
        restaurant_list_str = format_restaurant_list(restaurants)
        topic = golden.topic

        lines: list[str] = []
        for p in personas:
            allergies = ", ".join(p["allergies"]) if p["allergies"] else "없음"
            lines.append(f"- {p['name']}: {allergies}")
        all_allergies_summary = "\n".join(lines)

        def _build_task_vars(persona: PersonaCard) -> dict[str, str]:
            p_vars = persona_to_agent_vars(persona)
            p_vars["topic"] = topic
            p_vars["restaurant_list"] = restaurant_list_str
            return p_vars

        # 에이전트 생성
        llm = self._build_llm()

        fac_cfg = self._agents_config["facilitator"]
        facilitator = Agent(
            role=fac_cfg["role"].strip(),
            goal=fac_cfg["goal"].strip(),
            backstory=fac_cfg["backstory"].strip(),
            llm=llm,
            verbose=self.verbose,
            allow_delegation=False,
        )

        ac_cfg = self._agents_config["allergy_checker"]
        allergy_checker = Agent(
            role=ac_cfg["role"].strip(),
            goal=ac_cfg["goal"].strip(),
            backstory=_interpolate(
                ac_cfg["backstory"],
                {"all_allergies_summary": all_allergies_summary},
            ).strip(),
            llm=llm,
            verbose=self.verbose,
            allow_delegation=False,
        )

        participants: list[Agent] = []
        for persona in personas:
            p_cfg = self._agents_config["participant"]
            p_vars = persona_to_agent_vars(persona)
            participants.append(
                Agent(
                    role=_interpolate(p_cfg["role"], p_vars).strip(),
                    goal=_interpolate(p_cfg["goal"], p_vars).strip(),
                    backstory=_interpolate(p_cfg["backstory"], p_vars).strip(),
                    llm=llm,
                    verbose=self.verbose,
                    allow_delegation=False,
                ),
            )

        # Golden phase outputs 인덱싱 (isolated 모드용)
        golden_outputs: dict[str, list[str]] = {}
        for pio in golden.phases:
            golden_outputs.setdefault(pio.phase, []).append(pio.output_raw)

        phase_ios: list[PhaseIO] = []

        try:
            phase_ios = self._run_phases(
                personas, participants, facilitator, allergy_checker,
                golden_outputs, isolated, phase_ios,
            )
        except Exception:
            logger.error(
                "Phase 실행 중 에러 발생. 완료된 %d개 Phase 결과를 저장합니다.",
                len(phase_ios),
            )
            if phase_ios:
                self._save_candidate(golden.run_id, isolated, phase_ios, output_dir)
            raise

        self._save_candidate(golden.run_id, isolated, phase_ios, output_dir)
        return phase_ios

    def _run_phases(
        self,
        personas: list[PersonaCard],
        participants: list[Agent],
        facilitator: Agent,
        allergy_checker: Agent,
        golden_outputs: dict[str, list[str]],
        isolated: bool,
        phase_ios: list[PhaseIO],
    ) -> list[PhaseIO]:
        """실제 Phase 1~6 실행. phase_ios를 in-place로 채운다."""

        def _build_task_vars(persona: PersonaCard) -> dict[str, str]:
            p_vars = persona_to_agent_vars(persona)
            p_vars["topic"] = self._topic
            p_vars["restaurant_list"] = self._restaurant_list_str
            return p_vars

        # Phase 1: Discussion
        logger.info("Phase 1: Discussion 실행 중... (model: %s)", self.model_name)
        task_cfg = self._tasks_config["discussion_task"]
        phase1_tasks: list[Task] = []
        phase1_descs: list[str] = []
        for i, persona in enumerate(personas):
            variables = _build_task_vars(persona)
            desc = _interpolate(task_cfg["description"], variables)
            phase1_descs.append(desc)
            phase1_tasks.append(
                Task(
                    description=desc,
                    expected_output=_interpolate(
                        task_cfg["expected_output"], variables,
                    ),
                    agent=participants[i],
                ),
            )
        discussion_outputs = self._exec_phase(phase1_tasks, participants)
        for i, persona in enumerate(personas):
            phase_ios.append(
                PhaseIO(
                    phase="phase_1_discussion",
                    agent_name=persona["name"],
                    input_description=phase1_descs[i],
                    output_raw=discussion_outputs[i],
                ),
            )

        # context 선택: isolated면 golden, 아니면 자체 출력
        ctx_discussion = (
            golden_outputs.get("phase_1_discussion", [])
            if isolated else discussion_outputs
        )

        # Phase 2: Selection
        logger.info("Phase 2: Selection 실행 중...")
        task_cfg = self._tasks_config["selection_task"]
        sel_desc = _inject_context(task_cfg["description"], ctx_discussion, self._max_context_chars)
        sel_task = Task(
            description=sel_desc,
            expected_output=task_cfg["expected_output"],
            agent=facilitator,
        )
        selection_output = self._exec_phase([sel_task], [facilitator])[0]
        phase_ios.append(
            PhaseIO(
                phase="phase_2_selection",
                agent_name="facilitator",
                input_description=sel_desc,
                output_raw=selection_output,
            ),
        )

        ctx_selection = (
            golden_outputs.get("phase_2_selection", [""])[0]
            if isolated else selection_output
        )

        # Phase 2.5: Allergy Check
        logger.info("Phase 2.5: Allergy Check 실행 중...")
        task_cfg = self._tasks_config["allergy_check_task"]
        allergy_desc = _inject_context(
            task_cfg["description"], [ctx_selection], self._max_context_chars,
        )
        allergy_task = Task(
            description=allergy_desc,
            expected_output=task_cfg["expected_output"],
            agent=allergy_checker,
        )
        allergy_output = self._exec_phase(
            [allergy_task], [allergy_checker],
        )[0]
        phase_ios.append(
            PhaseIO(
                phase="phase_2_5_allergy_check",
                agent_name="allergy_checker",
                input_description=allergy_desc,
                output_raw=allergy_output,
            ),
        )

        ctx_allergy = (
            golden_outputs.get("phase_2_5_allergy_check", [""])[0]
            if isolated else allergy_output
        )

        # Phase 3: Scoring
        logger.info("Phase 3: Scoring 실행 중...")
        task_cfg = self._tasks_config["scoring_task"]
        phase3_tasks: list[Task] = []
        phase3_descs: list[str] = []
        for i, persona in enumerate(personas):
            variables = _build_task_vars(persona)
            desc = _inject_context(
                _interpolate(task_cfg["description"], variables),
                [ctx_selection, ctx_allergy],
                self._max_context_chars,
            )
            phase3_descs.append(desc)
            phase3_tasks.append(
                Task(
                    description=desc,
                    expected_output=_interpolate(
                        task_cfg["expected_output"], variables,
                    ),
                    agent=participants[i],
                ),
            )
        scoring_outputs = self._exec_phase(phase3_tasks, participants)
        for i, persona in enumerate(personas):
            phase_ios.append(
                PhaseIO(
                    phase="phase_3_scoring",
                    agent_name=persona["name"],
                    input_description=phase3_descs[i],
                    output_raw=scoring_outputs[i],
                ),
            )

        ctx_scoring = (
            golden_outputs.get("phase_3_scoring", [])
            if isolated else scoring_outputs
        )

        # Phase 4: Debate
        logger.info("Phase 4: Debate 실행 중...")
        task_cfg = self._tasks_config["debate_task"]
        phase4_tasks: list[Task] = []
        phase4_descs: list[str] = []
        for i, persona in enumerate(personas):
            variables = _build_task_vars(persona)
            desc = _inject_context(
                _interpolate(task_cfg["description"], variables),
                ctx_scoring,
                self._max_context_chars,
            )
            phase4_descs.append(desc)
            phase4_tasks.append(
                Task(
                    description=desc,
                    expected_output=_interpolate(
                        task_cfg["expected_output"], variables,
                    ),
                    agent=participants[i],
                ),
            )
        debate_outputs = self._exec_phase(phase4_tasks, participants)
        for i, persona in enumerate(personas):
            phase_ios.append(
                PhaseIO(
                    phase="phase_4_debate",
                    agent_name=persona["name"],
                    input_description=phase4_descs[i],
                    output_raw=debate_outputs[i],
                ),
            )

        ctx_debate = (
            golden_outputs.get("phase_4_debate", [])
            if isolated else debate_outputs
        )

        # Phase 5: Final Ranking
        logger.info("Phase 5: Final Ranking 실행 중...")
        task_cfg = self._tasks_config["final_ranking_task"]
        ranking_desc = _inject_context(
            task_cfg["description"],
            ctx_debate + [ctx_allergy],
            self._max_context_chars,
        )
        final_task = Task(
            description=ranking_desc,
            expected_output=task_cfg["expected_output"],
            agent=facilitator,
            output_pydantic=RankedRestaurantList,
        )
        final_crew = Crew(
            agents=[facilitator],
            tasks=[final_task],
            process=Process.sequential,
            verbose=self.verbose,
        )
        result = final_crew.kickoff()
        ranking_raw = result.raw
        ranking_pydantic = None
        if isinstance(result.pydantic, RankedRestaurantList):
            ranking_pydantic = result.pydantic.model_dump()
        phase_ios.append(
            PhaseIO(
                phase="phase_5_ranking",
                agent_name="facilitator",
                input_description=ranking_desc,
                output_raw=ranking_raw,
                output_pydantic=ranking_pydantic,
            ),
        )

        ctx_ranking = (
            golden_outputs.get("phase_5_ranking", [""])[0]
            if isolated else ranking_raw
        )

        # Phase 6: Virtual Vote
        logger.info("Phase 6: Virtual Vote 실행 중...")
        task_cfg = self._tasks_config["vote_task"]
        phase6_tasks: list[Task] = []
        phase6_descs: list[str] = []
        for i, persona in enumerate(personas):
            variables = _build_task_vars(persona)
            desc = _inject_context(
                _interpolate(task_cfg["description"], variables),
                [ctx_ranking],
                self._max_context_chars,
            )
            phase6_descs.append(desc)
            phase6_tasks.append(
                Task(
                    description=desc,
                    expected_output=_interpolate(
                        task_cfg["expected_output"], variables,
                    ),
                    agent=participants[i],
                ),
            )
        vote_outputs = self._exec_phase(phase6_tasks, participants)
        for i, persona in enumerate(personas):
            phase_ios.append(
                PhaseIO(
                    phase="phase_6_vote",
                    agent_name=persona["name"],
                    input_description=phase6_descs[i],
                    output_raw=vote_outputs[i],
                ),
            )

        self._save_candidate(golden.run_id, isolated, phase_ios, output_dir)
        return phase_ios

    def _save_candidate(
        self,
        golden_run_id: str,
        isolated: bool,
        phase_ios: list[PhaseIO],
        output_dir: Path | None,
    ) -> Path:
        save_dir = output_dir or DATA_DIR
        save_dir.mkdir(parents=True, exist_ok=True)
        candidate_data = {
            "golden_run_id": golden_run_id,
            "model_name": self.model_name,
            "api_base": self.api_base,
            "isolated": isolated,
            "phases": [p.model_dump() for p in phase_ios],
        }
        path = save_dir / f"{golden_run_id}_{self.model_name.replace('/', '_')}.json"
        path.write_text(
            json.dumps(candidate_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("Candidate 결과 저장: %s", path)
        return path


def load_candidate(path: Path) -> tuple[str, str, list[PhaseIO]]:
    """저장된 Candidate 결과를 로드.

    Returns:
        (golden_run_id, model_name, phases)
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    phases = [PhaseIO.model_validate(p) for p in data["phases"]]
    return data["golden_run_id"], data["model_name"], phases
