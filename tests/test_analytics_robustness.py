"""US4 / M7 分析看板健壮性测试（离线，使用 tmp_db 临时库）

覆盖：
- T021：days 为 0 / 负数 / 非数值 / 布尔 / 超大值时的归一化，overview["days"] 一致；
  空库下所有查询与完整报告返回稳定零值/空列表且可 json.dumps。
- T022：临时库中插入合法会话/事件与畸形 sessions.profile、events.payload
  （NULL / 空串 / JSON 数组 / JSON 对象 / 损坏文本），motivation_dist、
  modification_stats、report 不抛异常、畸形行被安全跳过、合法统计正确。
"""
import json
from datetime import datetime, timedelta

import pytest

from app.services import analytics as ana


NOW = datetime.now()


def _ts(delta_days: float = 0) -> str:
    return (NOW - timedelta(days=delta_days)).isoformat()


def _insert(conn, table, **cols):
    names = ",".join(cols.keys())
    marks = ",".join("?" for _ in cols)
    conn.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})",
                 tuple(cols.values()))


# ── 时间窗归一化 ──

@pytest.mark.parametrize("raw, expected", [
    (None, 30),            # 缺失
    ("", 30),              # 空串（不可解析）
    ("abc", 30),           # 非数值
    ("7x", 30),            # 不可解析字符串 → 回落
])
def test_normalize_days_non_numeric_fallbacks(raw, expected):
    assert ana._normalize_days(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    (None, 30),
    (0, 30),
    (-1, 30),
    (-3650, 30),
    (True, 30),
    (False, 30),
    (3650, 3650),
    (3651, 3650),
    (10 ** 9, 3650),
    (7, 7),
    (1, 1),
    (30, 30),
])
def test_normalize_days_parametrized(raw, expected):
    assert ana._normalize_days(raw) == expected


def test_normalize_days_float_and_string_numeric():
    # 合法数值原样使用；上限截断
    assert ana._normalize_days(7.0) in (7, 7.0)
    assert int(ana._normalize_days(7.9)) == 7
    assert int(ana._normalize_days("7")) == 7
    assert ana._normalize_days(1e9) == 3650


@pytest.mark.parametrize("raw, expected", [
    (0, 30), (-1, 30), ("abc", 30), (True, 30), (False, 30),
    (10 ** 9, 3650), (3651, 3650), (7, 7),
])
def test_overview_returns_normalized_days(tmp_db, raw, expected):
    data = ana.overview(raw)
    assert data["days"] == expected


@pytest.mark.parametrize("raw, expected", [
    (0, 30), (-5, 30), ("not-a-number", 30), (True, 30),
    (999999, 3650),
])
def test_report_uses_normalized_days_everywhere(tmp_db, raw, expected):
    rep = ana.report(raw)
    assert rep["overview"]["days"] == expected


# ── 空库：稳定零值/空列表且可 JSON 序列化 ──

def test_empty_db_all_queries_are_stable_and_serializable(tmp_db):
    ov = ana.overview()
    assert ov == {
        "days": 30, "total_users": 0, "new_users": 0,
        "active_users": 0, "sessions": 0, "avg_turns": 0,
    }
    assert ana.motivation_dist() == []
    assert ana.funnel() == {
        "sessions_with_message": 0, "generated": 0,
        "proposal_accepted": 0, "proposal_rejected": 0,
        "gen_rate": 0, "accept_rate": 0,
    }
    assert ana.event_counts() == []
    assert ana.user_activity() == []
    assert ana.modification_stats() == []

    rep = ana.report()
    assert set(rep.keys()) == {
        "overview", "motivations", "funnel", "events",
        "top_users", "modifications",
    }
    assert rep["overview"] == ov
    assert rep["motivations"] == []
    assert rep["events"] == []
    assert rep["top_users"] == []
    assert rep["modifications"] == []
    assert rep["funnel"] == ana.funnel()
    # 可 JSON 序列化
    dumped = json.dumps(rep)
    assert json.loads(dumped) == rep
    # 管理报告接口关键字段名不变
    assert list(ov.keys()) == ["days", "total_users", "new_users",
                               "active_users", "sessions", "avg_turns"]


def test_empty_db_zero_denominator_rates_are_zero(tmp_db):
    f = ana.funnel()
    assert f["gen_rate"] == 0
    assert f["accept_rate"] == 0


# ── 脏 JSON 健壮性 ──

def test_motivation_dist_skips_malformed_profiles(tmp_db):
    import sqlite3
    import app.core.db as db_module

    conn = sqlite3.connect(db_module.DB_PATH)
    # 合法归档
    _insert(conn, "sessions", id="s_ok1", user_id="u1", created_at=_ts(1),
            profile=json.dumps({"primary": "恢复/逃离"}))
    _insert(conn, "sessions", id="s_ok2", user_id="u1", created_at=_ts(2),
            profile=json.dumps({"primary": "恢复/逃离"}))
    _insert(conn, "sessions", id="s_ok3", user_id="u2", created_at=_ts(3),
            profile=json.dumps({"primary": "成就/完成"}))
    # 畸形/边界：损坏文本、空串、NULL、数组、对象缺 primary
    _insert(conn, "sessions", id="s_bad_json", user_id="u1", created_at=_ts(1),
            profile='{"primary": "恢复/逃离"')
    _insert(conn, "sessions", id="s_empty", user_id="u1", created_at=_ts(1),
            profile="")
    _insert(conn, "sessions", id="s_null", user_id="u1", created_at=_ts(1),
            profile=None)
    _insert(conn, "sessions", id="s_array", user_id="u1", created_at=_ts(1),
            profile='["恢复/逃离"]')
    _insert(conn, "sessions", id="s_obj_no_primary", user_id="u1",
            created_at=_ts(1), profile='{"other": 1}')
    conn.commit()
    conn.close()

    # 不抛异常
    dist = ana.motivation_dist(days=30)
    assert sorted(dist, key=lambda r: r["motivation"]) == sorted([
        {"motivation": "恢复/逃离", "n": 2},
        {"motivation": "成就/完成", "n": 1},
    ], key=lambda r: r["motivation"])
    assert {r["motivation"]: r["n"] for r in dist} == {
        "恢复/逃离": 2, "成就/完成": 1,
    }
    # 畸形行不得出现在动机分布中
    assert all(r["motivation"] in ("恢复/逃离", "成就/完成") for r in dist)

    # 完整报告也不能被脏行打挂，且可序列化
    rep = ana.report(days=30)
    assert rep["motivations"] == dist
    json.dumps(rep)
    # 总数仍然包含所有会话（畸形行不影响 sessions 计数）
    assert rep["overview"]["sessions"] == 8


def test_modification_stats_skips_malformed_payloads(tmp_db):
    import sqlite3
    import app.core.db as db_module

    conn = sqlite3.connect(db_module.DB_PATH)
    # 合法
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="itinerary_modified", payload=json.dumps({"action": "remove"}),
            created_at=_ts(1))
    _insert(conn, "events", session_id="s2", user_id="u1",
            event_type="itinerary_modified", payload=json.dumps({"action": "remove"}),
            created_at=_ts(1))
    _insert(conn, "events", session_id="s3", user_id="u2",
            event_type="proposal_accepted", payload=json.dumps({"action": "replace"}),
            created_at=_ts(1))
    # 畸形：损坏文本、空串、NULL、数组、对象、合法 JSON 但无 action
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="itinerary_modified", payload="{oops",
            created_at=_ts(1))
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="itinerary_modified", payload="",
            created_at=_ts(1))
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="itinerary_modified", payload=None,
            created_at=_ts(1))
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="itinerary_modified", payload="[1,2]",
            created_at=_ts(1))
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="itinerary_modified", payload='{"action": null}',
            created_at=_ts(1))
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="proposal_rejected", payload='{"other": "x"}',
            created_at=_ts(1))
    # 非统计范围事件类型：即使畸形也不参与
    _insert(conn, "events", session_id="s1", user_id="u1",
            event_type="message_sent", payload="{bad",
            created_at=_ts(1))
    conn.commit()
    conn.close()

    stats = ana.modification_stats(days=30)
    got = {(r["event_type"], r["action"]): r["n"] for r in stats}
    assert got == {
        ("itinerary_modified", "remove"): 2,
        ("proposal_accepted", "replace"): 1,
        ("itinerary_modified", None): 1,
        ("proposal_rejected", None): 1,
    }
    assert len(stats) == 4
    assert [r["n"] for r in stats] == sorted((r["n"] for r in stats), reverse=True)

    rep = ana.report(days=30)
    assert rep["modifications"] == stats
    json.dumps(rep)


def test_full_report_on_mixed_dirty_data(tmp_db):
    import sqlite3
    import app.core.db as db_module

    conn = sqlite3.connect(db_module.DB_PATH)
    # 用户
    _insert(conn, "users", id="u1", email="a@test.com", password_hash="x",
            created_at=_ts(1))
    _insert(conn, "users", id="u2", email="b@test.com", password_hash="x",
            created_at=_ts(1))
    # 会话：合法 + 畸形
    _insert(conn, "sessions", id="s1", user_id="u1", created_at=_ts(1),
            turn_count=3, profile=json.dumps({"primary": "恢复/逃离"}))
    _insert(conn, "sessions", id="s2", user_id="u2", created_at=_ts(1),
            turn_count=5, profile=json.dumps({"primary": "成就/完成"}))
    _insert(conn, "sessions", id="s3", user_id="u1", created_at=_ts(1),
            turn_count=1, profile="{broken")
    _insert(conn, "sessions", id="s4", user_id="u1", created_at=_ts(1),
            turn_count=0, profile=None)
    # 事件：合法 + 畸形
    for i, (sid, uid, etype, payload) in enumerate([
        ("s1", "u1", "message_sent", None),
        ("s1", "u1", "message_sent", None),
        ("s1", "u1", "itinerary_generated", None),
        ("s1", "u1", "itinerary_modified", json.dumps({"action": "remove"})),
        ("s1", "u1", "proposal_accepted", json.dumps({"action": "replace"})),
        ("s2", "u2", "message_sent", None),
        ("s2", "u2", "proposal_rejected", json.dumps({"action": "remove"})),
        # 畸形 payload（JSON 派生统计应跳过，但事件本身仍计入 event_counts）
        ("s2", "u2", "itinerary_modified", "{bad"),
        ("s2", "u2", "proposal_accepted", "[]"),
        ("s2", "u2", "proposal_rejected", ""),
    ]):
        _insert(conn, "events", session_id=sid, user_id=uid,
                event_type=etype, payload=payload, created_at=_ts(1))
    conn.commit()
    conn.close()

    rep = ana.report(days=30)
    # 可序列化
    json.dumps(rep)
    # 概览
    assert rep["overview"]["total_users"] == 2
    assert rep["overview"]["sessions"] == 4
    # 动机分布：只统计合法 profile
    assert {r["motivation"]: r["n"] for r in rep["motivations"]} == {
        "恢复/逃离": 1, "成就/完成": 1,
    }
    assert len(rep["motivations"]) == 2
    # 漏斗：零分母安全，比率保留
    f = rep["funnel"]
    assert f["sessions_with_message"] == 2
    assert f["generated"] == 1
    assert f["proposal_accepted"] == 2
    assert f["proposal_rejected"] == 1
    assert f["gen_rate"] == 50.0
    assert f["accept_rate"] == 66.7
    # 事件计数仍包含畸形 payload 的事件（payload 不参与 event_counts）
    counts = {row["event_type"]: row["n"] for row in rep["events"]}
    assert counts["message_sent"] == 3
    assert counts["itinerary_modified"] == 2
    # 修改行为统计：畸形 payload 行被跳过（action 为 NULL 的表内合法空 action 除外）
    mods = {(m["event_type"], m["action"]): m["n"] for m in rep["modifications"]}
    assert mods[("itinerary_modified", "remove")] == 1
    assert mods[("proposal_accepted", "replace")] == 1
    assert mods[("proposal_rejected", "remove")] == 1
    # 畸形 payload 行不得把 action 统计成 "x" 之类脏值
    assert all(m["action"] in (None, "remove", "replace")
               for m in rep["modifications"])


# ── 各子查询函数直接接收非法/边界 days 的归一化回归 ──

def _seed_recent_activity():
    """插入一组近 30 天内的合法样本，使各子查询返回非空结果。"""
    import sqlite3
    import app.core.db as db_module

    conn = sqlite3.connect(db_module.DB_PATH)
    _insert(conn, "users", id="u1", email="a@test.com", password_hash="x",
            created_at=_ts(1))
    _insert(conn, "users", id="u2", email="b@test.com", password_hash="x",
            created_at=_ts(1))
    _insert(conn, "sessions", id="s1", user_id="u1", created_at=_ts(1),
            turn_count=2, profile=json.dumps({"primary": "恢复/逃离"}))
    _insert(conn, "sessions", id="s2", user_id="u1", created_at=_ts(2),
            turn_count=4, profile=json.dumps({"primary": "恢复/逃离"}))
    _insert(conn, "sessions", id="s3", user_id="u2", created_at=_ts(3),
            turn_count=1, profile=json.dumps({"primary": "成就/完成"}))
    for sid, uid, etype, payload in [
        ("s1", "u1", "message_sent", None),
        ("s1", "u1", "message_sent", None),
        ("s2", "u1", "message_sent", None),
        ("s1", "u1", "itinerary_generated", None),
        ("s2", "u1", "itinerary_generated", None),
        ("s1", "u1", "proposal_accepted", json.dumps({"action": "replace"})),
        ("s2", "u1", "proposal_rejected", json.dumps({"action": "remove"})),
        ("s1", "u1", "itinerary_modified", json.dumps({"action": "remove"})),
    ]:
        _insert(conn, "events", session_id=sid, user_id=uid,
                event_type=etype, payload=payload, created_at=_ts(1))
    conn.commit()
    conn.close()


@pytest.mark.parametrize("func_name", [
    "motivation_dist", "funnel", "event_counts",
    "user_activity", "modification_stats",
])
@pytest.mark.parametrize("raw_days", [0, -1, "abc", True, 10 ** 9])
def test_subquery_functions_normalize_days_like_default(tmp_db, func_name,
                                                         raw_days):
    _seed_recent_activity()
    fn = getattr(ana, func_name)
    baseline = fn()                  # 不传 days → 默认 30
    assert baseline, f"{func_name} 样本应非空，确保比较有意义"
    result = fn(raw_days)
    assert result == baseline, f"{func_name}({raw_days!r}) 应与默认 30 天一致"
