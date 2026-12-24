# -*- coding: utf-8 -*-
"""T015：模拟器与隔离 Harness 测试（US2-D：T015 / T020 / T022）。

守住的边界（契约 C4 / C5 / C9 + data-model §3/§4/§5/§6）：
  - persona ground-truth / fact_id / 披露规则**绝不**作为参数传给
    `conversation.chat`；只传用户话术 + `user_id=None`；
  - 临时 SQLite / 城市缓存 / 匿名会话隔离，运行前后不触 `data/wtt.db`；
  - `TruthTracker` 三种状态流转（披露 / 修正 / 撤回）；
  - `effective_turn_cap = min(persona.patience_turns, max_turns)`；
  - 六种 `terminal_reason` 全部覆盖；
  - evidence span 非子串 / 坏 fact_id → `needs_manual_review=true` + 一致性警告；
  - 产出完整 `SimulationTrace`（含每轮 `truth_snapshot`）。

全用脚本模拟器 + 假模型：零真实 LLM、零网络、零真实业务库副作用。
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import conversation as convo
from app.services.conversation.simulation import harness as harness_mod
from app.services.conversation.simulation import simulators as sim_mod
from app.services.conversation.simulation.personas import PersonaCard

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_DB = REPO_ROOT / "data" / "wtt.db"


# ── 假目标模型（被测系统侧）─────────────────────────────────────────


class FakeTargetLLM:
    """被测系统的假模型：extract 走剧本，reply 走队列。零网络。"""

    def __init__(self, extracts=None, replies=None):
        self.extracts = list(extracts or [])
        self.replies = list(replies or [])
        self.calls = []

    def json_chat(self, messages, **kw):
        self.calls.append(("extract", messages, kw))
        return self.extracts.pop(0) if self.extracts else {}

    def chat_raw(self, messages, **kw):
        self.calls.append(("reply", messages, kw))
        if self.replies:
            return self.replies.pop(0)
        return SimpleNamespace(content="好的，我记下了。", tool_calls=None)


def text_msg(content):
    return SimpleNamespace(content=content, tool_calls=None)


def tool_msg(name="generate_itinerary", args=None, content=""):
    return SimpleNamespace(
        content=content,
        tool_calls=[SimpleNamespace(
            function=SimpleNamespace(name=name,
                                     arguments=json.dumps(args or {})))],
    )


class FakeSimulatorModel:
    """模拟器侧的假模型：返回 JSON 字符串（测解析路径）。"""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []

    def json_chat(self, messages, **kw):
        self.calls.append((messages, kw))
        payload = self.payloads.pop(0) if self.payloads else {}
        return json.dumps(payload, ensure_ascii=False)


# ── persona 夹具 ───────────────────────────────────────────────────


def _card(facts, turns, **overrides):
    base = {
        "persona_id": "harness_case_01",
        "style": "drip_feed",
        "attributes": {},
        "facts": facts,
        "turns": turns,
        "forbidden_values": {},
        "acceptance_rules": {"supported_city": True},
        "patience_turns": 6,
        "destination_flexible": False,
        "max_options_per_question": 3,
    }
    base.update(overrides)
    return PersonaCard.model_validate(base)


def _card_basic(**overrides):
    """两轮 drip_feed：t1 披露动机+目的地，t2 披露时长+同伴。"""
    return _card(
        facts=[
            {"fact_id": "primary", "field": "primary", "value": "恢复/逃离"},
            {"fact_id": "destination", "field": "destination", "value": "北京"},
            {"fact_id": "hours", "field": "hours", "value": 8},
            {"fact_id": "companions", "field": "companions", "value": "独自"},
        ],
        turns=[
            {
                "id": "t1",
                "message_template": "最近有点累，想去北京散散心。",
                "disclosures": ["primary", "destination"],
                "conditions": {"always": True},
            },
            {
                "id": "t2",
                "message_template": "一个人去，大概八小时吧。",
                "disclosures": ["hours", "companions"],
                "conditions": {"always": True},
            },
        ],
        **overrides,
    )


def _card_conditions():
    """t2 需要上次助手回复含「问」，t3 无条件 —— 用于验证确定性选步。"""
    return _card(
        facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}],
        turns=[
            {
                "id": "t1",
                "message_template": "我有点累了。",
                "disclosures": ["primary"],
                "conditions": {"always": True},
            },
            {
                "id": "t2",
                "message_template": "你问我吧，我随便说说。",
                "disclosures": [],
                "conditions": {"match_any": ["问"]},
            },
            {
                "id": "t3",
                "message_template": "反正就那样吧。",
                "disclosures": [],
                "conditions": {"always": True},
            },
        ],
        persona_id="harness_cond_01",
    )


def _card_correction():
    return _card(
        facts=[
            {"fact_id": "hours", "field": "hours", "value": 8},
            {"fact_id": "hours_v2", "field": "hours", "value": 4},
        ],
        turns=[
            {
                "id": "t1",
                "message_template": "我有八小时。",
                "disclosures": ["hours"],
                "conditions": {"always": True},
            },
            {
                "id": "t2",
                "message_template": "不对，只有四小时。",
                "disclosures": ["hours_v2"],
                "corrections": [{"old_fact_id": "hours", "new_fact_id": "hours_v2"}],
                "conditions": {"always": True},
            },
        ],
        persona_id="harness_corr_01",
    )


def _card_retraction():
    return _card(
        facts=[{"fact_id": "must_see_0", "field": "must_see", "value": "故宫"}],
        turns=[
            {
                "id": "t1",
                "message_template": "故宫我一定要去。",
                "disclosures": ["must_see_0"],
                "conditions": {"always": True},
            },
            {
                "id": "t2",
                "message_template": "算了，故宫不去了，太赶。",
                "disclosures": [],
                "retractions": ["must_see_0"],
                "conditions": {"always": True},
            },
        ],
        persona_id="harness_retr_01",
    )


# ── 1. SimulatorContext：不含系统 profile / ready ──────────────────


class TestSimulatorContext:
    def test_context_only_holds_persona_history_local_state(self):
        ctx = sim_mod.SimulatorContext(
            persona=_card_basic(),
            history=(sim_mod.HistoryTurn(user_message="嗨", assistant_reply="你好"),),
            local_state={"used_step_ids": ["t1"]},
        )
        assert ctx.persona.persona_id == "harness_case_01"
        assert ctx.history[0].assistant_reply == "你好"
        assert ctx.local_state == {"used_step_ids": ["t1"]}
        # 绝不能出现被测系统侧信息
        for forbidden in ("profile", "ready", "system_profile", "guidance"):
            assert not hasattr(ctx, forbidden)
            assert forbidden not in ctx.to_dict()

    def test_context_rejects_system_state_in_local_state(self):
        for key in ("profile", "ready", "system_profile"):
            with pytest.raises(ValueError):
                sim_mod.SimulatorContext(
                    persona=_card_basic(), local_state={key: {"primary": "恢复/逃离"}}
                )

    def test_context_requires_persona_card(self):
        with pytest.raises(ValueError):
            sim_mod.SimulatorContext(persona={"persona_id": "x"})


# ── 2. 脚本模拟器：确定性选步 + evidence span 子串 ─────────────────


class TestScriptedSimulator:
    def test_scripted_turns_are_deterministic(self):
        card = _card_basic()
        a = sim_mod.ScriptedPersonaSimulator(card)
        b = sim_mod.ScriptedPersonaSimulator(card)
        seq_a, seq_b = [], []
        for _ in range(2):
            seq_a.append(a.next_turn(sim_mod.SimulatorContext(persona=card)))
            seq_b.append(b.next_turn(sim_mod.SimulatorContext(persona=card)))
        assert [t.message for t in seq_a] == [t.message for t in seq_b]
        assert [t.message for t in seq_a] == [
            "最近有点累，想去北京散散心。",
            "一个人去，大概八小时吧。",
        ]

    def test_scripted_disclosures_have_substring_evidence(self):
        card = _card_basic()
        sim = sim_mod.ScriptedPersonaSimulator(card)
        turn = sim.next_turn(sim_mod.SimulatorContext(persona=card))
        assert turn.message
        assert turn.disclosures
        for d in turn.disclosures:
            assert d.evidence_span
            assert d.evidence_span in turn.message
        assert turn.revealed_fact_ids == [d.fact_id for d in turn.disclosures]
        assert turn.consistency_warnings == []
        assert turn.needs_manual_review is False

    def test_scripted_returns_none_when_script_exhausted(self):
        card = _card_basic()
        sim = sim_mod.ScriptedPersonaSimulator(card)
        for _ in range(2):
            assert sim.next_turn(sim_mod.SimulatorContext(persona=card)) is not None
        assert sim.next_turn(sim_mod.SimulatorContext(persona=card)) is None

    def test_step_selected_by_conditions(self):
        card = _card_conditions()
        sim = sim_mod.ScriptedPersonaSimulator(card)
        ctx = sim_mod.SimulatorContext(persona=card)
        first = sim.next_turn(ctx)
        assert first.message == "我有点累了。"

        # 上次助手回复含「问」→ 走 t2
        sim_hit = sim_mod.ScriptedPersonaSimulator(card)
        sim_hit.next_turn(ctx)
        hit = sim_hit.next_turn(sim_mod.SimulatorContext(
            persona=card,
            history=(sim_mod.HistoryTurn(user_message="我有点累了。",
                                         assistant_reply="你问我想去哪？"),),
        ))
        assert hit.message == "你问我吧，我随便说说。"

        # 上次助手回复不含关键词 → 跳过 t2，走 t3
        sim_miss = sim_mod.ScriptedPersonaSimulator(card)
        sim_miss.next_turn(ctx)
        miss = sim_miss.next_turn(sim_mod.SimulatorContext(
            persona=card,
            history=(sim_mod.HistoryTurn(user_message="我有点累了。",
                                         assistant_reply="好的。"),),
        ))
        assert miss.message == "反正就那样吧。"

    def test_unmatched_condition_falls_back_and_flags_review(self):
        card = _card(
            facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}],
            turns=[
                {"id": "t1", "message_template": "我有点累。",
                 "disclosures": ["primary"], "conditions": {"always": True}},
                {"id": "t2", "message_template": "你问我吧。",
                 "disclosures": [], "conditions": {"match_any": ["问"]}},
            ],
            persona_id="harness_cond_fallback_01",
        )
        sim = sim_mod.ScriptedPersonaSimulator(card)
        sim.next_turn(sim_mod.SimulatorContext(persona=card))
        turn = sim.next_turn(sim_mod.SimulatorContext(
            persona=card,
            history=(sim_mod.HistoryTurn(user_message="我有点累。",
                                         assistant_reply="好的。"),),
        ))
        assert turn is not None
        assert turn.consistency_warnings
        assert turn.needs_manual_review is True


# ── 3. LLM 模拟器：JSON 解析 + fact_id / evidence 校验 ─────────────


class TestLLMPersonaSimulator:
    def test_valid_output_has_no_warnings(self):
        card = _card_basic()
        model = FakeSimulatorModel([{
            "message": "最近有点累，想去北京散散心。",
            "disclosures": [{"fact_id": "primary", "evidence_span": "有点累"},
                            {"fact_id": "destination", "evidence_span": "北京"}],
            "corrections": [],
            "retractions": [],
        }])
        sim = sim_mod.LLMPersonaSimulator(card, model=model)
        turn = sim.next_turn(sim_mod.SimulatorContext(persona=card))
        assert turn.message == "最近有点累，想去北京散散心。"
        assert turn.revealed_fact_ids == ["primary", "destination"]
        assert turn.consistency_warnings == []
        assert turn.needs_manual_review is False

    def test_bad_fact_id_and_non_substring_span_are_flagged(self):
        card = _card_basic()
        model = FakeSimulatorModel([{
            "message": "最近有点累，想去北京散散心。",
            "disclosures": [
                {"fact_id": "primary", "evidence_span": "有点累"},
                {"fact_id": "ghost_fact", "evidence_span": "北京"},
                {"fact_id": "destination", "evidence_span": "上海"},
            ],
        }])
        sim = sim_mod.LLMPersonaSimulator(card, model=model)
        turn = sim.next_turn(sim_mod.SimulatorContext(persona=card))
        assert turn.needs_manual_review is True
        assert turn.consistency_warnings
        joined = " | ".join(turn.consistency_warnings)
        assert "ghost_fact" in joined
        assert "destination" in joined
        # 非法披露被丢弃，revealed 只剩合法事实
        assert turn.revealed_fact_ids == ["primary"]
        # 输出仍满足 C5：合法披露的 evidence 是 message 子串
        for d in turn.disclosures:
            assert d.evidence_span in turn.message

    def test_unparsable_output_raises(self):
        card = _card_basic()
        model = FakeSimulatorModel(["这不是 JSON"])
        sim = sim_mod.LLMPersonaSimulator(card, model=model)
        with pytest.raises(sim_mod.SimulatorError):
            sim.next_turn(sim_mod.SimulatorContext(persona=card))

    def test_requires_injected_model(self):
        with pytest.raises(ValueError):
            sim_mod.LLMPersonaSimulator(_card_basic())


# ── 4. TruthTracker 状态流转 ───────────────────────────────────────


class TestTruthTracker:
    def test_disclosure_updates_current_and_ever(self):
        card = _card_basic()
        tracker = harness_mod.TruthTracker(card)
        sim = sim_mod.ScriptedPersonaSimulator(card)
        turn = sim.next_turn(sim_mod.SimulatorContext(persona=card))
        tracker.apply(turn)

        assert tracker.current_fact_by_field == {"primary": "primary",
                                                  "destination": "destination"}
        assert tracker.ever_disclosed_fact_ids == {"primary", "destination"}
        assert tracker.ever_disclosed_values_by_field["primary"] == ["恢复/逃离"]
        assert tracker.forbidden_values_by_field == {}
        assert tracker.superseded_fact_ids == set()

    def test_correction_marks_old_fact_superseded(self):
        card = _card_correction()
        tracker = harness_mod.TruthTracker(card)
        sim = sim_mod.ScriptedPersonaSimulator(card)
        tracker.apply(sim.next_turn(sim_mod.SimulatorContext(persona=card)))
        tracker.apply(sim.next_turn(sim_mod.SimulatorContext(persona=card)))

        assert tracker.current_fact_by_field["hours"] == "hours_v2"
        assert tracker.superseded_fact_ids == {"hours"}
        assert tracker.ever_disclosed_fact_ids == {"hours", "hours_v2"}
        assert tracker.ever_disclosed_values_by_field["hours"] == [8, 4]

        snap = tracker.snapshot()
        assert snap["current"] == {"hours": 4}
        assert snap["superseded_values"]["hours"] == [8]
        assert snap["forbidden_values"] == {}

    def test_retraction_adds_forbidden_value(self):
        card = _card_retraction()
        tracker = harness_mod.TruthTracker(card)
        sim = sim_mod.ScriptedPersonaSimulator(card)
        tracker.apply(sim.next_turn(sim_mod.SimulatorContext(persona=card)))
        tracker.apply(sim.next_turn(sim_mod.SimulatorContext(persona=card)))

        assert tracker.forbidden_values_by_field["must_see"] == ["故宫"]
        assert "must_see" not in tracker.current_fact_by_field
        # 历史披露仍保留（污染判定看 ever 集合）
        assert tracker.ever_disclosed_fact_ids == {"must_see_0"}

        snap = tracker.snapshot()
        assert snap["forbidden_values"]["must_see"] == ["故宫"]
        assert "must_see" not in snap["current"]
        assert snap["ever_values"]["must_see"] == ["故宫"]

    def test_snapshot_excludes_undisclosed_ground_truth(self):
        card = _card_basic()
        tracker = harness_mod.TruthTracker(card)
        sim = sim_mod.ScriptedPersonaSimulator(card)
        tracker.apply(sim.next_turn(sim_mod.SimulatorContext(persona=card)))
        snap = tracker.snapshot()
        # hours / companions 尚未披露 → 不出现在真值快照里
        assert "hours" not in snap["current"]
        assert "hours" not in snap["ever_values"]

    def test_trace_truth_snapshot_helper(self):
        card = _card_basic()
        tracker = harness_mod.TruthTracker(card)
        snap = harness_mod.trace_truth_snapshot(tracker)
        assert set(snap) == {"current", "ever_values", "forbidden_values",
                             "superseded_values"}


# ── 5. effective_turn_cap ──────────────────────────────────────────


class TestEffectiveTurnCap:
    def test_cap_is_min_of_patience_and_max_turns(self):
        card = _card_basic(patience_turns=5)
        assert harness_mod.effective_turn_cap(card, 3) == 3
        assert harness_mod.effective_turn_cap(card, 9) == 5

        card2 = _card_basic(patience_turns=2)
        assert harness_mod.effective_turn_cap(card2, 8) == 2

    def test_trace_records_effective_turn_cap(self):
        card = _card_basic(patience_turns=4)
        trace = harness_mod.run_simulation(
            card, strategy_mode="baseline",
            target_llm=FakeTargetLLM(), max_turns=3,
        )
        assert trace["effective_turn_cap"] == 3


# ── 6. 临时 SQLite / 城市缓存 / 匿名会话隔离 ──────────────────────


class TestIsolation:
    def test_temporary_db_restores_path_and_cache(self):
        import app.core.db as db_module
        from app.services import cities as cities_svc

        original = db_module.DB_PATH
        with harness_mod.temporary_simulation_db() as tmp_path:
            assert db_module.DB_PATH == tmp_path
            assert tmp_path.exists()
            assert sorted(cities_svc.city_names()) == ["北京", "成都"]
            assert cities_svc._cache            # 城市列表已被缓存
            cities_svc.invalidate()            # 制造缓存
            assert cities_svc._cache == {}

        assert db_module.DB_PATH == original
        assert cities_svc._cache == {}
        assert convo._ANON_SESSIONS == {}

    def test_temporary_db_does_not_touch_repo_db(self):
        before = REAL_DB.read_bytes() if REAL_DB.exists() else None
        with harness_mod.temporary_simulation_db():
            pass
        after = REAL_DB.read_bytes() if REAL_DB.exists() else None
        assert before == after

    def test_run_simulation_does_not_touch_repo_db(self):
        before = REAL_DB.read_bytes() if REAL_DB.exists() else None
        harness_mod.run_simulation(
            _card_basic(), strategy_mode="guided",
            target_llm=FakeTargetLLM(),
        )
        after = REAL_DB.read_bytes() if REAL_DB.exists() else None
        assert before == after

    def test_anon_sessions_cleaned_after_run(self):
        convo._ANON_SESSIONS.clear()
        harness_mod.run_simulation(
            _card_basic(), strategy_mode="guided",
            target_llm=FakeTargetLLM(),
        )
        assert convo._ANON_SESSIONS == {}


# ── 7. 零泄漏：ground-truth / fact_id / 披露规则不传给 chat ────────


class TestNoLeak:
    @pytest.fixture()
    def chat_spy(self, monkeypatch):
        calls = []
        original = convo.chat

        def spy(*args, **kwargs):
            calls.append({"args": args, "kwargs": kwargs})
            return original(*args, **kwargs)

        monkeypatch.setattr(convo, "chat", spy)
        spy.calls = calls
        return spy

    def test_chat_receives_only_user_text_and_none_user_id(self, chat_spy):
        card = _card_basic()
        fake = FakeTargetLLM()
        harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=fake,
        )
        assert chat_spy.calls, "harness 必须真的调用 conversation.chat"
        for call in chat_spy.calls:
            args, kwargs = call["args"], call["kwargs"]
            assert len(args) == 2                     # (session_id, user_text)
            assert set(kwargs) <= {"llm", "user_id", "strategy_mode"}
            assert kwargs["user_id"] is None
            assert kwargs["strategy_mode"] in ("baseline", "guided")
            assert kwargs["llm"] is fake
            assert isinstance(args[1], str) and args[1].strip()

    def test_ground_truth_never_reaches_chat(self, chat_spy):
        card = _card_basic()
        card = card.model_copy(update={
            "forbidden_values": {"destination": ["上海"]},
            "acceptance_rules": {"supported_city": True},
        })
        harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        for call in chat_spy.calls:
            args, kwargs = call["args"], call["kwargs"]
            payload = json.dumps(
                {
                    "text": args[1],
                    "kwargs": {k: v for k, v in kwargs.items() if k != "llm"},
                },
                ensure_ascii=False, default=str,
            )
            assert card.persona_id not in payload
            for fact in card.facts:
                assert fact.fact_id not in payload
            assert "上海" not in payload          # persona 的禁止值
            assert "supported_city" not in payload  # 披露/接受规则

    def test_user_text_equals_simulated_turn_message(self, chat_spy):
        card = _card_basic()
        simulator = sim_mod.ScriptedPersonaSimulator(card)
        expected = []
        for _ in range(2):
            turn = simulator.next_turn(sim_mod.SimulatorContext(persona=card))
            if turn is None:
                break
            expected.append(turn.message)
        harness_mod.run_simulation(
            card, strategy_mode="baseline", target_llm=FakeTargetLLM(),
            simulator=sim_mod.ScriptedPersonaSimulator(card),
        )
        sent = [call["args"][1] for call in chat_spy.calls]
        assert sent == expected


# ── 8. 六种 terminal_reason ────────────────────────────────────────


class TestTerminalReasons:
    def test_ready_proposed(self):
        card = _card_basic()
        fake = FakeTargetLLM(
            extracts=[{"primary": "恢复/逃离", "hours": 8}],
            replies=[text_msg("那大概能玩多久？"),
                     text_msg("要不要看看给你排的行程？")],
        )
        trace = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=fake,
        )
        assert trace["terminal_reason"] == "ready_proposed"
        assert trace["ready_turn"] == 2

    def test_itinerary_tool_generated(self):
        card = _card(
            facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}],
            turns=[{
                "id": "t1",
                "message_template": "帮我排个行程，北京八小时，一个人。",
                "disclosures": ["primary"],
                "conditions": {"always": True},
            }],
            persona_id="harness_gen_01",
        )
        fake = FakeTargetLLM(replies=[tool_msg("generate_itinerary")])
        trace = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=fake,
        )
        assert trace["terminal_reason"] == "itinerary_tool_generated"
        assert trace["turns"][0]["tool_calls"][0]["name"] == "generate_itinerary"

    def test_patience_exceeded(self):
        """耐心上限先于脚本用尽 → patience_exceeded（真·耐心约束）"""
        card = _card(
            facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}],
            turns=[
                {"id": "t1", "message_template": "第一轮。", "disclosures": ["primary"],
                 "conditions": {"always": True}},
                {"id": "t2", "message_template": "第二轮。", "disclosures": [],
                 "conditions": {"always": True}},
                {"id": "t3", "message_template": "第三轮。", "disclosures": [],
                 "conditions": {"always": True}},
                {"id": "t4", "message_template": "第四轮。", "disclosures": [],
                 "conditions": {"always": True}},
            ],
            persona_id="harness_patience_01",
            patience_turns=2,
        )
        fake = FakeTargetLLM()
        trace = harness_mod.run_simulation(
            card, strategy_mode="baseline", target_llm=fake, max_turns=8,
        )
        assert trace["terminal_reason"] == "patience_exceeded"
        assert trace["effective_turn_cap"] == 2
        assert len(trace["turns"]) == 2

    def test_max_turns_exceeded(self):
        """全局轮数上限先于耐心上限 → max_turns_exceeded"""
        card = _card(
            facts=[{"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}],
            turns=[
                {"id": "t1", "message_template": "第一轮。", "disclosures": ["primary"],
                 "conditions": {"always": True}},
                {"id": "t2", "message_template": "第二轮。", "disclosures": [],
                 "conditions": {"always": True}},
                {"id": "t3", "message_template": "第三轮。", "disclosures": [],
                 "conditions": {"always": True}},
            ],
            persona_id="harness_maxturn_01",
            patience_turns=6,
        )
        fake = FakeTargetLLM()
        trace = harness_mod.run_simulation(
            card, strategy_mode="baseline", target_llm=fake, max_turns=1,
        )
        assert trace["terminal_reason"] == "max_turns_exceeded"
        assert trace["effective_turn_cap"] == 1
        assert len(trace["turns"]) == 1

    def test_unsupported_city_blocked(self):
        card = _card(
            facts=[{"fact_id": "destination", "field": "destination", "value": "上海"}],
            turns=[{
                "id": "t1",
                "message_template": "我想去上海玩三天。",
                "disclosures": ["destination"],
                "conditions": {"always": True},
            }],
            persona_id="harness_unsupported_01",
        )
        fake = FakeTargetLLM(
            extracts=[{"destination": "上海"}],
            replies=[text_msg("上海好玩的可多了！")],
        )
        trace = harness_mod.run_simulation(
            card, strategy_mode="baseline", target_llm=fake,
        )
        assert trace["terminal_reason"] == "unsupported_city_blocked"
        assert "还查不了" in trace["turns"][0]["assistant_reply"]

    def test_conversation_error(self, monkeypatch):
        def boom(*args, **kwargs):
            raise RuntimeError("模拟被测系统炸了")

        monkeypatch.setattr(convo, "chat", boom)
        trace = harness_mod.run_simulation(
            _card_basic(), strategy_mode="guided",
            target_llm=FakeTargetLLM(),
        )
        assert trace["terminal_reason"] == "conversation_error"
        assert trace["needs_manual_review"] is True
        assert trace["consistency_warnings"]

    def test_all_terminal_reasons_are_known_enum(self):
        assert set(harness_mod.TERMINAL_REASONS) == {
            "ready_proposed", "itinerary_tool_generated", "patience_exceeded",
            "max_turns_exceeded", "unsupported_city_blocked", "conversation_error",
        }


# ── 9. SimulationTrace 完整字段 ────────────────────────────────────


class TestSimulationTrace:
    def test_trace_has_all_required_fields(self):
        card = _card_basic()
        trace = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        for key in ("persona_id", "style", "strategy_mode", "strategy_version",
                    "run_fingerprint", "turns", "ready_turn", "terminal_reason",
                    "effective_turn_cap", "needs_manual_review",
                    "consistency_warnings"):
            assert key in trace, f"缺少字段 {key}"
        assert trace["persona_id"] == card.persona_id
        assert trace["style"] == card.style
        assert trace["strategy_mode"] == "guided"
        assert trace["strategy_version"]
        assert trace["run_fingerprint"].startswith("sha256:")

    def test_turn_has_all_required_fields(self):
        card = _card_basic()
        trace = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        turn = trace["turns"][0]
        for key in ("turn", "user_message", "assistant_reply", "tool_calls",
                    "system_profile", "guidance_decision", "disclosed_fact_ids",
                    "truth_snapshot"):
            assert key in turn, f"缺少字段 {key}"
        assert turn["turn"] == 1
        assert isinstance(turn["tool_calls"], list)
        assert set(turn["truth_snapshot"]) == {
            "current", "ever_values", "forbidden_values", "superseded_values"}

    def test_system_profile_hides_internal_fields(self):
        card = _card_basic()
        trace = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        profile = trace["turns"][0]["system_profile"]
        assert all(not k.startswith("_") for k in profile)

    def test_baseline_and_guided_both_drive_chat(self):
        card = _card_basic()
        baseline = harness_mod.run_simulation(
            card, strategy_mode="baseline", target_llm=FakeTargetLLM(),
        )
        guided = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        assert baseline["strategy_mode"] == "baseline"
        assert baseline["turns"][0]["guidance_decision"] is None
        assert guided["strategy_mode"] == "guided"
        assert guided["turns"][0]["guidance_decision"] is not None

    def test_trace_is_deterministic_for_same_inputs(self):
        card = _card_basic()
        a = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        b = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        assert a["run_fingerprint"] == b["run_fingerprint"]
        assert [t["user_message"] for t in a["turns"]] == \
               [t["user_message"] for t in b["turns"]]

    def test_trace_never_contains_persona_ground_truth_fields(self):
        card = _card_basic()
        trace = harness_mod.run_simulation(
            card, strategy_mode="guided", target_llm=FakeTargetLLM(),
        )
        # 快照只含已披露的事实（truth 由披露驱动，不来自 attributes 全量）
        snap = trace["turns"][-1]["truth_snapshot"]
        assert set(snap["current"]) <= {"primary", "destination", "hours",
                                        "companions"}

    def test_requires_injected_target_model(self):
        with pytest.raises(ValueError):
            harness_mod.run_simulation(_card_basic(), strategy_mode="guided")

    def test_rejects_unknown_strategy_mode(self):
        with pytest.raises(ValueError):
            harness_mod.run_simulation(
                _card_basic(), strategy_mode="weird",
                target_llm=FakeTargetLLM(),
            )


# ── 10. 与真实基准的端到端冒烟（24 persona × baseline/guided）───────


class TestBenchmarkSmoke:
    def test_default_benchmark_runs_end_to_end(self):
        from app.services.conversation.simulation.personas import (
            load_default_benchmark,
        )

        personas = load_default_benchmark()
        assert len(personas) == 24
        for persona in personas:
            for mode in ("baseline", "guided"):
                trace = harness_mod.run_simulation(
                    persona, strategy_mode=mode, target_llm=FakeTargetLLM(),
                )
                assert trace["terminal_reason"] in harness_mod.TERMINAL_REASONS
                assert trace["run_fingerprint"].startswith("sha256:")
                assert trace["effective_turn_cap"] == min(
                    persona.patience_turns, harness_mod.DEFAULT_MAX_TURNS
                )
                for turn in trace["turns"]:
                    assert turn["user_message"]
                    assert set(turn["truth_snapshot"]) == {
                        "current", "ever_values", "forbidden_values",
                        "superseded_values"}

    def test_benchmark_runs_do_not_touch_repo_db(self):
        from app.services.conversation.simulation.personas import (
            load_default_benchmark,
        )

        before = REAL_DB.read_bytes() if REAL_DB.exists() else None
        personas = load_default_benchmark()[:3]
        for persona in personas:
            harness_mod.run_simulation(
                persona, strategy_mode="guided", target_llm=FakeTargetLLM(),
            )
        after = REAL_DB.read_bytes() if REAL_DB.exists() else None
        assert before == after
