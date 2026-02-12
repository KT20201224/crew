import argparse
import logging
import sys

from dotenv import load_dotenv

from crew.crew import RestaurantNegotiationCrew
from crew.observability import init_langfuse, shutdown_langfuse
from crew.tools.mongo_client import close_mongo_client
from crew.tools.persona_loader import load_personas_from_mongo, load_restaurants_from_mongo

logger = logging.getLogger(__name__)


def run() -> None:
    """기본 실행 (인자 없이)."""
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    init_langfuse()

    personas = load_personas_from_mongo()
    restaurants = load_restaurants_from_mongo()

    logger.info("참가자 %d명, 식당 %d곳 로드 완료", len(personas), len(restaurants))

    negotiation = RestaurantNegotiationCrew(
        personas=personas,
        restaurants=restaurants,
    )

    try:
        result = negotiation.run()
        _print_result(result)
    finally:
        shutdown_langfuse()
        close_mongo_client()


def main() -> None:
    """argparse CLI 엔트리포인트."""
    parser = argparse.ArgumentParser(
        description="페르소나 기반 식당 협상 시스템",
    )
    parser.add_argument(
        "--topic",
        default="팀 회식 식당 정하기",
        help="회의 주제 (기본: '팀 회식 식당 정하기')",
    )
    parser.add_argument(
        "--persona-ids",
        nargs="*",
        default=None,
        help="참가자 ID 목록 (예: p1 p2 p3). 미지정 시 전체 참가자",
    )
    parser.add_argument(
        "--restaurant-limit",
        type=int,
        default=30,
        help="로드할 최대 식당 수 (기본: 30)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="상세 로그 출력",
    )
    args = parser.parse_args()

    load_dotenv()
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format="%(levelname)s: %(message)s")
    init_langfuse()

    personas = load_personas_from_mongo(persona_ids=args.persona_ids)
    if not personas:
        logger.error("참가자가 없습니다. --persona-ids를 확인하세요.")
        sys.exit(1)

    if len(personas) > 8:
        logger.warning("참가자가 8명을 초과합니다 (%d명). 처음 8명만 사용합니다.", len(personas))
        personas = personas[:8]

    restaurants = load_restaurants_from_mongo(limit=args.restaurant_limit)
    if not restaurants:
        logger.error("식당 데이터가 없습니다.")
        sys.exit(1)

    logger.info("참가자 %d명, 식당 %d곳 로드 완료", len(personas), len(restaurants))
    logger.info("주제: %s", args.topic)

    negotiation = RestaurantNegotiationCrew(
        personas=personas,
        restaurants=restaurants,
        topic=args.topic,
        verbose=args.verbose,
    )

    try:
        result = negotiation.run()
        _print_result(result)
    finally:
        shutdown_langfuse()
        close_mongo_client()


def _print_result(result: "NegotiationResult") -> None:
    """결과를 콘솔에 출력."""
    ranking = result.ranking

    print("\n" + "=" * 60)
    print("🏆 Top 5 식당 랭킹")
    print("=" * 60)

    for r in ranking.restaurants:
        print(f"\n#{r.rank} {r.place_name} ({r.category_detail})")
        if r.address:
            print(f"   주소: {r.address}")
        if r.representative_menus:
            menus_str = ", ".join(
                f"{m.title}({m.price})" if m.price else m.title
                for m in r.representative_menus
            )
            print(f"   메뉴: {menus_str}")
        print(f"   총점: {r.total_score}점")
        if r.pros:
            print(f"   장점: {', '.join(r.pros)}")
        if r.cons:
            print(f"   단점: {', '.join(r.cons)}")
        if r.allergy_warnings:
            print(f"   ⚠ 알레르기: {', '.join(r.allergy_warnings)}")

    print(f"\n--- 참가자 요약 ---\n{ranking.participant_summary}")
    print(f"\n--- 합의 과정 ---\n{ranking.consensus_notes}")

    if result.votes:
        print("\n" + "=" * 60)
        print("🗳️ Phase 6: Virtual Vote")
        print("=" * 60)
        for v in result.votes:
            print(f"\n[{v.persona_name}]")
            print(v.vote_text)

    print("=" * 60)


if __name__ == "__main__":
    main()
