"""R5a：真实 ASGI/编排接线，离线临时库行为验收。"""
import copy
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fixtures_013 import _offline_guard, FakeModel, install_fake_model  # noqa: F401


@pytest.fixture()
def wiring(seed_beijing, monkeypatch):
    from app.core import config
    from app.routers import chat as route
    from app.routers.deps import current_user_optional
    monkeypatch.setattr(config, "MEMORY_AUTO_EXTRACT_ENABLED", False)
    monkeypatch.setattr(config, "TAVILY_API_KEY", "")
    route._user_limiter._hits.clear()
    fake = install_fake_model(monkeypatch, FakeModel(default_text="听起来很惬意。"))
    app = FastAPI()
    app.include_router(route.router)
    app.dependency_overrides[current_user_optional] = lambda: {"id": "r5-user"}
    with TestClient(app) as client:
        yield client, fake, config


def post(wiring, text, profile, sid=None):
    client, fake, _ = wiring
    fake.enqueue_json(dict(profile, mode="non_task", confidence=0.99))
    before = fake.call_count
    response = client.post("/api/chat", json={"text": text, "session_id": sid})
    assert response.status_code == 200, response.text
    assert [c["method"] for c in fake.calls[before:]] == ["json_chat", "chat_raw"]
    assert response.json()["reply"] == "听起来很惬意。"
    return response.json()


def test_disabled_gate_does_not_call_or_change_document(wiring, monkeypatch):
    from app.services import long_term_memory as memory
    _, _, config = wiring
    assert getattr(config, "PROFILE_AUTO_WRITE_ENABLED", False) is False
    memory.set_auto_write_enabled("r5-user", True)
    before = memory.profile_doc("r5-user")
    def forbidden(*args, **kwargs):
        pytest.fail("有效开关关闭时不应调用自动写入")
    monkeypatch.setattr(memory, "auto_update_profile_doc", forbidden)
    post(wiring, "我喜欢松散的节奏，只想聊聊", {"pace": "松散"})
    assert memory.profile_doc("r5-user") == before


def test_enabled_implicit_sensitive_and_session_only_data(wiring, monkeypatch):
    from app.services import long_term_memory as memory
    from app.services.conversation import load_session, save_session
    _, _, config = wiring
    monkeypatch.setattr(config, "PROFILE_AUTO_WRITE_ENABLED", True, raising=False)
    memory.set_auto_write_enabled("r5-user", True)
    first = post(wiring, "我喜欢松散的节奏，只想聊聊", {"pace": "松散"})
    doc = memory.profile_doc("r5-user")
    assert doc["sections"]["节奏偏好"] == "松散"
    assert doc["auto_write_source"] == "conversation_implicit"
    conv = load_session(first["session_id"], "r5-user")
    conv.profile["coordinates"] = {"lat": 39.918, "lon": 116.397}
    save_session(conv, "r5-user")
    before = copy.deepcopy(doc["sections"])
    post(wiring, "我的健康情况不便说，这次要紧凑，只聊聊", {"pace": "紧凑"}, first["session_id"])
    after = memory.profile_doc("r5-user")
    assert after["sections"] == before
    assert after["sensitive_blocked"] is True
    assert "coordinates" not in after["profile_doc"]
    assert "stops" not in after["profile_doc"]
    assert memory.list_memories("r5-user") == []


def test_real_priority_confirmed_session_and_current(wiring):
    """1甲：普通 pace 纠正恢复旧墓碑语义（只拦旧值、放行新值），
    仅确认过的 primary 单值保留确认锁；四级优先级与当下要求规则不变。"""
    from app.core import db
    from app.services.conversation import load_session, save_session
    from app.services.conversation.corrections import apply_profile_corrections
    from app.services.conversation.correction_guard import guard_filtered_profile
    from app.services import long_term_memory as memory
    with db.connect() as conn:
        conn.execute("INSERT INTO long_term_memories (id,user_id,field,value,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                     ("r5-memory", "r5-user", "pace", '"松散"', "now", "now"))
    before = memory.list_memories("r5-user")
    first = post(wiring, "节奏慢慢聊", {"pace": "紧凑"})
    assert first["profile"]["pace"] == "松散"
    conv = load_session(first["session_id"], "r5-user")
    apply_profile_corrections(conv, [{"field": "pace", "op": "replace", "value": "适中"}])
    # 普通字段旧墓碑：只拦旧值「松散」，放行新值「紧凑」
    assert guard_filtered_profile(conv, {"pace": "松散"}, "继续慢慢聊", "继续慢慢聊") == {}
    assert guard_filtered_profile(conv, {"pace": "紧凑"}, "继续慢慢聊", "继续慢慢聊") == {"pace": "紧凑"}
    save_session(conv, "r5-user")
    second = post(wiring, "继续慢慢聊", {"pace": "紧凑"}, conv.session_id)
    # pace 非确认 primary，不写会话级确认锁；确认层「松散」仍高于模型候选「紧凑」
    assert second["profile"]["pace"] == "松散"
    third = post(wiring, "这次紧凑一点，只聊聊", {"pace": "紧凑"}, conv.session_id)
    # 用户当下明确要求高于确认层（四级优先级/时间更近规则保留）
    assert third["profile"]["pace"] == "紧凑"
    assert memory.list_memories("r5-user") == before


def test_companion_supplement_with_explicit_context(wiring):
    result = post(wiring, "我和爸妈一起出游，只想聊聊", {})
    assert result["profile"]["companions"] == "父母"


def test_user_off_under_open_global_gate(wiring, monkeypatch):
    from app.services import long_term_memory as memory
    _, _, config = wiring
    monkeypatch.setattr(config, "PROFILE_AUTO_WRITE_ENABLED", True, raising=False)
    memory.set_auto_write_enabled("r5-user", False)
    before = memory.profile_doc("r5-user")
    def forbidden(*args, **kwargs):
        pytest.fail("用户关闭时不应调用自动写入")
    monkeypatch.setattr(memory, "auto_update_profile_doc", forbidden)
    result = post(wiring, "节奏慢慢聊", {"pace": "紧凑"})
    assert result["profile"]["pace"] == "紧凑"  # 无高层资料，模型候选才能生效
    assert memory.profile_doc("r5-user") == before


def test_anonymous_does_not_read_or_write_long_term(wiring, monkeypatch):
    from app.services import long_term_memory as memory
    from app.services.conversation.orchestrator import chat
    def forbidden(*args, **kwargs):
        pytest.fail("匿名不得访问长期画像")
    monkeypatch.setattr(memory, "auto_write_state", forbidden)
    monkeypatch.setattr(memory, "list_memories", forbidden)
    monkeypatch.setattr(memory, "auto_update_profile_doc", forbidden)
    fake = FakeModel(json_replies=[{"mode": "non_task", "confidence": 0.99}])
    conv = chat(None, "只想聊聊", llm=fake)
    assert conv.turn == 1
    assert fake.call_count == 2


def test_current_family_words_override_confirmed_companion(wiring):
    from app.core import db
    with db.connect() as conn:
        conn.execute("INSERT INTO long_term_memories (id,user_id,field,value,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                     ("r5-companion", "r5-user", "companions", '"独自"', "now", "now"))
    result = post(wiring, "我和爸妈一起出游，只想聊聊", {})
    assert result["profile"]["companions"] == "父母"


def test_later_pace_replacement_does_not_promote_stale_model_value(wiring):
    """1甲：普通 pace 的 replace 非确认锁（且原本无旧值可立墓碑），
    旧模型候选不再被冻结；但「后来改成松散」仍禁止把它提升为当下要求。"""
    from app.services.conversation import load_session, save_session
    from app.services.conversation.corrections import apply_profile_corrections
    from app.services.conversation.correction_guard import guard_filtered_profile
    from app.services.conversation.policies import _is_current_profile_request
    text = "这次紧凑一点，后来改成松散"
    first = post(wiring, "只想聊聊", {})
    conv = load_session(first["session_id"], "r5-user")
    apply_profile_corrections(conv, [{"field": "pace", "op": "replace", "value": "适中"}])
    assert guard_filtered_profile(conv, {"pace": "紧凑"}, text, text) == {"pace": "紧凑"}
    # 整轮范围规则保留：旧模型值不被升为当下要求
    assert _is_current_profile_request("pace", "紧凑", text) is False
    save_session(conv, "r5-user")
    result = post(wiring, text, {"pace": "紧凑"}, conv.session_id)
    # 无确认锁与墓碑时，该候选可作为最低级候选生效
    assert result["profile"]["pace"] == "紧凑"


@pytest.mark.parametrize("model_profile", [{"companions": "独自"}, {"companions": "父母"}, {}])
def test_historical_family_does_not_override_current_solo(wiring, model_profile):
    from app.core import db
    with db.connect() as conn:
        conn.execute("INSERT INTO long_term_memories (id,user_id,field,value,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                     ("r5-history", "r5-user", "companions", '"独自"', "now", "now"))
    result = post(wiring, "以前和爸妈一起出游，这次独自去", model_profile)
    assert result["profile"]["companions"] == "独自"


@pytest.mark.parametrize("stage", ["list_memories", "auto_write_state", "auto_update_profile_doc"])
@pytest.mark.parametrize("error_type", [sqlite3.OperationalError, OSError, ImportError])
def test_memory_dependency_failure_preserves_reply_and_single_save(
        wiring, monkeypatch, caplog, stage, error_type):
    from app.services import long_term_memory as memory
    from app.services.conversation import orchestrator, load_session
    saves = []
    original_save = orchestrator.save_session

    def save_once(conv, user_id):
        saves.append((conv.session_id, conv.turn))
        return original_save(conv, user_id)

    def fail(*args, **kwargs):
        raise error_type("PRIVATE_RAW_PROFILE_SECRET")

    monkeypatch.setattr(orchestrator, "save_session", save_once)
    if stage == "auto_update_profile_doc":
        monkeypatch.setattr(memory, "auto_write_state", lambda uid: {"effective_enabled": True})
    monkeypatch.setattr(memory, stage, fail)
    result = post(wiring, "只想聊聊", {})
    assert saves == [(result["session_id"], 1)]
    saved = load_session(result["session_id"], "r5-user")
    assert saved.turn == 1
    assert [m["role"] for m in saved.messages] == ["user", "assistant"]
    assert saved.messages[-1]["content"] == result["reply"]
    records = [r for r in caplog.records if r.getMessage() == "memory_dependency_error"]
    assert len(records) == 1
    assert records[0].stage == stage
    assert records[0].error_type == error_type.__name__
    assert records[0].exc_info is None
    assert "PRIVATE_RAW_PROFILE_SECRET" not in caplog.text


def test_unexpected_memory_programming_error_is_not_swallowed(wiring, monkeypatch):
    from app.services import long_term_memory as memory
    from app.services.conversation.orchestrator import chat

    def fail(*args):
        raise ValueError("programming error")

    monkeypatch.setattr(memory, "list_memories", fail)
    with pytest.raises(ValueError, match="programming error"):
        chat(None, "只想聊聊", llm=FakeModel(), user_id="r5-user")


def test_ambiguous_companion_supplement_stays_below_confirmed(wiring):
    from app.core import db
    with db.connect() as conn:
        conn.execute("INSERT INTO long_term_memories (id,user_id,field,value,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                     ("r5-ambiguous", "r5-user", "companions", '"独自"', "now", "now"))
    result = post(wiring, "我和爸妈一起出游，这次独自去", {"companions": "父母"})
    assert result["profile"]["companions"] == "独自"


@pytest.mark.parametrize("text,value,expected", [
    ("这次紧凑一点，后来改成松散", "紧凑", False),
    ("这次紧凑一点，后来改成松散", "松散", True),
    ("这次紧凑一点，后来不要了", "紧凑", False),
    ("这次紧凑一点，从成都出发", "紧凑", True),
])
def test_current_request_fallback_keeps_whole_turn_scope(text, value, expected):
    from app.services.conversation.policies import _is_current_profile_request
    assert _is_current_profile_request("pace", value, text) is expected
