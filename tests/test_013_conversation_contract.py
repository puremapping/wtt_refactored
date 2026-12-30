#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 US1 离线对话契约测试（先红后绿，零真实模型与外部服务）。

覆盖 spec.md US1 七个验收场景，并按 data-model.md「行程表」与
contracts/integration-contracts.md §1.1/§1.2 校验会话内行程表对象：
  - session_id / city / stops / time_basis / assumptions / weather_backup
  - user_overrides 时间戳优先级与模型覆盖性提议请示规则
  - 每轮响应必须有 action_result（执行 / 待确认 / 明确未执行及原因），
    不允许「仅文本承诺、无动作与说明」
"""
from __future__ import annotations

import copy
import re

import pytest

# 导入 fixtures_013 中的守卫与夹具，使本模块自动获得离线保护
from fixtures_013 import (
    SYNTHETIC_CITY_PLACES,
    FakeModel,
    _offline_guard,  # noqa: F401  autouse fixture
    fake_model,      # noqa: F401
    install_fake_model,
    offline_config,  # noqa: F401
)


def _state_mod():
    """延迟导入被测状态对象：实现前 7 个场景以失败而非收集错误呈现。"""
    import app.services.conversation.itinerary_state as mod

    return mod


def _places(city: str) -> list[dict]:
    return [copy.deepcopy(p) for p in SYNTHETIC_CITY_PLACES if p["city"] == city]


def _stops(city: str, names: list[str], duration_min: int = 60) -> list[dict]:
    """把合成城市资料转成行程表站点（名称+城市绑定、连续顺序、参考用时）。"""
    available = {p["name"]: p for p in _places(city)}
    out = []
    for order, name in enumerate(names, start=1):
        p = available[name]
        out.append({
            "name": p["name"],
            "city": p["city"],
            "order": order,
            "duration_min": duration_min,
            "indoor_outdoor": p["indoor_outdoor"],
        })
    return out


BEIJING_OUTDOOR = ["合成故宫东门广场", "合成胡同漫步段", "合成中山公园"]
BEIJING_INDOOR = ["合成都城室内展厅"]
CHENGDU_OUTDOOR = ["合成人民公园", "合成锦江河岸步道", "合成武侯祠展区"]


class ConversationReplay:
    """离线对话回放器：FakeModel 只给候选与文本，规则由 ItineraryState 执行。"""

    def __init__(self, monkeypatch, model: FakeModel, *,
                 session_id: str = "s013-us1", user_id: str | None = None):
        self.fake = install_fake_model(monkeypatch, model)
        mod = _state_mod()
        self.mod = mod
        self.state = mod.ItineraryState(session_id, user_id=user_id)
        self.results: list[dict] = []

    def _infer_city(self, user_text: str) -> str | None:
        for city in {p["city"] for p in SYNTHETIC_CITY_PLACES} | {"拉萨"}:
            if city in user_text:
                return city
        return None

    def _synthetic_stops(self, city: str) -> list[dict] | None:
        places = [p for p in SYNTHETIC_CITY_PLACES if p["city"] == city]
        if not places:
            return None
        return [
            {"name": p["name"], "city": p["city"], "order": idx,
             "duration_min": 60, "indoor_outdoor": p["indoor_outdoor"]}
            for idx, p in enumerate(places, start=1)
        ]

    def turn(self, user_text: str, *, timestamp: str,
             model_action: dict | None = None,
             reply_text: str = "（合成假模型回复）") -> dict:
        # 第一次模型调用：模式判断候选（低置信或异常 → 兜底非任务式）
        judgment = self.fake.json_chat(
            [{"role": "user", "content": user_text}], temperature=0.0
        )
        if not isinstance(judgment, dict):
            judgment = {}
        mode = self.state.detect_mode(
            user_text,
            model_mode=judgment.get("mode"),
            model_confidence=judgment.get("confidence"),
        )
        # 第二次模型调用：回复文本 / 工具候选（不直连任何真实模型）
        self.fake.enqueue_raw(FakeModel.text_message(reply_text))
        msg = self.fake.chat_raw([{"role": "user", "content": user_text}], temperature=0.6)
        text = (getattr(msg, "content", "") or "").strip()
        tool_calls = getattr(msg, "tool_calls", None) or []
        if model_action is None and tool_calls:
            import json
            tc = tool_calls[0]
            model_action = {
                "name": tc.function.name,
                "args": json.loads(tc.function.arguments or "{}"),
            }

        effective_action = model_action
        # FR-003：模型只做口头承诺、没给工具候选时，服务端确定性兜底执行或说明原因
        if mode == "task" and effective_action is None and self.mod.has_promise(text):
            effective_action = self.state.deterministic_action(user_text, text)

        args = (effective_action or {}).get("args") or {}
        city = args.get("city") or self._infer_city(user_text)
        candidate = args.get("stops") or self._synthetic_stops(city) if city else None
        result = self.state.handle_turn(
            user_text=user_text,
            mode=mode,
            reply=text,
            model_action=effective_action,
            candidate_stops=candidate,
            city=city,
            timestamp=timestamp,
        )
        self.results.append(result.to_dict())
        return result.to_dict()

    def bare_promise_count(self) -> int:
        return sum(
            1 for r in self.results if self.mod.has_promise(r["reply"])
            and r["action_result"] not in ("executed", "pending_confirmation")
            and not r["reason"]
        )


# ───────────────────────────────────────────────────────────────────────────
# US1 七个验收场景
# ───────────────────────────────────────────────────────────────────────────

def test_us1_s01_incomplete_info_still_generates_with_assumptions(fake_model, monkeypatch):
    """场景 1：信息不全（缺时长/预算）也要给出可看行程、参考用时与假设说明。"""
    mod = _state_mod()
    fake_model.enqueue_json({"mode": "task", "confidence": 0.92})
    # 对抗性假模型：只口头承诺，不输出任何 tool_calls
    fake_model.enqueue_text("我来帮你生成一份北京的一日行程吧！")
    replay = ConversationReplay(monkeypatch, fake_model)
    res = replay.turn(
        "我想去北京逛逛，帮我生成行程",
        timestamp="2026-12-29T10:00:00+08:00",
        reply_text="我来帮你生成一份北京的一日行程吧！",
    )
    assert res["action_result"] == "executed"
    assert res["mode"] == "task"
    assert res["itinerary"]["city"] == "北京"
    stops = res["itinerary"]["stops"]
    assert len(stops) >= 2
    assert [s["order"] for s in stops] == list(range(1, len(stops) + 1))
    assert all(s["duration_min"] > 0 for s in stops)
    assert res["itinerary"]["time_basis"] == mod.TIME_BASIS_REFERENCE
    assumptions = res["itinerary"]["assumptions"]
    assert assumptions and all(not a["confirmed"] for a in assumptions)
    assert "时长" in " ".join(a["text"] for a in assumptions) or "预算" in " ".join(
        a["text"] for a in assumptions
    )
    mod.assert_no_bare_text_promise(res["reply"], res["action_result"], res["reason"])


def test_us1_s02_regenerate_follows_latest_manual_instruction(fake_model, monkeypatch):
    """场景 2：已有行程时重新生成按最新手动指令执行，不逐项追问覆盖确认。"""
    mod = _state_mod()
    replay = ConversationReplay(monkeypatch, fake_model)
    first = _stops("北京", BEIJING_OUTDOOR)
    replay.state.generate(first, timestamp="2026-12-29T10:00:00+08:00")

    # 用户第一次手动改序
    manual_order = [first[2], first[0], first[1]]
    replay.state.apply_manual_override(
        target="stops.order", before=first, after=manual_order,
        timestamp="2026-12-29T10:05:00+08:00",
    )
    # 模型提议（应待确认，不自动覆盖）
    fake_model.enqueue_json({"mode": "task", "confidence": 0.85})
    fake_model.enqueue_text("我建议把行程顺序再换一下。")
    pending = replay.turn(
        "顺序可以再调一下吗",
        timestamp="2026-12-29T10:06:00+08:00",
        model_action={"name": "propose_modify_itinerary",
                      "args": {"action": "reorder", "stops": _stops("北京", list(reversed(BEIJING_OUTDOOR)))}},
        reply_text="我建议把行程顺序再换一下。",
    )
    assert pending["action_result"] == "pending_confirmation"

    # 用户明确要求重新生成 → 按最新手动指令重排，无需逐项确认
    fake_model.enqueue_json({"mode": "task", "confidence": 0.95})
    fake_model.enqueue_text("好的，按你刚才的顺序重新生成行程。")
    regenerated = replay.turn(
        "就按我刚才拖好的顺序重新生成行程",
        timestamp="2026-12-29T10:08:00+08:00",
        model_action={"name": "generate_itinerary", "args": {"city": "北京"}},
        reply_text="好的，按你刚才的顺序重新生成行程。",
    )
    assert regenerated["action_result"] == "executed"
    assert regenerated["itinerary"]["state"] == mod.STATE_REGENERATED
    assert [s["name"] for s in regenerated["itinerary"]["stops"]] == [
        s["name"] for s in manual_order
    ]
    assert not regenerated["needs_confirmation"]
    assert "是否覆盖" not in regenerated["reply"] and "逐项" not in regenerated["reply"]
    assert replay.bare_promise_count() == 0


def test_us1_s03_manual_override_timestamp_priority_and_model_confirmation(fake_model, monkeypatch):
    """场景 3：用户手动改序强于模型提议；同级以时间更近者为准；模型再提议须请示。"""
    mod = _state_mod()
    replay = ConversationReplay(monkeypatch, fake_model)
    base = _stops("北京", BEIJING_OUTDOOR)
    replay.state.generate(base, timestamp="2026-12-29T10:00:00+08:00")

    override_t1 = [base[1], base[0], base[2]]
    replay.state.apply_manual_override(
        target="stops.order", before=base, after=override_t1,
        timestamp="2026-12-29T10:05:00+08:00",
    )
    override_t2 = [base[2], base[1], base[0]]
    replay.state.apply_manual_override(
        target="stops.order", before=override_t1, after=override_t2,
        timestamp="2026-12-29T10:09:00+08:00",
    )
    latest = replay.state.resolve_strong_intent()
    assert latest["timestamp"] == "2026-12-29T10:09:00+08:00"
    assert [s["name"] for s in latest["after"]] == [s["name"] for s in override_t2]

    # 模型提议再改顺序 → 必须请示，主行程保持用户手动结果
    proposed = _stops("北京", list(reversed(BEIJING_OUTDOOR)))
    pending = replay.state.propose_model_change(
        proposed, reason="合成模型建议按距离重排",
        timestamp="2026-12-29T10:10:00+08:00",
    )
    assert pending["needs_confirmation"] is True
    assert pending["action_result"] == "pending_confirmation"
    assert [s["name"] for s in replay.state.stops] == [s["name"] for s in override_t2]

    # 用户拒绝 → 明确回报未执行及原因，主行程不变
    rejected = replay.state.reject_proposal()
    assert rejected["action_result"] == "not_executed"
    assert rejected["reason"]
    assert [s["name"] for s in replay.state.stops] == [s["name"] for s in override_t2]

    # 用户再次手动改序（更近时间戳）→ 取更近者
    override_t3 = [base[0], base[2], base[1]]
    replay.state.apply_manual_override(
        target="stops.order", before=override_t2, after=override_t3,
        timestamp="2026-12-29T10:12:00+08:00",
    )
    assert replay.state.resolve_strong_intent()["timestamp"] == "2026-12-29T10:12:00+08:00"
    assert [s["name"] for s in replay.state.stops] == [s["name"] for s in override_t3]

    # 模型再次提议仍须请示；用户确认后才替换
    pending2 = replay.state.propose_model_change(
        proposed, reason="合成模型二次建议", timestamp="2026-12-29T10:13:00+08:00"
    )
    assert pending2["action_result"] == "pending_confirmation"
    confirmed = replay.state.confirm_proposal(timestamp="2026-12-29T10:14:00+08:00")
    assert confirmed["action_result"] == "executed"
    assert [s["name"] for s in replay.state.stops] == [s["name"] for s in proposed]
    assert replay.state.user_overrides[-1]["timestamp"] == "2026-12-29T10:14:00+08:00"


def test_us1_s04_chat_only_mode_no_actions_and_switch_back_allowed(fake_model, monkeypatch):
    """场景 4：只想聊聊/不想出门 → 非任务式，不追问、不弹行程动作，之后仍可推荐。"""
    mod = _state_mod()
    fake_model.enqueue_json({"mode": "task", "confidence": 0.91})  # 模型误判，用户显式指令优先
    fake_model.enqueue_text("那我们随便聊聊，不安排出门。")
    replay = ConversationReplay(monkeypatch, fake_model)
    res = replay.turn(
        "只想聊聊，今天不想出门",
        timestamp="2026-12-29T11:00:00+08:00",
        model_action={"name": "generate_itinerary", "args": {"city": "北京"}},
        reply_text="那我们随便聊聊，不安排出门。",
    )
    assert res["mode"] == "non_task"
    assert res["action_result"] == "not_executed"
    assert res["reason"]
    assert not res["itinerary"]["stops"]
    assert not re.search(r"[？?]|要不要|好吗|方便告诉我|请问您", res["reply"])

    # 之后随时可发起推荐，不要求重述
    fake_model.enqueue_json({"mode": "task", "confidence": 0.93})
    fake_model.enqueue_text("好，给你推荐几处合成景点并排好顺序。")
    res2 = replay.turn(
        "算了，还是给我推荐并排个北京行程吧",
        timestamp="2026-12-29T11:02:00+08:00",
        model_action={"name": "generate_itinerary", "args": {"city": "北京"}},
        reply_text="好，给你推荐几处合成景点并排好顺序。",
    )
    assert res2["mode"] == "task"
    assert res2["action_result"] == "executed"
    assert len(res2["itinerary"]["stops"]) >= 2
    assert replay.bare_promise_count() == 0


def test_us1_s05_chat_to_recommend_without_restating(fake_model, monkeypatch):
    """场景 5：前几轮聊天、后一轮转推荐 → 直接推荐，不要求重述已说过的信息。"""
    mod = _state_mod()
    fake_model.enqueue_json({"mode": "non_task", "confidence": 0.88})
    fake_model.enqueue_text("嗯，听起来你喜欢安静点的公园。")
    fake_model.enqueue_json({"mode": "non_task", "confidence": 0.86})
    fake_model.enqueue_text("茶座慢悠悠的，也挺舒服。")
    replay = ConversationReplay(monkeypatch, fake_model)
    replay.turn(
        "我比较喜欢安静的公园，想慢一点",
        timestamp="2026-12-29T12:00:00+08:00",
        reply_text="嗯，听起来你喜欢安静点的公园。",
    )
    replay.turn(
        "成都那边有喝茶的地方吗，随便聊聊",
        timestamp="2026-12-29T12:01:00+08:00",
        reply_text="茶座慢悠悠的，也挺舒服。",
    )
    assert len(replay.state.implicit_preferences) >= 2

    fake_model.enqueue_json({"mode": "task", "confidence": 0.95})
    fake_model.enqueue_text("按你前面说的安静、慢节奏，我直接给你排一份成都行程。")
    res = replay.turn(
        "那就按我刚才说的给我推荐并排个成都行程吧",
        timestamp="2026-12-29T12:03:00+08:00",
        model_action={"name": "generate_itinerary", "args": {"city": "成都"}},
        reply_text="按你前面说的安静、慢节奏，我直接给你排一份成都行程。",
    )
    assert res["mode"] == "task"
    assert res["action_result"] == "executed"
    assert res["itinerary"]["city"] == "成都"
    assert any(p["name"] in ("合成人民公园", "合成人民公园茶座")
               for p in [_places("成都")[i] for i in (0, 1)])
    assert [s["name"] for s in res["itinerary"]["stops"]]
    assert not re.search(r"重述|再说一遍|重新告诉我|请再说明", res["reply"])
    assert res["itinerary"]["assumptions"]


def test_us1_s06_no_bare_text_promise_across_model_behaviors(fake_model, monkeypatch):
    """场景 6：无论模型是否输出动作，系统都执行或回报「未执行及原因」，零口头承诺失耦。"""
    mod = _state_mod()
    cases = [
        ("with_tool", "我来帮你生成行程", {"name": "generate_itinerary", "args": {"city": "北京"}},
         "executed"),
        ("promise_without_tool", "我马上帮你排一份北京行程", None, "executed"),
        ("blocked_no_data", "我这就为你安排拉萨的行程",
         {"name": "generate_itinerary", "args": {"city": "拉萨"}}, "not_executed"),
    ]
    for label, promise, action, expected in cases:
        model = FakeModel()
        replay = ConversationReplay(monkeypatch, model)
        fake_city = "拉萨" if label == "blocked_no_data" else "北京"
        res = replay.turn(
            f"帮我生成{fake_city}行程",
            timestamp="2026-12-29T13:00:00+08:00",
            model_action=action,
            reply_text=promise,
        )
        assert res["action_result"] == expected, label
        if expected == "not_executed":
            assert res["reason"], label
        mod.assert_no_bare_text_promise(res["reply"], res["action_result"], res["reason"])
        assert replay.bare_promise_count() == 0, label

    # 手动改序后模型提议：同样是「待确认」而非口头承诺无下文
    model = FakeModel()
    replay = ConversationReplay(monkeypatch, model)
    base = _stops("北京", BEIJING_OUTDOOR)
    replay.state.generate(base, timestamp="2026-12-29T13:10:00+08:00")
    replay.state.apply_manual_override(
        target="stops.order", before=base, after=[base[1], base[0], base[2]],
        timestamp="2026-12-29T13:11:00+08:00",
    )
    model.enqueue_json({"mode": "task", "confidence": 0.9})
    res = replay.turn(
        "顺序再换一下吧",
        timestamp="2026-12-29T13:12:00+08:00",
        model_action={"name": "propose_modify_itinerary",
                      "args": {"action": "reorder", "stops": list(reversed(base))}},
        reply_text="我来把顺序调整一下。",
    )
    assert res["action_result"] == "pending_confirmation"
    assert res["needs_confirmation"] is True
    mod.assert_no_bare_text_promise(res["reply"], res["action_result"], res["reason"])


def test_us1_s07_implicit_preference_without_approval_or_questions(fake_model, monkeypatch):
    """场景 7：非任务式聊天表达新偏好 → 隐式记录，不追问、不审批、不插推荐动作。"""
    mod = _state_mod()
    fake_model.enqueue_json({"mode": "non_task", "confidence": 0.82})
    fake_model.enqueue_text("记下了，你们一家慢慢逛会很轻松。")
    replay = ConversationReplay(monkeypatch, fake_model)
    res = replay.turn(
        "我带爸妈一起出行，喜欢慢节奏、少走路",
        timestamp="2026-12-29T14:00:00+08:00",
        reply_text="记下了，你们一家慢慢逛会很轻松。",
    )
    assert res["mode"] == "non_task"
    assert res["action_result"] == "not_executed"
    assert res["reason"]
    assert not res["needs_confirmation"]
    assert len(replay.state.implicit_preferences) >= 1
    assert not replay.state.user_overrides
    assert not replay.state.stops
    assert not re.search(r"[？?]|要不要|请确认|逐项审批|是否记录", res["reply"])


# ───────────────────────────────────────────────────────────────────────────
# data-model.md「行程表」字段与校验规则
# ───────────────────────────────────────────────────────────────────────────

def test_itinerary_state_field_validation_rules():
    """校验 session_id / city / stops / time_basis / assumptions / user_overrides。"""
    mod = _state_mod()
    Err = mod.ItineraryStateError

    # session_id 必填；匿名仅内存、不静默落 sessions.itinerary
    with pytest.raises(Err):
        mod.ItineraryState("")
    anon = mod.ItineraryState("s013-anon")
    assert anon.to_dict()["persist"] is False
    logged = mod.ItineraryState("s013-user", user_id="u013")
    assert logged.to_dict()["persist"] is True
    assert logged.to_dict()["owner_user_id"] == "u013"

    base = _stops("北京", BEIJING_OUTDOOR)
    anon.generate(base, timestamp="2026-12-29T15:00:00+08:00")
    snap = anon.to_dict()
    assert set(snap) >= {"session_id", "city", "stops", "time_basis",
                         "user_overrides", "assumptions", "weather_backup"}
    assert snap["time_basis"] == mod.TIME_BASIS_REFERENCE
    assert snap["session_id"] == "s013-anon"

    # 城市一致：不得混入上海同名地点
    mixed = copy.deepcopy(base)
    shanghai = _places("上海")[0]
    mixed[1] = {"name": shanghai["name"], "city": shanghai["city"],
                "order": 2, "duration_min": 60, "indoor_outdoor": shanghai["indoor_outdoor"]}
    with pytest.raises(Err, match="城市"):
        anon.generate(mixed, timestamp="2026-12-29T15:01:00+08:00")

    # 站点 (name, city) 唯一
    dup = copy.deepcopy(base)
    dup[1]["name"] = dup[0]["name"]
    with pytest.raises(Err):
        anon.generate(dup, timestamp="2026-12-29T15:02:00+08:00")

    # 顺序为连续正整数
    bad_order = copy.deepcopy(base)
    bad_order[2]["order"] = 5
    with pytest.raises(Err, match="顺序"):
        anon.generate(bad_order, timestamp="2026-12-29T15:03:00+08:00")

    # 预计用时口径与非正用时
    bad_duration = copy.deepcopy(base)
    bad_duration[0]["duration_min"] = 0
    with pytest.raises(Err):
        anon.generate(bad_duration, timestamp="2026-12-29T15:04:00+08:00")

    # 用时口径仅允许「参考值」；精准路线须显式来源与标识且不冒充参考值
    with pytest.raises(Err, match="参考值"):
        anon.generate(base, time_basis="实时导航", timestamp="2026-12-29T15:05:00+08:00")
    with pytest.raises(Err, match="来源"):
        anon.generate(base, precise_route={"route_id": "r1"},
                      timestamp="2026-12-29T15:06:00+08:00")
    with pytest.raises(Err, match="参考值"):
        anon.generate(base, precise_route={"source": "synthetic-route", "route_id": "r1",
                                           "time_basis": "参考值"},
                      timestamp="2026-12-29T15:07:00+08:00")
    ok = anon.generate(base, precise_route={"source": "synthetic-route", "route_id": "r1",
                                            "time_basis": "精准路线"},
                       timestamp="2026-12-29T15:08:00+08:00")
    assert ok["itinerary"]["time_basis"] == mod.TIME_BASIS_REFERENCE
    assert ok["itinerary"]["precise_route"]["route_id"] == "r1"

    # 假设可展示可修改、不伪装成已确认事实
    anon.set_assumptions(["未给出时长，按半日参考排线"], confirmed=False)
    assert anon.to_dict()["assumptions"][0]["confirmed"] is False
    assert anon.to_dict()["assumptions"][0]["editable"] is True
    with pytest.raises(Err, match="假设"):
        anon.set_assumptions(["已确认用户只有两小时"], confirmed=True)


def test_weather_backup_only_replaces_main_itinerary_on_adoption():
    """雨天备选仅预览不改主行程；用户采纳后才替换。"""
    mod = _state_mod()
    state = mod.ItineraryState("s013-weather")
    main = _stops("北京", BEIJING_OUTDOOR)
    state.generate(main, timestamp="2026-12-29T16:00:00+08:00")
    backup = _stops("北京", BEIJING_INDOOR + ["合成中山公园"])
    preview = state.set_weather_backup(backup, reason="合成雨天预报",
                                       timestamp="2026-12-29T16:01:00+08:00")
    assert preview["action_result"] == "not_executed"
    assert preview["reason"]
    assert state.to_dict()["weather_backup"]["adopted"] is False
    assert [s["name"] for s in state.stops] == [s["name"] for s in main]

    adopted = state.adopt_weather_backup(timestamp="2026-12-29T16:02:00+08:00")
    assert adopted["action_result"] == "executed"
    assert state.to_dict()["weather_backup"]["adopted"] is True
    assert [s["name"] for s in state.stops] == [s["name"] for s in backup]

    # 跨城雨天备选同样被城市一致规则拒绝
    with pytest.raises(mod.ItineraryStateError, match="城市"):
        state.set_weather_backup(_stops("上海", ["合成人民公园"]),
                                 timestamp="2026-12-29T16:03:00+08:00")


def test_logged_in_session_itinerary_roundtrip_and_offline_guard():
    """登录用户会话可序列化随 sessions.itinerary 持久化；离线守卫阻断真实 HTTP。"""
    import httpx

    mod = _state_mod()
    state = mod.ItineraryState("s013-logged", user_id="u013", city="北京")
    base = _stops("北京", BEIJING_OUTDOOR)
    state.generate(base, timestamp="2026-12-29T17:00:00+08:00")
    state.apply_manual_override(
        target="stops.order", before=base, after=[base[1], base[0], base[2]],
        timestamp="2026-12-29T17:01:00+08:00",
    )
    snapshot = state.to_dict()
    restored = mod.ItineraryState.from_dict(snapshot)
    assert restored.to_dict() == snapshot
    assert restored.resolve_strong_intent()["timestamp"] == "2026-12-29T17:01:00+08:00"
    assert restored.persist is True
    with pytest.raises(RuntimeError, match="禁止真实 HTTP"):
        httpx.get("https://example.invalid/013/forecast")
