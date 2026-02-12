"""Langfuse 트레이싱 초기화/종료 모듈.

환경변수 ``LANGFUSE_PUBLIC_KEY`` 가 설정되어 있을 때만 활성화되며,
미설정 시 경고 로그만 남기고 프로그램은 정상 동작한다.

OTEL TracerProvider → Langfuse OTEL 엔드포인트로 span을 전송하여
토큰 사용량, 비용 등 LLM 호출 메트릭을 캡처한다.
"""

import logging
import os

logger = logging.getLogger(__name__)

_enabled: bool = False


def is_langfuse_enabled() -> bool:
    """Langfuse 트레이싱이 활성화되어 있는지 반환."""
    return _enabled


def init_langfuse() -> bool:
    """Langfuse 클라이언트를 초기화하고 CrewAI/OpenAI instrumentor를 활성화한다.

    Returns:
        True 면 트레이싱 활성화 성공, False 면 비활성화.
    """
    global _enabled  # noqa: PLW0603

    if not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        logger.info("LANGFUSE_PUBLIC_KEY 미설정. 트레이싱 비활성화.")
        return False

    try:
        from langfuse import get_client

        langfuse = get_client()
        if not langfuse.auth_check():
            logger.warning("Langfuse 인증 실패. 트레이싱 비활성화.")
            return False

        _setup_otel_exporter()
        _setup_instrumentors()

        _enabled = True
        logger.info("Langfuse 트레이싱 활성화 완료 (OTEL exporter).")
        return True
    except Exception:
        logger.warning("Langfuse 초기화 실패. 트레이싱 비활성화.", exc_info=True)
        return False


def _setup_otel_exporter() -> None:
    """OTEL TracerProvider를 Langfuse OTEL 엔드포인트로 설정."""
    import base64

    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter,
    )
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    public_key = os.environ["LANGFUSE_PUBLIC_KEY"]
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
    host = os.environ.get("LANGFUSE_HOST", "https://cloud.langfuse.com")

    auth = base64.b64encode(
        f"{public_key}:{secret_key}".encode(),
    ).decode()

    exporter = OTLPSpanExporter(
        endpoint=f"{host}/api/public/otel/v1/traces",
        headers={"Authorization": f"Basic {auth}"},
    )

    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)


def _setup_instrumentors() -> None:
    """CrewAI + OpenAI instrumentor를 활성화."""
    from openinference.instrumentation import TraceConfig
    from openinference.instrumentation.crewai import CrewAIInstrumentor

    config = TraceConfig(hide_inputs=True)
    CrewAIInstrumentor().instrument(skip_dep_check=True, config=config)

    try:
        from openinference.instrumentation.openai import OpenAIInstrumentor

        OpenAIInstrumentor().instrument(config=config)
        logger.info("OpenAI instrumentor 활성화 — 토큰 사용량 캡처.")
    except ImportError:
        logger.info("openinference-instrumentation-openai 미설치. 토큰 미캡처.")


def shutdown_langfuse() -> None:
    """미전송 트레이싱 데이터를 flush 한다.

    Langfuse 가 비활성화 상태이면 아무 동작도 하지 않는다.
    """
    if not _enabled:
        return

    try:
        from opentelemetry import trace

        provider = trace.get_tracer_provider()
        if hasattr(provider, "shutdown"):
            provider.shutdown()

        from langfuse import get_client

        get_client().flush()
        logger.debug("Langfuse flush 완료.")
    except Exception:
        logger.warning("Langfuse flush 실패.", exc_info=True)
