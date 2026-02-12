from unittest.mock import patch

import pytest

from crew.config.agent_card import SAMPLE_PERSONAS
from crew.config.restaurant_card import SAMPLE_RESTAURANTS
from crew.crew import RestaurantNegotiationCrew


class TestRestaurantNegotiationCrew:
    @pytest.fixture
    def negotiation(self) -> RestaurantNegotiationCrew:
        return RestaurantNegotiationCrew(
            personas=list(SAMPLE_PERSONAS),
            restaurants=list(SAMPLE_RESTAURANTS),
            topic="테스트 회식",
            verbose=False,
        )

    def test_init(self, negotiation: RestaurantNegotiationCrew) -> None:
        assert len(negotiation.personas) == 4
        assert len(negotiation.restaurants) == len(SAMPLE_RESTAURANTS)
        assert negotiation.topic == "테스트 회식"

    def test_build_allergies_summary(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        summary = negotiation._all_allergies_summary
        assert "김철수" in summary
        assert "땅콩, 새우" in summary
        assert "이영희" in summary
        assert "없음" in summary

    def test_interpolate(self, negotiation: RestaurantNegotiationCrew) -> None:
        template = "안녕하세요, {name}님! 나이는 {age}세입니다."
        result = negotiation._interpolate(
            template, {"name": "테스트", "age": "30"}
        )
        assert result == "안녕하세요, 테스트님! 나이는 30세입니다."

    def test_create_facilitator(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        agent = negotiation._create_facilitator()
        assert "진행 조정자" in agent.role
        assert agent.allow_delegation is False

    def test_create_allergy_checker(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        agent = negotiation._create_allergy_checker()
        assert "알레르기" in agent.role
        assert "김철수" in agent.backstory
        assert agent.allow_delegation is False

    def test_create_participant(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        persona = SAMPLE_PERSONAS[0]
        agent = negotiation._create_participant(persona)
        assert "김철수" in agent.role
        assert "32" in agent.role
        assert len(agent.tools) == 1
        assert agent.allow_delegation is False

    def test_build_crew_task_count(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        """총 태스크 수: 4N + 3 (N=4: 19개)."""
        crew = negotiation.build_crew()
        n = len(negotiation.personas)
        expected_tasks = 4 * n + 3  # discussion(N) + selection(1) + allergy(1) + scoring(N) + debate(N) + final(1) + vote(N)
        assert len(crew.tasks) == expected_tasks

    def test_build_crew_agent_count(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        """에이전트 수: 2(고정) + N(참가자)."""
        crew = negotiation.build_crew()
        n = len(negotiation.personas)
        assert len(crew.agents) == 2 + n

    def test_build_crew_context_chaining(
        self, negotiation: RestaurantNegotiationCrew
    ) -> None:
        """태스크 간 context 연결 검증."""
        crew = negotiation.build_crew()
        n = len(negotiation.personas)

        # discussion tasks (0..N-1): no context
        for i in range(n):
            ctx = crew.tasks[i].context
            assert ctx is None or ctx == [] or not isinstance(ctx, list)

        # selection task (N): context = all discussion tasks
        selection = crew.tasks[n]
        assert len(selection.context) == n

        # allergy check task (N+1): context = selection
        allergy = crew.tasks[n + 1]
        assert len(allergy.context) == 1

        # scoring tasks (N+2..2N+1): context = [selection, allergy]
        for i in range(n + 2, 2 * n + 2):
            assert len(crew.tasks[i].context) == 2

        # debate tasks (2N+2..3N+1): context = all scoring tasks
        for i in range(2 * n + 2, 3 * n + 2):
            assert len(crew.tasks[i].context) == n

        # final ranking task (3N+2): context = all debate tasks + allergy
        final = crew.tasks[3 * n + 2]
        assert len(final.context) == n + 1

        # vote tasks (3N+3..4N+2): context = [final_ranking_task]
        for i in range(3 * n + 3, 4 * n + 3):
            assert len(crew.tasks[i].context) == 1

    def test_two_persona_crew(self) -> None:
        """2명 참가자로 크루 빌드."""
        negotiation = RestaurantNegotiationCrew(
            personas=list(SAMPLE_PERSONAS[:2]),
            restaurants=list(SAMPLE_RESTAURANTS[:5]),
            topic="소규모 회식",
        )
        crew = negotiation.build_crew()
        assert len(crew.tasks) == 4 * 2 + 3  # 11
        assert len(crew.agents) == 2 + 2  # 4

    def test_inject_context_empty(
        self, negotiation: RestaurantNegotiationCrew,
    ) -> None:
        """컨텍스트가 비어있으면 원본 설명 그대로 반환."""
        desc = "원본 설명"
        assert negotiation._inject_context(desc, []) == desc

    def test_inject_context_single(
        self, negotiation: RestaurantNegotiationCrew,
    ) -> None:
        """단일 컨텍스트 출력 주입."""
        result = negotiation._inject_context("태스크 설명", ["이전 출력"])
        assert "태스크 설명" in result
        assert "[Result 1]" in result
        assert "이전 출력" in result

    def test_inject_context_multiple(
        self, negotiation: RestaurantNegotiationCrew,
    ) -> None:
        """다수 컨텍스트 출력 주입 — 번호 순서 유지."""
        result = negotiation._inject_context(
            "설명", ["출력A", "출력B", "출력C"],
        )
        assert "[Result 1]" in result
        assert "[Result 2]" in result
        assert "[Result 3]" in result
        pos_a = result.index("출력A")
        pos_c = result.index("출력C")
        assert pos_a < pos_c
