from unittest.mock import MagicMock, patch

import pytest

from crew.config.agent_card import SAMPLE_PERSONAS
from crew.config.restaurant_card import SAMPLE_RESTAURANTS
from crew.tools.persona_loader import load_personas_from_mongo, load_restaurants_from_mongo


class TestLoadPersonasFromMongo:
    @patch("crew.tools.mongo_client.get_persona_collection")
    def test_loads_from_mongo(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value = [
            {
                "id": "p1",
                "name": "테스트",
                "gender": "남성",
                "age": 30,
                "allergies": ["땅콩"],
                "like_categories": ["한식"],
                "like_ingredients": ["김치"],
                "extra_info": "테스트용",
            }
        ]

        result = load_personas_from_mongo()
        assert len(result) == 1
        assert result[0]["name"] == "테스트"
        assert result[0]["age"] == "30"

    @patch("crew.tools.mongo_client.get_persona_collection")
    def test_fallback_on_empty_collection(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value = []

        result = load_personas_from_mongo()
        assert len(result) == len(SAMPLE_PERSONAS)

    @patch("crew.tools.mongo_client.get_persona_collection")
    def test_fallback_on_connection_error(self, mock_get_col: MagicMock) -> None:
        mock_get_col.side_effect = Exception("connection refused")

        result = load_personas_from_mongo()
        assert len(result) == len(SAMPLE_PERSONAS)

    @patch("crew.tools.mongo_client.get_persona_collection")
    def test_filter_by_ids(self, mock_get_col: MagicMock) -> None:
        mock_get_col.side_effect = Exception("no mongo")

        result = load_personas_from_mongo(persona_ids=["p1", "p3"])
        assert len(result) == 2
        assert {p["id"] for p in result} == {"p1", "p3"}


class TestLoadRestaurantsFromMongo:
    @patch("crew.tools.mongo_client.get_restaurant_collection")
    def test_loads_from_mongo(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value.limit.return_value = [
            {
                "place_name": "테스트 식당",
                "category_detail": "한식",
                "menus": [],
                "rating": 4.5,
            }
        ]

        result = load_restaurants_from_mongo()
        assert len(result) == 1
        assert result[0]["place_name"] == "테스트 식당"

    @patch("crew.tools.mongo_client.get_restaurant_collection")
    def test_fallback_on_error(self, mock_get_col: MagicMock) -> None:
        mock_get_col.side_effect = Exception("no mongo")

        result = load_restaurants_from_mongo(limit=5)
        assert len(result) == 5
        assert result[0]["place_name"] == SAMPLE_RESTAURANTS[0]["place_name"]
