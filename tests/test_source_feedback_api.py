#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""009 T007：信源反馈三端点与限流/隔离 API 测试先行（`tests/test_source_feedback_api.py`）。

约定（与 D06 任务书一致）：
- 反馈三端点（GET/POST `/api/evidence/feedback`、POST `/api/evidence/feedback/reset`）
  尚未追加到 `app/routers/evidence.py`，本阶段应 collect 0 error、运行全部 failed
  （404/405 断言失败，`passed == 0`）。
- 登录态经 `app.dependency_overrides[deps.current_user_optional]` 注入假用户 dict，
  fixture teardown 统一清理。
- 服务模块 `app.services.source_feedback` 经 importlib 延迟导入并容错处理；
  `reset_feedback_limiters` / `clear_feedback_state` 存在才调用，保证红灯阶段 collect 安全。
- 零网络 / 零真实 LLM / 零真实 Key / 不读 `.env` / 不创建真实 `data/wtt.db`。
- 预留 US3 守卫测试后续在文件末尾追加：统一以 `test_fb_` 开头，便于 `-k` 区分。
"""
import importlib
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.core.config as config
import app.core.db as db
from app.core.ratelimit import SlidingWindowLimiter
from app.main import app
from app.routers import deps, evidence as evidence_router

FEEDBACK_URL = "/api/evidence/feedback"
RESET_URL = "/api/evidence/feedback/reset"
ANON_HEADER = "X-Feedback-Anon-Id"

FEEDBACK_ITEM_KEYS = {
    "source_key",
    "source_kind",
    "source_name",
    "dimension",
    "value",
    "reason",
    "reason_label",
    "weight",
    "preference_label",
    "updated_at",
    "reason_text",
}
FEEDBACK_LIST_KEYS = {"ok", "items", "defaults"}
FEEDBACK_WRITE_KEYS = {"ok", "item", "cleared"}
FEEDBACK_RESET_KEYS = {"ok", "cleared"}
FEEDBACK_DEFAULT_KEYS = {"min_weight", "max_weight", "step", "half_life_days"}

VALID_ANON_ID = "anon-test-0001"
USER_A = {
    "id": "fb-user-A",
    "email": "a@example.test",
    "nickname": "用户A",
    "role": "person",
    "org_id": None,
    "org_name": None,
}
USER_B = {
    "id": "fb-user-B",
    "email": "b@example.test",
    "nickname": "用户B",
    "role": "person",
    "org_id": None,
    "org_name": None,
}


# ---------------------------------------------------------------------------
# 公共辅助（延迟/容错，保证未实现阶段 collect 0 error）
# ---------------------------------------------------------------------------


def _feedback_svc():
    """延迟导入 source_feedback 服务；未创建时返回 None。"""
    try:
        return importlib.import_module("app.services.source_feedback")
    except Exception:
        return None


def _reset_feedback_limiters():
    """容错重置反馈写限流器（优先公开 reset 函数，兜底清已有 limiter 计数）。"""
    fn = getattr(evidence_router, "reset_feedback_limiters", None)
    if callable(fn):
        try:
            fn()
        except Exception:
            pass
    for val in vars(evidence_router).values():
        if isinstance(val, SlidingWindowLimiter) and val is not getattr(
            evidence_router, "_web_search_anon_limiter", None
        ) and val is not getattr(
            evidence_router, "_web_search_user_limiter", None
        ):
            try:
                val._hits.clear()
            except Exception:
                pass


def _clear_feedback_state():
    """容错清空匿名反馈内存状态（服务提供 clear_feedback_state 才调用）。"""
    svc = _feedback_svc()
    fn = getattr(svc, "clear_feedback_state", None) if svc is not None else None
    if callable(fn):
        try:
            fn()
        except Exception:
            pass


def _feedback_rows(user_id=None):
    """用 `db.connect()` 查临时库 `source_feedback`；表不存在视为 0 行。"""
    try:
        with db.connect() as conn:
            if user_id is None:
                rows = conn.execute("SELECT * FROM source_feedback").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM source_feedback WHERE user_id=?", (user_id,)
                ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


def _anon_store_snapshot():
    """匿名内存存储快照（若 `_ANON_STORE` 存在则取其内容表示，否则 None）。"""
    svc = _feedback_svc()
    store = getattr(svc, "_ANON_STORE", None) if svc is not None else None
    if isinstance(store, dict):
        try:
            return repr(sorted((str(k), repr(v)) for k, v in store.items()))
        except Exception:
            return None
    return None


def _login(user):
    app.dependency_overrides[deps.current_user_optional] = lambda: dict(user)


def _logout():
    app.dependency_overrides.pop(deps.current_user_optional, None)


def _assert_no_repo_db():
    assert not Path("data/wtt.db").exists(), "不允许出现真实 data/wtt.db"
    assert not Path("data/wtt.db-wal").exists(), "不允许出现真实 data/wtt.db-wal"
    assert not Path("data/wtt.db-shm").exists(), "不允许出现真实 data/wtt.db-shm"


def _assert_item_shape(item):
    assert isinstance(item, dict)
    assert set(item.keys()) == FEEDBACK_ITEM_KEYS, (
        f"FeedbackItem 键集合不符: {sorted(item.keys())}"
    )


def _post_ok(client, payload, headers=None):
    resp = client.post(FEEDBACK_URL, json=payload, headers=headers or {})
    assert resp.status_code == 200, (
        f"POST {payload!r} 期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert set(body.keys()) == FEEDBACK_WRITE_KEYS
    assert body["ok"] is True
    _assert_item_shape(body["item"])
    return body


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _feedback_clean_state(monkeypatch):
    """默认反馈配置、限流与内存状态清理；teardown 清登录 override 并守卫真实库。"""
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 20, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 60, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_MIN_WEIGHT", 0.6, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_MAX_WEIGHT", 1.8, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_STEP", 0.1, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_HALF_LIFE_DAYS", 30, raising=False)
    monkeypatch.setattr(
        config, "SOURCE_FEEDBACK_ANON_TTL_SECONDS", 86400, raising=False
    )
    _reset_feedback_limiters()
    _clear_feedback_state()
    yield
    _logout()
    _clear_feedback_state()
    _reset_feedback_limiters()
    _assert_no_repo_db()


@pytest.fixture()
def client(tmp_db):
    with TestClient(app) as c:
        yield c
    _logout()


# ---------------------------------------------------------------------------
# 1. GET /api/evidence/feedback：空列表、defaults 与 11 键 FeedbackItem、主体隔离
# ---------------------------------------------------------------------------


def test_fb_get_empty_and_shape(client):
    # 匿名无 header GET → 200，精确键集合、items 为空、defaults 与默认一致
    resp = client.get(FEEDBACK_URL)
    assert resp.status_code == 200, f"匿名 GET 期望 200，实际 {resp.status_code}"
    body = resp.json()
    assert set(body.keys()) == FEEDBACK_LIST_KEYS
    assert body["ok"] is True
    assert body["items"] == []
    defaults = body["defaults"]
    assert isinstance(defaults, dict)
    assert set(defaults.keys()) == FEEDBACK_DEFAULT_KEYS
    assert defaults["min_weight"] == pytest.approx(0.6)
    assert defaults["max_weight"] == pytest.approx(1.8)
    assert defaults["step"] == pytest.approx(0.1)
    assert defaults["half_life_days"] == pytest.approx(30)

    # 写入若干反馈：A 两条（不同信源/维度/原因）、B 一条
    _login(USER_A)
    _post_ok(client, {"source_key": "domain:example.com", "value": "up"})
    _post_ok(
        client,
        {
            "source_key": "domain:foo.org",
            "value": "down",
            "dimension": "ticket_free",
            "reason": "outdated",
        },
    )
    _login(USER_B)
    _post_ok(client, {"source_key": "domain:b-only.com", "value": "up"})

    # 登录 A 只返回本人项，每项含精确 11 个 FeedbackItem 键
    _login(USER_A)
    resp_a = client.get(FEEDBACK_URL)
    assert resp_a.status_code == 200
    body_a = resp_a.json()
    assert set(body_a.keys()) == FEEDBACK_LIST_KEYS
    assert body_a["ok"] is True
    assert isinstance(body_a["items"], list) and len(body_a["items"]) == 2
    for item in body_a["items"]:
        assert set(item.keys()) == FEEDBACK_ITEM_KEYS
        assert item["value"] in {"up", "down"}
    keys_a = {item["source_key"] for item in body_a["items"]}
    assert keys_a == {"domain:example.com", "domain:foo.org"}
    assert "domain:b-only.com" not in keys_a

    # 登录 B 只返回本人 1 条
    _login(USER_B)
    resp_b = client.get(FEEDBACK_URL)
    assert resp_b.status_code == 200
    items_b = resp_b.json()["items"]
    assert len(items_b) == 1
    assert set(items_b[0].keys()) == FEEDBACK_ITEM_KEYS
    assert items_b[0]["source_key"] == "domain:b-only.com"


def test_fb_get_anon_invalid_header_returns_empty(client):
    # 匿名 header 非法时 GET 不 400，按空匿名主体返回空 items（data-model §2.1）
    for bad in (None, "x", "a" * 65):
        headers = {ANON_HEADER: bad} if bad is not None else {}
        resp = client.get(FEEDBACK_URL, headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert set(body.keys()) == FEEDBACK_LIST_KEYS
        assert body["ok"] is True
        assert body["items"] == []
    assert _feedback_rows() == []


# ---------------------------------------------------------------------------
# 2. POST /api/evidence/feedback：up → up（幂等）→ down → clear 三态契约
# ---------------------------------------------------------------------------


def test_fb_post_three_states(client):
    _login(USER_A)
    key = "domain:example.com"

    # 1) up → 200、精确三键、cleared=False、item.value="up"，表中 1 行
    body1 = _post_ok(client, {"source_key": key, "value": "up"})
    assert body1["cleared"] is False
    assert body1["item"]["value"] == "up"
    rows1 = _feedback_rows(USER_A["id"])
    assert len(rows1) == 1
    first_updated_at = rows1[0]["updated_at"]

    # 2) 重复 up → 幂等，行数仍 1（且相同 (value, reason, dimension) 不改 updated_at）
    body2 = _post_ok(client, {"source_key": key, "value": "up"})
    assert body2["cleared"] is False
    assert body2["item"]["value"] == "up"
    rows2 = _feedback_rows(USER_A["id"])
    assert len(rows2) == 1
    assert rows2[0]["updated_at"] == first_updated_at

    # 3) 改 down → 行数仍 1，value 更新为 down
    body3 = _post_ok(client, {"source_key": key, "value": "down"})
    assert body3["cleared"] is False
    assert body3["item"]["value"] == "down"
    rows3 = _feedback_rows(USER_A["id"])
    assert len(rows3) == 1
    assert rows3[0]["value"] == "down"
    assert rows3[0]["user_id"] == USER_A["id"]

    # 4) clear → cleared=True、item.weight=1.0、item.value="clear"，表中删除该行
    body4 = _post_ok(client, {"source_key": key, "value": "clear"})
    assert body4["cleared"] is True
    assert body4["item"]["weight"] == 1.0
    assert body4["item"]["value"] == "clear"
    assert _feedback_rows(USER_A["id"]) == []
    assert _feedback_rows() == []

    # 无记录时重复 clear 幂等：仍 cleared=True、weight=1.0
    body5 = _post_ok(client, {"source_key": key, "value": "clear"})
    assert body5["cleared"] is True
    assert body5["item"]["weight"] == 1.0
    assert body5["item"]["value"] == "clear"
    assert _feedback_rows() == []


# ---------------------------------------------------------------------------
# 3. POST 400 矩阵（≥12 例，覆盖 25 例；每例断言 400 且零写库/匿名内存无新增）
# ---------------------------------------------------------------------------


def _valid_user_payload():
    return {"source_key": "domain:valid-example.com", "value": "up"}


def _bad_post_cases():
    cases = [
        pytest.param(
            {"content": "not json", "headers": {"Content-Type": "application/json"}},
            {}, True, id="non_json_body",
        ),
        pytest.param({"json": [1, 2]}, {}, True, id="json_array_body"),
        pytest.param({"json": {}}, {}, True, id="empty_json_object"),
        pytest.param(
            {"json": {"source_key": "domain:valid-example.com"}},
            {}, True, id="missing_value",
        ),
    ]

    extra_payloads = [
        ({"value": "maybe"}, "value_maybe"),
        ({"value": "UP"}, "value_upper_UP"),
        ({"value": 123}, "value_int_123"),
        ({"dimension": "bogus"}, "dimension_bogus"),
        ({"dimension": ""}, "dimension_empty_string"),
        ({"dimension": 5}, "dimension_int_5"),
        ({"reason": "随便写一段自由文本"}, "reason_free_text"),
        ({"reason": ["x"]}, "reason_list"),
        ({"source_key": None}, "no_source_key_no_evidence_id"),
        ({"source_key": "   "}, "source_key_blank"),
        ({"source_key": "a" * 201}, "source_key_201_chars"),
        ({"source_key": "domain:exa\x00mple.com"}, "source_key_null_char"),
        ({"source_key": "domain:exa\nmple.com"}, "source_key_newline"),
        ({"evidence_id": 999999, "source_key": None}, "evidence_id_not_exists"),
        ({"evidence_id": "abc", "source_key": None}, "evidence_id_str_abc"),
        ({"evidence_id": True, "source_key": None}, "evidence_id_bool_true"),
        ({"evidence_id": -1, "source_key": None}, "evidence_id_negative_1"),
    ]
    for overrides, cid in extra_payloads:
        payload = _valid_user_payload()
        for k, v in overrides.items():
            if v is None:
                payload.pop(k, None)
            else:
                payload[k] = v
        cases.append(pytest.param({"json": payload}, {}, True, id=cid))

    # 匿名主体 header 缺失 / 太短 / 65 位超长：写接口一律 400
    cases.extend(
        [
            pytest.param(
                {"json": _valid_user_payload()}, {}, False, id="anon_header_missing"
            ),
            pytest.param(
                {"json": _valid_user_payload()},
                {ANON_HEADER: "x"},
                False,
                id="anon_header_too_short_1",
            ),
            pytest.param(
                {"json": _valid_user_payload()},
                {ANON_HEADER: "a" * 65},
                False,
                id="anon_header_65_chars",
            ),
        ]
    )
    return cases


@pytest.mark.parametrize("post_kwargs,headers,is_user", _bad_post_cases())
def test_fb_post_400_matrix(client, post_kwargs, headers, is_user):
    if is_user:
        _login(USER_A)
    else:
        _logout()
    before_rows = _feedback_rows()
    before_anon = _anon_store_snapshot()

    kwargs = dict(post_kwargs)
    merged_headers = dict(kwargs.pop("headers", {}) or {})
    merged_headers.update(headers)
    resp = client.post(FEEDBACK_URL, headers=merged_headers, **kwargs)

    assert resp.status_code == 400, (
        f"期望 400，实际 {resp.status_code}: {resp.text[:200]} "
        f"(kwargs={kwargs!r}, headers={merged_headers!r})"
    )
    body = resp.json()
    assert "detail" in body and body["detail"] not in (None, "", [])
    assert _feedback_rows() == before_rows, "400 请求不得改变临时库 source_feedback 行"
    assert _anon_store_snapshot() == before_anon, "400 请求不得新增匿名内存反馈"


# ---------------------------------------------------------------------------
# 4. body 中伪造 user_id 一律忽略
# ---------------------------------------------------------------------------


def test_fb_user_id_in_body_ignored(client):
    _login(USER_A)
    resp = client.post(
        FEEDBACK_URL,
        json={
            "source_key": "domain:spoof.com",
            "value": "up",
            "user_id": USER_B["id"],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == FEEDBACK_WRITE_KEYS
    assert body["item"]["value"] == "up"

    with db.connect() as conn:
        rows = conn.execute(
            "SELECT user_id FROM source_feedback WHERE source_key=?",
            ("domain:spoof.com",),
        ).fetchall()
    assert len(rows) == 1
    assert rows[0]["user_id"] == USER_A["id"]

    # B 登录查询自己的反馈为空，看不到 A 借伪造 user_id 写入的数据
    _login(USER_B)
    resp_b = client.get(FEEDBACK_URL)
    assert resp_b.status_code == 200
    assert resp_b.json()["items"] == []

    # A 自己仍能查到该条反馈
    _login(USER_A)
    resp_a = client.get(FEEDBACK_URL)
    assert resp_a.status_code == 200
    assert [i["source_key"] for i in resp_a.json()["items"]] == [
        "domain:spoof.com"
    ]


# ---------------------------------------------------------------------------
# 5. POST /api/evidence/feedback/reset：全清幂等、部分重置、主体隔离、400
# ---------------------------------------------------------------------------


def test_fb_reset_endpoint(client):
    # A 造 2 个信源反馈，B 造 1 个
    _login(USER_A)
    _post_ok(client, {"source_key": "domain:a1.com", "value": "up"})
    _post_ok(client, {"source_key": "domain:a2.com", "value": "down"})
    _login(USER_B)
    _post_ok(client, {"source_key": "domain:b1.com", "value": "up"})
    assert len(_feedback_rows()) == 3

    # A 发 {} 一键重置 → 200 {"ok": true, "cleared": 2}，再发 {} → cleared == 0
    _login(USER_A)
    r1 = client.post(RESET_URL, json={})
    assert r1.status_code == 200
    b1 = r1.json()
    assert set(b1.keys()) == FEEDBACK_RESET_KEYS
    assert b1["ok"] is True and b1["cleared"] == 2

    r2 = client.post(RESET_URL, json={})
    assert r2.status_code == 200
    b2 = r2.json()
    assert set(b2.keys()) == FEEDBACK_RESET_KEYS
    assert b2["ok"] is True and b2["cleared"] == 0
    assert len(_feedback_rows(USER_A["id"])) == 0

    # B 的记录不受 A 全清影响
    assert len(_feedback_rows(USER_B["id"])) == 1

    # A 再造 2 条，按 source_key 部分重置：只清该信源，且重复部分重置幂等
    _post_ok(client, {"source_key": "domain:a1.com", "value": "up"})
    _post_ok(client, {"source_key": "domain:a2.com", "value": "up"})
    rp1 = client.post(RESET_URL, json={"source_key": "domain:a1.com"})
    assert rp1.status_code == 200
    rb1 = rp1.json()
    assert set(rb1.keys()) == FEEDBACK_RESET_KEYS
    assert rb1["ok"] is True and rb1["cleared"] == 1

    get_a = client.get(FEEDBACK_URL)
    assert get_a.status_code == 200
    keys_left = [i["source_key"] for i in get_a.json()["items"]]
    assert keys_left == ["domain:a2.com"]

    rp2 = client.post(RESET_URL, json={"source_key": "domain:a1.com"})
    assert rp2.status_code == 200
    assert rp2.json()["cleared"] == 0

    # 非法/缺失匿名 header reset → 400 且零写库
    _logout()
    for bad_headers in ({}, {ANON_HEADER: "x"}, {ANON_HEADER: "a" * 65}):
        ra = client.post(RESET_URL, json={}, headers=bad_headers)
        assert ra.status_code == 400
        assert len(_feedback_rows(USER_B["id"])) == 1
        assert len(_feedback_rows()) == 2  # B 的 1 条 + A 的 a2 共 2 条

    # 非法 body（JSON 数组）reset → 400 且零写库
    _login(USER_A)
    r_arr = client.post(RESET_URL, json=[1, 2])
    assert r_arr.status_code == 400
    assert len(_feedback_rows()) == 2

    # 收尾再核 B 依然完好
    _login(USER_B)
    get_b = client.get(FEEDBACK_URL)
    assert get_b.status_code == 200
    assert [i["source_key"] for i in get_b.json()["items"]] == ["domain:b1.com"]


# ---------------------------------------------------------------------------
# 6. 写限流 429（按主体/客户端维度而非按信源），429 零写库且 GET 不误伤
# ---------------------------------------------------------------------------


def test_fb_rate_limit_429(client, monkeypatch):
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 1)
    _reset_feedback_limiters()
    # 若公开 reset 函数内部未同步 max_events，兜底保证匿名 limiter 阈值为 1
    lim = getattr(evidence_router, "_feedback_anon_limiter", None)
    if lim is not None and hasattr(lim, "max_events"):
        lim.max_events = 1

    headers = {ANON_HEADER: VALID_ANON_ID}
    _logout()
    _assert_no_repo_db()

    # 第 1 次匿名写反馈 200
    r1 = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:rl-first.com", "value": "up"},
        headers=headers,
    )
    assert r1.status_code == 200, f"第 1 次匿名 POST 期望 200，实际 {r1.status_code}"
    rows_after_1 = _feedback_rows()
    items_after_1 = client.get(FEEDBACK_URL, headers=headers).json().get("items", [])
    assert len(items_after_1) == 1

    # 第 2 次换不同 source_key 也 429（按主体/客户端维度限流，而非按信源）
    r2 = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:rl-second.com", "value": "up"},
        headers=headers,
    )
    assert r2.status_code == 429, f"第 2 次不同 source_key 期望 429，实际 {r2.status_code}"
    assert r2.json().get("detail") == "请求太频繁，请稍后再试"
    # 零写库、匿名内存有效反馈未增加（GET 列表仍只有第 1 条）
    assert _feedback_rows() == rows_after_1
    g_after_429 = client.get(FEEDBACK_URL, headers=headers)
    assert g_after_429.status_code == 200
    assert len(g_after_429.json()["items"]) == 1
    assert (
        g_after_429.json()["items"][0]["source_key"] == "domain:rl-first.com"
    )

    # reset 端点在阈值 1 下第 2 次也 429（先重置限流窗口以便单独验证 reset）
    _reset_feedback_limiters()
    if lim is not None and hasattr(lim, "max_events"):
        lim.max_events = 1
    rr1 = client.post(RESET_URL, json={}, headers=headers)
    assert rr1.status_code == 200, f"第 1 次 reset 期望 200，实际 {rr1.status_code}"
    before_rr2_rows = _feedback_rows()
    rr2 = client.post(RESET_URL, json={}, headers=headers)
    assert rr2.status_code == 429, f"第 2 次 reset 期望 429，实际 {rr2.status_code}"
    assert "detail" in rr2.json()
    assert _feedback_rows() == before_rr2_rows

    # 写限流后 GET 不误伤：带合法 header 与无 header 均仍 200
    assert client.get(FEEDBACK_URL, headers=headers).status_code == 200
    g_no_header = client.get(FEEDBACK_URL)
    assert g_no_header.status_code == 200
    assert set(g_no_header.json().keys()) == FEEDBACK_LIST_KEYS


def test_fb_rate_limit_anon_by_client_ip_not_header(client, monkeypatch):
    """N3：匿名写限流按客户端 IP 计数，同一 IP 换不同合法匿名 header 仍会 429（防绕过）。"""
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 1)
    _reset_feedback_limiters()
    lim = getattr(evidence_router, "_feedback_anon_limiter", None)
    if lim is not None and hasattr(lim, "max_events"):
        lim.max_events = 1
    _logout()

    r1 = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:ip-rl-first.com", "value": "up"},
        headers={ANON_HEADER: "anon-ip-test-0001"},
    )
    assert r1.status_code == 200, f"第 1 次匿名 POST 期望 200，实际 {r1.status_code}"

    # 换一个完全不同的合法匿名 header，但同一客户端 IP → 仍 429
    r2 = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:ip-rl-second.com", "value": "up"},
        headers={ANON_HEADER: "anon-ip-test-0002"},
    )
    assert r2.status_code == 429, (
        f"同一 IP 换匿名 header 仍应 429，实际 {r2.status_code}: {r2.text[:200]}"
    )
    assert r2.json().get("detail") == "请求太频繁，请稍后再试"

    # reset 端点同样按 IP 计数：换 header 也 429
    r3 = client.post(
        RESET_URL,
        json={},
        headers={ANON_HEADER: "anon-ip-test-0003"},
    )
    assert r3.status_code == 429, (
        f"同一 IP 换匿名 header 调 reset 仍应 429，实际 {r3.status_code}: {r3.text[:200]}"
    )
    assert _feedback_rows() == []


def test_fb_rate_limit_user_429(client, monkeypatch):
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 1)
    _reset_feedback_limiters()
    ulim = getattr(evidence_router, "_feedback_user_limiter", None)
    if ulim is not None and hasattr(ulim, "max_events"):
        ulim.max_events = 1

    _login(USER_A)
    r1 = client.post(
        FEEDBACK_URL, json={"source_key": "domain:u-rl1.com", "value": "up"}
    )
    assert r1.status_code == 200
    r2 = client.post(
        FEEDBACK_URL, json={"source_key": "domain:u-rl2.com", "value": "up"}
    )
    assert r2.status_code == 429
    assert len(_feedback_rows(USER_A["id"])) == 1
    g = client.get(FEEDBACK_URL)
    assert g.status_code == 200
    assert len(g.json()["items"]) == 1


# ---------------------------------------------------------------------------
# R1 加固：reset 不传 source_key 时忽略 dimension（清全部），带 source_key 时非法 dimension 仍 400
# ---------------------------------------------------------------------------


def test_fb_reset_dimension_without_source_key_clears_all(client):
    _login(USER_A)
    key_dim = "domain:rd-dim.com"
    key_global = "domain:rd-global.com"

    # 两个信源：一个带 dimension="ticket_free"，另一个为全局 "*"
    body_dim = _post_ok(
        client,
        {"source_key": key_dim, "value": "up", "dimension": "ticket_free"},
    )
    assert body_dim["item"]["dimension"] == "ticket_free"
    body_global = _post_ok(client, {"source_key": key_global, "value": "down"})
    assert body_global["item"]["dimension"] == "*"
    assert len(_feedback_rows(USER_A["id"])) == 2

    # 不传 source_key、只传 dimension="ticket_free" → 200 且 cleared 等于该主体全部有效反馈数（2）
    resp = client.post(RESET_URL, json={"dimension": "ticket_free"})
    assert resp.status_code == 200, (
        f"无 source_key 的 reset 期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert set(body.keys()) == FEEDBACK_RESET_KEYS
    assert body["ok"] is True
    assert body["cleared"] == 2
    assert _feedback_rows(USER_A["id"]) == []

    # 之后该主体 GET items == []
    g = client.get(FEEDBACK_URL)
    assert g.status_code == 200
    assert g.json()["items"] == []

    # 守卫：传 source_key + 非法 dimension="bogus" → 400 且不删任何行
    _post_ok(client, {"source_key": "domain:rd-guard.com", "value": "up"})
    before_rows = _feedback_rows()
    assert len(before_rows) == 1
    r_bad = client.post(
        RESET_URL, json={"source_key": "domain:rd-guard.com", "dimension": "bogus"}
    )
    assert r_bad.status_code == 400, (
        f"带 source_key 的非法 dimension 期望 400，实际 {r_bad.status_code}: "
        f"{r_bad.text[:200]}"
    )
    assert "detail" in r_bad.json() and r_bad.json()["detail"]
    assert _feedback_rows() == before_rows



# ---------------------------------------------------------------------------
# 009 T017（D16）：US3 后端守卫审计测试（仅末尾追加，不改动上方任何已有行）
# ---------------------------------------------------------------------------

from datetime import datetime, timedelta  # noqa: E402

import app.services.evidence as evidence_svc  # noqa: E402


def test_guard_half_life_exact():
    svc = _feedback_svc()
    assert svc is not None
    now = datetime(2026, 12, 26, 12, 0, 0)
    kw = dict(min_w=0.6, max_w=1.8, step=0.1, half_life_days=30)

    # 30 天半衰期：单条全局 up 的净增量应约 0.05（误差 1% 内）
    row_30 = {
        "dimension": "*",
        "value": "up",
        "updated_at": (now - timedelta(days=30)).isoformat(),
    }
    w30 = svc.compute_weight([row_30], dimension="*", now=now, **kw)
    assert abs((w30 - 1.0) - 0.05) <= 0.05 * 0.01, (
        f"30 天净增量应约 0.05，实际 {w30 - 1.0}"
    )

    # 60 天（两个半衰期）：净增量应约 0.025
    row_60 = {
        "dimension": "*",
        "value": "up",
        "updated_at": (now - timedelta(days=60)).isoformat(),
    }
    w60 = svc.compute_weight([row_60], dimension="*", now=now, **kw)
    assert abs((w60 - 1.0) - 0.025) <= 0.025 * 0.01, (
        f"60 天净增量应约 0.025，实际 {w60 - 1.0}"
    )

    # 与维度行混合：dimension="*" 只算 2 条全局行（0.5+0.5），不得重复累加成 3 倍
    mixed = [
        row_30,
        {"dimension": "*", "value": "up", "updated_at": row_30["updated_at"]},
        {"dimension": "ticket_free", "value": "up", "updated_at": now.isoformat()},
    ]
    w_global = svc.compute_weight(mixed, dimension="*", now=now, **kw)
    assert abs(w_global - 1.1) < 1e-9, (
        f"全局维度应只算 2 条全局行（期望 1.1），实际 {w_global}"
    )
    w_ticket = svc.compute_weight(mixed, dimension="ticket_free", now=now, **kw)
    assert abs(w_ticket - 1.2) < 1e-9, (
        f"ticket_free 应算 2 条全局 + 1 条维度行（期望 1.2），实际 {w_ticket}"
    )


def test_guard_rate_limit_reset_and_user(client, monkeypatch):
    anon_headers = {ANON_HEADER: "guard-anon-0001"}
    _logout()

    # 默认阈值 20：先写入 source_key1 的匿名反馈（后续 429 的 reset 不得清掉它）
    r_seed = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:guard-rl-keep1.com", "value": "up"},
        headers=anon_headers,
    )
    assert r_seed.status_code == 200, f"匿名种子写入期望 200，实际 {r_seed.status_code}"

    # 匿名阈值调为 1 并重置限流窗口
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 1)
    _reset_feedback_limiters()

    # 窗口内第 1 次写请求用另一个信源 source_key2 → 200
    r_first = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:guard-rl-rl2.com", "value": "up"},
        headers=anon_headers,
    )
    assert r_first.status_code == 200, (
        f"匿名阈值 1 下第 1 次写请求期望 200，实际 {r_first.status_code}"
    )

    # 窗口内第 2 次写请求：reset 带 source_key1 → 429 且不执行清空
    r_rl = client.post(
        RESET_URL,
        json={"source_key": "domain:guard-rl-keep1.com"},
        headers=anon_headers,
    )
    assert r_rl.status_code == 429, (
        f"匿名阈值 1 下第 2 次写请求期望 429，实际 {r_rl.status_code}: {r_rl.text[:200]}"
    )
    assert r_rl.json().get("detail") == "请求太频繁，请稍后再试"
    anon_items = client.get(FEEDBACK_URL, headers=anon_headers).json().get("items", [])
    anon_keys = {i["source_key"] for i in anon_items}
    assert anon_keys == {
        "domain:guard-rl-keep1.com",
        "domain:guard-rl-rl2.com",
    }, f"429 的 reset 不得清空匿名反馈，实际剩余：{sorted(anon_keys)}"

    # 登录档同理：先恢复阈值写入 source_key1，再调小阈值并重置限流窗口
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 20)
    _reset_feedback_limiters()
    _login(USER_A)
    r_u_seed = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:guard-rl-user-keep1.com", "value": "up"},
    )
    assert r_u_seed.status_code == 200, (
        f"登录种子写入期望 200，实际 {r_u_seed.status_code}"
    )

    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 1)
    _reset_feedback_limiters()

    # 窗口内第 1 次写请求用另一个信源 source_key2 → 200
    r_u_first = client.post(
        FEEDBACK_URL,
        json={"source_key": "domain:guard-rl-user-rl2.com", "value": "up"},
    )
    assert r_u_first.status_code == 200, (
        f"登录档阈值 1 下第 1 次写请求期望 200，实际 {r_u_first.status_code}"
    )

    # 窗口内第 2 次写请求：reset 带 source_key1 → 429 且不执行清空
    r_u_rl = client.post(
        RESET_URL, json={"source_key": "domain:guard-rl-user-keep1.com"}
    )
    assert r_u_rl.status_code == 429, (
        f"登录档阈值 1 下第 2 次写请求期望 429，实际 {r_u_rl.status_code}: "
        f"{r_u_rl.text[:200]}"
    )
    assert r_u_rl.json().get("detail") == "请求太频繁，请稍后再试"
    user_keys = {r["source_key"] for r in _feedback_rows(USER_A["id"])}
    assert user_keys == {
        "domain:guard-rl-user-keep1.com",
        "domain:guard-rl-user-rl2.com",
    }, f"429 的 reset 不得清空登录用户反馈，实际剩余：{sorted(user_keys)}"


def test_guard_400_zero_write_extra(client):
    _login(USER_A)
    _post_ok(client, {"source_key": "domain:guard-400-seed.com", "value": "up"})
    before_rows = _feedback_rows()
    assert len(before_rows) == 1

    bad_payloads = [
        {"source_key": "domain:guard-400.com", "value": "up", "dimension": ""},
        {"source_key": "domain:guard-400.com", "value": "up", "dimension": 5},
        {"source_key": "domain:guard-400.com", "value": "up", "reason": ["accurate"]},
        {"source_key": "domain:guard-400.com", "value": "Up"},
        {"source_key": "   ", "value": "up"},
        {"source_key": "domain:gu\x00ard-400.com", "value": "up"},
        {"evidence_id": True, "value": "up"},
        {},
    ]
    assert len(bad_payloads) >= 8

    for payload in bad_payloads:
        resp = client.post(FEEDBACK_URL, json=payload)
        assert resp.status_code == 400, (
            f"payload={payload!r} 期望 400，实际 {resp.status_code}: {resp.text[:200]}"
        )
        detail = resp.json().get("detail")
        assert detail not in (None, "", []), f"400 必须带非空 detail: {resp.text[:200]}"
        assert _feedback_rows() == before_rows, (
            f"400 请求不得改变临时库 source_feedback 行：payload={payload!r}"
        )


def test_guard_evidence_records_untouched(client):
    item = {
        "city": "污染守卫市",
        "name": "污染守卫景点",
        "dimension": "ticket_free",
        "evidence_type": "objective",
        "value": "free",
        "summary": "原始摘要不得被改写",
        "source_kind": "manual",
        "source_name": "原始来源",
        "source_url": "https://untouched-guard.example.com/1",
        "source_ref": "",
        "evidence_time": "2026-10-01",
        "time_basis": "published",
        "credibility": "low",
        "is_demo": False,
    }
    res = evidence_svc.import_evidence_batch({"version": "1.0", "items": [item]})
    assert res["ok"] is True and res["inserted"] == 1, res

    def _snapshot():
        rows = evidence_svc.query_evidence(
            city="污染守卫市", name="污染守卫景点", dimension="ticket_free"
        )
        assert len(rows) == 1, f"应只有 1 条证据记录，实际 {len(rows)}"
        r = rows[0]
        return {
            "value": r["value"],
            "summary": r["summary"],
            "credibility": r["credibility"],
            "is_demo": r["is_demo"],
        }

    before = _snapshot()
    assert before == {
        "value": "free",
        "summary": "原始摘要不得被改写",
        "credibility": "low",
        "is_demo": False,
    }

    # 多维度 / 多信源反馈提升权重
    _login(USER_A)
    for key, dim in (
        ("domain:untouched-guard.example.com", "*"),
        ("domain:untouched-guard.example.com", "ticket_free"),
        ("domain:untouched-other.example.org", "*"),
    ):
        _post_ok(client, {"source_key": key, "value": "up", "dimension": dim})

    assert _snapshot() == before, "反馈权重不得改写 evidence_records 业务列"

    # GET /api/evidence 响应文本不得泄露偏好权重视图键
    resp = client.get("/api/evidence", params={"city": "污染守卫市"})
    assert resp.status_code == 200
    text = resp.text
    assert "preference_weight" not in text, "GET /api/evidence 不得泄露 preference_weight"
    assert "priority_citations" not in text, (
        "GET /api/evidence 不得泄露 priority_citations"
    )


def test_guard_time_basis_via_priorities_api(client):
    city = "时间口径市"
    items = [
        {
            "city": city,
            "name": "时间口径景点",
            "dimension": "ticket_free",
            "evidence_type": "objective",
            "value": "free",
            "summary": "来源甲采集摘要",
            "source_kind": "official",
            "source_name": "来源甲",
            "source_url": "https://time-guard-a.example.com/1",
            "source_ref": "",
            "evidence_time": "2026-10-01",
            "time_basis": "collected",
            "credibility": "high",
            "is_demo": False,
        },
        {
            "city": city,
            "name": "时间口径景点",
            "dimension": "ticket_free",
            "evidence_type": "objective",
            "value": "free",
            "summary": "来源乙发布摘要",
            "source_kind": "official",
            "source_name": "来源乙",
            "source_url": "https://time-guard-b.example.org/2",
            "source_ref": "",
            "evidence_time": "2026-10-02",
            "time_basis": "published",
            "credibility": "high",
            "is_demo": False,
        },
    ]
    res = evidence_svc.import_evidence_batch({"version": "1.0", "items": items})
    assert res["ok"] is True and res["inserted"] == 2, res

    _logout()
    resp = client.get(
        "/api/evidence/priorities", params={"city": city, "include_prompt": "1"}
    )
    assert resp.status_code == 200, (
        f"priorities 期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    prompt_text = resp.json().get("prompt_text")
    assert isinstance(prompt_text, str) and prompt_text, "include_prompt=1 应返回非空 prompt_text"

    lines = prompt_text.splitlines()
    collected_lines = [ln for ln in lines if "来源甲采集摘要" in ln]
    published_lines = [ln for ln in lines if "来源乙发布摘要" in ln]
    assert collected_lines, f"prompt_text 缺少采集来源行：{prompt_text}"
    assert published_lines, f"prompt_text 缺少发布来源行：{prompt_text}"
    for ln in collected_lines:
        assert "采集整理时间" in ln, f"collected 行应标「采集整理时间」：{ln}"
        assert "发布时间" not in ln, f"collected 行不得标「发布时间」：{ln}"
    for ln in published_lines:
        assert "发布时间" in ln, f"published 行应标「发布时间」：{ln}"


def test_guard_low_credibility_label_preserved(client):
    """R2 的 N1 守卫：低可信度标签不被偏好权重/偏好标签改写。"""
    city = "低可信守卫市"

    def _base(**overrides):
        item = {
            "city": city,
            "name": "低可信景点",
            "dimension": "ticket_free",
            "evidence_type": "objective",
            "value": "free",
            "summary": "高可信来源摘要",
            "source_kind": "official",
            "source_name": "高可信来源",
            "source_url": "https://base-guard.example.com/0",
            "source_ref": "",
            "evidence_time": "2026-10-01",
            "time_basis": "published",
            "credibility": "high",
            "is_demo": False,
        }
        item.update(overrides)
        return item

    items = [
        _base(
            summary="低可信来源摘要",
            source_kind="manual",
            source_name="低可信来源",
            source_url="https://low-guard.example.com/1",
            evidence_time="2026-10-03",
            credibility="low",
        ),
        _base(
            summary="高可信来源乙摘要",
            source_kind="official",
            source_name="高可信来源乙",
            source_url="https://b-guard.example.org/2",
            evidence_time="2026-10-01",
        ),
        _base(
            summary="高可信来源丙摘要",
            source_kind="web",
            source_name="高可信来源丙",
            source_url="https://c-guard.example.net/3",
            evidence_time="2026-10-02",
        ),
    ]
    res = evidence_svc.import_evidence_batch({"version": "1.0", "items": items})
    assert res["ok"] is True and res["inserted"] == 3, res

    # 给低可信来源写入正反馈（全局维度 up）
    _login(USER_A)
    _post_ok(client, {"source_key": "domain:low-guard.example.com", "value": "up"})

    resp = client.get(
        "/api/evidence/priorities", params={"city": city, "include_prompt": "1"}
    )
    assert resp.status_code == 200, (
        f"priorities 期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    groups = body.get("groups") or []
    assert len(groups) == 1, f"应只有 1 个分组，实际 {len(groups)}"
    priority_citations = groups[0].get("priority_citations") or []
    low_pc = [c for c in priority_citations if c.get("source_name") == "低可信来源"]
    assert low_pc, "priority_citations 应保留低可信来源"
    assert low_pc[0].get("preference_weight", 1.0) > 1.0, "正反馈后权重应大于 1.0"
    assert low_pc[0].get("preference_label") == "偏好提升（权重 1.10）"

    prompt_text = body.get("prompt_text") or ""
    low_lines = [ln for ln in prompt_text.splitlines() if "低可信来源摘要" in ln]
    assert low_lines, f"正反馈后 prompt_text 应选中低可信来源：{prompt_text}"
    for ln in low_lines:
        assert "可信度：低" in ln, f"低可信度标签被改写：{ln}"
        assert "偏好" not in ln, f"偏好标签不得进入 prompt 行：{ln}"
        assert "preference_label" not in ln and "preference_weight" not in ln
    assert "偏好提升" not in prompt_text, "preference_label 不得进入 prompt_text"


def test_guard_no_repo_db_created():
    assert Path("data/wtt.db").exists() is False, "守卫测试期间不得创建真实 data/wtt.db"
    _assert_no_repo_db()


def test_guard_reset_blank_or_nonstring_source_key_400(client):
    """R3 守卫：reset 的 source_key 显式空白/非字符串 → 400 零清空；显式 null → 清全部。"""
    _login(USER_A)
    _post_ok(client, {"source_key": "domain:guard-r3-a.com", "value": "up"})
    _post_ok(client, {"source_key": "domain:guard-r3-b.com", "value": "down"})
    assert len(_feedback_rows(USER_A["id"])) == 2
    _assert_no_repo_db()

    for bad_source_key in ("   ", "", 5):
        resp = client.post(RESET_URL, json={"source_key": bad_source_key})
        assert resp.status_code == 400, (
            f"source_key={bad_source_key!r} 期望 400，实际 {resp.status_code}: "
            f"{resp.text[:200]}"
        )
        detail = resp.json().get("detail")
        assert detail not in (None, "", []), f"400 必须带非空 detail: {resp.text[:200]}"
        _assert_no_repo_db()
        rows = _feedback_rows(USER_A["id"])
        assert len(rows) == 2, (
            f"400 的 reset 不得清数据（source_key={bad_source_key!r}），实际 {len(rows)} 行"
        )
        g = client.get(FEEDBACK_URL)
        assert g.status_code == 200
        items = g.json()["items"]
        assert len(items) == 2, f"GET 应仍返回 2 项，实际 {len(items)}"
        assert {i["source_key"] for i in items} == {
            "domain:guard-r3-a.com",
            "domain:guard-r3-b.com",
        }

    # 显式 null → 200 且清空该主体全部反馈
    resp_null = client.post(RESET_URL, json={"source_key": None})
    assert resp_null.status_code == 200, (
        f"source_key=null 期望 200，实际 {resp_null.status_code}: {resp_null.text[:200]}"
    )
    body = resp_null.json()
    assert set(body.keys()) == FEEDBACK_RESET_KEYS
    assert body["ok"] is True
    assert body["cleared"] == 2, f"source_key=null 应清 2 条，实际 cleared={body['cleared']}"
    _assert_no_repo_db()
    assert _feedback_rows(USER_A["id"]) == []
    g_after = client.get(FEEDBACK_URL)
    assert g_after.status_code == 200
    assert g_after.json()["items"] == []
    _assert_no_repo_db()
