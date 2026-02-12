import os
from typing import Any

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database

_client: MongoClient[dict[str, Any]] | None = None


def get_mongo_client() -> MongoClient[dict[str, Any]]:
    """MongoDB 클라이언트 싱글톤."""
    global _client
    if _client is None:
        uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
        _client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    return _client


def get_database() -> Database[dict[str, Any]]:
    """기본 데이터베이스 반환."""
    db_name = os.environ.get("MONGO_DB_NAME", "restaurant_crew")
    return get_mongo_client()[db_name]


def get_restaurant_collection() -> Collection[dict[str, Any]]:
    """restaurants 컬렉션 반환."""
    return get_database()["restaurants"]


def get_persona_collection() -> Collection[dict[str, Any]]:
    """personas 컬렉션 반환."""
    return get_database()["personas"]


def close_mongo_client() -> None:
    """MongoDB 연결 종료."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
