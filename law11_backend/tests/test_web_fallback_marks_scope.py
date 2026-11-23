"""웹 폴백 답변이 (a) 범위 밖임을 본문에 표시하고 (b) 조문 원문을 따옴표로 지어내지 않게 한다 (#94).

실측(2026-11-12): "근로기준법상 1년 근무하면 연차휴가는 며칠이야?"는 수록 범위 밖이라
웹 경로로 갔는데, 답변이 [법적 근거]에 근로기준법 제60조 제1항을 따옴표로 "인용"했다.
따옴표 안 문장은 조문 원문이 아니었다(80% 출근 요건이 빠짐). 화면에는 웹 결과라는
표시가 없어 DB 조문 답변과 구분되지 않았다. 3회 모두 같은 형태.
"""
import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.tools import law_rag_tool as mod

_WEB = {"summaries": "근로기준법 제60조 연차휴가 요약", "raw_results": [{"title": "t", "snippet": "s", "link": "http://x"}]}


async def _collect(captured):
    async def _create(**kw):
        captured["messages"] = kw["messages"]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="🔹 **결론** 모델 답변"))])

    chunks = []
    with patch.object(mod, "summarize_web", AsyncMock(return_value=_WEB)), \
         patch.object(mod.settings, "openai_client",
                      SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))):
        async for c in mod._answer_from_web("근로기준법상 연차휴가는 며칠이야?", "", False):
            chunks.append(c)
    return chunks


@pytest.mark.asyncio
async def test_web_answer_starts_with_out_of_scope_notice():
    chunks = await _collect({})
    texts = [c.payload for c in chunks if c.type == "text"]
    assert texts and texts[0] == mod.WEB_SCOPE_NOTICE, "웹 답변 첫 텍스트가 범위 밖 안내가 아니다"
    assert "범위 밖" in texts[0] and "웹 검색" in texts[0]
    assert "모델 답변" in texts[1], "안내 다음에 모델 답변이 와야 한다"


@pytest.mark.asyncio
async def test_web_prompt_forbids_quoting_statute_text():
    captured = {}
    await _collect(captured)
    system = next(m["content"] for m in captured["messages"] if m["role"] == "system")
    user = next(m["content"] for m in captured["messages"] if m["role"] == "user")
    assert "따옴표로 직접 인용하는 것 금지" in system
    assert "따옴표로 인용하지 마" in user
    assert "(웹 검색 기준, 원문 확인 필요)" in user
    assert "반드시 구체적인 조문 번호(제X조 제X항)를 인용" not in user, "'반드시 인용' 지시가 남아 있다"


# ── #108: 폴백은 요약이 아니라 검색 결과 그대로를 근거로 받는다 ──────────────
@pytest.mark.asyncio
async def test_summarize_false_keeps_statute_refs_and_skips_llm():
    """요약 프롬프트는 '법조문 언급 없이'라 조문번호가 지워진다 — 폴백용 호출은 LLM을 거치지 않는다."""
    from app.tools import websearch_tool as ws
    raw = [{"title": "화재안전기준", "snippet": "NFSC 101 제4조 별표 1", "link": "http://x", "source": "tavily"}]
    create = AsyncMock()
    with patch.object(ws, "get_web_results", AsyncMock(return_value=raw)), \
         patch.object(ws.settings, "openai_client",
                      SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))):
        out = await ws.summarize_web("소화기 몇 개?", summarize=False)
    create.assert_not_called()
    assert "제4조" in out["summaries"] and "NFSC 101" in out["summaries"]
    assert out["raw_results"] == raw


@pytest.mark.asyncio
async def test_law_web_fallback_asks_for_raw_results():
    web = AsyncMock(return_value=_WEB)
    create = AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="답"))]))
    with patch.object(mod, "summarize_web", web), \
         patch.object(mod.settings, "openai_client",
                      SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))):
        [c async for c in mod._answer_from_web("근로기준법상 연차휴가는 며칠이야?", "", False)]
    assert web.await_args.kwargs.get("summarize") is False


@pytest.mark.asyncio
async def test_case_law_web_fallback_is_raw_and_fenced():
    """판례 웹 폴백은 #64·#84의 울타리가 비켜간 다섯 번째 경로였다."""
    from app.tools import case_law_rag_tool as case
    from app.tools._web_utils import UNTRUSTED_RULE
    from core.plan import ToolPlan
    captured = {}

    async def _create(**kw):
        captured["messages"] = kw["messages"]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="답"))])

    web = AsyncMock(return_value={"summaries": "[1] 대법원 2020도1 판결", "raw_results": [{"link": "http://x"}]})
    with patch.object(case, "get_embedding_async", AsyncMock(return_value=[0.0])), \
         patch.object(case.qdrant, "search", AsyncMock(return_value=[])), \
         patch.object(case, "summarize_web", web), \
         patch.object(case.settings, "openai_client",
                      SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))):
        [c async for c in case.run(ToolPlan(tool="case_law_rag_tool", args={"query": "산업안전보건법 관련 판례 알려줘"}))]
    assert web.await_args.kwargs.get("summarize") is False
    system = next(m["content"] for m in captured["messages"] if m["role"] == "system")
    user = next(m["content"] for m in captured["messages"] if m["role"] == "user")
    assert UNTRUSTED_RULE in system
    assert "웹 검색 결과 시작" in user and "대법원 2020도1" in user
