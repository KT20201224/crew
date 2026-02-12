import logging
from pathlib import Path
from typing import Any

import yaml
from crewai import Agent, Crew, Process, Task

from crew.config.agent_card import PersonaCard, persona_to_agent_vars
from crew.config.restaurant_card import RestaurantCard, format_restaurant_list
from crew.models import NegotiationResult, PersonaVoteOutput, RankedRestaurantList
from crew.observability import is_langfuse_enabled
from crew.tools.restaurant_search import RestaurantSearchTool

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).parent / "config"


class RestaurantNegotiationCrew:
    """페르소나 기반 식당 협상 크루."""

    def __init__(
        self,
        personas: list[PersonaCard],
        restaurants: list[RestaurantCard],
        topic: str = "팀 회식 식당 정하기",
        verbose: bool = False,
    ) -> None:
        self.personas = personas
        self.restaurants = restaurants
        self.topic = topic
        self.verbose = verbose

        self._agents_config = self._load_yaml("agents.yaml")
        self._tasks_config = self._load_yaml("tasks.yaml")

        self._search_tool = RestaurantSearchTool()
        self._restaurant_list_str = format_restaurant_list(restaurants)
        self._all_allergies_summary = self._build_allergies_summary()

    def _load_yaml(self, filename: str) -> dict[str, Any]:
        """YAML 설정 파일 로드."""
        path = CONFIG_DIR / filename
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _build_allergies_summary(self) -> str:
        """전체 참가자 알레르기 정보를 요약 문자열로 생성."""
        lines: list[str] = []
        for p in self.personas:
            allergies = ", ".join(p["allergies"]) if p["allergies"] else "없음"
            lines.append(f"- {p['name']}: {allergies}")
        return "\n".join(lines)

    def _interpolate(self, template: str, variables: dict[str, str]) -> str:
        """YAML 템플릿 문자열의 변수를 바인딩."""
        result = template
        for key, value in variables.items():
            result = result.replace(f"{{{key}}}", value)
        return result

    def _create_facilitator(self) -> Agent:
        """Facilitator 에이전트 생성."""
        config = self._agents_config["facilitator"]
        return Agent(
            role=config["role"].strip(),
            goal=config["goal"].strip(),
            backstory=config["backstory"].strip(),
            verbose=self.verbose,
            allow_delegation=False,
        )

    def _create_allergy_checker(self) -> Agent:
        """Allergy Checker 에이전트 생성."""
        config = self._agents_config["allergy_checker"]
        variables = {"all_allergies_summary": self._all_allergies_summary}
        return Agent(
            role=config["role"].strip(),
            goal=config["goal"].strip(),
            backstory=self._interpolate(config["backstory"], variables).strip(),
            verbose=self.verbose,
            allow_delegation=False,
        )

    def _create_participant(self, persona: PersonaCard) -> Agent:
        """Participant 에이전트를 PersonaCard 데이터로 생성."""
        config = self._agents_config["participant"]
        variables = persona_to_agent_vars(persona)
        return Agent(
            role=self._interpolate(config["role"], variables).strip(),
            goal=self._interpolate(config["goal"], variables).strip(),
            backstory=self._interpolate(config["backstory"], variables).strip(),
            tools=[self._search_tool],
            verbose=self.verbose,
            allow_delegation=False,
        )

    def _build_task_variables(self, persona: PersonaCard) -> dict[str, str]:
        """태스크 템플릿 변수를 빌드."""
        p_vars = persona_to_agent_vars(persona)
        p_vars["topic"] = self.topic
        p_vars["restaurant_list"] = self._restaurant_list_str
        return p_vars

    def build_crew(self) -> Crew:
        """5단계 태스크를 조립하여 Crew 반환."""
        facilitator = self._create_facilitator()
        allergy_checker = self._create_allergy_checker()
        participants: list[Agent] = []
        for persona in self.personas:
            participants.append(self._create_participant(persona))

        all_tasks: list[Task] = []

        # Phase 1: discussion_task (participant x N, 병렬)
        discussion_tasks: list[Task] = []
        task_config = self._tasks_config["discussion_task"]
        for i, persona in enumerate(self.personas):
            variables = self._build_task_variables(persona)
            task = Task(
                description=self._interpolate(task_config["description"], variables),
                expected_output=self._interpolate(
                    task_config["expected_output"], variables
                ),
                agent=participants[i],
                async_execution=True,
            )
            discussion_tasks.append(task)
        all_tasks.extend(discussion_tasks)

        # Phase 2: selection_task (facilitator x 1)
        task_config = self._tasks_config["selection_task"]
        selection_task = Task(
            description=task_config["description"],
            expected_output=task_config["expected_output"],
            agent=facilitator,
            context=discussion_tasks,
        )
        all_tasks.append(selection_task)

        # Phase 2.5: allergy_check_task (allergy_checker x 1)
        task_config = self._tasks_config["allergy_check_task"]
        allergy_check_task = Task(
            description=task_config["description"],
            expected_output=task_config["expected_output"],
            agent=allergy_checker,
            context=[selection_task],
        )
        all_tasks.append(allergy_check_task)

        # Phase 3: scoring_task (participant x N, 병렬)
        scoring_tasks: list[Task] = []
        task_config = self._tasks_config["scoring_task"]
        for i, persona in enumerate(self.personas):
            variables = self._build_task_variables(persona)
            task = Task(
                description=self._interpolate(task_config["description"], variables),
                expected_output=self._interpolate(
                    task_config["expected_output"], variables
                ),
                agent=participants[i],
                context=[selection_task, allergy_check_task],
                async_execution=True,
            )
            scoring_tasks.append(task)
        all_tasks.extend(scoring_tasks)

        # Phase 4: debate_task (participant x N, 순차)
        # CrewAI 제약: async 태스크의 context에 다른 async 태스크를 넣을 수 없음
        debate_tasks: list[Task] = []
        task_config = self._tasks_config["debate_task"]
        for i, persona in enumerate(self.personas):
            variables = self._build_task_variables(persona)
            task = Task(
                description=self._interpolate(task_config["description"], variables),
                expected_output=self._interpolate(
                    task_config["expected_output"], variables
                ),
                agent=participants[i],
                context=scoring_tasks,
            )
            debate_tasks.append(task)
        all_tasks.extend(debate_tasks)

        # Phase 5: final_ranking_task (facilitator x 1)
        task_config = self._tasks_config["final_ranking_task"]
        final_ranking_task = Task(
            description=task_config["description"],
            expected_output=task_config["expected_output"],
            agent=facilitator,
            context=debate_tasks + [allergy_check_task],
            output_pydantic=RankedRestaurantList,
        )
        all_tasks.append(final_ranking_task)

        # Phase 6: vote_task (participant x N)
        vote_tasks: list[Task] = []
        task_config = self._tasks_config["vote_task"]
        for i, persona in enumerate(self.personas):
            variables = self._build_task_variables(persona)
            task = Task(
                description=self._interpolate(task_config["description"], variables),
                expected_output=self._interpolate(
                    task_config["expected_output"], variables
                ),
                agent=participants[i],
                context=[final_ranking_task],
            )
            vote_tasks.append(task)
        all_tasks.extend(vote_tasks)

        self._final_ranking_task = final_ranking_task
        self._vote_tasks = vote_tasks

        return Crew(
            agents=[facilitator, allergy_checker, *participants],
            tasks=all_tasks,
            process=Process.sequential,
            verbose=self.verbose,
        )

    def run(self) -> NegotiationResult:
        """크루 실행 후 NegotiationResult (랭킹 + 투표) 반환."""
        if is_langfuse_enabled():
            return self._run_phased_with_tracing()

        crew = self.build_crew()
        logger.info(
            "크루 시작: %d명 참가자, %d곳 식당, %d개 태스크",
            len(self.personas),
            len(self.restaurants),
            len(crew.tasks),
        )
        crew.kickoff()

        ranking_output = self._final_ranking_task.output
        if isinstance(ranking_output.pydantic, RankedRestaurantList):
            ranking = ranking_output.pydantic
        else:
            logger.warning("Pydantic 출력 파싱 실패. raw 출력에서 변환 시도.")
            ranking = RankedRestaurantList.model_validate_json(
                ranking_output.raw,
            )

        votes = [
            PersonaVoteOutput(
                persona_name=self.personas[i]["name"],
                vote_text=t.output.raw,
            )
            for i, t in enumerate(self._vote_tasks)
        ]

        return NegotiationResult(ranking=ranking, votes=votes)

    def _inject_context(
        self, description: str, context_outputs: list[str],
    ) -> str:
        """이전 Phase 출력을 태스크 설명에 컨텍스트로 주입."""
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
        self, tasks: list[Task], agents: list[Agent],
    ) -> list[str]:
        """단일 Phase의 Crew를 실행하고 태스크 출력 문자열 리스트를 반환."""
        crew = Crew(
            agents=agents,
            tasks=tasks,
            process=Process.sequential,
            verbose=self.verbose,
        )
        crew.kickoff()
        return [t.output.raw for t in tasks]

    def _run_phased_with_tracing(self) -> NegotiationResult:
        """Phase별로 분리 실행하여 Langfuse 계층 트레이싱을 생성."""
        from langfuse import get_client

        langfuse = get_client()

        facilitator = self._create_facilitator()
        allergy_checker = self._create_allergy_checker()
        participants = [self._create_participant(p) for p in self.personas]

        num_tasks = 4 * len(self.personas) + 3
        logger.info(
            "크루 시작 (계층 트레이싱): %d명 참가자, %d곳 식당, %d개 태스크",
            len(self.personas),
            len(self.restaurants),
            num_tasks,
        )

        with langfuse.start_as_current_observation(
            as_type="span",
            name="restaurant-negotiation",
            metadata={
                "topic": self.topic,
                "num_participants": len(self.personas),
                "num_restaurants": len(self.restaurants),
                "num_tasks": num_tasks,
            },
        ):
            # Phase 1: Discussion (participant × N)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 1: Discussion",
            ):
                phase1_tasks: list[Task] = []
                task_cfg = self._tasks_config["discussion_task"]
                for i, persona in enumerate(self.personas):
                    variables = self._build_task_variables(persona)
                    phase1_tasks.append(
                        Task(
                            description=self._interpolate(
                                task_cfg["description"], variables,
                            ),
                            expected_output=self._interpolate(
                                task_cfg["expected_output"], variables,
                            ),
                            agent=participants[i],
                        ),
                    )
                discussion_outputs = self._exec_phase(
                    phase1_tasks, participants,
                )

            # Phase 2: Selection (facilitator × 1)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 2: Selection",
            ):
                task_cfg = self._tasks_config["selection_task"]
                selection_task = Task(
                    description=self._inject_context(
                        task_cfg["description"], discussion_outputs,
                    ),
                    expected_output=task_cfg["expected_output"],
                    agent=facilitator,
                )
                selection_output = self._exec_phase(
                    [selection_task], [facilitator],
                )[0]

            # Phase 2.5: Allergy Check (allergy_checker × 1)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 2.5: Allergy Check",
            ):
                task_cfg = self._tasks_config["allergy_check_task"]
                allergy_task = Task(
                    description=self._inject_context(
                        task_cfg["description"], [selection_output],
                    ),
                    expected_output=task_cfg["expected_output"],
                    agent=allergy_checker,
                )
                allergy_output = self._exec_phase(
                    [allergy_task], [allergy_checker],
                )[0]

            # Phase 3: Scoring (participant × N)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 3: Scoring",
            ):
                phase3_tasks: list[Task] = []
                task_cfg = self._tasks_config["scoring_task"]
                for i, persona in enumerate(self.personas):
                    variables = self._build_task_variables(persona)
                    phase3_tasks.append(
                        Task(
                            description=self._inject_context(
                                self._interpolate(
                                    task_cfg["description"], variables,
                                ),
                                [selection_output, allergy_output],
                            ),
                            expected_output=self._interpolate(
                                task_cfg["expected_output"], variables,
                            ),
                            agent=participants[i],
                        ),
                    )
                scoring_outputs = self._exec_phase(
                    phase3_tasks, participants,
                )

            # Phase 4: Debate (participant × N)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 4: Debate",
            ):
                phase4_tasks: list[Task] = []
                task_cfg = self._tasks_config["debate_task"]
                for i, persona in enumerate(self.personas):
                    variables = self._build_task_variables(persona)
                    phase4_tasks.append(
                        Task(
                            description=self._inject_context(
                                self._interpolate(
                                    task_cfg["description"], variables,
                                ),
                                scoring_outputs,
                            ),
                            expected_output=self._interpolate(
                                task_cfg["expected_output"], variables,
                            ),
                            agent=participants[i],
                        ),
                    )
                debate_outputs = self._exec_phase(
                    phase4_tasks, participants,
                )

            # Phase 5: Final Ranking (facilitator × 1)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 5: Final Ranking",
            ):
                task_cfg = self._tasks_config["final_ranking_task"]
                final_task = Task(
                    description=self._inject_context(
                        task_cfg["description"],
                        debate_outputs + [allergy_output],
                    ),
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

            # Phase 6: Virtual Vote (participant × N)
            with langfuse.start_as_current_observation(
                as_type="span",
                name="Phase 6: Virtual Vote",
            ):
                phase6_tasks: list[Task] = []
                task_cfg = self._tasks_config["vote_task"]
                for i, persona in enumerate(self.personas):
                    variables = self._build_task_variables(persona)
                    phase6_tasks.append(
                        Task(
                            description=self._inject_context(
                                self._interpolate(
                                    task_cfg["description"], variables,
                                ),
                                [ranking_raw],
                            ),
                            expected_output=self._interpolate(
                                task_cfg["expected_output"], variables,
                            ),
                            agent=participants[i],
                        ),
                    )
                vote_outputs = self._exec_phase(
                    phase6_tasks, participants,
                )

        langfuse.flush()

        if isinstance(result.pydantic, RankedRestaurantList):
            ranking = result.pydantic
        else:
            logger.warning("Pydantic 출력 파싱 실패. raw 출력에서 변환 시도.")
            ranking = RankedRestaurantList.model_validate_json(result.raw)

        votes = [
            PersonaVoteOutput(
                persona_name=self.personas[i]["name"],
                vote_text=output,
            )
            for i, output in enumerate(vote_outputs)
        ]

        return NegotiationResult(ranking=ranking, votes=votes)
