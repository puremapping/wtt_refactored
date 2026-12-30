#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 两仓整合 · 离线测试夹具库（零真实模型调用、零真实外部服务配额消耗）。

覆盖 spec.md / data-model.md / contracts/integration-contracts.md 所需的四类合成资产：
  1. 合成城市资料：无等级普通地点、演示城市细粒度坐标、跨城同名地点、全国粗粒度名录；
  2. 合成证据：五种交叉验证场景（一致 / 客观冲突 / 主观分歧 / 单一来源 / 暂无来源记录）；
  3. 可控假模型：脚本化 json_chat / chat / chat_raw，记录全部调用，绝不构造真实 OpenAI 客户端；
  4. 假天气传输：httpx.MockTransport 驱动的 7 天预报与超时 / 错误 / 超限 / 畸形响应场景。

模块级 autouse 守卫 `_offline_guard` 禁用真实 HTTP 传输与真实 OpenAI 客户端，
使任何误用真实外部服务的测试立即失败而非静默消耗配额。
本文件同时自带轻量自检用例，保证 `pytest --collect-only -q tests/fixtures_013.py` 正常收集。
"""
from __future__ import annotations

import copy
import json
import os
import sqlite3
import subprocess
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

# 仅使用合成标识与保留测试域 example.invalid，不含任何真实素材、密钥或外联地址
SYNTHETIC_SOURCE_PREFIX = "synthetic://013/"
SYNTHETIC_URL_HOST = "https://example.invalid/013/"

SOURCE_FIELDS = ("source", "collected_at")

# ---------------------------------------------------------------------------
# 1. 合成城市资料（data-model.md §3）
# ---------------------------------------------------------------------------

SYNTHETIC_CITY_PLACES: tuple[dict[str, Any], ...] = (
    # 北京 · 演示城市细粒度（含无等级普通地点与室内备选）
    {
        "name": "合成故宫东门广场", "city": "北京", "district": "东城区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 116.397, "lat": 39.918,
        "opening_window": "08:30-17:00", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "beijing-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成胡同漫步段", "city": "北京", "district": "西城区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 116.403, "lat": 39.936,
        "opening_window": "全天开放", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "beijing-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成都城室内展厅", "city": "北京", "district": "东城区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 116.401, "lat": 39.915,
        "opening_window": "09:00-17:00", "ticket_info": "免费预约",
        "indoor_outdoor": "indoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "beijing-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成中山公园", "city": "北京", "district": "东城区",
        "place_kind": "scenic", "level": "4A", "granularity": "city_fine",
        "lon": 116.395, "lat": 39.924,
        "opening_window": "06:00-21:00", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "beijing-demo", "collected_at": "2026-12-29",
    },
    # 成都 · 演示城市细粒度
    {
        "name": "合成人民公园", "city": "成都", "district": "青羊区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 104.058, "lat": 30.661,
        "opening_window": "07:00-21:00", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "chengdu-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成人民公园茶座", "city": "成都", "district": "青羊区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 104.059, "lat": 30.662,
        "opening_window": "08:00-18:00", "ticket_info": "收费",
        "indoor_outdoor": "indoor", "ticket_free": 0,
        "source": SYNTHETIC_SOURCE_PREFIX + "chengdu-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成锦江河岸步道", "city": "成都", "district": "武侯区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 104.081, "lat": 30.650,
        "opening_window": "全天开放", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "chengdu-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成武侯祠展区", "city": "成都", "district": "武侯区",
        "place_kind": "scenic", "level": "5A", "granularity": "city_fine",
        "lon": 104.046, "lat": 30.646,
        "opening_window": "09:00-18:00", "ticket_info": "收费",
        "indoor_outdoor": "outdoor", "ticket_free": 0,
        "source": SYNTHETIC_SOURCE_PREFIX + "chengdu-demo", "collected_at": "2026-12-29",
    },
    # 上海 · 演示城市细粒度（跨城同名地点用于隔离校验）
    {
        "name": "合成中山公园", "city": "上海", "district": "长宁区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 121.420, "lat": 31.220,
        "opening_window": "06:00-21:00", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "shanghai-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成人民公园", "city": "上海", "district": "黄浦区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 121.473, "lat": 31.233,
        "opening_window": "06:00-18:00", "ticket_info": "免费",
        "indoor_outdoor": "outdoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "shanghai-demo", "collected_at": "2026-12-29",
    },
    {
        "name": "合成滨江室内展馆", "city": "上海", "district": "浦东新区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 121.490, "lat": 31.240,
        "opening_window": "10:00-18:00", "ticket_info": "免费预约",
        "indoor_outdoor": "indoor", "ticket_free": 1,
        "source": SYNTHETIC_SOURCE_PREFIX + "shanghai-demo", "collected_at": "2026-12-29",
    },
    # 全国粗粒度名录：无坐标与无等级也不构成拒绝理由
    {
        "name": "合成古城街区", "city": "西安", "district": "碑林区",
        "place_kind": "ordinary", "level": None, "granularity": "national_coarse",
        "lon": None, "lat": None,
        "opening_window": None, "ticket_info": None,
        "indoor_outdoor": "unknown", "ticket_free": None,
        "source": SYNTHETIC_SOURCE_PREFIX + "national-coarse", "collected_at": "2026-12-29",
    },
)

SYNTHETIC_CITY_CENTERS: dict[str, tuple[float, float]] = {
    "北京": (116.397, 39.918),
    "成都": (104.066, 30.657),
    "上海": (121.473, 31.230),
}

SYNTHETIC_SESSION_COORDINATES: dict[str, dict[str, Any]] = {
    "manual": {
        "session_id": "synthetic-session-manual",
        "coordinates": {"lon": 116.397, "lat": 39.918},
        "source": "manual_input",
        "city_hint": "北京",
    },
    "location_grant": {
        "session_id": "synthetic-session-grant",
        "coordinates": {"lon": 104.066, "lat": 30.657},
        "source": "optional_location_grant",
        "city_hint": "成都",
    },
    "cleared": {
        "session_id": "synthetic-session-cleared",
        "coordinates": None,
        "source": "manual_input",
        "city_hint": None,
    },
}

# ---------------------------------------------------------------------------
# 2. 合成证据（data-model.md §4，字段对齐 app.services.evidence.BUSINESS_COLUMNS）
# ---------------------------------------------------------------------------

def _evidence(
    city: str, name: str, dimension: str, evidence_type: str, value: str,
    summary: str, source_kind: str, source_name: str, ref: str,
    evidence_time: str = "2026-12-29", time_basis: str = "published",
    credibility: str = "medium",
) -> dict[str, Any]:
    return {
        "city": city, "name": name, "dimension": dimension,
        "evidence_type": evidence_type, "value": value, "summary": summary,
        "source_kind": source_kind, "source_name": source_name,
        "source_url": SYNTHETIC_URL_HOST + ref,
        "source_ref": SYNTHETIC_SOURCE_PREFIX + ref,
        "evidence_time": evidence_time, "time_basis": time_basis,
        "credibility": credibility, "is_demo": True,
    }


SYNTHETIC_EVIDENCE: tuple[dict[str, Any], ...] = (
    # 多源一致（北京 · 合成中山公园 · 是否免费）
    _evidence("北京", "合成中山公园", "ticket_free", "objective", "free",
              "合成台账 A 记载免费开放", "demo", "合成台账 A", "beijing-zs-a"),
    _evidence("北京", "合成中山公园", "ticket_free", "objective", "free",
              "合成台账 B 记载免费开放", "manual", "合成台账 B", "beijing-zs-b",
              time_basis="collected", credibility="high"),
    # 客观事实冲突（北京 · 合成胡同漫步段 · 是否免费）
    _evidence("北京", "合成胡同漫步段", "ticket_free", "objective", "free",
              "合成台账 A 记载免费", "demo", "合成台账 A", "beijing-hutong-a"),
    _evidence("北京", "合成胡同漫步段", "ticket_free", "objective", "paid",
              "合成台账 C 记载需购票", "manual", "合成台账 C", "beijing-hutong-c"),
    # 主观观点分歧（成都 · 合成人民公园茶座 · 主观体验）
    _evidence("成都", "合成人民公园茶座", "experience", "subjective", "positive",
              "合成体验记录给出好评", "demo", "合成体验甲", "chengdu-tea-a"),
    _evidence("成都", "合成人民公园茶座", "experience", "subjective", "mixed",
              "合成体验记录给出褒贬不一", "manual", "合成体验乙", "chengdu-tea-b"),
    # 单一来源（上海 · 合成滨江室内展馆 · 交通便利度）
    _evidence("上海", "合成滨江室内展馆", "transport", "objective", "convenient",
              "合成交通台账记载邻近地铁", "demo", "合成交通台账", "shanghai-river-a"),
)

SYNTHETIC_EVIDENCE_SCENARIOS: dict[str, Any] = {
    "consistent": ("北京", "合成中山公园", "ticket_free"),
    "objective_conflict": ("北京", "合成胡同漫步段", "ticket_free"),
    "subjective_divergence": ("成都", "合成人民公园茶座", "experience"),
    "single_source": ("上海", "合成滨江室内展馆", "transport"),
    "no_evidence": ("西安", "合成古城街区", "ticket_free"),
}

# ---------------------------------------------------------------------------
# 3. 可控假模型（零真实模型调用）
# ---------------------------------------------------------------------------

class FakeModel:
    """脚本化假模型：兼容 LLM.chat / LLM.json_chat / LLM.chat_raw 接口。

    - 不持有任何网络客户端；调用次数与入参全部记录在 ``calls``，可断言零调用或精确次数。
    - 通过 ``enqueue_text`` / ``enqueue_json`` / ``enqueue_raw`` 预排多轮回复。
    """

    def __init__(
        self,
        text_replies: list[Any] | None = None,
        json_replies: list[Any] | None = None,
        raw_replies: list[Any] | None = None,
        default_text: str = "（合成假模型回复）",
    ):
        self._text_replies = deque(text_replies or [])
        self._json_replies = deque(json_replies or [])
        self._raw_replies = deque(raw_replies or [])
        self.default_text = default_text
        self.calls: list[dict[str, Any]] = []

    @staticmethod
    def text_message(content: str) -> SimpleNamespace:
        return SimpleNamespace(content=content, tool_calls=None)

    @staticmethod
    def tool_message(name: str, arguments: dict[str, Any] | None = None,
                     content: str = "") -> SimpleNamespace:
        return SimpleNamespace(
            content=content,
            tool_calls=[
                SimpleNamespace(
                    function=SimpleNamespace(
                        name=name, arguments=json.dumps(arguments or {}, ensure_ascii=False)
                    )
                )
            ],
        )

    def enqueue_text(self, reply: Any) -> "FakeModel":
        self._text_replies.append(reply)
        return self

    def enqueue_json(self, reply: Any) -> "FakeModel":
        self._json_replies.append(reply)
        return self

    def enqueue_raw(self, reply: Any) -> "FakeModel":
        self._raw_replies.append(reply)
        return self

    def _record(self, method: str, messages: Any, kwargs: dict[str, Any]) -> None:
        self.calls.append({"method": method, "messages": messages, "kwargs": dict(kwargs)})

    def chat(self, messages, **kw):
        self._record("chat", messages, kw)
        if self._text_replies:
            return self._text_replies.popleft()
        return self.default_text

    def json_chat(self, messages, **kw):
        self._record("json_chat", messages, kw)
        if self._json_replies:
            return self._json_replies.popleft()
        return {}

    def chat_raw(self, messages, **kw):
        self._record("chat_raw", messages, kw)
        if self._raw_replies:
            return self._raw_replies.popleft()
        return self.text_message(self.default_text)

    @property
    def call_count(self) -> int:
        return len(self.calls)


def install_fake_model(monkeypatch, model: FakeModel | None = None,
                       **script_kwargs) -> FakeModel:
    """把对话编排与 llm 模块的模型入口替换为可控假模型，并阻断真实 OpenAI 客户端。

    返回 FakeModel 实例供测试排脚本与核对 ``calls``。
    """
    fake = model or FakeModel()
    for key, replies in script_kwargs.items():
        enqueue = {
            "text_replies": fake.enqueue_text,
            "json_replies": fake.enqueue_json,
            "raw_replies": fake.enqueue_raw,
        }.get(key)
        if enqueue is None:
            raise ValueError(f"未知假模型脚本参数: {key}")
        for reply in replies or []:
            enqueue(reply)
    import app.services.llm as llm_mod
    import app.services.conversation.orchestrator as orch

    monkeypatch.setattr(llm_mod, "OpenAI", _forbid_real_openai)
    monkeypatch.setattr(llm_mod, "LLM", lambda: fake)
    monkeypatch.setattr(orch, "LLM", lambda: fake)
    return fake

# ---------------------------------------------------------------------------
# 4. 假天气传输（httpx.MockTransport，零真实外部服务）
# ---------------------------------------------------------------------------

SYNTHETIC_WEATHER_DATES = (
    "2026-12-29", "2026-12-30", "2026-12-31",
    "2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04",
)


def _weather_payload(rainy: bool, lat: float = 39.918, lon: float = 116.397) -> dict[str, Any]:
    if rainy:
        codes = [61, 63, 61, 80, 61, 2, 1]
        precip = [85, 92, 78, 70, 88, 30, 10]
    else:
        codes = [0, 1, 0, 2, 1, 0, 1]
        precip = [5, 10, 0, 15, 10, 5, 10]
    return {
        "latitude": lat,
        "longitude": lon,
        "timezone": "Asia/Shanghai",
        "daily": {
            "time": list(SYNTHETIC_WEATHER_DATES),
            "weather_code": codes,
            "precipitation_probability_max": precip,
            "temperature_2m_max": [12.0] * 7 if rainy else [8.0] * 7,
            "temperature_2m_min": [4.0] * 7 if rainy else [1.0] * 7,
        },
    }


class FakeWeatherTransport:
    """按场景返回合成 7 天预报的假传输，记录全部请求以供坐标/参数断言。

    场景：sunny / rainy / timeout / http_error / oversized / malformed / empty。
    """

    SCENARIOS = ("sunny", "rainy", "timeout", "http_error", "oversized", "malformed", "empty")

    def __init__(self, scenario: str = "sunny", max_bytes: int = 70000,
                 payload: dict[str, Any] | None = None):
        if scenario not in self.SCENARIOS:
            raise ValueError(f"未知假天气场景: {scenario}")
        self.scenario = scenario
        self.max_bytes = max_bytes
        self.payload = payload
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.scenario == "timeout":
            raise httpx.ReadTimeout("synthetic weather timeout", request=request)
        if self.scenario == "http_error":
            return httpx.Response(
                503, json={"error": "synthetic upstream unavailable"}, request=request
            )
        if self.scenario == "oversized":
            return httpx.Response(
                200, content=b"x" * (self.max_bytes + 1), request=request
            )
        if self.scenario == "malformed":
            return httpx.Response(200, text="{not-json", request=request)
        if self.scenario == "empty":
            return httpx.Response(200, content=b"", request=request)
        body = self.payload if self.payload is not None else _weather_payload(
            rainy=self.scenario == "rainy"
        )
        return httpx.Response(200, json=body, request=request)

    def as_transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=self.as_transport())


def install_fake_weather_client(monkeypatch, transport: FakeWeatherTransport | None = None):
    """返回 (假天气传输, 假 httpx.Client)，并在 weather 服务存在时注入。"""
    fake_transport = transport or FakeWeatherTransport()
    client = fake_transport.client()
    try:
        import app.services.weather as weather_mod
    except ImportError:
        weather_mod = None
    if weather_mod is not None:
        if hasattr(weather_mod, "httpx"):
            monkeypatch.setattr(weather_mod.httpx, "Client", lambda *a, **kw: client)
        if hasattr(weather_mod, "Client"):
            monkeypatch.setattr(weather_mod, "Client", lambda *a, **kw: client)
    return fake_transport, client

# ---------------------------------------------------------------------------
# 离线守卫：任何真实 HTTP 或真实模型客户端构造立即失败
# ---------------------------------------------------------------------------

def _forbid_real_http(*args, **kwargs):
    raise RuntimeError("013 离线夹具禁止真实 HTTP 外联（请使用 httpx.MockTransport）")


def _forbid_real_openai(*args, **kwargs):
    raise RuntimeError("013 离线夹具禁止构造真实 OpenAI 客户端（请使用 FakeModel）")


@pytest.fixture(autouse=True)
def _offline_guard(monkeypatch):
    """禁用真实 HTTP 传输、真实 OpenAI 客户端与 urllib 外联。"""
    import urllib.request

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _forbid_real_http)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _forbid_real_http)
    monkeypatch.setattr(urllib.request, "urlopen", _forbid_real_http)
    try:
        import app.services.llm as llm_mod
    except ImportError:
        pass
    else:
        monkeypatch.setattr(llm_mod, "OpenAI", _forbid_real_openai)


@pytest.fixture()
def offline_config(monkeypatch):
    """把 013 与既有外部凭证切到离线安全值（假 Key 仅占位，非真实凭证）。"""
    import app.core.config as config

    overrides = {
        "GLM_API_KEY": "offline-fake-key-not-real",
        "TAVILY_API_KEY": "",
        "AMAP_KEY": "",
        "WEATHER_API_KEY": "",
        "PRECISE_ROUTE_API_KEY": "",
        "WEATHER_ALLOW_EXTERNAL": False,
        "WEATHER_ENABLED": True,
        "PRECISE_ROUTE_ENABLED": False,
        "SESSION_COORDINATES_ENABLED": True,
        "SESSION_COORDINATES_PERSIST": False,
        "SESSION_COORDINATES_ALLOW_LOCATION_GRANT": False,
        "MODE_JUDGMENT_ENABLED": True,
        "MODE_JUDGMENT_FALLBACK_MODE": "non_task",
    }
    for key, value in overrides.items():
        monkeypatch.setattr(config, key, value)
    return config

# ---------------------------------------------------------------------------
# 合成数据夹具
# ---------------------------------------------------------------------------

@pytest.fixture()
def synthetic_city_places():
    """合成城市资料副本（含无等级普通地点、跨城同名、粗粒度无坐标条目）。"""
    return copy.deepcopy(list(SYNTHETIC_CITY_PLACES))


@pytest.fixture()
def synthetic_session_coordinates():
    """会话级坐标副本：手动输入 / 可选授权定位 / 已清空三种状态。"""
    return copy.deepcopy(SYNTHETIC_SESSION_COORDINATES)


@pytest.fixture()
def synthetic_city_db(tmp_db, synthetic_city_places):
    """把合成城市资料写入临时库（仅触碰 tmp_db，绝不碰主工作区 data/wtt.db）。"""
    from app.services import cities as cities_svc

    conn = sqlite3.connect(tmp_db)
    for idx, place in enumerate(synthetic_city_places, start=1):
        conn.execute(
            "INSERT INTO attractions "
            "(id,name,city,level,district,lon,lat,ticket_free) VALUES (?,?,?,?,?,?,?,?)",
            (
                idx, place["name"], place["city"], place["level"], place["district"],
                place["lon"], place["lat"], place["ticket_free"],
            ),
        )
    conn.commit()
    conn.close()
    cities_svc.invalidate()
    return tmp_db


@pytest.fixture()
def synthetic_evidence():
    """合成证据行副本（字段对齐 evidence_records.BUSINESS_COLUMNS）。"""
    return copy.deepcopy(list(SYNTHETIC_EVIDENCE))


@pytest.fixture()
def synthetic_evidence_bundle():
    """五种交叉验证场景对应的 (city, name, dimension) 查询键。"""
    return copy.deepcopy(SYNTHETIC_EVIDENCE_SCENARIOS)


@pytest.fixture()
def synthetic_evidence_db(tmp_db, synthetic_evidence):
    """把合成证据写入临时库 evidence_records。"""
    columns = (
        "city", "name", "dimension", "evidence_type", "value", "summary",
        "source_kind", "source_name", "source_url", "source_ref",
        "evidence_time", "time_basis", "credibility", "is_demo",
    )
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(tmp_db)
    for row in synthetic_evidence:
        conn.execute(
            "INSERT INTO evidence_records ("
            + ", ".join(columns)
            + ", created_at, updated_at) VALUES ("
            + ", ".join(["?"] * (len(columns) + 2))
            + ")",
            tuple(row[c] for c in columns) + (now, now),
        )
    conn.commit()
    conn.close()
    return tmp_db


@pytest.fixture()
def fake_model():
    """可控假模型实例（默认零调用，等待用例排脚本）。"""
    return FakeModel()


@pytest.fixture()
def fake_weather_transport():
    """默认晴天 7 天预报的假天气传输。"""
    return FakeWeatherTransport(scenario="sunny")


@pytest.fixture()
def fake_weather_client(monkeypatch):
    """可直接注入的 (FakeWeatherTransport, httpx.Client)，零真实网络。"""
    return install_fake_weather_client(monkeypatch, FakeWeatherTransport())

# ---------------------------------------------------------------------------
# 夹具自检：保证收集成功与离线不变量（不修改任何既有测试）
# ---------------------------------------------------------------------------

def test_013_fixtures_city_data_synthetic_and_isolated(synthetic_city_places,
                                                       synthetic_session_coordinates):
    assert len(synthetic_city_places) >= 10
    assert all(p["source"].startswith(SYNTHETIC_SOURCE_PREFIX) for p in synthetic_city_places)
    assert all(p["collected_at"] for p in synthetic_city_places)
    ordinary = [p for p in synthetic_city_places if p["place_kind"] == "ordinary"]
    assert ordinary and all(p["level"] is None for p in ordinary)
    fine = [p for p in synthetic_city_places if p["granularity"] == "city_fine"]
    assert fine and all(p["lon"] is not None and p["lat"] is not None for p in fine)
    names_by_city = [(p["name"], p["city"]) for p in synthetic_city_places]
    assert len(names_by_city) == len(set(names_by_city))
    assert len({p["lon"] for p in synthetic_city_places if p["name"] == "合成中山公园"}) == 2
    assert set(synthetic_session_coordinates) == {"manual", "location_grant", "cleared"}


def test_013_fixtures_evidence_scenarios_and_enums(synthetic_evidence,
                                                    synthetic_evidence_bundle):
    from app.services import evidence as evidence_svc

    assert len(synthetic_evidence) >= 7
    assert set(synthetic_evidence_bundle) == {
        "consistent", "objective_conflict", "subjective_divergence",
        "single_source", "no_evidence",
    }
    for row in synthetic_evidence:
        assert row["dimension"] in evidence_svc.DIMENSIONS
        assert row["evidence_type"] in evidence_svc.EVIDENCE_TYPES
        assert row["value"] in evidence_svc.DIMENSIONS[row["dimension"]]["values"]
        assert row["source_kind"] in evidence_svc.SOURCE_KINDS
        assert row["time_basis"] in evidence_svc.TIME_BASES
        assert row["credibility"] in evidence_svc.CREDIBILITIES
        assert row["is_demo"] is True
        assert row["source_url"].startswith(SYNTHETIC_URL_HOST)


def test_013_fixtures_fake_model_scripted_and_zero_real_calls(fake_model, monkeypatch):
    installed = install_fake_model(
        monkeypatch, fake_model,
        text_replies=["合成回复"],
        json_replies=[{"mode": "task"}],
        raw_replies=[FakeModel.tool_message("generate_itinerary", {"city": "北京"})],
    )
    assert installed.call_count == 0
    assert installed.chat([{"role": "user", "content": "合成"}]) == "合成回复"
    assert installed.json_chat([{"role": "user", "content": "合成"}]) == {"mode": "task"}
    raw = installed.chat_raw([{"role": "user", "content": "合成"}])
    assert raw.tool_calls[0].function.name == "generate_itinerary"
    assert [c["method"] for c in installed.calls] == ["chat", "json_chat", "chat_raw"]


@pytest.mark.parametrize("scenario", ["sunny", "rainy", "http_error", "oversized", "malformed", "empty"])
def test_013_fixtures_fake_weather_transport_scenarios(scenario):
    transport = FakeWeatherTransport(scenario=scenario, max_bytes=1024)
    with transport.client() as client:
        resp = client.get("https://example.invalid/013/forecast", params={"latitude": 39.918})
    assert len(transport.requests) == 1
    if scenario in ("sunny", "rainy"):
        assert resp.status_code == 200
        daily = resp.json()["daily"]
        assert len(daily["time"]) == 7
        assert (max(daily["precipitation_probability_max"]) > 50) == (scenario == "rainy")
    elif scenario == "http_error":
        assert resp.status_code == 503
    elif scenario == "oversized":
        assert len(resp.content) == 1025
    elif scenario == "malformed":
        assert resp.text == "{not-json"
    else:
        assert resp.content == b""


def test_013_fixtures_real_http_is_blocked():
    with pytest.raises(RuntimeError, match="禁止真实 HTTP"):
        httpx.get("https://example.invalid/013/forecast")


def test_013_fixtures_config_env_defaults_and_injection():
    """子进程验证：仅经环境变量注入、安全默认值、不读 .env 真实值、非法值回退。"""
    import app.core.config as config

    probe = (
        "import json, pathlib; "
        "_orig = pathlib.Path.exists; "
        "pathlib.Path.exists = lambda self: False if self.name == '.env' else _orig(self); "
        "import app.core.config as c; "
        "print(json.dumps({k: getattr(c, k) for k in c.CONFIG_013_ENV_KEYS}))"
    )
    clean_env = {"PATH": os.environ.get("PATH", ""), "SECRET_KEY": "offline-test-secret"}
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(Path(config.BASE_DIR)),
        env=clean_env,
        capture_output=True,
        text=True,
        check=True,
    )
    defaults = json.loads(result.stdout.strip().splitlines()[-1])
    assert defaults["SESSION_COORDINATES_PERSIST"] is False
    assert defaults["SESSION_COORDINATES_ALLOW_LOCATION_GRANT"] is False
    assert defaults["WEATHER_ALLOW_EXTERNAL"] is False
    assert defaults["WEATHER_API_KEY"] == ""
    assert defaults["PRECISE_ROUTE_ENABLED"] is False
    assert defaults["PRECISE_ROUTE_API_KEY"] == ""
    assert defaults["PRECISE_ROUTE_BASE_URL"] == ""
    assert defaults["MODE_JUDGMENT_FALLBACK_MODE"] == "non_task"
    assert defaults["MODE_JUDGMENT_CONFIDENCE_THRESHOLD"] == 0.6
    assert defaults["WEATHER_FORECAST_DAYS"] == 7
    assert defaults["WEATHER_TIMEOUT_SECONDS"] == 5.5
    assert defaults["WEATHER_MAX_RESPONSE_BYTES"] == 70000

    injected_env = dict(clean_env)
    injected_env.update({
        "SESSION_COORDINATES_TTL_SECONDS": "1234",
        "MODE_JUDGMENT_FALLBACK_MODE": "task",
        "MODE_JUDGMENT_CONFIDENCE_THRESHOLD": "0.85",
        "WEATHER_ALLOW_EXTERNAL": "true",
        "WEATHER_TIMEOUT_SECONDS": "not-a-number",
        "PRECISE_ROUTE_ENABLED": "1",
        "PRECISE_ROUTE_MAX_STOPS": "3",
    })
    result2 = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(Path(config.BASE_DIR)),
        env=injected_env,
        capture_output=True,
        text=True,
        check=True,
    )
    injected = json.loads(result2.stdout.strip().splitlines()[-1])
    assert injected["SESSION_COORDINATES_TTL_SECONDS"] == 1234
    assert injected["MODE_JUDGMENT_FALLBACK_MODE"] == "task"
    assert injected["MODE_JUDGMENT_CONFIDENCE_THRESHOLD"] == 0.85
    assert injected["WEATHER_ALLOW_EXTERNAL"] is True
    assert injected["WEATHER_TIMEOUT_SECONDS"] == 5.5  # 非法值安全回退
    assert injected["PRECISE_ROUTE_ENABLED"] is True
    assert injected["PRECISE_ROUTE_MAX_STOPS"] == 3
    assert injected["WEATHER_API_KEY"] == ""
    assert injected["PRECISE_ROUTE_API_KEY"] == ""
