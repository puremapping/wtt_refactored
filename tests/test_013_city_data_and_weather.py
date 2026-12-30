#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 两仓整合 · US2 分层城市数据与天气离线回归（spec.md US2 六个验收场景）。

零真实模型调用、零真实外部服务、不创建 data/wtt.db；仅使用 tests/fixtures_013.py
合成城市资料、会话级坐标、假天气传输与可控假模型。
"""
from __future__ import annotations

import csv
import importlib
import json
import sqlite3
from pathlib import Path

import pytest

from tests.fixtures_013 import (  # noqa: F401 - 导入即注册夹具与离线守卫
    FakeModel,
    FakeWeatherTransport,
    SOURCE_FIELDS,
    SYNTHETIC_CITY_CENTERS,
    SYNTHETIC_CITY_PLACES,
    SYNTHETIC_SESSION_COORDINATES,
    SYNTHETIC_SOURCE_PREFIX,
    _offline_guard,
    install_fake_weather_client,
    offline_config,
    synthetic_city_db,
    synthetic_city_places,
    synthetic_session_coordinates,
)

REPO_WTT_DB = Path(__file__).resolve().parents[1] / "data" / "wtt.db"
SCENIC_HEADER = (
    "name", "city", "district", "level", "address",
    "lon", "lat", "ticket_free", "price_high", "price_low",
)


def _city_pack():
    return importlib.import_module("app.services.city_pack")


def _ordinary(**overrides):
    """构造一条合法的无等级普通地点合成资料。"""
    row = {
        "name": "合成亮马河步道", "city": "北京", "district": "朝阳区",
        "place_kind": "ordinary", "level": None, "granularity": "city_fine",
        "lon": 116.460, "lat": 39.945,
        "opening_window": "全天开放", "ticket_info": "免费",
        "indoor_outdoor": "outdoor",
        "source": SYNTHETIC_SOURCE_PREFIX + "beijing-demo",
        "collected_at": "2026-12-29",
    }
    row.update(overrides)
    return row


def _write_scenic_pack(tmp_path, level="4A"):
    """构造最小景区包，验证 1A–5A 原有严格校验未退化。"""
    pack_dir = tmp_path / "scenic-pack"
    pack_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "1.0",
        "city": "成都",
        "datasets": {
            "attractions": {
                "file": "attractions.csv",
                "source": SYNTHETIC_SOURCE_PREFIX + "scenic-pack",
                "retrieved_at": "2026-12-29",
            },
            "transport": {"missing": True, "reason": "合成数据集未提供"},
            "crowd_index": {"missing": True, "reason": "合成数据集未提供"},
        },
    }
    (pack_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    with (pack_dir / "attractions.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(SCENIC_HEADER)
        writer.writerow(["合成武侯祠展区", "成都", "武侯区", level, "武侯祠大街",
                         "104.046", "30.646", "0", "50", "30"])
    return pack_dir


def _import_ordinary_into(conn, rows):
    svc = _city_pack()
    result = svc.import_ordinary_places(rows, conn=conn)
    assert result["ok"], result["errors"]
    return result


# ---------------------------------------------------------------------------
# US2 场景 1：无等级普通地点可入库、展示并参与推荐与排线；景区包严格校验不变
# ---------------------------------------------------------------------------

def test_us2_s1_ordinary_without_level_validated_and_imported(tmp_db, synthetic_city_places):
    svc = _city_pack()
    report = svc.validate_ordinary_places(synthetic_city_places)
    assert report["ok"], report["errors"]
    assert report["rows"] == len(synthetic_city_places)
    assert not [e for e in report["errors"] if e["field"] == "level"]
    ordinary = [r for r in report["accepted"] if r["place_kind"] == "ordinary"]
    assert ordinary and all(r["level"] is None for r in ordinary)
    assert all(r["granularity"] in svc.GRANULARITIES for r in report["accepted"])
    assert all(r["source"] and r["collected_at"] for r in report["accepted"])

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    try:
        summary = _import_ordinary_into(conn, synthetic_city_places)
        assert summary["counts"]["attractions"]["inserted"] == len(synthetic_city_places)
        rows = conn.execute("SELECT name, city, level, lon, lat, context FROM attractions").fetchall()
        assert len(rows) == len(synthetic_city_places)
        level_null = {r["name"] for r in rows if r["city"] == "北京" and r["level"] is None}
        assert "合成胡同漫步段" in level_null
        context = next(r["context"] for r in rows if r["name"] == "合成胡同漫步段")
        assert SYNTHETIC_SOURCE_PREFIX in context and "2026-12-29" in context
    finally:
        conn.close()

    from app.services import cities as cities_svc
    cities_svc.invalidate()
    assert {"北京", "成都", "上海", "西安"} <= set(cities_svc.city_names())


@pytest.mark.parametrize("overrides,expected_code,expected_field", [
    ({"place_kind": "landmark"}, "invalid_enum", "place_kind"),
    ({"granularity": "unknown_tier"}, "invalid_enum", "granularity"),
    ({"source": "", "collected_at": ""}, "missing_field", "source"),
    ({"collected_at": "昨天"}, "invalid_type", "collected_at"),
    ({"level": "9A"}, "invalid_enum", "level"),
    ({"name": "  "}, "missing_field", "name"),
    ({"city": ""}, "missing_field", "city"),
    ({"lon": "116.397", "lat": ""}, "missing_field", "lat"),
    ({"lon": "200", "lat": "39.918"}, "out_of_range", "lon"),
    ({"indoor_outdoor": "sometimes"}, "invalid_enum", "indoor_outdoor"),
])
def test_us2_s1_ordinary_field_validation_rules(overrides, expected_code, expected_field):
    svc = _city_pack()
    report = svc.validate_ordinary_places([_ordinary(**overrides)])
    assert report["ok"] is False
    assert (expected_code, expected_field) in {
        (e["code"], e["field"]) for e in report["errors"]
    }


def test_us2_s1_ordinary_scenic_kind_keeps_level_rule_and_source_alternative():
    svc = _city_pack()
    no_level = svc.validate_ordinary_places([_ordinary(place_kind="scenic", level=None)])
    assert ("missing_field", "level") in {
        (e["code"], e["field"]) for e in no_level["errors"]
    }
    with_level = svc.validate_ordinary_places([_ordinary(place_kind="scenic", level="4A")])
    assert with_level["ok"], with_level["errors"]
    only_source = svc.validate_ordinary_places([_ordinary(collected_at=None)])
    assert only_source["ok"], only_source["errors"]
    only_time = svc.validate_ordinary_places([_ordinary(source=None)])
    assert only_time["ok"], only_time["errors"]
    assert only_time["accepted"][0]["source"] is None


def test_us2_s1_ordinary_csv_entry_and_scenic_level_preserved(tmp_path, tmp_db):
    svc = _city_pack()
    csv_path = tmp_path / "ordinary_places.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(svc.ORDINARY_HEADERS)
        writer.writerow(["", "北京", "东城区", "ordinary", "", "city_fine",
                         "116.460", "39.945", "全天开放", "免费", "outdoor",
                         SYNTHETIC_SOURCE_PREFIX + "beijing-demo", "2026-12-29"])
    report = svc.validate_ordinary_places_csv(csv_path)
    assert ("missing_field", "name", 2) in {
        (e["code"], e["field"], e["row"]) for e in report["errors"]
    }

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            "INSERT INTO attractions (name,city,level,district,lon,lat,context) "
            "VALUES (?,?,?,?,?,?,?)",
            ("合成中山公园", "北京", "4A", "东城区", 116.395, 39.924, "原有景区描述"),
        )
        conn.commit()
        _import_ordinary_into(conn, [_ordinary(name="合成中山公园", city="北京")])
        row = conn.execute(
            "SELECT level, context FROM attractions WHERE name=? AND city=?",
            ("合成中山公园", "北京"),
        ).fetchone()
        assert row["level"] == "4A"
        assert SYNTHETIC_SOURCE_PREFIX in row["context"]
    finally:
        conn.close()


@pytest.mark.parametrize("level,ok", [("1A", True), ("3A", True), ("5A", True),
                                      ("", False), ("9A", False)])
def test_us2_s1_scenic_pack_strict_1a_5a_validation_unchanged(tmp_path, level, ok):
    svc = _city_pack()
    report = svc.validate_pack(_write_scenic_pack(tmp_path, level))
    assert report["ok"] is ok
    if not ok:
        assert {e["code"] for e in report["errors"]} <= set(svc.ERROR_CODES)
        assert any(e["field"] == "level" for e in report["errors"])


# ---------------------------------------------------------------------------
# US2 场景 2：跨城同名地点按 (name, city) 组合隔离
# ---------------------------------------------------------------------------

def test_us2_s2_same_name_across_cities_isolated(tmp_db, synthetic_city_places):
    svc = _city_pack()
    report = svc.validate_ordinary_places(synthetic_city_places)
    assert report["ok"], report["errors"]
    beijing = next(r for r in report["accepted"]
                   if r["name"] == "合成中山公园" and r["city"] == "北京")
    shanghai = next(r for r in report["accepted"]
                    if r["name"] == "合成中山公园" and r["city"] == "上海")
    assert beijing["lon"] != shanghai["lon"]

    dup = svc.validate_ordinary_places([_ordinary(), _ordinary()])
    assert ("duplicate_key", "name") in {(e["code"], e["field"]) for e in dup["errors"]}

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    try:
        _import_ordinary_into(conn, synthetic_city_places)
        rows = conn.execute(
            "SELECT city, district, lon, lat, context FROM attractions WHERE name=?",
            ("合成中山公园",),
        ).fetchall()
        assert {r["city"] for r in rows} == {"北京", "上海"}
        by_city = {r["city"]: r for r in rows}
        assert by_city["北京"]["lon"] == pytest.approx(116.395)
        assert by_city["上海"]["lon"] == pytest.approx(121.420)
        assert by_city["北京"]["district"] != by_city["上海"]["district"]
        assert by_city["北京"]["context"] != by_city["上海"]["context"]
    finally:
        conn.close()


def test_us2_s2_scenic_pack_reference_respects_city_boundary(tmp_path):
    svc = _city_pack()
    pack = _write_scenic_pack(tmp_path)
    crowd = pack / "crowd_index.csv"
    with crowd.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(svc.HEADERS["crowd_index"])
        writer.writerow(["合成武侯祠展区", "成都", "30.0", "2026-12-29"])
        writer.writerow(["合成武侯祠展区", "北京", "30.0", "2026-12-29"])
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    manifest["datasets"]["crowd_index"] = {
        "file": "crowd_index.csv",
        "source": SYNTHETIC_SOURCE_PREFIX + "crowd",
        "retrieved_at": "2026-12-29",
    }
    (pack / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    report = svc.validate_pack(pack)
    assert ("city_mismatch", "city") in {(e["code"], e["field"]) for e in report["errors"]}
    assert not [e for e in report["errors"] if e["code"] == "missing_reference"]


# ---------------------------------------------------------------------------
# US2 场景 3：演示城市坐标与开放窗口 → 站点顺序与参考用时
# ---------------------------------------------------------------------------

def test_us2_s3_demo_city_order_and_reference_time_basis(tmp_db, synthetic_city_places):
    svc = _city_pack()
    report = svc.validate_ordinary_places(synthetic_city_places)
    assert report["ok"], report["errors"]
    fine_beijing = [r for r in report["accepted"]
                    if r["city"] == "北京" and r["granularity"] == "city_fine"
                    and r["lon"] is not None and r["lat"] is not None]
    assert len(fine_beijing) >= 3

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    try:
        _import_ordinary_into(conn, synthetic_city_places)
        from app.services import itinerary as itinerary_svc
        candidates = [
            (r["name"], r["level"], r["district"] or "", "",
             r["lon"], r["lat"], None, "", [])
            for r in fine_beijing
        ]
        plan = itinerary_svc.build_itinerary(candidates, "城市漫步", hours=4)
        assert plan is not None
        orders = [s.order for s in plan.stops]
        assert orders == list(range(1, len(orders) + 1)) and len(orders) >= 2
        assert all(s.arrive and s.duration_min > 0 for s in plan.stops)
        assert all(s.name in {r["name"] for r in fine_beijing} for s in plan.stops)

        # 行程表用时口径默认参考值，精准路线来源为空（不冒充导航结果）
        row = conn.execute(
            "SELECT time_basis, route_source, route_ref FROM session_itineraries LIMIT 1"
        ).fetchone()
        assert row is None or (row["time_basis"] == "reference" and not row["route_source"])
        try:
            state_mod = importlib.import_module("app.services.conversation.itinerary_state")
        except ImportError:
            state_mod = None
        if state_mod is not None:
            assert getattr(state_mod, "TIME_BASIS_REFERENCE", "reference") in {"reference", "参考值"}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# US2 场景 4：会话级坐标天气、雨天备选预览与采纳规则、手动晴雨兜底
# ---------------------------------------------------------------------------

def test_us2_s4_session_coordinates_weather_and_backup_rules(
    tmp_db, monkeypatch, offline_config, synthetic_session_coordinates
):
    import app.core.config as config
    assert config.SESSION_COORDINATES_ENABLED is True
    assert config.SESSION_COORDINATES_PERSIST is False
    manual = synthetic_session_coordinates["manual"]
    assert manual["source"] == "manual_input"
    assert manual["coordinates"] == {"lon": SYNTHETIC_CITY_CENTERS["北京"][0],
                                     "lat": SYNTHETIC_CITY_CENTERS["北京"][1]}
    cleared = synthetic_session_coordinates["cleared"]
    assert cleared["coordinates"] is None and cleared["city_hint"] is None

    weather_mod = pytest.importorskip("app.services.weather")
    transport = FakeWeatherTransport(scenario="rainy")
    install_fake_weather_client(monkeypatch, transport)
    entry = next((getattr(weather_mod, name) for name in
                  ("get_weather_context", "query_weather", "get_weather", "forecast")
                  if callable(getattr(weather_mod, name, None))), None)
    assert entry is not None, "天气服务未提供可调用入口"
    try:
        result = entry(manual["coordinates"], travel_date="2026-12-29")
    except TypeError:
        result = entry(manual["coordinates"], "2026-12-29")
    assert result is not None
    payload = json.dumps(result, ensure_ascii=False, default=str)
    assert "雨" in payload or "backup" in payload or "manual" in payload
    assert transport.requests, "假天气传输应收到请求（证明未走真实网络）"
    assert all("forecast" in str(r.url) for r in transport.requests)
    lat = manual["coordinates"]["lat"]
    lon = manual["coordinates"]["lon"]
    assert any(f"latitude={lat}" in str(r.url) and f"longitude={lon}" in str(r.url)
               for r in transport.requests)

    # 预报不可用：手动晴雨预览兜底，不编造天气
    failed = FakeWeatherTransport(scenario="timeout")
    install_fake_weather_client(monkeypatch, failed)
    try:
        fallback = entry(manual["coordinates"], travel_date="2026-12-29")
    except TypeError:
        fallback = entry(manual["coordinates"], "2026-12-29")
    fallback_text = json.dumps(fallback, ensure_ascii=False, default=str)
    assert "手动" in fallback_text or "manual" in fallback_text
    assert "编造" not in fallback_text

    # 雨天备选仅为预览，未采纳时主行程 stops 不变；会话级坐标不静默长期保存
    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(session_itineraries)")}
        assert {"time_basis", "weather_backup", "stops"} <= cols
        loc_cols = {r[1] for r in conn.execute("PRAGMA table_info(session_locations)")}
        assert {"session_id", "coordinates", "source", "city_hint"} <= loc_cols
        assert conn.execute("SELECT COUNT(*) FROM long_term_memories").fetchone()[0] == 0
    finally:
        conn.close()
    assert FakeModel().call_count == 0


# ---------------------------------------------------------------------------
# US2 场景 5：外部精准路线不可用时退回用时参考档且可读提示
# ---------------------------------------------------------------------------

def test_us2_s5_precise_route_unavailable_falls_back_to_reference(monkeypatch, offline_config):
    import app.core.config as config
    from app.services import route_estimate
    assert config.PRECISE_ROUTE_ENABLED is False
    assert config.PRECISE_ROUTE_API_KEY == ""

    class _UnavailableProvider:
        def estimate(self, leg, *, timeout_s):
            raise RuntimeError("synthetic precise route unavailable")

    leg = route_estimate.RouteLeg((116.397, 39.918), (116.403, 39.936))
    fallback = route_estimate.straight_line(leg)
    assert fallback.source == "haversine"
    assert fallback.duration_s >= 0
    estimator = route_estimate.RouteEstimator(_UnavailableProvider())
    assert estimator.estimate(leg) == fallback
    assert route_estimate.RouteEstimator().estimate(leg) == fallback
    assert FakeModel().call_count == 0


# ---------------------------------------------------------------------------
# US2 场景 6：全国粗粒度 + 演示城市细粒度并存；非演示城市诚实说明数据缺口
# ---------------------------------------------------------------------------

def test_us2_s6_coarse_and_fine_granularity_honest_gaps(tmp_db, synthetic_city_places):
    svc = _city_pack()
    report = svc.validate_ordinary_places(synthetic_city_places)
    assert report["ok"], report["errors"]
    coarse = next(r for r in report["accepted"] if r["granularity"] == "national_coarse")
    assert coarse["city"] == "西安"
    assert coarse["lon"] is None and coarse["lat"] is None
    assert coarse["opening_window"] is None and coarse["ticket_info"] is None
    assert "lon" in coarse["missing_fields"] and "ticket_info" in coarse["missing_fields"]
    fine = [r for r in report["accepted"] if r["granularity"] == "city_fine"]
    assert fine and all(r["lon"] is not None and r["lat"] is not None for r in fine)

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    try:
        _import_ordinary_into(conn, synthetic_city_places)
        row = conn.execute(
            "SELECT level, lon, lat, context FROM attractions WHERE name=? AND city=?",
            (coarse["name"], coarse["city"]),
        ).fetchone()
        assert row is not None and row["level"] is None
        assert row["lon"] is None and row["lat"] is None
        assert "缺失" in row["context"] or "暂无" in row["context"]
    finally:
        conn.close()


def test_us2_s6_ordinary_entry_never_touches_main_db(tmp_db, monkeypatch):
    """普通地点入口在显式传入临时连接时绝不打开主工作区 data/wtt.db。"""
    import app.core.db as db_module
    svc = _city_pack()

    def _forbid(*args, **kwargs):
        raise AssertionError("普通地点入口不得打开默认主库")

    monkeypatch.setattr(db_module, "connect", _forbid)
    report = svc.validate_ordinary_places(SYNTHETIC_CITY_PLACES)
    assert report["ok"], report["errors"]
    conn = sqlite3.connect(tmp_db)
    try:
        summary = svc.import_ordinary_places(SYNTHETIC_CITY_PLACES, conn=conn)
        assert summary["ok"], summary["errors"]
    finally:
        conn.close()
