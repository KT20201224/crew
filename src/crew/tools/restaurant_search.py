from typing import Any

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from crew.config.restaurant_card import RestaurantCard, format_restaurant_list
from crew.tools.mongo_client import get_restaurant_collection


class RestaurantSearchInput(BaseModel):
    category: str = Field(default="", description="카테고리 필터 (예: '한식', '일식')")
    keyword: str = Field(default="", description="식당명 또는 메뉴 키워드 검색")
    amenities: list[str] = Field(
        default_factory=list, description="필요한 편의시설 (예: ['주차', '룸'])"
    )
    max_price: int = Field(default=0, description="최대 가격 필터 (0이면 필터 없음)")
    min_review_count: int = Field(default=0, description="최소 리뷰 수 필터")


class RestaurantSearchTool(BaseTool):
    name: str = "restaurant_search"
    description: str = (
        "MongoDB에서 식당을 검색합니다. "
        "카테고리, 키워드(식당명/메뉴), 편의시설, 가격, 리뷰 수로 필터링할 수 있습니다."
    )
    args_schema: type[BaseModel] = RestaurantSearchInput

    def _run(
        self,
        category: str = "",
        keyword: str = "",
        amenities: list[str] | None = None,
        max_price: int = 0,
        min_review_count: int = 0,
    ) -> str:
        if amenities is None:
            amenities = []

        query: dict[str, Any] = {}

        if category:
            query["category_detail"] = {"$regex": category, "$options": "i"}

        if keyword:
            query["$or"] = [
                {"place_name": {"$regex": keyword, "$options": "i"}},
                {"menus.title": {"$regex": keyword, "$options": "i"}},
                {"menus.description": {"$regex": keyword, "$options": "i"}},
            ]

        if amenities:
            query["amenities"] = {"$all": amenities}

        if min_review_count > 0:
            query["review_count"] = {"$gte": min_review_count}

        try:
            collection = get_restaurant_collection()
            results: list[dict[str, Any]] = list(
                collection.find(query).limit(30)
            )
        except Exception:
            return "MongoDB 연결 실패. 검색 결과를 가져올 수 없습니다."

        if max_price > 0:
            results = _filter_by_max_price(results, max_price)

        if not results:
            return "검색 조건에 맞는 식당이 없습니다."

        restaurants: list[RestaurantCard] = [
            _doc_to_restaurant_card(doc) for doc in results
        ]
        return format_restaurant_list(restaurants)


def _parse_price(price_str: str) -> int:
    """가격 문자열에서 숫자를 추출. 예: '15,000원' -> 15000."""
    digits = "".join(c for c in price_str if c.isdigit())
    return int(digits) if digits else 0


def _filter_by_max_price(
    docs: list[dict[str, Any]], max_price: int
) -> list[dict[str, Any]]:
    """메뉴 중 최저가가 max_price 이하인 식당만 필터링."""
    filtered: list[dict[str, Any]] = []
    for doc in docs:
        menus = doc.get("menus", [])
        if not menus:
            filtered.append(doc)
            continue
        min_menu_price = min(
            (_parse_price(m.get("price", "0")) for m in menus),
            default=0,
        )
        if min_menu_price <= max_price:
            filtered.append(doc)
    return filtered


def _doc_to_restaurant_card(doc: dict[str, Any]) -> RestaurantCard:
    """MongoDB 문서를 RestaurantCard로 변환."""
    return RestaurantCard(
        place_name=doc.get("place_name", ""),
        category_detail=doc.get("category_detail", ""),
        menus=doc.get("menus", []),
        amenities=doc.get("amenities", []),
        business_hour=doc.get("business_hour", ""),
        road_address_name=doc.get("road_address_name", ""),
        review_count=doc.get("review_count", 0),
        rating=doc.get("rating", 0.0),
    )
