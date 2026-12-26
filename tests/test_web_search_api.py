#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""008 T008：搜索/保存 API 与在线导入服务测试先行（`tests/test_web_search_api.py`）。

设计约定（与 D06 任务书一致）：
- `app/services/web_search.py` 的 `online_import` 与两端点尚未实现：
  服务模块统一经 ``_svc()`` 延迟导入；路由经 ``from app.main import app``。
  当前阶段应 collect 成功、运行全部 failed（ModuleNotFoundError / 404 / 断言失败）。
- 函数名前缀：``test_service_online_import_*`` / ``test_api_search_*`` /
  ``test_api_online_import_*``，便于 ``-k`` 分组。
- 零真实网络 / 零真实 LLM / 零真实 ``data/wtt.db``（库走 ``tmp_db``）。
- 假 Key 只用纯文本字面量 ``FAKE_KEY``（与 tests/test_web_search.py 同一假 Key），
  不读取、不打印 ``.env`` 或任何真实 Key。
"""
import sqlite3
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core.ratelimit import SlidingWindowLimiter
from app.main import app
from app.services import cities as cities_svc
from app.services import evidence as evidence_svc

# 假 Key（仅测试用；文件内不含任何其他 key 串）
FAKE_KEY = "tvly-TEST-SECRET-123"

# 测试假密码（普通 ASCII 字面串，拼接避免任何占位符替换）
TEST_PASSWORD = "test" + "-" + "pass" + "-" + "1234"


def _login_test_user(client, email="online-import@example.test"):
    """注册并登录测试用户（register 已自动种下登录 cookie）。"""
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert r.status_code == 200, r.text
    return r.json()["user"]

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
SEARCH_RESPONSE_KEYS = {
    "ok",
    "query",
    "from_cache",
    "retrieved_at",
    "expires_at",
    "citations",
    "degraded",
}
ONLINE_IMPORT_RESULT_KEYS = {
    "ok",
    "count",
    "inserted",
    "updated",
    "unchanged",
    "skipped_unmatched",
    "errors",
}
VALIDATION_CODES = {
    "invalid_body",
    "missing_field",
    "invalid_url",
    "invalid_time",
    "out_of_range",
    "too_many_citations",
    "empty_citations",
}


# ---------------------------------------------------------------------------
# 延迟导入与公共辅助
# ---------------------------------------------------------------------------


def _svc():
    """延迟导入被测服务模块（模块不存在时 collect 仍成功）。"""
    import importlib

    return importlib.import_module("app.services.web_search")


def _config():
    import app.core.config as config

    return config


def _module_limiters():
    """扫描 evidence 路由模块中已存在的 SlidingWindowLimiter 实例。"""
    import app.routers.evidence as ev

    found = []

    def walk(obj, depth=0):
        if depth > 3:
            return
        if isinstance(obj, SlidingWindowLimiter):
            found.append(obj)
        elif isinstance(obj, dict):
            for val in obj.values():
                walk(val, depth + 1)
        elif isinstance(obj, (list, tuple)):
            for val in obj:
                walk(val, depth + 1)

    for val in vars(ev).values():
        walk(val)
    return found


def _clear_router_limiters():
    """清空路由限流器计数（容错，便于红灯阶段收集）。"""
    try:
        limiters = _module_limiters()
    except Exception:
        return
    for lim in limiters:
        try:
            lim._hits.clear()
        except Exception:
            pass


def _reset_router_limiters():
    """尝试调用路由暴露的重置函数（若实现提供），并清空已有计数。"""
    try:
        import app.routers.evidence as ev
    except Exception:
        return
    for name in (
        "reset_web_search_limiters",
        "reset_search_limiters",
        "reset_rate_limiters",
        "clear_search_rate_limits",
    ):
        fn = getattr(ev, name, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
    _clear_router_limiters()


@pytest.fixture(autouse=True)
def _clean_web_search_state():
    """每个测试前后清空搜索缓存与路由限流计数（红灯阶段容错）。"""
    try:
        _svc().clear_search_cache()
    except Exception:
        pass
    _reset_router_limiters()
    yield
    try:
        _svc().clear_search_cache()
    except Exception:
        pass
    _reset_router_limiters()


@pytest.fixture()
def client(tmp_db):
    with TestClient(app) as c:
        yield c


def _table_count(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 在线导入输入 / 结果辅助
# ---------------------------------------------------------------------------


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


def _assert_result_shape(result):
    assert set(result.keys()) == ONLINE_IMPORT_RESULT_KEYS
    assert len(result) == 7
    assert isinstance(result["ok"], bool)
    for key in ("count", "inserted", "updated", "unchanged", "skipped_unmatched"):
        assert isinstance(result[key], int), f"{key} 应为 int"
    assert isinstance(result["errors"], list)
    assert result["count"] == result["inserted"] + result["updated"] + result["unchanged"]


def _assert_validation_failure(result, expected_codes):
    _assert_result_shape(result)
    assert result["ok"] is False
    errors = result["errors"]
    assert isinstance(errors, list) and errors
    for err in errors:
        assert isinstance(err, dict)
        assert err.get("code") in VALIDATION_CODES, f"未知错误码: {err}"
        assert err.get("message")
        assert "field" in err
    codes = {e["code"] for e in errors}
    if isinstance(expected_codes, str):
        expected_codes = (expected_codes,)
    assert codes & set(expected_codes), f"期望错误码 {expected_codes}，实际 {codes}"
    assert result["inserted"] == 0
    assert result["updated"] == 0
    assert result["unchanged"] == 0


def _assert_http_400_with_detail(resp, expected_code=None):
    assert resp.status_code == 400, (
        f"期望 400，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert "detail" in body and body["detail"] not in (None, "", [])
    detail = body["detail"]
    if isinstance(detail, list):
        for err in detail:
            if isinstance(err, dict):
                assert err.get("code") in VALIDATION_CODES, f"未知错误码: {err}"
        codes = {e.get("code") for e in detail if isinstance(e, dict)}
        if expected_code is not None:
            assert expected_code in codes, f"期望错误码 {expected_code}，实际 {codes}"
        else:
            assert codes & VALIDATION_CODES
    else:
        assert isinstance(detail, str) and detail.strip()


def _bad_import_cases():
    """返回 (city, name, citations, expected_code_or_tuple) 参数化用例。"""
    def one(**overrides):
        return [_input_citation(**overrides)]

    too_many = [
        _input_citation(url=f"https://example.com/{i}") for i in range(11)
    ]
    return [
        pytest.param("", "宽窄巷子", one(), "missing_field", id="missing_city"),
        pytest.param("成都", "", one(), "missing_field", id="missing_name"),
        pytest.param("成都", "宽窄巷子", [], "empty_citations", id="empty_citations"),
        pytest.param(
            "成都", "宽窄巷子", too_many, "too_many_citations",
            id="too_many_citations",
        ),
        pytest.param(
            "成都", "宽窄巷子",
            one(url="ftp://example.com/a"), "invalid_url",
            id="bad_url_scheme",
        ),
        pytest.param(
            "成都", "宽窄巷子",
            one(url="javascript:alert(1)"), "invalid_url",
            id="bad_url_js",
        ),
        pytest.param(
            "成都", "宽窄巷子",
            one(url="https://example.com/" + "a" * 600),
            ("invalid_url", "out_of_range"),
            id="url_too_long",
        ),
        pytest.param(
            "成都", "宽窄巷子",
            one(published_date="not-a-date"), "invalid_time",
            id="bad_published_date",
        ),
        pytest.param(
            "成都", "宽窄巷子",
            one(retrieved_at="2026-13-40T99:00:00"), "invalid_time",
            id="bad_retrieved_at",
        ),
        pytest.param(
            "城" * 31, "宽窄巷子", one(), "out_of_range", id="city_too_long"
        ),
        pytest.param(
            "成都", "名" * 101, one(), "out_of_range", id="name_too_long"
        ),
        pytest.param(
            "成都", "宽窄巷子", one(title="题" * 201), "out_of_range",
            id="title_too_long",
        ),
        pytest.param(
            "成都", "宽窄巷子", one(snippet="摘" * 301), "out_of_range",
            id="snippet_too_long",
        ),
        pytest.param(
            "成都", "宽窄巷子", one(site_name="站" * 101), "out_of_range",
            id="site_name_too_long",
        ),
    ]


# ---------------------------------------------------------------------------
# 1. 服务级：web_search.online_import
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "city,name,citations,expected_code", _bad_import_cases()
)
def test_service_online_import_validation_errors(
    tmp_db, city, name, citations, expected_code
):
    svc = _svc()
    result = svc.online_import(city, name, citations)
    _assert_validation_failure(result, expected_code)
    assert evidence_svc.query_evidence() == []


def test_service_online_import_ignores_client_credibility_and_rule_matches(tmp_db):
    svc = _svc()
    gov = _input_citation(
        title="宽窄巷子免费开放",
        url="https://wlt.sc.gov.cn/a",
        snippet="宽窄巷子免费开放，无需购票",
        site_name="wlt.sc.gov.cn",
        published_date="2026-12-01",
    )
    gov["credibility"] = "low"
    gov["credibility_reason"] = "客户端伪造"
    gov["rule_matches"] = [
        {
            "dimension": "level",
            "dimension_label": "景区等级",
            "value": "5A",
            "value_label": "5A",
        }
    ]
    gov["dimension"] = "level"
    gov["value"] = "5A"

    paid = _input_citation(
        title="宽窄巷子门票价格",
        url="https://gs.ctrip.com/paid",
        snippet="门票 ¥60，需要购票",
        site_name="gs.ctrip.com",
    )
    paid["credibility"] = "high"
    paid["rule_matches"] = []

    result = svc.online_import("成都", "宽窄巷子", [gov, paid])
    _assert_result_shape(result)
    assert result["ok"] is True
    assert result["count"] == 2

    records = evidence_svc.query_evidence(city="成都", name="宽窄巷子")
    by_url = {r["source_url"]: r for r in records}
    assert set(by_url.keys()) == {
        "https://wlt.sc.gov.cn/a",
        "https://gs.ctrip.com/paid",
    }
    assert by_url["https://wlt.sc.gov.cn/a"]["dimension"] == "ticket_free"
    assert by_url["https://wlt.sc.gov.cn/a"]["value"] == "free"
    assert by_url["https://wlt.sc.gov.cn/a"]["credibility"] == "high"
    assert by_url["https://gs.ctrip.com/paid"]["dimension"] == "ticket_free"
    assert by_url["https://gs.ctrip.com/paid"]["value"] == "paid"
    assert by_url["https://gs.ctrip.com/paid"]["credibility"] == "medium"
    assert all(r["dimension"] != "level" for r in records)


def test_service_online_import_maps_evidence_fields_published(tmp_db):
    svc = _svc()
    long_snippet = "免费开放 " + "摘" * 250
    citation = _input_citation(
        title="宽窄巷子",
        url="https://wlt.sc.gov.cn/a",
        snippet=long_snippet,
        site_name="wlt.sc.gov.cn",
        published_date="2026-12-01",
        retrieved_at="2026-12-25T14:32:00",
    )
    result = svc.online_import("成都", "宽窄巷子", [citation])
    _assert_result_shape(result)
    assert result["ok"] is True
    assert result["count"] == 1

    records = evidence_svc.query_evidence(city="成都", name="宽窄巷子")
    assert len(records) == 1
    rec = records[0]
    assert rec["source_kind"] == "web"
    assert rec["is_demo"] is False
    assert rec["evidence_type"] == "objective"
    assert rec["source_name"] == "wlt.sc.gov.cn"
    assert rec["source_url"] == "https://wlt.sc.gov.cn/a"
    assert rec["source_ref"] == ""
    assert len(rec["summary"]) <= 200
    assert rec["summary"].startswith("免费开放")
    assert rec["evidence_time"] == "2026-12-01"
    assert rec["time_basis"] == "published"
    assert rec["credibility"] == "high"
    assert rec["dimension"] == "ticket_free"
    assert rec["value"] == "free"


def test_service_online_import_maps_evidence_fields_collected(tmp_db):
    svc = _svc()
    citation = _input_citation(
        title="宽窄巷子",
        url="https://example.com/a",
        snippet="宽窄巷子免费开放",
        site_name="example.com",
        published_date="",
        retrieved_at="2026-12-25T14:32:00",
    )
    result = svc.online_import("成都", "宽窄巷子", [citation])
    _assert_result_shape(result)
    assert result["ok"] is True

    records = evidence_svc.query_evidence(city="成都", name="宽窄巷子")
    assert len(records) == 1
    rec = records[0]
    assert rec["time_basis"] == "collected"
    assert isinstance(rec["evidence_time"], str) and rec["evidence_time"].strip()
    datetime.fromisoformat(rec["evidence_time"])
    assert rec["credibility"] == "medium"
    assert rec["source_kind"] == "web"
    assert rec["is_demo"] is False
    assert rec["evidence_type"] == "objective"


def test_service_online_import_skipped_unmatched_not_persisted(tmp_db):
    svc = _svc()
    matched = _input_citation(
        title="宽窄巷子免费开放",
        url="https://example.com/matched",
        snippet="宽窄巷子免费开放，无需购票",
        site_name="example.com",
    )
    unmatched = _input_citation(
        title="成都旅游攻略",
        url="https://example.com/unmatched",
        snippet="适合周末出行",
        site_name="example.com",
    )
    result = svc.online_import("成都", "宽窄巷子", [matched, unmatched])
    _assert_result_shape(result)
    assert result["ok"] is True
    assert result["skipped_unmatched"] == 1
    assert result["count"] == 1

    records = evidence_svc.query_evidence(city="成都", name="宽窄巷子")
    assert len(records) == 1
    assert records[0]["source_url"] == "https://example.com/matched"


def test_service_online_import_persists_visible_in_query_and_cross_checks(tmp_db):
    svc = _svc()
    citation = _input_citation(
        title="宽窄巷子免费开放",
        url="https://wlt.sc.gov.cn/a",
        snippet="宽窄巷子免费开放，无需购票",
        site_name="wlt.sc.gov.cn",
        published_date="2026-12-01",
    )
    result = svc.online_import("成都", "宽窄巷子", [citation])
    _assert_result_shape(result)
    assert result["ok"] is True

    records = evidence_svc.query_evidence(
        city="成都", name="宽窄巷子", dimension="ticket_free"
    )
    assert len(records) == 1
    assert records[0]["source_url"] == "https://wlt.sc.gov.cn/a"

    cross = evidence_svc.build_cross_checks(city="成都", name="宽窄巷子")
    assert cross["ok"] is True
    group = next(
        g for g in cross["groups"] if g["dimension"] == "ticket_free"
    )
    assert group["record_count"] == 1
    assert len(group["citations"]) == 1
    assert group["citations"][0]["source_kind"] == "web"
    assert group["citations"][0]["source_url"] == "https://wlt.sc.gov.cn/a"


def test_service_online_import_repeat_save_all_unchanged(tmp_db):
    svc = _svc()
    citations = [
        _input_citation(
            title="宽窄巷子免费开放",
            url="https://example.com/free",
            snippet="宽窄巷子免费开放",
            site_name="example.com",
        ),
        _input_citation(
            title="国家4A级旅游景区",
            url="https://example.com/level",
            snippet="国家4A级旅游景区",
            site_name="example.com",
        ),
    ]
    first = svc.online_import("成都", "宽窄巷子", citations)
    _assert_result_shape(first)
    assert first["ok"] is True
    assert first["inserted"] == 2
    assert first["count"] == 2

    second = svc.online_import("成都", "宽窄巷子", citations)
    _assert_result_shape(second)
    assert second["ok"] is True
    assert second["inserted"] == 0
    assert second["updated"] == 0
    assert second["unchanged"] == 2
    assert second["count"] == 2
    assert len(evidence_svc.query_evidence(city="成都", name="宽窄巷子")) == 2


def test_service_online_import_conflict_keeps_both_sides(tmp_db):
    svc = _svc()
    free = _input_citation(
        title="宽窄巷子免费开放",
        url="https://a.example.com/free",
        snippet="宽窄巷子免费开放，无需购票",
        site_name="a.example.com",
    )
    paid = _input_citation(
        title="宽窄巷子门票价格",
        url="https://b.example.com/paid",
        snippet="门票 ¥60，需要购票",
        site_name="b.example.com",
    )
    result = svc.online_import("成都", "宽窄巷子", [free, paid])
    _assert_result_shape(result)
    assert result["ok"] is True
    assert result["count"] == 2

    cross = evidence_svc.build_cross_checks(
        city="成都", name="宽窄巷子", dimension="ticket_free"
    )
    assert cross["ok"] is True
    assert cross["groups"]
    group = cross["groups"][0]
    assert group["status"] == "conflicting"
    urls = {c["source_url"] for c in group["citations"]}
    assert urls == {
        "https://a.example.com/free",
        "https://b.example.com/paid",
    }
    assert {c["value"] for c in group["citations"]} == {"free", "paid"}


def test_service_online_import_does_not_change_cities_or_attractions(
    tmp_db, seed_beijing
):
    svc = _svc()
    cities_svc.invalidate()
    before_cities = list(cities_svc.city_names())
    before_attractions = _table_count(tmp_db, "attractions")

    result = svc.online_import(
        "成都", "宽窄巷子", [_input_citation(url="https://example.com/a")]
    )
    _assert_result_shape(result)
    assert result["ok"] is True

    cities_svc.invalidate()
    assert list(cities_svc.city_names()) == before_cities
    assert _table_count(tmp_db, "attractions") == before_attractions


# ---------------------------------------------------------------------------
# 2. API 级：GET /api/evidence/search
# ---------------------------------------------------------------------------


class _FakeProvider:
    """可注入 provider：记录调用次数并返回预置 9 键 citations。"""

    def __init__(self, results=None):
        self.calls = []
        self.results = list(results) if results is not None else []

    def search(self, query, max_results=None):
        self.calls.append((query, max_results))
        return list(self.results)


def _search_citation(i=0, **overrides):
    citation = {
        "title": f"宽窄巷子标题{i}",
        "url": f"https://example{i}.com/a",
        "snippet": "宽窄巷子免费开放",
        "site_name": f"example{i}.com",
        "published_date": "",
        "retrieved_at": "2026-12-25T14:32:00",
        "credibility": "medium",
        "credibility_reason": "OTA/媒体/社区站点",
        "rule_matches": [
            {
                "dimension": "ticket_free",
                "dimension_label": "是否免费",
                "value": "free",
                "value_label": "免费",
            }
        ],
    }
    citation.update(overrides)
    return citation


def _install_fake_provider(monkeypatch, results):
    """假 Key + 替换 TavilyProvider，保证端点经 search_with_cache 走内存缓存。"""
    svc = _svc()
    config = _config()
    monkeypatch.setattr(config, "TAVILY_API_KEY", FAKE_KEY)
    monkeypatch.setattr(config, "TAVILY_BASE_URL", "https://api.tavily.com")
    fake = _FakeProvider(results)
    monkeypatch.setattr(svc, "TavilyProvider", lambda *a, **k: fake)
    return fake


def _set_anon_rate_limit(monkeypatch, limit):
    """把匿名限流阈值改为 limit 并重置路由限流器。"""
    config = _config()
    monkeypatch.setattr(config, "WEB_SEARCH_RATE_ANON_PER_MIN", limit)
    _reset_router_limiters()
    for lim in _module_limiters():
        try:
            lim._hits.clear()
        except Exception:
            pass
        monkeypatch.setattr(lim, "max_events", limit)


@pytest.mark.parametrize(
    "params",
    [
        pytest.param({"q": ""}, id="empty_q"),
        pytest.param({"q": "   "}, id="blank_q"),
        pytest.param({"q": "字" * 201}, id="q_201_chars"),
        pytest.param({"q": "宽窄巷子", "max_results": "0"}, id="max_results_0"),
        pytest.param({"q": "宽窄巷子", "max_results": "11"}, id="max_results_11"),
        pytest.param({"q": "宽窄巷子", "max_results": "abc"}, id="max_results_abc"),
        pytest.param({"q": "宽窄巷子", "refresh": "yes"}, id="refresh_yes"),
    ],
)
def test_api_search_invalid_params_return_400(client, monkeypatch, params):
    # 即使参数校验有漏，也不允许发真实网络请求
    monkeypatch.setattr(_config(), "TAVILY_API_KEY", "")
    resp = client.get("/api/evidence/search", params=params)
    assert resp.status_code == 400, (
        f"params={params!r} 期望 400，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert "detail" in body and body["detail"]


def test_api_search_success_shape_and_cache(client, monkeypatch):
    fake = _install_fake_provider(
        monkeypatch, [_search_citation(0), _search_citation(1)]
    )

    resp1 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp1.status_code == 200, resp1.text
    body1 = resp1.json()
    assert set(body1.keys()) == SEARCH_RESPONSE_KEYS
    assert len(body1) == 7
    assert body1["ok"] is True
    assert body1["from_cache"] is False
    assert body1["degraded"] is None
    assert isinstance(body1["citations"], list)
    assert len(body1["citations"]) == 2
    for citation in body1["citations"]:
        assert set(citation.keys()) == CITATION_KEYS
        assert len(citation) == 9
    assert len(fake.calls) == 1

    resp2 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    assert body2["ok"] is True
    assert body2["from_cache"] is True
    assert body2["citations"] == body1["citations"]
    assert len(fake.calls) == 1


def test_api_search_refresh_bypasses_cache(client, monkeypatch):
    fake = _install_fake_provider(monkeypatch, [_search_citation(0)])

    resp1 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp1.status_code == 200, resp1.text
    assert resp1.json()["from_cache"] is False

    resp2 = client.get(
        "/api/evidence/search", params={"q": "宽窄巷子 门票", "refresh": "1"}
    )
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    assert body2["ok"] is True
    assert body2["from_cache"] is False
    assert len(fake.calls) == 2


def test_api_search_without_key_degrades_200(client, monkeypatch):
    config = _config()
    monkeypatch.setattr(config, "TAVILY_API_KEY", "")
    svc = _svc()
    constructed = []

    def spy(*args, **kwargs):
        constructed.append((args, kwargs))
        raise AssertionError("未配置 Key 不应构造 provider")

    monkeypatch.setattr(svc, "TavilyProvider", spy, raising=False)

    resp = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == SEARCH_RESPONSE_KEYS
    assert body["ok"] is False
    assert body["degraded"]["code"] == "not_configured"
    assert isinstance(body["degraded"]["message"], str)
    assert body["degraded"]["message"].strip()
    assert body["citations"] == []
    assert body["from_cache"] is False
    assert body["retrieved_at"] is None
    assert body["expires_at"] is None
    assert constructed == []


def test_api_search_rate_limit_returns_429(client, monkeypatch):
    _set_anon_rate_limit(monkeypatch, 1)
    _install_fake_provider(monkeypatch, [_search_citation(0)])

    resp1 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp1.status_code == 200, resp1.text

    resp2 = client.get("/api/evidence/search", params={"q": "宽窄巷子 门票"})
    assert resp2.status_code == 429, (
        f"匿名阈值 1 时第 2 次应 429，实际 {resp2.status_code}: {resp2.text[:200]}"
    )
    assert "detail" in resp2.json()


# ---------------------------------------------------------------------------
# 3. API 级：POST /api/evidence/online-import
# ---------------------------------------------------------------------------


def _bad_api_payloads():
    def payload(city="成都", name="宽窄巷子", citations=None):
        body = {"citations": citations if citations is not None else [_input_citation()]}
        if city is not None:
            body["city"] = city
        if name is not None:
            body["name"] = name
        return body

    return [
        pytest.param(
            payload(city=None), "missing_field", id="missing_city"
        ),
        pytest.param(
            payload(name=None), "missing_field", id="missing_name"
        ),
        pytest.param(
            payload(citations=[]), "empty_citations", id="empty_citations"
        ),
        pytest.param(
            payload(citations=[
                _input_citation(url=f"https://example.com/{i}") for i in range(11)
            ]),
            "too_many_citations",
            id="too_many_citations",
        ),
        pytest.param(
            payload(citations=[_input_citation(url="ftp://example.com/a")]),
            "invalid_url",
            id="bad_url",
        ),
        pytest.param(
            payload(citations=[_input_citation(published_date="not-a-date")]),
            "invalid_time",
            id="bad_time",
        ),
        pytest.param(
            payload(citations=[_input_citation(url="https://example.com/" + "a" * 600)]),
            None,
            id="url_too_long",
        ),
    ]


@pytest.mark.parametrize("body,expected_code", _bad_api_payloads())
def test_api_online_import_invalid_payload_returns_400(
    client, body, expected_code
):
    _login_test_user(client)
    resp = client.post("/api/evidence/online-import", json=body)
    _assert_http_400_with_detail(resp, expected_code)
    assert evidence_svc.query_evidence() == []


def test_api_online_import_anonymous_returns_401_zero_write(client, tmp_db):
    """B1：未登录提交合法 body → 401「请先登录」且零入库。"""
    payload = {
        "city": "成都",
        "name": "宽窄巷子",
        "citations": [_input_citation()],
    }
    resp = client.post("/api/evidence/online-import", json=payload)
    assert resp.status_code == 401, (
        f"匿名保存期望 401，实际 {resp.status_code}: {resp.text[:200]}"
    )
    assert resp.json().get("detail") == "请先登录"
    assert evidence_svc.query_evidence() == []
    assert _table_count(tmp_db, "evidence_records") == 0


def test_api_online_import_success_shape_and_idempotent(client, tmp_db):
    _login_test_user(client)
    payload = {
        "city": "成都",
        "name": "宽窄巷子",
        "citations": [
            _input_citation(
                title="宽窄巷子免费开放",
                url="https://example.com/free",
                snippet="宽窄巷子免费开放，无需购票",
                site_name="example.com",
            ),
            _input_citation(
                title="成都旅游攻略",
                url="https://example.com/unmatched",
                snippet="适合周末出行",
                site_name="example.com",
            ),
        ],
    }

    resp = client.post("/api/evidence/online-import", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == ONLINE_IMPORT_RESULT_KEYS
    assert len(body) == 7
    assert body["ok"] is True
    assert body["count"] == body["inserted"] + body["updated"] + body["unchanged"]
    assert body["count"] == 1
    assert body["inserted"] == 1
    assert body["updated"] == 0
    assert body["unchanged"] == 0
    assert body["skipped_unmatched"] == 1
    assert body["errors"] == []

    resp2 = client.post("/api/evidence/online-import", json=payload)
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    assert set(body2.keys()) == ONLINE_IMPORT_RESULT_KEYS
    assert body2["ok"] is True
    assert body2["count"] == 1
    assert body2["inserted"] == 0
    assert body2["updated"] == 0
    assert body2["unchanged"] == 1
    assert body2["skipped_unmatched"] == 1

    records = evidence_svc.query_evidence(city="成都", name="宽窄巷子")
    assert len(records) == 1
    assert records[0]["source_kind"] == "web"
    assert records[0]["is_demo"] is False


def test_api_online_import_openapi_paths_exist():
    spec = app.openapi()
    paths = spec["paths"]
    assert "/api/chat" in paths
    assert "post" in paths["/api/chat"]
    assert "/api/evidence/search" in paths
    assert "get" in paths["/api/evidence/search"]
    assert "/api/evidence/online-import" in paths
    assert "post" in paths["/api/evidence/online-import"]
