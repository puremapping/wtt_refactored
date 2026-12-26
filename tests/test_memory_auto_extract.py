#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""010 AUTO-1：对话后自动提取 pending 候选 + 用户开关（离线集成测试）。

约定（对齐 AUTO-1-backend.md）：
- 离线复刻 ``tests/test_web_search_chat_tool.py`` 的 chat_env：假 LLM + 临时库 +
  TestClient + 登录态覆写；零真实网络 / 零真实 LLM / 零密钥 / 不读 .env；
- 通过 ``tmp_db`` 与 conftest 的 autouse DB 隔离，绝不创建仓库 ``data/wtt.db``；
- 自动提取只生成 pending 候选，绝不自动确认、不改 long_term_memories、
  不回写 sessions.profile、不写 events；/api/chat 既有 9 字段响应不变。
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app.core.config as config
import app.core.db as db
from app.main import app
from app.routers import deps
from app.services.conversation.models import Conversation
from app.services.conversation.store import save_session

REPO_ROOT = Path(__file__).resolve().parent.parent

CHAT_RESPONSE_KEYS = {
    "session_id",
    "reply",
    "profile",
    "summary",
    "turn",
    "ready",
    "tool_calls",
    "logged_in",
    "delegated_to",
}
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
CANDIDATE_DB_KEYS = {
    "id", "user_id", "session_id", "field", "value", "evidence",
    "status", "created_at", "decided_at",
}
MEMORY_FIELDS = ("pace", "companions", "interests", "avoid")

USER_A = {"id": "uA", "email": "a@example.com", "nickname": "A"}
USER_B = {"id": "uB", "email": "b@example.com", "nickname": "B"}

# 用户原话包含 4 个记忆字段的证据词（同伴/节奏/兴趣/避免项）
USER_TEXT = "我和女朋友去北京，喜欢博物馆，节奏适中，不要太赶，不爬山"
EXTRACT_PROFILE = {
    "pace": "适中",
    "companions": "情侣",
    "interests": ["博物馆"],
    "avoid": ["爬山"],
}


class FakeChatLLM:
    """假模型：json_chat 吐固定画像，chat_raw 吐固定文本；零真实 LLM。"""

    def __init__(self, extract=None, reply="好的，已记下。"):
        self.extract = dict(extract if extract is not None else EXTRACT_PROFILE)
        self.reply = reply
        self.calls = []

    def json_chat(self, messages, **kw):
        self.calls.append(("extract", kw))
        return dict(self.extract)

    def chat_raw(self, messages, **kw):
        self.calls.append(("reply", kw))
        return SimpleNamespace(content=self.reply, tool_calls=None)


def _assert_no_repo_db():
    assert not (REPO_ROOT / "data" / "wtt.db").exists(), "禁止创建仓库 data/wtt.db"
    assert not (REPO_ROOT / "data" / "wtt.db-wal").exists()
    assert not (REPO_ROOT / "data" / "wtt.db-shm").exists()


def _reset_all_limiters():
    import app.routers.chat as chat_router
    import app.routers.memories as mem_router

    for name in ("_anon_limiter", "_user_limiter"):
        lim = getattr(chat_router, name, None)
        if lim is not None:
            lim._hits.clear()
    chat_router.reset_memory_auto_extract_limiter()
    mem_router.reset_memory_limiter()


def _login(user):
    app.dependency_overrides[deps.current_user_optional] = lambda: dict(user)


def _logout():
    app.dependency_overrides.pop(deps.current_user_optional, None)


@pytest.fixture()
def chat_env(tmp_db, monkeypatch):
    """离线 chat_env：假 LLM + 临时库 + 假登录态；零网络/密钥/LLM。"""
    import app.routers.chat as chat_router
    import app.routers.memories as mem_router
    import app.services.agents as agent_svc
    import app.services.conversation.orchestrator as orch
    import app.services.llm as llm_mod
    import app.services.web_search as web_search_svc

    monkeypatch.setattr(config, "TAVILY_API_KEY", "")
    monkeypatch.setattr(config, "MEMORY_AUTO_EXTRACT_ENABLED", True)
    monkeypatch.setattr(config, "MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN", 10)
    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 60)
    monkeypatch.setattr(web_search_svc, "can_use_search", lambda: False)
    monkeypatch.setattr(agent_svc, "find_region_agent", lambda *a, **kw: None)

    llm_holder = {"llm": None}
    monkeypatch.setattr(llm_mod, "LLM", lambda: llm_holder["llm"])
    monkeypatch.setattr(orch, "LLM", lambda: llm_holder["llm"])

    _reset_all_limiters()
    _login(USER_A)
    with TestClient(app) as c:
        yield SimpleNamespace(
            client=c,
            llm=llm_holder,
            db_file=tmp_db,
            chat_router=chat_router,
            mem_router=mem_router,
        )
    _logout()
    _reset_all_limiters()


def _do_chat(env, text=USER_TEXT, extract=None):
    env.llm["llm"] = FakeChatLLM(extract=extract)
    r = env.client.post("/api/chat", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def _rows(table, user_id=None):
    """直连临时库读表；表不存在返回 []。"""
    assert table in (
        "memory_candidates", "long_term_memories", "memory_auto_extract",
        "events", "sessions",
    )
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


def _table_exists(name):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    return row is not None


def _assert_nine_fields(body, logged_in=True):
    assert set(body) == CHAT_RESPONSE_KEYS
    assert len(body) == 9
    assert body["logged_in"] is logged_in
    assert isinstance(body["delegated_to"], dict)


def _assert_pending_candidates(cands, sid):
    assert len(cands) >= 3
    assert {c["field"] for c in cands}.issubset(set(MEMORY_FIELDS))
    assert all(c["status"] == "pending" for c in cands)
    assert all(c["session_id"] == sid for c in cands)
    assert any(c["evidence"] for c in cands), "至少一条候选须包含证据片段"
    assert all(set(c) == CANDIDATE_DB_KEYS for c in cands)


# ---------------------------------------------------------------------------
# 一、登录对话后自动提取 pending 候选，且不污染长期记忆 / 画像 / 事件 / 日志
# ---------------------------------------------------------------------------


def test_login_chat_auto_extracts_pending_candidates_only(chat_env, caplog):
    _assert_no_repo_db()
    caplog.clear()

    body = _do_chat(chat_env)
    _assert_nine_fields(body, logged_in=True)
    sid = body["session_id"]

    cands = _rows("memory_candidates", "uA")
    _assert_pending_candidates(cands, sid)
    assert _rows("long_term_memories") == []

    # 面板只读候选接口能直接看到这些 pending 候选（无需手填 session_id）
    r = chat_env.client.get("/api/memories/candidates")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == len(cands)
    assert all(i["status"] == "pending" for i in items)
    assert all(set(i) == CANDIDATE_KEYS for i in items)

    # 事件仅含对话自身的 message_sent 与 session_start，无记忆/自动提取事件
    events = _rows("events")
    assert len(events) == 2
    assert {e["event_type"] for e in events} == {"message_sent", "session_start"}
    assert all(e["user_id"] == "uA" for e in events)

    # sessions.profile 与对话响应画像一致，未回写任何记忆/候选字段
    sess = _rows("sessions")
    assert len(sess) == 1
    assert sess[0]["id"] == sid
    profile = json.loads(sess[0]["profile"])
    inner = profile["profile"]
    assert {k: v for k, v in inner.items() if not k.startswith("_")} == body["profile"]
    assert not any(
        "memory" in k or "candidate" in k or "auto_extract" in k
        for k in set(profile) | set(inner)
    )

    # 日志零污染：不含记忆表名、开关标识或用户证据原文
    log_text = "\n".join(r.getMessage() for r in caplog.records)
    for token in ("memory_candidates", "auto_extract", "long_term_memories",
                  "博物馆", "爬山", "适中", USER_TEXT):
        assert token not in log_text, f"日志出现污染内容: {token}"
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 二、匿名对话零触发、零库写
# ---------------------------------------------------------------------------


def test_anonymous_chat_zero_extract_zero_db_write(chat_env):
    _assert_no_repo_db()
    _logout()

    body = _do_chat(chat_env)
    _assert_nine_fields(body, logged_in=False)

    assert not _table_exists("memory_auto_extract"), "匿名不得动态建开关表"
    assert _rows("memory_candidates") == []
    assert _rows("long_term_memories") == []
    assert _rows("events") == []
    assert _rows("sessions") == []
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 三、配置总开关 / 用户开关
# ---------------------------------------------------------------------------


def test_config_global_switch_off_disables_auto_extract(chat_env, monkeypatch):
    monkeypatch.setattr(config, "MEMORY_AUTO_EXTRACT_ENABLED", False)

    body = _do_chat(chat_env)
    _assert_nine_fields(body, logged_in=True)
    assert _rows("memory_candidates") == []
    assert not _table_exists("memory_auto_extract"), "总开关关闭时不应触达开关表"

    r = chat_env.client.get("/api/memories/auto-extract")
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "enabled": False}
    _assert_no_repo_db()


def test_user_switch_off_disables_only_self(chat_env):
    # 用户 A 关闭自动提取
    r = chat_env.client.post("/api/memories/auto-extract", json={"enabled": False})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "enabled": False}
    r = chat_env.client.get("/api/memories/auto-extract")
    assert r.json() == {"ok": True, "enabled": False}

    body_a = _do_chat(chat_env)
    _assert_nine_fields(body_a, logged_in=True)
    assert _rows("memory_candidates", "uA") == []
    assert _rows("memory_candidates", "uB") == []

    # 用户 B 未设开关（默认 True）→ 仍自动提取
    _login(USER_B)
    body_b = _do_chat(chat_env)
    _assert_nine_fields(body_b, logged_in=True)
    _assert_pending_candidates(_rows("memory_candidates", "uB"), body_b["session_id"])
    assert _rows("memory_candidates", "uA") == []

    switch_rows = _rows("memory_auto_extract")
    assert len(switch_rows) == 1
    assert switch_rows[0]["user_id"] == "uA"
    assert switch_rows[0]["enabled"] == 0
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 四、独立限流与异常隔离
# ---------------------------------------------------------------------------


def test_auto_extract_rate_limit_blocks_extract_but_chat_still_200(
        chat_env, monkeypatch):
    monkeypatch.setattr(config, "MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN", 1)
    chat_env.chat_router.reset_memory_auto_extract_limiter()
    assert chat_env.chat_router._auto_extract_limiter.max_events == 1

    body1 = _do_chat(chat_env, text=USER_TEXT)
    sid1 = body1["session_id"]
    _assert_pending_candidates(_rows("memory_candidates", "uA"), sid1)

    body2 = _do_chat(chat_env, text="我和朋友去北京，喜欢博物馆，节奏适中，不爬山")
    _assert_nine_fields(body2, logged_in=True)
    assert body2["session_id"] != sid1

    # 超限后仅少提取，不影响对话响应；会话 2 无候选产生
    assert _rows("memory_candidates", "uA")
    assert all(c["session_id"] == sid1 for c in _rows("memory_candidates", "uA"))

    # 独立限流：对话限流与其他记忆写限流均未被自动提取消耗
    assert len(chat_env.chat_router._user_limiter._hits.get("uA", [])) == 2
    assert not chat_env.mem_router._memory_limiter._hits.get("uA")
    r = chat_env.client.post("/api/memories/auto-extract", json={"enabled": True})
    assert r.status_code == 200, r.text
    _assert_no_repo_db()


def test_auto_extract_exception_is_swallowed(chat_env, monkeypatch):
    import app.services.long_term_memory as memory_svc

    def _boom(*args, **kwargs):
        raise RuntimeError("auto extract failed")

    monkeypatch.setattr(memory_svc, "refresh_candidates", _boom)
    body = _do_chat(chat_env)
    _assert_nine_fields(body, logged_in=True)
    assert _rows("memory_candidates") == []
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 五、开关端点鉴权 / 400 / 429 / 幂等 / 跨业务限流隔离
# ---------------------------------------------------------------------------


def test_auto_extract_switch_auth_validation_and_idempotency(chat_env, monkeypatch):
    get_url = "/api/memories/auto-extract"
    post_url = "/api/memories/auto-extract"

    # 401：未登录
    _logout()
    assert chat_env.client.get(get_url).status_code == 401
    assert chat_env.client.post(post_url, json={"enabled": False}).status_code == 401
    assert _rows("memory_auto_extract") == []

    _login(USER_A)
    assert chat_env.client.get(get_url).json() == {"ok": True, "enabled": True}

    # 400：非法 JSON / 非 dict / 非 bool；非法请求零写库
    for kwargs in (
        {"content": "not-json", "headers": {"content-type": "application/json"}},
        {"json": []},
        {"json": "true"},
        {"json": {}},
        {"json": {"enabled": "false"}},
        {"json": {"enabled": 1}},
        {"json": {"enabled": None}},
    ):
        r = chat_env.client.post(post_url, **kwargs)
        assert r.status_code == 400, (kwargs, r.text)
    assert _rows("memory_auto_extract") == []

    # 幂等：重复写同值仍 200，表中恰 1 行
    for _ in range(2):
        r = chat_env.client.post(post_url, json={"enabled": False})
        assert r.status_code == 200, r.text
        assert r.json() == {"ok": True, "enabled": False}
        assert chat_env.client.get(get_url).json() == {"ok": True, "enabled": False}
    assert len(_rows("memory_auto_extract", "uA")) == 1

    r = chat_env.client.post(post_url, json={"enabled": True})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "enabled": True}
    assert chat_env.client.get(get_url).json() == {"ok": True, "enabled": True}

    # 独立写限流：达到阈值后 POST 429，但 GET 与其他记忆写业务不受影响
    monkeypatch.setattr(config, "MEMORY_RATE_USER_PER_MIN", 2)
    chat_env.mem_router.reset_memory_limiter()
    assert chat_env.client.post(post_url, json={"enabled": False}).status_code == 200
    assert chat_env.client.post(post_url, json={"enabled": True}).status_code == 200
    r = chat_env.client.post(post_url, json={"enabled": False})
    assert r.status_code == 429, r.text
    assert chat_env.client.get(get_url).status_code == 200
    assert not chat_env.mem_router._memory_limiter._hits.get("uA"), (
        "开关端点不得计入其他记忆写业务限流"
    )

    # 其他记忆写端点仍可用（造一个属于 uA 的会话再刷新候选）
    conv = Conversation(
        session_id="sess-switch-isolation",
        created_at=datetime.now().isoformat(timespec="seconds"),
        profile=dict(EXTRACT_PROFILE),
    )
    conv.messages.append({"role": "user", "content": USER_TEXT})
    save_session(conv, "uA")
    r = chat_env.client.post("/api/memories/candidates",
                             json={"session_id": conv.session_id})
    assert r.status_code == 200, r.text
    assert len(r.json()["items"]) >= 3
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 六、AUTO-3：显式「你记住 / 不喜欢 / 别再安排」意图捕获
# ---------------------------------------------------------------------------


def _post_explicit_chat(env, text, session_id=None, extract=None):
    env.llm["llm"] = FakeChatLLM(extract={} if extract is None else extract)
    payload = {"text": text}
    if session_id is not None:
        payload["session_id"] = session_id
    r = env.client.post("/api/chat", json=payload)
    assert r.status_code == 200, r.text
    body = r.json()
    _assert_nine_fields(body, logged_in=True)
    return body


def _pending_for_field(cands, field):
    return [c for c in cands if c["field"] == field and c["status"] == "pending"]


def _seed_confirmed_memory(user_id, field, value, session_id="sess-seed-mem"):
    """经 US1 正式候选→确认链路写入一条 long_term_memories 记录。"""
    import app.services.long_term_memory as svc

    conv = Conversation(
        session_id=session_id,
        created_at=datetime.now().isoformat(timespec="seconds"),
        profile={field: value},
    )
    conv.messages.append({"role": "user", "content": "人多，我不爬山"})
    save_session(conv, user_id)
    items = svc.refresh_candidates({"id": user_id}, session_id)
    target = next(c for c in items if c["field"] == field)
    svc.act_on_candidate(user_id, target["id"], "confirm")


def test_explicit_dislike_creates_pending_avoid_only(chat_env, caplog):
    _assert_no_repo_db()
    caplog.clear()

    body = _post_explicit_chat(chat_env, "你记住，我不喜欢排队")
    cands = _rows("memory_candidates", "uA")
    av = _pending_for_field(cands, "avoid")
    assert len(av) == 1
    assert av[0]["value"] and json.loads(av[0]["value"]) == ["排队"]
    assert av[0]["session_id"] == body["session_id"]
    assert av[0]["evidence"] and "不喜欢排队" in av[0]["evidence"]
    assert _rows("long_term_memories") == []

    # 未确认前记忆列表接口仍为空；无额外事件/画像/日志污染
    r = chat_env.client.get("/api/memories")
    assert r.status_code == 200 and r.json()["items"] == []
    assert len(_rows("events")) == 2
    profile = json.loads(_rows("sessions")[0]["profile"])["profile"]
    assert {k: v for k, v in profile.items() if not k.startswith("_")} == body["profile"]

    log_text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "不喜欢排队" not in log_text
    assert "memory_candidates" not in log_text
    _assert_no_repo_db()


def test_explicit_avoid_merges_with_confirmed_memory_no_overwrite(chat_env, monkeypatch):
    # 「安排」会命中上游强制排行程意图；本用例只测候选合并，屏蔽上游排行程副作用
    import app.services.conversation.orchestrator as orch

    monkeypatch.setattr(orch, "_is_generate_intent", lambda _t: False)
    _seed_confirmed_memory("uA", "avoid", ["人多"])
    assert json.loads(_rows("long_term_memories", "uA")[0]["value"]) == ["人多"]

    body = _post_explicit_chat(chat_env, "你记住别再给我安排爬山了")
    cands = _rows("memory_candidates", "uA")
    av = [
        c for c in _pending_for_field(cands, "avoid")
        if c["session_id"] == body["session_id"]
    ]
    assert len(av) == 1
    vals = json.loads(av[0]["value"])
    assert vals == ["人多", "爬山"] or (set(vals) == {"人多", "爬山"} and len(vals) == 2)

    # 通过公开接口查看：kind 应为 update（与已生效记忆不同值），记忆尚未被改写
    api_cands = chat_env.client.get(
        "/api/memories/candidates", params={"session_id": body["session_id"]}
    ).json()["items"]
    av_api = _pending_for_field(api_cands, "avoid")
    assert len(av_api) == 1 and av_api[0]["kind"] == "update"
    assert json.loads(av[0]["value"]) == vals

    mem_before = chat_env.client.get("/api/memories").json()["items"]
    assert len(mem_before) == 1 and mem_before[0]["value"] == ["人多"]

    # 用户确认后才把并集写入长期记忆，旧值「人多」不丢
    cid = av_api[0]["id"]
    r = chat_env.client.post(f"/api/memories/candidates/{cid}", json={"action": "confirm"})
    assert r.status_code == 200, r.text
    assert r.json()["memory"]["value"] == ["人多", "爬山"] or set(
        r.json()["memory"]["value"]
    ) == {"人多", "爬山"}
    _assert_no_repo_db()


def test_explicit_pace_and_interest_examples(chat_env):
    b1 = _post_explicit_chat(chat_env, "你记住我喜欢紧凑的节奏")
    pace = [
        c for c in _pending_for_field(_rows("memory_candidates", "uA"), "pace")
        if c["session_id"] == b1["session_id"]
    ]
    assert len(pace) == 1 and json.loads(pace[0]["value"]) == "紧凑"

    b2 = _post_explicit_chat(chat_env, "我喜欢古建筑，你记住")
    inter = [
        c for c in _pending_for_field(_rows("memory_candidates", "uA"), "interests")
        if c["session_id"] == b2["session_id"]
    ]
    assert len(inter) == 1 and json.loads(inter[0]["value"]) == ["古建筑"]
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()


def test_ordinary_visit_intent_not_captured_explicitly(chat_env):
    import app.services.long_term_memory as svc

    assert svc._extract_explicit_from_message("我想去博物馆看看") == []

    # 上游画像为空 → 显式层不触发，零候选
    _post_explicit_chat(chat_env, "我想去博物馆看看", extract={})
    assert _rows("memory_candidates", "uA") == []

    # 上游画像有值 → 仍走原 refresh_candidates 逻辑（与显式层无冲突）
    _post_explicit_chat(chat_env, "我想去博物馆看看", extract={"interests": ["博物馆"]})
    cands = _rows("memory_candidates", "uA")
    assert len(cands) == 1
    assert cands[0]["field"] == "interests"
    assert json.loads(cands[0]["value"]) == ["博物馆"]
    _assert_no_repo_db()


def test_explicit_sensitive_digit_and_overlong_targets_skipped(chat_env):
    bad_texts = [
        "你记住，我不喜欢身份证",
        "你记住，我不喜欢银行卡",
        "你记住，我不喜欢12345678901",
        "你记住，别排号" + "排" * 62,
        "千万不要" + "挤" * 61,
    ]
    sids = []
    for text in bad_texts:
        body = _post_explicit_chat(chat_env, text)
        sids.append(body["session_id"])

    cands = _rows("memory_candidates", "uA")
    bad_cands = [c for c in cands if c["session_id"] in sids]
    assert bad_cands == [], f"敏感/超长/长数字目标不得生成候选: {bad_cands}"
    raw_all = json.dumps(_rows("memory_candidates"), ensure_ascii=False)
    for token in ("身份证", "银行卡", "12345678901"):
        assert token not in raw_all
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()


def test_explicit_respects_switch_limiter_and_anonymous(chat_env, monkeypatch):
    import app.services.long_term_memory as memory_svc

    real_fn = memory_svc.refresh_explicit_memory_intents
    calls = []

    def _spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real_fn(*args, **kwargs)

    monkeypatch.setattr(memory_svc, "refresh_explicit_memory_intents", _spy)

    # 1) 用户开关关闭 → 显式意图函数完全不执行
    r = chat_env.client.post("/api/memories/auto-extract", json={"enabled": False})
    assert r.status_code == 200
    _post_explicit_chat(chat_env, "你记住，我不喜欢排队")
    assert calls == []
    assert _rows("memory_candidates", "uA") == []

    # 2) 开关开启但限流配额为 1 → 第一次执行、第二次被拦但对话仍 200
    r = chat_env.client.post("/api/memories/auto-extract", json={"enabled": True})
    assert r.status_code == 200
    monkeypatch.setattr(config, "MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN", 1)
    chat_env.chat_router.reset_memory_auto_extract_limiter()

    b1 = _post_explicit_chat(chat_env, "你记住，我不喜欢排队")
    assert len(calls) == 1
    _post_explicit_chat(chat_env, "你记住，我不喜欢爬山")
    assert len(calls) == 1
    all_uA = _rows("memory_candidates", "uA")
    assert all(c["session_id"] == b1["session_id"] for c in all_uA)

    # 3) 匿名对话 → 显式意图函数完全不执行
    _logout()
    chat_env.llm["llm"] = FakeChatLLM(extract={})
    r = chat_env.client.post("/api/chat", json={"text": "你记住，我不喜欢晒太阳"})
    assert r.status_code == 200 and r.json()["logged_in"] is False
    assert len(calls) == 1
    assert _rows("memory_candidates", None) == _rows("memory_candidates", "uA")
    _assert_no_repo_db()


def test_explicit_rejected_same_value_not_revived(chat_env):
    body1 = _post_explicit_chat(chat_env, "你记住，我不喜欢排队")
    sid = body1["session_id"]
    av = _pending_for_field(_rows("memory_candidates", "uA"), "avoid")
    assert len(av) == 1 and json.loads(av[0]["value"]) == ["排队"]
    cid = av[0]["id"]

    # 拒绝该候选
    r = chat_env.client.post(f"/api/memories/candidates/{cid}", json={"action": "reject"})
    assert r.status_code == 200, r.text
    assert r.json()["candidate"]["status"] == "rejected"
    rejected_at = r.json()["candidate"]["decided_at"]
    assert rejected_at

    # 同一会话重提同值 → 仍保持 rejected，不复活为 pending，decided_at 不变
    body2 = _post_explicit_chat(chat_env, "你记住，我不喜欢排队", session_id=sid)
    assert body2["session_id"] == sid
    row = next(c for c in _rows("memory_candidates", "uA") if c["id"] == cid)
    assert row["status"] == "rejected"
    assert row["decided_at"] == rejected_at
    assert json.loads(row["value"]) == ["排队"]
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()


# ---------------------------------------------------------------------------
# 七、终验边界修复回归：同字段画像项合并防覆盖 + 「少」字极性收窄
# ---------------------------------------------------------------------------


def test_explicit_merge_preserves_profile_field_items(chat_env, monkeypatch):
    """上游画像含 avoid=["人多"]，显式说「别安排爬山」→ 候选保序包含两者不丢项。"""
    import app.services.conversation.orchestrator as orch

    monkeypatch.setattr(orch, "_is_generate_intent", lambda _t: False)

    body = _post_explicit_chat(
        chat_env, "你记住别安排爬山了", extract={"avoid": ["人多"]}
    )
    cands = _rows("memory_candidates", "uA")
    assert len(cands) == 1
    row = cands[0]
    assert row["field"] == "avoid" and row["status"] == "pending"
    assert row["session_id"] == body["session_id"]
    vals = json.loads(row["value"])
    assert vals == ["人多", "爬山"] or (
        set(vals) == {"人多", "爬山"} and len(vals) == 2
    )
    assert row["evidence"]
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()


def test_explicit_renshao_not_misclassified_as_avoid(chat_env):
    """「人少」非否定信号：归 interests 且不误删「少」字；真否定仍归 avoid。"""
    import app.services.long_term_memory as svc

    items = svc._extract_explicit_from_message("你记住我喜欢人少的时候逛公园")
    assert len(items) == 1
    assert items[0]["field"] == "interests"
    assert items[0]["value"] == "人少的时候逛公园"

    body = _post_explicit_chat(chat_env, "你记住我喜欢人少的时候逛公园")
    cands = _rows("memory_candidates", "uA")
    assert len(cands) == 1
    assert cands[0]["field"] == "interests" and cands[0]["status"] == "pending"
    assert cands[0]["session_id"] == body["session_id"]
    assert json.loads(cands[0]["value"]) == ["人少的时候逛公园"]
    assert _pending_for_field(cands, "avoid") == []

    # 真否定与「少安排」强否定仍归 avoid，回归不破
    neg = svc._extract_explicit_from_message("你记住，我不喜欢排队")
    assert len(neg) == 1 and neg[0]["field"] == "avoid" and neg[0]["value"] == "排队"
    less = svc._extract_explicit_from_message("你记住少安排排队")
    assert len(less) == 1 and less[0]["field"] == "avoid" and less[0]["value"] == "排队"
    assert _rows("long_term_memories") == []
    _assert_no_repo_db()
