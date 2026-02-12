from typing import Any, TypedDict


class MenuItem(TypedDict):
    title: str
    price: str
    description: str


class RestaurantCard(TypedDict, total=False):
    _id: str
    place_name: str
    category_detail: str
    menus: list[MenuItem]
    amenities: list[str]
    business_hour: str
    road_address_name: str
    review_count: int
    location: dict[str, Any]
    rating: float


def format_restaurant_for_prompt(r: RestaurantCard, max_menus: int = 5) -> str:
    """식당 문서를 에이전트 프롬프트용 읽기 쉬운 문자열로 변환."""
    lines: list[str] = []
    name = r.get("place_name", "이름 없음")
    category = r.get("category_detail", "미분류")
    lines.append(f"[{name}] ({category})")

    address = r.get("road_address_name", "")
    if address:
        lines.append(f"  주소: {address}")

    menus = r.get("menus", [])
    if menus:
        menu_strs: list[str] = []
        for m in menus[:max_menus]:
            title = m.get("title", "")
            price = m.get("price", "")
            if price:
                menu_strs.append(f"{title}({price})")
            else:
                menu_strs.append(title)
        lines.append(f"  메뉴: {', '.join(menu_strs)}")
        if len(menus) > max_menus:
            lines.append(f"  (외 {len(menus) - max_menus}개 메뉴)")

    amenities = r.get("amenities", [])
    if amenities:
        lines.append(f"  편의시설: {', '.join(amenities)}")

    hours = r.get("business_hour", "")
    if hours:
        lines.append(f"  영업시간: {hours}")

    review_count = r.get("review_count")
    if review_count is not None:
        lines.append(f"  리뷰 수: {review_count}건")

    rating = r.get("rating")
    if rating is not None:
        lines.append(f"  평점: {rating}/5.0")

    return "\n".join(lines)


def format_restaurant_list(
    restaurants: list[RestaurantCard], max_restaurants: int = 30
) -> str:
    """여러 식당을 번호 매겨 포맷팅."""
    parts: list[str] = []
    for i, r in enumerate(restaurants[:max_restaurants], 1):
        parts.append(f"{i}. {format_restaurant_for_prompt(r)}")
    if len(restaurants) > max_restaurants:
        parts.append(f"\n(총 {len(restaurants)}곳 중 {max_restaurants}곳만 표시)")
    return "\n\n".join(parts)


SAMPLE_RESTAURANTS: list[RestaurantCard] = [
    {
        "place_name": "김철수네 고기집",
        "category_detail": "한식/고기",
        "menus": [
            {"title": "삼겹살", "price": "15,000원", "description": "국내산 삼겹살"},
            {"title": "김치찌개", "price": "8,000원", "description": "돼지고기 김치찌개"},
            {"title": "된장찌개", "price": "8,000원", "description": "두부 된장찌개"},
        ],
        "amenities": ["주차", "단체석"],
        "business_hour": "11:00~22:00",
        "road_address_name": "서울시 강남구 역삼로 123",
        "review_count": 320,
        "rating": 4.5,
    },
    {
        "place_name": "스시 마츠",
        "category_detail": "일식/스시",
        "menus": [
            {"title": "오마카세", "price": "80,000원", "description": "셰프 추천 코스"},
            {"title": "참치회", "price": "45,000원", "description": "참다랑어 회"},
            {"title": "우니", "price": "35,000원", "description": "성게알"},
        ],
        "amenities": ["예약 필수", "주차"],
        "business_hour": "17:00~23:00",
        "road_address_name": "서울시 강남구 청담로 45",
        "review_count": 580,
        "rating": 4.8,
    },
    {
        "place_name": "파스타 하우스",
        "category_detail": "양식/파스타",
        "menus": [
            {"title": "까르보나라", "price": "16,000원", "description": "크림 까르보나라"},
            {"title": "알리오올리오", "price": "14,000원", "description": "올리브유 파스타"},
            {"title": "토마토파스타", "price": "15,000원", "description": "신선한 토마토 소스"},
        ],
        "amenities": ["와이파이", "단체석"],
        "business_hour": "11:30~21:30",
        "road_address_name": "서울시 마포구 홍대로 67",
        "review_count": 245,
        "rating": 4.4,
    },
    {
        "place_name": "마라탕 천국",
        "category_detail": "중식/마라",
        "menus": [
            {"title": "마라탕", "price": "12,000원", "description": "셀프 마라탕"},
            {"title": "마라샹궈", "price": "18,000원", "description": "볶음 마라"},
            {"title": "훠궈", "price": "25,000원", "description": "2인 훠궈 세트"},
        ],
        "amenities": ["와이파이"],
        "business_hour": "11:00~23:00",
        "road_address_name": "서울시 마포구 연남로 34",
        "review_count": 412,
        "rating": 4.3,
    },
    {
        "place_name": "해물탕 전문점",
        "category_detail": "한식/해물",
        "menus": [
            {"title": "해물탕", "price": "35,000원", "description": "해산물 모듬탕"},
            {"title": "대게", "price": "50,000원", "description": "대게 코스"},
            {"title": "킹크랩", "price": "80,000원", "description": "킹크랩 코스"},
        ],
        "amenities": ["주차", "룸", "예약"],
        "business_hour": "11:00~22:00",
        "road_address_name": "서울시 강남구 논현로 89",
        "review_count": 198,
        "rating": 4.5,
    },
    {
        "place_name": "스테이크 하우스",
        "category_detail": "양식/스테이크",
        "menus": [
            {"title": "립아이 스테이크", "price": "55,000원", "description": "300g 립아이"},
            {"title": "안심 스테이크", "price": "60,000원", "description": "250g 안심"},
            {"title": "랍스터", "price": "70,000원", "description": "버터 랍스터"},
        ],
        "amenities": ["주차", "예약", "룸"],
        "business_hour": "17:00~23:00",
        "road_address_name": "서울시 강남구 압구정로 120",
        "review_count": 456,
        "rating": 4.9,
    },
    {
        "place_name": "비건 가든",
        "category_detail": "퓨전/비건",
        "menus": [
            {"title": "비건 버거", "price": "14,000원", "description": "콩고기 패티"},
            {"title": "샐러드 볼", "price": "12,000원", "description": "계절 채소"},
            {"title": "두부 스테이크", "price": "16,000원", "description": "유기농 두부"},
        ],
        "amenities": ["와이파이", "반려동물"],
        "business_hour": "10:00~21:00",
        "road_address_name": "서울시 마포구 연남로 56",
        "review_count": 187,
        "rating": 4.5,
    },
    {
        "place_name": "갈비천국",
        "category_detail": "한식/갈비",
        "menus": [
            {"title": "LA갈비", "price": "28,000원", "description": "양념 LA갈비"},
            {"title": "소갈비", "price": "35,000원", "description": "생갈비"},
            {"title": "갈비탕", "price": "12,000원", "description": "소갈비탕"},
        ],
        "amenities": ["주차", "단체석"],
        "business_hour": "11:00~22:00",
        "road_address_name": "서울시 종로구 종로 45",
        "review_count": 534,
        "rating": 4.6,
    },
    {
        "place_name": "라멘 거리",
        "category_detail": "일식/라멘",
        "menus": [
            {"title": "돈코츠 라멘", "price": "11,000원", "description": "진한 돼지뼈 육수"},
            {"title": "미소 라멘", "price": "10,000원", "description": "된장 기반"},
            {"title": "차슈", "price": "5,000원", "description": "추가 차슈"},
        ],
        "amenities": ["와이파이"],
        "business_hour": "11:00~21:00",
        "road_address_name": "서울시 마포구 와우산로 12",
        "review_count": 312,
        "rating": 4.4,
    },
    {
        "place_name": "짬뽕 대왕",
        "category_detail": "중식/짬뽕",
        "menus": [
            {"title": "짬뽕", "price": "9,000원", "description": "해물 짬뽕"},
            {"title": "짜장면", "price": "7,000원", "description": "간짜장"},
            {"title": "탕수육", "price": "18,000원", "description": "찹쌀 탕수육"},
        ],
        "amenities": ["주차", "배달"],
        "business_hour": "11:00~21:00",
        "road_address_name": "서울시 중구 을지로 78",
        "review_count": 267,
        "rating": 4.2,
    },
    {
        "place_name": "타코 플레이스",
        "category_detail": "멕시칸",
        "menus": [
            {"title": "타코", "price": "8,000원", "description": "소고기 타코"},
            {"title": "부리또", "price": "12,000원", "description": "치킨 부리또"},
            {"title": "나초", "price": "10,000원", "description": "치즈 나초"},
        ],
        "amenities": ["와이파이", "반려동물"],
        "business_hour": "11:30~22:00",
        "road_address_name": "서울시 용산구 이태원로 34",
        "review_count": 189,
        "rating": 4.4,
    },
    {
        "place_name": "카레 하우스",
        "category_detail": "인도/태국",
        "menus": [
            {"title": "인도 카레", "price": "13,000원", "description": "버터 치킨 카레"},
            {"title": "난", "price": "3,000원", "description": "갈릭 난"},
            {"title": "탄두리 치킨", "price": "18,000원", "description": "탄두리 오븐 구이"},
        ],
        "amenities": ["와이파이"],
        "business_hour": "11:00~22:00",
        "road_address_name": "서울시 용산구 이태원로 56",
        "review_count": 234,
        "rating": 4.3,
    },
    {
        "place_name": "냉면 명가",
        "category_detail": "한식/냉면",
        "menus": [
            {"title": "평양냉면", "price": "12,000원", "description": "전통 평양냉면"},
            {"title": "물냉면", "price": "11,000원", "description": "육수 냉면"},
            {"title": "비빔냉면", "price": "11,000원", "description": "매콤 비빔"},
        ],
        "amenities": ["주차"],
        "business_hour": "11:00~20:30",
        "road_address_name": "서울시 중구 을지로 90",
        "review_count": 678,
        "rating": 4.6,
    },
    {
        "place_name": "피자 팩토리",
        "category_detail": "양식/피자",
        "menus": [
            {"title": "마르게리타", "price": "18,000원", "description": "토마토 모짜렐라"},
            {"title": "페퍼로니", "price": "20,000원", "description": "페퍼로니 피자"},
            {"title": "고르곤졸라", "price": "22,000원", "description": "꿀 고르곤졸라"},
        ],
        "amenities": ["와이파이", "배달"],
        "business_hour": "11:00~22:00",
        "road_address_name": "서울시 마포구 홍대로 89",
        "review_count": 345,
        "rating": 4.4,
    },
    {
        "place_name": "브런치 카페",
        "category_detail": "카페/브런치",
        "menus": [
            {"title": "에그베네딕트", "price": "16,000원", "description": "수란 에그"},
            {"title": "팬케이크", "price": "14,000원", "description": "리코타 팬케이크"},
            {"title": "아보카도 토스트", "price": "15,000원", "description": "아보카도 토스트"},
        ],
        "amenities": ["와이파이", "반려동물"],
        "business_hour": "09:00~18:00",
        "road_address_name": "서울시 성동구 성수이로 45",
        "review_count": 423,
        "rating": 4.7,
    },
    {
        "place_name": "치킨 & 비어",
        "category_detail": "퓨전/치킨",
        "menus": [
            {"title": "프라이드 치킨", "price": "18,000원", "description": "바삭한 프라이드"},
            {"title": "양념치킨", "price": "19,000원", "description": "매콤 양념"},
            {"title": "수제 맥주", "price": "8,000원", "description": "IPA 수제맥주"},
        ],
        "amenities": ["와이파이", "단체석"],
        "business_hour": "16:00~02:00",
        "road_address_name": "서울시 마포구 홍대로 45",
        "review_count": 567,
        "rating": 4.2,
    },
    {
        "place_name": "디저트 카페",
        "category_detail": "디저트/카페",
        "menus": [
            {"title": "티라미수", "price": "8,000원", "description": "수제 티라미수"},
            {"title": "마카롱", "price": "3,000원", "description": "프렌치 마카롱"},
            {"title": "케이크", "price": "7,000원", "description": "딸기 쇼트케이크"},
        ],
        "amenities": ["와이파이", "반려동물"],
        "business_hour": "10:00~22:00",
        "road_address_name": "서울시 성동구 성수이로 67",
        "review_count": 389,
        "rating": 4.8,
    },
    {
        "place_name": "이영희네 일식집",
        "category_detail": "일식/정식",
        "menus": [
            {"title": "연어초밥", "price": "15,000원", "description": "노르웨이산 연어"},
            {"title": "아보카도롤", "price": "12,000원", "description": "아보카도 롤"},
            {"title": "우동", "price": "9,000원", "description": "따뜻한 우동"},
        ],
        "amenities": ["와이파이"],
        "business_hour": "11:30~21:00",
        "road_address_name": "서울시 강남구 역삼로 67",
        "review_count": 213,
        "rating": 4.3,
    },
    {
        "place_name": "박민준네 중식집",
        "category_detail": "중식/해산물",
        "menus": [
            {"title": "전복요리", "price": "45,000원", "description": "전복 코스"},
            {"title": "해삼요리", "price": "40,000원", "description": "해삼 요리"},
            {"title": "청경채요리", "price": "15,000원", "description": "청경채 볶음"},
        ],
        "amenities": ["주차", "룸", "예약"],
        "business_hour": "11:00~22:00",
        "road_address_name": "서울시 강남구 선릉로 78",
        "review_count": 156,
        "rating": 4.7,
    },
    {
        "place_name": "최수진네 분식집",
        "category_detail": "분식",
        "menus": [
            {"title": "떡볶이", "price": "5,000원", "description": "매운 떡볶이"},
            {"title": "김밥", "price": "3,500원", "description": "참치 김밥"},
            {"title": "라면", "price": "4,000원", "description": "신라면"},
        ],
        "amenities": ["배달"],
        "business_hour": "10:00~21:00",
        "road_address_name": "서울시 관악구 관악로 34",
        "review_count": 456,
        "rating": 4.2,
    },
]
