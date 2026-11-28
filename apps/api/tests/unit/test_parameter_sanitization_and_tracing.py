from unittest.mock import MagicMock

from api.core.config import get_openai_dispatch_params
from api.services.ai_tracing_service import LangfuseTraceSpan


def test_get_openai_dispatch_params_sanitizes_flagship_and_dual_mode():
    # gpt-6-luna with light effort must map to low, not temperature
    params_light = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="light")
    assert params_light == {"reasoning_effort": "low"}
    assert "temperature" not in params_light

    # gpt-6-luna with off/none must not receive temperature 0.3 and return exact 1.0
    params_off = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="off")
    assert params_off == {"temperature": 1.0}

    # gpt-6-astra must never have temperature
    params_astra = get_openai_dispatch_params("gpt-6-astra", reasoning_effort=None)
    assert "reasoning_effort" in params_astra
    assert "temperature" not in params_astra


def test_langfuse_trace_span_sets_trace_name_and_as_root():
    mock_client = MagicMock()
    mock_raw_span = MagicMock()
    mock_otel_span = MagicMock()
    mock_otel_span.is_recording.return_value = True
    mock_raw_span._otel_span = mock_otel_span
    mock_client.start_as_current_observation.return_value.__enter__.return_value = mock_raw_span

    span = LangfuseTraceSpan(
        client=mock_client,
        name="socratic_turn",
        as_type="chain",
        is_root=True,
        session_id="session-123",
        user_id="user-456",
    )
    with span:
        pass

    # Verify OpenTelemetry attributes were set for trace name and root
    set_calls = {call.args[0]: call.args[1] for call in mock_otel_span.set_attribute.call_args_list}
    assert "langfuse.trace.name" in set_calls or any("trace.name" in str(k) for k in set_calls)
    assert any("root" in str(k) and v is True for k, v in set_calls.items())


def test_langfuse_child_span_does_not_set_trace_name_or_as_root():
    mock_client = MagicMock()
    mock_raw_span = MagicMock()
    mock_otel_span = MagicMock()
    mock_otel_span.is_recording.return_value = True
    mock_raw_span._otel_span = mock_otel_span
    mock_client.start_as_current_observation.return_value.__enter__.return_value = mock_raw_span

    # Child span with as_type="span" and no is_root in context
    span = LangfuseTraceSpan(
        client=mock_client,
        name="retrieve_paper_evidence",
        as_type="span",
        session_id="session-123",
        user_id="user-456",
        context=None,
    )
    with span:
        pass

    set_calls = {call.args[0]: call.args[1] for call in mock_otel_span.set_attribute.call_args_list}
    # Verify child span does NOT overwrite trace name or mark as root
    assert not any("trace.name" in str(k) for k in set_calls)
    assert not any("root" in str(k) and v is True for k, v in set_calls.items())
    # But user and session are still propagated
    assert "user.id" in set_calls or any("user" in str(k) for k in set_calls)
