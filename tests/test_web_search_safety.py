#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""008 T022：在线搜索安全 / 配额 / 合规审计测试（`tests/test_web_search_safety.py`）。

覆盖 7 组跨切面机检（data-model §1 / §5.1 / §5.2 / §7 / §10.2 G1–G7，契约 K3/K4/K7/K8）：
  1. 无 Key 零网络（搜索 200 降级 + provider/httpx 0 次；对话不提供 web_search 工具且不调上游）
  2. 密钥零泄漏（假 Key 不出现在响应 JSON / 异常 repr / caplog）
  3. 限流 429（search 与 online-import 均受控）
  4. 失败不缓存 + 重试 ≤1（超时 ≤2 次、401 == 1）
  5. 预算（每会话 3 / 登录用户每日 20，超限 provider 不增）
  6. 输入边界 400 且零上游 / 零写库
  7. 离线隔离（data/wtt.db 不存在、attractions/cities/events 不变）

约定：
- 只读被测实现，不改 `app/` 或既有测试。
- 假 Key 用纯文本字面量 ``FAKE_KEY``（与 tests/test_web_search.py 同一假 Key），
  文件内不含任何其他密钥串；不读/不打印 `.env`。
- 零真实网络 / 零真实 LLM：假 provider、httpx.MockTransport、假 LLM；库走 ``tmp_db``。
- 函数名前缀：``test_safety_*``，便于 ``-k`` 分组。
"""
import json
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.core.ratelimit import SlidingWindowLimiter
from app.services import cities as cities_svc
from app.services import evidence as evidence_svc

# 假 Key（仅测试用；文件内不含任何其他 key 串）
FAKE_KEY = "tvly-TEST-SECRET-123"

# 测试假密码（普通 ASCII 字面串，拼接避免任何占位符替换）
TEST_PASSWORD = "test" + "-" + "pass" + "-" + "1234"


def _login_test_user(client, email="safety-import@example.test"):
    """注册并登录测试用户（B1：online-import 需登录）。"""
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert r.status_code == 200, r.text
    return r.json()["user"]

REPO_ROOT = Path(__file__).resolve().parent.parent
REPO_DB = REPO_ROOT / "data" / "wtt.db"

TIME_SENSITIVE_TEXT = "宽窄巷子现在要预约吗"
SEARCH_QUERY = "宽窄巷子 现在要预约吗"


# ---------------------------------------------------------------------------
# 延迟导入与公共辅助
# ---------------------------------------------------------------------------


def _svc():
    """延迟导入被测服务模块。"""
    import importlib

    return importlib.import_module("app.services.web_search")


def _config():
    import app.core.config as config

    return config


def _clear_chat_limiters():
    """清空 /api/chat 限流器计数（避免跨测试串场）。"""
    try:
        import app.routers.chat as chat_router
    except Exception:
        return
    for name in ("_anon_limiter", "_user_limiter"):
        lim = getattr(chat_router, name, None)
        hits = getattr(lim, "_hits", None)
        if hits is not None:
            try:
                hits.clear()
            except Exception:
                pass


def _clear_anon_sessions():
    try:
        import app.services.conversation as convo

        convo._ANON_SESSIONS.clear()
    except Exception:
        pass


def _assert_no_repo_db():
    assert not REPO_DB.exists(), "测试不得在仓库 data/wtt.db 建库/写字节"


def _table_count(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def _set_fake_key(monkeypatch):
    config = _config()
    monkeypatch.setattr(config, "TAVILY_API_KEY", FAKE_KEY)
    monkeypatch.setattr(config, "TAVILY_BASE_URL", "https://api.tavily.com")
    monkeypatch.setattr(config, "WEB_SEARCH_TIMEOUT_SECONDS", 1.0)


def _search_citation(i=0, **overrides):
    """合法 9 键 OnlineCitation。"""
    citation = {
        "title": f"宽窄巷子标题{i}",
        "url": f"https://example{i}.com/a",
        "snippet": "宽窄巷子免费开放",
        "site_name": f"example{i}.com",
        "published_date": "",
        "retrieved_at": "2026-12-25T14:32:00",
        "credibility": "medium",
        "credibility_reason": "OTA/媒体/社区站点",
        "rule_matches": [],
    }
    citation.update(overrides)
    return citation


def _input_citation(
    title="宽窄巷子免费开放",
    url="https://example.com/a",
    snippet="宽窄巷子免费开放，无需购票",
    site_name="example.com",
    published_date="",
    retrieved_at="2026-12-25T14:32:00",
):
    """构造 6 个输入键的 OnlineImportRequest citation。"""
    return {
        "title": title,
        "url": url,
        "snippet": snippet,
        "site_name": site_name,
        "published_date": published_date,
        "retrieved_at": retrieved_at,
    }


class _FakeProvider:
    """可注入 provider：记录调用次数并返回预置 citations。"""

    def __init__(self, results=None):
        self.calls = []
        self.results = list(results) if results is not None else []

    def search(self, query, max_results=None):
        self.calls.append((query, max_results))
        return list(self.results)


def _install_fake_provider(monkeypatch, results):
    """假 Key + 替换 TavilyProvider（零真实网络）。"""
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = _FakeProvider(results)
    monkeypatch.setattr(svc, "TavilyProvider", lambda *a, **k: fake)
    return fake


def _install_spy_provider(monkeypatch):
    """替换 TavilyProvider 为纯记录器：任何构造/调用都会留痕（供“零上游”断言）。"""
    svc = _svc()
    events = []

    class SpyProvider:
        def __init__(self, *args, **kwargs):
            events.append(("init", args, kwargs))

        def search(self, query, max_results=None):
            events.append(("search", query, max_results))
            return []

    monkeypatch.setattr(svc, "TavilyProvider", SpyProvider)
    return events


def _mock_tavily_provider(provider_cls, handler):
    """用给定 provider 类构造注入 MockTransport 的实例（零真实网络）。"""
    return provider_cls(client=httpx.Client(transport=httpx.MockTransport(handler)))


class FakeChatLLM:
    """路由层假模型：json_chat 空抽取；chat_raw 按剧本返回并记录 kwargs。"""

    def __init__(self, replies=None):
        self.replies = list(replies or [])
        self.calls = []

    def json_chat(self, messages, **kw):
        self.calls.append(("extract", kw))
        return {}

    def chat_raw(self, messages, **kw):
        self.calls.append(("reply", kw))
        if self.replies:
            return self.replies.pop(0)
        return _text_msg("（默认回复）")


def _text_msg(content):
    return SimpleNamespace(content=content, tool_calls=None)


def _tool_msg(name, args=None, content=""):
    return SimpleNamespace(
        content=content,
        tool_calls=[
            SimpleNamespace(
                function=SimpleNamespace(
                    name=name, arguments=json.dumps(args or {})
                )
            )
        ],
    )


def _offered_tool_names(call):
    """取某次 chat_raw 调用实际提供给模型的工具名列表。"""
    tools = call[1].get("tools") or []
    return [t["function"]["name"] for t in tools]


def _install_chat_provider(monkeypatch, results=None):
    """替换 TavilyProvider 为记录型假 provider（对话工具执行用）。"""
    svc = _svc()
    state = {"calls": []}
    results = list(results) if results is not None else [_search_citation(0)]

    class FakeProvider:
        def __init__(self, client=None):
            self._client = client

        def search(self, query, max_results=None):
            state["calls"].append(query)
            return list(results)

    monkeypatch.setattr(svc, "TavilyProvider", FakeProvider)
    return state


# ---------------------------------------------------------------------------
# 夹具：状态清理 / TestClient / 假模型环境
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_state():
    """每个测试前后清空搜索缓存、对话预算、限流计数并恢复限流阈值。"""
    svc = _svc()
    import app.routers.evidence as ev

    anon_lim = ev._web_search_anon_limiter
    user_lim = ev._web_search_user_limiter
    assert isinstance(anon_lim, SlidingWindowLimiter)
    assert isinstance(user_lim, SlidingWindowLimiter)
    saved_max = (anon_lim.max_events, user_lim.max_events)

    def _reset():
        svc.clear_search_cache()
        svc.clear_chat_budget()
        anon_lim._hits.clear()
        user_lim._hits.clear()
        _clear_chat_limiters()
        _clear_anon_sessions()

    _reset()
    yield
    _reset()
    anon_lim.max_events, user_lim.max_events = saved_max


@pytest.fixture()
def client(tmp_db, monkeypatch):
    """TestClient + 临时库 + 文档默认限流阈值（10/30）。"""
    config = _config()
    monkeypatch.setattr(config, "WEB_SEARCH_RATE_ANON_PER_MIN", 10)
    monkeypatch.setattr(config, "WEB_SEARCH_RATE_USER_PER_MIN", 30)
    import app.routers.evidence as ev

    ev.reset_web_search_limiters()

    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def chat_client(tmp_db, monkeypatch):
    """假模型 + 假 provider + 假 Key + 临时库的 /api/chat 环境（零真实网络/LLM）。"""
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod
    from app.main import app
    from fastapi.testclient import TestClient

    svc = _svc()
    cfg = _config()
    monkeypatch.setattr(cfg, "TAVILY_API_KEY", FAKE_KEY)
    monkeypatch.setattr(cfg, "TAVILY_BASE_URL", "https://api.tavily.com")
    monkeypatch.setattr(cfg, "WEB_SEARCH_TIMEOUT_SECONDS", 1.0)
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_SESSION", 3)
    monkeypatch.setattr(cfg, "WEB_SEARCH_CHAT_PER_USER_DAY", 20)
    monkeypatch.setattr(cfg, "WEB_SEARCH_RATE_ANON_PER_MIN", 10)
    monkeypatch.setattr(cfg, "WEB_SEARCH_RATE_USER_PER_MIN", 30)
    import app.routers.evidence as ev

    ev.reset_web_search_limiters()

    provider = _install_chat_provider(monkeypatch)

    holder = {"llm": None}
    monkeypatch.setattr(llm_mod, "LLM", lambda: holder["llm"])
    monkeypatch.setattr(orch, "LLM", lambda: holder["llm"])

    assert svc is not None
    _clear_chat_limiters()
    with TestClient(app) as c:
        yield SimpleNamespace(client=c, provider=provider, llm=holder)
    _clear_chat_limiters()


# ---------------------------------------------------------------------------
# 1. 无 Key 零网络
# ---------------------------------------------------------------------------


def test_safety_no_key_search_degrades_200_with_zero_network(client, monkeypatch):
    """TAVILY_API_KEY="" → GET /api/evidence/search 200 降级 not_configured，provider/httpx 0 次。"""
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
    provider_events = _install_spy_provider(monkeypatch)

    httpx_events = []
    real_client = httpx.Client

    def spy_client(*args, **kwargs):
        httpx_events.append((args, kwargs))
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", spy_client)

    resp = client.get("/api/evidence/search", params={"q": "测试"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is False
    assert body["degraded"]["code"] == "not_configured"
    assert body["citations"] == []
    assert body["from_cache"] is False
    assert body["retrieved_at"] is None
    assert body["expires_at"] is None
    assert provider_events == [], f"无 Key 不应构造/调用 provider: {provider_events}"
    assert httpx_events == [], f"无 Key 不应创建 httpx.Client: {httpx_events}"


def test_safety_no_key_chat_hides_web_search_tool_and_skips_upstream(
    chat_client, monkeypatch
):
    """/api/chat 无 Key：不向 LLM 提供 web_search 工具、不调搜索上游、响应不含该 tool_call。"""
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
    provider = chat_client.provider
    provider["calls"].clear()

    httpx_events = []
    real_client = httpx.Client

    def spy_client(*args, **kwargs):
        httpx_events.append((args, kwargs))
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", spy_client)

    chat_client.llm["llm"] = FakeChatLLM(
        [
            _tool_msg("web_search", {"query": SEARCH_QUERY}),
            _text_msg("我先用文字回答你。"),
        ]
    )
    resp = chat_client.client.post("/api/chat", json={"text": TIME_SENSITIVE_TEXT})
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # 模型拿不到 web_search 工具（回复调用带 tools，重问调用 tools=None）
    reply_calls = [c for c in chat_client.llm["llm"].calls if c[0] == "reply"]
    assert reply_calls, "应发生回复模型调用"
    for call in reply_calls:
        assert "web_search" not in _offered_tool_names(call)
    assert "generate_itinerary" in _offered_tool_names(reply_calls[0])

    # 零搜索上游
    assert provider["calls"] == []
    assert httpx_events == []

    # 服务端白名单丢弃硬返回的 web_search
    assert not any(tc.get("name") == "web_search" for tc in body["tool_calls"])
    assert body["reply"]
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 2. 密钥零泄漏
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "scenario",
    [
        "success",
        "timeout",
        "rate_limited",
        "upstream_error",
        "unauthorized",
        "invalid_json",
        "no_key",
    ],
)
def test_safety_secret_never_leaks(client, monkeypatch, caplog, scenario):
    """假 Key 跑 7 条路径：响应 JSON 文本 / 异常 repr / caplog 均不含该串。"""
    svc = _svc()
    if scenario == "no_key":
        monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
    else:
        _set_fake_key(monkeypatch)

    attempts = []

    def handler(request):
        attempts.append(1)
        if scenario == "success":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "宽窄巷子",
                            "url": "https://example.com/a",
                            "content": "摘要",
                            "published_date": "",
                        }
                    ]
                },
            )
        if scenario == "timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        if scenario == "rate_limited":
            return httpx.Response(429, text=f"too many requests {FAKE_KEY}")
        if scenario == "upstream_error":
            return httpx.Response(500, text=f"server error {FAKE_KEY}")
        if scenario == "unauthorized":
            return httpx.Response(401, text=f"unauthorized {FAKE_KEY}")
        return httpx.Response(200, text=f"<html>not json {FAKE_KEY}</html>")

    real_provider_cls = svc.TavilyProvider
    monkeypatch.setattr(
        svc,
        "TavilyProvider",
        lambda *a, **k: _mock_tavily_provider(real_provider_cls, handler),
    )

    with caplog.at_level(logging.DEBUG):
        resp = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    if scenario == "no_key":
        assert body["ok"] is False
        assert body["degraded"]["code"] == "not_configured"
    elif scenario == "success":
        assert body["ok"] is True
        assert len(body["citations"]) == 1

    response_text = resp.text + "\n" + json.dumps(body, ensure_ascii=False)

    exc_text = ""
    if scenario != "no_key":
        provider = _mock_tavily_provider(real_provider_cls, handler)
        try:
            provider.search("宽窄巷子 门票", 5)
        except Exception as exc:  # UpstreamError 等
            exc_text = f"{type(exc).__name__}: {exc!s} | {exc!r}"

    combined = "\n".join([response_text, exc_text, caplog.text])
    assert FAKE_KEY not in combined, f"场景 {scenario} 泄漏假 Key"
    assert FAKE_KEY not in response_text


# ---------------------------------------------------------------------------
# 3. 限流 429
# ---------------------------------------------------------------------------


def test_safety_rate_limit_search_second_request_429(client, monkeypatch):
    """匿名阈值 1：连续两次 GET /api/evidence/search 第 2 次 429 且不再调上游。"""
    config = _config()
    monkeypatch.setattr(config, "WEB_SEARCH_RATE_ANON_PER_MIN", 1)
    import app.routers.evidence as ev

    ev.reset_web_search_limiters()
    fake = _install_fake_provider(monkeypatch, [_search_citation(0)])

    resp1 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp1.status_code == 200, resp1.text
    assert len(fake.calls) == 1

    resp2 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp2.status_code == 429, (
        f"匿名阈值 1 时第 2 次应 429，实际 {resp2.status_code}: {resp2.text[:200]}"
    )
    assert "detail" in resp2.json()
    assert len(fake.calls) == 1, "429 后不应再触达上游"


def test_safety_rate_limit_online_import_second_request_429(client, monkeypatch):
    """登录用户阈值 1：连续两次 POST /api/evidence/online-import 第 2 次 429。"""
    config = _config()
    monkeypatch.setattr(config, "WEB_SEARCH_RATE_USER_PER_MIN", 1)
    import app.routers.evidence as ev

    ev.reset_web_search_limiters()
    _login_test_user(client)

    payload = {
        "city": "成都",
        "name": "宽窄巷子",
        "citations": [_input_citation(url="https://example.com/free")],
    }
    resp1 = client.post("/api/evidence/online-import", json=payload)
    assert resp1.status_code == 200, resp1.text
    assert resp1.json()["ok"] is True

    resp2 = client.post("/api/evidence/online-import", json=payload)
    assert resp2.status_code == 429, (
        f"登录档阈值 1 时第 2 次应 429，实际 {resp2.status_code}: {resp2.text[:200]}"
    )
    assert "detail" in resp2.json()


# ---------------------------------------------------------------------------
# 4. 失败不缓存 + 重试 ≤1
# ---------------------------------------------------------------------------


def test_safety_failure_not_cached_retries_upstream(client, monkeypatch):
    """第一次失败不入缓存：同查询再请求会重新调上游，随后成功才入缓存。"""
    svc = _svc()
    _set_fake_key(monkeypatch)

    class FlakyProvider:
        def __init__(self):
            self.calls = 0

        def search(self, query, max_results=None):
            self.calls += 1
            if self.calls == 1:
                raise svc.UpstreamError("timeout")
            return [_search_citation(0)]

    flaky = FlakyProvider()
    monkeypatch.setattr(svc, "TavilyProvider", lambda *a, **k: flaky)

    r1 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["ok"] is False
    assert b1["degraded"]["code"] == "timeout"
    assert b1["from_cache"] is False
    assert flaky.calls == 1

    r2 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["ok"] is True
    assert b2["from_cache"] is False, "失败不得入缓存，第 2 次必须重调上游"
    assert flaky.calls == 2

    r3 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert r3.status_code == 200, r3.text
    assert r3.json()["from_cache"] is True
    assert flaky.calls == 2, "成功结果应命中缓存，不再调上游"


def test_safety_timeout_retries_at_most_once(monkeypatch):
    """超时场景 provider 调用次数 ≤ 2（重试 ≤ 1 次）。"""
    svc = _svc()
    _set_fake_key(monkeypatch)
    attempts = []

    def handler(request):
        attempts.append(1)
        raise httpx.ReadTimeout("upstream timeout", request=request)

    provider = _mock_tavily_provider(svc.TavilyProvider, handler)
    with pytest.raises(svc.UpstreamError) as excinfo:
        provider.search("宽窄巷子 门票", 5)
    assert excinfo.value.code == "timeout"
    assert 1 <= len(attempts) <= 2, f"超时重试次数应 ≤2，实际 {len(attempts)}"


def test_safety_unauthorized_no_retry(monkeypatch):
    """401 场景 provider 调用次数 == 1（不重试）。"""
    svc = _svc()
    _set_fake_key(monkeypatch)
    attempts = []

    def handler(request):
        attempts.append(1)
        return httpx.Response(401, text="unauthorized")

    provider = _mock_tavily_provider(svc.TavilyProvider, handler)
    with pytest.raises(svc.UpstreamError) as excinfo:
        provider.search("宽窄巷子 门票", 5)
    assert excinfo.value.code == "upstream_error"
    assert len(attempts) == 1, f"401 不应重试，实际调用 {len(attempts)} 次"


# ---------------------------------------------------------------------------
# 5. 预算：每会话 3 / 登录用户每日 20，超限 provider 不增
# ---------------------------------------------------------------------------


def test_safety_chat_session_budget_three_blocks_fourth(chat_client):
    """同一会话第 4 次 web_search 被预算拦截 → provider 调用计数停在 3。"""
    queries = [f"宽窄巷子 现在要预约吗 {i}" for i in range(4)]
    chat_client.llm["llm"] = FakeChatLLM(
        [_tool_msg("web_search", {"query": q}) for q in queries]
    )

    sid = None
    bodies = []
    for _ in range(4):
        payload = {"text": TIME_SENSITIVE_TEXT}
        if sid:
            payload["session_id"] = sid
        r = chat_client.client.post("/api/chat", json=payload)
        assert r.status_code == 200, r.text
        body = r.json()
        sid = body["session_id"]
        bodies.append(body)

    for i in range(3):
        ws = [tc for tc in bodies[i]["tool_calls"] if tc.get("name") == "web_search"]
        assert len(ws) == 1, f"第 {i + 1} 次应放行"
    assert chat_client.provider["calls"] == queries[:3]
    assert not any(
        tc.get("name") == "web_search" for tc in bodies[3]["tool_calls"]
    )
    _assert_no_repo_db()


def test_safety_chat_daily_budget_twenty_blocks_21st(chat_client, monkeypatch):
    """登录用户每日 20 次上限：第 21 次被拦截 → provider 调用计数停在 20。"""
    from app.main import app
    from app.routers import deps

    fake_user = {"id": "safety-user-daily", "role": "user", "nickname": "安全审计"}
    app.dependency_overrides[deps.current_user_optional] = lambda: fake_user
    try:
        queries = [f"宽窄巷子 现在要预约吗 日{i}" for i in range(21)]
        chat_client.llm["llm"] = FakeChatLLM(
            [_tool_msg("web_search", {"query": q}) for q in queries]
        )

        last_body = None
        for i in range(21):
            r = chat_client.client.post(
                "/api/chat", json={"text": TIME_SENSITIVE_TEXT}
            )
            assert r.status_code == 200, r.text
            last_body = r.json()
            assert last_body["logged_in"] is True
            if i < 20:
                ws = [
                    tc
                    for tc in last_body["tool_calls"]
                    if tc.get("name") == "web_search"
                ]
                assert len(ws) == 1, f"第 {i + 1} 次应放行"

        assert chat_client.provider["calls"] == queries[:20]
        assert not any(
            tc.get("name") == "web_search" for tc in last_body["tool_calls"]
        ), "第 21 次应被每日预算拦截"
    finally:
        app.dependency_overrides.pop(deps.current_user_optional, None)
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 6. 输入边界：400 且零上游 / 零写库
# ---------------------------------------------------------------------------


def test_safety_search_input_boundaries_400_zero_upstream(client, monkeypatch):
    """q 201 字 / max_results=11 → 400 且零上游调用。"""
    _set_fake_key(monkeypatch)
    events = _install_spy_provider(monkeypatch)

    r_long_q = client.get("/api/evidence/search", params={"q": "字" * 201})
    assert r_long_q.status_code == 400, (
        f"q 201 字应 400，实际 {r_long_q.status_code}: {r_long_q.text[:200]}"
    )
    assert r_long_q.json().get("detail")

    r_max = client.get(
        "/api/evidence/search", params={"q": "宽窄巷子", "max_results": "11"}
    )
    assert r_max.status_code == 400, (
        f"max_results=11 应 400，实际 {r_max.status_code}: {r_max.text[:200]}"
    )
    assert r_max.json().get("detail")

    assert events == [], f"参数非法不应触达 provider: {events}"
    _assert_no_repo_db()


def test_safety_online_import_boundaries_400_zero_db_write(client, tmp_db):
    """citations 11 条 / URL 超 500 字 → 400 且零写库（evidence_records 仍空）。"""
    _login_test_user(client)
    before_evidence = _table_count(tmp_db, "evidence_records")

    too_many = {
        "city": "成都",
        "name": "宽窄巷子",
        "citations": [
            _input_citation(url=f"https://example.com/{i}") for i in range(11)
        ],
    }
    r1 = client.post("/api/evidence/online-import", json=too_many)
    assert r1.status_code == 400, (
        f"citations 11 条应 400，实际 {r1.status_code}: {r1.text[:200]}"
    )
    assert r1.json().get("detail")

    long_url = {
        "city": "成都",
        "name": "宽窄巷子",
        "citations": [
            _input_citation(url="https://example.com/" + "a" * 600)
        ],
    }
    r2 = client.post("/api/evidence/online-import", json=long_url)
    assert r2.status_code == 400, (
        f"URL 超 500 字应 400，实际 {r2.status_code}: {r2.text[:200]}"
    )
    assert r2.json().get("detail")

    assert _table_count(tmp_db, "evidence_records") == before_evidence
    assert evidence_svc.query_evidence() == []
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 7. 离线隔离
# ---------------------------------------------------------------------------


def test_safety_offline_isolation_no_repo_db_and_unrelated_tables_unchanged(
    client, tmp_db, seed_beijing, monkeypatch
):
    """搜索/保存全流程：data/wtt.db 不存在；attractions/cities/events 行数不变。"""
    _assert_no_repo_db()
    cities_svc.invalidate()
    before_cities = list(cities_svc.city_names())
    before_attractions = _table_count(tmp_db, "attractions")
    # B1：在线保存需登录；注册会产生 analytics 事件，故先登录再取 events 基线
    _login_test_user(client, email="safety-isolation@example.test")
    before_events = _table_count(tmp_db, "events")
    assert before_cities, "seed_beijing 应提供城市"

    # (a) 无 Key：降级 200，零网络
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
    r1 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert r1.status_code == 200, r1.text
    assert r1.json()["degraded"]["code"] == "not_configured"

    # (b) 有 Key + 假 provider：成功 200
    _install_fake_provider(monkeypatch, [_search_citation(0)])
    r2 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票 预约"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["ok"] is True

    # (c) 在线保存：只写 evidence_records（B1：需登录，已在上方登录）
    payload = {
        "city": "成都",
        "name": "宽窄巷子",
        "citations": [_input_citation(url="https://example.com/free")],
    }
    r3 = client.post("/api/evidence/online-import", json=payload)
    assert r3.status_code == 200, r3.text
    assert r3.json()["ok"] is True

    _assert_no_repo_db()
    assert _table_count(tmp_db, "attractions") == before_attractions
    assert _table_count(tmp_db, "events") == before_events
    cities_svc.invalidate()
    assert list(cities_svc.city_names()) == before_cities
