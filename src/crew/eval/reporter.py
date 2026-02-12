"""리포트 생성: 터미널 + Langfuse + JSON 출력."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from crew.eval.schemas import EvalReport, EvalScore, GoldenRun, PhaseIO
from crew.eval.scoring.judge import JUDGE_CRITERIA, JudgeConfig, judge_phase
from crew.eval.scoring.rules import score_phase

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent.parent / "data" / "eval"

PHASE_DISPLAY_NAMES: dict[str, str] = {
    "phase_1_discussion": "Phase 1: Discussion",
    "phase_2_selection": "Phase 2: Selection",
    "phase_2_5_allergy_check": "Phase 2.5: Allergy Check",
    "phase_3_scoring": "Phase 3: Scoring",
    "phase_4_debate": "Phase 4: Debate",
    "phase_5_ranking": "Phase 5: Final Ranking",
    "phase_6_vote": "Phase 6: Virtual Vote",
}


def compute_scores(
    golden: GoldenRun,
    candidate_phases: list[PhaseIO],
    model_name: str,
    judge_config: JudgeConfig | None = None,
    skip_judge: bool = False,
    restaurant_names: list[str] | None = None,
) -> list[EvalScore]:
    """Golden과 Candidate를 비교하여 Phase별 점수 산출."""
    # Golden phases를 (phase, agent_name)으로 인덱싱
    golden_map: dict[tuple[str, str], PhaseIO] = {}
    for pio in golden.phases:
        golden_map[(pio.phase, pio.agent_name)] = pio

    # 알레르기 출력 찾기
    allergy_output = ""
    for pio in candidate_phases:
        if pio.phase == "phase_2_5_allergy_check":
            allergy_output = pio.output_raw
            break

    r_names = restaurant_names
    if r_names is None:
        r_names = [r.get("place_name", "") for r in golden.restaurants]

    scores: list[EvalScore] = []
    for cand in candidate_phases:
        key = (cand.phase, cand.agent_name)
        gold = golden_map.get(key)
        if gold is None:
            logger.warning("Golden 매핑 없음: %s", key)
            continue

        # Rule-based
        rule_scores = score_phase(
            cand.phase,
            cand,
            gold,
            restaurant_names=r_names,
            allergy_output=allergy_output,
        )

        # Judge
        judge_scores: dict[str, float] = {}
        if not skip_judge:
            judge_scores = judge_phase(cand, gold, config=judge_config)

        # Total: rule 평균 * 0.4 + judge 평균 * 0.6 (judge 있을 때)
        rule_avg = sum(rule_scores.values()) / len(rule_scores) if rule_scores else 0.0
        if judge_scores:
            judge_avg = sum(judge_scores.values()) / len(judge_scores)
            total = rule_avg * 0.4 + (judge_avg / 5.0) * 0.6
        else:
            total = rule_avg

        scores.append(
            EvalScore(
                phase=cand.phase,
                agent_name=cand.agent_name,
                model_name=model_name,
                rule_scores=rule_scores,
                judge_scores=judge_scores,
                total_score=round(total, 4),
                golden_run_id=golden.run_id,
            ),
        )

    return scores


def build_report(
    model_name: str,
    golden_run_id: str,
    scores: list[EvalScore],
) -> EvalReport:
    """EvalScore 리스트에서 EvalReport 생성."""
    overall = 0.0
    if scores:
        overall = sum(s.total_score for s in scores) / len(scores)

    return EvalReport(
        model_name=model_name,
        golden_run_id=golden_run_id,
        phase_scores=scores,
        overall_score=round(overall, 4),
    )


def print_report(report: EvalReport) -> str:
    """터미널 출력용 리포트 문자열 생성."""
    lines: list[str] = []
    lines.append(f"{'═' * 50}")
    lines.append(f" 평가 리포트: {report.model_name}")
    lines.append(f" Golden Set: run_id={report.golden_run_id}")
    lines.append(f"{'═' * 50}")
    lines.append("")

    header = f"{'Phase':<30} | {'Rule':>6} | {'Judge':>7} | {'Total':>6}"
    sep = f"{'─' * 30}─┼{'─' * 8}┼{'─' * 9}┼{'─' * 8}"
    lines.append(header)
    lines.append(sep)

    # Phase별 집계
    phase_groups: dict[str, list[EvalScore]] = defaultdict(list)
    for s in report.phase_scores:
        phase_groups[s.phase].append(s)

    phase_order = [
        "phase_1_discussion",
        "phase_2_selection",
        "phase_2_5_allergy_check",
        "phase_3_scoring",
        "phase_4_debate",
        "phase_5_ranking",
        "phase_6_vote",
    ]

    for phase in phase_order:
        group = phase_groups.get(phase, [])
        if not group:
            continue

        display = PHASE_DISPLAY_NAMES.get(phase, phase)
        count = len(group)
        if count > 1:
            display = f"{display} (x{count})"

        rule_avg = sum(
            sum(s.rule_scores.values()) / len(s.rule_scores)
            for s in group if s.rule_scores
        ) / count

        judge_avg = 0.0
        has_judge = any(s.judge_scores for s in group)
        if has_judge:
            judge_avg = sum(
                sum(s.judge_scores.values()) / len(s.judge_scores)
                for s in group if s.judge_scores
            ) / count

        total_avg = sum(s.total_score for s in group) / count

        judge_str = f"{judge_avg:4.1f}/5" if has_judge else "  N/A"
        lines.append(
            f"{display:<30} | {rule_avg:6.2f} | {judge_str:>7} | {total_avg:6.2f}",
        )

    lines.append(sep)

    # Overall
    overall_rule = 0.0
    overall_judge = 0.0
    has_judge_overall = any(s.judge_scores for s in report.phase_scores)
    if report.phase_scores:
        overall_rule = sum(
            sum(s.rule_scores.values()) / len(s.rule_scores)
            for s in report.phase_scores if s.rule_scores
        ) / len(report.phase_scores)
        if has_judge_overall:
            scores_with_judge = [s for s in report.phase_scores if s.judge_scores]
            if scores_with_judge:
                overall_judge = sum(
                    sum(s.judge_scores.values()) / len(s.judge_scores)
                    for s in scores_with_judge
                ) / len(scores_with_judge)

    judge_str = f"{overall_judge:4.1f}/5" if has_judge_overall else "  N/A"
    lines.append(
        f"{'Overall':<30} | {overall_rule:6.2f} | {judge_str:>7} | {report.overall_score:6.2f}",
    )
    lines.append("")

    return "\n".join(lines)


def save_report(report: EvalReport, output_dir: Path | None = None) -> Path:
    """EvalReport를 JSON 파일로 저장."""
    save_dir = output_dir or DATA_DIR
    save_dir.mkdir(parents=True, exist_ok=True)

    model_safe = report.model_name.replace("/", "_")
    timestamp = report.created_at.strftime("%Y%m%d_%H%M%S")
    path = save_dir / f"{model_safe}_{timestamp}.json"
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    logger.info("리포트 저장: %s", path)
    return path


def upload_to_langfuse(
    report: EvalReport,
    trace_id: str | None = None,
) -> None:
    """Langfuse Scores API로 평가 점수를 업로드."""
    try:
        from langfuse import get_client

        langfuse = get_client()

        for score in report.phase_scores:
            # Rule scores
            for metric, value in score.rule_scores.items():
                langfuse.score(
                    trace_id=trace_id or report.golden_run_id,
                    name=f"eval_{score.phase}_{metric}",
                    value=value,
                    comment=f"model={score.model_name}, agent={score.agent_name}",
                )

            # Judge scores
            for metric, value in score.judge_scores.items():
                langfuse.score(
                    trace_id=trace_id or report.golden_run_id,
                    name=f"eval_{score.phase}_judge_{metric}",
                    value=value / 5.0,
                    comment=f"model={score.model_name}, agent={score.agent_name}",
                )

            # Total
            langfuse.score(
                trace_id=trace_id or report.golden_run_id,
                name=f"eval_{score.phase}_total",
                value=score.total_score,
                comment=f"model={score.model_name}, agent={score.agent_name}",
            )

        # Overall
        langfuse.score(
            trace_id=trace_id or report.golden_run_id,
            name="eval_overall",
            value=report.overall_score,
            comment=f"model={report.model_name}",
        )

        langfuse.flush()
        logger.info("Langfuse 점수 업로드 완료.")

    except ImportError:
        logger.warning("langfuse 미설치. 업로드 건너뜀.")
    except Exception:
        logger.warning("Langfuse 업로드 실패.", exc_info=True)
