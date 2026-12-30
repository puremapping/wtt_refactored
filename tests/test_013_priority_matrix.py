#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 优先级领域接缝行为测试；不宣称生产编排已经接线。"""
import copy

import pytest

from fixtures_013 import _offline_guard, fake_model, offline_config  # noqa: F401


@pytest.mark.parametrize("enabled,expected", [
    ((True, True, True, True), "杭州"),
    ((False, True, True, True), "成都"),
    ((False, False, True, True), "北京"),
    ((False, False, False, True), "上海"),
    ((True, False, True, True), "杭州"),
    ((True, True, False, True), "杭州"),
    ((False, True, False, True), "成都"),
])
def test_four_level_real_resolution(enabled, expected):
    from app.services.conversation.correction_guard import resolve_profile_priority
    current, strong, confirmed, model = enabled
    inputs = dict(
        current={"destination": "杭州"} if current else {},
        session_intents=[{"field": "destination", "value": "成都",
                          "timestamp": "2026-12-29T10:00:00Z"}] if strong else [],
        confirmed={"destination": "北京"} if confirmed else {},
        candidates={"destination": "上海", "_void": ["污染"]} if model else {},
    )
    before = copy.deepcopy(inputs)
    assert resolve_profile_priority(**inputs) == {"destination": expected}
    assert inputs == before


@pytest.mark.parametrize("reverse", [False, True])
def test_strong_intent_uses_instant_not_iso_lexical_order(reverse):
    from app.services.conversation.corrections import latest_user_override
    from app.services.conversation.correction_guard import resolve_profile_priority
    # 字典序更大的 +08:00 时间实际上更早；也不能依赖输入末项。
    entries = [
        {"field": "destination", "value": "北京", "timestamp": "2026-12-29T10:00:00+08:00"},
        {"field": "destination", "value": "成都", "timestamp": "2026-12-29T03:00:00Z"},
    ]
    if reverse:
        entries.reverse()
    assert latest_user_override({"user_overrides": entries})["value"] == "成都"
    assert resolve_profile_priority(current={}, session_intents=entries,
                                    confirmed={"destination": "上海"},
                                    candidates={"destination": "杭州"}) == {"destination": "成都"}


def test_equal_instants_and_clear_do_not_resurrect_lower_levels():
    from app.services.conversation.correction_guard import resolve_profile_priority
    entries = [
        {"field": "destination", "value": "成都", "timestamp": "2026-12-29T10:00:00+08:00"},
        {"field": "destination", "value": None, "timestamp": "2026-12-29T02:00:00Z"},
    ]
    assert resolve_profile_priority(current={}, session_intents=entries,
                                    confirmed={"destination": "北京"},
                                    candidates={"destination": "上海"}) == {}


def test_confirmed_profile_is_not_mutated_by_automatic_candidate():
    from app.services.conversation.correction_guard import resolve_profile_priority
    confirmed = {"destination": "北京", "must_see": ["故宫"]}
    before = copy.deepcopy(confirmed)
    assert resolve_profile_priority(current={}, session_intents=[], confirmed=confirmed,
                                    candidates={"destination": "成都", "must_see": ["公园"]}) == before
    assert confirmed == before


@pytest.mark.parametrize("op", ["replace", "clear"])
def test_real_correction_blocks_third_model_value_but_allows_current_request(op):
    """1甲：普通字段恢复旧墓碑语义（只拦旧值、放行新值）；
    仅用户确认过的 primary 单值保留确认锁；当下明确要求仍可放行。"""
    from app.services.conversation.models import Conversation
    from app.services.conversation.corrections import apply_profile_corrections
    from app.services.conversation.correction_guard import guard_filtered_profile
    conv = Conversation(session_id="priority", profile={"destination": "北京"})
    correction = {"field": "destination", "op": op}
    if op == "replace":
        correction["value"] = "成都"
    apply_profile_corrections(conv, [correction])
    before = copy.deepcopy(conv.profile)
    # 旧墓碑：已替换/清空的旧值「北京」仍被拦下
    assert guard_filtered_profile(conv, {"destination": "北京"}, "继续吧", "继续吧") == {}
    # 1甲：普通字段不再冻结整字段，新值「上海」放行（含普通延续轮次）
    assert guard_filtered_profile(conv, {"destination": "上海"}, "继续吧", "继续吧") == {"destination": "上海"}
    # 用户本轮明确提出的当下要求同样放行
    assert guard_filtered_profile(conv, {"destination": "上海"}, "改去上海", "改去上海") == {"destination": "上海"}
    assert conv.profile == before
    # 仅确认过的 primary 单值保留确认锁：模型第三个动机不得覆盖已确认主动机
    primary_conv = Conversation(session_id="priority-primary",
                                profile={"primary": "恢复/逃离"})
    apply_profile_corrections(primary_conv, [
        {"field": "primary", "op": "replace", "value": "文化/沉浸"}])
    assert guard_filtered_profile(primary_conv, {"primary": "美食/感官"},
                                  "继续吧", "继续吧") == {}
    assert guard_filtered_profile(primary_conv, {"primary": "文化/沉浸"},
                                  "继续吧", "继续吧") == {"primary": "文化/沉浸"}


def test_current_manual_order_survives_same_turn_model_candidate_and_requires_confirmation():
    from app.services.conversation.itinerary_state import ItineraryState
    base = [{"name": name, "city": "北京", "order": i, "duration_min": 60,
             "indoor_outdoor": "outdoor"} for i, name in enumerate(["合成甲", "合成乙"], 1)]
    state = ItineraryState("priority-current")
    state.generate(base, timestamp="2026-12-29T10:00:00Z")
    current = list(reversed(base))
    state.apply_manual_override(target="stops.order", before=base, after=current,
                                timestamp="2026-12-29T10:01:00Z")
    before = copy.deepcopy(state.stops)
    pending = state.propose_model_change(base, reason="模型想改回旧序",
                                         timestamp="2026-12-29T10:01:00Z")
    assert pending["action_result"] == "pending_confirmation"
    assert pending["needs_confirmation"] is True
    assert pending["confirmation_prompt"]
    assert state.stops == before
    assert [s["name"] for s in state.stops] == [s["name"] for s in current]
