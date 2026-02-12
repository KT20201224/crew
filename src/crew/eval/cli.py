"""CLI 진입점: generate | run | score | report."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def _cmd_generate(args: argparse.Namespace) -> None:
    from crew.config.agent_card import SAMPLE_PERSONAS, PersonaCard
    from crew.config.restaurant_card import SAMPLE_RESTAURANTS, RestaurantCard
    from crew.eval.golden import generate_golden
    from crew.tools.persona_loader import (
        load_personas_from_mongo,
        load_restaurants_from_mongo,
    )

    if args.persona_ids:
        all_personas = load_personas_from_mongo()
        id_set = set(args.persona_ids)
        personas: list[PersonaCard] = [
            p for p in all_personas if p["id"] in id_set
        ]
        if not personas:
            print(f"지정된 persona ID를 찾을 수 없습니다: {args.persona_ids}")
            print("SAMPLE_PERSONAS를 사용합니다.")
            personas = list(SAMPLE_PERSONAS)
    else:
        personas = list(SAMPLE_PERSONAS)

    restaurants: list[RestaurantCard] = list(
        load_restaurants_from_mongo(limit=args.restaurant_limit),
    )

    output_dir = Path(args.output_dir) if args.output_dir else None

    print(f"Golden Set 생성 시작: {len(personas)}명, {len(restaurants)}곳")
    golden = generate_golden(
        personas=personas,
        restaurants=restaurants,
        topic=args.topic,
        verbose=args.verbose,
        output_dir=output_dir,
    )
    print(f"Golden Set 생성 완료: run_id={golden.run_id}")
    print(f"Phase 수: {len(golden.phases)}")


def _cmd_run(args: argparse.Namespace) -> None:
    from crew.eval.golden import load_golden
    from crew.eval.runner import PhaseRunner

    golden_path = Path(args.golden)
    if not golden_path.exists():
        print(f"Golden Set 파일을 찾을 수 없습니다: {golden_path}")
        sys.exit(1)

    golden = load_golden(golden_path)
    output_dir = Path(args.output_dir) if args.output_dir else None

    runner = PhaseRunner(
        model_name=args.model,
        api_base=args.api_base,
        api_key=args.api_key,
        verbose=args.verbose,
    )

    print(f"Candidate 실행 시작: model={args.model}")
    phases = runner.run_all_phases(
        golden=golden,
        isolated=args.isolated,
        output_dir=output_dir,
    )
    print(f"Candidate 실행 완료: {len(phases)}개 Phase")


def _cmd_score(args: argparse.Namespace) -> None:
    from crew.eval.golden import load_golden
    from crew.eval.reporter import build_report, compute_scores, save_report
    from crew.eval.runner import load_candidate
    from crew.eval.scoring.judge import JudgeConfig

    golden_path = Path(args.golden)
    candidate_path = Path(args.candidate)

    if not golden_path.exists():
        print(f"Golden Set 파일을 찾을 수 없습니다: {golden_path}")
        sys.exit(1)
    if not candidate_path.exists():
        print(f"Candidate 파일을 찾을 수 없습니다: {candidate_path}")
        sys.exit(1)

    golden = load_golden(golden_path)
    golden_run_id, model_name, candidate_phases = load_candidate(candidate_path)

    judge_config = None
    if not args.skip_judge:
        judge_config = JudgeConfig(model=args.judge_model)

    print(f"채점 시작: model={model_name}, judge={args.judge_model}")
    scores = compute_scores(
        golden=golden,
        candidate_phases=candidate_phases,
        model_name=model_name,
        judge_config=judge_config,
        skip_judge=args.skip_judge,
    )

    report = build_report(model_name, golden_run_id, scores)
    output_dir = Path(args.output_dir) if args.output_dir else None
    path = save_report(report, output_dir=output_dir)
    print(f"채점 완료: {path}")
    print(f"Overall Score: {report.overall_score:.4f}")


def _cmd_report(args: argparse.Namespace) -> None:
    from crew.eval.reporter import print_report, upload_to_langfuse
    from crew.eval.schemas import EvalReport

    eval_path = Path(args.eval)
    if not eval_path.exists():
        print(f"평가 결과 파일을 찾을 수 없습니다: {eval_path}")
        sys.exit(1)

    data = json.loads(eval_path.read_text(encoding="utf-8"))
    report = EvalReport.model_validate(data)

    output = print_report(report)
    print(output)

    if args.langfuse:
        print("Langfuse에 점수 업로드 중...")
        upload_to_langfuse(report, trace_id=args.trace_id)
        print("업로드 완료.")


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        prog="crew-eval",
        description="로컬 LLM 평가 파이프라인",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="디버그 로깅",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # generate
    gen_parser = subparsers.add_parser(
        "generate", help="Golden Set 생성 (GPT-4o)",
    )
    gen_parser.add_argument(
        "--topic", default="팀 회식 식당 정하기", help="회의 주제",
    )
    gen_parser.add_argument(
        "--persona-ids", nargs="+", help="사용할 persona ID 목록",
    )
    gen_parser.add_argument(
        "--restaurant-limit", type=int, default=30, help="식당 수 제한",
    )
    gen_parser.add_argument("--output-dir", help="출력 디렉토리")
    gen_parser.set_defaults(func=_cmd_generate)

    # run
    run_parser = subparsers.add_parser(
        "run", help="Candidate 실행 (로컬 모델)",
    )
    run_parser.add_argument(
        "--golden", required=True, help="Golden Set JSON 경로",
    )
    run_parser.add_argument(
        "--model", required=True, help="모델명 (예: Qwen/Qwen2.5-14B)",
    )
    run_parser.add_argument(
        "--api-base",
        default="http://localhost:4000/v1",
        help="LiteLLM 프록시 API 엔드포인트",
    )
    run_parser.add_argument(
        "--api-key",
        default=None,
        help="LiteLLM 프록시 API 키 (환경변수 LITELLM_API_KEY로도 설정 가능)",
    )
    run_parser.add_argument(
        "--isolated",
        action="store_true",
        help="Phase별 독립 평가 (Golden context 사용)",
    )
    run_parser.add_argument("--output-dir", help="출력 디렉토리")
    run_parser.set_defaults(func=_cmd_run)

    # score
    score_parser = subparsers.add_parser("score", help="채점")
    score_parser.add_argument(
        "--golden", required=True, help="Golden Set JSON 경로",
    )
    score_parser.add_argument(
        "--candidate", required=True, help="Candidate 결과 JSON 경로",
    )
    score_parser.add_argument(
        "--judge-model",
        default=os.environ.get("JUDGE_MODEL", "gpt-5"),
        help="Judge 모델명 (환경변수 JUDGE_MODEL로도 설정 가능)",
    )
    score_parser.add_argument(
        "--skip-judge",
        action="store_true",
        help="LLM Judge 평가 건너뛰기 (rule-based만)",
    )
    score_parser.add_argument("--output-dir", help="출력 디렉토리")
    score_parser.set_defaults(func=_cmd_score)

    # report
    report_parser = subparsers.add_parser(
        "report", help="리포트 출력 + Langfuse 업로드",
    )
    report_parser.add_argument(
        "--eval", required=True, help="평가 결과 JSON 경로",
    )
    report_parser.add_argument(
        "--langfuse", action="store_true", help="Langfuse에 점수 업로드",
    )
    report_parser.add_argument(
        "--trace-id", help="Langfuse trace ID (선택)",
    )
    report_parser.set_defaults(func=_cmd_report)

    args = parser.parse_args()

    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.INFO)

    from crew.observability import init_langfuse, shutdown_langfuse

    init_langfuse()

    try:
        args.func(args)
    except KeyboardInterrupt:
        print("\n중단됨.")
        sys.exit(130)
    except Exception as e:
        logging.error("오류 발생: %s", e, exc_info=args.verbose)
        sys.exit(1)
    finally:
        shutdown_langfuse()


if __name__ == "__main__":
    main()
