"""R5b1：缺失旧协议模式与真实非任务/低置信边界，走真实编排。"""
from types import SimpleNamespace

import pytest
from fixtures_013 import FakeModel, _offline_guard  # noqa: F401


def run(text, profile=None, reply="听起来很惬意。", **kwargs):
    from app.services.conversation.orchestrator import chat
    fake = FakeModel(json_replies=[profile or {}], default_text=reply)
    conv = chat(None, text, llm=fake, **kwargs)
    return conv, fake


@pytest.mark.parametrize("strategy", ["baseline", "guided"])
def test_missing_mode_keeps_normal_reply_without_granting_actions(seed_beijing, strategy):
    conv, fake = run("今天心情不错", strategy_mode=strategy)
    assert conv.messages[-1]["content"] == "听起来很惬意。"
    assert conv.mode == "non_task"
    assert conv.action_result == "not_executed"
    assert conv.tool_calls == []
    assert fake.call_count == 2


@pytest.mark.parametrize("profile", [
    {"mode": "task", "confidence": 0.1},
    {"mode": "non_task", "confidence": 0.99},
    {"mode_judgment": {"mode": "task", "confidence": 0.1}},
    {"mode_judgment": {}}, {"mode": "unknown"}, {"confidence": 0.9},
])
def test_actual_low_confidence_or_invalid_judgment_still_hard_gates(seed_beijing, profile):
    conv, fake = run("随意说说", profile, "你想去哪个城市？我帮你排行程。")
    assert conv.mode == "non_task"
    assert "？" not in conv.messages[-1]["content"]
    assert "排行程" not in conv.messages[-1]["content"]
    assert conv.tool_calls == []
    assert fake.calls[-1]["kwargs"]["tools"] == []


@pytest.mark.parametrize("text", ["只想聊聊", "不出门", "只聊聊，不要推荐"])
def test_explicit_chat_overrides_missing_and_task_model(seed_beijing, text):
    for profile in ({}, {"mode": "task", "confidence": 0.99}):
        conv, _ = run(text, profile, "你想去哪？我帮你排行程。")
        assert conv.mode == "non_task"
        assert "？" not in conv.messages[-1]["content"]
        assert conv.tool_calls == []


def test_explicit_recommendation_gets_result_even_with_low_confidence(seed_beijing):
    conv, fake = run("请直接推荐北京的景点", {"mode": "non_task", "confidence": 0.1},
                     "可以选故宫，也可以选中山公园。", strategy_mode="guided")
    assert conv.mode == "task"
    assert "故宫" in conv.messages[-1]["content"]
    assert "？" not in conv.messages[-1]["content"]
    assert fake.call_count == 2


@pytest.mark.parametrize("bad_result", [None, [], "invalid"])
def test_extraction_failure_is_not_legacy_missing(seed_beijing, bad_result):
    from app.services.conversation.orchestrator import chat
    fake = FakeModel(json_replies=[bad_result], default_text="你想去哪？我帮你排行程。")
    conv = chat(None, "随意说说", llm=fake)
    assert conv.mode == "non_task"
    assert "？" not in conv.messages[-1]["content"]
    assert conv.tool_calls == []


def test_missing_mode_cannot_execute_unsolicited_itinerary_tool(seed_beijing):
    from app.services.conversation.orchestrator import chat
    fake = FakeModel(json_replies=[{}])
    fake.enqueue_raw(FakeModel.tool_message("generate_itinerary", {}))
    fake.enqueue_raw(FakeModel.text_message("可以慢慢说。"))
    conv = chat(None, "今天心情不错", llm=fake, strategy_mode="baseline")
    assert conv.mode == "non_task"
    assert conv.tool_calls == []
    assert conv.action_result == "not_executed"
    assert conv.messages[-1]["content"] == "可以慢慢说。"
    assert fake.call_count == 3
    assert fake.calls[-1]["kwargs"]["tools"] is None


def test_missing_mode_builtin_delegation_and_per_turn_cleanup(seed_beijing):
    from app.services.conversation.orchestrator import chat
    calls = []
    agent = SimpleNamespace(kind="builtin", region="北京", name="北京同伴", team_name="本地",
                            answer=lambda *a, **k: (calls.append(a) or SimpleNamespace(text="故宫值得一看。", degraded=False)))
    first, _ = run("北京有什么景点", region_agent=agent)
    assert first.profile["_delegated_to"]["name"] == "北京同伴"
    assert first.messages[-1]["content"] == "故宫值得一看。"
    second = chat(first.session_id, "继续聊", llm=FakeModel(json_replies=[{}], default_text="听起来很惬意。"))
    assert "_delegated_to" not in second.profile
    assert len(calls) == 1


@pytest.mark.parametrize("profile", [{}, {"mode": "task", "confidence": 0.99}])
def test_external_missing_mode_requires_consent_and_rejection_sends_nothing(seed_beijing, monkeypatch, profile):
    from app.services import agent_runtime
    from app.services.conversation.orchestrator import chat
    store = agent_runtime.ConsentStore()
    monkeypatch.setattr(agent_runtime, "CONSENT_STORE", store)
    calls = []
    row = {"name": "测试机构", "deployer": "测试部署方", "endpoint": "https://example.invalid/answer"}
    agent = SimpleNamespace(kind="external", region="北京", row=row,
                            answer=lambda *a, **k: calls.append((a, k)))
    first, _ = run("北京有什么景点", profile, region_agent=agent)
    assert first.consent_disclosure["prompt_required"] is True
    assert calls == []
    store.decide(first.session_id, row, "rejected")
    second = chat(first.session_id, "北京有什么景点", llm=FakeModel(json_replies=[profile]), region_agent=agent)
    assert second.consent_disclosure is None
    assert "_delegated_to" not in second.profile
    assert calls == []
