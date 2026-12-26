#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""010 T010：US2 长期记忆管理（编辑/删除/清空）测试先行（`tests/test_memory_manage.py`）。

约定（对齐 Dispatch P09、data-model §2.2/§5/§6、contracts K3/K4）：
- 顶层只通过 `_svc()` 延迟导入 `app.services.long_term_memory`；US2 三函数
  （`update_memory`/`delete_memory`/`clear_memories`）一律在测试函数体内访问，
  当前未实现 → 服务测试以 AttributeError 失败，`--collect-only` 0 error。
- HTTP 测试走 `TestClient(app)` + `app.dependency_overrides[deps.current_user_optional]`，
  fixture teardown 统一清理 override；US2 路由未实现时因 404/405（或断言不符）失败，
  保证当前运行 `passed == 0`。
- 前置数据：往 `tmp_db` 临时库存 2 个会话（`save_session`），经 US1
  `refresh_candidates` + `act_on_candidate(..., "confirm")` 确认生成 ≥3 条真实记忆。
- 严禁调用指向真实路径的 `init_db()`；全程断言真实 `data/wtt.db`（含 `-wal`/`-shm`）
  不存在；零网络 / 零 LLM / 不读 `.env` / 不做任何 git 写操作。
"""
import importlib
import json
from datetime import datetime, timedelta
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

T0 = datetime(2026, 12, 26, 15, 0, 0)

USER_A = {"id": "uA", "email": "a@example.com", "nickname": "A"}
USER_B = {"id": "uB", "email": "b@example.com", "nickname": "B"}


# ---------------------------------------------------------------------------
# 公共辅助（延迟导入 / 临时库 SQL / 前置记忆生成）
# ---------------------------------------------------------------------------


def _svc():
    """延迟导入服务模块；未实现的 US2 属性在测试函数体内访问以触发 AttributeError。"""
    return importlib.import_module("app.services.long_term_memory")


def _mem_router():
    try:
        return importlib.import_module("app.routers.memories")
    except Exception:
        return None


def _reset_memory_limiter():
    """容错调用 reset_memory_limiter，并兜底同步阈值。"""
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


def _login(user):
    app.dependency_overrides[deps.current_user_optional] = lambda: dict(user)


def _logout():
    app.dependency_overrides.pop(deps.current_user_optional, None)


def _assert_no_repo_db():
    for suffix in ("", "-wal", "-shm"):
        assert not Path("data/wtt.db" + suffix).exists(), (
            f"不允许出现真实 data/wtt.db{suffix}"
        )


def _memory_rows(user_id=None):
    with db.connect() as conn:
        if user_id is None:
            rows = conn.execute("SELECT * FROM long_term_memories").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM long_term_memories WHERE user_id=? ORDER BY field",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def _candidate_rows(user_id=None, field=None, status=None):
    """直查临时库候选表全部状态；表不存在返回 []。"""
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
    with db.connect() as conn:
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
        except Exception as exc:
            if "no such table" in str(exc).lower():
                return []
            raise
    return [dict(r) for r in rows]


def _row_count_by_id(memory_id):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM long_term_memories WHERE id=?", (memory_id,)
        ).fetchone()
    return int(row[0])


def _save_conv(session_id, user_id, profile, content):
    conv = Conversation(
        session_id=session_id,
        profile=dict(profile),
        messages=[{"role": "user", "content": content}],
        turn=2,
        ready=False,
        created_at=T0.replace(hour=14).isoformat(timespec="seconds"),
    )
    save_session(conv, user_id=user_id)
    return conv


def _make_memories(m, user_id="uA", now=T0):
    """在 tmp_db 为 user_id 造 2 个会话并经 US1 确认生成 ≥3 条真实记忆。"""
    uid = user_id
    s1 = f"sess-{uid}-1"
    s2 = f"sess-{uid}-2"
    _save_conv(
        s1,
        uid,
        {"pace": "松散", "interests": ["古建筑"], "avoid": ["爬山"]},
        "我喜欢松散的节奏，爱看古建筑，平时避免爬山，慢慢逛最舒服",
    )
    _save_conv(
        s2,
        uid,
        {"pace": "松散", "companions": "朋友"},
        "想和朋友一起出去玩，节奏松散一点",
    )
    user = {"id": uid, "email": f"{uid}@example.com", "nickname": uid}
    for sid in (s1, s2):
        cands = m.refresh_candidates(user, sid, now=now)
        for cand in cands:
            m.act_on_candidate(uid, cand["id"], "confirm", now=now)
    mems = m.list_memories(uid)
    assert isinstance(mems, list) and len(mems) >= 3, (
        f"前置应至少确认生成 3 条记忆，实际 {len(mems)}"
    )
    return mems


def _pick(mems, field):
    found = next((x for x in mems if x["field"] == field), None)
    assert found is not None, f"前置缺少字段 {field} 的记忆"
    return found


def _valid_value_for(field):
    if field == "pace":
        return "紧凑"
    if field == "companions":
        return "独自"
    if field == "interests":
        return ["美食", "博物馆"]
    return ["人多"]


def _get_items(client):
    resp = client.get(MEMORIES_URL)
    assert resp.status_code == 200, f"GET /api/memories 期望 200，实际 {resp.status_code}"
    body = resp.json()
    assert set(body.keys()) == LIST_BODY_KEYS
    assert body["ok"] is True
    return body["items"]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _memory_clean_state(tmp_db, monkeypatch):
    """绑定临时库、限流阈值归 60 并重置；teardown 清理 override 并核验无真实库。"""
    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 60, raising=False)
    _reset_memory_limiter()
    _assert_no_repo_db()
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
# 一、test_svc_* 服务级（US2 三函数）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field,new_value",
    [
        pytest.param("interests", ["美食", "博物馆"], id="list_interests"),
        pytest.param("pace", "紧凑", id="scalar_pace"),
    ],
)
def test_svc_update_keeps_source_and_created(tmp_db, field, new_value):
    m = _svc()
    mems = _make_memories(m, "uA", now=T0)
    before = _pick(mems, field)
    t_edit = T0 + timedelta(seconds=3600)

    updated = m.update_memory("uA", before["id"], new_value, now=t_edit)

    assert isinstance(updated, dict) and set(updated.keys()) == MEMORY_KEYS
    assert updated["id"] == before["id"]
    assert updated["field"] == field
    assert updated["value"] == new_value
    assert updated["value_text"] == m.format_value_text(field, new_value)
    assert updated["updated_at"] == t_edit.isoformat(timespec="seconds")
    assert updated["updated_at"] != before["updated_at"]
    # 追溯字段与 created_at 完全不变
    assert updated["source_session_id"] == before["source_session_id"]
    assert updated["evidence"] == before["evidence"]
    assert updated["created_at"] == before["created_at"]

    # 直接查表：行内已是新值 JSON，旧值 JSON 在表中不存在
    with db.connect() as conn:
        row = conn.execute(
            "SELECT value FROM long_term_memories WHERE id=? AND user_id=?",
            (before["id"], "uA"),
        ).fetchone()
        assert row is not None
        assert json.loads(row["value"]) == new_value
        old_json = json.dumps(before["value"], ensure_ascii=False)
        assert old_json not in row["value"]
        stale_cnt = conn.execute(
            "SELECT COUNT(*) FROM long_term_memories WHERE user_id=? AND value=?",
            ("uA", old_json),
        ).fetchone()[0]
        assert stale_cnt == 0, "编辑后 long_term_memories 不得残留旧值 JSON"


def test_svc_update_same_value_idempotent(tmp_db):
    m = _svc()
    mems = _make_memories(m, "uA", now=T0)
    before = _pick(mems, "interests")
    t_later = T0 + timedelta(hours=3)

    out = m.update_memory("uA", before["id"], list(before["value"]), now=t_later)

    assert out["value"] == before["value"]
    assert out["updated_at"] == before["updated_at"], "同值幂等编辑不得改 updated_at"
    assert out["created_at"] == before["created_at"]
    listed = next(x for x in m.list_memories("uA") if x["id"] == before["id"])
    assert listed["updated_at"] == before["updated_at"]
    db_row = next(r for r in _memory_rows("uA") if r["id"] == before["id"])
    assert db_row["updated_at"] == before["updated_at"]


@pytest.mark.parametrize(
    "field,bad_value",
    [
        pytest.param("pace", "飞快", id="invalid_pace_enum"),
        pytest.param(
            "interests", ["古建筑", "我的身份证"], id="sensitive_id_card_in_list"
        ),
        pytest.param("pace", "手机号13800138000", id="sensitive_phone_scalar"),
        pytest.param("interests", None, id="null_value_list_field"),
        pytest.param("pace", None, id="null_value_scalar_field"),
        pytest.param("interests", ["古" * 61], id="item_61_chars"),
    ],
)
def test_svc_update_invalid_and_sensitive(tmp_db, field, bad_value):
    m = _svc()
    mems = _make_memories(m, "uA", now=T0)
    target = _pick(mems, field)
    rows_a_before = _memory_rows("uA")

    with pytest.raises(ValueError):
        m.update_memory("uA", target["id"], bad_value, now=T0 + timedelta(hours=1))

    assert _memory_rows("uA") == rows_a_before, (
        f"非法/敏感编辑 {bad_value!r} 不得改变库中原值或 updated_at"
    )
    unchanged = next(x for x in m.list_memories("uA") if x["id"] == target["id"])
    assert unchanged["value"] == target["value"]
    assert unchanged["updated_at"] == target["updated_at"]


def test_svc_update_not_found_or_other_user(tmp_db):
    m = _svc()
    mems_a = _make_memories(m, "uA", now=T0)
    mems_b = _make_memories(m, "uB", now=T0)
    b_pace = _pick(mems_b, "pace")
    _pick(mems_a, "interests")
    before_a = _memory_rows("uA")
    before_b = _memory_rows("uB")

    # 编辑他人 memory_id → NotFoundError
    with pytest.raises(m.NotFoundError):
        m.update_memory("uA", b_pace["id"], "适中", now=T0 + timedelta(hours=1))
    # 编辑不存在 memory_id → NotFoundError
    with pytest.raises(m.NotFoundError):
        m.update_memory(
            "uA", "m_nonexistent_us2_404", "紧凑", now=T0 + timedelta(hours=1)
        )

    assert _memory_rows("uA") == before_a
    assert _memory_rows("uB") == before_b


def test_svc_delete_hard_and_isolation(tmp_db):
    m = _svc()
    mems_a = _make_memories(m, "uA", now=T0)
    mems_b = _make_memories(m, "uB", now=T0)
    target_a = _pick(mems_a, "interests")
    target_b = _pick(mems_b, "interests")
    old_json = json.dumps(target_a["value"], ensure_ascii=False)
    b_mem_before = m.list_memories("uB")

    # 删除本人 → True，物理行消失（硬删不留原文）
    assert m.delete_memory("uA", target_a["id"]) is True
    assert _row_count_by_id(target_a["id"]) == 0
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT value FROM long_term_memories WHERE user_id=?", ("uA",)
        ).fetchall()
    assert all(old_json not in r["value"] for r in rows), "硬删后表中不得残留原文"
    assert all(x["id"] != target_a["id"] for x in m.list_memories("uA"))

    # 再删一次 → False
    assert m.delete_memory("uA", target_a["id"]) is False

    # 用 A 的 uid 删 B 的 mid → False 且 B 的行仍在
    assert m.delete_memory("uA", target_b["id"]) is False
    assert _row_count_by_id(target_b["id"]) == 1
    assert m.list_memories("uB") == b_mem_before
    assert m.delete_memory("uA", "m_nonexistent_us2_del") is False


def test_svc_clear_all(tmp_db):
    m = _svc()
    mems_a = _make_memories(m, "uA", now=T0)
    _make_memories(m, "uB", now=T0)
    b_rows_before = _memory_rows("uB")
    b_list_before = m.list_memories("uB")
    n_expected = len(mems_a)
    assert n_expected > 0

    cleared = m.clear_memories("uA")
    assert isinstance(cleared, int) and not isinstance(cleared, bool)
    assert cleared == n_expected and cleared > 0
    assert m.list_memories("uA") == []
    assert _memory_rows("uA") == []

    # 幂等：再调返回 0
    assert m.clear_memories("uA") == 0

    # 另一个用户 B 不受影响
    assert m.list_memories("uB") == b_list_before
    assert _memory_rows("uB") == b_rows_before


# ---------------------------------------------------------------------------
# 二、test_api_* HTTP 级（PUT / DELETE /api/memories）
# ---------------------------------------------------------------------------


def test_api_manage_success_shapes_and_list(client):
    m = _svc()
    _login(USER_A)
    mems = _make_memories(m, USER_A["id"], now=T0)
    _make_memories(m, USER_B["id"], now=T0)
    target = _pick(mems, "interests")
    mid = target["id"]
    new_value = ["美食", "博物馆"]
    url = f"{MEMORIES_URL}/{mid}"

    # 1) PUT 编辑列表字段 → 200 恰 {ok, memory}，memory 恰 9 键
    r_put = client.put(url, json={"value": new_value})
    assert r_put.status_code == 200, (
        f"PUT 期望 200，实际 {r_put.status_code}: {r_put.text[:200]}"
    )
    b_put = r_put.json()
    assert set(b_put.keys()) == {"ok", "memory"}
    assert b_put["ok"] is True
    mem = b_put["memory"]
    assert isinstance(mem, dict) and set(mem.keys()) == MEMORY_KEYS
    assert mem["id"] == mid and mem["field"] == "interests"
    assert mem["value"] == new_value
    assert mem["value_text"] == "美食、博物馆"
    assert mem["source_session_id"] == target["source_session_id"]
    assert mem["created_at"] == target["created_at"]

    items_after_put = _get_items(client)
    by_id = {x["id"]: x for x in items_after_put}
    assert by_id[mid]["value"] == new_value

    # 2) DELETE /{mid} → 200 恰 {ok, deleted}，deleted==1
    r_del = client.delete(url)
    assert r_del.status_code == 200, (
        f"DELETE 单条期望 200，实际 {r_del.status_code}: {r_del.text[:200]}"
    )
    b_del = r_del.json()
    assert set(b_del.keys()) == {"ok", "deleted"}
    assert b_del["ok"] is True and b_del["deleted"] == 1

    items_after_del = _get_items(client)
    assert mid not in [x["id"] for x in items_after_del]
    assert len(items_after_del) == len(mems) - 1

    # 3) DELETE /api/memories（不带 body）→ 200 恰 {ok, cleared}，整数 ≥0，再调为 0
    remain = len(items_after_del)
    r_clear = client.delete(MEMORIES_URL)
    assert r_clear.status_code == 200, (
        f"DELETE 清空期望 200，实际 {r_clear.status_code}: {r_clear.text[:200]}"
    )
    b_clear = r_clear.json()
    assert set(b_clear.keys()) == {"ok", "cleared"}
    assert b_clear["ok"] is True
    assert isinstance(b_clear["cleared"], int) and not isinstance(
        b_clear["cleared"], bool
    )
    assert b_clear["cleared"] == remain >= 0

    assert _get_items(client) == []

    r_clear2 = client.delete(MEMORIES_URL)
    assert r_clear2.status_code == 200
    b_clear2 = r_clear2.json()
    assert set(b_clear2.keys()) == {"ok", "cleared"}
    assert b_clear2["cleared"] == 0

    # B 的记忆未被 A 的清空影响
    _login(USER_B)
    assert len(_get_items(client)) >= 3


def _put_400_cases():
    return [
        pytest.param(
            "interests",
            {
                "content": "this-is-not-json{",
                "headers": {"Content-Type": "application/json"},
            },
            id="non_json_body",
        ),
        pytest.param("interests", {"json": ["美食"]}, id="json_array_body"),
        pytest.param("interests", {"json": {}}, id="missing_value_key"),
        pytest.param("interests", {"json": {"value": None}}, id="value_null"),
        pytest.param("pace", {"json": {"value": "飞快"}}, id="bad_pace_enum"),
        pytest.param(
            "interests",
            {"json": {"value": ["古建筑", "我的身份证"]}},
            id="sensitive_value",
        ),
        pytest.param(
            "interests",
            {"json": {"value": ["古" * 61]}},
            id="item_61_chars",
        ),
    ]


@pytest.mark.parametrize("field,req_kwargs", _put_400_cases())
def test_api_update_400_matrix(client, field, req_kwargs):
    m = _svc()
    _login(USER_A)
    mems = _make_memories(m, USER_A["id"], now=T0)
    target = _pick(mems, field)
    url = f"{MEMORIES_URL}/{target['id']}"
    rows_before = _memory_rows("uA")

    resp = client.put(url, **req_kwargs)
    assert resp.status_code == 400, (
        f"PUT 非法请求期望 400，实际 {resp.status_code}: {resp.text[:200]}"
    )
    detail = resp.json().get("detail")
    assert isinstance(detail, str) and detail.strip(), "400 detail 必须为非空字符串"

    # 零写库：整表行/字段（含 value 与 updated_at）不变，GET 原记忆值不变
    assert _memory_rows("uA") == rows_before, "400 请求不得写库"
    items = _get_items(client)
    cur = next(x for x in items if x["id"] == target["id"])
    assert cur["value"] == target["value"]
    assert cur["updated_at"] == target["updated_at"]


def test_api_404_anti_probe_and_isolation(client):
    m = _svc()
    _login(USER_B)
    mems_b = _make_memories(m, USER_B["id"], now=T0)
    b_target = _pick(mems_b, "interests")
    b_rows_before = _memory_rows("uB")

    _login(USER_A)
    mems_a = _make_memories(m, USER_A["id"], now=T0)
    a_rows_before = _memory_rows("uA")
    missing_id = "m_us2_not_exist_000"
    missing_url = f"{MEMORIES_URL}/{missing_id}"
    other_url = f"{MEMORIES_URL}/{b_target['id']}"

    # PUT：不存在的 mid 与 B 的 mid（A 身份）→ 404 且 detail 相同、含「记录不存在」
    r_put_missing = client.put(missing_url, json={"value": ["美食"]})
    r_put_other = client.put(other_url, json={"value": ["美食"]})
    assert r_put_missing.status_code == 404
    assert r_put_other.status_code == 404
    d_put_missing = r_put_missing.json().get("detail")
    d_put_other = r_put_other.json().get("detail")
    assert isinstance(d_put_missing, str) and d_put_missing == d_put_other
    assert "记录不存在" in d_put_missing

    # DELETE：不存在的 mid 与 B 的 mid → 同样 404 同 detail
    r_del_missing = client.delete(missing_url)
    r_del_other = client.delete(other_url)
    assert r_del_missing.status_code == 404
    assert r_del_other.status_code == 404
    d_del_missing = r_del_missing.json().get("detail")
    d_del_other = r_del_other.json().get("detail")
    assert d_del_missing == d_del_other
    assert "记录不存在" in d_del_missing
    assert len({d_put_missing, d_del_missing}) == 1, (
        "越权/不存在的 PUT 与 DELETE 应统一同一 404 detail"
    )
    assert "Traceback" not in r_put_missing.text
    assert "Traceback" not in r_del_other.text

    # B 的数据完好，A 的也未受影响
    assert _memory_rows("uB") == b_rows_before
    assert _memory_rows("uA") == a_rows_before
    assert m.list_memories("uB") == mems_b


def test_api_unauth_401_zero_write(client):
    m = _svc()
    mems = _make_memories(m, USER_A["id"], now=T0)
    mid = _pick(mems, "interests")["id"]
    rows_before = _memory_rows()
    assert rows_before

    # override 返回 None → require_user 判 401
    app.dependency_overrides[deps.current_user_optional] = lambda: None
    responses = [
        client.put(f"{MEMORIES_URL}/{mid}", json={"value": ["美食", "博物馆"]}),
        client.delete(f"{MEMORIES_URL}/{mid}"),
        client.delete(MEMORIES_URL),
    ]
    for resp in responses:
        assert resp.status_code == 401, (
            f"未登录访问期望 401，实际 {resp.status_code}: {resp.text[:200]}"
        )
        detail = resp.json().get("detail")
        assert isinstance(detail, str) and detail.strip()

    assert _memory_rows() == rows_before, "401 请求不得产生任何写库"


def test_api_write_rate_limit_429_no_write(client, monkeypatch):
    m = _svc()
    _login(USER_A)
    mems = _make_memories(m, USER_A["id"], now=T0)
    target = _pick(mems, "interests")
    mid = target["id"]
    url = f"{MEMORIES_URL}/{mid}"
    new_value = ["美食", "博物馆"]
    assert new_value != target["value"]

    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 1, raising=False)
    _reset_memory_limiter()
    mem_router = _mem_router()
    lim = getattr(mem_router, "_memory_limiter", None) if mem_router else None
    if lim is not None:
        try:
            lim.max_events = 1
        except Exception:
            pass

    # 第 1 次写：PUT 改成不同合法值 → 200
    r1 = client.put(url, json={"value": new_value})
    assert r1.status_code == 200, (
        f"限流阈值 1 下第 1 次 PUT 期望 200，实际 {r1.status_code}: {r1.text[:200]}"
    )
    assert r1.json()["memory"]["value"] == new_value

    # 第 2 次写：DELETE 该条 → 429，该条未被删
    r2 = client.delete(url)
    assert r2.status_code == 429, (
        f"限流阈值 1 下第 2 次写期望 429，实际 {r2.status_code}: {r2.text[:200]}"
    )
    assert isinstance(r2.json().get("detail"), str)

    # 第 3 次写（清空）同样 429，且 GET 不受限流影响
    r3 = client.delete(MEMORIES_URL)
    assert r3.status_code == 429

    items = _get_items(client)
    by_id = {x["id"]: x for x in items}
    assert mid in by_id, "429 的 DELETE 不得删除该条记忆"
    assert by_id[mid]["value"] == new_value, "GET 应仍为第 1 次改后的值"
    assert len(items) == len(mems)
    assert _row_count_by_id(mid) == 1


def test_api_provenance_and_source_session_deleted(client):
    m = _svc()
    _login(USER_A)
    mems = _make_memories(m, USER_A["id"], now=T0)
    source_sids = {x["source_session_id"] for x in mems}
    assert source_sids == {"sess-uA-1", "sess-uA-2"}

    items0 = _get_items(client)
    assert len(items0) == len(mems)
    for item in items0:
        assert set(item.keys()) == MEMORY_KEYS
        assert item["source_session_id"] in source_sids
        ev = item["evidence"]
        assert isinstance(ev, str) and 0 < len(ev) <= 60, (
            f"有原话会话时 evidence 应非空且 ≤60 字，实际 {ev!r}"
        )
        datetime.fromisoformat(item["created_at"])
        datetime.fromisoformat(item["updated_at"])

    # 先经 PUT 编辑一条，确认编辑后来源字段仍保留
    target = _pick(mems, "interests")
    r_put = client.put(
        f"{MEMORIES_URL}/{target['id']}", json={"value": ["美食", "博物馆"]}
    )
    assert r_put.status_code == 200
    edited = r_put.json()["memory"]
    assert edited["source_session_id"] == target["source_session_id"]
    assert edited["evidence"] == target["evidence"]

    # 直接 SQL 删除临时库 sessions 行（模拟来源会话已删除）
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id=?", (USER_A["id"],))
        remain_sessions = conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE user_id=?", (USER_A["id"],)
        ).fetchone()[0]
    assert remain_sessions == 0

    # 来源会话删除后 GET /api/memories 仍 200 返回全部记忆，服务 list_memories 也不报错
    items_after = _get_items(client)
    assert len(items_after) == len(mems)
    assert {x["id"] for x in items_after} == {x["id"] for x in mems}
    for item in items_after:
        assert item["source_session_id"] in source_sids
        assert isinstance(item["evidence"], str) and len(item["evidence"]) <= 60
    assert len(m.list_memories(USER_A["id"])) == len(mems)


def test_api_delete_and_clear_sync_candidates(client):
    """DELETE /{mid} 与 DELETE /api/memories 同步清理本人候选，响应形状与幂等不变。"""
    m = _svc()
    _login(USER_A)
    mems_a = _make_memories(m, USER_A["id"], now=T0)
    pace_mem = _pick(mems_a, "pace")

    # 追加同会话的 pending 与 rejected 候选，覆盖全部状态
    s3 = "sess-uA-3"
    _save_conv(
        s3,
        USER_A["id"],
        {"pace": "紧凑", "interests": ["博物馆"]},
        "想试试紧凑节奏，顺便逛博物馆",
    )
    cands_s3 = m.refresh_candidates({"id": USER_A["id"]}, s3, now=T0)
    int_pending = next(c for c in cands_s3 if c["field"] == "interests")
    m.act_on_candidate(USER_A["id"], int_pending["id"], "reject", now=T0)

    _login(USER_B)
    mems_b = _make_memories(m, USER_B["id"], now=T0)
    b_cands_before = _candidate_rows(USER_B["id"])
    b_mems_before = _memory_rows(USER_B["id"])

    _login(USER_A)
    a_cands_before = _candidate_rows(USER_A["id"])
    assert {r["status"] for r in a_cands_before} == {"pending", "accepted", "rejected"}

    # 1) DELETE /{mid}：响应形状不变；同字段全部状态候选清零，其他字段保留
    r_del = client.delete(f"{MEMORIES_URL}/{pace_mem['id']}")
    assert r_del.status_code == 200
    assert r_del.json() == {"ok": True, "deleted": 1}
    assert _candidate_rows(USER_A["id"], field="pace") == []
    assert _candidate_rows(USER_A["id"], field="companions")
    assert _candidate_rows(USER_A["id"], field="interests")
    assert _candidate_rows(USER_A["id"], field="avoid")
    assert "pace" not in [i["field"] for i in _get_items(client)]
    assert _candidate_rows(USER_B["id"]) == b_cands_before
    assert _memory_rows(USER_B["id"]) == b_mems_before

    # 重复 DELETE /{mid} → 404 且候选不变
    a_cands_after_del = _candidate_rows(USER_A["id"])
    r_del2 = client.delete(f"{MEMORIES_URL}/{pace_mem['id']}")
    assert r_del2.status_code == 404
    assert _candidate_rows(USER_A["id"]) == a_cands_after_del

    # 2) DELETE /api/memories：响应形状不变，返回记忆条数，本人候选全清，幂等
    remain = len(_get_items(client))
    assert remain > 0
    r_clear = client.delete(MEMORIES_URL)
    assert r_clear.status_code == 200
    assert r_clear.json() == {"ok": True, "cleared": remain}
    assert _get_items(client) == []
    assert _candidate_rows(USER_A["id"]) == []
    assert _candidate_rows(USER_B["id"]) == b_cands_before
    assert _memory_rows(USER_B["id"]) == b_mems_before

    r_clear2 = client.delete(MEMORIES_URL)
    assert r_clear2.status_code == 200
    assert r_clear2.json() == {"ok": True, "cleared": 0}
    assert _candidate_rows(USER_B["id"]) == b_cands_before

    _login(USER_B)
    assert len(_get_items(client)) == len(mems_b)


def test_api_real_db_absent_after_manage_ops(client):
    m = _svc()
    _login(USER_A)
    mems = _make_memories(m, USER_A["id"], now=T0)
    mid = _pick(mems, "interests")["id"]
    _assert_no_repo_db()

    r1 = client.put(f"{MEMORIES_URL}/{mid}", json={"value": ["美食", "博物馆"]})
    assert r1.status_code == 200
    _assert_no_repo_db()
    r2 = client.delete(f"{MEMORIES_URL}/{mid}")
    assert r2.status_code == 200
    _assert_no_repo_db()
    r3 = client.delete(MEMORIES_URL)
    assert r3.status_code == 200
    _assert_no_repo_db()


def test_svc_confirm_retry_idempotent_keeps_updated_at(tmp_db, monkeypatch):
    """并发 confirm 撞 UNIQUE(user_id, field) 重试后走幂等分支，不改 updated_at/decided_at。"""
    import sqlite3
    from contextlib import contextmanager

    m = _svc()
    user_id = "uC"
    cand_id = "mc_race_confirm_1"
    cand_value_json = json.dumps("紧凑", ensure_ascii=False)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO memory_candidates "
            "(id, user_id, session_id, field, value, evidence, status, created_at, decided_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, '')",
            (
                cand_id, user_id, "sess-uC-race", "pace", cand_value_json,
                "原话证据", T0.isoformat(timespec="seconds"),
            ),
        )

    t_winner = T0 + timedelta(seconds=5)
    t_retry = T0 + timedelta(seconds=9)
    winner_iso = t_winner.isoformat(timespec="seconds")
    state = {"fired": False}
    real_connect = db.connect

    class _ProxyConn:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, params=()):
            if not state["fired"] and "INSERT INTO long_term_memories" in sql:
                state["fired"] = True
                # 释放本事务读锁，模拟并发对手已先提交（确认同一候选）
                self._conn.rollback()
                m.act_on_candidate(user_id, cand_id, "confirm", now=t_winner)
                raise sqlite3.IntegrityError(
                    "UNIQUE constraint failed: long_term_memories.user_id, long_term_memories.field"
                )
            return self._conn.execute(sql, params)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    @contextmanager
    def racing_connect():
        with real_connect() as conn:
            yield _ProxyConn(conn)

    monkeypatch.setattr(db, "connect", racing_connect)

    out = m.act_on_candidate(user_id, cand_id, "confirm", now=t_retry)

    assert state["fired"] is True, "测试应触发 INSERT 撞唯一约束后的重试分支"
    assert out["memory"]["updated_at"] == winner_iso, (
        "并发重试幂等不得改写 memory.updated_at"
    )
    assert out["candidate"]["decided_at"] == winner_iso, (
        "并发重试幂等不得改写 candidate.decided_at"
    )
    assert out["candidate"]["status"] == "accepted"
    assert out["memory"]["value"] == "紧凑"
    # 再以不同 now 直接重复确认：幂等，零改动
    out2 = m.act_on_candidate(
        user_id, cand_id, "confirm", now=t_retry + timedelta(hours=1)
    )
    assert out2["memory"]["updated_at"] == winner_iso
    assert out2["candidate"]["decided_at"] == winner_iso
