from typing import List, TypedDict


class PersonaCard(TypedDict):
    id: str
    name: str
    gender: str
    age: str
    allergies: List[str]
    like_categories: List[str]
    like_ingredients: List[str]
    extra_info: str


def persona_to_agent_vars(persona: PersonaCard) -> dict[str, str]:
    """PersonaCard를 YAML 템플릿 변수 dict로 변환."""
    return {
        "name": persona["name"],
        "age": persona["age"],
        "gender": persona["gender"],
        "like_categories": ", ".join(persona["like_categories"]),
        "like_ingredients": ", ".join(persona["like_ingredients"]),
        "allergies": ", ".join(persona["allergies"]) if persona["allergies"] else "없음",
        "extra_info": persona["extra_info"],
    }


SAMPLE_PERSONAS: List[PersonaCard] = [
    {
        "id": "p1",
        "name": "김철수",
        "gender": "남성",
        "age": "32",
        "allergies": ["땅콩", "새우"],
        "like_categories": ["한식", "고기"],
        "like_ingredients": ["삼겹살", "김치", "된장"],
        "extra_info": "매운 음식을 아주 좋아하고, 가성비 좋은 식당을 선호함. 분위기보다는 맛과 양을 중요시함.",
    },
    {
        "id": "p2",
        "name": "이영희",
        "gender": "여성",
        "age": "28",
        "allergies": [],
        "like_categories": ["일식", "양식", "디저트"],
        "like_ingredients": ["연어", "아보카도", "파스타"],
        "extra_info": "깔끔하고 조용한 분위기의 식당을 선호함. 인스타그램에 올리기 좋은 예쁜 플레이팅을 중요하게 생각함.",
    },
    {
        "id": "p3",
        "name": "박민준",
        "gender": "남성",
        "age": "45",
        "allergies": ["복숭아"],
        "like_categories": ["중식", "해산물"],
        "like_ingredients": ["전복", "해삼", "청경채"],
        "extra_info": "미식가 스타일로, 가격대가 있더라도 퀄리티 높은 음식을 선호함. 프라이빗한 룸이 있는 곳을 좋아함.",
    },
    {
        "id": "p4",
        "name": "최수진",
        "gender": "여성",
        "age": "24",
        "allergies": ["유제품"],
        "like_categories": ["분식", "퓨전"],
        "like_ingredients": ["떡", "치즈(비건)", "매운맛"],
        "extra_info": "트렌디하고 힙한 곳을 찾아다니는 것을 좋아함. 유제품 알레르기가 있어 비건 옵션이 있는 곳을 선호함.",
    },
]
