#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""008 T006：在线搜索服务底座测试先行（`app/services/web_search.py` 尚不存在）。

设计约定（冻结）：
- 测试顶层不 import `app.services.web_search`，统一经 ``_svc()`` 延迟导入：
  模块未实现时 collect 成功、运行全部 failed（ModuleNotFoundError）。
- 全程离线：注入 fake provider 或 ``httpx.MockTransport``；假时钟经 ``now=`` 注入。
- 只用假 Key（monkeypatch config.TAVILY_API_KEY）；绝不读取/打印 `.env` 或真实 Key。
- 空/纯空白/超长（>200）query 由 ``search_with_cache`` 抛 ``ValueError``（冻结约定）。
"""
import json
import logging
import re
from datetime import datetime, timedelta

import httpx
import pytest

# 假 Key（仅测试用；仓库中不含任何真实 Key）
FAKE_KEY = "tvly-TEST-SECRET-123"
UPSTREAM_MARKER = "UPSTREAM-BODY-MARKER-SECRET"

FIXED_NOW = datetime(2026, 12, 25, 14, 32, 0)

CITATION_KEYS = {
    "title",
    "url",
    "snippet",
    "site_name",
    "published_date",
    "retrieved_at",
    "credibility",
    "credibility_reason",
    "rule_matches",
}
RULE_MATCH_KEYS = {"dimension", "dimension_label", "value", "value_label"}
SEARCH_RESPONSE_KEYS = {
    "ok",
    "query",
    "from_cache",
    "retrieved_at",
    "expires_at",
    "citations",
    "degraded",
}
DEGRADED_CODES = {
    "not_configured",
    "timeout",
    "rate_limited",
    "upstream_error",
    "invalid_response",
}


def _svc():
    """延迟导入被测服务模块（模块不存在时 collect 仍成功）。"""
    import importlib

    return importlib.import_module("app.services.web_search")


def _config():
    import app.core.config as config

    return config


@pytest.fixture(autouse=True)
def _clean_search_cache():
    """每个测试前后清空进程内搜索缓存（红灯阶段容错，避免 fixture 报错）。"""
    try:
        _svc().clear_search_cache()
    except Exception:
        pass
    yield
    try:
        _svc().clear_search_cache()
    except Exception:
        pass


def _set_fake_key(monkeypatch):
    config = _config()
    monkeypatch.setattr(config, "TAVILY_API_KEY", FAKE_KEY)
    monkeypatch.setattr(config, "TAVILY_BASE_URL", "https://api.tavily.com")


def _raw(title="宽窄巷子", url="https://example.com/a", content="摘要", published_date=""):
    return {
        "title": title,
        "url": url,
        "content": content,
        "published_date": published_date,
    }


def _fake_citations(n=2):
    """合法 9 键 OnlineCitation 列表，供 fake provider 直接返回。"""
    return [
        {
            "title": f"标题{i}",
            "url": f"https://example{i}.com/a",
            "snippet": "摘要",
            "site_name": f"example{i}.com",
            "published_date": "",
            "retrieved_at": "2026-12-25T14:32:00",
            "credibility": "medium",
            "credibility_reason": "OTA/媒体/社区站点",
            "rule_matches": [],
        }
        for i in range(n)
    ]


class FakeProvider:
    """可注入 provider：记录调用次数，返回预置 citations 或抛预置异常。"""

    def __init__(self, results=None, error=None):
        self.calls = []
        self.results = list(results) if results is not None else []
        self.error = error

    def search(self, query, max_results=None):
        self.calls.append((query, max_results))
        if self.error is not None:
            raise self.error
        return list(self.results)


def _tavily_provider(monkeypatch, handler):
    """构造注入 MockTransport 的 TavilyProvider（假 Key + 无真实网络）。"""
    svc = _svc()
    _set_fake_key(monkeypatch)
    monkeypatch.setattr(_config(), "WEB_SEARCH_TIMEOUT_SECONDS", 1.0)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return svc, svc.TavilyProvider(client=client)


def _search_via_tavily(monkeypatch, results, *, query="宽窄巷子 门票", max_results=5):
    def handler(request):
        return httpx.Response(200, json={"results": results})

    svc, provider = _tavily_provider(monkeypatch, handler)
    return svc.search_with_cache(
        query, max_results=max_results, now=FIXED_NOW, provider=provider
    )


# ---------------------------------------------------------------------------
# 1. 规范化与 URL
# ---------------------------------------------------------------------------


def test_provider_request_contract(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    captured = {}

    def handler(request):
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["content_type"] = request.headers.get("content-type")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"results": []})

    provider = svc.TavilyProvider(
        client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    provider.search("宽窄巷子 门票", 5)

    assert captured["method"] == "POST"
    assert captured["url"].startswith("https://api.tavily.com")
    assert captured["url"].rstrip("/").endswith("/search")
    assert captured["auth"] == f"Bearer {FAKE_KEY}"
    assert captured["content_type"].startswith("application/json")
    assert captured["body"]["query"] == "宽窄巷子 门票"
    assert captured["body"]["search_depth"] == "basic"
    assert captured["body"]["max_results"] == 5
    assert captured["body"]["include_answer"] is False
    assert captured["body"]["include_raw_content"] is False


def test_citation_has_exactly_nine_keys(monkeypatch):
    resp = _search_via_tavily(
        monkeypatch, [_raw(title="宽窄巷子", published_date="2026-12-01")]
    )
    assert len(resp["citations"]) == 1
    c = resp["citations"][0]
    assert set(c.keys()) == CITATION_KEYS
    assert len(c) == 9


def test_citation_drops_invalid_urls(monkeypatch):
    results = [
        {"title": "缺url", "content": "无链接"},
        _raw(title="js", url="javascript:alert(1)"),
        _raw(title="data", url="data:text/html,<h1>x</h1>"),
        _raw(title="ftp", url="ftp://example.com/file"),
        _raw(title="ok", url="https://example.com/ok"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    assert [c["url"] for c in resp["citations"]] == ["https://example.com/ok"]


def test_citation_dedupes_urls_ignoring_fragment(monkeypatch):
    results = [
        _raw(title="首次", url="https://gs.ctrip.com/a?x=1"),
        _raw(title="第二次", url="https://gs.ctrip.com/a?x=1#section"),
        _raw(title="第三次", url="https://gs.ctrip.com/a?x=1#other"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    assert len(resp["citations"]) == 1
    assert resp["citations"][0]["title"] == "首次"
    assert resp["citations"][0]["url"] == "https://gs.ctrip.com/a?x=1"


def test_citation_respects_max_results(monkeypatch):
    results = [_raw(title=f"标题{i}", url=f"https://example.com/{i}") for i in range(5)]
    resp = _search_via_tavily(monkeypatch, results, max_results=2)
    assert len(resp["citations"]) == 2
    assert [c["url"] for c in resp["citations"]] == [
        "https://example.com/0",
        "https://example.com/1",
    ]


def test_citation_title_fallback_and_truncation(monkeypatch):
    results = [
        _raw(title="   ", url="https://example.com/path"),
        _raw(title="长" * 250, url="https://example.com/long"),
        _raw(title="  宽窄巷子  ", url="https://example.com/strip"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    citations = resp["citations"]
    assert len(citations) == 3
    # 空 title 用 host 兜底
    assert citations[0]["title"] == "example.com"
    # 超长 title 截断 ≤200
    assert len(citations[1]["title"]) <= 200
    assert citations[1]["title"].startswith("长")
    # title strip
    assert citations[2]["title"] == "宽窄巷子"


def test_citation_snippet_truncation(monkeypatch):
    results = [
        _raw(content="字" * 400, url="https://example.com/a"),
        _raw(content="  短摘要  ", url="https://example.com/b"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    assert len(resp["citations"][0]["snippet"]) <= 300
    assert resp["citations"][0]["snippet"].startswith("字")
    assert resp["citations"][1]["snippet"] == "短摘要"


def test_citation_published_date_valid_kept(monkeypatch):
    results = [
        _raw(url="https://example.com/a", published_date="2026-12-01"),
        _raw(url="https://example.com/b", published_date="2026-12-25T14:32:00"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    assert resp["citations"][0]["published_date"] == "2026-12-01"
    assert resp["citations"][1]["published_date"] == "2026-12-25T14:32:00"


@pytest.mark.parametrize(
    "bad_date",
    ["not-a-date", "2026-13-40", "12/25/2026", "2026-02-30"],
)
def test_citation_published_date_invalid_becomes_empty(monkeypatch, bad_date):
    resp = _search_via_tavily(monkeypatch, [_raw(published_date=bad_date)])
    assert resp["citations"][0]["published_date"] == ""


def test_citation_site_name_strips_www(monkeypatch):
    results = [
        _raw(url="https://www.xiaohongshu.com/explore/1"),
        _raw(url="https://gs.ctrip.com/a"),
        _raw(url="https://www.wlt.sc.gov.cn/a"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    names = [c["site_name"] for c in resp["citations"]]
    assert names == ["xiaohongshu.com", "gs.ctrip.com", "wlt.sc.gov.cn"]
    assert all(len(n) <= 100 and n for n in names)


def test_citation_retrieved_at_is_iso(monkeypatch):
    resp = _search_via_tavily(monkeypatch, [_raw()])
    assert resp["retrieved_at"] == FIXED_NOW.isoformat(timespec="seconds")
    citation_time = resp["citations"][0]["retrieved_at"]
    assert citation_time
    datetime.fromisoformat(citation_time)


def test_citation_rule_matches_present(monkeypatch):
    results = [
        _raw(url="https://example.com/a", content="免费开放 无需购票"),
        _raw(url="https://example.com/b", content="普通描述"),
    ]
    resp = _search_via_tavily(monkeypatch, results)
    first_matches = resp["citations"][0]["rule_matches"]
    assert isinstance(first_matches, list)
    assert any(
        m["dimension"] == "ticket_free" and m["value"] == "free" for m in first_matches
    )
    assert resp["citations"][1]["rule_matches"] == []


# ---------------------------------------------------------------------------
# 2. 可信度 credibility_for
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://wlt.sc.gov.cn/a",
        "https://www.wlt.sc.gov.cn/a",
        "https://www.example.gov/a",
    ],
)
def test_credibility_gov_high(url):
    svc = _svc()
    assert svc.credibility_for(url, "四川文旅", "") == ("high", "官方/政府域名")


@pytest.mark.parametrize(
    "marker",
    ["本文由AI生成", "内容由AI生成", "AI生成", "AI 生成"],
)
def test_credibility_ai_marker_low(marker):
    svc = _svc()
    assert svc.credibility_for(
        "https://gs.ctrip.com/a", f"{marker}：宽窄巷子", ""
    ) == ("low", "含 AI 生成标识")


def test_credibility_low_quality_domain():
    svc = _svc()
    assert svc.credibility_for("https://bk.taobao.com/k/x", "宽窄巷子", "") == (
        "low",
        "低质聚合站点",
    )


def test_credibility_default_medium():
    svc = _svc()
    assert svc.credibility_for("https://gs.ctrip.com/a", "宽窄巷子", "") == (
        "medium",
        "OTA/媒体/社区站点",
    )


def test_credibility_deterministic():
    svc = _svc()
    first = svc.credibility_for("https://gs.ctrip.com/a", "宽窄巷子", "摘要")
    second = svc.credibility_for("https://gs.ctrip.com/a", "宽窄巷子", "摘要")
    assert first == second


def test_credibility_gov_wins_over_ai_marker():
    svc = _svc()
    assert svc.credibility_for(
        "https://wlt.sc.gov.cn/a", "本文由AI生成：宽窄巷子", ""
    ) == ("high", "官方/政府域名")


# ---------------------------------------------------------------------------
# 3. 结论规则 extract_rule_matches
# ---------------------------------------------------------------------------


def test_rule_ticket_free():
    svc = _svc()
    matches = svc.extract_rule_matches("宽窄巷子", "免费开放 无需购票")
    assert matches == [
        {
            "dimension": "ticket_free",
            "dimension_label": "是否免费",
            "value": "free",
            "value_label": "免费",
        }
    ]


@pytest.mark.parametrize("snippet", ["门票 ¥60", "需购票"])
def test_rule_ticket_paid(snippet):
    svc = _svc()
    matches = svc.extract_rule_matches("宽窄巷子", snippet)
    assert len(matches) == 1
    assert matches[0]["dimension"] == "ticket_free"
    assert matches[0]["value"] == "paid"
    assert matches[0]["value_label"] == "收费"


def test_rule_ticket_ambiguous_no_match():
    svc = _svc()
    matches = svc.extract_rule_matches("宽窄巷子", "免费开放，园中园收费")
    assert all(m["dimension"] != "ticket_free" for m in matches)


def test_rule_level_4a():
    svc = _svc()
    matches = svc.extract_rule_matches("国家4A级旅游景区", "")
    assert matches == [
        {
            "dimension": "level",
            "dimension_label": "景区等级",
            "value": "4A",
            "value_label": "4A",
        }
    ]


def test_rule_level_multiple_no_match():
    svc = _svc()
    matches = svc.extract_rule_matches("3A级景区与4A级景区", "")
    assert all(m["dimension"] != "level" for m in matches)


def test_rule_match_shape_four_keys():
    import app.services.evidence as evidence

    svc = _svc()
    matches = svc.extract_rule_matches("国家4A级旅游景区", "免费开放")
    assert len(matches) == 2
    for m in matches:
        assert set(m.keys()) == RULE_MATCH_KEYS
        assert len(m) == 4
    ticket = next(m for m in matches if m["dimension"] == "ticket_free")
    level = next(m for m in matches if m["dimension"] == "level")
    assert ticket["dimension_label"] == evidence.DIMENSIONS["ticket_free"]["label"]
    assert ticket["value_label"] == evidence.DIMENSIONS["ticket_free"]["values"]["free"]
    assert level["dimension_label"] == evidence.DIMENSIONS["level"]["label"]
    assert level["value_label"] == evidence.DIMENSIONS["level"]["values"]["4A"]


def test_rule_no_match_returns_empty_list():
    svc = _svc()
    assert svc.extract_rule_matches("成都旅游攻略", "适合周末出行") == []


def test_rule_order_ticket_then_level():
    svc = _svc()
    matches = svc.extract_rule_matches("国家4A级旅游景区", "免费开放 无需购票")
    assert [m["dimension"] for m in matches] == ["ticket_free", "level"]


# ---------------------------------------------------------------------------
# 4. 缓存与刷新
# ---------------------------------------------------------------------------


def test_cache_first_then_hit_within_ttl(monkeypatch):
    svc = _svc()
    config = _config()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=_fake_citations(2))
    ttl = config.WEB_SEARCH_CACHE_TTL_SECONDS

    r1 = svc.search_with_cache("宽窄巷子 门票", max_results=5, now=FIXED_NOW, provider=fake)
    assert r1["ok"] is True
    assert r1["from_cache"] is False
    assert r1["retrieved_at"] == FIXED_NOW.isoformat(timespec="seconds")
    assert r1["expires_at"] == (FIXED_NOW + timedelta(seconds=ttl)).isoformat(
        timespec="seconds"
    )
    assert len(fake.calls) == 1

    r2 = svc.search_with_cache(
        "宽窄巷子 门票",
        max_results=5,
        now=FIXED_NOW + timedelta(minutes=5),
        provider=fake,
    )
    assert r2["ok"] is True
    assert r2["from_cache"] is True
    assert r2["retrieved_at"] == r1["retrieved_at"]
    assert r2["expires_at"] == r1["expires_at"]
    assert r2["citations"] == r1["citations"]
    assert len(fake.calls) == 1


def test_cache_expired_refetches(monkeypatch):
    svc = _svc()
    config = _config()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=_fake_citations(1))
    ttl = config.WEB_SEARCH_CACHE_TTL_SECONDS

    svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    assert len(fake.calls) == 1

    later = FIXED_NOW + timedelta(seconds=ttl + 1)
    r2 = svc.search_with_cache("宽窄巷子 门票", now=later, provider=fake)
    assert len(fake.calls) == 2
    assert r2["from_cache"] is False
    assert r2["retrieved_at"] == later.isoformat(timespec="seconds")


def test_cache_force_refresh(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=_fake_citations(1))

    svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    r2 = svc.search_with_cache(
        "宽窄巷子 门票",
        force_refresh=True,
        now=FIXED_NOW + timedelta(minutes=1),
        provider=fake,
    )
    assert len(fake.calls) == 2
    assert r2["from_cache"] is False


def test_cache_success_zero_results_cached(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=[])

    r1 = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    assert r1["ok"] is True
    assert r1["citations"] == []
    assert r1["degraded"] is None
    assert r1["from_cache"] is False

    r2 = svc.search_with_cache(
        "宽窄巷子 门票", now=FIXED_NOW + timedelta(minutes=1), provider=fake
    )
    assert r2["ok"] is True
    assert r2["citations"] == []
    assert r2["degraded"] is None
    assert r2["from_cache"] is True
    assert len(fake.calls) == 1


def test_clear_search_cache(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=_fake_citations(1))

    svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    assert len(fake.calls) == 1
    svc.clear_search_cache()
    svc.search_with_cache(
        "宽窄巷子 门票", now=FIXED_NOW + timedelta(minutes=1), provider=fake
    )
    assert len(fake.calls) == 2


# ---------------------------------------------------------------------------
# 5. 降级与重试
# ---------------------------------------------------------------------------


def test_degraded_not_configured_no_network(monkeypatch):
    svc = _svc()
    config = _config()
    monkeypatch.setattr(config, "TAVILY_API_KEY", "")

    provider_events = []

    class SpyProvider:
        def __init__(self, *args, **kwargs):
            provider_events.append(("init", args, kwargs))

        def search(self, *args, **kwargs):
            provider_events.append(("search", args, kwargs))
            return []

    httpx_events = []
    real_client = httpx.Client

    def spy_client(*args, **kwargs):
        httpx_events.append((args, kwargs))
        return real_client(*args, **kwargs)

    monkeypatch.setattr(svc, "TavilyProvider", SpyProvider)
    monkeypatch.setattr(httpx, "Client", spy_client)

    resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW)
    assert resp["ok"] is False
    assert resp["degraded"]["code"] == "not_configured"
    assert resp["citations"] == []
    assert resp["retrieved_at"] is None
    assert resp["expires_at"] is None
    assert resp["from_cache"] is False
    assert provider_events == []
    assert httpx_events == []


@pytest.mark.parametrize(
    "code", ["timeout", "rate_limited", "upstream_error", "invalid_response"]
)
def test_degraded_provider_codes(monkeypatch, code):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(error=svc.UpstreamError(code))

    resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    assert resp["ok"] is False
    assert resp["degraded"]["code"] == code
    assert resp["citations"] == []
    assert resp["from_cache"] is False
    assert resp["retrieved_at"] is None
    assert resp["expires_at"] is None
    assert len(fake.calls) >= 1


@pytest.mark.parametrize(
    "code", ["not_configured", "timeout", "rate_limited", "upstream_error", "invalid_response"]
)
def test_degraded_message_chinese_fixed(monkeypatch, code):
    svc = _svc()
    if code == "not_configured":
        monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
        resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW)
    else:
        _set_fake_key(monkeypatch)
        fake = FakeProvider(error=svc.UpstreamError(code))
        resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    assert resp["degraded"]["code"] in DEGRADED_CODES
    message = resp["degraded"]["message"]
    assert isinstance(message, str) and message.strip()
    assert re.search(r"[\u4e00-\u9fff]", message)
    assert "http" not in message.lower()
    assert FAKE_KEY not in message
    assert UPSTREAM_MARKER not in message


@pytest.mark.parametrize(
    "kind,expected_code",
    [
        ("timeout", "timeout"),
        ("429", "rate_limited"),
        ("500", "upstream_error"),
    ],
)
def test_provider_retries_once_then_degrades(monkeypatch, kind, expected_code):
    svc = _svc()
    attempts = []

    def handler(request):
        attempts.append(1)
        if kind == "timeout":
            raise httpx.ReadTimeout("upstream timeout", request=request)
        if kind == "429":
            return httpx.Response(429, text="rate limited")
        return httpx.Response(500, text="server error")

    _, provider = _tavily_provider(monkeypatch, handler)
    with pytest.raises(svc.UpstreamError) as excinfo:
        provider.search("宽窄巷子 门票", 5)
    assert excinfo.value.code == expected_code
    assert len(attempts) == 2


def test_provider_401_no_retry(monkeypatch):
    svc = _svc()
    attempts = []

    def handler(request):
        attempts.append(1)
        return httpx.Response(401, text="unauthorized")

    _, provider = _tavily_provider(monkeypatch, handler)
    with pytest.raises(svc.UpstreamError) as excinfo:
        provider.search("宽窄巷子 门票", 5)
    assert excinfo.value.code == "upstream_error"
    assert len(attempts) == 1


def test_provider_retry_then_success(monkeypatch):
    attempts = []

    def handler(request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, text="rate limited")
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "恢复",
                        "url": "https://example.com/ok",
                        "content": "摘要",
                        "published_date": "",
                    }
                ]
            },
        )

    _, provider = _tavily_provider(monkeypatch, handler)
    citations = provider.search("宽窄巷子 门票", 5)
    assert len(attempts) == 2
    assert len(citations) == 1
    assert citations[0]["url"] == "https://example.com/ok"


@pytest.mark.parametrize(
    "payload_kind", ["non_json", "missing_results", "results_not_list"]
)
def test_provider_invalid_response(monkeypatch, payload_kind):
    svc = _svc()
    attempts = []

    def handler(request):
        attempts.append(1)
        if payload_kind == "non_json":
            return httpx.Response(200, text="<html>oops</html>")
        if payload_kind == "missing_results":
            return httpx.Response(200, json={"answer": "no results key"})
        return httpx.Response(200, json={"results": {"bad": "shape"}})

    _, provider = _tavily_provider(monkeypatch, handler)
    with pytest.raises(svc.UpstreamError) as excinfo:
        provider.search("宽窄巷子 门票", 5)
    assert excinfo.value.code == "invalid_response"
    assert len(attempts) == 1


def test_failure_not_cached(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)

    class FlakyProvider:
        def __init__(self):
            self.calls = 0

        def search(self, query, max_results=None):
            self.calls += 1
            if self.calls == 1:
                raise svc.UpstreamError("timeout")
            return _fake_citations(1)

    provider = FlakyProvider()
    r1 = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=provider)
    assert r1["ok"] is False
    r2 = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=provider)
    assert r2["ok"] is True
    assert r2["from_cache"] is False
    assert provider.calls == 2
    assert r2["retrieved_at"] == FIXED_NOW.isoformat(timespec="seconds")


def test_failure_does_not_overwrite_valid_cache(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake_ok = FakeProvider(results=_fake_citations(1))
    fake_err = FakeProvider(error=svc.UpstreamError("upstream_error"))

    r1 = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake_ok)
    assert r1["ok"] is True

    r2 = svc.search_with_cache(
        "宽窄巷子 门票",
        force_refresh=True,
        now=FIXED_NOW + timedelta(minutes=1),
        provider=fake_err,
    )
    assert r2["ok"] is False

    r3 = svc.search_with_cache(
        "宽窄巷子 门票",
        now=FIXED_NOW + timedelta(minutes=2),
        provider=fake_err,
    )
    assert r3["ok"] is True
    assert r3["from_cache"] is True
    assert r3["retrieved_at"] == r1["retrieved_at"]
    assert r3["citations"] == r1["citations"]


# ---------------------------------------------------------------------------
# 6. 密钥零泄漏
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "scenario",
    ["success", "timeout", "rate_limited", "upstream_error", "unauthorized", "invalid_response"],
)
def test_secret_never_leaks(monkeypatch, caplog, scenario):
    svc = _svc()
    _set_fake_key(monkeypatch)

    def handler(request):
        if scenario == "success":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "标题",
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
            return httpx.Response(429, text=f"too many {FAKE_KEY} {UPSTREAM_MARKER}")
        if scenario == "upstream_error":
            return httpx.Response(500, text=f"server error {FAKE_KEY} {UPSTREAM_MARKER}")
        if scenario == "unauthorized":
            return httpx.Response(401, text=f"unauthorized {FAKE_KEY} {UPSTREAM_MARKER}")
        return httpx.Response(
            200, text=f"<html>not json {FAKE_KEY} {UPSTREAM_MARKER}</html>"
        )

    provider = svc.TavilyProvider(
        client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    with caplog.at_level(logging.DEBUG):
        resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=provider)

    serialized = json.dumps(resp, ensure_ascii=False)
    combined = serialized + "\n" + caplog.text
    assert FAKE_KEY not in combined
    assert UPSTREAM_MARKER not in combined


def test_upstream_error_message_no_secret(monkeypatch):
    svc = _svc()

    def handler(request):
        return httpx.Response(
            500, text=f"boom {FAKE_KEY} {UPSTREAM_MARKER}"
        )

    _, provider = _tavily_provider(monkeypatch, handler)
    with pytest.raises(svc.UpstreamError) as excinfo:
        provider.search("宽窄巷子 门票", 5)
    text = f"{excinfo.value!s} {excinfo.value!r}"
    assert FAKE_KEY not in text
    assert UPSTREAM_MARKER not in text
    assert excinfo.value.code == "upstream_error"


# ---------------------------------------------------------------------------
# 7. SearchResponse 形状（恰 7 键）
# ---------------------------------------------------------------------------


def test_success_response_shape_7_keys(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=_fake_citations(1))
    resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW, provider=fake)
    assert resp["ok"] is True
    assert set(resp.keys()) == SEARCH_RESPONSE_KEYS
    assert len(resp) == 7


def test_degraded_response_shape_7_keys(monkeypatch):
    svc = _svc()
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
    resp = svc.search_with_cache("宽窄巷子 门票", now=FIXED_NOW)
    assert resp["ok"] is False
    assert set(resp.keys()) == SEARCH_RESPONSE_KEYS
    assert len(resp) == 7
    assert set(resp["degraded"].keys()) == {"code", "message"}


# ---------------------------------------------------------------------------
# 8. 输入辅助（query 校验 / can_use_search）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("query", ["", "   ", "\t\n  "])
def test_empty_query_raises_value_error(monkeypatch, query):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=[])
    with pytest.raises(ValueError):
        svc.search_with_cache(query, now=FIXED_NOW, provider=fake)


def test_overlong_query_raises_value_error(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=[])
    with pytest.raises(ValueError):
        svc.search_with_cache("字" * 201, now=FIXED_NOW, provider=fake)


def test_query_max_length_200_allowed(monkeypatch):
    svc = _svc()
    _set_fake_key(monkeypatch)
    fake = FakeProvider(results=[])
    resp = svc.search_with_cache("字" * 200, now=FIXED_NOW, provider=fake)
    assert resp["ok"] is True
    assert len(fake.calls) == 1


@pytest.mark.parametrize("key_value", ["", "   "])
def test_can_use_search_false_without_key(monkeypatch, key_value):
    svc = _svc()
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", key_value)
    assert svc.can_use_search() is False


def test_can_use_search_true_with_fake_key(monkeypatch):
    svc = _svc()
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", FAKE_KEY)
    assert svc.can_use_search() is True


# ---------------------------------------------------------------------------
# 9. R1 返工：PAID_RE 收窄（不误判「不收费/未收费/停车收费/园内交通收费」）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("snippet", ["不收费", "未收费", "停车收费"])
def test_rule_ticket_non_charge_phrases_no_match(snippet):
    svc = _svc()
    matches = svc.extract_rule_matches("宽窄巷子", snippet)
    assert all(m["dimension"] != "ticket_free" for m in matches)


def test_rule_ticket_free_with_transport_fee_still_free():
    svc = _svc()
    matches = svc.extract_rule_matches("宽窄巷子", "免费开放，园内交通收费")
    assert matches == [
        {
            "dimension": "ticket_free",
            "dimension_label": "是否免费",
            "value": "free",
            "value_label": "免费",
        }
    ]


def test_rule_ticket_park_inner_charge_paid():
    svc = _svc()
    matches = svc.extract_rule_matches("宽窄巷子", "园中园收费")
    assert matches == [
        {
            "dimension": "ticket_free",
            "dimension_label": "是否免费",
            "value": "paid",
            "value_label": "收费",
        }
    ]


def test_citation_retrieved_at_matches_response(monkeypatch):
    resp = _search_via_tavily(monkeypatch, [_raw()])
    assert resp["citations"][0]["retrieved_at"] == resp["retrieved_at"]
    assert resp["retrieved_at"] == FIXED_NOW.isoformat(timespec="seconds")
