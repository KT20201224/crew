from unittest.mock import MagicMock, patch

import pytest

from crew.tools.restaurant_search import RestaurantSearchTool, _filter_by_max_price, _parse_price


class TestParsePrice:
    def test_normal_price(self) -> None:
        assert _parse_price("15,000원") == 15000

    def test_no_comma(self) -> None:
        assert _parse_price("8000원") == 8000

    def test_empty_string(self) -> None:
        assert _parse_price("") == 0

    def test_no_digits(self) -> None:
        assert _parse_price("가격 미정") == 0


class TestFilterByMaxPrice:
    def test_filters_expensive(self) -> None:
        docs = [
            {"menus": [{"price": "15,000원"}]},
            {"menus": [{"price": "50,000원"}]},
        ]
        result = _filter_by_max_price(docs, 20000)
        assert len(result) == 1
        assert result[0]["menus"][0]["price"] == "15,000원"

    def test_no_menus_passes(self) -> None:
        docs = [{"place_name": "테스트"}]
        result = _filter_by_max_price(docs, 10000)
        assert len(result) == 1

    def test_multiple_menus_uses_min(self) -> None:
        docs = [{"menus": [{"price": "50,000원"}, {"price": "8,000원"}]}]
        result = _filter_by_max_price(docs, 10000)
        assert len(result) == 1


class TestRestaurantSearchTool:
    @patch("crew.tools.restaurant_search.get_restaurant_collection")
    def test_category_filter(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value.limit.return_value = [
            {
                "place_name": "테스트 한식",
                "category_detail": "한식",
                "menus": [{"title": "김치찌개", "price": "8,000원", "description": ""}],
            }
        ]

        tool = RestaurantSearchTool()
        result = tool._run(category="한식")

        call_args = mock_col.find.call_args[0][0]
        assert call_args["category_detail"]["$regex"] == "한식"
        assert "테스트 한식" in result

    @patch("crew.tools.restaurant_search.get_restaurant_collection")
    def test_keyword_filter(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value.limit.return_value = []

        tool = RestaurantSearchTool()
        result = tool._run(keyword="삼겹살")

        call_args = mock_col.find.call_args[0][0]
        assert "$or" in call_args
        assert "검색 조건에 맞는 식당이 없습니다" in result

    @patch("crew.tools.restaurant_search.get_restaurant_collection")
    def test_amenities_filter(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value.limit.return_value = []

        tool = RestaurantSearchTool()
        tool._run(amenities=["주차", "룸"])

        call_args = mock_col.find.call_args[0][0]
        assert call_args["amenities"] == {"$all": ["주차", "룸"]}

    @patch("crew.tools.restaurant_search.get_restaurant_collection")
    def test_mongo_connection_failure(self, mock_get_col: MagicMock) -> None:
        mock_get_col.side_effect = Exception("connection refused")

        tool = RestaurantSearchTool()
        result = tool._run(category="한식")

        assert "MongoDB 연결 실패" in result

    @patch("crew.tools.restaurant_search.get_restaurant_collection")
    def test_max_price_filter(self, mock_get_col: MagicMock) -> None:
        mock_col = MagicMock()
        mock_get_col.return_value = mock_col
        mock_col.find.return_value.limit.return_value = [
            {
                "place_name": "비싼 식당",
                "category_detail": "양식",
                "menus": [{"title": "스테이크", "price": "80,000원", "description": ""}],
            },
            {
                "place_name": "저렴한 식당",
                "category_detail": "분식",
                "menus": [{"title": "떡볶이", "price": "5,000원", "description": ""}],
            },
        ]

        tool = RestaurantSearchTool()
        result = tool._run(max_price=10000)

        assert "저렴한 식당" in result
        assert "비싼 식당" not in result
