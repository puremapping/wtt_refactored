"""R5b2：真实编排的模型状态投影，离线临时库，不改旧断言。"""
import copy
import json

import pytest
from fixtures_013 import _offline_guard, FakeModel  # noqa: F401


def business_state(sid="input-session", owner="private-owner"):
    from app.services.conversation.itinerary_state import ItineraryState
    state = ItineraryState(sid, user_id=owner, city="北京")
    state.generate([
        {"name": "故宫博物院", "city": "北京", "order": 1,
         "duration_min": 90, "indoor_outdoor": "indoor"},
        {"name": "景山公园", "city": "北京", "order": 2,
         "duration_min": 45, "indoor_outdoor": "outdoor"},
    ], assumptions=["按半天游览，站点用时为参考值"])
    return state


def run(state, strategy="baseline"):
    from app.services.conversation.orchestrator import chat
    fake = FakeModel(json_replies=[{"mode": "non_task", "confidence": 0.99}],
                     default_text="听起来很惬意。")
    conv = chat(None, "只想聊聊", llm=fake, strategy_mode=strategy,
                current_itinerary=state.to_dict())
    assert [c["method"] for c in fake.calls] == ["json_chat", "chat_raw"]
    return conv, copy.deepcopy(fake.calls[-1]["messages"])


def context(messages):
    contents = [m["content"] for m in messages
                if m["content"].startswith("本轮行程表权威状态")]
    assert len(contents) == 1  # 状态消息不能被删除来获得相等。
    return json.loads(contents[0].split("\n")[1])


def test_real_distinct_sessions_same_business_same_prompt(seed_beijing):
    first, prompt1 = run(business_state("source-one", "owner-one"))
    second, prompt2 = run(business_state("source-two", "owner-two"))
    assert first.session_id != second.session_id
    assert first.itinerary_state["session_id"] == first.session_id
    assert second.itinerary_state["session_id"] == second.session_id
    assert prompt1 == prompt2
    projected = context(prompt1)
    assert projected["city"] == "北京"
    assert [s["name"] for s in projected["stops"]] == ["故宫博物院", "景山公园"]
    assert projected["stops"][0]["duration_min"] == 90
    assert projected["time_basis"] == "参考值"
    assert projected["assumptions"][0]["confirmed"] is False


def test_manual_business_change_reaches_real_prompt(seed_beijing):
    state = business_state()
    _, before = run(state)
    changed = list(reversed(copy.deepcopy(state.stops)))
    for order, stop in enumerate(changed, 1):
        stop["order"] = order
    changed[0]["duration_min"] = 60
    state.apply_manual_override("itinerary", state.stops, changed)
    _, after = run(state)
    assert before != after
    projected = context(after)
    assert projected["state"] == "用户手动修改"
    assert projected["has_user_overrides"] is True
    assert projected["model_change_requires_confirmation"] is True
    assert projected["stops"] == changed


def test_pending_and_weather_semantics_without_private_history(seed_beijing):
    state = business_state()
    state.apply_manual_override("itinerary", state.stops, state.stops)
    state.propose_model_change(state.stops, reason="减少步行")
    state.set_weather_backup(state.stops, reason="雨天室内备选")
    # 合成嵌套私有字段与敏感原话，不能随业务对象直接序列化。
    state.user_overrides[0]["before"] = {"private": "PRIVATE_HISTORY"}
    state.pending_proposal["coordinates"] = {"lat": 39.918123}
    state.weather_backup["owner_user_id"] = "PRIVATE_OWNER"
    state.assumptions.append({"text": "手机号13800138000", "confirmed": False})
    original = copy.deepcopy(state.to_dict())
    _, messages = run(state)
    projected = context(messages)
    assert projected["pending_proposal"]["stops"] == state.stops
    assert projected["pending_proposal"]["reason"] == "减少步行"
    assert projected["weather_backup"]["adopted"] is False
    serialized = json.dumps(projected, ensure_ascii=False)
    for forbidden in ("session_id", "owner_user_id", "anonymous", "persist",
                      "coordinates", "created_at", "timestamp", "before", "after",
                      "PRIVATE_HISTORY", "PRIVATE_OWNER", "13800138000"):
        assert forbidden not in serialized
    assert state.to_dict() == original


def test_projection_ignores_override_timestamps_not_confirmation(seed_beijing):
    from app.services.conversation.orchestrator import _project_itinerary_context
    state = business_state()
    state.apply_manual_override("itinerary", state.stops, state.stops)
    before = _project_itinerary_context(state)
    state.user_overrides[0]["timestamp"] = "2099-01-01T00:00:00Z"
    assert _project_itinerary_context(state) == before
    state.propose_model_change(state.stops, reason="缩短步行")
    assert _project_itinerary_context(state) != before


@pytest.mark.parametrize("field,bad", [
    ("order", {"owner_user_id": "PRIVATE_OWNER", "coordinates": [39.918123]}),
    ("duration_min", {"text": "手机号13800138000"}),
    ("indoor_outdoor", {"owner_user_id": "PRIVATE_OWNER"}),
    ("order", True), ("order", -1), ("order", 1.5),
    ("duration_min", True), ("duration_min", 0),
    ("duration_min", float("nan")), ("duration_min", float("inf")),
    ("duration_min", -float("inf")), ("indoor_outdoor", "手机号13800138000"),
    ("name", {"owner_user_id": "PRIVATE_OWNER"}),
    ("city", {"coordinates": [39.918123]}),
])
def test_real_chat_nested_alternatives_are_typed(seed_beijing, field, bad):
    state = business_state()
    state.apply_manual_override("itinerary", state.stops, state.stops)
    state.propose_model_change(state.stops)
    state.set_weather_backup(state.stops)
    for obj, key in ((state.pending_proposal, "stops"),
                     (state.weather_backup, "preview_stops")):
        obj[key][0][field] = copy.deepcopy(bad)
        obj["reason"] = {"owner_user_id": "PRIVATE_OWNER"}
    state.weather_backup["adopted"] = {"text": "手机号13800138000"}
    original = copy.deepcopy(state.to_dict())
    _, messages = run(state)
    projected = context(messages)
    # 检查整个真实模型入参，不能只检查 helper 或单条状态消息。
    serialized = json.dumps(messages, ensure_ascii=False, allow_nan=False)
    for forbidden in ("PRIVATE_OWNER", "owner_user_id", "coordinates", "13800138000"):
        assert forbidden not in serialized
    for key, stops_key in (("pending_proposal", "stops"),
                           ("weather_backup", "preview_stops")):
        alternative = projected[key]
        if alternative:
            assert alternative["reason"] == ""
            for stop in alternative[stops_key]:
                assert type(stop["order"]) is int and stop["order"] > 0
                assert type(stop["duration_min"]) in (int, float)
                assert stop["indoor_outdoor"] in ("indoor", "outdoor", "unknown")
            if key == "weather_backup":
                assert alternative["adopted"] is False
    # NaN 本身不等于自身，序列化比较保证投影未回写。
    assert json.dumps(state.to_dict(), sort_keys=True) == json.dumps(original, sort_keys=True)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_real_chat_nonfinite_current_duration_does_not_reach_any_prompt(seed_beijing, bad):
    state = business_state()
    state.stops[0]["duration_min"] = bad
    # 正无穷/NaN 能穿过旧状态机正数校验；负无穷由既有校验直接拒绝。
    if bad < 0:
        from app.services.conversation.itinerary_state import ItineraryStateError
        with pytest.raises(ItineraryStateError):
            run(state)
    else:
        _, messages = run(state)
        assert context(messages)["stops"] == []
        json.dumps(messages, allow_nan=False)


@pytest.mark.parametrize("field", ["order", "duration_min", "indoor_outdoor", "name", "city"])
def test_current_projection_rejects_nested_leaves(field):
    from app.services.conversation.orchestrator import _project_itinerary_context
    state = business_state()
    state.stops[0][field] = {"owner_user_id": "PRIVATE_OWNER", "coordinates": [39.918123]}
    serialized = json.dumps(_project_itinerary_context(state), ensure_ascii=False, allow_nan=False)
    assert "PRIVATE_OWNER" not in serialized
    assert "coordinates" not in serialized


@pytest.mark.parametrize("field", ["name", "city"])
@pytest.mark.parametrize("strategy", ["baseline", "guided"])
def test_real_chat_raw_current_text_leaves_never_stringify_into_messages(
        seed_beijing, field, strategy):
    from app.services.conversation.orchestrator import chat

    state = business_state()
    state.apply_manual_override("itinerary", state.stops, state.stops)
    state.propose_model_change(state.stops, reason="减少步行")
    state.set_weather_backup(state.stops, reason="雨天室内备选")
    raw = state.to_dict()
    bad = {"owner_user_id": "PRIVATE_OWNER"}
    if field == "name":
        raw["stops"][0]["name"] = bad
    else:
        # 顶层与所有主站点城市保持一致，确保旧恢复链路确实接受此对象，
        # 而不是以跨城错误或敏感文本/坐标过滤偶然阻止泄漏。
        raw["city"] = bad
        for stop in raw["stops"]:
            stop["city"] = copy.deepcopy(bad)
    original = copy.deepcopy(raw)
    fake = FakeModel(json_replies=[{"mode": "non_task", "confidence": 0.99}],
                     default_text="听起来很惬意。")
    conv = chat(None, "只想聊聊", llm=fake, strategy_mode=strategy,
                current_itinerary=raw)
    assert [call["method"] for call in fake.calls] == ["json_chat", "chat_raw"]
    for call in fake.calls:
        serialized = json.dumps(call["messages"], ensure_ascii=False, allow_nan=False)
        assert "owner_user_id" not in serialized
        assert "PRIVATE_OWNER" not in serialized
    projected = context(fake.calls[-1]["messages"])
    assert projected["stops"] == []
    assert projected["state"] == state.state
    assert projected["model_change_requires_confirmation"] is True
    if field == "name":
        assert projected["current_confirmation"] == "pending"
        assert projected["pending_proposal"]["stops"] == state.stops
        assert projected["weather_backup"]["reason"] == "雨天室内备选"
        assert projected["weather_backup"]["adopted"] is False
    # 模型专用支路不改变输入或原有状态恢复/保存行为。
    assert raw == original
    assert "PRIVATE_OWNER" in json.dumps(conv.itinerary_state, ensure_ascii=False)


def test_real_chat_malformed_alternative_containers(seed_beijing):
    state = business_state()
    state.pending_proposal = {"city": "北京", "stops": {"owner_user_id": "PRIVATE_OWNER"}}
    state.weather_backup = {"city": "上海", "preview_stops": state.stops}
    state.assumptions = [{"text": {}, "confirmed": {"secret": True}, "editable": 1}]
    _, messages = run(state)
    projected = context(messages)
    assert projected["pending_proposal"] is None
    assert projected["weather_backup"] is None
    assert projected["assumptions"] == [{"text": "", "confirmed": False, "editable": False}]


def test_real_chat_time_priority_confirmation_rejection_and_reedit(seed_beijing):
    state = business_state()
    first = copy.deepcopy(state.stops)
    first[0]["duration_min"] = 60
    state.apply_manual_override("itinerary", state.stops, first, timestamp="2026-01-02T00:00:00Z")
    second = copy.deepcopy(first)
    second[0]["duration_min"] = 75
    state.apply_manual_override("itinerary", state.stops, second, timestamp="2026-01-03T00:00:00Z")
    _, manual_prompt = run(state)
    assert context(manual_prompt)["current_matches_latest_intent"] is True
    # 更早记录追加在后，不得压过时间更近的强意图。
    state.user_overrides.append(dict(state.user_overrides[0], kind="confirmation"))
    _, same_prompt = run(state)
    assert same_prompt == manual_prompt
    state.user_overrides[-1]["timestamp"] = "2026-01-04T00:00:00Z"
    _, priority_prompt = run(state)
    assert context(priority_prompt)["current_confirmation"] == "confirmed"
    assert context(priority_prompt)["current_matches_latest_intent"] is False
    assert priority_prompt != manual_prompt
    # 整体平移绝对时间，不改变相对业务状态。
    for record in state.user_overrides:
        record["timestamp"] = record["timestamp"].replace("2026", "2036")
    assert run(state)[1] == priority_prompt

    proposed = copy.deepcopy(second)
    proposed[0]["duration_min"] = 45
    result = state.propose_model_change(proposed, reason="减少步行")
    assert result.action_result == "pending_confirmation"
    conv, pending_prompt = run(state)
    assert conv.itinerary_state["stops"] == second
    assert context(pending_prompt)["current_confirmation"] == "pending"
    rejected = state.reject_proposal()
    assert rejected.action_result == "not_executed"
    conv, rejected_prompt = run(state)
    assert conv.itinerary_state["stops"] == second
    assert context(rejected_prompt)["pending_proposal"] is None
    assert rejected_prompt == priority_prompt

    state.propose_model_change(proposed, reason="减少步行")
    confirmed = state.confirm_proposal(timestamp="2036-01-05T00:00:00Z")
    assert confirmed.action_result == "executed"
    conv, confirmed_prompt = run(state)
    assert conv.itinerary_state["stops"] == proposed
    assert context(confirmed_prompt)["current_confirmation"] == "confirmed"
    assert context(confirmed_prompt)["current_matches_latest_intent"] is True
    assert context(confirmed_prompt)["pending_proposal"] is None
    assert confirmed_prompt != rejected_prompt
    # 同一站点结果再次手改，也须区别于已确认模型提议；之后模型仍须请示。
    state.apply_manual_override("itinerary", state.stops, proposed, timestamp="2036-01-06T00:00:00Z")
    conv, edited_prompt = run(state)
    assert conv.itinerary_state["stops"] == proposed
    assert context(edited_prompt)["current_confirmation"] == "manual"
    assert edited_prompt != confirmed_prompt
    assert context(edited_prompt)["model_change_requires_confirmation"] is True
    state.propose_model_change(second)
    conv, repending_prompt = run(state)
    assert conv.itinerary_state["stops"] == proposed
    assert context(repending_prompt)["current_confirmation"] == "pending"
    for messages in (priority_prompt, pending_prompt, confirmed_prompt, edited_prompt):
        serialized = json.dumps(messages, ensure_ascii=False)
        for forbidden in ("2036-", "2026-01-", "timestamp", "before", "after", "input-session"):
            assert forbidden not in serialized
