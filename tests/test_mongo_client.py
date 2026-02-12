from unittest.mock import patch

import pytest

from crew.tools import mongo_client


@pytest.fixture(autouse=True)
def _reset_client() -> None:
    """각 테스트 전후로 싱글톤 리셋."""
    mongo_client._client = None
    yield
    mongo_client._client = None


class TestGetMongoClient:
    @patch("crew.tools.mongo_client.MongoClient")
    def test_creates_singleton(self, mock_cls: object) -> None:
        client1 = mongo_client.get_mongo_client()
        client2 = mongo_client.get_mongo_client()
        assert client1 is client2
        mock_cls.assert_called_once()  # type: ignore[attr-defined]

    @patch("crew.tools.mongo_client.MongoClient")
    def test_uses_env_uri(
        self, mock_cls: object, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("MONGO_URI", "mongodb://custom:27017")
        mongo_client.get_mongo_client()
        mock_cls.assert_called_once_with(  # type: ignore[attr-defined]
            "mongodb://custom:27017", serverSelectionTimeoutMS=5000
        )


class TestGetDatabase:
    @patch("crew.tools.mongo_client.MongoClient")
    def test_uses_env_db_name(
        self, mock_cls: object, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("MONGO_DB_NAME", "my_db")
        mock_instance = mock_cls.return_value
        mongo_client.get_database()
        mock_instance.__getitem__.assert_called_with("my_db")


class TestCloseMongoClient:
    @patch("crew.tools.mongo_client.MongoClient")
    def test_close_resets_singleton(self, mock_cls: object) -> None:
        mongo_client.get_mongo_client()
        assert mongo_client._client is not None
        mongo_client.close_mongo_client()
        assert mongo_client._client is None

    def test_close_when_not_connected(self) -> None:
        mongo_client.close_mongo_client()  # should not raise
