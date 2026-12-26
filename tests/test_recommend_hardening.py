#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""US2 推荐输入边界归一化与解释/分项一致性（T010–T014）

覆盖：
  - 强度归一化：越界截断 1..5、布尔/缺失/不可解析回落 3、数字字符串/浮点解析
  - 城市规范化：去空白、空白视为不限城市、未知/非字符串城市返回空列表
  - top_k：仅正整数（整数值浮点/数字字符串可解析），其余返回空列表
  - 7 类动机 × 强度 1..5：reasons 非空、分项和≈总分、to_dict 字段集合不变
  - 排序稳定性：重复调用 / 不同插入顺序结果一致
  - 零理由条目补确定性基础理由，match_reasons/penalties 语义不变
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import app

from app.services import recommend as rec

MOTIVATIONS = (
    "恢复/逃离", "连接/关系", "探索/新奇", "表达/展示",
    "成就/完成", "文化/沉浸", "美食/感官",
)

TO_DICT_FIELDS = {
    "id", "name", "level", "district", "address", "ticket_free",
    "price_high", "price_low", "crowd", "has_metro", "lon", "lat",
    "city", "score", "reasons", "score_breakdown", "match_reasons",
    "penalties", "exclusion_reason", "poi_type", "data_confidence",
}


def _names(items):
    return [i.name for i in items]


def _item():
    return rec.Scored(
        id=1, name="天坛公园", level="5A", district="东城区",
        address="", ticket_free=1, price_high=None, price_low=None,
        crowd=40.0, has_metro=True)


# ---------- 强度归一化 ----------

def test_intensity_out_of_range_clamped(seed_beijing):
    for mot in ("恢复/逃离", "成就/完成"):
        low = _names(rec.recommend(mot, 1, 5, city="北京"))
        high = _names(rec.recommend(mot, 5, 5, city="北京"))
        assert _names(rec.recommend(mot, 0, 5, city="北京")) == low
        assert _names(rec.recommend(mot, -3, 5, city="北京")) == low
        assert _names(rec.recommend(mot, 99, 5, city="北京")) == high


def test_intensity_invalid_falls_back_to_default_3(seed_beijing):
    base = _names(rec.recommend("成就/完成", 3, 5, city="北京"))
    for bad in (None, "abc", "", "  ", True, False, object(), [3], {"v": 3}):
        assert _names(rec.recommend("成就/完成", bad, 5, city="北京")) == base


def test_intensity_numeric_strings_and_floats(seed_beijing):
    i3 = _names(rec.recommend("成就/完成", 3, 5, city="北京"))
    i4 = _names(rec.recommend("成就/完成", 4, 5, city="北京"))
    assert _names(rec.recommend("成就/完成", "4", 5, city="北京")) == i4
    assert _names(rec.recommend("成就/完成", " 4 ", 5, city="北京")) == i4
    assert _names(rec.recommend("成就/完成", 4.9, 5, city="北京")) == i4
    assert _names(rec.recommend("成就/完成", 3.0, 5, city="北京")) == i3


def test_score_one_uses_same_intensity_normalization():
    s1 = rec.score_one(_item(), "成就/完成", 1)
    s5 = rec.score_one(_item(), "成就/完成", 5)
    s3 = rec.score_one(_item(), "成就/完成", 3)
    assert rec.score_one(_item(), "成就/完成", 0).score == pytest.approx(s1.score)
    assert rec.score_one(_item(), "成就/完成", -2).score == pytest.approx(s1.score)
    assert rec.score_one(_item(), "成就/完成", 99).score == pytest.approx(s5.score)
    for bad in (None, "abc", True, False):
        assert rec.score_one(_item(), "成就/完成", bad).score == \
            pytest.approx(s3.score)
    assert rec.score_one(_item(), "成就/完成", "4").score == \
        pytest.approx(rec.score_one(_item(), "成就/完成", 4).score)
    assert rec.score_one(_item(), "成就/完成", 4.9).score == \
        pytest.approx(rec.score_one(_item(), "成就/完成", 4).score)


# ---------- 城市规范化 ----------

def test_city_whitespace_trimmed(seed_beijing):
    bj = _names(rec.recommend("成就/完成", 3, 5, city="北京"))
    assert bj
    assert _names(rec.recommend("成就/完成", 3, 5, city="  北京  ")) == bj
    assert _names(rec.recommend("成就/完成", 3, 5, city="\t北京\n")) == bj


def test_city_blank_means_unrestricted(seed_beijing):
    all_names = _names(rec.recommend("成就/完成", 3, 50))
    assert all_names
    assert _names(rec.recommend("成就/完成", 3, 50, city="")) == all_names
    assert _names(rec.recommend("成就/完成", 3, 50, city="   ")) == all_names
    assert _names(rec.recommend("成就/完成", 3, 50, city="\t\n ")) == all_names


def test_unknown_city_returns_empty(seed_beijing):
    assert rec.recommend("成就/完成", 3, 10, city="火星") == []
    assert rec.recommend("成就/完成", 3, 10, city=" 火星 ") == []


@pytest.mark.parametrize("bad_city", [123, 1.5, True, ["北京"], {"city": "北京"}])
def test_non_string_city_returns_empty(seed_beijing, bad_city):
    assert rec.recommend("成就/完成", 3, 10, city=bad_city) == []


# ---------- top_k ----------

@pytest.mark.parametrize("bad_k", [0, -1, -100, 2.5, True, False,
                                   "abc", "", "  ", None, [], object()])
def test_invalid_top_k_returns_empty(seed_beijing, bad_k):
    assert rec.recommend("成就/完成", 3, bad_k, city="北京") == []


def test_top_k_valid_forms(seed_beijing):
    assert len(rec.recommend("成就/完成", 3, 2, city="北京")) == 2
    assert len(rec.recommend("成就/完成", 3, 2.0, city="北京")) == 2
    assert len(rec.recommend("成就/完成", 3, "2", city="北京")) == 2
    assert len(rec.recommend("成就/完成", 3, " 2 ", city="北京")) == 2


def test_top_k_huge_returns_all_candidates(seed_beijing):
    total = len(rec.recommend("成就/完成", 3, 50, city="北京"))
    assert total > 0
    assert len(rec.recommend("成就/完成", 3, 10 ** 9, city="北京")) == total


# ---------- 解释与分项一致性 ----------

@pytest.mark.parametrize("mot", MOTIVATIONS)
def test_reasons_and_breakdown_consistent(seed_beijing, mot):
    for inten in range(1, 6):
        items = rec.recommend(mot, inten, 50, city="北京")
        assert items, f"{mot} 强度 {inten} 无结果"
        for i in items:
            assert i.reasons, f"{i.name} {mot} 缺理由"
            assert all(isinstance(r, str) and r.strip() for r in i.reasons)
            assert set(i.score_breakdown) == {
                "level", "profile", "preference", "crowd_penalty"}
            assert abs(sum(i.score_breakdown.values()) - i.score) < 1e-3
            d = i.to_dict()
            assert set(d) == TO_DICT_FIELDS
            for r in i.match_reasons:
                assert {"code", "label", "evidence", "weight"} <= set(r)
            for p in i.penalties:
                assert {"code", "label", "amount"} <= set(p)
            assert i.exclusion_reason is None


def test_empty_reasons_get_deterministic_base_reason(seed_beijing):
    """未知动机无信号命中时，返回条目仍至少 1 条确定性基础理由"""
    first = rec.recommend("未知动机/不存在", 3, 5, city="北京")
    second = rec.recommend("未知动机/不存在", 3, 5, city="北京")
    assert first
    assert _names(first) == _names(second)
    for i in first:
        assert len(i.reasons) == 1
        assert isinstance(i.reasons[0], str) and i.reasons[0].strip()
        assert i.match_reasons == []
        assert set(i.score_breakdown) == {
            "level", "profile", "preference", "crowd_penalty"}


# ---------- 排序稳定性 ----------

_ROWS = [
    (1, "故宫博物院", "5A", "东城区"),
    (2, "天坛公园", "5A", "东城区"),
    (3, "景山公园", "4A", "西城区"),
    (4, "颐和园", "5A", "海淀区"),
    (5, "奥林匹克森林公园", "4A", "朝阳区"),
    (6, "首都博物馆", "4A", "西城区"),
]


def _build_db(tmp_path, monkeypatch, db_name, rows):
    import app.core.db as db_module
    from app.services import cities as cities_svc

    db_file = tmp_path / db_name
    monkeypatch.setattr(db_module, "DB_PATH", db_file)
    db_module.init_db()
    conn = sqlite3.connect(db_file)
    for rid, name, level, district in rows:
        conn.execute(
            "INSERT INTO attractions (id,name,city,level,district,lon,lat,ticket_free) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (rid, name, "北京", level, district, 116.4, 39.9, 1))
        conn.execute(
            "INSERT INTO transport (attraction_name,city,district,metro) "
            "VALUES (?,?,?,?)",
            (name, "北京", district, "地铁1号线" if rid % 2 else ""))
        conn.execute(
            "INSERT INTO crowd_index (name,city,saturation,ts) VALUES (?,?,?,?)",
            (name, "北京", 30.0 + rid * 5, "2026-10-25T10:00:00"))
    conn.commit()
    conn.close()
    cities_svc.invalidate()
    return db_file


def test_sort_stable_repeat_and_insert_order(tmp_path, monkeypatch):
    _build_db(tmp_path, monkeypatch, "a.db", _ROWS)
    res_a = {}
    for mot in MOTIVATIONS:
        first = _names(rec.recommend(mot, 3, 10, city="北京"))
        again = _names(rec.recommend(mot, 3, 10, city="北京"))
        assert first == again, f"{mot} 重复调用结果不一致"
        assert len(first) == len(_ROWS)
        res_a[mot] = first

    _build_db(tmp_path, monkeypatch, "b.db", list(reversed(_ROWS)))
    res_b = {mot: _names(rec.recommend(mot, 3, 10, city="北京"))
             for mot in MOTIVATIONS}
    assert res_a == res_b, "不同插入顺序下排序结果不一致"


# ---------- 双城市 × 7 动机 × 强度 1–5 矩阵（SC-003） ----------

_TWO_CITY_ROWS = {
    "北京": _ROWS,
    "成都": [
        (101, "宽窄巷子", "4A", "青羊区"),
        (102, "武侯祠", "4A", "武侯区"),
        (103, "人民公园", "3A", "青羊区"),
    ],
}


def _build_two_city_db(tmp_path, monkeypatch):
    import app.core.db as db_module
    from app.services import cities as cities_svc

    db_file = tmp_path / "two_cities.db"
    monkeypatch.setattr(db_module, "DB_PATH", db_file)
    db_module.init_db()
    conn = sqlite3.connect(db_file)
    for city, rows in _TWO_CITY_ROWS.items():
        for rid, name, level, district in rows:
            conn.execute(
                "INSERT INTO attractions "
                "(id,name,city,level,district,lon,lat,ticket_free) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (rid, name, city, level, district,
                 116.4 if city == "北京" else 104.05,
                 39.9 if city == "北京" else 30.66, 1))
            conn.execute(
                "INSERT INTO transport (attraction_name,city,district,metro) "
                "VALUES (?,?,?,?)",
                (name, city, district, "地铁1号线" if rid % 2 else ""))
            conn.execute(
                "INSERT INTO crowd_index (name,city,saturation,ts) "
                "VALUES (?,?,?,?)",
                (name, city, 30.0 + (rid % 10) * 5, "2026-10-25T10:00:00"))
    conn.commit()
    conn.close()
    cities_svc.invalidate()
    return db_file


def test_two_city_motivation_intensity_matrix(tmp_path, monkeypatch):
    """SC-003：北京+成都 × 7 类动机 × 归一化强度 1–5"""
    _build_two_city_db(tmp_path, monkeypatch)
    for city in ("北京", "成都"):
        for mot in MOTIVATIONS:
            for inten in range(1, 6):
                items = rec.recommend(mot, inten, 50, city=city)
                assert items, f"{city} {mot} 强度 {inten} 无结果"
                assert all(i.city == city for i in items)
                for i in items:
                    assert i.reasons, f"{i.name} {mot} 缺理由"
                    assert all(isinstance(r, str) and r.strip()
                               for r in i.reasons)
                    assert abs(sum(i.score_breakdown.values()) - i.score) < 1e-3
                    assert set(i.to_dict()) == TO_DICT_FIELDS
                again = rec.recommend(mot, inten, 50, city=city)
                assert _names(items) == _names(again), \
                    f"{city} {mot} 强度 {inten} 重复调用排序不一致"


@pytest.mark.parametrize("params, expected", [
    ({}, (3, 8)),
    ({"intensity": None}, (3, 8)),
    ({"intensity": 0, "top_k": 0}, (1, None)),
    ({"intensity": -2, "top_k": -1}, (1, None)),
    ({"intensity": 99, "top_k": 10**9}, (5, 10**9)),
    ({"intensity": " 4 ", "top_k": "2"}, (4, 2)),
    ({"intensity": "4.9", "top_k": "2.0"}, (4, 2)),
    ({"intensity": 2.9, "top_k": 2.5}, (2, None)),
    ({"intensity": True, "top_k": False}, (3, None)),
    ({"intensity": False, "top_k": True}, (3, None)),
    ({"intensity": {}, "top_k": []}, (3, None)),
    ({"intensity": [], "top_k": {}}, (3, None)),
    ({"intensity": "bad", "top_k": None}, (3, None)),
    ({"intensity": "nan", "top_k": "inf"}, (3, None)),
])
def test_recommend_route_matches_service(monkeypatch, params, expected):
    def candidates(city):
        items = [_item() for _ in range(12)]
        for i, item in enumerate(items):
            item.id = i + 1
        return items

    monkeypatch.setattr(rec, "load_candidates", candidates)
    assert rec.normalize_recommend_params(**params) == expected
    mot = "成就/完成"
    direct = rec.recommend(mot, **params)
    assert len(direct) == min(expected[1] or 0, 12)
    assert [i.to_dict() for i in direct] == [
        i.to_dict() for i in rec.recommend(mot, *expected)
    ]
    response = TestClient(app).post("/api/recommend", json={"motivation": mot, **params})
    assert response.status_code == 200
    assert response.json() == {
        "motivation": mot, "city": "", "items": [i.to_dict() for i in direct],
    }
    assert all(set(row) == TO_DICT_FIELDS for row in response.json()["items"])


@pytest.mark.parametrize("body", [b"null", b"[]", b"bad"])
def test_recommend_rejects_non_object(body):
    assert TestClient(app).post("/api/recommend", content=body).status_code == 400
