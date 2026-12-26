#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""010 T007：长期记忆 US1 候选与确认 API 测试先行（`tests/test_memory_api.py`）。

约定（与 Dispatch P06 一致）：
- `app/routers/memories.py` 尚未挂载到 `app.main`，当前阶段 `--collect-only` 0 error，
  运行 `passed == 0`（全部因路由 404 断言失败红灯）。
- 登录态经 `app.dependency_overrides[deps.current_user_optional]` 注入/置 None，
  fixture teardown 统一 `pop` 清理。
- `app.routers.memories` 通过 `importlib.import_module` 在辅助函数内延迟导入并容错，
  保证模块/路由未创建时 collect 不报错。
- 全部使用 `tmp_db` 临时库 + `save_session` 造会话；零网络 / 零 LLM / 不读 `.env` /
  不创建真实 `data/wtt.db`。
- 后续 US3 守卫测试在文件末尾追加并使用 `test_guard_` 前缀。
"""
import importlib
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.core.config as config
import app.core.db as db
from app.main import app
from app.routers import deps
from app.services.conversation.models import Conversation
from app.services.conversation.store import save_session

MEMORIES_URL = "/api/memories"
CANDIDATES_URL = "/api/memories/candidates"

CANDIDATE_KEYS = {
    "id",
    "session_id",
    "field",
    "field_label",
    "value",
    "value_text",
    "kind",
    "evidence",
    "status",
    "created_at",
    "decided_at",
}
MEMORY_KEYS = {
    "id",
    "field",
    "field_label",
    "value",
    "value_text",
    "source_session_id",
    "evidence",
    "created_at",
    "updated_at",
}
LIST_BODY_KEYS = {"ok", "items"}
ACT_BODY_KEYS = {"ok", "candidate", "memory"}

USER_A = {"id": "uA", "email": "a@example.com", "nickname": "A"}
USER_B = {"id": "uB", "email": "b@example.com", "nickname": "B"}


# ---------------------------------------------------------------------------
# 公共辅助（延迟/容错，保证未实现阶段 collect 0 error）
# ---------------------------------------------------------------------------


def _mem_router():
    """延迟导入 app.routers.memories；不存在或导入失败时返回 None。"""
    try:
        return importlib.import_module("app.routers.memories")
    except Exception:
        return None


def _reset_memory_limiter():
    """容错调用 reset_memory_limiter，并兜底同步阈值与清空计数。"""
    mem_router = _mem_router()
    if mem_router is None:
        return
    fn = getattr(mem_router, "reset_memory_limiter", None)
    if callable(fn):
        try:
            fn()
        except Exception:
            pass
    lim = getattr(mem_router, "_memory_limiter", None)
    if lim is not None:
        try:
            lim.max_events = int(config.MEMORY_RATE_USER_PER_MIN)
        except Exception:
            pass


def _table_rows(table, user_id=None):
    """用 db.connect() 查临时库表行；表不存在（sqlite3.OperationalError）返回 []。"""
    assert table in ("memory_candidates", "long_term_memories")
    try:
        with db.connect() as conn:
            if user_id is None:
                rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            else:
                rows = conn.execute(
                    f"SELECT * FROM {table} WHERE user_id=?", (user_id,)
                ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


def _candidate_rows(user_id=None):
    return _table_rows("memory_candidates", user_id)


def _memory_rows(user_id=None):
    return _table_rows("long_term_memories", user_id)


def _login(user):
    app.dependency_overrides[deps.current_user_optional] = lambda: dict(user)


def _logout():
    app.dependency_overrides.pop(deps.current_user_optional, None)


def _assert_no_repo_db():
    assert not Path("data/wtt.db").exists(), "不允许出现真实 data/wtt.db"
    assert not Path("data/wtt.db-wal").exists(), "不允许出现真实 data/wtt.db-wal"
    assert not Path("data/wtt.db-shm").exists(), "不允许出现真实 data/wtt.db-shm"


def _save_conv(session_id, user_id, profile, messages=None):
    if messages is None:
        messages = [
            {
                "role": "user",
                "content": "我想去成都慢慢逛，节奏松散一点，喜欢古建筑",
            }
        ]
    conv = Conversation(
        session_id=session_id,
        profile=dict(profile),
        messages=list(messages),
        turn=2,
        ready=False,
        created_at="2026-12-26T10:00:00",
    )
    save_session(conv, user_id=user_id)
    return conv


def _seed_a_session_and_candidates(client):
    """登录 A 造 S1（含 pace/interests/destination）并提取候选，返回候选 items。"""
    _login(USER_A)
    s1 = "sess-a-s1"
    _save_conv(
        s1,
        USER_A["id"],
        {"pace": "松散", "interests": ["古建筑"], "destination": "成都"},
    )
    resp = client.post(CANDIDATES_URL, json={"session_id": s1})
    assert resp.status_code == 200, (
        f"预置候选生成期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    items = resp.json()["items"]
    assert isinstance(items, list) and items, "预置会话应至少生成一条 pending 候选"
    return s1, items


def _assert_detail_readable(resp, chinese=False):
    body = resp.json()
    detail = body.get("detail")
    assert isinstance(detail, str) and detail.strip(), (
        f"detail 必须为非空字符串: {resp.text[:200]}"
    )
    if chinese:
        assert any("\u4e00" <= ch <= "\u9fff" for ch in detail), (
            f"401 detail 应为可读中文: {detail!r}"
        )
    return detail


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _memory_clean_state(tmp_db, monkeypatch):
    """每个测试默认绑定临时库，限流阈值归 60 并重置，teardown 清 override。"""
    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 60, raising=False)
    _reset_memory_limiter()
    yield
    _logout()
    _reset_memory_limiter()
    _assert_no_repo_db()


@pytest.fixture()
def client(tmp_db):
    with TestClient(app) as c:
        yield c
    _logout()


# ---------------------------------------------------------------------------
# 1. 未登录 4 个操作全 401
# ---------------------------------------------------------------------------


def test_mapi_unauth_401(client):
    app.dependency_overrides[deps.current_user_optional] = lambda: None
    s1 = "sess-unauth-s1"
    _save_conv(s1, USER_A["id"], {"pace": "松散", "interests": ["古建筑"]})

    before_cand = _candidate_rows()
    before_mem = _memory_rows()

    responses = [
        client.get(MEMORIES_URL),
        client.get(CANDIDATES_URL),
        client.post(CANDIDATES_URL, json={"session_id": s1}),
        client.post(
            f"{CANDIDATES_URL}/mc_unauth_dummy",
            json={"action": "confirm"},
        ),
    ]
    for resp in responses:
        assert resp.status_code == 401, (
            f"未登录访问期望 401，实际 {resp.status_code}: {resp.text[:200]}"
        )
        _assert_detail_readable(resp, chinese=True)

    assert _candidate_rows() == before_cand, "未登录请求不得改动候选表"
    assert _memory_rows() == before_mem, "未登录请求不得改动记忆表"
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 2. 生成与列表：200 精确键集合、Candidate 11 键、未确认记忆为空
# ---------------------------------------------------------------------------


def test_mapi_generate_and_list_shape(client):
    _login(USER_A)
    s1 = "sess-a-shape-s1"
    _save_conv(
        s1,
        USER_A["id"],
        {"pace": "松散", "interests": ["古建筑"], "destination": "成都"},
    )

    resp = client.post(CANDIDATES_URL, json={"session_id": s1})
    assert resp.status_code == 200, (
        f"生成候选期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert set(body.keys()) == LIST_BODY_KEYS
    assert body["ok"] is True
    items = body["items"]
    assert isinstance(items, list) and len(items) >= 2, (
        "pace 与 interests 均应生成候选（destination 不生成）"
    )
    for item in items:
        assert set(item.keys()) == CANDIDATE_KEYS, (
            f"Candidate 键集合不符: {sorted(item.keys())}"
        )
        assert item["session_id"] == s1
        assert item["status"] == "pending"
        assert item["field"] in {"pace", "interests"}
        assert isinstance(item["field_label"], str) and item["field_label"]
        assert isinstance(item["value_text"], str) and item["value_text"]

    # 未确认前 GET /api/memories → 200 2 键且 items == []
    g_mem = client.get(MEMORIES_URL)
    assert g_mem.status_code == 200
    gb_mem = g_mem.json()
    assert set(gb_mem.keys()) == LIST_BODY_KEYS
    assert gb_mem["ok"] is True and gb_mem["items"] == []

    # GET 全部候选与按 session_id 过滤返回同一批 pending 候选
    g_all = client.get(CANDIDATES_URL)
    assert g_all.status_code == 200
    gb_all = g_all.json()
    assert set(gb_all.keys()) == LIST_BODY_KEYS
    assert gb_all["ok"] is True

    g_s1 = client.get(CANDIDATES_URL, params={"session_id": s1})
    assert g_s1.status_code == 200
    gb_s1 = g_s1.json()
    assert set(gb_s1.keys()) == LIST_BODY_KEYS
    assert gb_s1["ok"] is True

    expected_sorted = sorted(items, key=lambda i: i["id"])
    assert sorted(gb_all["items"], key=lambda i: i["id"]) == expected_sorted
    assert sorted(gb_s1["items"], key=lambda i: i["id"]) == expected_sorted
    for item in gb_s1["items"]:
        assert set(item.keys()) == CANDIDATE_KEYS
        assert item["status"] == "pending"

    # 确认前长期记忆表仍 0 行
    assert _memory_rows() == []
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 3. 生成候选 400 矩阵（参数化 10 例）+ 他人会话 404
# ---------------------------------------------------------------------------


def _generate_400_cases():
    return [
        pytest.param({}, id="missing_session_id"),
        pytest.param({"json": {}}, id="empty_object"),
        pytest.param({"json": {"session_id": ""}}, id="session_id_empty"),
        pytest.param({"json": {"session_id": "   "}}, id="session_id_blank"),
        pytest.param({"json": {"session_id": "s" * 101}}, id="session_id_101_chars"),
        pytest.param({"json": {"session_id": 123}}, id="session_id_int_123"),
        pytest.param(
            {"content": "bad", "headers": {"Content-Type": "application/json"}},
            id="non_json_body",
        ),
        pytest.param({"json": [1]}, id="json_array_body"),
        pytest.param({"json": {"session_id": None}}, id="session_id_null"),
        pytest.param({"json": {"session_id": True}}, id="session_id_bool_true"),
    ]


@pytest.mark.parametrize("req_kwargs", _generate_400_cases())
def test_mapi_generate_400_and_404(client, req_kwargs):
    # 先造合法会话 S1 并生成候选（让候选表非空，更强验证 400 零写库/零改行）
    s1, _ = _seed_a_session_and_candidates(client)
    sb = "sess-b-sb"
    _save_conv(sb, USER_B["id"], {"pace": "紧凑", "interests": ["博物馆"]})

    before_cand = _candidate_rows()
    before_mem = _memory_rows()
    assert before_cand and len(before_cand) >= 1

    kwargs = dict(req_kwargs)
    extra_headers = kwargs.pop("headers", None) or {}
    resp = client.post(CANDIDATES_URL, headers=extra_headers, **kwargs)
    assert resp.status_code == 400, (
        f"期望 400，实际 {resp.status_code}: {resp.text[:200]} (kwargs={kwargs!r})"
    )
    _assert_detail_readable(resp)
    assert _candidate_rows() == before_cand, "400 请求不得改变候选表行/字段"
    assert _memory_rows() == before_mem, "400 请求不得改变记忆表行/字段"

    # 登录 A 调他人会话 SB（属于 uB）或不存在的会话 → 404，detail 含「会话不存在」且无堆栈
    for bad_sid in (sb, "sess_not_exist_404"):
        r404 = client.post(CANDIDATES_URL, json={"session_id": bad_sid})
        assert r404.status_code == 404, (
            f"越权/不存在会话期望 404，实际 {r404.status_code}: {r404.text[:200]}"
        )
        d404 = _assert_detail_readable(r404)
        assert "会话不存在" in d404, f"404 detail 应含「会话不存在」，实际 {d404!r}"
        assert "Traceback" not in r404.text and "Traceback" not in d404
    assert _candidate_rows() == before_cand
    assert _memory_rows() == before_mem
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 4. 候选 confirm/400/404/user_id 忽略/主体隔离（附 reject）
# ---------------------------------------------------------------------------


def test_mapi_candidates_400_404_and_user_id_ignored(client):
    s1, items_a = _seed_a_session_and_candidates(client)
    pace_item = next((i for i in items_a if i["field"] == "pace"), None)
    assert pace_item is not None, "应生成 pace 候选"
    cid = pace_item["id"]
    other_a_item = next(
        (i for i in items_a if i["field"] != "pace"), None
    )

    # 造 uB 的会话与候选，取得他人 cid
    _login(USER_B)
    sb = "sess-b-cand"
    _save_conv(sb, USER_B["id"], {"pace": "紧凑"})
    rb_gen = client.post(CANDIDATES_URL, json={"session_id": sb})
    assert rb_gen.status_code == 200
    items_b = rb_gen.json()["items"]
    assert items_b, "uB 会话应生成候选"
    b_cid = items_b[0]["id"]
    b_mem_before = _memory_rows(USER_B["id"])

    # 切回 A 做候选操作测试
    _login(USER_A)
    cand_before = _candidate_rows()
    mem_before = _memory_rows()
    url = f"{CANDIDATES_URL}/{cid}"

    # 4a. 400 矩阵：显式 value=null、非法枚举值、非法 action、缺 action
    bad_bodies = [
        {"action": "confirm", "value": None},
        {"action": "confirm", "value": "飞快"},
        {"action": "bogus"},
        {},
    ]
    for bad_body in bad_bodies:
        r400 = client.post(url, json=bad_body)
        assert r400.status_code == 400, (
            f"body={bad_body!r} 期望 400，实际 {r400.status_code}: {r400.text[:200]}"
        )
        _assert_detail_readable(r400)
        assert _memory_rows() == mem_before, f"400 不得写记忆表: {bad_body!r}"
        assert _candidate_rows() == cand_before, f"400 不得改候选状态: {bad_body!r}"

    # 4b. 不存在的 cid 与他人 cid → 统一 404 且 detail 字符串完全相同
    r_missing = client.post(
        f"{CANDIDATES_URL}/mc_nonexistent", json={"action": "confirm"}
    )
    r_other = client.post(f"{CANDIDATES_URL}/{b_cid}", json={"action": "confirm"})
    assert r_missing.status_code == 404, (
        f"不存在候选期望 404，实际 {r_missing.status_code}"
    )
    assert r_other.status_code == 404, (
        f"他人候选期望 404，实际 {r_other.status_code}"
    )
    d_missing = _assert_detail_readable(r_missing)
    d_other = _assert_detail_readable(r_other)
    assert isinstance(d_missing, str) and d_missing == d_other, (
        f"不存在与他人候选的 404 detail 必须完全一致: {d_missing!r} vs {d_other!r}"
    )
    assert _candidate_rows() == cand_before
    assert _memory_rows() == mem_before

    # 4c. 确认并伪造 body user_id="uB" → 归属仍为 A，memory 9 键
    r_ok = client.post(
        url, json={"action": "confirm", "user_id": USER_B["id"]}
    )
    assert r_ok.status_code == 200, (
        f"confirm 期望 200，实际 {r_ok.status_code}: {r_ok.text[:200]}"
    )
    b_ok = r_ok.json()
    assert set(b_ok.keys()) == ACT_BODY_KEYS
    assert b_ok["ok"] is True
    assert isinstance(b_ok["memory"], dict)
    assert set(b_ok["memory"].keys()) == MEMORY_KEYS
    assert isinstance(b_ok["candidate"], dict)
    assert set(b_ok["candidate"].keys()) == CANDIDATE_KEYS
    assert b_ok["memory"]["source_session_id"] == s1, (
        "返回记忆来源会话必须是 A 的会话，忽略 body user_id"
    )
    assert b_ok["memory"]["field"] == "pace"
    assert b_ok["candidate"]["status"] == "accepted"

    # 记忆行归属 A，uB 记忆无新增
    assert len(_memory_rows(USER_A["id"])) == 1
    assert _memory_rows(USER_B["id"]) == b_mem_before
    for row in _memory_rows(USER_A["id"]):
        assert row["user_id"] == USER_A["id"]

    # 4d. 附：reject 返回 200 3 键且 memory is None（若会话含第二候选）
    if other_a_item is not None:
        cid2 = other_a_item["id"]
        mem_count_before_reject = len(_memory_rows(USER_A["id"]))
        r_rej = client.post(f"{CANDIDATES_URL}/{cid2}", json={"action": "reject"})
        assert r_rej.status_code == 200, (
            f"reject 期望 200，实际 {r_rej.status_code}: {r_rej.text[:200]}"
        )
        b_rej = r_rej.json()
        assert set(b_rej.keys()) == ACT_BODY_KEYS
        assert b_rej["memory"] is None
        assert set(b_rej["candidate"].keys()) == CANDIDATE_KEYS
        assert b_rej["candidate"]["status"] == "rejected"
        assert len(_memory_rows(USER_A["id"])) == mem_count_before_reject

    # 4e. GET /api/memories 返回该条记忆（9 键）；B 看不到 A 的记忆
    ga = client.get(MEMORIES_URL)
    assert ga.status_code == 200
    ba = ga.json()
    assert set(ba.keys()) == LIST_BODY_KEYS
    assert len(ba["items"]) == 1
    assert set(ba["items"][0].keys()) == MEMORY_KEYS
    assert ba["items"][0]["id"] == b_ok["memory"]["id"]
    assert ba["items"][0]["source_session_id"] == s1

    # 已确认的候选不再出现在 pending 列表
    ga_cand = client.get(CANDIDATES_URL)
    assert ga_cand.status_code == 200
    pending_ids_a = [i["id"] for i in ga_cand.json()["items"]]
    assert cid not in pending_ids_a

    _login(USER_B)
    gb = client.get(MEMORIES_URL)
    assert gb.status_code == 200
    bb = gb.json()
    assert set(bb.keys()) == LIST_BODY_KEYS
    assert bb["items"] == [], "B 的 GET 不得看到 A 的记忆"
    assert _memory_rows(USER_B["id"]) == b_mem_before
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 5. GET 候选 query session_id 超长 400
# ---------------------------------------------------------------------------


def test_mapi_candidates_query_too_long_400(client):
    _login(USER_A)
    resp = client.get(CANDIDATES_URL, params={"session_id": "s" * 101})
    assert resp.status_code == 400, (
        f"query session_id 101 字期望 400，实际 {resp.status_code}: {resp.text[:200]}"
    )
    _assert_detail_readable(resp)
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 6. 写限流：阈值 1 下第 2 次写 429 零写库，两个 GET 不受误伤
# ---------------------------------------------------------------------------


def test_mapi_write_rate_limit(client, monkeypatch):
    s1, items = _seed_a_session_and_candidates(client)
    cid = next(i["id"] for i in items if i["field"] == "pace")

    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 1)
    _reset_memory_limiter()
    mem_router = _mem_router()
    lim = getattr(mem_router, "_memory_limiter", None) if mem_router else None
    if lim is not None:
        try:
            lim.max_events = 1
        except Exception:
            pass

    before_mem = _memory_rows()
    before_cand = _candidate_rows()

    # 第 1 次写：POST /api/memories/candidates → 200
    r1 = client.post(CANDIDATES_URL, json={"session_id": s1})
    assert r1.status_code == 200, (
        f"限流阈值 1 下第 1 次写期望 200，实际 {r1.status_code}: {r1.text[:200]}"
    )
    assert _memory_rows() == before_mem

    # 第 2 次写：confirm 候选 → 429，记忆表未因 confirm 新增行
    r2 = client.post(f"{CANDIDATES_URL}/{cid}", json={"action": "confirm"})
    assert r2.status_code == 429, (
        f"限流阈值 1 下第 2 次写期望 429，实际 {r2.status_code}: {r2.text[:200]}"
    )
    _assert_detail_readable(r2)
    assert _memory_rows() == before_mem, "429 的 confirm 不得写入长期记忆"
    assert _candidate_rows() == before_cand, "429 的 confirm 不得改动候选行状态"

    # 两个 GET 读接口不受写限流误伤，仍 200
    g1 = client.get(MEMORIES_URL)
    assert g1.status_code == 200 and set(g1.json().keys()) == LIST_BODY_KEYS
    g2 = client.get(CANDIDATES_URL)
    assert g2.status_code == 200 and set(g2.json().keys()) == LIST_BODY_KEYS
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 7. US3 守卫（T017）：匿名 401 零写 / 跨用户隔离与伪造 / 敏感双闸 /
#    events·日志·画像·证据表零污染（仅末尾追加，不改上面任何已有行）
# ---------------------------------------------------------------------------
import logging  # noqa: E402  （追加段落自带依赖）
import re  # noqa: E402
from uuid import uuid4  # noqa: E402

_GUARD_SENSITIVE_SAMPLES = [
    pytest.param("身份证号110101199001011234", id="id_card"),
    pytest.param("银行卡6222000000000000", id="bank_card"),
    pytest.param("手机号13900000000", id="phone"),
    pytest.param("家庭住址成都市武侯区", id="home_address"),
    pytest.param("宗教信仰佛教", id="religion"),
    pytest.param("月收入两万元", id="income"),
]
_GUARD_SENSITIVE_WORDS = ("身份证", "银行卡", "手机号", "家庭住址", "宗教", "收入")
_GUARD_NORMAL_INTERESTS = ["古建筑", "博物馆", "美食"]
_GUARD_EVIDENCE_MARKER = "原话证据独特标记QWEASDZXC1234567890"
_GUARD_EDIT_MARKER = "独特标记偏好XYZ"


def _guard_count(table):
    """统计临时库非记忆表行数（events / evidence_records / source_feedback / sessions）。"""
    assert table in ("events", "evidence_records", "source_feedback", "sessions")
    with db.connect() as conn:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def _guard_sessions_snapshot():
    """sessions 的 (id, profile) 全量快照（按 id 排序，逐字节可比较）。"""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, profile FROM sessions ORDER BY id"
        ).fetchall()
    return [(r["id"], r["profile"]) for r in rows]


def _guard_assert_no_sensitive_in_db(words=_GUARD_SENSITIVE_WORDS):
    """断言临时库记忆/候选的 value 与 evidence 均不含任何敏感词。"""
    for row in _memory_rows() + _candidate_rows():
        for col in ("value", "evidence"):
            text = row.get(col) or ""
            for word in words:
                assert word not in text, (
                    f"库中 {col} 出现敏感词「{word}」: {text!r}"
                )


def _guard_insert_candidate(user_id, session_id, field, value_json, evidence=""):
    """在临时库补一条 pending 候选，不新增会话（用于清理后重建确认路径）。"""
    cid = f"mc_guard_{uuid4().hex}"
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO memory_candidates "
            "(id, user_id, session_id, field, value, evidence, status, created_at, decided_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, '')",
            (cid, user_id, session_id, field, value_json, evidence, "2026-12-26T15:00:00"),
        )
    return cid


def test_guard_sensitive_evidence_window_blocked(client):
    """证据片段敏感闸：含身份证号与「博物馆」的用户消息 → 候选/确认记忆 evidence 为空。"""
    _login(USER_A)
    sid = "sess-guard-evidence-sens"
    message = "另外喜欢博物馆和古建筑，身份证号是110101199901011234"
    _save_conv(
        sid,
        USER_A["id"],
        {"pace": "松散", "interests": ["博物馆", "古建筑"]},
        messages=[{"role": "user", "content": message}],
    )

    r_gen = client.post(CANDIDATES_URL, json={"session_id": sid})
    assert r_gen.status_code == 200, (
        f"提取候选期望 200，实际 {r_gen.status_code}: {r_gen.text[:200]}"
    )
    items = r_gen.json()["items"]
    assert {i["field"] for i in items} == {"pace", "interests"}
    for item in items:
        assert set(item.keys()) == CANDIDATE_KEYS
        assert item["evidence"] == "", (
            f"候选 evidence 不得落库含敏感词的原话片段: {item['evidence']!r}"
        )
    assert "身份证" not in r_gen.text
    assert "110101199901011234" not in r_gen.text

    for item in items:
        r_conf = client.post(
            f"{CANDIDATES_URL}/{item['id']}", json={"action": "confirm"}
        )
        assert r_conf.status_code == 200, (
            f"confirm 期望 200，实际 {r_conf.status_code}: {r_conf.text[:200]}"
        )
        body = r_conf.json()
        assert set(body.keys()) == ACT_BODY_KEYS
        assert set(body["memory"].keys()) == MEMORY_KEYS
        assert body["memory"]["evidence"] == ""
        assert body["candidate"]["evidence"] == ""
    assert "110101199901011234" not in r_conf.text

    g_mem = client.get(MEMORIES_URL)
    assert g_mem.status_code == 200
    mem_items = g_mem.json()["items"]
    assert len(mem_items) == 2
    assert all(m["evidence"] == "" for m in mem_items)

    # DB 中记忆/候选的 value 与 evidence 均无敏感词与身份证号
    _guard_assert_no_sensitive_in_db()
    for row in _memory_rows() + _candidate_rows():
        for col in ("value", "evidence"):
            assert "110101199901011234" not in (row.get(col) or "")
    _assert_no_repo_db()


def test_guard_owner_id_card_repro_evidence_empty(client):
    """owner 原始复现：11+ 连续数字守卫 → evidence 为空、DB 无 18 位数字串，普通文本不误伤。"""
    _login(USER_A)
    sid = "sess-guard-owner-idcard"
    message = "我身份证号是110101199901011234，另外喜欢博物馆和古建筑"
    _save_conv(
        sid,
        USER_A["id"],
        {"interests": ["博物馆", "古建筑"]},
        messages=[{"role": "user", "content": message}],
    )

    r_gen = client.post(CANDIDATES_URL, json={"session_id": sid})
    assert r_gen.status_code == 200, (
        f"提取候选期望 200，实际 {r_gen.status_code}: {r_gen.text[:200]}"
    )
    items = r_gen.json()["items"]
    assert len(items) == 1 and items[0]["field"] == "interests"
    assert items[0]["evidence"] == ""
    assert "110101199901011234" not in r_gen.text

    r_conf = client.post(
        f"{CANDIDATES_URL}/{items[0]['id']}", json={"action": "confirm"}
    )
    assert r_conf.status_code == 200, (
        f"confirm 期望 200，实际 {r_conf.status_code}: {r_conf.text[:200]}"
    )
    body = r_conf.json()
    assert set(body.keys()) == ACT_BODY_KEYS
    assert set(body["memory"].keys()) == MEMORY_KEYS
    assert body["memory"]["evidence"] == ""
    assert body["candidate"]["evidence"] == ""
    assert "110101199901011234" not in r_conf.text

    g_mem = client.get(MEMORIES_URL)
    assert g_mem.status_code == 200
    mem_items = g_mem.json()["items"]
    assert len(mem_items) == 1 and mem_items[0]["evidence"] == ""

    _guard_assert_no_sensitive_in_db()
    for row in _memory_rows() + _candidate_rows():
        for col in ("value", "evidence"):
            text = row.get(col) or ""
            assert "110101199901011234" not in text
            assert not re.search(r"\d{11,}", text), f"DB {col} 含 11+ 连续数字: {text!r}"

    # 非敏感普通文本仍正常截取（含 10 位数字标记不误伤）
    normal_sid = "sess-guard-owner-normal"
    normal_msg = "我出门喜欢慢一点节奏松散，原话证据独特标记QWEASDZXC1234567890"
    _save_conv(
        normal_sid,
        USER_A["id"],
        {"pace": "松散"},
        messages=[{"role": "user", "content": normal_msg}],
    )
    r_normal = client.post(CANDIDATES_URL, json={"session_id": normal_sid})
    assert r_normal.status_code == 200
    normal_items = r_normal.json()["items"]
    assert len(normal_items) == 1
    assert "松散" in normal_items[0]["evidence"]
    assert "QWEASDZXC1234567890" in normal_items[0]["evidence"]
    _assert_no_repo_db()


def test_guard_unauth_all_ops_401(client):
    """匿名对全部 7 个操作 → 401，且 memory_candidates / long_term_memories 零改动。"""
    s1, items = _seed_a_session_and_candidates(client)
    pace_item = next((i for i in items if i["field"] == "pace"), None)
    assert pace_item is not None, "预置会话应生成 pace 候选"
    r_conf = client.post(
        f"{CANDIDATES_URL}/{pace_item['id']}", json={"action": "confirm"}
    )
    assert r_conf.status_code == 200, (
        f"预置确认期望 200，实际 {r_conf.status_code}: {r_conf.text[:200]}"
    )
    mid = r_conf.json()["memory"]["id"]

    # 切匿名：override 返回 None
    app.dependency_overrides[deps.current_user_optional] = lambda: None

    before_cand = _candidate_rows()
    before_mem = _memory_rows()
    assert before_cand and before_mem, "预置数据应使两张记忆表均非空"

    responses = [
        client.get(MEMORIES_URL),
        client.delete(MEMORIES_URL),
        client.get(CANDIDATES_URL, params={"session_id": s1}),
        client.post(CANDIDATES_URL, json={"session_id": s1}),
        client.post(
            f"{CANDIDATES_URL}/{pace_item['id']}", json={"action": "confirm"}
        ),
        client.put(f"{MEMORIES_URL}/{mid}", json={"value": "紧凑"}),
        client.delete(f"{MEMORIES_URL}/{mid}"),
    ]
    assert len(responses) == 7, "必须覆盖全部 7 个操作"
    for resp in responses:
        assert resp.status_code == 401, (
            f"匿名访问期望 401，实际 {resp.status_code}: {resp.text[:200]}"
        )
        _assert_detail_readable(resp, chinese=True)
        assert "Traceback" not in resp.text

    assert _candidate_rows() == before_cand, "匿名请求不得改动候选表"
    assert _memory_rows() == before_mem, "匿名请求不得改动记忆表"
    _assert_no_repo_db()


def test_guard_cross_user_isolation_and_forge(client):
    """A/B 跨用户隔离：越权 404 不可区分 + 伪造 user_id 被忽略 + B 数据零变化。"""
    # ── 用户 A：会话 S_A，确认 pace 一条记忆，interests 留 pending ──
    _login(USER_A)
    s_a = "sess-guard-iso-a"
    _save_conv(s_a, USER_A["id"], {"pace": "松散", "interests": ["古建筑"]})
    r_ga = client.post(CANDIDATES_URL, json={"session_id": s_a})
    assert r_ga.status_code == 200, (
        f"A 提取候选期望 200，实际 {r_ga.status_code}: {r_ga.text[:200]}"
    )
    items_a = r_ga.json()["items"]
    pace_a = next((i for i in items_a if i["field"] == "pace"), None)
    cand_a_pending = next((i for i in items_a if i["field"] == "interests"), None)
    assert pace_a is not None and cand_a_pending is not None, (
        "A 应同时有 pace 与 interests 候选"
    )
    r_a_conf = client.post(
        f"{CANDIDATES_URL}/{pace_a['id']}", json={"action": "confirm"}
    )
    assert r_a_conf.status_code == 200, (
        f"A 确认候选期望 200，实际 {r_a_conf.status_code}: {r_a_conf.text[:200]}"
    )
    mem_a_id = r_a_conf.json()["memory"]["id"]

    # ── 用户 B：会话 S_B，确认 pace 一条记忆，interests 留 pending ──
    _login(USER_B)
    s_b = "sess-guard-iso-b"
    _save_conv(s_b, USER_B["id"], {"pace": "紧凑", "interests": ["博物馆"]})
    r_gb = client.post(CANDIDATES_URL, json={"session_id": s_b})
    assert r_gb.status_code == 200, (
        f"B 提取候选期望 200，实际 {r_gb.status_code}: {r_gb.text[:200]}"
    )
    items_b = r_gb.json()["items"]
    pace_b = next((i for i in items_b if i["field"] == "pace"), None)
    cand_b_pending = next((i for i in items_b if i["field"] == "interests"), None)
    assert pace_b is not None and cand_b_pending is not None, (
        "B 应同时有 pace 与 interests 候选"
    )
    r_b_conf = client.post(
        f"{CANDIDATES_URL}/{pace_b['id']}", json={"action": "confirm"}
    )
    assert r_b_conf.status_code == 200, (
        f"B 确认候选期望 200，实际 {r_b_conf.status_code}: {r_b_conf.text[:200]}"
    )
    mem_b_id = r_b_conf.json()["memory"]["id"]

    b_mem_rows_before = _memory_rows(USER_B["id"])
    b_cand_rows_before = _candidate_rows(USER_B["id"])
    b_mem_list_before = client.get(MEMORIES_URL).json()["items"]
    b_cand_list_before = client.get(CANDIDATES_URL).json()["items"]
    assert len(b_mem_list_before) == 1 and len(b_cand_list_before) == 1

    # ── 切回 A：发起越权尝试 ──
    _login(USER_A)
    a_cand_before = _candidate_rows(USER_A["id"])
    a_mem_before = _memory_rows(USER_A["id"])

    # 1) A 用 B 的 session_id 提取 → 404「会话不存在」，不回显 B 的会话/画像
    r_cross_sess = client.post(CANDIDATES_URL, json={"session_id": s_b})
    assert r_cross_sess.status_code == 404, (
        f"越权会话期望 404，实际 {r_cross_sess.status_code}: {r_cross_sess.text[:200]}"
    )
    d_cross = _assert_detail_readable(r_cross_sess)
    assert d_cross == "会话不存在", f"越权会话 detail 应为「会话不存在」，实际 {d_cross!r}"
    assert "Traceback" not in r_cross_sess.text
    assert s_b not in r_cross_sess.text and "博物馆" not in r_cross_sess.text

    # 2) A 用 B 的 cid/mid 依次 confirm / reject / PUT / DELETE → 全 404 且 detail 完全一致
    r_c1 = client.post(
        f"{CANDIDATES_URL}/{cand_b_pending['id']}", json={"action": "confirm"}
    )
    r_c2 = client.post(
        f"{CANDIDATES_URL}/{cand_b_pending['id']}", json={"action": "reject"}
    )
    r_m1 = client.put(f"{MEMORIES_URL}/{mem_b_id}", json={"value": "松散"})
    r_m2 = client.delete(f"{MEMORIES_URL}/{mem_b_id}")
    for resp in (r_c1, r_c2, r_m1, r_m2):
        assert resp.status_code == 404, (
            f"越权操作期望 404，实际 {resp.status_code}: {resp.text[:200]}"
        )
        assert "Traceback" not in resp.text
    details = [_assert_detail_readable(r) for r in (r_c1, r_c2, r_m1, r_m2)]
    assert len(set(details)) == 1, (
        f"4 次越权 404 的 detail 必须完全一致（不可区分存在性）: {details!r}"
    )
    assert details[0] == "记录不存在", f"越权 404 detail 应为「记录不存在」，实际 {details[0]!r}"
    assert _candidate_rows(USER_A["id"]) == a_cand_before
    assert _memory_rows(USER_A["id"]) == a_mem_before
    assert _memory_rows(USER_B["id"]) == b_mem_rows_before
    assert _candidate_rows(USER_B["id"]) == b_cand_rows_before

    # 3) A 在合法请求 body/query 里伪造 user_id=B → 一律忽略
    r_forge_gen = client.post(
        CANDIDATES_URL, json={"session_id": s_a, "user_id": USER_B["id"]}
    )
    assert r_forge_gen.status_code == 200, (
        f"伪造 user_id 的自有会话提取仍应 200，实际 {r_forge_gen.status_code}"
    )
    forge_items = r_forge_gen.json()["items"]
    assert forge_items and all(i["session_id"] == s_a for i in forge_items), (
        "返回候选必须归属 A 的会话，忽略 body user_id"
    )

    g_mem_forge = client.get(MEMORIES_URL, params={"user_id": USER_B["id"]})
    assert g_mem_forge.status_code == 200
    mem_forge_items = g_mem_forge.json()["items"]
    assert mem_forge_items and all(
        m["source_session_id"] == s_a for m in mem_forge_items
    ), "query user_id 必须被忽略，只返回 A 的记忆"

    g_cand_forge = client.get(CANDIDATES_URL, params={"user_id": USER_B["id"]})
    assert g_cand_forge.status_code == 200
    cand_forge_items = g_cand_forge.json()["items"]
    assert cand_forge_items and all(
        c["session_id"] == s_a for c in cand_forge_items
    ), "query user_id 必须被忽略，只返回 A 的候选"

    r_forge_sess = client.post(
        CANDIDATES_URL, json={"session_id": s_b, "user_id": USER_B["id"]}
    )
    assert r_forge_sess.status_code == 404, (
        "body 伪造 user_id 不得越权访问 B 的会话"
    )
    assert _assert_detail_readable(r_forge_sess) == "会话不存在"

    r_forge_conf = client.post(
        f"{CANDIDATES_URL}/{cand_a_pending['id']}",
        json={"action": "confirm", "user_id": USER_B["id"]},
    )
    assert r_forge_conf.status_code == 200, (
        f"伪造 user_id 的 confirm 仍应 200，实际 {r_forge_conf.status_code}: "
        f"{r_forge_conf.text[:200]}"
    )
    forge_mem = r_forge_conf.json()["memory"]
    assert forge_mem["source_session_id"] == s_a, "确认后记忆必须归属 A 的会话"
    assert all(
        r["user_id"] == USER_A["id"] for r in _memory_rows(USER_A["id"])
    ), "伪造 user_id 不得把记忆写到 B 名下"

    r_forge_put = client.put(
        f"{MEMORIES_URL}/{mem_a_id}",
        json={"value": "适中", "user_id": USER_B["id"]},
    )
    assert r_forge_put.status_code == 200, (
        f"伪造 user_id 的 PUT 仍应 200，实际 {r_forge_put.status_code}: "
        f"{r_forge_put.text[:200]}"
    )
    assert r_forge_put.json()["memory"]["id"] == mem_a_id
    assert all(
        r["user_id"] == USER_A["id"] for r in _memory_rows(USER_A["id"])
    ), "伪造 user_id 不得改变记忆归属"

    # 4) B 重新登录态验证：列表与行数据完全未变
    _login(USER_B)
    gb_mem = client.get(MEMORIES_URL)
    assert gb_mem.status_code == 200
    assert gb_mem.json()["items"] == b_mem_list_before, "B 的记忆被越权请求改动"
    gb_cand = client.get(CANDIDATES_URL)
    assert gb_cand.status_code == 200
    assert gb_cand.json()["items"] == b_cand_list_before, "B 的候选被越权请求改动"
    assert _memory_rows(USER_B["id"]) == b_mem_rows_before
    assert _candidate_rows(USER_B["id"]) == b_cand_rows_before
    assert all(r["user_id"] == USER_B["id"] for r in _memory_rows(USER_B["id"]))
    _assert_no_repo_db()


@pytest.mark.parametrize("sensitive_text", _GUARD_SENSITIVE_SAMPLES)
def test_guard_sensitive_never_stored(client, sensitive_text):
    """敏感双闸：提取不生成候选；confirm / PUT 传敏感值全 400 零写库；正常兴趣不误伤。"""
    _login(USER_A)

    # ① 提取阶段：画像 interests 含敏感词 → 该字段不生成候选、响应不回显敏感值
    s_sens = "sess-guard-sens-extract"
    _save_conv(
        s_sens, USER_A["id"], {"pace": "松散", "interests": [sensitive_text]}
    )
    r_ext = client.post(CANDIDATES_URL, json={"session_id": s_sens})
    assert r_ext.status_code == 200, (
        f"提取候选期望 200，实际 {r_ext.status_code}: {r_ext.text[:200]}"
    )
    ext_items = r_ext.json()["items"]
    assert all(i["field"] != "interests" for i in ext_items), (
        f"敏感 interests 不得生成候选: {ext_items!r}"
    )
    assert all(i["field"] == "pace" for i in ext_items), (
        f"仅 pace 应生成候选: {ext_items!r}"
    )
    assert sensitive_text not in r_ext.text, "响应不得回显敏感值"

    # ② confirm / PUT 阶段：正常会话造候选与记忆
    s_norm = "sess-guard-sens-normal"
    _save_conv(
        s_norm, USER_A["id"], {"pace": "松散", "interests": ["古建筑"]}
    )
    r_gen = client.post(CANDIDATES_URL, json={"session_id": s_norm})
    assert r_gen.status_code == 200, (
        f"提取候选期望 200，实际 {r_gen.status_code}: {r_gen.text[:200]}"
    )
    items_n = r_gen.json()["items"]
    cand_int = next((i for i in items_n if i["field"] == "interests"), None)
    assert cand_int is not None, "正常 interests 应生成候选"

    # ②a confirm 显式传敏感 value → 400 零写库
    mem_before = _memory_rows()
    cand_before = _candidate_rows()
    r_sens_conf = client.post(
        f"{CANDIDATES_URL}/{cand_int['id']}",
        json={"action": "confirm", "value": [sensitive_text]},
    )
    assert r_sens_conf.status_code == 400, (
        f"敏感 confirm 期望 400，实际 {r_sens_conf.status_code}: {r_sens_conf.text[:200]}"
    )
    _assert_detail_readable(r_sens_conf)
    assert sensitive_text not in r_sens_conf.text
    assert _memory_rows() == mem_before, "敏感 confirm 不得写记忆表"
    assert _candidate_rows() == cand_before, "敏感 confirm 不得改候选状态"

    # ②b 正常兴趣经 confirm 可正常写入 200（不误伤）
    r_norm = client.post(
        f"{CANDIDATES_URL}/{cand_int['id']}",
        json={"action": "confirm", "value": list(_GUARD_NORMAL_INTERESTS)},
    )
    assert r_norm.status_code == 200, (
        f"正常兴趣 confirm 期望 200，实际 {r_norm.status_code}: {r_norm.text[:200]}"
    )
    mem_int = r_norm.json()["memory"]
    assert mem_int["field"] == "interests"
    assert mem_int["value"] == _GUARD_NORMAL_INTERESTS

    # ②c PUT 传敏感 value → 400 零写库
    mem_before_put = _memory_rows()
    r_sens_put = client.put(
        f"{MEMORIES_URL}/{mem_int['id']}", json={"value": [sensitive_text]}
    )
    assert r_sens_put.status_code == 400, (
        f"敏感 PUT 期望 400，实际 {r_sens_put.status_code}: {r_sens_put.text[:200]}"
    )
    _assert_detail_readable(r_sens_put)
    assert sensitive_text not in r_sens_put.text
    assert _memory_rows() == mem_before_put, "敏感 PUT 不得写记忆表"

    # ②d 已 accepted 候选再 confirm 传敏感 value → 400 零写库
    r_sens_reconf = client.post(
        f"{CANDIDATES_URL}/{cand_int['id']}",
        json={"action": "confirm", "value": [sensitive_text]},
    )
    assert r_sens_reconf.status_code == 400, (
        f"敏感二次 confirm 期望 400，实际 {r_sens_reconf.status_code}: "
        f"{r_sens_reconf.text[:200]}"
    )
    assert _memory_rows() == mem_before_put

    # ③ 库中记忆/候选的 value 与 evidence 不含任何敏感词
    _guard_assert_no_sensitive_in_db()

    # 正常兴趣仍在库
    stored = [m for m in _memory_rows(USER_A["id"]) if m["field"] == "interests"]
    assert len(stored) == 1
    for word in _GUARD_NORMAL_INTERESTS:
        assert word in stored[0]["value"], f"正常兴趣「{word}」应保留在库中"
    _assert_no_repo_db()


def test_guard_no_events_log_profile_pollution(client, caplog):
    """一轮完整流程后：events/画像/证据表/反馈表零污染，日志不含记忆值与证据原文。"""
    _login(USER_A)
    s1 = "sess-guard-priv"
    marker_message = (
        "我出门喜欢慢一点节奏松散，原话证据独特标记QWEASDZXC1234567890"
    )
    _save_conv(
        s1,
        USER_A["id"],
        {"pace": "松散", "interests": ["古建筑"]},
        messages=[{"role": "user", "content": marker_message}],
    )

    events_before = _guard_count("events")
    sessions_before = _guard_sessions_snapshot()
    evid_before = _guard_count("evidence_records")
    fb_before = _guard_count("source_feedback")
    assert any(sid == s1 for sid, _ in sessions_before), "预置会话应落库"

    evidence_lens = []
    evidence_texts = set()

    with caplog.at_level(logging.DEBUG):
        # 1) 提取候选
        r_gen = client.post(CANDIDATES_URL, json={"session_id": s1})
        assert r_gen.status_code == 200, (
            f"提取候选期望 200，实际 {r_gen.status_code}: {r_gen.text[:200]}"
        )
        items = r_gen.json()["items"]
        assert items, "应生成候选"
        for item in items:
            assert len(item["evidence"]) <= 60, (
                f"候选 evidence 超长: {len(item['evidence'])}"
            )
            evidence_lens.append(len(item["evidence"]))
            if item["evidence"]:
                evidence_texts.add(item["evidence"])
        cand_pace = next((i for i in items if i["field"] == "pace"), None)
        cand_int = next((i for i in items if i["field"] == "interests"), None)
        assert cand_pace is not None and cand_int is not None
        assert _GUARD_EVIDENCE_MARKER in cand_pace["evidence"], (
            "证据片段应含独特原话标记，日志断言才有意义"
        )

        # 2) confirm pace（记忆值 "松散"）
        r_conf_pace = client.post(
            f"{CANDIDATES_URL}/{cand_pace['id']}", json={"action": "confirm"}
        )
        assert r_conf_pace.status_code == 200, (
            f"confirm pace 期望 200，实际 {r_conf_pace.status_code}: "
            f"{r_conf_pace.text[:200]}"
        )
        mem_pace = r_conf_pace.json()["memory"]
        assert mem_pace["field"] == "pace" and mem_pace["value"] == "松散"
        assert len(mem_pace["evidence"]) <= 60
        evidence_lens.append(len(mem_pace["evidence"]))

        # 3) confirm interests
        r_conf_int = client.post(
            f"{CANDIDATES_URL}/{cand_int['id']}", json={"action": "confirm"}
        )
        assert r_conf_int.status_code == 200, (
            f"confirm interests 期望 200，实际 {r_conf_int.status_code}: "
            f"{r_conf_int.text[:200]}"
        )
        mem_int = r_conf_int.json()["memory"]
        assert mem_int["field"] == "interests" and mem_int["value"] == ["古建筑"]
        assert len(mem_int["evidence"]) <= 60
        evidence_lens.append(len(mem_int["evidence"]))

        # 4) PUT 编辑为独特标记值
        r_put = client.put(
            f"{MEMORIES_URL}/{mem_int['id']}",
            json={"value": [_GUARD_EDIT_MARKER]},
        )
        assert r_put.status_code == 200, (
            f"PUT 编辑期望 200，实际 {r_put.status_code}: {r_put.text[:200]}"
        )
        mem_put = r_put.json()["memory"]
        assert mem_put["value"] == [_GUARD_EDIT_MARKER]
        assert len(mem_put["evidence"]) <= 60
        evidence_lens.append(len(mem_put["evidence"]))

        # 5) DELETE 单条（pace）
        r_del = client.delete(f"{MEMORIES_URL}/{mem_pace['id']}")
        assert r_del.status_code == 200, (
            f"DELETE 单条期望 200，实际 {r_del.status_code}: {r_del.text[:200]}"
        )
        assert r_del.json() == {"ok": True, "deleted": 1}

        # 6) 删除单条后同字段候选已同步清理；补回 pace 候选再确认（重建记忆）
        r_stale = client.post(
            f"{CANDIDATES_URL}/{cand_pace['id']}", json={"action": "confirm"}
        )
        assert r_stale.status_code == 404, "删除记忆后同字段候选应已清理"
        assert all(r["field"] != "pace" for r in _candidate_rows(USER_A["id"]))
        pace_cid = _guard_insert_candidate(USER_A["id"], s1, "pace", '"松散"')
        r_reconf = client.post(
            f"{CANDIDATES_URL}/{pace_cid}", json={"action": "confirm"}
        )
        assert r_reconf.status_code == 200, (
            f"再确认期望 200，实际 {r_reconf.status_code}: {r_reconf.text[:200]}"
        )
        mem_pace2 = r_reconf.json()["memory"]
        assert mem_pace2["field"] == "pace" and mem_pace2["value"] == "松散"
        assert len(mem_pace2["evidence"]) <= 60
        evidence_lens.append(len(mem_pace2["evidence"]))

        # 7) DELETE /api/memories 清空（同时清理本人全部候选）
        r_clear = client.delete(MEMORIES_URL)
        assert r_clear.status_code == 200, (
            f"清空期望 200，实际 {r_clear.status_code}: {r_clear.text[:200]}"
        )
        clear_body = r_clear.json()
        assert set(clear_body.keys()) == {"ok", "cleared"}
        assert clear_body["ok"] is True and clear_body["cleared"] == 2
        assert _memory_rows(USER_A["id"]) == []
        assert _candidate_rows(USER_A["id"]) == []

    # ── 零污染断言 ──
    assert all(n <= 60 for n in evidence_lens)
    assert _guard_count("events") == events_before, "记忆操作不得写 events 表"
    assert _guard_sessions_snapshot() == sessions_before, (
        "sessions 的 (id, profile) 快照必须逐字节不变"
    )
    assert _guard_count("evidence_records") == evid_before, (
        "记忆操作不得触碰 evidence_records"
    )
    assert _guard_count("source_feedback") == fb_before, (
        "记忆操作不得触碰 source_feedback"
    )
    assert _GUARD_EDIT_MARKER not in caplog.text, "日志不得打印记忆值原文"
    assert _GUARD_EVIDENCE_MARKER not in caplog.text, "日志不得打印 evidence 原文"
    assert marker_message not in caplog.text, "日志不得打印用户原话原文"
    for ev in evidence_texts:
        assert ev not in caplog.text, "日志不得打印 evidence 原文片段"

    # ── 来源追溯 + 来源会话删除后的降级行为 ──
    int_cid = _guard_insert_candidate(
        USER_A["id"], s1, "interests", '["古建筑"]'
    )
    r_after = client.post(
        f"{CANDIDATES_URL}/{int_cid}", json={"action": "confirm"}
    )
    assert r_after.status_code == 200, (
        f"清空后再次确认期望 200，实际 {r_after.status_code}: {r_after.text[:200]}"
    )
    g_mem = client.get(MEMORIES_URL)
    assert g_mem.status_code == 200
    mem_items = g_mem.json()["items"]
    assert mem_items, "应至少有一条记忆用于来源追溯断言"
    for m in mem_items:
        assert "source_session_id" in m
        assert m["source_session_id"] == s1
        assert len(m["evidence"]) <= 60

    # 从临时库删掉来源会话行 → GET /api/memories 仍 200（降级不报错），source_session_id 保留
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id=?", (s1,))
    g_after_del = client.get(MEMORIES_URL)
    assert g_after_del.status_code == 200, (
        f"删除来源会话后 GET 期望 200，实际 {g_after_del.status_code}: "
        f"{g_after_del.text[:200]}"
    )
    after_items = g_after_del.json()["items"]
    assert [m["id"] for m in after_items] == [m["id"] for m in mem_items]
    assert all(m["source_session_id"] == s1 for m in after_items)
    assert all(len(m["evidence"]) <= 60 for m in after_items)
    _assert_no_repo_db()
