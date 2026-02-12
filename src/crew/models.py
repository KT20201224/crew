from pydantic import BaseModel, Field


class MenuItemSummary(BaseModel):
    title: str = Field(description="메뉴 이름")
    price: str = Field(default="", description="가격 (예: '12,000원')")


class RankedRestaurant(BaseModel):
    rank: int = Field(description="순위 (1~5)")
    place_name: str = Field(description="식당 이름")
    category_detail: str = Field(default="", description="세부 카테고리")
    address: str = Field(default="", description="도로명 주소")
    representative_menus: list[MenuItemSummary] = Field(
        default_factory=list, description="대표 메뉴 목록"
    )
    total_score: float = Field(description="참가자 점수 합산")
    pros: list[str] = Field(default_factory=list, description="장점 목록")
    cons: list[str] = Field(default_factory=list, description="단점 목록")
    allergy_warnings: list[str] = Field(
        default_factory=list, description="알레르기 주의 사항"
    )


class RankedRestaurantList(BaseModel):
    restaurants: list[RankedRestaurant] = Field(
        description="Top 5 식당 랭킹", min_length=1, max_length=5
    )
    participant_summary: str = Field(
        description="참가자별 선호도 요약"
    )
    consensus_notes: str = Field(
        description="합의 과정 요약 및 주요 논의 사항"
    )


class PersonaVoteOutput(BaseModel):
    persona_name: str = Field(description="페르소나 이름")
    vote_text: str = Field(description="투표 원문 (👍/👎 + 이유)")


class NegotiationResult(BaseModel):
    ranking: RankedRestaurantList = Field(description="Phase 5 최종 랭킹")
    votes: list[PersonaVoteOutput] = Field(
        default_factory=list, description="Phase 6 페르소나별 투표 결과"
    )
