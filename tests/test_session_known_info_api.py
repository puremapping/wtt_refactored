"""只读清单端点 `GET /api/session/{sid}/known-info` —— 005 T007/T008

覆盖 contracts K1/K4/K5、data-model §2/§4、research R3/R4：

  - 匿名内存会话 → 200，返回 KnownInfoView；
  - 登录用户自己的持久化会话 → 200；
  - 跨用户 / 无归属 / 过期 / 不存在 → 403/404（统一模糊，不区分）；
  - 响应不含 messages / 内部字段 / 密钥；
  - **零 LLM 调用**（LLM 桩被调用即失败）；
  - 既有 `POST /api/chat` 与旧 `GET /api/session/{sid}` 字段不变。

零真实 LLM、零网络、零真实 `data/wtt.db`（库走 conftest 临时库）。
"""
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

import app.core.db as db_module
from app.services.conversation import Conversation
from app.services.conversation import store as convo_store


PROFILE = {"destination": "成都", "primary": "美食/感官", "hours": 8,
           "companions": "父母", "must_see": ["大熊猫基地"]}


@pytest.fixture(autouse=True)
def _clean_anon():
    convo_store._ANON_SESSIONS.clear()
    yield
    convo_store._ANON_SESSIONS.clear()


@pytest.fixture()
def client(tmp_db):
    with TestClient(app) as c:
        yield c


from app.main import app  # noqa: E402  （须在 conftest 注入环境变量之后 import）


def _register(client, email=None, password="Test-pass-123"):
    email = email or f"{email or ''}user-{abs(hash(email))}@test.com"
    r = client.post("/api/auth/register",
                    json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return email, r.json()["user"]


def _login(client, email, password="Test-pass-123"):
    r = client.post("/api/auth/login",
                    json={"email": email, "password": password})
    assert r.status_code == 200, r.text


def _insert_db_session(sid, user_id, profile=None, turn=3, ready=True):
    payload = json.dumps({
        "profile": profile if profile is not None else dict(PROFILE),
        "messages": [{"role": "user", "content": "想去成都吃火锅"}],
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


def _seed_anon_session(sid="ses_anon_kv"):
    convo_store._anon_put(Conversation(
        session_id=sid, profile=dict(PROFILE), turn=3, ready=True,
        messages=[{"role": "user", "content": "想去成都"}]))
    return sid


class _ForbiddenLLM:
    """任何模型调用都算失败 —— 本端点必须零 LLM。"""

    def __init__(self):
        self.calls = 0

    def json_chat(self, *a, **kw):
        self.calls += 1
        raise AssertionError("清单端点不得调用模型")

    def chat_raw(self, *a, **kw):
        self.calls += 1
        raise AssertionError("清单端点不得调用模型")


@pytest.fixture()
def no_llm(monkeypatch):
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod

    fake = _ForbiddenLLM()
    monkeypatch.setattr(llm_mod, "LLM", lambda: fake)
    monkeypatch.setattr(orch, "LLM", lambda: fake)
    return fake


# ── 匿名 ──

def test_anon_session_returns_known_info(client, no_llm):
    """匿名内存会话 → 200 + KnownInfoView。"""
    sid = _seed_anon_session()
    r = client.get(f"/api/session/{sid}/known-info")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["empty"] is False
    assert body["ready"] is True
    assert body["turn"] == 3
    fields = {g["field"]: g for g in body["groups"]}
    assert fields["destination"]["value"] == "成都"
    assert fields["destination"]["kind"] == "scalar"
    assert fields["must_see"]["kind"] == "list"
    assert fields["must_see"]["list_field"] is True
    # I3-C：既有四字段已齐；仅 origin 作为非阻塞缺口出现
    assert {m["field"]: m["blocking_ready"] for m in body["missing"]} == {
        "origin": False}
    assert no_llm.calls == 0


def test_anon_missing_session_is_403_or_404(client, no_llm):
    """匿名内存未命中 → 403/404（统一模糊）。"""
    r = client.get("/api/session/ses_nope/known-info")
    assert r.status_code in (403, 404), r.status_code
    assert no_llm.calls == 0


def test_anon_expired_session_is_403_or_404(client, no_llm):
    """匿名过期（超 TTL）→ 403/404。"""
    sid = "ses_expired"
    conv = Conversation(session_id=sid, profile=dict(PROFILE), turn=2)
    convo_store._anon_put(conv)
    convo_store._ANON_SESSIONS[sid] = (conv, time.time() - convo_store.ANON_TTL - 60)
    r = client.get(f"/api/session/{sid}/known-info")
    assert r.status_code in (403, 404), r.status_code


def test_anon_cannot_read_persisted_session(client, no_llm):
    """匿名不得读库里的持久化会话（不触库路径）。"""
    _insert_db_session("ses_db_anon", "u_owner")
    r = client.get("/api/session/ses_db_anon/known-info")
    assert r.status_code in (403, 404), r.status_code


# ── 登录 ──

def test_owner_login_returns_known_info(client, no_llm):
    """登录且属主 → 200。"""
    email, user = _register(client, "owner@test.com")
    _insert_db_session("ses_db_owner", user["id"])
    r = client.get("/api/session/ses_db_owner/known-info")
    assert r.status_code == 200, r.text
    body = r.json()
    assert {g["field"] for g in body["groups"]} >= {"destination", "primary"}
    assert no_llm.calls == 0


def test_cross_user_is_403_or_404(client, no_llm):
    """跨用户 → 403/404（不泄露会话是否存在）。"""
    email_a, user_a = _register(client, "a@test.com")
    _insert_db_session("ses_db_cross", user_a["id"])
    _register(client, "b@test.com")
    _login(client, "b@test.com")
    r = client.get("/api/session/ses_db_cross/known-info")
    assert r.status_code in (403, 404), r.status_code
    assert no_llm.calls == 0


def test_missing_db_session_is_403_or_404(client, no_llm):
    """不存在 → 403/404。"""
    _register(client, "c@test.com")
    r = client.get("/api/session/ses_absent/known-info")
    assert r.status_code in (403, 404), r.status_code


def test_cross_user_and_missing_are_indistinguishable(client, no_llm):
    """跨用户与不存在返回同一种状态码（防探测）。"""
    email_a, user_a = _register(client, "d@test.com")
    _insert_db_session("ses_db_probe", user_a["id"])
    _register(client, "e@test.com")
    _login(client, "e@test.com")
    r_cross = client.get("/api/session/ses_db_probe/known-info")
    r_missing = client.get("/api/session/ses_no_such/known-info")
    assert r_cross.status_code == r_missing.status_code
    assert r_cross.json() == r_missing.json()


# ── 响应最小暴露 ──

def test_response_has_no_messages_or_internal_fields(client, no_llm):
    """响应不含 messages / 内部字段 / 策略决策。"""
    sid = _seed_anon_session("ses_min_expose")
    conv = convo_store._anon_get(sid)
    conv.profile["_turns"] = 3
    conv.profile["_delegated_to"] = {"name": "文旅局"}
    conv.profile["guidance"] = {"action": "offer_scene_options"}
    conv.profile["strategy_mode"] = "guided"
    conv.profile["api_key"] = "sk-secret"

    r = client.get(f"/api/session/{sid}/known-info")
    assert r.status_code == 200, r.text
    blob = r.text
    for banned in ("messages", "_turns", "_delegated_to", "guidance",
                   "strategy_mode", "api_key", "sk-secret"):
        assert banned not in blob, f"泄露 {banned}"
    body = r.json()
    assert set(body) == {"empty", "ready", "turn", "groups", "missing"}
    for g in body["groups"]:
        assert set(g) == {"field", "label", "kind", "value", "editable",
                          "list_field"}
    for m in body["missing"]:
        assert set(m) == {"field", "label", "priority", "blocking_ready"}


def test_empty_profile_returns_empty_state(client, no_llm):
    """空画像 → empty=True + 缺口齐全。"""
    convo_store._anon_put(Conversation(session_id="ses_empty_kv",
                                       profile={}, turn=0, ready=False))
    r = client.get("/api/session/ses_empty_kv/known-info")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["empty"] is True
    assert body["groups"] == []
    assert {m["field"] for m in body["missing"]} == {
        "primary", "destination", "hours", "companions", "origin"}


# ── 既有契约不变 ──

def test_legacy_get_session_response_unchanged(client, no_llm):
    """旧 `GET /api/session/{sid}` 的字段集不变。"""
    sid = _seed_anon_session("ses_legacy")
    r = client.get(f"/api/session/{sid}")
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"session_id", "messages", "profile", "summary",
                             "turn", "ready"}


def test_chat_response_fields_unchanged(client, no_llm, monkeypatch):
    """`POST /api/chat` 的响应字段集不变（004 C1/C9 保持）。"""
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod

    class FakeLLM:
        def json_chat(self, messages, temperature=0.0):
            return {}

        def chat_raw(self, messages, temperature=0.3, model=None, tools=None,
                     tool_choice="auto"):
            class Msg:
                content = "好的"
                tool_calls = None

            return Msg()

    fake = FakeLLM()
    monkeypatch.setattr(llm_mod, "LLM", lambda: fake)
    monkeypatch.setattr(orch, "LLM", lambda: fake)

    r = client.post("/api/chat", json={"text": "想去成都吃火锅"})
    assert r.status_code == 200, r.text
    body = r.json()
    # 无工具分支的一轮 /api/chat 精确字段集（004 C1/C9 冻结）
    assert set(body) == {"session_id", "reply", "profile", "summary", "turn",
                         "ready", "tool_calls", "logged_in", "delegated_to"}
    # 工具分支可选字段（itinerary/action/action_error/proposal）本轮不得出现
    assert not (set(body) & {"itinerary", "action", "action_error", "proposal"})
    assert "known_info" not in body, "本轮不在 /api/chat 追加字段"


def test_openapi_contains_readonly_endpoint(client, no_llm):
    """OpenAPI 里存在该只读端点，且只暴露 GET。"""
    spec = app.openapi()
    assert "/api/session/{sid}/known-info" in spec["paths"]
    methods = spec["paths"]["/api/session/{sid}/known-info"]
    assert "get" in methods
    assert set(methods) == {"get"}, "只读端点不得有其它方法"
