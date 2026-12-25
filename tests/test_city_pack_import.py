"""城市数据包导入服务 import_pack 的 TDD 契约测试（全部在临时库/临时目录运行）。

当前 import_pack 尚未实现：所有用例在运行时调用 city_pack.import_pack 失败
（AttributeError），确保 pytest 收集正常且无 collection error。
"""
import csv
import json
from pathlib import Path

from app.core import db
from app.services import cities, city_pack, itinerary_flow, recommend

REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_WTT_DB = REPO_ROOT / "data" / "wtt.db"
DATASET_NAMES = city_pack.DATASET_NAMES
HEADERS = city_pack.HEADERS


def _write_csv(path, ds, rows):
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(HEADERS[ds])
        for row in rows:
            writer.writerow([row.get(col, "") for col in HEADERS[ds]])


def _make_pack(pack_dir, city, attractions=None, transport=None, crowd_index=None,
               missing_reasons=None):
    """按给定行构造合法数据包；未提供行且未显式 missing 的数据集默认标 missing。"""
    pack_dir = Path(pack_dir)
    pack_dir.mkdir(parents=True, exist_ok=True)
    rows_map = {
        "attractions": attractions,
        "transport": transport,
        "crowd_index": crowd_index,
    }
    missing_reasons = dict(missing_reasons or {})
    for ds, rows in rows_map.items():
        if rows is not None and ds not in missing_reasons:
            _write_csv(pack_dir / f"{ds}.csv", ds, rows)

    datasets = {}
    for ds in DATASET_NAMES:
        if ds in missing_reasons:
            datasets[ds] = {"missing": True, "reason": missing_reasons[ds]}
        elif rows_map[ds] is not None:
            datasets[ds] = {
                "file": f"{ds}.csv",
                "source": "测试官方文旅开放数据平台",
                "retrieved_at": "2026-12-25",
            }
        else:
            datasets[ds] = {"missing": True, "reason": f"测试未提供 {ds} 数据集"}

    manifest = {
        "schema_version": city_pack.SCHEMA_VERSION,
        "city": city,
        "datasets": datasets,
    }
    (pack_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    return pack_dir


def _attr(name, city, district, level="4A", address="测试地址1号",
          lon="", lat="", ticket_free="1", price_high="", price_low=""):
    return {
        "name": name, "city": city, "district": district, "level": level,
        "address": address, "lon": lon, "lat": lat, "ticket_free": ticket_free,
        "price_high": price_high, "price_low": price_low,
    }


def _trans(name, city, district="东区", metro="", level="4A", bus=""):
    return {
        "attraction_name": name, "city": city, "district": district,
        "level": level, "metro": metro, "bus": bus, "highway": "",
        "branch_road": "", "airport": "", "railway": "", "town": "",
    }


def _crowd(name, city, saturation, ts="2026-12-25T10:00:00"):
    return {"name": name, "city": city, "saturation": saturation, "ts": ts}


def _count_rows(table, city=None):
    sql = f"SELECT COUNT(*) FROM {table}"
    params = ()
    if city is not None:
        sql += " WHERE city=?"
        params = (city,)
    with db.connect() as conn:
        return conn.execute(sql, params).fetchone()[0]


def _table_snapshot():
    with db.connect() as conn:
        return {
            t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY id").fetchall()]
            for t in DATASET_NAMES
        }


def _city_entry(city):
    for item in cities.list_cities():
        if item["city"] == city:
            return item
    return None


def test_import_basic_registry_and_recommend(seed_beijing, tmp_path):
    city = "宜城"
    attractions = [
        _attr("宜城山林公园", city, "东区", "4A", lon="111.20", lat="30.60",
              price_high="60", price_low="40"),
        _attr("宜城博物馆", city, "东区", "4A", lon="111.21", lat="30.61",
              ticket_free="1"),
        _attr("宜城古街", city, "东区", "3A", lon="111.22", lat="30.62"),
        _attr("宜城湖景区", city, "西区", "4A", lon="111.30", lat="30.70",
              price_high="30", price_low="20"),
        _attr("宜城植物园", city, "西区", "3A", lon="111.31", lat="30.71"),
    ]
    transport = [
        _trans("宜城山林公园", city, "东区", metro="地铁1号线", bus="1路"),
        _trans("宜城博物馆", city, "东区", metro="地铁2号线", bus="2路"),
        _trans("宜城古街", city, "东区", metro="地铁3号线", bus="3路"),
        _trans("宜城湖景区", city, "西区", metro="地铁4号线", bus="4路"),
    ]
    crowd = [
        _crowd("宜城山林公园", city, "42.5"),
        _crowd("宜城博物馆", city, "18"),
        _crowd("宜城湖景区", city, "66.25"),
    ]
    pack_dir = _make_pack(tmp_path / "basic_pack", city, attractions, transport, crowd)

    r = city_pack.import_pack(pack_dir)

    assert r["ok"] is True
    assert r["city"] == city
    assert r["counts"]["attractions"]["inserted"] == 5
    assert r["counts"]["transport"]["inserted"] == 4
    assert r["counts"]["crowd_index"]["inserted"] == 3
    assert r["missing_datasets"] == []

    assert city in cities.city_names()
    entry = _city_entry(city)
    assert entry is not None and entry["count"] == 5
    assert "东区" in entry["districts"] and "西区" in entry["districts"]
    assert city in cities.supported_description()
    assert cities.is_supported(city) is True
    assert cities.resolve_city("宜城东区") == city

    items = recommend.load_candidates(city=city)
    assert items and all(item.city == city for item in items)
    by_name = {item.name: item for item in items}
    assert by_name["宜城山林公园"].has_metro is True
    assert by_name["宜城山林公园"].crowd == 42.5
    assert by_name["宜城古街"].crowd is None

    pack_names = {row["name"] for row in attractions}
    cands = itinerary_flow.build_candidates(
        {"primary": "探索/新奇", "destination": city}, city=city
    )
    assert isinstance(cands, list) and cands
    assert all(c[0] in pack_names for c in cands)


def test_import_idempotent_preserves_coords(seed_beijing, tmp_path):
    city = "恒城"
    attractions = [
        _attr("恒城公园", city, "北区", "4A", lon="", lat=""),
        _attr("恒城古寺", city, "北区", "3A", lon="", lat=""),
        _attr("恒城湿地", city, "南区", "4A", lon="", lat=""),
    ]
    transport = [
        _trans("恒城公园", city, "北区", metro="地铁5号线"),
        _trans("恒城古寺", city, "北区", bus="10路"),
        _trans("恒城湿地", city, "南区", metro="地铁6号线"),
    ]
    crowd = [_crowd("恒城公园", city, "33"), _crowd("恒城湿地", city, "41")]
    pack_dir = _make_pack(tmp_path / "idem_pack", city, attractions, transport, crowd)

    r1 = city_pack.import_pack(pack_dir)
    assert r1["ok"] is True

    with db.connect() as conn:
        conn.execute(
            "UPDATE attractions SET lon=?, lat=? WHERE name=? AND city=?",
            (110.123, 30.456, "恒城古寺", city),
        )

    r2 = city_pack.import_pack(pack_dir)
    assert r2["ok"] is True
    assert r2["counts"]["attractions"] == {"inserted": 0, "updated": 0, "unchanged": 3}
    assert r2["counts"]["transport"] == {"inserted": 0, "updated": 0, "unchanged": 3}
    assert r2["counts"]["crowd_index"] == {"inserted": 0, "updated": 0, "unchanged": 2}

    assert _count_rows("attractions", city) == 3
    assert _count_rows("transport", city) == 3
    assert _count_rows("crowd_index", city) == 2
    with db.connect() as conn:
        row = conn.execute(
            "SELECT lon, lat FROM attractions WHERE name=? AND city=?",
            ("恒城古寺", city),
        ).fetchone()
    assert row is not None and row["lon"] == 110.123 and row["lat"] == 30.456


def test_import_updates_changed_level(seed_beijing, tmp_path):
    city = "更新城"
    attractions = [
        _attr("更新城一景", city, "中城区", "4A", lon="112.0", lat="31.0"),
        _attr("更新城二景", city, "中城区", "3A", lon="112.1", lat="31.1"),
        _attr("更新城三景", city, "外城区", "3A", lon="112.2", lat="31.2"),
    ]
    transport = [_trans(a["name"], city, a["district"], metro="地铁1号线") for a in attractions]
    crowd = [_crowd(a["name"], city, "25") for a in attractions]
    pack_dir = _make_pack(tmp_path / "upd_pack", city, attractions, transport, crowd)

    r1 = city_pack.import_pack(pack_dir)
    assert r1["ok"] is True

    # 仅变更 1 行 level（4A -> 5A），其余不变
    attractions[0]["level"] = "5A"
    _write_csv(pack_dir / "attractions.csv", "attractions", attractions)

    r2 = city_pack.import_pack(pack_dir)
    assert r2["ok"] is True
    assert r2["counts"]["attractions"]["inserted"] == 0
    assert r2["counts"]["attractions"]["updated"] == 1
    assert r2["counts"]["attractions"]["unchanged"] == 2
    assert r2["counts"]["transport"]["unchanged"] == 3
    assert r2["counts"]["crowd_index"]["unchanged"] == 3
    with db.connect() as conn:
        row = conn.execute(
            "SELECT level FROM attractions WHERE name=? AND city=?",
            ("更新城一景", city),
        ).fetchone()
    assert row is not None and row["level"] == "5A"


def test_import_missing_datasets_degrade(tmp_db, tmp_path):
    city = "简城"
    attractions = [
        _attr("简城老街", city, "旧城区", "3A", lon="", lat=""),
        _attr("简城广场", city, "旧城区", "4A", lon="", lat=""),
        _attr("简城山寺", city, "山区", "3A", lon="", lat=""),
        _attr("简城湖畔", city, "湖区", "4A", lon="", lat=""),
    ]
    pack_dir = _make_pack(
        tmp_path / "missing_pack", city, attractions=attractions,
        missing_reasons={
            "transport": "官方未公开交通数据集",
            "crowd_index": "官方未公开客流数据集",
        },
    )

    r = city_pack.import_pack(pack_dir)
    assert r["ok"] is True
    assert r["missing_datasets"] == ["transport", "crowd_index"]
    assert r["counts"]["attractions"]["inserted"] == 4
    assert r["counts"]["transport"] == {"inserted": 0, "updated": 0, "unchanged": 0}
    assert r["counts"]["crowd_index"] == {"inserted": 0, "updated": 0, "unchanged": 0}

    assert _count_rows("attractions", city) == 4
    assert _count_rows("transport", city) == 0
    assert _count_rows("crowd_index", city) == 0

    items = recommend.load_candidates(city=city)
    assert len(items) == 4 and all(not i.has_metro and i.crowd is None for i in items)
    cands = itinerary_flow.build_candidates(
        {"primary": "探索/新奇", "destination": city}, city=city
    )
    assert isinstance(cands, list)


def test_import_reference_existing_in_db(tmp_db, tmp_path):
    city = "宜城"
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO attractions (name, city, level, district, lon, lat) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("宜城A景点", city, "4A", "东区", 111.5, 30.5),
        )
    cities.invalidate()

    pack_dir = _make_pack(
        tmp_path / "ref_db_pack", city,
        transport=[_trans("宜城A景点", city, "东区", metro="地铁9号线")],
        missing_reasons={"attractions": "景区名录已在目标库，本包仅补充交通"},
    )

    r = city_pack.import_pack(pack_dir)
    assert r["ok"] is True
    assert r["counts"]["transport"]["inserted"] == 1
    assert r["counts"]["attractions"] == {"inserted": 0, "updated": 0, "unchanged": 0}
    assert "attractions" in r["missing_datasets"]

    with db.connect() as conn:
        rows = conn.execute(
            "SELECT metro FROM transport WHERE attraction_name=? AND city=?",
            ("宜城A景点", city),
        ).fetchall()
    assert len(rows) == 1 and rows[0]["metro"] == "地铁9号线"
    assert _count_rows("attractions", city) == 1


def test_import_missing_reference_rolls_back(tmp_db, tmp_path):
    city = "回滚城"
    attractions = [
        _attr("回滚湖", city, "河东区"),
        _attr("回滚山", city, "河东区"),
        _attr("回滚塔", city, "河西区"),
    ]
    transport = [
        _trans("回滚湖", city, "河东区", metro="地铁1号线"),
        _trans("不存在的景点XYZ", city, "河东区", metro="地铁2号线"),
    ]
    pack_dir = _make_pack(tmp_path / "bad_ref_pack", city, attractions, transport)

    r = city_pack.import_pack(pack_dir)
    assert r["ok"] is False
    assert r["errors"] and any(e.get("code") == "missing_reference" for e in r["errors"])

    assert _count_rows("attractions", city) == 0
    assert _count_rows("transport", city) == 0
    assert _count_rows("crowd_index", city) == 0
    with db.connect() as conn:
        names = {row[0] for row in conn.execute("SELECT name FROM attractions").fetchall()}
    assert not ({"回滚湖", "回滚山", "回滚塔"} & names)
    assert city not in cities.city_names()


def test_import_validation_failure_zero_write(seed_beijing, tmp_path):
    assert not REPO_WTT_DB.exists()
    city = "坏包城"
    attractions = [
        _attr("坏包城一景", city, "东区", level="9A"),
        _attr("坏包城二景", city, "西区", level="4A"),
    ]
    transport = [_trans("坏包城一景", city, "东区", metro="地铁1号线")]
    pack_dir = _make_pack(tmp_path / "invalid_pack", city, attractions, transport)

    before_tables = _table_snapshot()
    before_cities = list(cities.city_names())

    r = city_pack.import_pack(pack_dir)
    assert r["ok"] is False
    assert r["errors"]

    assert _table_snapshot() == before_tables
    assert cities.city_names() == before_cities
    assert not REPO_WTT_DB.exists()


def test_import_sqlite_error_rolls_back(tmp_db, tmp_path):
    city = "触发城"
    with db.connect() as conn:
        conn.execute(
            "CREATE TRIGGER fail_transport_insert BEFORE INSERT ON transport "
            "BEGIN SELECT RAISE(ABORT, 'boom'); END"
        )

    attractions = [
        _attr("触发城公园", city, "新东区"),
        _attr("触发城广场", city, "新东区"),
        _attr("触发城山林", city, "新西区"),
    ]
    transport = [
        _trans("触发城公园", city, "新东区", metro="地铁1号线"),
        _trans("触发城广场", city, "新东区", metro="地铁2号线"),
    ]
    pack_dir = _make_pack(tmp_path / "trigger_pack", city, attractions, transport)

    # 导入期触发 sqlite3.IntegrityError，不得向调用方抛裸异常
    r = city_pack.import_pack(pack_dir)
    assert r["ok"] is False
    assert r["errors"]

    assert _count_rows("attractions", city) == 0
    assert _count_rows("transport", city) == 0
    assert _count_rows("crowd_index", city) == 0
    assert city not in cities.city_names()


def test_import_same_name_attraction_isolated(tmp_db, tmp_path):
    city_a, city_b = "甲城", "乙城"
    pack_a = _make_pack(
        tmp_path / "pack_a", city_a,
        attractions=[_attr("人民公园", city_a, "中心区")],
        transport=[_trans("人民公园", city_a, "中心区", metro="地铁1号线")],
        crowd_index=[_crowd("人民公园", city_a, "20")],
    )
    pack_b = _make_pack(
        tmp_path / "pack_b", city_b,
        attractions=[_attr("人民公园", city_b, "中心区")],
        transport=[_trans("人民公园", city_b, "中心区", metro="")],
        crowd_index=[_crowd("人民公园", city_b, "88.5")],
    )

    ra = city_pack.import_pack(pack_a)
    rb = city_pack.import_pack(pack_b)
    assert ra["ok"] is True and rb["ok"] is True

    ca = recommend.load_candidates(city=city_a)
    cb = recommend.load_candidates(city=city_b)
    assert len(ca) == 1 and len(cb) == 1
    assert ca[0].city == city_a and cb[0].city == city_b
    assert ca[0].has_metro is True and cb[0].has_metro is False
    assert ca[0].crowd == 20 and cb[0].crowd == 88.5

    ba = itinerary_flow.build_candidates({"destination": city_a}, city=city_a)
    bb = itinerary_flow.build_candidates({"destination": city_b}, city=city_b)
    assert ba and bb
    assert ba[0][0] == "人民公园" and ba[0][7] == "地铁1号线"
    assert bb[0][0] == "人民公园" and bb[0][7] == ""


def test_import_chengdu_demo_pack_and_repeat(seed_beijing, tmp_path):
    pack_dir = Path("data/city-packs/chengdu")
    with (pack_dir / "attractions.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    expected_count = len(rows)
    expected_names = {r["name"] for r in rows}
    assert expected_count == 103

    r1 = city_pack.import_pack(pack_dir)
    assert r1["ok"] is True
    assert r1["missing_datasets"] == ["transport", "crowd_index"]
    assert r1["counts"]["attractions"]["inserted"] == expected_count

    assert "成都" in cities.city_names()
    entry = _city_entry("成都")
    assert entry is not None and entry["count"] == expected_count
    assert cities.is_supported("成都") is True
    assert cities.resolve_city("武侯区") == "成都"
    assert cities.resolve_city("成都") == "成都"

    items = recommend.load_candidates(city="成都")
    assert items and all(item.city == "成都" for item in items)

    cands = itinerary_flow.build_candidates({"primary": "探索/新奇", "destination": "成都"})
    assert cands and all(c[0] in expected_names for c in cands)
    assert _count_rows("transport", "成都") == 0
    assert _count_rows("crowd_index", "成都") == 0

    r2 = city_pack.import_pack(pack_dir)
    assert r2["ok"] is True
    assert r2["counts"]["attractions"] == {
        "inserted": 0, "updated": 0, "unchanged": expected_count,
    }
    assert r2["counts"]["transport"] == {"inserted": 0, "updated": 0, "unchanged": 0}
    assert r2["counts"]["crowd_index"] == {"inserted": 0, "updated": 0, "unchanged": 0}
    assert _count_rows("attractions", "成都") == expected_count


# ---------------------------------------------------------------------------
# CLI（app.scripts.import_city_pack）追加用例
# ---------------------------------------------------------------------------

import os
import subprocess
import sys

from app.scripts import import_city_pack as cli


def test_cli_main_import_idempotent(tmp_db, tmp_path):
    city = "CLI城"
    attractions = [
        _attr("CLI城公园", city, "东区", "4A"),
        _attr("CLI城博物馆", city, "西区", "3A"),
        _attr("CLI城古街", city, "南区", "4A"),
    ]
    transport = [_trans("CLI城公园", city, "东区", metro="地铁1号线")]
    pack_dir = _make_pack(
        tmp_path / "cli_pack", city, attractions, transport,
        missing_reasons={"crowd_index": "测试不提供客流"},
    )

    assert not REPO_WTT_DB.exists()
    rc1 = cli.main(["--pack", str(pack_dir)])
    assert rc1 == 0
    assert _count_rows("attractions", city) == len(attractions)
    assert _count_rows("transport", city) == len(transport)

    rc2 = cli.main(["--pack", str(pack_dir)])
    assert rc2 == 0
    assert _count_rows("attractions", city) == len(attractions)
    assert _count_rows("transport", city) == len(transport)
    assert not REPO_WTT_DB.exists()


def test_cli_main_bad_pack_zero_write(tmp_db, tmp_path, capsys):
    city = "CLI坏城"
    attractions = [
        _attr("CLI坏城一景", city, "东区", level="9A"),
        _attr("CLI坏城二景", city, "西区", level="4A"),
    ]
    pack_dir = _make_pack(tmp_path / "cli_bad_pack", city, attractions=attractions)

    before = _table_snapshot()
    rc = cli.main(["--pack", str(pack_dir)])
    out = capsys.readouterr().out

    assert rc == 1
    assert "invalid_enum" in out and "ok=False" in out
    assert _table_snapshot() == before
    assert _count_rows("attractions", city) == 0
    assert not REPO_WTT_DB.exists()


def test_cli_subprocess_check_only(tmp_path):
    chengdu = REPO_ROOT / "data" / "city-packs" / "chengdu"
    assert not REPO_WTT_DB.exists()

    env = dict(os.environ)
    env.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
    proc_ok = subprocess.run(
        [sys.executable, "-m", "app.scripts.import_city_pack",
         "--pack", str(chengdu), "--check-only"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=60, env=env,
    )
    assert not REPO_WTT_DB.exists()
    assert proc_ok.returncode == 0, proc_ok.stdout + proc_ok.stderr
    assert "ok=True" in proc_ok.stdout and "成都" in proc_ok.stdout

    bad_dir = _make_pack(
        tmp_path / "cli_sub_bad", "测试城",
        attractions=[_attr("测试城景区", "测试城", "东区", level="9A")],
    )
    proc_bad = subprocess.run(
        [sys.executable, "-m", "app.scripts.import_city_pack",
         "--pack", str(bad_dir), "--check-only"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=60, env=env,
    )
    assert proc_bad.returncode == 1
    assert "invalid_enum" in proc_bad.stdout
    assert not REPO_WTT_DB.exists()
