"""只读端点 `GET /api/evidence` —— 007 US2 T011（API 测试先行）

覆盖 contracts K4/K5、data-model §6.3/§7：
  - 路由存在且返回 200 `CrossCheckResponse`；
  - `city` / `name` / `dimension` 过滤与 `limit` 截取（`total_groups` 为截取前总组数）；
  - 非法 `dimension` 与非法/越界 `limit` 返回 HTTP **400**（不是 FastAPI 默认 422）；
  - 匿名（无登录 cookie）可读且只读（`evidence_records` 行数不变）；
  - 证据导入不扩 `cities.city_names()`，跨城同名对象 `citations` 不串；
  - 既有 OpenAPI 公开路径（如 `POST /api/chat`）契约不变。

零外部网络（TestClient 仅进程内 ASGI）、零 LLM、零真实 `data/wtt.db`（全部走 `tmp_db`）。
"""
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import cities as cities_svc
from app.services import evidence as evidence_svc

BASELINE = Path(__file__).resolve().parent / "baseline" / "openapi-baseline.json"


def _item(city, name, dimension, value, source_name, evidence_type="objective",
          evidence_time="2026-12-20", source_ref=""):
    """构造合法 EvidenceInput（manual 非演示来源，带合法 http URL）。"""
    ref = source_ref or f"ref-{city}-{name}-{dimension}-{source_name}"
    return {
        "city": city,
        "name": name,
        "dimension": dimension,
        "evidence_type": evidence_type,
        "value": value,
        "summary": f"{city}{name}{dimension} 来源 {source_name} 的记录",
        "source_kind": "manual",
        "source_name": source_name,
        "source_url": f"https://example.com/evidence/{abs(hash((city, name, dimension, source_name))) % 100000}",
        "source_ref": ref,
        "evidence_time": evidence_time,
        "time_basis": "collected",
        "credibility": "medium",
        "is_demo": False,
    }


def _seed_payload():
    """两城（成都/北京）各有同名「人民公园」+ 各自第二对象名，多维度证据。"""
    items = []
    for city in ("成都", "北京"):
        for obj in ("人民公园", f"{city}植物园"):
            # 3 个维度组 × 每城 2 个对象名 = 每城 6 组，总计 12 组（≥3 组可测 limit）
            specs = [
                ("ticket_free", "free", "objective"),
                ("level", "4A", "objective"),
                ("experience", "positive", "subjective"),
            ]
            for dim, value, etype in specs:
                for idx, src in enumerate((f"{city}文旅官网", f"{city}导览手册"), start=1):
                    items.append(_item(
                        city, obj, dim, value, f"{src}{idx}",
                        evidence_type=etype,
                        evidence_time=f"2026-12-{10 + idx:02d}",
                    ))
    return {"version": "1.0", "items": items}


@pytest.fixture()
def seeded_client(tmp_db):
    """临时库导入合成证据后返回已就绪的 TestClient（lifespan init_db 也指向 tmp_db）。"""
    result = evidence_svc.import_evidence_batch(_seed_payload())
    assert result["ok"] is True, result
    with TestClient(app) as client:
        yield client


def _evidence_row_count(db_path) -> int:
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM evidence_records").fetchone()[0]
    finally:
        conn.close()


def test_evidence_route_returns_200_and_response_shape(seeded_client):
    """1. 路由已接线返回 200，body 含 ok/filters/total_groups/groups 四键。"""
    resp = seeded_client.get("/api/evidence")
    assert resp.status_code == 200, f"期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    body = resp.json()
    for key in ("ok", "filters", "total_groups", "groups"):
        assert key in body, f"响应缺少键 {key}"
    assert body["ok"] is True
    assert isinstance(body["groups"], list)
    assert isinstance(body["total_groups"], int)


def test_filter_by_city_and_name(seeded_client):
    """2. 按 city 过滤不含北京同名组；city+name 组合只回该 (city, name) 维度组。"""
    resp_city = seeded_client.get("/api/evidence", params={"city": "成都"})
    assert resp_city.status_code == 200
    body_city = resp_city.json()
    assert body_city["ok"] is True
    assert body_city["total_groups"] > 0
    assert all(g["city"] == "成都" for g in body_city["groups"])
    assert not any(g["city"] == "北京" for g in body_city["groups"])

    resp_pair = seeded_client.get(
        "/api/evidence", params={"city": "成都", "name": "人民公园"}
    )
    assert resp_pair.status_code == 200
    body_pair = resp_pair.json()
    assert body_pair["total_groups"] >= 3
    assert len(body_pair["groups"]) == body_pair["total_groups"]
    assert all(
        g["city"] == "成都" and g["name"] == "人民公园" for g in body_pair["groups"]
    )


def test_filter_by_dimension(seeded_client):
    """3. dimension 过滤只回该维度的组。"""
    resp = seeded_client.get("/api/evidence", params={"dimension": "ticket_free"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_groups"] > 0
    assert all(g["dimension"] == "ticket_free" for g in body["groups"])
    assert body["filters"]["dimension"] == "ticket_free"


def test_limit_truncates_groups_not_total_groups(seeded_client):
    """4. limit 只截取返回的 groups，total_groups 保持截取前总组数。"""
    resp_all = seeded_client.get("/api/evidence")
    assert resp_all.status_code == 200
    full_total = resp_all.json()["total_groups"]
    assert full_total >= 3

    resp_one = seeded_client.get("/api/evidence", params={"limit": "1"})
    assert resp_one.status_code == 200
    body_one = resp_one.json()
    assert len(body_one["groups"]) == 1
    assert body_one["total_groups"] == full_total >= 3
    assert body_one["filters"]["limit"] == 1

    # 合法边界 200 不报错
    resp_200 = seeded_client.get("/api/evidence", params={"limit": "200"})
    assert resp_200.status_code == 200
    assert len(resp_200.json()["groups"]) == full_total


def test_invalid_dimension_returns_400_with_detail(seeded_client):
    """5. 非法 dimension 返回 HTTP 400（非 422/200）且 JSON 含 detail。"""
    resp = seeded_client.get("/api/evidence", params={"dimension": "bad_dim"})
    assert resp.status_code == 400
    assert "detail" in resp.json()


@pytest.mark.parametrize("bad_limit", ["0", "-1", "201", "abc"])
def test_invalid_or_out_of_range_limit_returns_400(seeded_client, bad_limit):
    """6. limit ∈ {0, -1, 201, abc} 均返回 HTTP 400（契约要求 400 而非 422）。"""
    resp = seeded_client.get("/api/evidence", params={"limit": bad_limit})
    assert resp.status_code == 400, (
        f"limit={bad_limit!r} 应返回 400（非 422），实际 {resp.status_code}"
    )
    assert "detail" in resp.json()


def test_anonymous_access_without_cookie_is_read_only(seeded_client, tmp_db):
    """7. 不带 cookie/登录态匿名可读（200），请求前后 evidence_records 行数不变。"""
    seeded_client.cookies.clear()
    before_count = _evidence_row_count(tmp_db)
    assert before_count > 0

    with TestClient(app) as anon_client:
        assert len(anon_client.cookies) == 0
        resp = anon_client.get("/api/evidence", params={"city": "成都"})
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

    assert _evidence_row_count(tmp_db) == before_count


def test_import_does_not_expand_cities_and_citations_not_cross_city(tmp_db):
    """8. 导入证据前后 cities.city_names() 不变；成都同名组的 citations 不混入北京记录。"""
    cities_svc.invalidate()
    before_cities = list(cities_svc.city_names())

    result = evidence_svc.import_evidence_batch(_seed_payload())
    assert result["ok"] is True, result
    cities_svc.invalidate()
    after_cities = list(cities_svc.city_names())
    assert after_cities == before_cities

    with TestClient(app) as client:
        resp = client.get(
            "/api/evidence",
            params={"city": "成都", "name": "人民公园", "limit": "50"},
        )
        assert resp.status_code == 200

    groups = resp.json()["groups"]
    assert groups, "成都有合成证据，应返回至少一个维度组"
    for group in groups:
        assert group["city"] == "成都"
        expected_records = evidence_svc.query_evidence(
            city="成都", name="人民公园", dimension=group["dimension"]
        )
        expected_ids = {r["id"] for r in expected_records}
        got_ids = {c["evidence_id"] for c in group["citations"]}
        assert len(group["citations"]) == group["record_count"]
        assert got_ids == expected_ids
        assert all(cid not in {
            r["id"] for r in evidence_svc.query_evidence(city="北京")
        } for cid in got_ids)


def test_existing_openapi_paths_contract_unchanged():
    """9. 既有公开契约未改：POST /api/chat 存在，paths key 集合（除 /api/evidence）与 baseline 一致。"""
    spec = app.openapi()
    assert "/api/chat" in spec["paths"]
    assert "post" in spec["paths"]["/api/chat"]

    with BASELINE.open("r", encoding="utf-8") as f:
        baseline_spec = json.load(f)

    spec_paths = set(spec["paths"].keys()) - {"/api/evidence"}
    baseline_paths = set(baseline_spec["paths"].keys()) - {"/api/evidence"}
    assert spec_paths == baseline_paths


@pytest.mark.parametrize("value", ["--1", "²", "1_0", "1.5", "+", "9" * 5000, "+5"])
def test_api_limit_hardening_invalid_values(seeded_client, value):
    """非 ASCII 数字、下划线、超长数字与正号等非 -?\\d+ 形式统一返回 400。"""
    resp = seeded_client.get("/api/evidence", params={"limit": value})
    assert resp.status_code == 400, f"limit={value!r} 实际返回 {resp.status_code}"
    assert resp.json().get("detail")


def test_api_limit_hardening_leading_zero_and_negative_zero(seeded_client):
    """按 -?\\d+ 口径 '05' 合法（值为 5）返回 200，'-0' 值为 0 越界返回 400。"""
    ok_resp = seeded_client.get("/api/evidence", params={"limit": "05"})
    assert ok_resp.status_code == 200, ok_resp.text
    zero_resp = seeded_client.get("/api/evidence", params={"limit": "-0"})
    assert zero_resp.status_code == 400
    assert zero_resp.json().get("detail")
