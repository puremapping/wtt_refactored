#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""009 T006：信源反馈服务与权重纯函数测试先行（`app/services/source_feedback.py`）。

约定（对齐 tasks.md 冻结签名、data-model §1–§3 与 contracts K1–K3）：
- 顶层不导入被测模块，测试体内统一经 ``_svc()`` 延迟导入；模块尚不存在时
  collect 成功且每个测试实例均以 ModuleNotFoundError 失败。
- 登录反馈只用 ``tmp_db`` 临时库；匿名反馈只进进程内存；假时钟经 ``now=`` 注入，不 sleep。
- fixture 显式 monkeypatch 7 个 ``SOURCE_FEEDBACK_*`` 默认阈值，避免本地环境干扰；
  全程不读取 ``.env``、不需要任何 Key、零网络/LLM，且不触碰 ``data/wtt.db``。
"""
import importlib
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

REAL_DB_PATH = Path("data/wtt.db")
T0 = datetime(2026, 12, 26, 12, 0, 0)


def _svc():
    """延迟导入被测服务，保证模块缺失时收集阶段 0 error。"""
    return importlib.import_module("app.services.source_feedback")


def _config():
    return importlib.import_module("app.core.config")


def _db():
    return importlib.import_module("app.core.db")


def _assert_real_db_absent():
    assert not REAL_DB_PATH.exists(), "真实 data/wtt.db 不得被创建"
    assert not Path(str(REAL_DB_PATH) + "-wal").exists()
    assert not Path(str(REAL_DB_PATH) + "-shm").exists()


def _clear_state_safe():
    try:
        _svc().clear_feedback_state()
    except Exception:
        # 红灯阶段模块不存在或函数尚未实现时不得让 fixture 报错。
        pass


@pytest.fixture(autouse=True)
def _feedback_isolation(monkeypatch):
    """固定 7 个配置默认值、清理匿名内存，并逐条核验真实库不存在。"""
    config = _config()
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_MIN_WEIGHT", 0.6)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_MAX_WEIGHT", 1.8)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_STEP", 0.1)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_HALF_LIFE_DAYS", 30)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_ANON_TTL_SECONDS", 86400)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_ANON_MAX_ENTRIES", 5000)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 20)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 60)
    _assert_real_db_absent()
    _clear_state_safe()
    yield
    _clear_state_safe()
    _assert_real_db_absent()


@pytest.fixture()
def t0():
    return datetime(2026, 12, 26, 12, 0, 0)


def _row_count(tmp_db):
    """统计当前临时库 source_feedback 行数；表尚未建时按 0 容错。"""
    db_module = _db()
    assert Path(db_module.DB_PATH).resolve() == Path(tmp_db).resolve()
    _assert_real_db_absent()
    with db_module.connect() as conn:
        try:
            row = conn.execute("SELECT COUNT(*) FROM source_feedback").fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return 0
            raise
    return int(row[0])


def _weight_row(source_key, value, updated_at, dimension="*"):
    return {
        "source_key": source_key,
        "dimension": dimension,
        "value": value,
        "updated_at": updated_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# 1. source_key_for 与 is_valid_anon_id
# ---------------------------------------------------------------------------


def test_source_key_for_https_strips_www(t0):
    svc = _svc()
    assert svc.source_key_for("https://www.example.com/a?x=1", "web", "Example") == "domain:example.com"
    _assert_real_db_absent()


@pytest.mark.parametrize(
    "url",
    ["https://WLT.SC.GOV.CN/list", "https://WWW.Example.COM:8443/a"],
)
def test_source_key_for_uppercase_host_lowercase(url):
    svc = _svc()
    expected = "domain:wlt.sc.gov.cn" if "WLT" in url else "domain:example.com"
    assert svc.source_key_for(url, "official", "文旅厅") == expected


@pytest.mark.parametrize("url", ["", None, "   "])
def test_source_key_for_empty_url_fallback(url):
    svc = _svc()
    assert svc.source_key_for(url, " official ", " 四川文旅厅 ") == "kind:official:四川文旅厅"


@pytest.mark.parametrize("url", ["demo://x", "javascript:1"])
def test_source_key_for_non_http_scheme_fallback(url):
    svc = _svc()
    assert svc.source_key_for(url, "demo", " 演示来源 ") == "kind:demo:演示来源"


@pytest.mark.parametrize(
    "anon_id,expected",
    [
        ("123e4567-e89b-12d3-a456-426614174000", True),  # 36 位 UUID
        ("aB3_-xyz", True),  # 8 位含 _-
        ("abcdefgh", True),  # 8 位下界
        ("a" * 64, True),  # 64 位上界
        ("x" * 7, False),  # 7 位拒绝
        ("x" * 65, False),  # 65 位拒绝
        ("", False),
        ("中文123456", False),
        ("abcd efgh", False),
        ("abcd\tEFGH", False),
        (None, False),
        (12345678, False),
    ],
)
def test_is_valid_anon_id_boundaries(anon_id, expected):
    svc = _svc()
    assert svc.is_valid_anon_id(anon_id) is expected


# ---------------------------------------------------------------------------
# 2. 登录三态、幂等与 updated_at 规则
# ---------------------------------------------------------------------------


def test_submit_up_returns_weight_and_feedback_item(tmp_db, t0):
    svc = _svc()
    item = svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", reason="accurate", now=t0
    )
    assert item["source_key"] == "domain:example.com"
    assert item["dimension"] == "*"
    assert item["value"] == "up"
    assert item["weight"] == pytest.approx(1.1)
    assert item["reason"] == "accurate"
    assert item["reason_label"] == "信息准"
    assert isinstance(item["updated_at"], str) and item["updated_at"]
    assert datetime.fromisoformat(item["updated_at"]) == t0
    assert _row_count(tmp_db) == 1
    _assert_real_db_absent()


def test_repeated_same_up_keeps_one_row_and_updated_at(tmp_db, t0):
    svc = _svc()
    first = svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", reason="accurate", now=t0
    )
    first_updated = first["updated_at"]
    for i in range(5):
        later = t0 + timedelta(seconds=600 * (i + 1))
        again = svc.submit_feedback(
            "user", "u1", value="up", source_key="domain:example.com", reason="accurate", now=later
        )
        assert again["updated_at"] == first_updated

    items = svc.list_feedback("user", "u1", now=t0 + timedelta(seconds=3600))
    rows = svc.get_subject_feedback_rows("user", "u1", now=t0 + timedelta(seconds=3600))
    assert len(items) == 1
    assert len(rows) == 1
    assert items[0]["updated_at"] == first_updated
    assert rows[0]["updated_at"] == first_updated
    assert _row_count(tmp_db) == 1
    _assert_real_db_absent()


def test_change_reason_refreshes_updated_at(tmp_db, t0):
    svc = _svc()
    first = svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", reason="accurate", now=t0
    )
    changed_at = t0 + timedelta(seconds=600)
    changed = svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", reason="helpful", now=changed_at
    )
    assert changed["reason"] == "helpful"
    assert changed["reason_label"] == "有帮助"
    assert changed["updated_at"] != first["updated_at"]
    assert datetime.fromisoformat(changed["updated_at"]) == changed_at
    assert _row_count(tmp_db) == 1
    assert svc.list_feedback("user", "u1", now=changed_at)[0]["updated_at"] == changed["updated_at"]
    _assert_real_db_absent()


def test_switch_up_to_down_flips_weight_and_keeps_one_row(tmp_db, t0):
    svc = _svc()
    svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", reason="accurate", now=t0
    )
    later = t0 + timedelta(seconds=600)
    item = svc.submit_feedback(
        "user", "u1", value="down", source_key="domain:example.com", reason="spammy", now=later
    )
    assert item["value"] == "down"
    assert item["weight"] < 1
    assert item["weight"] == pytest.approx(0.9)
    items = svc.list_feedback("user", "u1", now=later)
    assert len(items) == 1 and items[0]["value"] == "down"
    assert _row_count(tmp_db) == 1
    _assert_real_db_absent()


def test_clear_value_returns_neutral_item_and_repeat_clear_idempotent(tmp_db, t0):
    svc = _svc()
    svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", reason="accurate", now=t0
    )
    for later in (t0 + timedelta(seconds=60), t0 + timedelta(seconds=120)):
        item = svc.submit_feedback(
            "user", "u1", value="clear", source_key="domain:example.com", now=later
        )
        assert item["value"] == "clear"
        assert item["weight"] == 1.0
        assert item["updated_at"] == ""
        assert svc.list_feedback("user", "u1", now=later) == []
        assert svc.get_subject_feedback_rows("user", "u1", now=later) == []
        assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


# ---------------------------------------------------------------------------
# 3. 维度作用域与非法 dimension
# ---------------------------------------------------------------------------


def test_dimension_scope_stores_global_and_specific_separately(tmp_db, t0):
    svc = _svc()
    svc.submit_feedback(
        "user", "u1", value="up", source_key="domain:example.com", dimension="*", now=t0
    )
    svc.submit_feedback(
        "user", "u1", value="down", source_key="domain:example.com", dimension="ticket_free", now=t0
    )
    items = svc.list_feedback("user", "u1", now=t0)
    assert len(items) == 2
    assert {(it["source_key"], it["dimension"], it["value"]) for it in items} == {
        ("domain:example.com", "*", "up"),
        ("domain:example.com", "ticket_free", "down"),
    }
    assert [(it["source_key"], it["dimension"]) for it in items] == sorted(
        (it["source_key"], it["dimension"]) for it in items
    )
    assert len(svc.list_feedback("user", "u1", source_key="domain:example.com", now=t0)) == 2
    assert _row_count(tmp_db) == 2
    _assert_real_db_absent()


def test_compute_weight_global_scope_counts_global_once(t0):
    svc = _svc()
    rows = [
        _weight_row("domain:example.com", "up", t0, dimension="*"),
        _weight_row("domain:example.com", "up", t0, dimension="ticket_free"),
        _weight_row("domain:example.com", "down", t0, dimension="level"),
    ]
    assert svc.compute_weight(rows, dimension="*", now=t0) == pytest.approx(1.1)
    assert svc.compute_weight(rows, dimension="ticket_free", now=t0) == pytest.approx(1.2)


@pytest.mark.parametrize("dimension", ["bogus", ""])
def test_invalid_dimension_rejected_and_zero_write(tmp_db, t0, dimension):
    svc = _svc()
    with pytest.raises(ValueError):
        svc.submit_feedback(
            "user", "u1", value="up", source_key="domain:example.com", dimension=dimension, now=t0
        )
    assert _row_count(tmp_db) == 0
    assert svc.list_feedback("user", "u1", now=t0) == []
    _assert_real_db_absent()


# ---------------------------------------------------------------------------
# 4. 主体隔离、evidence_id 推导与输入校验
# ---------------------------------------------------------------------------


def test_user_feedback_isolated_between_subjects(tmp_db, t0):
    svc = _svc()
    svc.submit_feedback("user", "u1", value="up", source_key="domain:a.com", now=t0)
    assert svc.list_feedback("user", "u2", now=t0) == []
    assert svc.get_subject_feedback_rows("user", "u2", now=t0) == []

    svc.submit_feedback("user", "u2", value="down", source_key="domain:b.com", now=t0)
    u1_items = svc.list_feedback("user", "u1", now=t0)
    u2_items = svc.list_feedback("user", "u2", now=t0)
    assert [it["source_key"] for it in u1_items] == ["domain:a.com"]
    assert [it["source_key"] for it in u2_items] == ["domain:b.com"]
    assert _row_count(tmp_db) == 2
    _assert_real_db_absent()


def test_nonexistent_evidence_id_raises_value_error(tmp_db, t0):
    svc = _svc()
    with pytest.raises(ValueError):
        svc.submit_feedback("user", "u1", value="up", evidence_id=999999, now=t0)
    assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


def test_valid_evidence_id_derives_source_key(tmp_db, t0):
    svc = _svc()
    evidence_svc = importlib.import_module("app.services.evidence")
    payload = {
        "version": "1.0",
        "items": [
            {
                "city": "成都",
                "name": "人民公园",
                "dimension": "ticket_free",
                "evidence_type": "objective",
                "value": "free",
                "summary": "在线检索到公园免收门票公告",
                "source_kind": "web",
                "source_name": "示例文旅资讯网",
                "source_url": "https://www.Example.com/news/1",
                "source_ref": "",
                "evidence_time": "2026-12-26T10:00:00",
                "time_basis": "published",
                "credibility": "medium",
                "is_demo": False,
            }
        ],
    }
    result = evidence_svc.import_evidence_batch(payload)
    assert result["ok"] is True, result
    rows = evidence_svc.query_evidence(city="成都", name="人民公园")
    assert len(rows) == 1
    evidence_id = rows[0]["id"]

    item = svc.submit_feedback(
        "user", "u1", value="up", evidence_id=evidence_id, now=t0
    )
    assert item["source_key"] == "domain:example.com"
    assert item["source_kind"] == "web"
    assert item["value"] == "up"
    listed = svc.list_feedback("user", "u1", now=t0)
    assert len(listed) == 1 and listed[0]["source_key"] == "domain:example.com"
    assert _row_count(tmp_db) == 1
    _assert_real_db_absent()


@pytest.mark.parametrize(
    "overrides",
    [
        {"value": "meh"},
        {"reason": "自由长文本"},
        {"source_key": "a" * 201},
        {"source_key": "domain:example.com\nbad"},
        {"source_key": "domain:example.com\x00bad"},
        {"source_key": "   "},
        {"source_key": None, "evidence_id": "123"},
        {"source_key": None, "evidence_id": True},
        {"source_key": None, "evidence_id": False},
        {"source_key": None, "evidence_id": None},
    ],
)
def test_invalid_feedback_inputs_raise_value_error(tmp_db, t0, overrides):
    svc = _svc()
    kwargs = {"value": "up", "source_key": "domain:example.com", "reason": ""}
    kwargs.update(overrides)
    with pytest.raises(ValueError):
        svc.submit_feedback("user", "u1", now=t0, **kwargs)
    assert _row_count(tmp_db) == 0
    assert svc.list_feedback("user", "u1", now=t0) == []
    _assert_real_db_absent()


@pytest.mark.parametrize(
    "subject_kind,subject_id",
    [("guest", "u1"), ("anon", "short"), ("anon", "含中文的匿名标识")],
)
def test_invalid_subject_kind_or_anon_subject_id_rejected(tmp_db, t0, subject_kind, subject_id):
    svc = _svc()
    with pytest.raises(ValueError):
        svc.submit_feedback(
            subject_kind, subject_id, value="up", source_key="domain:example.com", now=t0
        )
    assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


# ---------------------------------------------------------------------------
# 5. 匿名内存存储、隔离与 TTL（绝不落 SQLite）
# ---------------------------------------------------------------------------


def test_anon_feedback_visible_in_memory_and_zero_sqlite_rows(tmp_db, t0):
    svc = _svc()
    anon_id = "anon_user_01"
    item = svc.submit_feedback(
        "anon", anon_id, value="up", source_key="domain:example.com", reason="helpful", now=t0
    )
    assert item["value"] == "up" and item["weight"] == pytest.approx(1.1)
    items = svc.list_feedback("anon", anon_id, now=t0 + timedelta(seconds=10))
    assert len(items) == 1 and items[0]["value"] == "up"
    assert len(svc.get_subject_feedback_rows("anon", anon_id, now=t0)) == 1
    assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


def test_anon_feedback_expires_after_ttl(tmp_db, t0):
    svc = _svc()
    anon_id = "anon_ttl_001"
    ttl = _config().SOURCE_FEEDBACK_ANON_TTL_SECONDS
    svc.submit_feedback(
        "anon", anon_id, value="up", source_key="domain:example.com", now=t0
    )
    expired_at = t0 + timedelta(seconds=ttl + 1)
    assert svc.list_feedback("anon", anon_id, now=expired_at) == []
    assert svc.get_subject_feedback_rows("anon", anon_id, now=expired_at) == []
    assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


def test_anon_feedback_isolated_between_anon_ids(tmp_db, t0):
    svc = _svc()
    id_a, id_b = "anon_alpha_01", "anon_beta_002"
    svc.submit_feedback("anon", id_a, value="up", source_key="domain:a.com", now=t0)
    assert svc.list_feedback("anon", id_b, now=t0) == []
    svc.submit_feedback("anon", id_b, value="down", source_key="domain:a.com", now=t0)
    items_a = svc.list_feedback("anon", id_a, now=t0)
    items_b = svc.list_feedback("anon", id_b, now=t0)
    assert len(items_a) == 1 and items_a[0]["value"] == "up"
    assert len(items_b) == 1 and items_b[0]["value"] == "down"
    assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


def test_clear_feedback_state_clears_anon_memory(tmp_db, t0):
    svc = _svc()
    svc.submit_feedback("anon", "anon_clear_01", value="up", source_key="domain:a.com", now=t0)
    svc.submit_feedback("anon", "anon_clear_02", value="down", source_key="domain:b.com", now=t0)
    svc.submit_feedback("user", "u1", value="up", source_key="domain:c.com", now=t0)

    svc.clear_feedback_state()

    assert svc.list_feedback("anon", "anon_clear_01", now=t0) == []
    assert svc.list_feedback("anon", "anon_clear_02", now=t0) == []
    assert svc.get_subject_feedback_rows("anon", "anon_clear_01", now=t0) == []
    # clear_feedback_state 只清内存，不清登录用户 SQLite 记录。
    assert len(svc.list_feedback("user", "u1", now=t0)) == 1
    assert _row_count(tmp_db) == 1
    _assert_real_db_absent()


def test_anon_store_capacity_limit_evicts_earliest_expires(tmp_db, t0, monkeypatch):
    """N3：_ANON_STORE 超容量时按最早 expires_at 淘汰，保证新写入能入。"""
    svc = _svc()
    config = _config()
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_ANON_MAX_ENTRIES", 2)
    svc.clear_feedback_state()

    svc.submit_feedback(
        "anon", "anon_cap_0001", value="up", source_key="domain:a.com", now=t0
    )
    svc.submit_feedback(
        "anon",
        "anon_cap_0002",
        value="up",
        source_key="domain:b.com",
        now=t0 + timedelta(seconds=1),
    )
    svc.submit_feedback(
        "anon",
        "anon_cap_0003",
        value="up",
        source_key="domain:c.com",
        now=t0 + timedelta(seconds=2),
    )

    store = svc._ANON_STORE
    assert len(store) == 2, f"容量上限 2，实际 {len(store)} 条"
    assert {k[0] for k in store} == {"anon_cap_0002", "anon_cap_0003"}
    # 最早 expires_at 的 anon_cap_0001 被淘汰，最新写入保留
    later = t0 + timedelta(seconds=3)
    assert svc.list_feedback("anon", "anon_cap_0001", now=later) == []
    assert len(svc.list_feedback("anon", "anon_cap_0003", now=later)) == 1
    assert _row_count(tmp_db) == 0
    _assert_real_db_absent()


# ---------------------------------------------------------------------------
# 6. clear_feedback 各分支与主体隔离
# ---------------------------------------------------------------------------


def _seed_clear_matrix(svc, t0):
    for kind, sid, sk, dim, value in (
        ("user", "u1", "domain:a.com", "*", "up"),
        ("user", "u1", "domain:a.com", "ticket_free", "down"),
        ("user", "u1", "domain:b.com", "*", "up"),
        ("user", "u2", "domain:a.com", "*", "up"),
    ):
        svc.submit_feedback(kind, sid, value=value, source_key=sk, dimension=dim, now=t0)


def test_clear_feedback_by_source_clears_all_its_dimensions(tmp_db, t0):
    svc = _svc()
    _seed_clear_matrix(svc, t0)
    cleared = svc.clear_feedback("user", "u1", source_key="domain:a.com", now=t0 + timedelta(seconds=1))
    assert isinstance(cleared, int) and cleared == 2
    remaining = svc.list_feedback("user", "u1", now=t0 + timedelta(seconds=1))
    assert [(it["source_key"], it["dimension"]) for it in remaining] == [("domain:b.com", "*")]
    assert len(svc.list_feedback("user", "u2", now=t0)) == 1
    assert _row_count(tmp_db) == 2
    _assert_real_db_absent()


def test_clear_feedback_specific_dimension_only_deletes_that_scope(tmp_db, t0):
    svc = _svc()
    _seed_clear_matrix(svc, t0)
    cleared = svc.clear_feedback(
        "user", "u1", source_key="domain:a.com", dimension="*", now=t0 + timedelta(seconds=1)
    )
    assert cleared == 1
    remaining = svc.list_feedback("user", "u1", now=t0 + timedelta(seconds=1))
    assert {(it["source_key"], it["dimension"]) for it in remaining} == {
        ("domain:a.com", "ticket_free"),
        ("domain:b.com", "*"),
    }
    assert len(svc.list_feedback("user", "u2", now=t0)) == 1
    assert _row_count(tmp_db) == 3
    _assert_real_db_absent()


def test_clear_feedback_all_subject_returns_count_then_zero(tmp_db, t0):
    svc = _svc()
    _seed_clear_matrix(svc, t0)
    u2_before = svc.list_feedback("user", "u2", now=t0)

    first = svc.clear_feedback("user", "u1", now=t0 + timedelta(seconds=10))
    second = svc.clear_feedback("user", "u1", now=t0 + timedelta(seconds=20))
    assert first == 3 and isinstance(first, int)
    assert second == 0
    assert svc.list_feedback("user", "u1", now=t0 + timedelta(seconds=20)) == []
    assert svc.get_subject_feedback_rows("user", "u1", now=t0 + timedelta(seconds=20)) == []
    assert svc.list_feedback("user", "u2", now=t0) == u2_before
    assert _row_count(tmp_db) == 1
    _assert_real_db_absent()


# ---------------------------------------------------------------------------
# 7. compute_decay / compute_weight / preference_label / REASON_LABELS
# ---------------------------------------------------------------------------


def test_compute_weight_empty_list_exact_one(t0):
    svc = _svc()
    assert svc.compute_weight([], now=t0) == 1.0
    only_level = [_weight_row("domain:a.com", "down", t0, dimension="level")]
    assert svc.compute_weight(only_level, dimension="ticket_free", now=t0) == 1.0


def test_compute_weight_single_up_at_half_life_points(t0):
    svc = _svc()
    rows = [_weight_row("domain:example.com", "up", t0)]
    assert svc.compute_weight(rows, now=t0) == pytest.approx(1.1)
    assert svc.compute_weight(rows, now=t0 + timedelta(days=30)) == pytest.approx(1.05)
    assert svc.compute_weight(rows, now=t0 + timedelta(days=60)) == pytest.approx(1.025)


def test_compute_decay_exact_points():
    svc = _svc()
    assert svc.compute_decay(0, 100) == 1.0
    assert svc.compute_decay(100, 100) == 0.5
    assert svc.compute_decay(-10, 100) == 1.0
    assert svc.compute_decay(200, 100) == pytest.approx(0.25)


def test_compute_weight_twenty_rows_stay_within_bounds(t0):
    svc = _svc()
    up_rows = [_weight_row(f"domain:up{i}.com", "up", t0) for i in range(20)]
    down_rows = [_weight_row(f"domain:down{i}.com", "down", t0) for i in range(20)]
    up_w = svc.compute_weight(up_rows, now=t0)
    down_w = svc.compute_weight(down_rows, now=t0)
    assert 0.6 <= up_w <= 1.8
    assert 0.6 <= down_w <= 1.8
    assert up_w == pytest.approx(1.8)
    assert down_w == pytest.approx(0.6)


def test_compute_weight_fixed_window_prefix_monotonicity(t0):
    """固定 ``now``（同一时间窗）逐条累加反馈：正向单调不减、负向单调不增。"""
    svc = _svc()
    up_rows = [
        _weight_row(f"domain:u{i}.com", "up", t0 - timedelta(hours=i)) for i in range(20)
    ]
    down_rows = [
        _weight_row(f"domain:d{i}.com", "down", t0 - timedelta(hours=i)) for i in range(20)
    ]
    up_weights = [svc.compute_weight(up_rows[:n], now=t0) for n in range(0, 21)]
    down_weights = [svc.compute_weight(down_rows[:n], now=t0) for n in range(0, 21)]
    assert all(b >= a - 1e-9 for a, b in zip(up_weights, up_weights[1:])), up_weights
    assert all(b <= a + 1e-9 for a, b in zip(down_weights, down_weights[1:])), down_weights


@pytest.mark.parametrize(
    "weight,expected",
    [
        (1.2, "偏好提升（权重 1.20）"),
        (0.8, "偏好降低（权重 0.80）"),
        (1.0, ""),
    ],
)
def test_preference_label_exact_strings(weight, expected):
    svc = _svc()
    assert svc.preference_label(weight) == expected


def test_reason_labels_five_whitelist_entries():
    svc = _svc()
    expected = {
        "accurate": "信息准",
        "helpful": "有帮助",
        "spammy": "广告多",
        "outdated": "过时了",
        "unreliable": "不靠谱",
    }
    assert isinstance(svc.REASON_LABELS, dict)
    assert svc.REASON_LABELS == expected
