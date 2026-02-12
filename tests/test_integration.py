import os

import pytest

from crew.config.agent_card import SAMPLE_PERSONAS
from crew.config.restaurant_card import SAMPLE_RESTAURANTS
from crew.crew import RestaurantNegotiationCrew
from crew.models import RankedRestaurantList

pytestmark = pytest.mark.integration


@pytest.fixture
def _require_integration() -> None:
    if not os.environ.get("RUN_INTEGRATION_TESTS"):
        pytest.skip("RUN_INTEGRATION_TESTS 환경변수 미설정. 통합 테스트 건너뜀.")


@pytest.mark.usefixtures("_require_integration")
class TestIntegration:
    def test_full_negotiation_2_personas(self) -> None:
        """2명 참가자로 전체 협상 플로우 실행."""
        negotiation = RestaurantNegotiationCrew(
            personas=list(SAMPLE_PERSONAS[:2]),
            restaurants=list(SAMPLE_RESTAURANTS[:10]),
            topic="2명 테스트 회식",
            verbose=True,
        )
        result = negotiation.run()

        assert isinstance(result, RankedRestaurantList)
        assert 1 <= len(result.restaurants) <= 5
        assert result.participant_summary
        assert result.consensus_notes

        for r in result.restaurants:
            assert r.rank >= 1
            assert r.place_name
            assert r.total_score > 0
