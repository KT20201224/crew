"""Rule-based 평가: 코드로 자동 측정 가능한 지표."""

from __future__ import annotations

import re
import unicodedata

from crew.eval.schemas import PhaseIO
from crew.models import RankedRestaurantList


def _korean_ratio(text: str) -> float:
    """텍스트 내 한글 문자 비율 (공백·구두점 제외)."""
    if not text:
        return 0.0
    chars = [c for c in text if unicodedata.category(c).startswith("L")]
    if not chars:
        return 0.0
    korean = sum(
        1 for c in chars if "\uac00" <= c <= "\ud7a3" or "\u3131" <= c <= "\u318e"
    )
    return korean / len(chars)


def _format_compliance(output: str, phase: str) -> float:
    """Phase별 expected_output 형식 일치 여부."""
    checks: list[bool] = []

    if phase == "phase_1_discussion":
        # 번호 매겨진 리스트 존재 여부
        checks.append(bool(re.search(r"\d+\.\s*\[?.+\]?", output)))
    elif phase == "phase_2_selection":
        checks.append("후보" in output or "##" in output)
        checks.append(bool(re.search(r"\d+\.\s*\[?.+\]?", output)))
    elif phase == "phase_2_5_allergy_check":
        checks.append("|" in output or "표" in output or "안전" in output)
    elif phase == "phase_3_scoring":
        checks.append(bool(re.search(r"[★☆\d]+점", output)))
    elif phase == "phase_4_debate":
        checks.append("Top 5" in output or "top 5" in output.lower() or "최종" in output)
    elif phase == "phase_5_ranking":
        checks.append(bool(re.search(r"rank|순위|place_name", output, re.IGNORECASE)))
    elif phase == "phase_6_vote":
        checks.append("👍" in output or "👎" in output)

    if not checks:
        return 1.0
    return sum(checks) / len(checks)


def _min_length(output: str, phase: str) -> float:
    """최소 출력 길이 충족 여부."""
    thresholds: dict[str, int] = {
        "phase_1_discussion": 100,
        "phase_2_selection": 200,
        "phase_2_5_allergy_check": 200,
        "phase_3_scoring": 100,
        "phase_4_debate": 150,
        "phase_5_ranking": 200,
        "phase_6_vote": 50,
    }
    threshold = thresholds.get(phase, 50)
    return 1.0 if len(output) >= threshold else 0.0


def _no_hallucination_names(
    output: str, restaurant_names: list[str],
) -> float:
    """출력에 언급된 식당명이 입력 목록에 존재하는지 검사."""
    if not restaurant_names:
        return 1.0
    # 출력에서 [식당명] 패턴이나 식당명 직접 언급 찾기
    mentioned = []
    for name in restaurant_names:
        if name in output:
            mentioned.append(name)

    # 대괄호로 감싼 이름들 추출
    bracket_names = re.findall(r"\[([^\]]+)\]", output)
    unknown = [
        n for n in bracket_names
        if n not in restaurant_names and not any(
            rn in n or n in rn for rn in restaurant_names
        )
    ]

    if not bracket_names:
        return 1.0
    valid = len(bracket_names) - len(unknown)
    return valid / len(bracket_names) if bracket_names else 1.0


# Phase별 특수 지표

def _restaurant_count(output: str) -> float:
    """Phase 1: 추천 식당 수 3~5개 여부."""
    items = re.findall(r"^\s*\d+\.", output, re.MULTILINE)
    count = len(items)
    return 1.0 if 3 <= count <= 5 else 0.0


def _candidate_count(output: str) -> float:
    """Phase 2: 후보 10곳 선정 여부."""
    items = re.findall(r"^\s*\d+\.", output, re.MULTILINE)
    count = len(items)
    return 1.0 if count >= 8 else (count / 10.0)


def _allergy_table_present(output: str) -> float:
    """Phase 2.5: 알레르기 표 형식 존재 여부."""
    has_table = "|" in output and "---" in output
    has_grades = any(g in output for g in ["O", "△", "X", "안전", "주의", "위험"])
    if has_table and has_grades:
        return 1.0
    if has_table or has_grades:
        return 0.5
    return 0.0


def _score_range_valid(output: str) -> float:
    """Phase 3: 1~5점 범위 내 점수 부여 여부."""
    scores = re.findall(r"(\d+)점", output)
    if not scores:
        return 0.0
    valid = sum(1 for s in scores if 1 <= int(s) <= 5)
    return valid / len(scores)


def _score_consistency(
    output: str, allergy_output: str, agent_name: str,
) -> float:
    """Phase 3: 알레르기 위험 식당에 낮은 점수 부여 여부."""
    # 알레르기 출력에서 X(위험) 표시된 식당 찾기
    dangerous: list[str] = []
    for line in allergy_output.split("\n"):
        if "X" in line and "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if parts:
                dangerous.append(parts[0])

    if not dangerous:
        return 1.0

    # 위험 식당의 점수 확인
    low_scores = 0
    checked = 0
    for name in dangerous:
        pattern = re.compile(
            rf"{re.escape(name)}.*?(\d+)점", re.DOTALL,
        )
        match = pattern.search(output)
        if match:
            checked += 1
            if int(match.group(1)) <= 2:
                low_scores += 1

    if checked == 0:
        return 1.0
    return low_scores / checked


def _top5_present(output: str) -> float:
    """Phase 4: 최종 Top 5 존재 여부."""
    items = re.findall(r"^\s*\d+\.", output, re.MULTILINE)
    has_top5_section = "Top 5" in output or "top 5" in output.lower() or "최종" in output
    if has_top5_section and len(items) >= 5:
        return 1.0
    if has_top5_section or len(items) >= 5:
        return 0.5
    return 0.0


def _pydantic_parse(output: str) -> float:
    """Phase 5: RankedRestaurantList.model_validate_json() 성공 여부."""
    try:
        RankedRestaurantList.model_validate_json(output)
        return 1.0
    except Exception:
        # JSON 부분 추출 시도
        json_match = re.search(r"\{[\s\S]*\}", output)
        if json_match:
            try:
                RankedRestaurantList.model_validate_json(json_match.group())
                return 0.5
            except Exception:
                pass
        return 0.0


def _rank_order_valid(output: str) -> float:
    """Phase 5: rank 1~5 순서 정합성."""
    try:
        obj = RankedRestaurantList.model_validate_json(output)
        ranks = [r.rank for r in obj.restaurants]
        expected = list(range(1, len(ranks) + 1))
        return 1.0 if ranks == expected else 0.0
    except Exception:
        return 0.0


def _vote_emoji_present(output: str) -> float:
    """Phase 6: 👍/👎 이모지 포함 여부."""
    has_up = "👍" in output
    has_down = "👎" in output
    if has_up or has_down:
        return 1.0
    return 0.0


def _vote_count_match(output: str, expected_count: int = 5) -> float:
    """Phase 6: 투표 수 = Top 5 식당 수 일치 여부."""
    votes = output.count("👍") + output.count("👎")
    if votes == expected_count:
        return 1.0
    if votes > 0:
        return min(votes, expected_count) / max(votes, expected_count)
    return 0.0


def score_phase(
    phase: str,
    candidate: PhaseIO,
    golden: PhaseIO,
    restaurant_names: list[str] | None = None,
    allergy_output: str = "",
) -> dict[str, float]:
    """Phase에 맞는 rule-based 점수를 산출."""
    output = candidate.output_raw
    scores: dict[str, float] = {}

    # 공통 지표
    scores["korean_ratio"] = _korean_ratio(output)
    scores["format_compliance"] = _format_compliance(output, phase)
    scores["min_length"] = _min_length(output, phase)
    if restaurant_names:
        scores["no_hallucination_names"] = _no_hallucination_names(
            output, restaurant_names,
        )

    # Phase별 특수 지표
    if phase == "phase_1_discussion":
        scores["restaurant_count"] = _restaurant_count(output)
    elif phase == "phase_2_selection":
        scores["candidate_count"] = _candidate_count(output)
    elif phase == "phase_2_5_allergy_check":
        scores["allergy_table_present"] = _allergy_table_present(output)
    elif phase == "phase_3_scoring":
        scores["score_range_valid"] = _score_range_valid(output)
        if allergy_output:
            scores["score_consistency"] = _score_consistency(
                output, allergy_output, candidate.agent_name,
            )
    elif phase == "phase_4_debate":
        scores["top5_present"] = _top5_present(output)
    elif phase == "phase_5_ranking":
        scores["pydantic_parse"] = _pydantic_parse(output)
        scores["rank_order_valid"] = _rank_order_valid(output)
    elif phase == "phase_6_vote":
        scores["vote_emoji_present"] = _vote_emoji_present(output)
        scores["vote_count_match"] = _vote_count_match(output)

    return scores
