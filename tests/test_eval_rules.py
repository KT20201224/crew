"""Rule-based 채점 테스트."""

from __future__ import annotations

import json

import pytest

from crew.eval.schemas import PhaseIO
from crew.eval.scoring.rules import (
    _allergy_table_present,
    _candidate_count,
    _format_compliance,
    _korean_ratio,
    _min_length,
    _no_hallucination_names,
    _pydantic_parse,
    _rank_order_valid,
    _restaurant_count,
    _score_consistency,
    _score_range_valid,
    _top5_present,
    _vote_count_match,
    _vote_emoji_present,
    score_phase,
)


class TestKoreanRatio:
    def test_pure_korean(self) -> None:
        assert _korean_ratio("안녕하세요") == 1.0

    def test_pure_english(self) -> None:
        assert _korean_ratio("hello world") == 0.0

    def test_mixed(self) -> None:
        ratio = _korean_ratio("안녕하세요 hello")
        assert 0.3 < ratio < 0.7

    def test_empty(self) -> None:
        assert _korean_ratio("") == 0.0

    def test_numbers_only(self) -> None:
        assert _korean_ratio("123 456") == 0.0


class TestFormatCompliance:
    def test_phase1_with_numbered_list(self) -> None:
        output = "1. [김철수네 고기집] - 맛있어서\n2. [스시 마츠] - 분위기 좋음"
        assert _format_compliance(output, "phase_1_discussion") == 1.0

    def test_phase1_without_list(self) -> None:
        output = "저는 고기를 좋아합니다."
        assert _format_compliance(output, "phase_1_discussion") == 0.0

    def test_phase3_with_scores(self) -> None:
        output = "1. [식당A]: 5점 - 좋아요\n2. [식당B]: 3점 - 괜찮아요"
        assert _format_compliance(output, "phase_3_scoring") == 1.0

    def test_phase6_with_emoji(self) -> None:
        output = "1. [식당A]: 👍 - 좋아요\n2. [식당B]: 👎 - 별로"
        assert _format_compliance(output, "phase_6_vote") == 1.0

    def test_phase6_without_emoji(self) -> None:
        output = "식당A는 좋고 식당B는 별로입니다."
        assert _format_compliance(output, "phase_6_vote") == 0.0


class TestMinLength:
    def test_meets_threshold(self) -> None:
        output = "가" * 200
        assert _min_length(output, "phase_1_discussion") == 1.0

    def test_below_threshold(self) -> None:
        assert _min_length("짧음", "phase_2_selection") == 0.0


class TestNoHallucinationNames:
    def test_all_valid(self) -> None:
        names = ["김철수네 고기집", "스시 마츠"]
        output = "[김철수네 고기집] 추천합니다. [스시 마츠]도 좋습니다."
        assert _no_hallucination_names(output, names) == 1.0

    def test_with_hallucination(self) -> None:
        names = ["김철수네 고기집"]
        output = "[김철수네 고기집] 좋아요. [존재하지않는식당] 가보고싶어요."
        score = _no_hallucination_names(output, names)
        assert score < 1.0

    def test_no_bracket_names(self) -> None:
        output = "그냥 텍스트만 있는 출력"
        assert _no_hallucination_names(output, ["식당A"]) == 1.0

    def test_empty_restaurant_list(self) -> None:
        assert _no_hallucination_names("아무 출력", []) == 1.0


class TestPhaseSpecificRules:
    def test_restaurant_count_valid(self) -> None:
        output = "1. 식당A\n2. 식당B\n3. 식당C"
        assert _restaurant_count(output) == 1.0

    def test_restaurant_count_too_many(self) -> None:
        output = "\n".join(f"{i}. 식당{i}" for i in range(1, 10))
        assert _restaurant_count(output) == 0.0

    def test_candidate_count_ten(self) -> None:
        output = "\n".join(f"{i}. 식당{i}" for i in range(1, 11))
        assert _candidate_count(output) == 1.0

    def test_candidate_count_partial(self) -> None:
        output = "\n".join(f"{i}. 식당{i}" for i in range(1, 6))
        score = _candidate_count(output)
        assert 0.0 < score < 1.0

    def test_allergy_table_with_format(self) -> None:
        output = "| 식당명 | 김철수 |\n|--------|--------|\n| 식당A  | O      |"
        assert _allergy_table_present(output) == 1.0

    def test_allergy_table_partial(self) -> None:
        output = "식당A: 안전(O), 식당B: 위험(X)"
        score = _allergy_table_present(output)
        assert score == 0.5

    def test_score_range_valid(self) -> None:
        output = "1. [식당A]: 5점\n2. [식당B]: 3점\n3. [식당C]: 1점"
        assert _score_range_valid(output) == 1.0

    def test_score_range_invalid(self) -> None:
        output = "1. [식당A]: 8점\n2. [식당B]: 3점"
        assert _score_range_valid(output) == 0.5

    def test_top5_present(self) -> None:
        output = "## 최종 개인 Top 5\n1. 식당A\n2. 식당B\n3. 식당C\n4. 식당D\n5. 식당E"
        assert _top5_present(output) == 1.0

    def test_top5_missing(self) -> None:
        output = "식당이 좋습니다."
        assert _top5_present(output) == 0.0

    def test_vote_emoji_present(self) -> None:
        assert _vote_emoji_present("👍 좋아요") == 1.0
        assert _vote_emoji_present("👎 별로") == 1.0
        assert _vote_emoji_present("좋아요") == 0.0

    def test_vote_count_match(self) -> None:
        output = "👍👍👍👎👎"
        assert _vote_count_match(output, 5) == 1.0

    def test_vote_count_mismatch(self) -> None:
        output = "👍👍👎"
        score = _vote_count_match(output, 5)
        assert 0.0 < score < 1.0


class TestPydanticParse:
    def test_valid_json(self) -> None:
        data = {
            "restaurants": [
                {
                    "rank": 1,
                    "place_name": "테스트",
                    "total_score": 10.0,
                },
            ],
            "participant_summary": "요약",
            "consensus_notes": "합의",
        }
        assert _pydantic_parse(json.dumps(data)) == 1.0

    def test_invalid_json(self) -> None:
        assert _pydantic_parse("이건 JSON이 아닙니다") == 0.0

    def test_embedded_json(self) -> None:
        data = {
            "restaurants": [
                {
                    "rank": 1,
                    "place_name": "테스트",
                    "total_score": 10.0,
                },
            ],
            "participant_summary": "요약",
            "consensus_notes": "합의",
        }
        output = f"결과입니다:\n{json.dumps(data)}\n위가 결과입니다."
        assert _pydantic_parse(output) == 0.5


class TestRankOrderValid:
    def test_valid_order(self) -> None:
        data = {
            "restaurants": [
                {"rank": i, "place_name": f"식당{i}", "total_score": 10.0 - i}
                for i in range(1, 4)
            ],
            "participant_summary": "요약",
            "consensus_notes": "합의",
        }
        assert _rank_order_valid(json.dumps(data)) == 1.0

    def test_invalid_order(self) -> None:
        data = {
            "restaurants": [
                {"rank": 3, "place_name": "식당3", "total_score": 8.0},
                {"rank": 1, "place_name": "식당1", "total_score": 10.0},
            ],
            "participant_summary": "요약",
            "consensus_notes": "합의",
        }
        assert _rank_order_valid(json.dumps(data)) == 0.0


class TestScorePhase:
    def test_phase1_scoring(self) -> None:
        candidate = PhaseIO(
            phase="phase_1_discussion",
            agent_name="김철수",
            input_description="입력",
            output_raw=(
                "1. [김철수네 고기집] - 삼겹살이 맛있어서 추천합니다\n"
                "2. [갈비천국] - 갈비가 훌륭합니다\n"
                "3. [마라탕 천국] - 매운 음식을 좋아해서 추천합니다\n"
                + "가" * 50
            ),
        )
        golden = PhaseIO(
            phase="phase_1_discussion",
            agent_name="김철수",
            input_description="입력",
            output_raw="golden output",
        )
        names = ["김철수네 고기집", "갈비천국", "마라탕 천국"]
        scores = score_phase(
            "phase_1_discussion", candidate, golden, restaurant_names=names,
        )
        assert "korean_ratio" in scores
        assert "format_compliance" in scores
        assert "min_length" in scores
        assert "restaurant_count" in scores
        assert scores["restaurant_count"] == 1.0

    def test_phase6_scoring(self) -> None:
        candidate = PhaseIO(
            phase="phase_6_vote",
            agent_name="김철수",
            input_description="입력",
            output_raw="1. [식당A]: 👍 - 좋아요\n2. [식당B]: 👎 - 별로\n3. [식당C]: 👍 - 괜찮아요\n4. [식당D]: 👍 - 맛있겠다\n5. [식당E]: 👎 - 안맞아요",
        )
        golden = PhaseIO(
            phase="phase_6_vote",
            agent_name="김철수",
            input_description="입력",
            output_raw="golden",
        )
        scores = score_phase("phase_6_vote", candidate, golden)
        assert scores["vote_emoji_present"] == 1.0
        assert scores["vote_count_match"] == 1.0
