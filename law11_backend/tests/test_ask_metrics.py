"""/api/ask 메트릭 기록 (#109). 그전에는 /ask-multi만 기록돼 실제로 쓰는 경로가 비어 있었다."""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.api.models import QueryRequest
from app.api.routes import _with_metrics, ask_law11
from core.stream import ToolChunk
from tests.test_ask_timings import _drain, _req


async def _chunks(*types):
    for t in types:
        yield ToolChunk(type=t, payload="x")


@pytest.mark.asyncio
@pytest.mark.parametrize("types, status, errors", [
    (("status", "text"), "success", 0),
    (("text", "error", "status"), "error", 1),   # 도구 실패는 예외가 아니라 error 청크로 온다
])
async def test_ask_records_metrics(types, status, errors):
    plan = type("P", (), {"tool": "law_rag_tool", "summary": lambda self: "law_rag_tool"})()
    with patch("app.api.routes._detect_tool", AsyncMock(return_value=plan)), \
         patch("app.api.routes.run_tool", lambda plan: _chunks(*types)), \
         patch("app.api.routes.save_chat_history", AsyncMock(return_value=1)), \
         patch("app.api.routes.save_citations", AsyncMock()), \
         patch("app.api.routes.metrics_collector") as m:
        await _drain(await ask_law11(_req(), QueryRequest(question="제38조 알려줘")))

    m.record_request.assert_called_once_with("/ask", "law_rag_tool", status)
    m.record_response_time.assert_called_once()
    assert m.record_error.call_count == errors


@pytest.mark.asyncio
async def test_stopped_stream_is_cancelled_not_success():
    with patch("app.api.routes.metrics_collector") as m:
        gen = _with_metrics(_chunks("text", "text"), "/ask", "law_rag_tool", 0.0)
        await gen.__anext__()
        await gen.aclose()
    m.record_request.assert_called_once_with("/ask", "law_rag_tool", "cancelled")


@pytest.mark.asyncio
async def test_routing_failure_is_recorded():
    with patch("app.api.routes._detect_tool", AsyncMock(side_effect=RuntimeError("boom"))), \
         patch("app.api.routes.metrics_collector") as m:
        with pytest.raises(HTTPException):
            await ask_law11(_req(), QueryRequest(question="아무거나"))
    m.record_request.assert_called_once_with("/ask", "unknown", "error")
    m.record_error.assert_called_once_with("/ask", "RuntimeError")
