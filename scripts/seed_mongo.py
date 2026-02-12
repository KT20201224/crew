"""MongoDB에 샘플 데이터 시딩 및 인덱스 생성."""

import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient

# 프로젝트 루트를 path에 추가
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from crew.config.agent_card import SAMPLE_PERSONAS
from crew.config.restaurant_card import SAMPLE_RESTAURANTS


def seed() -> None:
    load_dotenv()
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    db_name = os.environ.get("MONGO_DB_NAME", "restaurant_crew")

    client: MongoClient = MongoClient(uri)  # type: ignore[type-arg]
    db = client[db_name]

    # restaurants 컬렉션
    restaurants_col = db["restaurants"]
    restaurants_col.drop()
    if SAMPLE_RESTAURANTS:
        restaurants_col.insert_many([dict(r) for r in SAMPLE_RESTAURANTS])
        print(f"restaurants: {len(SAMPLE_RESTAURANTS)}건 삽입 완료")

    # 인덱스 생성
    restaurants_col.create_index("place_name")
    restaurants_col.create_index("category_detail")
    restaurants_col.create_index("amenities")
    restaurants_col.create_index("review_count")
    restaurants_col.create_index([("menus.title", 1)])
    print("restaurants 인덱스 생성 완료")

    # personas 컬렉션
    personas_col = db["personas"]
    personas_col.drop()
    if SAMPLE_PERSONAS:
        personas_col.insert_many([dict(p) for p in SAMPLE_PERSONAS])
        print(f"personas: {len(SAMPLE_PERSONAS)}건 삽입 완료")

    personas_col.create_index("id", unique=True)
    print("personas 인덱스 생성 완료")

    client.close()
    print(f"\n시딩 완료: {db_name} 데이터베이스")


if __name__ == "__main__":
    seed()
