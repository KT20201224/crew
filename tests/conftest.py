import os
from unittest.mock import MagicMock, patch

import pytest

from crew.config.agent_card import SAMPLE_PERSONAS, PersonaCard
from crew.config.restaurant_card import SAMPLE_RESTAURANTS, RestaurantCard


@pytest.fixture(autouse=True)
def _env_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    """테스트용 환경변수 설정."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL_NAME", "gpt-4o")
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost:27017")
    monkeypatch.setenv("MONGO_DB_NAME", "test_restaurant_crew")


@pytest.fixture
def sample_personas() -> list[PersonaCard]:
    return list(SAMPLE_PERSONAS)


@pytest.fixture
def sample_restaurants() -> list[RestaurantCard]:
    return list(SAMPLE_RESTAURANTS)


@pytest.fixture
def mock_collection() -> MagicMock:
    """Mock MongoDB collection."""
    collection = MagicMock()
    collection.find.return_value = collection
    collection.limit.return_value = []
    return collection


@pytest.fixture
def mock_mongo_client() -> MagicMock:
    """Mock MongoDB client."""
    client = MagicMock()
    db = MagicMock()
    client.__getitem__ = MagicMock(return_value=db)
    db.__getitem__ = MagicMock(return_value=MagicMock())
    return client
