import logging
from typing import Any

from crew.config.agent_card import SAMPLE_PERSONAS, PersonaCard
from crew.config.restaurant_card import SAMPLE_RESTAURANTS, RestaurantCard

logger = logging.getLogger(__name__)


def load_personas_from_mongo(
    persona_ids: list[str] | None = None,
) -> list[PersonaCard]:
    """MongoDB personas 컬렉션에서 페르소나 로딩. 실패 시 SAMPLE_PERSONAS 폴백."""
    try:
        from crew.tools.mongo_client import get_persona_collection

        collection = get_persona_collection()
        query: dict[str, Any] = {}
        if persona_ids:
            query["id"] = {"$in": persona_ids}

        docs = list(collection.find(query))
        if docs:
            personas: list[PersonaCard] = [_doc_to_persona(doc) for doc in docs]
            logger.info("MongoDB에서 %d명의 페르소나 로드 완료", len(personas))
            return personas

        logger.warning("MongoDB에 페르소나 데이터 없음. 샘플 데이터 사용.")
    except Exception as e:
        logger.warning("MongoDB 연결 실패 (%s). 샘플 데이터 사용.", e)

    if persona_ids:
        return [p for p in SAMPLE_PERSONAS if p["id"] in persona_ids]
    return list(SAMPLE_PERSONAS)


def load_restaurants_from_mongo(limit: int = 30) -> list[RestaurantCard]:
    """MongoDB restaurants 컬렉션에서 식당 목록 프리로딩. 실패 시 SAMPLE_RESTAURANTS 폴백."""
    try:
        from crew.tools.mongo_client import get_restaurant_collection

        collection = get_restaurant_collection()
        docs = list(collection.find().limit(limit))
        if docs:
            restaurants: list[RestaurantCard] = [
                _doc_to_restaurant(doc) for doc in docs
            ]
            logger.info("MongoDB에서 %d곳의 식당 로드 완료", len(restaurants))
            return restaurants

        logger.warning("MongoDB에 식당 데이터 없음. 샘플 데이터 사용.")
    except Exception as e:
        logger.warning("MongoDB 연결 실패 (%s). 샘플 데이터 사용.", e)

    return list(SAMPLE_RESTAURANTS[:limit])


def _doc_to_persona(doc: dict[str, Any]) -> PersonaCard:
    """MongoDB 문서를 PersonaCard로 변환."""
    return PersonaCard(
        id=doc.get("id", ""),
        name=doc.get("name", ""),
        gender=doc.get("gender", ""),
        age=str(doc.get("age", "")),
        allergies=doc.get("allergies", []),
        like_categories=doc.get("like_categories", []),
        like_ingredients=doc.get("like_ingredients", []),
        extra_info=doc.get("extra_info", ""),
    )


def _doc_to_restaurant(doc: dict[str, Any]) -> RestaurantCard:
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
