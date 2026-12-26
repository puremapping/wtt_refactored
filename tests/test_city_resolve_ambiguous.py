"""T010：跨城市同名/同简称区名的 resolve_city 歧义测试（TDD 测试先行）

写域说明：只在 tmp_db 临时库直接 INSERT attractions 并调用 cities.invalidate()，
不修改 app/ 实现，不触碰真实 data/wtt.db。

城市名选取「临安」「宁川」：互不包含，且不出现在测试区名/测试文本中，
避免误触发 resolve_city 第 2 步「城市名包含在文本里」。
"""
import sqlite3

from app.services import cities as cities_svc

CITY_A = "临安"
CITY_B = "宁川"

# (city, district, spot_name)
_ROWS = [
    (CITY_A, "朝阳区", "临安朝阳公园"),
    (CITY_A, "鼓楼区", "临安鼓楼广场"),
    (CITY_A, "玄武区", "临安玄武湖"),
    (CITY_B, "朝阳区", "宁川朝阳公园"),
    (CITY_B, "鼓楼县", "宁川鼓楼古城"),
]


def _seed_cities(db_file):
    """向临时库插入两城数据：共有「朝阳区」、简称同为「鼓楼」的「鼓楼区/鼓楼县」，
    以及仅 A 独有的「玄武区」。"""
    conn = sqlite3.connect(db_file)
    for i, (city, district, name) in enumerate(_ROWS, start=1):
        conn.execute(
            "INSERT INTO attractions "
            "(id, name, city, level, district, lon, lat, ticket_free) "
            "VALUES (?,?,?,?,?,?,?,1)",
            (i, name, city, "4A", district, 118.0 + i * 0.01, 32.0 + i * 0.01),
        )
    conn.commit()
    conn.close()
    cities_svc.invalidate()
    return db_file


def test_shared_district_full_name_is_ambiguous(tmp_db):
    """两城都有「朝阳区」：纯区名输入无法唯一确定城市，应返回 None（当前预期红灯）。"""
    _seed_cities(tmp_db)
    assert cities_svc.resolve_city("朝阳区") is None
    assert cities_svc.resolve_city("想去朝阳公园") is None  # 短名「朝阳」同样歧义


def test_short_name_ambiguity_across_district_and_county(tmp_db):
    """「鼓楼区」与「鼓楼县」去后缀简称都是「鼓楼」，命中两城时返回 None（当前预期红灯）。"""
    _seed_cities(tmp_db)
    assert cities_svc.resolve_city("想去鼓楼那边") is None


def test_unique_district_still_resolves(tmp_db):
    """回归保护：只有一城拥有的区名（全称或去后缀短名）仍能正常解析。"""
    _seed_cities(tmp_db)
    assert cities_svc.resolve_city("玄武区") == CITY_A
    assert cities_svc.resolve_city("去玄武") == CITY_A
    assert cities_svc.resolve_city("玄武区") != CITY_B


def test_city_name_takes_precedence_over_district(tmp_db):
    """回归保护：文本同时包含城市名与歧义区名时，第 2 步城市名优先命中。"""
    _seed_cities(tmp_db)
    assert cities_svc.resolve_city("我想去临安朝阳区") == CITY_A
    assert cities_svc.resolve_city("宁川朝阳区一日游") == CITY_B


def test_is_supported_false_for_ambiguous_district(tmp_db):
    """歧义区名不应视为受支持目的地（当前预期红灯）。"""
    _seed_cities(tmp_db)
    assert cities_svc.is_supported("朝阳区") is False
    assert cities_svc.is_supported("想去鼓楼那边") is False


def test_exact_city_and_alias_behavior_unchanged(tmp_db):
    """回归保护：完全等于城市名的匹配、城市别名匹配行为不变。"""
    _seed_cities(tmp_db)
    conn = sqlite3.connect(tmp_db)
    conn.execute(
        "INSERT INTO attractions "
        "(id, name, city, level, district, lon, lat, ticket_free) "
        "VALUES (99, '故宫', '北京', '5A', '东城区', 116.39, 39.91, 0)"
    )
    conn.commit()
    conn.close()
    cities_svc.invalidate()

    assert cities_svc.resolve_city("临安") == CITY_A
    assert cities_svc.resolve_city("宁川") == CITY_B
    assert cities_svc.resolve_city("北京") == "北京"
    assert cities_svc.resolve_city("首都") == "北京"
    assert cities_svc.is_supported("临安") is True
