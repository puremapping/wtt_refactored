#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""010 T006：US1 长期记忆服务测试先行（`app/services/long_term_memory.py`）。

约定（对齐 tasks.md 冻结签名、data-model §1–§5、contracts K1–K3/K5）：
- 顶层不导入被测模块，统一经 ``_svc()`` + ``importlib.import_module`` 延迟导入；
  模块尚不存在时 collect 0 error，每个测试实例以 ModuleNotFoundError 失败。
- 会话与记忆测试只用 ``tmp_db`` 临时库 + ``save_session`` 落会话，绝不调用指向
  真实路径的 ``init_db()``；假时钟 ``T0`` 经 ``now=`` 注入，不 sleep。
- 全程断言真实 ``data/wtt.db``（含 ``-wal``/``-shm``）不存在；零网络/LLM/``git`` 写操作。
"""
import importlib
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

REAL_DB_PATH = Path("data/wtt.db")
REPO_REAL_DB = Path(__file__).resolve().parents[1] / "data" / "wtt.db"
T0 = datetime(2026, 12, 26, 15, 0, 0)

CANDIDATE_KEYS = {
    "id", "session_id", "field", "field_label", "value", "value_text",
    "kind", "evidence", "status", "created_at", "decided_at",
}
MEMORY_KEYS = {
    "id", "field", "field_label", "value", "value_text",
    "source_session_id", "evidence", "created_at", "updated_at",
}
EXTRACT_KEYS = {"field", "value", "evidence"}


def _svc():
    """延迟导入被测服务，保证模块缺失时收集阶段 0 error。"""
    return importlib.import_module("app.services.long_term_memory")


def _config():
    return importlib.import_module("app.core.config")


def _db():
    return importlib.import_module("app.core.db")


def _assert_real_db_absent():
    for p in (
        REAL_DB_PATH,
        Path(str(REAL_DB_PATH) + "-wal"),
        Path(str(REAL_DB_PATH) + "-shm"),
        REPO_REAL_DB,
        Path(str(REPO_REAL_DB) + "-wal"),
        Path(str(REPO_REAL_DB) + "-shm"),
    ):
        assert not p.exists(), f"真实 {p} 不得被创建或触碰"


@pytest.fixture(autouse=True)
def _memory_isolation(monkeypatch):
    """固定写限流默认阈值，并逐条核验真实 data/wtt.db 不存在。"""
    config = _config()
    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 60, raising=False)
    _assert_real_db_absent()
    yield
    _assert_real_db_absent()


@pytest.fixture()
def t0():
    return datetime(2026, 12, 26, 15, 0, 0)


def _row_count(tmp_db, table):
    """统计临时库表行数；表不存在时 try/except 容错返回 0。"""
    assert table in ("memory_candidates", "long_term_memories")
    db_module = _db()
    assert Path(db_module.DB_PATH).resolve() == Path(tmp_db).resolve()
    _assert_real_db_absent()
    with db_module.connect() as conn:
        try:
            row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return 0
            raise
    return int(row[0])


def _candidate_rows(tmp_db, user_id=None, field=None, status=None):
    """直查临时库候选全部状态（pending/accepted/rejected）；表不存在返回 []。"""
    db_module = _db()
    assert Path(db_module.DB_PATH).resolve() == Path(tmp_db).resolve()
    _assert_real_db_absent()
    clauses, params = [], []
    if user_id is not None:
        clauses.append("user_id=?")
        params.append(user_id)
    if field is not None:
        clauses.append("field=?")
        params.append(field)
    if status is not None:
        clauses.append("status=?")
        params.append(status)
    sql = "SELECT * FROM memory_candidates"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    with db_module.connect() as conn:
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return []
            raise
    return [dict(r) for r in rows]


def _save_session(session_id, profile, user_id="uA", messages=None, turn=3):
    """用 Conversation + save_session 把会话写入 tmp_db 临时库。"""
    from app.services.conversation.models import Conversation
    from app.services.conversation.store import save_session

    if messages is None:
        messages = [{"role": "user", "content": "平时喜欢松散的节奏，爱看古建筑，人多的地方尽量避开"}]
    conv = Conversation(
        session_id=session_id,
        messages=list(messages),
        profile=dict(profile),
        turn=turn,
        ready=True,
        created_at=T0.replace(hour=14).isoformat(timespec="seconds"),
    )
    save_session(conv, user_id=user_id)
    return conv


def _user(user_id="uA"):
    return {"id": user_id, "email": f"{user_id}@x.com", "nickname": user_id}


def _assert_candidate_shape(c, m):
    assert isinstance(c, dict)
    assert set(c.keys()) == CANDIDATE_KEYS
    assert c["field"] in m.MEMORY_FIELDS
    assert c["field_label"] == m.FIELD_LABELS[c["field"]]
    assert isinstance(c["value_text"], str) and c["value_text"]
    assert c["kind"] in ("new", "update")
    assert c["status"] in m.CANDIDATE_STATUSES
    assert isinstance(c["evidence"], str) and len(c["evidence"]) <= 60


def _assert_memory_shape(mem, m):
    assert isinstance(mem, dict)
    assert set(mem.keys()) == MEMORY_KEYS
    assert mem["field"] in m.MEMORY_FIELDS
    assert mem["field_label"] == m.FIELD_LABELS[mem["field"]]
    assert isinstance(mem["value_text"], str) and mem["value_text"]
    assert isinstance(mem["evidence"], str) and len(mem["evidence"]) <= 60


# ---------------------------------------------------------------------------
# 1. validate_memory_value
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("紧凑", "紧凑"),
    ("适中", "适中"),
    ("松散", "松散"),
    ("  适中  ", "适中"),
])
def test_validate_pace_valid(raw, expected):
    m = _svc()
    assert m.validate_memory_value("pace", raw) == expected


@pytest.mark.parametrize("bad", ["慢", "飞快", 123, None])
def test_validate_pace_invalid(bad):
    m = _svc()
    with pytest.raises(ValueError):
        m.validate_memory_value("pace", bad)


@pytest.mark.parametrize("value", ["独自", "情侣", "父母", "朋友", "带娃"])
def test_validate_companions_valid(value):
    m = _svc()
    assert m.validate_memory_value("companions", f" {value} ") == value


@pytest.mark.parametrize("bad", ["和爸妈", "", 123, None])
def test_validate_companions_invalid(bad):
    m = _svc()
    with pytest.raises(ValueError):
        m.validate_memory_value("companions", bad)


@pytest.mark.parametrize("field", ["destination", "origin", "summary", "unknown"])
def test_validate_unknown_field_rejected(field):
    m = _svc()
    with pytest.raises(ValueError):
        m.validate_memory_value(field, "紧凑")


@pytest.mark.parametrize("field", ["interests", "avoid"])
def test_validate_list_dedup_keep_order_and_skip_placeholders(field):
    m = _svc()
    out = m.validate_memory_value(field, ["未知", "古建筑", "", "美食", "古建筑", "  ", "博物馆"])
    assert isinstance(out, list)
    assert out == ["古建筑", "美食", "博物馆"]


@pytest.mark.parametrize("bad", [
    [],
    ["未知", "", "  "],
    ["超" * 61],
    [f"兴趣{i}" for i in range(31)],
    "古建筑",
    ("古建筑",),
    None,
    ["我的身份证"],
    [123],
])
def test_validate_list_invalid_cases(bad):
    m = _svc()
    with pytest.raises(ValueError):
        m.validate_memory_value("interests", bad)


# ---------------------------------------------------------------------------
# 2. is_sensitive / SENSITIVE_KEYWORDS / format_value_text
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["我的身份证丢了", "银行卡号", "手机号", "信仰佛教", "性取向"])
def test_is_sensitive_true(text):
    m = _svc()
    assert m.is_sensitive(text) is True


@pytest.mark.parametrize("text", ["古建筑", "咖啡馆", "博物馆", "美食"])
def test_is_sensitive_false(text):
    m = _svc()
    assert m.is_sensitive(text) is False


def test_sensitive_keywords_constant_len_and_members():
    m = _svc()
    assert len(m.SENSITIVE_KEYWORDS) == 35
    required = {"身份证", "银行卡", "手机号", "佛教", "性取向"}
    assert required.issubset(set(m.SENSITIVE_KEYWORDS))


@pytest.mark.parametrize("field,value,expected", [
    ("interests", ["古建筑", "咖啡馆", "美食"], "古建筑、咖啡馆、美食"),
    ("avoid", ["人多"], "人多"),
    ("pace", "松散", "松散"),
    ("companions", "情侣", "情侣"),
])
def test_format_value_text(field, value, expected):
    m = _svc()
    assert m.format_value_text(field, value) == expected


# ---------------------------------------------------------------------------
# 3. extract_profile_candidates / find_evidence_snippet
# ---------------------------------------------------------------------------

def test_extract_profile_candidates_only_stable_fields_and_3_keys():
    m = _svc()
    long_user_text = "前面的闲聊内容" * 20 + "我比较喜欢松散一点的节奏，平时爱看古建筑和博物馆，最好避开人多的地方"
    profile = {
        "pace": "松散",
        "companions": "朋友",
        "interests": ["古建筑", "博物馆"],
        "avoid": ["人多"],
        "destination": "北京",
        "origin": "上海",
        "hours": 6,
        "primary": "文化历史",
        "secondary": ["美食"],
        "must_see": ["故宫"],
        "summary": "想慢慢逛北京",
        "_void": [],
    }
    messages = [
        {"role": "assistant", "content": "紧凑还是松散？你喜欢古建筑吗？"},
        {"role": "user", "content": long_user_text},
    ]
    res = m.extract_profile_candidates(profile, messages)
    assert isinstance(res, list)
    assert res, "合法稳定字段应产生候选"
    fields = [item["field"] for item in res]
    assert fields == list(m.MEMORY_FIELDS)
    forbidden = {"destination", "origin", "hours", "primary", "secondary", "must_see", "summary"}
    assert not (set(fields) & forbidden)
    for item in res:
        assert isinstance(item, dict) and set(item.keys()) == EXTRACT_KEYS
        assert isinstance(item["evidence"], str) and len(item["evidence"]) <= 60
    by_field = {item["field"]: item["value"] for item in res}
    assert by_field["pace"] == "松散"
    assert by_field["interests"] == ["古建筑", "博物馆"]


@pytest.mark.parametrize("override,bad_field", [
    ({"pace": "慢"}, "pace"),
    ({"interests": ["古建筑", "我的身份证"]}, "interests"),
    ({"avoid": ["未知", ""]}, "avoid"),
    ({"interests": ["超" * 61]}, "interests"),
])
def test_extract_profile_candidates_skips_invalid_or_sensitive_field(override, bad_field):
    m = _svc()
    profile = {"pace": "适中", "companions": "独自", "interests": ["古建筑"], "avoid": ["人多"]}
    profile.update(override)
    res = m.extract_profile_candidates(profile, [{"role": "user", "content": "适中 独自 人多"}])
    assert isinstance(res, list)
    fields = [item["field"] for item in res]
    assert bad_field not in fields
    for item in res:
        assert set(item.keys()) == EXTRACT_KEYS
        assert len(item["evidence"]) <= 60


def test_find_evidence_snippet_matches_only_user_role():
    m = _svc()
    only_assistant = [
        {"role": "assistant", "content": "松散的节奏也很适合慢慢逛"},
        {"role": "user", "content": "我想轻松一点，别太赶"},
    ]
    assert m.find_evidence_snippet(only_assistant, "pace", "松散") == ""

    mixed = [
        {"role": "assistant", "content": "assistant_only_marker 松散 给您推荐"},
        {"role": "user", "content": "前缀闲聊" * 20 + "我更喜欢松散地逛，累了就喝咖啡"},
    ]
    snippet = m.find_evidence_snippet(mixed, "pace", "松散")
    assert snippet != ""
    assert "松散" in snippet
    assert "assistant_only_marker" not in snippet
    assert snippet in mixed[1]["content"]
    assert len(snippet) <= 60


def test_find_evidence_snippet_truncates_long_message_and_max_len():
    m = _svc()
    long_msg = "很长的前缀铺垫文字" * 20 + "古建筑" + "后面的补充描述非常多" * 20
    messages = [{"role": "user", "content": long_msg}]
    snippet = m.find_evidence_snippet(messages, "interests", ["古建筑", "美食"])
    assert isinstance(snippet, str)
    assert "古建筑" in snippet
    assert len(snippet) <= 60
    shorter = m.find_evidence_snippet(messages, "interests", ["古建筑"], max_len=20)
    assert isinstance(shorter, str)
    assert len(shorter) <= 20


def test_find_evidence_snippet_blocks_sensitive_window():
    """敏感词落在证据窗口内 → 返回空串；窗口外仍按原规则截取。"""
    m = _svc()
    # 敏感词与身份证号位于关键词前的 10 字窗口
    msg = "另外喜欢博物馆和古建筑，身份证号是110101199901011234"
    messages = [{"role": "user", "content": msg}]
    assert m.find_evidence_snippet(messages, "interests", ["博物馆", "古建筑"]) == ""
    assert m.find_evidence_snippet(messages, "interests", ["古建筑"]) == ""

    # 敏感词位于关键词后的 60 字窗口
    assert m.find_evidence_snippet(
        [{"role": "user", "content": "喜欢博物馆，家庭住址是成都市武侯区"}],
        "interests", ["博物馆"],
    ) == ""

    # 敏感词远离关键词窗口 → 仍截取该窗口（不误伤正常原话片段）
    far = [
        {"role": "user", "content": "身份证号是110101199901011234，" + "闲聊" * 20 + "另外喜欢博物馆"}
    ]
    snippet = m.find_evidence_snippet(far, "interests", ["博物馆"])
    assert snippet and "博物馆" in snippet and "身份证" not in snippet
    assert len(snippet) <= 60


def test_find_evidence_snippet_keeps_non_sensitive_semantics():
    """非敏感窗口保持原语义、角色限定与长度不变；assistant 敏感词不误伤。"""
    m = _svc()
    content = "平时逛展较多，另外喜欢博物馆和古建筑，节奏松散一点"
    key = "博物馆"
    pos = content.find(key)
    start = max(0, pos - 10)
    expected = content[start:start + 60].strip()
    messages = [
        {"role": "assistant", "content": "身份证号是110101199901011234，您喜欢博物馆吗？"},
        {"role": "user", "content": content},
    ]
    assert m.find_evidence_snippet(messages, "interests", ["博物馆", "古建筑"]) == expected
    assert len(expected) <= 60


def test_extract_profile_candidates_sensitive_window_evidence_empty():
    """extract_profile_candidates 传递敏感闸结果：敏感窗口 evidence 为空，其余字段不变。"""
    m = _svc()
    profile = {"pace": "松散", "interests": ["博物馆", "古建筑"]}
    messages = [
        {"role": "user", "content": "另外喜欢博物馆和古建筑，身份证号是110101199901011234"},
        {"role": "user", "content": "我偏好松散的节奏"},
    ]
    items = m.extract_profile_candidates(profile, messages)
    by_field = {i["field"]: i for i in items}
    assert by_field["interests"]["value"] == ["博物馆", "古建筑"]
    assert by_field["interests"]["evidence"] == ""
    assert by_field["pace"]["evidence"] == "我偏好松散的节奏"


def test_owner_id_card_repro_evidence_empty_and_db_clean(tmp_db):
    """owner 原始复现：11+ 连续数字守卫置空证据，DB value/evidence 无 18 位数字串。"""
    m = _svc()
    sid = "ses_uA_owner_repro"
    content = "我身份证号是110101199901011234，另外喜欢博物馆和古建筑"
    messages = [{"role": "user", "content": content}]
    # 关键词「博物馆」回看起点落在 18 位数字内部，扩展后 11+ 数字守卫命中
    assert m.find_evidence_snippet(messages, "interests", ["博物馆", "古建筑"]) == ""
    assert m.find_evidence_snippet(messages, "interests", ["古建筑"]) == ""

    _save_session(
        sid, {"interests": ["博物馆", "古建筑"]}, user_id="uA", messages=messages
    )
    cands = m.refresh_candidates(_user("uA"), sid, now=T0)
    assert len(cands) == 1 and cands[0]["evidence"] == ""
    res = m.act_on_candidate("uA", cands[0]["id"], "confirm", now=T0)
    assert res["memory"]["evidence"] == "" and res["candidate"]["evidence"] == ""

    with _db().connect() as conn:
        mem_rows = [
            dict(r) for r in conn.execute("SELECT * FROM long_term_memories").fetchall()
        ]
    for row in mem_rows + _candidate_rows(tmp_db):
        for col in ("value", "evidence"):
            text = row.get(col) or ""
            assert "110101199901011234" not in text
            assert not re.search(r"\d{11,}", text), f"DB {col} 含 11+ 连续数字: {text!r}"

    # 非敏感普通文本仍正常截取（含 10 位数字标记不误伤）
    normal = "我出门喜欢慢一点节奏松散，原话证据独特标记QWEASDZXC1234567890"
    normal_snippet = m.find_evidence_snippet(
        [{"role": "user", "content": normal}], "pace", "松散"
    )
    assert normal_snippet and "松散" in normal_snippet
    assert "QWEASDZXC1234567890" in normal_snippet
    assert len(normal_snippet) <= 60


# ---------------------------------------------------------------------------
# 4. 候选状态机（tmp_db + save_session）
# ---------------------------------------------------------------------------

def test_refresh_candidates_pending_shape_and_no_memory_write(tmp_db):
    m = _svc()
    sid = "ses_uA_1"
    _save_session(sid, {"pace": "松散", "interests": ["古建筑"]}, user_id="uA")

    items = m.refresh_candidates(_user("uA"), sid, now=T0)
    assert isinstance(items, list) and items
    assert [c["field"] for c in items] == ["pace", "interests"]
    for c in items:
        _assert_candidate_shape(c, m)
        assert c["kind"] == "new"
        assert c["status"] == "pending"
        assert c["session_id"] == sid
        assert c["decided_at"] == ""

    assert m.list_memories("uA") == []
    assert _row_count(tmp_db, "long_term_memories") == 0
    _assert_real_db_absent()


def test_confirm_candidate_writes_memory_and_repeat_idempotent(tmp_db):
    m = _svc()
    sid = "ses_uA_confirm"
    _save_session(sid, {"pace": "松散"}, user_id="uA")
    pending = m.refresh_candidates(_user("uA"), sid, now=T0)
    assert len(pending) == 1
    cid = pending[0]["id"]

    # 不传编辑值时不传 value 关键字（走默认 _UNSET）
    res = m.act_on_candidate("uA", cid, "confirm", now=T0)
    assert isinstance(res, dict)
    assert res["candidate"]["status"] == "accepted"
    assert res["candidate"]["decided_at"] != ""
    mem = res["memory"]
    _assert_memory_shape(mem, m)
    assert mem["value"] == "松散"
    assert mem["source_session_id"] == sid

    memories = m.list_memories("uA")
    assert len(memories) == 1 and memories[0]["value"] == "松散"
    assert _row_count(tmp_db, "long_term_memories") == 1
    assert m.list_candidates("uA") == []

    # 稍后同参数重复确认（不传 value）→ 记忆行数仍 1 且 updated_at / id 不变
    res2 = m.act_on_candidate("uA", cid, "confirm", now=T0 + timedelta(minutes=10))
    assert res2["candidate"]["status"] == "accepted"
    assert res2["memory"]["id"] == mem["id"]
    assert res2["memory"]["updated_at"] == mem["updated_at"]
    assert _row_count(tmp_db, "long_term_memories") == 1
    assert m.list_memories("uA")[0]["updated_at"] == mem["updated_at"]


def test_confirm_candidate_with_edited_value(tmp_db):
    m = _svc()
    sid = "ses_uA_edit"
    _save_session(sid, {"pace": "紧凑"}, user_id="uA")
    cid = m.refresh_candidates(_user("uA"), sid, now=T0)[0]["id"]

    res = m.act_on_candidate("uA", cid, "confirm", value=" 松散 ", now=T0)
    assert res["candidate"]["status"] == "accepted"
    _assert_memory_shape(res["memory"], m)
    assert res["memory"]["value"] == "松散"
    assert [x["value"] for x in m.list_memories("uA")] == ["松散"]


def test_reject_candidate_no_memory_no_revive_until_value_changes(tmp_db):
    m = _svc()
    sid = "ses_uA_rej"
    _save_session(sid, {"pace": "紧凑"}, user_id="uA")
    cand = m.refresh_candidates(_user("uA"), sid, now=T0)[0]

    res = m.act_on_candidate("uA", cand["id"], "reject", now=T0)
    assert res["memory"] is None
    assert res["candidate"]["status"] == "rejected"
    assert res["candidate"]["decided_at"] != ""
    assert _row_count(tmp_db, "long_term_memories") == 0
    assert m.list_memories("uA") == []
    assert m.list_candidates("uA") == []

    # 同会话同值再次 refresh：被拒绝的同值候选不复活
    again = m.refresh_candidates(_user("uA"), sid, now=T0 + timedelta(minutes=5))
    assert all(c["field"] != "pace" for c in again)
    assert all(c["value"] != "紧凑" for c in m.list_candidates("uA", session_id=sid))

    # 同会话画像改为新值 → 重新出现为 pending
    _save_session(sid, {"pace": "松散"}, user_id="uA")
    revived = m.refresh_candidates(_user("uA"), sid, now=T0 + timedelta(minutes=10))
    pace_items = [c for c in revived if c["field"] == "pace"]
    assert len(pace_items) == 1
    assert pace_items[0]["value"] == "松散"
    assert pace_items[0]["status"] == "pending"
    assert pace_items[0]["decided_at"] == ""
    assert pace_items[0]["created_at"] == cand["created_at"]


def test_update_kind_candidate_keeps_old_memory_until_confirm(tmp_db):
    m = _svc()
    s1 = "ses_uA_s1"
    s2 = "ses_uA_s2"
    _save_session(s1, {"pace": "松散"}, user_id="uA")
    cid1 = m.refresh_candidates(_user("uA"), s1, now=T0)[0]["id"]
    mem1 = m.act_on_candidate("uA", cid1, "confirm", now=T0)["memory"]

    _save_session(s2, {"pace": "紧凑"}, user_id="uA")
    s2_items = m.refresh_candidates(_user("uA"), s2, now=T0 + timedelta(hours=1))
    upd = [c for c in s2_items if c["field"] == "pace"]
    assert len(upd) == 1
    assert upd[0]["kind"] == "update"
    assert upd[0]["status"] == "pending"
    assert upd[0]["value"] == "紧凑"

    # 确认前 list_memories 仍是旧值「松散」
    before = [x for x in m.list_memories("uA") if x["field"] == "pace"]
    assert len(before) == 1 and before[0]["value"] == "松散"

    # 确认后 pace 变为「紧凑」且该字段仍只有 1 条记忆
    res = m.act_on_candidate("uA", upd[0]["id"], "confirm", now=T0 + timedelta(hours=2))
    assert res["candidate"]["status"] == "accepted"
    after = [x for x in m.list_memories("uA") if x["field"] == "pace"]
    assert len(after) == 1 and after[0]["value"] == "紧凑"
    assert after[0]["created_at"] == mem1["created_at"]
    assert after[0]["source_session_id"] == s2
    assert _row_count(tmp_db, "long_term_memories") == 1


def test_existing_memory_same_value_new_session_skips_candidate(tmp_db):
    m = _svc()
    s1 = "ses_uA_eq1"
    s3 = "ses_uA_eq3"
    _save_session(s1, {"pace": "松散", "interests": ["古建筑"]}, user_id="uA")
    for c in m.refresh_candidates(_user("uA"), s1, now=T0):
        m.act_on_candidate("uA", c["id"], "confirm", now=T0)
    assert len(m.list_memories("uA")) == 2

    _save_session(s3, {"pace": "松散", "interests": ["博物馆"]}, user_id="uA")
    items = m.refresh_candidates(_user("uA"), s3, now=T0 + timedelta(hours=1))
    fields = [c["field"] for c in items]
    assert "pace" not in fields
    assert fields == ["interests"]
    assert m.list_memories("uA") and len(m.list_memories("uA")) == 2


# ---------------------------------------------------------------------------
# 5. 错误与边界
# ---------------------------------------------------------------------------

def test_refresh_other_user_session_raises_not_found(tmp_db):
    m = _svc()
    sb = "ses_uB_1"
    _save_session(sb, {"pace": "松散"}, user_id="uB")
    with pytest.raises(m.NotFoundError):
        m.refresh_candidates(_user("uA"), sb, now=T0)
    assert _row_count(tmp_db, "memory_candidates") == 0


def test_refresh_missing_session_raises_not_found(tmp_db):
    m = _svc()
    with pytest.raises(m.NotFoundError):
        m.refresh_candidates(_user("uA"), "ses_not_exist", now=T0)


@pytest.mark.parametrize("bad_sid", ["", "x" * 101, None, 123])
def test_refresh_invalid_session_id_raises_value_error(tmp_db, bad_sid):
    m = _svc()
    with pytest.raises(ValueError):
        m.refresh_candidates(_user("uA"), bad_sid, now=T0)


@pytest.mark.parametrize("bad_user", [None, {}])
def test_refresh_invalid_user_raises_value_error(tmp_db, bad_user):
    m = _svc()
    _save_session("ses_uA_valid", {"pace": "松散"}, user_id="uA")
    with pytest.raises(ValueError):
        m.refresh_candidates(bad_user, "ses_uA_valid", now=T0)


@pytest.mark.parametrize("cand_profile,base_profile,bad_value", [
    ({"pace": "紧凑"}, {"pace": "松散"}, None),
    ({"pace": "紧凑"}, {"pace": "松散"}, "飞快"),
    ({"interests": ["博物馆"]}, {"interests": ["古建筑"]}, ["我的身份证"]),
    ({"interests": ["博物馆"]}, {"interests": ["古建筑"]}, "博物馆"),
])
def test_act_confirm_invalid_value_leaves_memory_and_status_unchanged(
    tmp_db, cand_profile, base_profile, bad_value
):
    m = _svc()
    # 先为同一字段确认一条已有记忆，验证失败时既有记忆值也不变
    s0 = "ses_uA_base"
    _save_session(s0, base_profile, user_id="uA")
    for c in m.refresh_candidates(_user("uA"), s0, now=T0):
        m.act_on_candidate("uA", c["id"], "confirm", now=T0)

    sid = "ses_uA_badval"
    _save_session(sid, cand_profile, user_id="uA")
    cands = m.refresh_candidates(_user("uA"), sid, now=T0 + timedelta(minutes=1))
    assert len(cands) == 1 and cands[0]["status"] == "pending"
    cid = cands[0]["id"]
    field = cands[0]["field"]

    before_mem = m.list_memories("uA")
    before_count = _row_count(tmp_db, "long_term_memories")

    # 显式传 value=...（含 value=None）→ ValueError 且零写库
    with pytest.raises(ValueError):
        m.act_on_candidate("uA", cid, "confirm", value=bad_value, now=T0 + timedelta(minutes=2))

    assert m.list_memories("uA") == before_mem
    assert _row_count(tmp_db, "long_term_memories") == before_count
    cur = [c for c in m.list_candidates("uA", session_id=sid) if c["id"] == cid]
    assert len(cur) == 1 and cur[0]["status"] == "pending" and cur[0]["field"] == field
    assert cur[0]["value"] == cands[0]["value"]


@pytest.mark.parametrize("action", ["confirm", "reject"])
def test_act_on_other_user_candidate_raises_not_found(tmp_db, action):
    m = _svc()
    sb = "ses_uB_cand"
    _save_session(sb, {"pace": "松散"}, user_id="uB")
    cid_b = m.refresh_candidates(_user("uB"), sb, now=T0)[0]["id"]

    with pytest.raises(m.NotFoundError):
        m.act_on_candidate("uA", cid_b, action, now=T0)

    # uB 的候选与记忆完全未受影响
    b_cands = m.list_candidates("uB")
    assert len(b_cands) == 1 and b_cands[0]["id"] == cid_b and b_cands[0]["status"] == "pending"
    assert m.list_memories("uB") == []


def test_act_on_missing_candidate_raises_not_found(tmp_db):
    m = _svc()
    with pytest.raises(m.NotFoundError):
        m.act_on_candidate("uA", "mc_not_exist", "confirm", now=T0)


def test_act_on_bogus_action_raises_value_error(tmp_db):
    m = _svc()
    sid = "ses_uA_bogus"
    _save_session(sid, {"pace": "松散"}, user_id="uA")
    cid = m.refresh_candidates(_user("uA"), sid, now=T0)[0]["id"]

    with pytest.raises(ValueError):
        m.act_on_candidate("uA", cid, "bogus", now=T0)
    assert m.list_candidates("uA")[0]["status"] == "pending"
    assert m.list_memories("uA") == []


def test_list_candidates_only_pending_diff_value_and_memory_fields_order(tmp_db):
    m = _svc()
    s1 = "ses_uA_list1"
    # 故意以非 MEMORY_FIELDS 顺序写 profile dict 键
    profile = {"interests": ["古建筑"], "avoid": ["人多"], "pace": "紧凑", "companions": "朋友"}
    _save_session(s1, profile, user_id="uA")
    refreshed = m.refresh_candidates(_user("uA"), s1, now=T0)
    assert [c["field"] for c in refreshed] == ["pace", "companions", "interests", "avoid"]

    listed = m.list_candidates("uA")
    assert [c["field"] for c in listed] == ["pace", "companions", "interests", "avoid"]
    assert all(c["status"] == "pending" for c in listed)
    assert [c["field"] for c in m.list_candidates("uA", session_id=s1)] == [
        "pace", "companions", "interests", "avoid"
    ]

    # reject companions → 非 pending 不再出现在 list_candidates
    cid_comp = next(c["id"] for c in listed if c["field"] == "companions")
    m.act_on_candidate("uA", cid_comp, "reject", now=T0 + timedelta(minutes=1))
    listed = m.list_candidates("uA")
    assert [c["field"] for c in listed] == ["pace", "interests", "avoid"]

    # S2 同值 pace 候选确认后：S1 仍为 pending 但值 == 当前记忆值的 pace 候选被过滤
    s2 = "ses_uA_list2"
    _save_session(s2, {"pace": "紧凑"}, user_id="uA")
    s2_cands = m.refresh_candidates(_user("uA"), s2, now=T0 + timedelta(minutes=2))
    cid_s2_pace = next(c["id"] for c in s2_cands if c["field"] == "pace")
    m.act_on_candidate("uA", cid_s2_pace, "confirm", now=T0 + timedelta(minutes=3))

    memories_by_field = {x["field"]: x["value"] for x in m.list_memories("uA")}
    assert memories_by_field["pace"] == "紧凑"
    final_listed = m.list_candidates("uA")
    assert [c["field"] for c in final_listed] == ["interests", "avoid"]
    for c in final_listed:
        assert c["status"] == "pending"
        assert c["value"] != memories_by_field.get(c["field"])
        _assert_candidate_shape(c, m)


# ---------------------------------------------------------------------------
# 6. 删除/清空记忆同步清理候选残留（P1-2）
# ---------------------------------------------------------------------------

def test_clear_memories_clears_own_candidates_all_statuses_only(tmp_db):
    m = _svc()
    s1 = "ses_uA_clear1"
    s2 = "ses_uA_clear2"
    _save_session(
        s1, {"pace": "松散", "interests": ["古建筑"], "avoid": ["爬山"]}, user_id="uA"
    )
    for c in m.refresh_candidates(_user("uA"), s1, now=T0):
        if c["field"] in ("pace", "interests"):
            m.act_on_candidate("uA", c["id"], "confirm", now=T0)
        else:
            m.act_on_candidate("uA", c["id"], "reject", now=T0)
    _save_session(s2, {"companions": "朋友", "pace": "紧凑"}, user_id="uA")
    m.refresh_candidates(_user("uA"), s2, now=T0 + timedelta(minutes=1))

    sb = "ses_uB_clear1"
    sb2 = "ses_uB_clear2"
    _save_session(sb, {"pace": "适中", "interests": ["博物馆"]}, user_id="uB")
    for c in m.refresh_candidates(_user("uB"), sb, now=T0):
        if c["field"] == "pace":
            m.act_on_candidate("uB", c["id"], "confirm", now=T0)
        else:
            m.act_on_candidate("uB", c["id"], "reject", now=T0)
    _save_session(sb2, {"avoid": ["人多"]}, user_id="uB")
    m.refresh_candidates(_user("uB"), sb2, now=T0 + timedelta(minutes=1))

    a_cands_before = _candidate_rows(tmp_db, "uA")
    b_cands_before = _candidate_rows(tmp_db, "uB")
    b_mems_before = m.list_memories("uB")
    assert {r["status"] for r in a_cands_before} == {"pending", "accepted", "rejected"}
    assert {r["status"] for r in b_cands_before} == {"pending", "accepted", "rejected"}

    cleared = m.clear_memories("uA")
    assert cleared == 2, "返回记忆条数而非候选条数"
    assert _candidate_rows(tmp_db, "uA") == []
    assert _row_count(tmp_db, "memory_candidates") == len(b_cands_before)
    assert _candidate_rows(tmp_db, "uB") == b_cands_before
    assert m.list_memories("uB") == b_mems_before

    # 幂等重复清空返回 0，他人候选仍不变
    assert m.clear_memories("uA") == 0
    assert _candidate_rows(tmp_db, "uA") == []
    assert _candidate_rows(tmp_db, "uB") == b_cands_before


def test_delete_memory_clears_same_field_candidates_only(tmp_db):
    m = _svc()
    s1 = "ses_uA_del1"
    s2 = "ses_uA_del2"
    s3 = "ses_uA_del3"
    _save_session(s1, {"pace": "松散", "interests": ["古建筑"]}, user_id="uA")
    for c in m.refresh_candidates(_user("uA"), s1, now=T0):
        m.act_on_candidate("uA", c["id"], "confirm", now=T0)
    _save_session(s2, {"pace": "紧凑", "companions": "朋友"}, user_id="uA")
    m.refresh_candidates(_user("uA"), s2, now=T0 + timedelta(minutes=1))
    _save_session(s3, {"pace": "适中"}, user_id="uA")
    rej = next(
        c for c in m.refresh_candidates(_user("uA"), s3, now=T0 + timedelta(minutes=2))
        if c["field"] == "pace"
    )
    m.act_on_candidate("uA", rej["id"], "reject", now=T0 + timedelta(minutes=3))

    sb = "ses_uB_del1"
    _save_session(sb, {"pace": "适中", "interests": ["博物馆"]}, user_id="uB")
    b_cands = m.refresh_candidates(_user("uB"), sb, now=T0)
    b_pace = next(c for c in b_cands if c["field"] == "pace")
    b_mem = m.act_on_candidate("uB", b_pace["id"], "confirm", now=T0)["memory"]

    a_cands_before = _candidate_rows(tmp_db, "uA")
    b_cands_before = _candidate_rows(tmp_db, "uB")
    b_mems_before = m.list_memories("uB")
    assert {r["status"] for r in _candidate_rows(tmp_db, "uA", field="pace")} == {
        "pending", "accepted", "rejected"
    }

    # 越权/不存在 delete → False，双方候选零变化
    assert m.delete_memory("uA", b_mem["id"]) is False
    assert m.delete_memory("uA", "m_nonexistent_us2_del") is False
    assert _candidate_rows(tmp_db, "uA") == a_cands_before
    assert _candidate_rows(tmp_db, "uB") == b_cands_before

    pace_mem = next(x for x in m.list_memories("uA") if x["field"] == "pace")
    assert m.delete_memory("uA", pace_mem["id"]) is True
    assert _candidate_rows(tmp_db, "uA", field="pace") == []
    assert len(_candidate_rows(tmp_db, "uA", field="interests")) == 1
    assert len(_candidate_rows(tmp_db, "uA", field="companions")) == 1
    assert _candidate_rows(tmp_db, "uB") == b_cands_before
    assert m.list_memories("uB") == b_mems_before

    # 重复删除 → False，候选不被再次改动
    assert m.delete_memory("uA", pace_mem["id"]) is False
    assert _candidate_rows(tmp_db, "uA") == [
        r for r in a_cands_before if r["field"] != "pace"
    ]
