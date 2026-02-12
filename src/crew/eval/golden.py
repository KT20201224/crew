"""Golden Set 생성: GPT-4o 실행 → Phase별 I/O 캡처 → JSON 저장."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import yaml
from crewai import Agent, Crew, Process, Task

from crew.config.agent_card import PersonaCard, persona_to_agent_vars
from crew.config.restaurant_card import RestaurantCard, format_restaurant_list
from crew.eval.schemas import GoldenRun, PhaseIO
from crew.models import RankedRestaurantList

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).parent.parent / "config"
DATA_DIR = Path(__file__).parent.parent.parent.parent / "data" / "golden"


def _load_yaml(filename: str) -> dict[str, Any]:
    path = CONFIG_DIR / filename
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _interpolate(template: str, variables: dict[str, str]) -> str:
    result = template
    for key, value in variables.items():
        result = result.replace(f"{{{key}}}", value)
    return result


def _inject_context(description: str, context_outputs: list[str]) -> str:
    if not context_outputs:
        return description
    context_str = "\n\n".join(
        f"[Result {i}]\n{output}"
        for i, output in enumerate(context_outputs, 1)
    )
    return (
        f"{description}\n\n"
        f"This is the context you're working with:\n{context_str}"
    )


def _exec_phase(
    tasks: list[Task],
    agents: list[Agent],
    verbose: bool = False,
) -> list[str]:
    crew = Crew(
        agents=agents,
        tasks=tasks,
        process=Process.sequential,
        verbose=verbose,
    )
    crew.kickoff()
    return [t.output.raw for t in tasks]


def generate_golden(
    personas: list[PersonaCard],
    restaurants: list[RestaurantCard],
    topic: str = "팀 회식 식당 정하기",
    verbose: bool = False,
    output_dir: Path | None = None,
) -> GoldenRun:
    """GPT-4o로 전체 협상을 실행하고 Phase별 I/O를 캡처."""
    agents_config = _load_yaml("agents.yaml")
    tasks_config = _load_yaml("tasks.yaml")
    restaurant_list_str = format_restaurant_list(restaurants)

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
    fac_cfg = agents_config["facilitator"]
    facilitator = Agent(
        role=fac_cfg["role"].strip(),
        goal=fac_cfg["goal"].strip(),
        backstory=fac_cfg["backstory"].strip(),
        verbose=verbose,
        allow_delegation=False,
    )

    ac_cfg = agents_config["allergy_checker"]
    allergy_checker = Agent(
        role=ac_cfg["role"].strip(),
        goal=ac_cfg["goal"].strip(),
        backstory=_interpolate(
            ac_cfg["backstory"],
            {"all_allergies_summary": all_allergies_summary},
        ).strip(),
        verbose=verbose,
        allow_delegation=False,
    )

    participants: list[Agent] = []
    for persona in personas:
        p_cfg = agents_config["participant"]
        p_vars = persona_to_agent_vars(persona)
        participants.append(
            Agent(
                role=_interpolate(p_cfg["role"], p_vars).strip(),
                goal=_interpolate(p_cfg["goal"], p_vars).strip(),
                backstory=_interpolate(p_cfg["backstory"], p_vars).strip(),
                verbose=verbose,
                allow_delegation=False,
            ),
        )

    phase_ios: list[PhaseIO] = []

    # Phase 1: Discussion
    logger.info("Phase 1: Discussion 실행 중...")
    task_cfg = tasks_config["discussion_task"]
    phase1_tasks: list[Task] = []
    phase1_descriptions: list[str] = []
    for i, persona in enumerate(personas):
        variables = _build_task_vars(persona)
        desc = _interpolate(task_cfg["description"], variables)
        phase1_descriptions.append(desc)
        phase1_tasks.append(
            Task(
                description=desc,
                expected_output=_interpolate(
                    task_cfg["expected_output"], variables,
                ),
                agent=participants[i],
            ),
        )
    discussion_outputs = _exec_phase(phase1_tasks, participants, verbose)
    for i, persona in enumerate(personas):
        phase_ios.append(
            PhaseIO(
                phase="phase_1_discussion",
                agent_name=persona["name"],
                input_description=phase1_descriptions[i],
                output_raw=discussion_outputs[i],
            ),
        )

    # Phase 2: Selection
    logger.info("Phase 2: Selection 실행 중...")
    task_cfg = tasks_config["selection_task"]
    sel_desc = _inject_context(task_cfg["description"], discussion_outputs)
    selection_task = Task(
        description=sel_desc,
        expected_output=task_cfg["expected_output"],
        agent=facilitator,
    )
    selection_output = _exec_phase([selection_task], [facilitator], verbose)[0]
    phase_ios.append(
        PhaseIO(
            phase="phase_2_selection",
            agent_name="facilitator",
            input_description=sel_desc,
            output_raw=selection_output,
        ),
    )

    # Phase 2.5: Allergy Check
    logger.info("Phase 2.5: Allergy Check 실행 중...")
    task_cfg = tasks_config["allergy_check_task"]
    allergy_desc = _inject_context(
        task_cfg["description"], [selection_output],
    )
    allergy_task = Task(
        description=allergy_desc,
        expected_output=task_cfg["expected_output"],
        agent=allergy_checker,
    )
    allergy_output = _exec_phase(
        [allergy_task], [allergy_checker], verbose,
    )[0]
    phase_ios.append(
        PhaseIO(
            phase="phase_2_5_allergy_check",
            agent_name="allergy_checker",
            input_description=allergy_desc,
            output_raw=allergy_output,
        ),
    )

    # Phase 3: Scoring
    logger.info("Phase 3: Scoring 실행 중...")
    task_cfg = tasks_config["scoring_task"]
    phase3_tasks: list[Task] = []
    phase3_descriptions: list[str] = []
    for i, persona in enumerate(personas):
        variables = _build_task_vars(persona)
        desc = _inject_context(
            _interpolate(task_cfg["description"], variables),
            [selection_output, allergy_output],
        )
        phase3_descriptions.append(desc)
        phase3_tasks.append(
            Task(
                description=desc,
                expected_output=_interpolate(
                    task_cfg["expected_output"], variables,
                ),
                agent=participants[i],
            ),
        )
    scoring_outputs = _exec_phase(phase3_tasks, participants, verbose)
    for i, persona in enumerate(personas):
        phase_ios.append(
            PhaseIO(
                phase="phase_3_scoring",
                agent_name=persona["name"],
                input_description=phase3_descriptions[i],
                output_raw=scoring_outputs[i],
            ),
        )

    # Phase 4: Debate
    logger.info("Phase 4: Debate 실행 중...")
    task_cfg = tasks_config["debate_task"]
    phase4_tasks: list[Task] = []
    phase4_descriptions: list[str] = []
    for i, persona in enumerate(personas):
        variables = _build_task_vars(persona)
        desc = _inject_context(
            _interpolate(task_cfg["description"], variables),
            scoring_outputs,
        )
        phase4_descriptions.append(desc)
        phase4_tasks.append(
            Task(
                description=desc,
                expected_output=_interpolate(
                    task_cfg["expected_output"], variables,
                ),
                agent=participants[i],
            ),
        )
    debate_outputs = _exec_phase(phase4_tasks, participants, verbose)
    for i, persona in enumerate(personas):
        phase_ios.append(
            PhaseIO(
                phase="phase_4_debate",
                agent_name=persona["name"],
                input_description=phase4_descriptions[i],
                output_raw=debate_outputs[i],
            ),
        )

    # Phase 5: Final Ranking
    logger.info("Phase 5: Final Ranking 실행 중...")
    task_cfg = tasks_config["final_ranking_task"]
    ranking_desc = _inject_context(
        task_cfg["description"],
        debate_outputs + [allergy_output],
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
        verbose=verbose,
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

    # Phase 6: Virtual Vote
    logger.info("Phase 6: Virtual Vote 실행 중...")
    task_cfg = tasks_config["vote_task"]
    phase6_tasks: list[Task] = []
    phase6_descriptions: list[str] = []
    for i, persona in enumerate(personas):
        variables = _build_task_vars(persona)
        desc = _inject_context(
            _interpolate(task_cfg["description"], variables),
            [ranking_raw],
        )
        phase6_descriptions.append(desc)
        phase6_tasks.append(
            Task(
                description=desc,
                expected_output=_interpolate(
                    task_cfg["expected_output"], variables,
                ),
                agent=participants[i],
            ),
        )
    vote_outputs = _exec_phase(phase6_tasks, participants, verbose)
    for i, persona in enumerate(personas):
        phase_ios.append(
            PhaseIO(
                phase="phase_6_vote",
                agent_name=persona["name"],
                input_description=phase6_descriptions[i],
                output_raw=vote_outputs[i],
            ),
        )

    golden = GoldenRun(
        personas=[dict(p) for p in personas],
        restaurants=[dict(r) for r in restaurants],
        topic=topic,
        phases=phase_ios,
    )

    save_dir = output_dir or DATA_DIR
    save_dir.mkdir(parents=True, exist_ok=True)
    path = save_dir / f"{golden.run_id}.json"
    path.write_text(golden.model_dump_json(indent=2), encoding="utf-8")
    logger.info("Golden Set 저장: %s", path)

    return golden


def load_golden(path: Path) -> GoldenRun:
    """저장된 Golden Set JSON을 로드."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return GoldenRun.model_validate(data)
