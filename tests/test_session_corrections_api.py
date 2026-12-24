"""会话纠正写端点 `POST /api/session/{sid}/corrections` —— 005 T012/T013

覆盖 contracts K2/K3/K5/K6、data-model §3/§4/§5：

  - 匿名内存会话 200 且不触库；登录属主 200；跨用户/无归属/过期/不存在 →
    404 且状态码与响应体一致（防探测）；
  - 400/422 整批原子零写入；
  - 429 限流；零 LLM 调用、不追加 messages/tool_calls、不触发行程生成；
  - 写后 `GET /api/session/{sid}/known-info` 与响应 `known_info` 一致；
  - `POST /api/chat` 与旧 `GET /api/session/{sid}` 字段不变。

零真实 LLM、零网络、零真实 `data/wtt.db`（库走 conftest 临时库）。
"""
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

import app.core.db as db_module
from app.main import app
from app.services.conversation import Conversation
from app.services.conversation import store as convo_store
from app.services.conversation import corrections as corr


@pytest.fixture(autouse=True)
def _clean_anon():
    import app.routers.session_profile as sp

    convo_store._ANON_SESSIONS.clear()
    sp._anon_limiter._hits.clear()
    sp._user_limiter._hits.clear()
    yield
    convo_store._ANON_SESSIONS.clear()
    sp._anon_limiter._hits.clear()
    sp._user_limiter._hits.clear()


@pytest.fixture()
def client(tmp_db):
    with TestClient(app) as c:
        yield c


def _register(client, email, password="{{SECRET_k2p9wv7x}}"):
    r = client.post("/api/auth/register",
                    json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return email, r.json()["user"]


def _login(client, email, password="{{SECRET_k2p9wv7x}}"):
    r = client.post("/api/auth/login",
                    json={"email": email, "password": password})
    assert r.status_code == 200, r.text


def _insert_db_session(sid, user_id, profile=None, turn=3, ready=True):
    payload = json.dumps({
        "profile": profile if profile is not None else {
            "destination": "西安", "primary": "美食/感官", "hours": 8,
            "companions": "父母", "must_see": ["宽窄巷子", "大熊猫基地"],
            "_turns": 3},
        "messages": [{"role": "user", "content": "想去西安"}],
        "turn": turn,
        "ready": ready,
    }, ensure_ascii=False)
    conn = sqlite3.connect(db_module.DB_PATH)
    conn.execute(
        "INSERT INTO sessions (id,user_id,created_at,turn_count,profile,"
        "motivations,itinerary) VALUES (?,?,?,?,?,?,?)",
        (sid, user_id, "2026-12-25T10:00:00", turn, payload, "{}", "{}"))
    conn.commit()
    conn.close()


def _count_db_sessions():
    conn = sqlite3.connect(db_module.DB_PATH)
    n = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    conn.close()
    return n


def _seed_anon(sid="ses_anon_corr"):
    convo_store._anon_put(Conversation(
        session_id=sid,
        profile={"destination": "西安", "primary": "美食/感官", "hours": 8,
                 "companions": "父母", "must_see": ["宽窄巷子", "大熊猫基地"],
                 "_turns": 3, "_delegated_to": {"name": "平台助手"}},
        messages=[{"role": "user", "content": "想去西安"}],
        turn=3, ready=True))
    return sid


class _ForbiddenLLM:
    """任何模型调用都算失败 —— 纠正端点必须零 LLM。"""

    def __init__(self):
        self.calls = 0

    def json_chat(self, *a, **kw):
        self.calls += 1
        raise AssertionError("纠正端点不得调用模型")

    def chat_raw(self, *a, **kw):
        self.calls += 1
        raise AssertionError("纠正端点不得调用模型")


@pytest.fixture()
def no_llm(monkeypatch):
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod

    fake = _ForbiddenLLM()
    monkeypatch.setattr(llm_mod, "LLM", lambda: fake)
    monkeypatch.setattr(orch, "LLM", lambda: fake)
    return fake


# ── 匿名内存会话 ──

def test_anon_correction_returns_result_and_never_touches_db(client, no_llm):
    """匿名：200 + CorrectionResult，仅内存更新、不落库。"""
    sid = _seed_anon()
    assert _count_db_sessions() == 0
    body = {
        "session_id": sid,
        "corrections": [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
        ],
    }
    r = client.post(f"/api/session/{sid}/corrections", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert set(out) == {"ok", "session_id", "profile", "summary", "ready",
                        "turn", "known_info", "applied"}
    assert out["ok"] is True
    assert out["session_id"] == sid
    assert out["turn"] == 3
    assert out["profile"]["destination"] == "成都"
    assert out["profile"]["must_see"] == ["大熊猫基地"]
    assert "_turns" not in out["profile"]
    assert out["applied"] == [
        {"field": "destination", "op": "replace", "ok": True},
        {"field": "must_see", "op": "remove_value", "ok": True},
    ]
    assert _count_db_sessions() == 0, "匿名纠正不得落库"
    conv = convo_store._anon_get(sid)
    assert conv.profile["destination"] == "成都"
    assert conv.messages == [{"role": "user", "content": "想去西安"}]
    assert conv.tool_calls == []
    assert no_llm.calls == 0


def test_correction_known_info_matches_get_endpoint(client, no_llm):
    """写后 `GET .../known-info` 与纠正响应 `known_info` 一致。"""
    sid = _seed_anon()
    r = client.post(f"/api/session/{sid}/corrections", json={
        "corrections": [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "companions", "op": "clear"},
        ]})
    assert r.status_code == 200, r.text
    g = client.get(f"/api/session/{sid}/known-info")
    assert g.status_code == 200, g.text
    assert g.json() == r.json()["known_info"]


def test_anon_expired_session_rejected(client, no_llm):
    """匿名 TTL 过期 → 404 且不写库。"""
    sid = "ses_expired_corr"
    conv = Conversation(session_id=sid, profile={"destination": "西安"})
    convo_store._anon_put(conv)
    convo_store._ANON_SESSIONS[sid] = (
        conv, time.time() - convo_store.ANON_TTL - 60)
    r = client.post(f"/api/session/{sid}/corrections", json={
        "corrections": [{"field": "destination", "op": "replace",
                         "value": "成都"}]})
    assert r.status_code in (403, 404), r.status_code
    assert _count_db_sessions() == 0


# ── 登录属主 ──

def test_owner_login_correction_persists_to_db(client, no_llm):
    """登录属主：200 + 按 user_id 落库，GET known-info 一致。"""
    _, user = _register(client, "owner@test.com")
    _insert_db_session("ses_db_owner", user["id"])
    r = client.post("/api/session/ses_db_owner/corrections", json={
        "corrections": [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "hours", "op": "clear"},
        ]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["profile"]["destination"] == "成都"
    assert "hours" not in out["profile"]
    g = client.get("/api/session/ses_db_owner/known-info")
    assert g.status_code == 200
    assert g.json() == out["known_info"]
    assert no_llm.calls == 0


# ── 跨用户 / 无归属 ──

def test_cross_user_and_missing_are_indistinguishable(client, no_llm):
    """跨用户与不存在 → 同为 404 且同响应体（防探测、零写入）。"""
    _, user_a = _register(client, "a@test.com")
    _insert_db_session("ses_db_cross", user_a["id"])
    _register(client, "b@test.com")
    _login(client, "b@test.com")
    body = {"corrections": [{"field": "destination", "op": "replace",
                              "value": "成都"}]}
    r_cross = client.post("/api/session/ses_db_cross/corrections", json=body)
    r_missing = client.post("/api/session/ses_no_such/corrections", json=body)
    assert r_cross.status_code == r_missing.status_code
    assert r_cross.status_code in (403, 404)
    assert r_cross.json() == r_missing.json()
    assert no_llm.calls == 0


def test_anon_cannot_write_persisted_session(client, no_llm):
    """匿名不得把库持久化会话当匿名内存写。"""
    _, user_a = _register(client, "anon_guard@test.com")
    _insert_db_session("ses_db_anon_guard", user_a["id"])
    client.post("/api/auth/logout")   # 回到匿名态
    r = client.post("/api/session/ses_db_anon_guard/corrections", json={
        "corrections": [{"field": "destination", "op": "replace",
                         "value": "成都"}]})
    assert r.status_code in (403, 404)
    assert _count_db_sessions() == 1
    assert convo_store._anon_get("ses_db_anon_guard") is None


def test_login_cannot_write_anon_memory_session(client, no_llm):
    """登录用户不得把匿名内存会话当自己的持久化会话写。"""
    _seed_anon("ses_anon_guard")
    _register(client, "login_guard@test.com")
    r = client.post("/api/session/ses_anon_guard/corrections", json={
        "corrections": [{"field": "destination", "op": "replace",
                         "value": "成都"}]})
    assert r.status_code in (403, 404)
    assert convo_store._anon_get("ses_anon_guard").profile["destination"] == "西安"


# ── 400/422 校验与原子性 ──

@pytest.mark.parametrize("body, expect_status", [
    ({"session_id": "wrong_sid", "corrections": [
        {"field": "destination", "op": "replace", "value": "成都"}]}, 400),
    ({"corrections": []}, 400),
    ({"corrections": [
        {"field": "summary", "op": "replace", "value": "x"}]}, 422),
    ({"corrections": [
        {"field": "_turns", "op": "replace", "value": 9}]}, 422),
    ({"corrections": [
        {"field": "must_see_remove", "op": "replace", "value": ["x"]}]}, 422),
    ({"corrections": [
        {"field": "primary", "op": "replace", "value": "随便"}]}, 422),
    ({"corrections": [
        {"field": "hours", "op": "replace", "value": 99}]}, 422),
    ({"corrections": [
        {"field": "destination", "op": "add", "value": "成都"}]}, 422),
])
def test_invalid_requests_return_readable_error_and_write_nothing(
        client, no_llm, body, expect_status):
    """非法批次 → 400/422 可读 detail，整批零写入。"""
    sid = _seed_anon("ses_invalid_corr")
    if "session_id" in body:
        r = client.post(f"/api/session/{sid}/corrections", json=body)
    else:
        r = client.post(f"/api/session/{sid}/corrections", json=body)
    assert r.status_code == expect_status, r.text
    out = r.json()
    assert out["ok"] is False
    assert out["detail"]
    assert "applied" not in out
    assert convo_store._anon_get(sid).profile["destination"] == "西安"


def test_batch_atomicity_in_http(client, no_llm):
    """一批里前合法后非法 → 整批不写。"""
    sid = _seed_anon("ses_atomic_corr")
    r = client.post(f"/api/session/{sid}/corrections", json={
        "corrections": [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "hours", "op": "replace", "value": 99},
        ]})
    assert r.status_code == 422, r.text
    assert convo_store._anon_get(sid).profile["destination"] == "西安"
    assert no_llm.calls == 0


def test_client_user_id_never_trusted(client, no_llm):
    """客户端传入 user_id 不采信；归属由 cookie 决定。"""
    _, user_a = _register(client, "trust_a@test.com")
    _insert_db_session("ses_db_trust", user_a["id"])
    _register(client, "trust_b@test.com")
    _login(client, "trust_b@test.com")
    r = client.post("/api/session/ses_db_trust/corrections", json={
        "user_id": user_a["id"],
        "corrections": [{"field": "destination", "op": "replace",
                         "value": "成都"}]})
    assert r.status_code in (403, 404)


# ── 限流 ──

def test_rate_limit_returns_429(monkeypatch, tmp_db):
    """超限 → 429，且不写入。"""
    import app.core.ratelimit as rl
    import app.routers.session_profile as sp

    monkeypatch.setattr(sp, "_anon_limiter", rl.SlidingWindowLimiter(1, 60))
    with TestClient(app) as c:
        sid = _seed_anon("ses_rate_corr")
        body = {"corrections": [{"field": "destination", "op": "replace",
                                 "value": "成都"}]}
        r1 = c.post(f"/api/session/{sid}/corrections", json=body)
        assert r1.status_code == 200, r1.text
        r2 = c.post(f"/api/session/{sid}/corrections", json=body)
        assert r2.status_code == 429, r2.text


# ── 既有契约不变 ──

def test_legacy_get_session_response_unchanged(client, no_llm):
    """旧 `GET /api/session/{sid}` 字段集不变。"""
    sid = _seed_anon("ses_legacy_corr")
    r = client.get(f"/api/session/{sid}")
    assert r.status_code == 200
    assert set(r.json()) == {"session_id", "messages", "profile", "summary",
                             "turn", "ready"}


def test_openapi_contains_post_endpoint(client, no_llm):
    """OpenAPI 里存在 POST 纠正端点。"""
    spec = app.openapi()
    path = "/api/session/{sid}/corrections"
    assert path in spec["paths"]
    assert "post" in spec["paths"][path]


# ── T015：纠正 → 再跑一轮 /api/chat（假模型），旧值不复活 ──

def test_corrections_then_chat_does_not_resurrect_old_values(client,
                                                             monkeypatch,
                                                             tmp_db):
    """纠正后下一轮对话的引导/推荐读新画像，被撤回旧值不复活，/api/chat 契约不变。"""
    import sqlite3

    from app.services import cities as cities_svc
    from app.services import itinerary_flow
    from app.services.conversation.guidance import build_guidance_decision
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod

    # 北京 3 条 / 成都 2 条：旧目的地「西安」不支持 → 推荐回落北京；
    # 纠正为「成都」后 → 推荐解析到成都。
    conn = sqlite3.connect(db_module.DB_PATH)
    rows = [
        (1, "故宫博物院", "北京"), (2, "天坛公园", "北京"),
        (3, "景山公园", "北京"), (4, "武侯祠", "成都"),
        (5, "杜甫草堂", "成都"),
    ]
    for i, name, city in rows:
        conn.execute(
            "INSERT INTO attractions (id,name,city,level,district,lon,lat,"
            "ticket_free) VALUES (?,?,?,?,?,?,?,1)",
            (i, name, city, "5A", "东城区", 104.0 + i, 30.0 + i))
    conn.commit()
    conn.close()
    cities_svc.invalidate()

    sid = _seed_anon("ses_resurrect")
    seeded = convo_store._anon_get(sid)
    seeded.profile["destination"] = "西安"
    seeded.profile["summary"] = "想去西安，和父母一起逛宽窄巷子"
    assert seeded.itinerary == {}

    r = client.post(f"/api/session/{sid}/corrections", json={
        "corrections": [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "companions", "op": "replace", "value": "朋友"},
            {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
            {"field": "hours", "op": "clear"},
        ]})
    assert r.status_code == 200, r.text
    assert seeded.itinerary == {}, "纠正端点不得生成行程"

    # 派生 summary 已失效清理：纠正响应 profile / known_info 不含旧概括
    assert "summary" not in r.json()["profile"]
    assert "summary" not in convo_store._anon_get(sid).profile
    ki_groups = r.json()["known_info"]["groups"]
    assert all(g["field"] != "summary" for g in ki_groups)
    for g in ki_groups:
        vals = g["value"] if isinstance(g["value"], list) else [g["value"]]
        for v in vals:
            for old in ("西安", "父母", "宽窄巷子"):
                assert old not in str(v), f"known_info 分组残留旧值 {old}"
    for old in ("西安", "父母", "宽窄巷子"):
        assert old not in r.json()["summary"], f"顶层 summary 残留 {old}"

    # 推荐层读新画像
    profile = itinerary_flow.load_profile(sid, None)
    assert profile["destination"] == "成都"
    assert profile["companions"] == "朋友"
    assert "hours" not in profile
    assert "宽窄巷子" not in (profile.get("must_see") or [])
    assert itinerary_flow._resolve_plan_city(profile) == "成都"
    cand_names = {c[0] for c in itinerary_flow.build_candidates(profile)}
    assert cand_names == {"武侯祠", "杜甫草堂"}
    assert "故宫博物院" not in cand_names

    class FakeLLM:
        def __init__(self):
            self.calls = 0
            self.prompts = []

        def json_chat(self, messages, temperature=0.0):
            self.calls += 1
            self.prompts.append(messages)
            return {}   # 模型不抽取任何新画像

        def chat_raw(self, messages, temperature=0.3, model=None,
                     tools=None, tool_choice="auto"):
            self.calls += 1
            self.prompts.append(messages)

            class Msg:
                content = "好的，按成都和朋友来安排。"
                tool_calls = None

            return Msg()

    fake = FakeLLM()
    monkeypatch.setattr(llm_mod, "LLM", lambda: fake)
    monkeypatch.setattr(orch, "LLM", lambda: fake)

    chat = client.post("/api/chat", json={"session_id": sid,
                                          "text": "继续聊聊"})
    assert chat.status_code == 200, chat.text
    body = chat.json()
    assert body["session_id"] == sid
    # /api/chat 响应字段不变（本轮无工具分支）
    assert set(body) == {"session_id", "reply", "profile", "summary", "turn",
                         "ready", "tool_calls", "logged_in", "delegated_to"}
    assert body["profile"]["destination"] == "成都"
    assert body["profile"]["companions"] == "朋友"
    assert "hours" not in body["profile"]
    assert "宽窄巷子" not in (body["profile"].get("must_see") or [])
    # 旧派生 profile["summary"] 不得在后续 /api/chat 复活
    assert ("summary" not in body["profile"]
            or ("想去西安" not in body["profile"]["summary"]))
    assert fake.calls == 2

    conv = convo_store._anon_get(sid)
    # 旧值不得留在画像、响应画像/摘要或引导/推荐视图中
    # （对话历史 messages 里原始用户发言属事实记录，不算画像复活）
    from app.services.conversation import build_known_info_view, profile_summary

    surfaces = [
        json.dumps(conv.profile, ensure_ascii=False),
        json.dumps(body["profile"], ensure_ascii=False),
        body["summary"],
        profile_summary(conv.profile),
        json.dumps(build_known_info_view(conv.profile, conv.turn,
                                         conv.ready), ensure_ascii=False),
    ]
    for surface in surfaces:
        for old in ("西安", "父母", "宽窄巷子"):
            assert old not in surface, f"旧值 {old} 复活：{surface[:120]}"
    prompts_blob = json.dumps(fake.prompts, ensure_ascii=False)
    assert "成都" in prompts_blob and "朋友" in prompts_blob

    # 引导层读新画像（hours 已清 → 仍报 no_hours；目的地不再开放）
    decision = build_guidance_decision(conv.profile, conv.turn, "", conv.ready)
    assert decision is not None
    assert decision.destination_open is False
    assert "no_primary" not in decision.reason_codes
    assert "no_hours" in decision.reason_codes


# ── 阻塞 1 HTTP 级：非法类型 / NaN·Infinity 字面量 → 400/422，绝不 500 ──

@pytest.mark.parametrize("raw_op", ['[]', '{}', '123', 'null', 'NaN', '"delete"'])
def test_http_non_string_or_unknown_op_returns_422(client, no_llm, raw_op):
    """HTTP op 传数组/对象/数字/null/NaN 字面量 → 400/422，画像零变化。"""
    sid = _seed_anon("ses_http_op")
    snapshot = dict(convo_store._anon_get(sid).profile)
    raw = ('{"corrections":[{"field":"destination","op":%s,"value":"成都"}]}'
           % raw_op)
    r = client.post(f"/api/session/{sid}/corrections", content=raw,
                    headers={"Content-Type": "application/json"})
    assert r.status_code in (400, 422), f"{r.status_code}: {r.text[:200]}"
    assert "applied" not in r.json()
    assert convo_store._anon_get(sid).profile == snapshot


@pytest.mark.parametrize("raw_field", ['[]', '{}', '123', 'null'])
def test_http_unhashable_or_non_str_field_returns_422(client, no_llm, raw_field):
    """HTTP field 传非 hashable / 非字符串 → 400/422。"""
    sid = _seed_anon("ses_http_field")
    snapshot = dict(convo_store._anon_get(sid).profile)
    raw = ('{"corrections":[{"field":%s,"op":"replace","value":"成都"}]}'
           % raw_field)
    r = client.post(f"/api/session/{sid}/corrections", content=raw,
                    headers={"Content-Type": "application/json"})
    assert r.status_code in (400, 422), r.text[:200]
    assert "applied" not in r.json()
    assert convo_store._anon_get(sid).profile == snapshot


@pytest.mark.parametrize("field, raw_value", [
    ("hours", "NaN"),
    ("hours", "Infinity"),
    ("hours", "-Infinity"),
    ("primary_intensity", "NaN"),
    ("primary_intensity", "Infinity"),
    ("destination", '{"a": 1}'),
    ("hours", '[8]'),
])
def test_http_nan_inf_and_bad_value_types_return_422(client, no_llm, field,
                                                      raw_value):
    """HTTP body 含 NaN / ±Infinity 字面量或异常 JSON 类型 → 400/422。"""
    sid = _seed_anon("ses_http_nan")
    snapshot = dict(convo_store._anon_get(sid).profile)
    raw = ('{"corrections":[{"field":"%s","op":"replace","value":%s}]}'
           % (field, raw_value))
    r = client.post(f"/api/session/{sid}/corrections", content=raw,
                    headers={"Content-Type": "application/json"})
    assert r.status_code in (400, 422), f"{r.status_code}: {r.text[:200]}"
    assert "applied" not in r.json()
    assert convo_store._anon_get(sid).profile == snapshot
    assert no_llm.calls == 0


def test_http_summary_rejected_client_write(client, no_llm):
    """客户端 POST 直写 summary → 422，原 summary 保持不变。"""
    sid = _seed_anon("ses_http_summary")
    conv = convo_store._anon_get(sid)
    conv.profile["summary"] = "原概括"
    r = client.post(f"/api/session/{sid}/corrections", json={
        "corrections": [{"field": "summary", "op": "replace", "value": "伪造"}]})
    assert r.status_code == 422
    assert "applied" not in r.json()
    assert conv.profile["summary"] == "原概括"


# ── 非阻塞加固：匿名 HTTP 层爆炸桩锁死「不触库」 ──

def test_anon_http_correction_never_touches_store_db(client, no_llm,
                                                     monkeypatch):
    """匿名 POST 全程不调用 store.connect（爆炸桩一旦触发即测试失败）。"""
    sid = _seed_anon("ses_anon_no_db_http")
    _count_db_sessions()  # 先确认库存在，随后封死 store.connect

    def _boom(*a, **kw):
        raise AssertionError("匿名纠正路径不得触库")

    monkeypatch.setattr(convo_store, "connect", _boom)
    r = client.post(f"/api/session/{sid}/corrections", json={
        "corrections": [{"field": "destination", "op": "replace",
                         "value": "成都"}]})
    assert r.status_code == 200, r.text
    assert convo_store._anon_get(sid).profile["destination"] == "成都"
    assert no_llm.calls == 0

