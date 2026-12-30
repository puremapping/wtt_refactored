"""AMAP-1 离线假传输契约测试：零真实联网、零真实模型、零主库访问。

覆盖成功、超时、非 200、非法数值、响应上限、脱敏、请求预算与公开出处分层。
"""
import io
import json
import socket
import traceback
from urllib.error import HTTPError, URLError

import pytest

from app.services import itinerary as itin
from app.services import route_estimate as re_est
from app.services.amap_route import (
    MAX_REQUESTS,
    MAX_RESPONSE_BYTES,
    MAX_TIMEOUT_S,
    PUBLIC_SOURCE,
    SAFE_REASONS,
    AmapRouteError,
    AmapRouteProvider,
    HttpStatusError,
    RequestEvent,
    TransportResponse,
    UrllibTransport,
    _number,
    redact_secrets,
)

SECRET = "AMAP_TEST_SENTINEL_KEY_9F7A31C2"
BODY_TOKEN = "SENSITIVE_RESPONSE_BODY_MARKER"
A = (116.397, 39.918)
B = (116.403, 39.936)
C = (116.401, 39.915)
LEG = re_est.RouteLeg(A, B)


@pytest.fixture(autouse=True)
def _block_network(monkeypatch):
    def _forbid(self, *args, **kwargs):
        raise AssertionError("离线测试不得发起真实连接")

    monkeypatch.setattr(socket.socket, "connect", _forbid)
    monkeypatch.setattr(socket.socket, "connect_ex", _forbid)


class FakeTransport:
    def __init__(self, *, body=None, exception=None, status=200, delay_ms=12.0):
        self.body = body if body is not None else json.dumps({
            "status": "1", "info": "OK", "infocode": "10000",
            "route": {"paths": [{"distance": "1850", "duration": "1510",
                                 "route_id": "INTERNAL-SERVER-PATH-ID"}]},
        }).encode("utf-8")
        self.exception = exception
        self.status = status
        self.delay_ms = delay_ms
        self.calls: list[dict] = []

    def fetch(self, url, params, *, timeout_s, max_bytes):
        self.calls.append({
            "url": url, "params": dict(params),
            "timeout_s": timeout_s, "max_bytes": max_bytes,
        })
        if self.exception is not None:
            raise self.exception
        if len(self.body) > max_bytes:
            raise AmapRouteError(SAFE_REASONS["body_limit"])
        if self.status != 200:
            raise HttpStatusError(self.status)
        return TransportResponse(self.body, self.status, self.delay_ms)


def _plan():
    stops = [itin.Stop(str(i), "", "", "", *point, None, "", order=i, arrive="09:00")
             for i, point in enumerate((A, B, C), 1)]
    return itin.Itinerary("探索/新奇", 6, stops)


def test_success_minimal_params_gcj02_and_public_layers():
    transport = FakeTransport()
    provider = AmapRouteProvider(api_key=SECRET, transport=transport)
    result = re_est.RouteEstimator(provider).estimate(LEG)
    assert result == re_est.RouteEstimate(
        1850, 1510, "amap", "", display_source="高德路线", public_route_id="")

    call = transport.calls[0]
    assert call["url"] == "https://restapi.amap.com/v3/direction/walking"
    assert set(call["params"]) == {"origin", "destination", "key"}
    assert call["params"]["origin"] == "116.397000,39.918000"
    assert call["params"]["destination"] == "116.403000,39.936000"
    assert call["params"]["key"] == SECRET
    assert call["timeout_s"] <= MAX_TIMEOUT_S
    assert call["max_bytes"] <= MAX_RESPONSE_BYTES

    plan = _plan()
    plan_provider = AmapRouteProvider(api_key=SECRET, transport=transport)
    re_est.RouteEstimator(plan_provider).apply(plan, origin=C)
    assert plan.route_fallback is False
    assert plan.route_note == itin.PRECISE_ROUTE_NOTE
    assert plan.time_basis == itin.TIME_BASIS_REFERENCE
    assert plan.precise_route["source"] == "高德路线"
    assert plan.precise_route["time_basis"] == itin.PRECISE_ROUTE_BASIS
    dumped = json.dumps(plan.to_dict(include_time_basis=True), ensure_ascii=False)
    assert "高德路线" in dumped
    assert "amap" not in dumped.lower()
    assert "INTERNAL-SERVER-PATH-ID" not in dumped
    assert SECRET not in dumped
    assert set(plan.to_dict()) == set(_plan().to_dict())
    for leg in plan.precise_route["legs"]:
        assert leg["source"] == "高德路线"
        assert leg["id_basis"] == "local_leg"
        assert leg["route_id"].startswith("local-leg-")
    assert len(plan_provider.events) == 3
    assert all(isinstance(e, RequestEvent) and e.outcome == "ok" for e in plan_provider.events)
    assert [e.http_status for e in plan_provider.events] == [200, 200, 200]
    assert all(e.distance_m and e.duration_s for e in plan_provider.events)


def test_key_comes_only_from_precise_route_api_key(monkeypatch):
    monkeypatch.setenv("PRECISE_ROUTE_API_KEY", SECRET)
    monkeypatch.setenv("AMAP_KEY", "OTHER_KEY_MUST_NOT_BE_USED")
    transport = FakeTransport()
    provider = AmapRouteProvider(transport=transport)
    provider.estimate(LEG)
    assert transport.calls[0]["params"]["key"] == SECRET
    assert "OTHER_KEY_MUST_NOT_BE_USED" not in json.dumps(
        provider.events, ensure_ascii=False, default=str)


def _scenario_payload(scenario):
    if scenario == "timeout":
        return TimeoutError("timed out")
    if scenario == "http_403":
        return HttpStatusError(403)
    if scenario == "http_500":
        return HttpStatusError(500)
    if scenario == "body_limit":
        return b"x" * (MAX_RESPONSE_BYTES + 1)
    if scenario == "bad_json":
        return b"{not json " + SECRET.encode("utf-8")
    if scenario == "status_error_with_secret":
        return json.dumps({
            "status": "0", "info": "INVALID_USER_KEY " + SECRET,
            "infocode": "10001"}).encode("utf-8")
    paths = {
        "empty_paths": [],
        "missing_duration": [{"distance": "900"}],
        "negative_distance": [{"distance": "-5", "duration": "100"}],
        "nan_duration": [{"distance": "900", "duration": "NaN"}],
        "huge_distance": [{"distance": "100000000", "duration": "100"}],
        "bool_duration": [{"distance": "900", "duration": True}],
    }[scenario]
    return json.dumps({"status": "1", "route": {"paths": paths}}).encode("utf-8")


@pytest.mark.parametrize("scenario", [
    "timeout", "http_403", "http_500", "body_limit", "bad_json",
    "status_error_with_secret", "empty_paths", "missing_duration",
    "negative_distance", "nan_duration", "huge_distance", "bool_duration",
])
def test_failures_fall_back_to_reference_without_retry_or_leaks(scenario):
    payload = _scenario_payload(scenario)

    if scenario in ("timeout", "http_403", "http_500"):
        transport = FakeTransport(exception=payload)
    else:
        transport = FakeTransport(body=payload)
    provider = AmapRouteProvider(api_key=SECRET, transport=transport)
    estimator = re_est.RouteEstimator(provider)
    fallback = re_est.straight_line(LEG)
    assert estimator.estimate(LEG) == fallback
    assert len(transport.calls) == 1, "失败后不得自动重试"

    plan = _plan()
    estimator.apply(plan, origin=C)
    assert plan.route_fallback is True
    assert plan.route_note == re_est.FALLBACK_NOTE
    assert plan.precise_route is None
    for event in provider.events:
        assert event.outcome == "fallback"
        assert event.reason in set(SAFE_REASONS.values())
        assert SECRET not in str(event)
        assert "key=" not in str(event)
        assert "INVALID_USER_KEY" not in event.reason
    assert SECRET not in json.dumps(plan.to_dict(), ensure_ascii=False)


def test_real_transport_exception_is_redacted_without_traceback(monkeypatch):
    def _boom(request, timeout=None):
        raise URLError("https://restapi.amap.com/v3/direction/walking?key=" + SECRET + "&info=bad")

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    provider = AmapRouteProvider(api_key=SECRET, transport=UrllibTransport())
    with pytest.raises(AmapRouteError) as exc:
        provider.estimate(LEG)
    text = str(exc.value)
    assert text == SAFE_REASONS["network"]
    assert SECRET not in text
    assert "key=" not in text
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None
    assert exc.value.__suppress_context__ is False
    assert SECRET not in json.dumps(provider.events, ensure_ascii=False, default=str)


def test_redaction_masks_key_and_query_string():
    raw = "GET https://restapi.amap.com/v3/direction/walking?origin=1,2&key=" + SECRET + "&status=0"
    cleaned = redact_secrets(raw, SECRET)
    assert SECRET not in cleaned
    assert "key=[REDACTED]" in cleaned
    assert "origin=1,2" in cleaned


def test_hard_request_budget_and_bounds():
    transport = FakeTransport()
    provider = AmapRouteProvider(api_key=SECRET, transport=transport,
                                 timeout_s=99.0, max_response_bytes=10**9,
                                 max_requests=MAX_REQUESTS)
    legs = [re_est.RouteLeg(C, A), re_est.RouteLeg(A, B),
            re_est.RouteLeg(B, C), re_est.RouteLeg(C, B)]
    for leg in legs[:MAX_REQUESTS]:
        assert provider.estimate(leg).source == "amap"
    with pytest.raises(AmapRouteError) as exc:
        provider.estimate(legs[MAX_REQUESTS])
    assert str(exc.value) == SAFE_REASONS["budget"]
    assert len(transport.calls) == MAX_REQUESTS
    assert all(call["timeout_s"] <= MAX_TIMEOUT_S and call["max_bytes"] <= MAX_RESPONSE_BYTES
               for call in transport.calls)
    assert provider.request_count == MAX_REQUESTS


@pytest.mark.parametrize("point", [(200, 39), (116, 91), (float("nan"), 39),
                                   (True, 39), ("116", "39"), (116,)])
def test_invalid_coordinates_never_issue_request(point):
    transport = FakeTransport()
    provider = AmapRouteProvider(api_key=SECRET, transport=transport)
    with pytest.raises(AmapRouteError) as exc:
        provider.estimate(re_est.RouteLeg(point, B))
    assert str(exc.value) == SAFE_REASONS["bad_coords"]
    assert transport.calls == []
    assert provider.request_count == 0


def test_public_provenance_fixed_source_and_qualified_ref():
    internal = re_est.RouteEstimate(1800, 1200, "amap", "INTERNAL-LEG-ID",
                                    display_source="任意非预期来源",
                                    public_route_id="amap-PUBLIC-TOKEN")
    pub = re_est.public_leg_provenance(internal, stop_order=2)
    assert pub["source"] == "高德路线"
    assert pub["id_basis"] == "local_leg"
    assert pub["route_id"] == "local-leg-2"
    assert "INTERNAL-LEG-ID" not in json.dumps(pub, ensure_ascii=False)

    qualified = re_est.RouteEstimate(1800, 1200, "amap", "INTERNAL-LEG-ID",
                                     display_source=PUBLIC_SOURCE,
                                     public_route_id="WALK-REF-2026-01")
    pub_ok = re_est.public_leg_provenance(qualified, stop_order=1)
    assert pub_ok["id_basis"] == "public_ref"
    assert pub_ok["route_id"] == "WALK-REF-2026-01"


# ── reviewer 打回修复：异常链卫生（__context__ / __suppress_context__） ──

def _assert_clean_chain(err: BaseException):
    """脱敏异常不得链式保留原始异常，且无 from None 隐藏上下文。"""
    assert err.__context__ is None
    assert err.__cause__ is None
    assert err.__suppress_context__ is False
    text = "".join(traceback.format_exception(type(err), err, err.__traceback__))
    assert SECRET not in text
    assert BODY_TOKEN not in text
    assert "key=" not in text


class _HeaderOnlyResponse:
    """只提供响应头状态的假响应；若被读取正文立即置位以便断言。"""

    def __init__(self, status: int, body: bytes = b""):
        self.status = status
        self._body = body
        self.read_called = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *args):
        self.read_called = True
        return self._body


def _fetch_with_key(transport: UrllibTransport):
    return transport.fetch(
        "https://restapi.amap.com/v3/direction/walking",
        {"origin": "116.397000,39.918000", "destination": "116.403000,39.936000",
         "key": SECRET},
        timeout_s=MAX_TIMEOUT_S, max_bytes=MAX_RESPONSE_BYTES,
    )


def test_chain_hygiene_urllib_transport_fetch_httperror(monkeypatch):
    """直调 fetch：HTTPError.url 含 key、.fp 含正文时，新异常不得保留 __context__。"""
    url = ("https://restapi.amap.com/v3/direction/walking"
           "?origin=116.397000,39.918000&destination=116.403000,39.936000&key=" + SECRET)
    body = ("{" + BODY_TOKEN + "}").encode("utf-8")
    raw = HTTPError(url, 403, "Forbidden", hdrs={}, fp=io.BytesIO(body))
    assert SECRET in raw.url and "key=" in raw.url
    assert BODY_TOKEN in raw.read().decode("utf-8")
    raw.fp = io.BytesIO(body)

    def _boom(request, timeout=None):
        assert SECRET in request.full_url
        raise raw

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    with pytest.raises(HttpStatusError) as exc:
        _fetch_with_key(UrllibTransport())
    assert exc.value.status == 403
    assert str(exc.value) == SAFE_REASONS["status"]
    _assert_clean_chain(exc.value)


def test_chain_hygiene_urllib_transport_fetch_non_200_header(monkeypatch):
    """读取响应头后显式判定 status != 200，不读正文，统一降级为 HttpStatusError。"""
    response = _HeaderOnlyResponse(429, ("{" + BODY_TOKEN + "}").encode("utf-8"))
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda request, timeout=None: response)
    with pytest.raises(HttpStatusError) as exc:
        _fetch_with_key(UrllibTransport())
    assert exc.value.status == 429
    assert str(exc.value) == SAFE_REASONS["status"]
    assert response.read_called is False
    _assert_clean_chain(exc.value)


def test_chain_hygiene_parse_json_decode_error():
    """直调 _parse：JSONDecodeError.doc 含完整响应体时不得进入异常链。"""
    bad = ("{not json " + SECRET + " " + BODY_TOKEN).encode("utf-8")
    with pytest.raises(json.JSONDecodeError) as raw:
        json.loads(bad.decode("utf-8"))
    assert SECRET in raw.value.doc and BODY_TOKEN in raw.value.doc

    with pytest.raises(AmapRouteError) as exc:
        AmapRouteProvider._parse(bad)
    assert str(exc.value) == SAFE_REASONS["format"]
    _assert_clean_chain(exc.value)


def test_chain_hygiene_parse_unicode_decode_error():
    """直调 _parse：UnicodeDecodeError.object 含原始响应字节时不得进入异常链。"""
    bad = b"\xff\xfe" + SECRET.encode("utf-8") + b" " + BODY_TOKEN.encode("utf-8")
    with pytest.raises(UnicodeDecodeError) as raw:
        bad.decode("utf-8")
    assert SECRET.encode("utf-8") in raw.value.object

    with pytest.raises(AmapRouteError) as exc:
        AmapRouteProvider._parse(bad)
    assert str(exc.value) == SAFE_REASONS["format"]
    _assert_clean_chain(exc.value)


def test_chain_hygiene_number_value_error():
    """直调 _number：ValueError/JSONDecodeError.doc 不得进入异常链。"""
    bad_json = '{"info": "' + SECRET + " " + BODY_TOKEN + '"}'
    raw = json.JSONDecodeError("bad value", bad_json, 1)
    assert SECRET in raw.doc and BODY_TOKEN in raw.doc
    with pytest.raises(AmapRouteError) as exc:
        _number(raw)
    assert str(exc.value) == SAFE_REASONS["values"]
    _assert_clean_chain(exc.value)

    with pytest.raises(AmapRouteError) as exc2:
        _number("_" + SECRET)
    assert str(exc2.value) == SAFE_REASONS["values"]
    _assert_clean_chain(exc2.value)


def test_chain_hygiene_provider_estimate_http_error_and_bad_json(monkeypatch):
    """provider.estimate 路径同样无异常链泄漏，并保留脱敏后的状态码与原因。"""
    url = "https://restapi.amap.com/v3/direction/walking?key=" + SECRET
    raw = HTTPError(url, 500, "Server Error", hdrs={},
                    fp=io.BytesIO(("{" + BODY_TOKEN + "}").encode("utf-8")))
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout=None: (_ for _ in ()).throw(raw))
    provider = AmapRouteProvider(api_key=SECRET, transport=UrllibTransport())
    with pytest.raises(AmapRouteError) as exc:
        provider.estimate(LEG)
    assert str(exc.value) == SAFE_REASONS["status"]
    _assert_clean_chain(exc.value)
    assert len(provider.events) == 1
    assert provider.events[0].http_status == 500
    assert provider.events[0].reason == SAFE_REASONS["status"]

    bad = ("{not json " + SECRET + " " + BODY_TOKEN).encode("utf-8")
    provider2 = AmapRouteProvider(api_key=SECRET,
                                  transport=FakeTransport(body=bad))
    with pytest.raises(AmapRouteError) as exc2:
        provider2.estimate(LEG)
    assert str(exc2.value) == SAFE_REASONS["format"]
    _assert_clean_chain(exc2.value)
    assert provider2.events[0].http_status == 200
    assert provider2.events[0].reason == SAFE_REASONS["format"]
