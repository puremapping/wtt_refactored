"""T011：跨城市同名景点/同名区名隔离与来源追溯测试（import_pack 全链路）

全部在 tmp_db 临时库与 tmp_path 临时数据包目录上运行，不碰真实 data/wtt.db。
"""
import csv
import json
from pathlib import Path

import pytest

from app.services import agent_facts, cities as cities_svc, city_pack, itinerary_flow
from app.services import recommend as rec_svc
from app.services.itinerary import build_itinerary

REPO_ROOT = Path(__file__).resolve().parents[1]

CITY_A = "临城"
CITY_B = "安城"

# 城市 A 的景区：name, district, level, address, lon, lat, metro, saturation
_SPOTS_A = [
    ("人民公园", "东新区", "4A", "临城人民路1号", 120.10, 30.20, "地铁A1号线", 11.0),
    ("A独景", "同新区", "4A", "临城同新路8号", 120.11, 30.21, "地铁A3号线", 20.0),
    ("临城博物馆", "东新区", "3A", "临城文化路2号", 120.12, 30.22, "", 15.0),
    ("中心广场", "东新区", "3A", "临城广场街3号", 120.13, 30.23, "地铁A2号线", 25.0),
]

# 城市 B 的景区：与 A 共享「人民公园」「中心广场」「同新区」，且参数明显不同
_SPOTS_B = [
    ("人民公园", "西新区", "4A", "安城人民路99号", 121.40, 31.20, "地铁B9号线", 88.0),
    ("B独景", "同新区", "5A", "安城同新路66号", 121.41, 31.21, "地铁B8号线", 77.0),
    ("安城博物馆", "西新区", "3A", "安城文化路99号", 121.42, 31.22, "", 66.0),
    ("中心广场", "西新区", "3A", "安城广场街99号", 121.43, 31.23, "", 55.0),
]

A_NAMES = {r[0] for r in _SPOTS_A}
B_NAMES = {r[0] for r in _SPOTS_B}
A_DISTRICT_BY_NAME = {r[0]: r[1] for r in _SPOTS_A}
B_DISTRICT_BY_NAME = {r[0]: r[1] for r in _SPOTS_B}


def _write_csv(path, ds, rows):
    headers = city_pack.HEADERS[ds]
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(headers)
        for row in rows:
            writer.writerow([row.get(col, "") for col in headers])


def _make_pack(pack_dir, city, spots):
    pack_dir = Path(pack_dir)
    pack_dir.mkdir(parents=True, exist_ok=True)

    attractions = []
    transport = []
    crowd_index = []
    for name, district, level, address, lon, lat, metro, sat in spots:
        attractions.append({
            "name": name, "city": city, "district": district, "level": level,
            "address": address, "lon": lon, "lat": lat, "ticket_free": 1,
            "price_high": "", "price_low": "",
        })
        transport.append({
            "attraction_name": name, "city": city, "district": district,
            "level": level, "metro": metro, "bus": "", "highway": "",
            "branch_road": "", "airport": "", "railway": "", "town": "",
        })
        crowd_index.append({
            "name": name, "city": city, "saturation": sat,
            "ts": "2026-12-25T10:00:00",
        })

    for ds, rows in (("attractions", attractions),
                     ("transport", transport),
                     ("crowd_index", crowd_index)):
        _write_csv(pack_dir / f"{ds}.csv", ds, rows)

    manifest = {
        "schema_version": city_pack.SCHEMA_VERSION,
        "city": city,
        "datasets": {
            ds: {
                "file": f"{ds}.csv",
                "source": f"{city}测试文旅开放数据平台",
                "retrieved_at": "2026-12-25",
            }
            for ds in city_pack.DATASET_NAMES
        },
    }
    (pack_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    return pack_dir


@pytest.fixture()
def two_city_packs(tmp_db, tmp_path):
    """在临时库导入两城合成数据包。"""
    pack_a = _make_pack(tmp_path / "pack_a", CITY_A, _SPOTS_A)
    pack_b = _make_pack(tmp_path / "pack_b", CITY_B, _SPOTS_B)
    ra = city_pack.import_pack(pack_a)
    rb = city_pack.import_pack(pack_b)
    assert ra["ok"] is True, f"城市 A 数据包导入失败: {ra}"
    assert rb["ok"] is True, f"城市 B 数据包导入失败: {rb}"
    cities_svc.invalidate()
    return {"pack_a": pack_a, "pack_b": pack_b}


def test_same_name_spot_crowd_metro_and_fields_isolated(two_city_packs):
    """同名「人民公园」的 crowd/交通来源隔离；「中心广场」验证 has_metro 隔离。"""
    cand_a = rec_svc.load_candidates(city=CITY_A)
    cand_b = rec_svc.load_candidates(city=CITY_B)

    assert {i.name for i in cand_a} == A_NAMES
    assert {i.name for i in cand_b} == B_NAMES
    assert all(i.city == CITY_A for i in cand_a)
    assert all(i.city == CITY_B for i in cand_b)

    by_a = {i.name: i for i in cand_a}
    by_b = {i.name: i for i in cand_b}

    assert by_a["人民公园"].crowd == 11.0
    assert by_b["人民公园"].crowd == 88.0
    assert by_a["人民公园"].district == "东新区"
    assert by_b["人民公园"].district == "西新区"
    assert by_a["人民公园"].address == "临城人民路1号"
    assert by_b["人民公园"].address == "安城人民路99号"

    # Scored 暴露 has_metro 布尔属性：A 的中心广场有地铁、B 的无地铁，join 不得串城
    assert by_a["人民公园"].has_metro is True
    assert by_b["人民公园"].has_metro is True
    assert by_a["中心广场"].has_metro is True
    assert by_b["中心广场"].has_metro is False

    # metro 具体字符串经 build_candidates 第 8 列返回，核对各自归属城市
    flow_a = itinerary_flow.build_candidates(
        {"primary": "探索/新奇", "destination": CITY_A}, city=CITY_A)
    flow_b = itinerary_flow.build_candidates(
        {"primary": "探索/新奇", "destination": CITY_B}, city=CITY_B)
    metro_a = {c[0]: c[7] for c in flow_a}
    metro_b = {c[0]: c[7] for c in flow_b}
    assert metro_a["人民公园"] == "地铁A1号线"
    assert metro_b["人民公园"] == "地铁B9号线"
    assert metro_a["中心广场"] == "地铁A2号线"
    assert metro_b["中心广场"] == ""


def test_build_candidates_and_itinerary_do_not_mix_cities(two_city_packs):
    """build_candidates 与 build_itinerary 只产出目标城市的景区与坐标/行政区。"""
    for city, expected_names, district_map, lon_range in (
        (CITY_A, A_NAMES, A_DISTRICT_BY_NAME, (119.9, 120.3)),
        (CITY_B, B_NAMES, B_DISTRICT_BY_NAME, (121.2, 121.6)),
    ):
        cand = itinerary_flow.build_candidates(
            {"primary": "探索/新奇", "destination": city}, city=city)
        names = [c[0] for c in cand]
        assert names and set(names) == expected_names
        # 经 profile 目的地解析城市的分支同样不得串城
        cand_by_profile = itinerary_flow.build_candidates(
            {"primary": "探索/新奇", "destination": city})
        assert {c[0] for c in cand_by_profile} == expected_names

        it = build_itinerary(cand, "探索/新奇", hours=8)
        assert it.stops
        for stop in it.stops:
            assert stop.name in expected_names
            assert district_map[stop.name] == stop.district
            assert stop.lon is not None and lon_range[0] <= stop.lon <= lon_range[1]

    it_a = build_itinerary(
        itinerary_flow.build_candidates(
            {"primary": "探索/新奇", "destination": CITY_A}, city=CITY_A),
        "探索/新奇", hours=8,
    )
    assert "B独景" not in {s.name for s in it_a.stops}
    assert "安城博物馆" not in {s.name for s in it_a.stops}


def test_city_registry_districts_isolated(two_city_packs):
    """城市注册表 districts 按城市归属：共有「同新区」，独有区互不串。"""
    registry = {c["city"]: c for c in cities_svc.list_cities()}
    assert CITY_A in registry and CITY_B in registry

    districts_a = set(registry[CITY_A]["districts"])
    districts_b = set(registry[CITY_B]["districts"])

    assert districts_a == {"东新区", "同新区"}
    assert districts_b == {"西新区", "同新区"}
    assert "同新区" in districts_a and "同新区" in districts_b
    assert "西新区" not in districts_a
    assert "东新区" not in districts_b


def test_agent_facts_only_return_target_city(two_city_packs):
    """fetch_facts 只返回目标城市事实，且共有区名过滤不跨城。"""
    facts_a = agent_facts.fetch_facts(CITY_A, "有什么")
    names_a = {f["name"] for f in facts_a}
    assert names_a == A_NAMES
    assert "人民公园" in names_a and "A独景" in names_a
    assert "B独景" not in names_a and "安城博物馆" not in names_a

    facts_b = agent_facts.fetch_facts(CITY_B, "有什么")
    names_b = {f["name"] for f in facts_b}
    assert names_b == B_NAMES
    assert "人民公园" in names_b and "B独景" in names_b
    assert "A独景" not in names_b and "临城博物馆" not in names_b

    # 两城共有区「同新区」：限定 A 查询只返回 A 在同新区的景点
    facts_shared = agent_facts.fetch_facts(CITY_A, "同新区有什么")
    assert {f["name"] for f in facts_shared} == {"A独景"}


def test_chengdu_pack_manifest_and_design_doc_traceability():
    """追溯元数据与设计文档只读检查（仓库真实文件，当前应通过）。"""
    manifest_path = REPO_ROOT / "data" / "city-packs" / "chengdu" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    datasets = manifest["datasets"]

    attractions_ds = datasets["attractions"]
    assert isinstance(attractions_ds.get("source"), str) and attractions_ds["source"].strip()
    assert (isinstance(attractions_ds.get("retrieved_at"), str)
            and attractions_ds["retrieved_at"].strip())

    for ds in ("transport", "crowd_index"):
        entry = datasets[ds]
        assert entry.get("missing") is True
        assert isinstance(entry.get("reason"), str) and entry["reason"].strip()

    design_text = (REPO_ROOT / "docs" / "design" / "DESIGN-city-data-pack.md").read_text(
        encoding="utf-8")
    assert "retrieved_at" in design_text
    assert "missing_reference" in design_text
    assert "attractions.csv" in design_text
