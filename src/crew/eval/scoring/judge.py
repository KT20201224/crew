"""LLM-as-Judge 평가: 상위 모델이 의미적 품질을 비교 채점."""

from __future__ import annotations

import json
import logging
import os

import litellm
from pydantic import BaseModel, Field

from crew.eval.schemas import PhaseIO

logger = logging.getLogger(__name__)

JUDGE_CRITERIA = [
    "relevance",
    "consistency",
    "reasoning",
    "korean_quality",
    "completeness",
]

SYSTEM_PROMPT = """\
당신은 한국어 멀티에이전트 식당 추천 시스템의 출력 품질 평가자입니다.
Golden output (GPT-4o)과 Candidate output (평가 대상 모델)을 비교하여
1~5점 척도로 평가하세요.

평가 기준:
1. relevance (관련성): 태스크 지시에 맞는 내용인가? (1~5)
2. consistency (일관성): 페르소나 특성과 일치하는가? (1~5)
3. reasoning (추론): 선택/점수 부여의 논리적 근거가 있는가? (1~5)
4. korean_quality (한국어 품질): 자연스러운 한국어인가? (1~5)
5. completeness (완성도): 요구된 모든 항목이 포함되었는가? (1~5)

반드시 JSON으로만 응답하세요: {"relevance": N, "consistency": N, "reasoning": N, "korean_quality": N, "completeness": N}
"""

USER_PROMPT_TEMPLATE = """\
[Phase: {phase}]
[Agent: {agent_name}]

[Golden Output]
{golden_output}

[Candidate Output]
{candidate_output}
"""


class JudgeConfig(BaseModel):
    """Judge 모델 설정."""

    model: str = Field(default="gpt-5")
    api_key_env: str = Field(default="JUDGE_API_KEY")
    api_base: str | None = Field(default=None)
    temperature: float = Field(default=0.0)
    max_retries: int = Field(default=2)


def judge_phase(
    candidate: PhaseIO,
    golden: PhaseIO,
    config: JudgeConfig | None = None,
) -> dict[str, float]:
    """Judge 모델로 candidate vs golden 비교 평가.

    Returns:
        {"relevance": N, "consistency": N, "reasoning": N,
         "korean_quality": N, "completeness": N}
    """
    cfg = config or JudgeConfig()

    # JUDGE_API_KEY → 프로바이더에 맞는 환경변수로 설정
    judge_key = os.environ.get(cfg.api_key_env)
    if judge_key:
        if "claude" in cfg.model or "anthropic" in cfg.model:
            os.environ["ANTHROPIC_API_KEY"] = judge_key
        else:
            os.environ["OPENAI_API_KEY"] = judge_key

    call_kwargs: dict = {
        "model": cfg.model,
        "temperature": cfg.temperature,
    }
    if cfg.api_base:
        call_kwargs["api_base"] = cfg.api_base

    user_prompt = USER_PROMPT_TEMPLATE.format(
        phase=candidate.phase,
        agent_name=candidate.agent_name,
        golden_output=golden.output_raw,
        candidate_output=candidate.output_raw,
    )

    litellm.drop_params = True

    for attempt in range(cfg.max_retries + 1):
        try:
            response = litellm.completion(
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                **call_kwargs,
            )
            content = response.choices[0].message.content or "{}"
            # JSON 부분 추출
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                scores = json.loads(content[start:end])
            else:
                scores = json.loads(content)

            result: dict[str, float] = {}
            for criterion in JUDGE_CRITERIA:
                val = scores.get(criterion, 3.0)
                result[criterion] = float(min(max(val, 1.0), 5.0))
            return result

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(
                "Judge 응답 파싱 실패 (시도 %d/%d): %s",
                attempt + 1, cfg.max_retries + 1, e,
            )
            if attempt == cfg.max_retries:
                logger.error("Judge 평가 실패. 기본 점수 3.0 반환.")
                return {c: 3.0 for c in JUDGE_CRITERIA}

    return {c: 3.0 for c in JUDGE_CRITERIA}
