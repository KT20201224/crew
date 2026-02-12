import pytest
from pydantic import ValidationError

from crew.models import (
    MenuItemSummary,
    NegotiationResult,
    PersonaVoteOutput,
    RankedRestaurant,
    RankedRestaurantList,
)


class TestMenuItemSummary:
    def test_create_with_price(self) -> None:
        item = MenuItemSummary(title="삼겹살", price="15,000원")
        assert item.title == "삼겹살"
        assert item.price == "15,000원"

    def test_create_without_price(self) -> None:
        item = MenuItemSummary(title="삼겹살")
        assert item.price == ""


class TestRankedRestaurant:
    def test_create_full(self) -> None:
        r = RankedRestaurant(
            rank=1,
            place_name="테스트 식당",
            category_detail="한식",
            address="서울시 강남구",
            representative_menus=[
                MenuItemSummary(title="김치찌개", price="8,000원"),
            ],
            total_score=18.5,
            pros=["맛있음", "가성비"],
            cons=["주차 불편"],
            allergy_warnings=["땅콩 주의"],
        )
        assert r.rank == 1
        assert r.place_name == "테스트 식당"
        assert len(r.representative_menus) == 1

    def test_create_minimal(self) -> None:
        r = RankedRestaurant(
            rank=1,
            place_name="테스트",
            total_score=10.0,
        )
        assert r.category_detail == ""
        assert r.pros == []


class TestRankedRestaurantList:
    def test_create_valid(self) -> None:
        restaurants = [
            RankedRestaurant(rank=i, place_name=f"식당{i}", total_score=20 - i)
            for i in range(1, 6)
        ]
        result = RankedRestaurantList(
            restaurants=restaurants,
            participant_summary="4명 참가",
            consensus_notes="합의 완료",
        )
        assert len(result.restaurants) == 5

    def test_empty_restaurants_fails(self) -> None:
        with pytest.raises(ValidationError):
            RankedRestaurantList(
                restaurants=[],
                participant_summary="",
                consensus_notes="",
            )

    def test_max_five_restaurants(self) -> None:
        restaurants = [
            RankedRestaurant(rank=i, place_name=f"식당{i}", total_score=10)
            for i in range(1, 7)
        ]
        with pytest.raises(ValidationError):
            RankedRestaurantList(
                restaurants=restaurants,
                participant_summary="",
                consensus_notes="",
            )


class TestNegotiationResult:
    def _make_ranking(self) -> RankedRestaurantList:
        restaurants = [
            RankedRestaurant(rank=i, place_name=f"식당{i}", total_score=20 - i)
            for i in range(1, 4)
        ]
        return RankedRestaurantList(
            restaurants=restaurants,
            participant_summary="요약",
            consensus_notes="합의",
        )

    def test_create_with_votes(self) -> None:
        ranking = self._make_ranking()
        votes = [
            PersonaVoteOutput(persona_name="김철수", vote_text="👍 좋아요"),
            PersonaVoteOutput(persona_name="이영희", vote_text="👎 별로예요"),
        ]
        result = NegotiationResult(ranking=ranking, votes=votes)
        assert len(result.votes) == 2
        assert result.votes[0].persona_name == "김철수"
        assert result.ranking.restaurants[0].place_name == "식당1"

    def test_create_without_votes(self) -> None:
        ranking = self._make_ranking()
        result = NegotiationResult(ranking=ranking)
        assert result.votes == []
