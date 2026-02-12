"""Langfuse observability 모듈 단위 테스트."""

from unittest.mock import MagicMock, patch

import pytest

from crew import observability


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """각 테스트 전 모듈 상태를 초기화."""
    observability._enabled = False
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)


class TestInitLangfuse:
    """init_langfuse() 테스트."""

    def test_disabled_without_env(self) -> None:
        """LANGFUSE_PUBLIC_KEY 미설정 시 False 반환."""
        result = observability.init_langfuse()

        assert result is False
        assert observability.is_langfuse_enabled() is False

    @patch("langfuse.get_client")
    @patch("crew.observability._setup_instrumentors")
    @patch("crew.observability._setup_otel_exporter")
    def test_enabled_with_env(
        self,
        mock_otel_setup: MagicMock,
        mock_instrumentors_setup: MagicMock,
        mock_get_client: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """환경변수 설정 + 인증 성공 시 True 반환."""
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")

        mock_client = MagicMock()
        mock_client.auth_check.return_value = True
        mock_get_client.return_value = mock_client

        result = observability.init_langfuse()

        assert result is True
        assert observability.is_langfuse_enabled() is True
        mock_client.auth_check.assert_called_once()
        mock_otel_setup.assert_called_once()
        mock_instrumentors_setup.assert_called_once()

    @patch("langfuse.get_client")
    def test_disabled_on_auth_failure(
        self,
        mock_get_client: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """인증 실패 시 False 반환."""
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-bad")

        mock_client = MagicMock()
        mock_client.auth_check.return_value = False
        mock_get_client.return_value = mock_client

        result = observability.init_langfuse()

        assert result is False
        assert observability.is_langfuse_enabled() is False

    def test_disabled_on_import_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """langfuse 패키지 import 실패 시 False 반환 (graceful)."""
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")

        with patch.dict("sys.modules", {"langfuse": None}):
            result = observability.init_langfuse()

        assert result is False
        assert observability.is_langfuse_enabled() is False


class TestSetupOtelExporter:
    """_setup_otel_exporter() 테스트."""

    @patch("opentelemetry.trace.set_tracer_provider")
    @patch(
        "opentelemetry.exporter.otlp.proto.http.trace_exporter.OTLPSpanExporter",
    )
    @patch("opentelemetry.sdk.trace.TracerProvider")
    def test_exporter_configured_with_langfuse_endpoint(
        self,
        mock_provider_cls: MagicMock,
        mock_exporter_cls: MagicMock,
        mock_set_provider: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Langfuse OTEL 엔드포인트로 exporter 설정."""
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
        monkeypatch.setenv("LANGFUSE_HOST", "https://test.langfuse.com")

        observability._setup_otel_exporter()

        mock_exporter_cls.assert_called_once()
        call_kwargs = mock_exporter_cls.call_args
        assert "https://test.langfuse.com/api/public/otel/v1/traces" in str(
            call_kwargs,
        )
        mock_set_provider.assert_called_once()


class TestSetupInstrumentors:
    """_setup_instrumentors() 테스트."""

    @patch("openinference.instrumentation.openai.OpenAIInstrumentor")
    @patch("openinference.instrumentation.crewai.CrewAIInstrumentor")
    @patch("openinference.instrumentation.TraceConfig")
    def test_both_instrumentors_activated(
        self,
        mock_trace_config_cls: MagicMock,
        mock_crewai_cls: MagicMock,
        mock_openai_cls: MagicMock,
    ) -> None:
        """CrewAI + OpenAI instrumentor 모두 활성화."""
        mock_config = MagicMock()
        mock_trace_config_cls.return_value = mock_config

        observability._setup_instrumentors()

        mock_trace_config_cls.assert_called_once_with(hide_inputs=True)
        mock_crewai_cls().instrument.assert_called_once_with(
            skip_dep_check=True,
            config=mock_config,
        )
        mock_openai_cls().instrument.assert_called_once_with(
            config=mock_config,
        )

    @patch("openinference.instrumentation.crewai.CrewAIInstrumentor")
    @patch("openinference.instrumentation.TraceConfig")
    def test_graceful_without_openai_instrumentor(
        self,
        mock_trace_config_cls: MagicMock,
        mock_crewai_cls: MagicMock,
    ) -> None:
        """OpenAI instrumentor 미설치 시 CrewAI만 활성화."""
        mock_config = MagicMock()
        mock_trace_config_cls.return_value = mock_config

        with patch.dict(
            "sys.modules",
            {"openinference.instrumentation.openai": None},
        ):
            observability._setup_instrumentors()

        mock_crewai_cls().instrument.assert_called_once()


class TestShutdownLangfuse:
    """shutdown_langfuse() 테스트."""

    def test_noop_when_disabled(self) -> None:
        """비활성화 상태에서 flush 호출하지 않음."""
        observability.shutdown_langfuse()

    @patch("langfuse.get_client")
    @patch("opentelemetry.trace.get_tracer_provider")
    def test_flush_and_shutdown_when_enabled(
        self,
        mock_get_provider: MagicMock,
        mock_get_client: MagicMock,
    ) -> None:
        """활성화 상태에서 OTEL shutdown + Langfuse flush 호출."""
        observability._enabled = True

        mock_provider = MagicMock()
        mock_get_provider.return_value = mock_provider

        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        observability.shutdown_langfuse()

        mock_provider.shutdown.assert_called_once()
        mock_client.flush.assert_called_once()


class TestIsLangfuseEnabled:
    """is_langfuse_enabled() 테스트."""

    def test_default_false(self) -> None:
        assert observability.is_langfuse_enabled() is False

    def test_true_after_init(self) -> None:
        observability._enabled = True
        assert observability.is_langfuse_enabled() is True
