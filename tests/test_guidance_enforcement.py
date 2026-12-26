"""T008：引导策略编排集成与硬策略兜底（guidance-eval 契约 C1/C3）

守住的边界：
  - 正常两轮/多轮：guided 与 baseline 的模型调用次序与次数完全一致
    （extract → reply → extract → reply，不新增模型调用）；
  - 模型回复含「你想去哪个城市」纯反问 → 服务端确定性替换为含 ≥2 选项的
    策略话术，不额外调用模型；
  - 明确排行程不被追问策略压制（既有强制补调/工具白名单照常）；
  - 工具被拦后的无 tools 重问路径、最终兜底路径都不吐违规纯反问（FR-005）；
  - 不支持城市硬拦截回复、机构智能体接管回复不被引导策略覆盖；
  - conv.guidance 记录决策，但 to_dict()/public_profile 不泄露（C9）。

零真实 LLM / 网络副作用：LLM 全 Fake，库走 tmp_db。
"""
import json
from types import SimpleNamespace

import pytest

from app.services import conversation as convo


class FakeLLM:
    """按剧本回话：json_chat 走 extract 队列（dict = 恒定），chat_raw 走 replies 队列"""

    def __init__(self, extract=None, replies=None):
        self.extracts = list(extract) if isinstance(extract, list) else extract or {}
        self.replies = list(replies or [])
        self.calls = []                      # (kind, messages, kwargs)

    def json_chat(self, messages, **kw):
        self.calls.append(("extract", messages, kw))
        if isinstance(self.extracts, list):
            return self.extracts.pop(0) if self.extracts else {}
        return self.extracts

    def chat_raw(self, messages, **kw):
        self.calls.append(("reply", messages, kw))
        if self.replies:
            return self.replies.pop(0)
        return SimpleNamespace(content="（默认回复）", tool_calls=None)


def text_msg(content):
    return SimpleNamespace(content=content, tool_calls=None)


def tool_msg(name, args=None, content=""):
    return SimpleNamespace(
        content=content,
        tool_calls=[SimpleNamespace(
            function=SimpleNamespace(name=name,
                                     arguments=json.dumps(args or {})))])


class FakeRegionAgent:
    """机构智能体桩：answer 恒成功"""

    def __init__(self, region="北京", text="北京本地由我来答：故宫值得一看。"):
        self.name = "文旅助手"
        self.team_name = "北京文旅局"
        self.region = region
        self.kind = "bureau"
        self._text = text

    def answer(self, user_text, context=None):
        return SimpleNamespace(text=self._text, degraded=False)


@pytest.fixture(autouse=True)
def _clean_anon():
    convo._ANON_SESSIONS.clear()
    yield
    convo._ANON_SESSIONS.clear()


# ── 正常多轮：调用次序与次数在两种模式下一致 ──

def _run_two_turn_script(mode):
    """跑两轮剧本。

    ⚠️ 匿名会话是**同一对象**（store._ANON_SESSIONS 存引用），
    第二轮会原地改写第一轮的 Conversation —— 所以这里在每轮结束后
    立刻快照本轮的 guidance 与回复文本，避免被下一轮覆盖。
    """
    fake = FakeLLM(
        extract=[{"primary": "恢复/逃离"}, {"hours": "一天"}],
        replies=[
            text_msg("听起来想放松一下。大概能玩多久呢？"),
            text_msg("好，一天时间。要不要看看给你排的行程？"),
        ])
    c1 = convo.chat(None, "太累了想出去走走", llm=fake, strategy_mode=mode)
    snap1 = {"guidance": (dict(c1.guidance) if c1.guidance else None),
             "assistant": c1.messages[-1]["content"],
             "ready": c1.ready}
    c2 = convo.chat(c1.session_id, "能玩一天", llm=fake, strategy_mode=mode)
    snap2 = {"guidance": (dict(c2.guidance) if c2.guidance else None),
             "assistant": c2.messages[-1]["content"],
             "ready": c2.ready}
    return fake, snap1, snap2


def test_two_turns_call_order_and_count_identical_between_modes(seed_beijing):
    fb, _, _ = _run_two_turn_script("baseline")
    fg, _, _ = _run_two_turn_script("guided")
    kinds_b = [k for k, _, _ in fb.calls]
    kinds_g = [k for k, _, _ in fg.calls]
    assert kinds_b == kinds_g == ["extract", "reply", "extract", "reply"]
    # guided 不新增模型调用（SC-001：差值 = 0）
    assert len(fb.calls) == len(fg.calls)


def test_two_turns_reply_texts_unchanged_when_model_compliant(seed_beijing):
    """模型回复本身合规时，guided 不改写用户可见文本（与 baseline 一致）"""
    _, b1, b2 = _run_two_turn_script("baseline")
    _, g1, g2 = _run_two_turn_script("guided")
    assert [b1["assistant"], b2["assistant"]] == [g1["assistant"], g2["assistant"]]
    assert b2["ready"] and g2["ready"]


def test_guided_writes_decision_and_baseline_writes_none(seed_beijing):
    _, b1, b2 = _run_two_turn_script("baseline")
    assert b1["guidance"] is None and b2["guidance"] is None
    _, g1, g2 = _run_two_turn_script("guided")
    assert g1["guidance"] is not None
    assert g1["guidance"]["strategy_mode"] == "guided"
    assert g1["guidance"]["strategy_version"] == "guided.v1"
    assert g1["guidance"]["action"] == "offer_scene_options"
    assert g2["guidance"]["action"] == "confirm_and_propose"


def test_guided_reply_prompt_appends_strategy_instructions(seed_beijing):
    """guided 时回复 prompt 追加策略指令；baseline 输出与改造前一致"""
    fake = FakeLLM(extract={}, replies=[text_msg("你好呀")])
    convo.chat(None, "想去哪都行", llm=fake, strategy_mode="guided")
    guided_msgs = fake.calls[1][1]

    fake2 = FakeLLM(extract={}, replies=[text_msg("你好呀")])
    convo.chat(None, "想去哪都行", llm=fake2, strategy_mode="baseline")
    baseline_msgs = fake2.calls[1][1]

    # baseline：除对话历史外结构不变，无策略指令
    assert all("引导策略" not in m["content"] for m in baseline_msgs)
    # guided：多了一条策略 system 指令，且原有事实诚实/城市边界规则仍在
    assert len(guided_msgs) == len(baseline_msgs) + 1
    extra = [m for m in guided_msgs if m not in baseline_msgs]
    assert len(extra) == 1 and extra[0]["role"] == "system"
    assert "引导策略" in extra[0]["content"]
    system_main = guided_msgs[0]["content"]
    assert "不要编造事实" in system_main
    assert "明确要求" in system_main


# ── 纯反问目的地 → 服务端确定性替换 ──

def test_pure_destination_question_replaced_with_options(seed_beijing):
    fake = FakeLLM(extract={}, replies=[text_msg("你想去哪个城市？我帮你安排。")])
    conv = convo.chat(None, "想出去走走但不知道去哪", llm=fake, strategy_mode="guided")

    final = conv.messages[-1]["content"]
    assert "你想去哪个城市" not in final
    assert final.count("可以选") >= 2
    assert final.strip()
    # 替换不新增模型调用：extract + 一次 reply
    assert [k for k, _, _ in fake.calls] == ["extract", "reply"]
    assert conv.guidance["forbid_open_destination_question"] is True


def test_baseline_keeps_violating_reply(seed_beijing):
    """baseline 保持改造前行为：违规纯反问原样返回（对照组）"""
    fake = FakeLLM(extract={}, replies=[text_msg("你想去哪个城市？我帮你安排。")])
    conv = convo.chat(None, "想出去走走但不知道去哪", llm=fake, strategy_mode="baseline")
    assert "你想去哪个城市" in conv.messages[-1]["content"]
    assert conv.guidance is None


def test_variant_violation_phrases_replaced(seed_beijing):
    for reply in ("想去哪里玩呢？", "你想去哪个城市玩？", "说说你想去哪儿？"):
        fake = FakeLLM(extract={}, replies=[text_msg(reply)])
        conv = convo.chat(None, "去哪都行，你推荐", llm=fake, strategy_mode="guided")
        final = conv.messages[-1]["content"]
        assert "想去哪" not in final and "你想去哪个城市" not in final
        assert final.count("可以选") >= 2


# ── 明确排行程不被追问压制 ──

def test_explicit_generate_not_suppressed_and_no_extra_calls(seed_beijing):
    script = dict(extract={"primary": "成就/完成", "hours": 8},
                  replies=[text_msg("好的，知道了。")])

    def run(mode):
        fake = FakeLLM(extract=script["extract"],
                       replies=[text_msg("好的，知道了。")])
        return fake, convo.chat(None, "帮我排个行程，就在北京",
                                llm=fake, strategy_mode=mode)

    fb, cb = run("baseline")
    fg, cg = run("guided")
    assert [k for k, _, _ in fb.calls] == [k for k, _, _ in fg.calls]
    assert len(cg.tool_calls) == 1
    assert cg.tool_calls[0]["name"] == "generate_itinerary"
    assert cg.guidance["action"] == "respect_explicit_command"
    # 回复不是问卷式追问
    assert "可以选" not in cg.messages[-1]["content"]
    assert "排" in cg.messages[-1]["content"]
    assert cb.messages[-1]["content"] == cg.messages[-1]["content"]


# ── 工具被拦后重问路径 ──

def test_intercepted_tool_reask_no_violation_in_guided(seed_beijing):
    fake = FakeLLM(
        extract={},
        replies=[
            tool_msg("generate_itinerary"),          # 无生成意图 → 白名单拦掉
            text_msg("你想去哪个城市？"),             # 重问还吐违规纯反问
        ])
    conv = convo.chat(None, "故宫是谁建的呀", llm=fake, strategy_mode="guided")

    final = conv.messages[-1]["content"]
    assert "你想去哪个城市" not in final
    assert final.count("可以选") >= 2
    # 调用次数与 baseline 一致：extract + reply + 重问 reply
    fake_b = FakeLLM(
        extract={},
        replies=[tool_msg("generate_itinerary"), text_msg("你想去哪个城市？")])
    convo.chat(None, "故宫是谁建的呀", llm=fake_b, strategy_mode="baseline")
    assert [k for k, _, _ in fake.calls] == [k for k, _, _ in fake_b.calls]


def test_intercepted_tool_reask_compliant_reply_kept(seed_beijing):
    fake = FakeLLM(
        extract={"primary": "恢复/逃离"},
        replies=[
            tool_msg("generate_itinerary"),
            text_msg("想放松的话，可以选「安静自然」或者「城市散步」。"),
        ])
    conv = convo.chat(None, "太累了想出去走走", llm=fake, strategy_mode="guided")
    # 合规回复原样保留（含「或者」方向内容，非纯反问）
    assert conv.messages[-1]["content"].startswith("想放松的话")


# ── 最终兜底路径不吐违规纯反问 ──

def test_final_fallback_reply_enforced_in_guided(seed_beijing):
    """模型空正文 → _substantive_fallback 会吐「想去哪个城市」→ guided 必须替换"""
    fake = FakeLLM(extract={"primary": "恢复/逃离", "hours": 8},
                   replies=[text_msg("")])
    conv = convo.chat(None, "想放松，能玩一天", llm=fake, strategy_mode="guided")

    final = conv.messages[-1]["content"]
    assert "想去哪个城市" not in final
    assert final.strip()
    # 首轮信息极全但未达轮数门槛 → 确认并邀请推进，不反问目的地
    assert ("排" in final) or ("补充" in final)


def test_baseline_final_fallback_unchanged(seed_beijing):
    """baseline 下该兜底保持改造前文本（对照组）"""
    fake = FakeLLM(extract={"primary": "恢复/逃离", "hours": 8},
                   replies=[text_msg("")])
    conv = convo.chat(None, "想放松，能玩一天", llm=fake, strategy_mode="baseline")
    assert "想去哪个城市" in conv.messages[-1]["content"]


def test_guided_multi_gap_reply_replaced_with_single_topic(seed_beijing):
    fake = FakeLLM(extract={"primary": "恢复/逃离"},
                   replies=[text_msg("大概能玩多久？谁一起去？预算多少？")])
    conv = convo.chat(None, "太累了想出去走走", llm=fake, strategy_mode="guided")
    final = conv.messages[-1]["content"]
    assert "预算" not in final
    assert final.strip()


# ── 数据边界硬拦截 / 机构接管不被覆盖 ──

def test_unsupported_city_block_not_overridden(seed_beijing):
    fake = FakeLLM(extract={"destination": "上海", "primary": "探索/新奇"},
                   replies=[text_msg("上海好玩的可多了！")])
    conv = convo.chat(None, "我想去上海玩", llm=fake, strategy_mode="guided")

    final = conv.messages[-1]["content"]
    assert "还查不了" in final           # 既有数据边界话术原样
    assert final.count("可以选") < 2     # 不被策略话术覆盖
    # 决策仍被记录（供评估），但未替换边界回复
    assert conv.guidance is not None
    assert conv.tool_calls == []


def test_region_agent_reply_not_overridden(seed_beijing):
    agent = FakeRegionAgent()
    fake = FakeLLM(extract={}, replies=[text_msg("你想去哪个城市？")])
    conv = convo.chat(None, "北京有什么好玩的呀", llm=fake,
                      region_agent=agent, strategy_mode="guided")

    assert conv.messages[-1]["content"] == "北京本地由我来答：故宫值得一看。"
    assert conv.messages[-1].get("source", {}).get("region") == "北京"
    assert conv.guidance is not None


def test_region_agent_degraded_falls_back_to_enforced_local_reply(seed_beijing):
    """机构降级 → 回到本地回复，此时本地回复同样遵守策略。
    本轮决策是 answer_user_question（用户在问事实）→ 兜底替换为
    「回答优先」的合规话术，同样不得吐出纯反问。"""
    agent = FakeRegionAgent()
    agent.answer = lambda *a, **k: SimpleNamespace(text="", degraded=True)
    fake = FakeLLM(extract={}, replies=[text_msg("你想去哪个城市？")])
    conv = convo.chat(None, "北京有什么好玩的呀", llm=fake,
                      region_agent=agent, strategy_mode="guided")
    final = conv.messages[-1]["content"]
    assert "你想去哪个城市" not in final
    assert final.strip()
    # 回答优先的合规兜底：不编造、留轻量推进
    assert "直说" in final or "查不到" in final


# ── 隐私：决策不外泄 ──

def test_guidance_not_leaked_in_public_shapes(seed_beijing):
    fake = FakeLLM(extract={}, replies=[text_msg("你好")])
    conv = convo.chat(None, "想去哪都行", llm=fake, strategy_mode="guided")
    assert conv.guidance is not None

    d = conv.to_dict()
    assert "guidance" not in d
    assert "strategy_mode" not in json.dumps(d, ensure_ascii=False)

    from app.services.conversation.profile import public_profile
    pp = public_profile(conv.profile)
    assert "guidance" not in pp
    assert all(not k.startswith("_") for k in pp)


def test_guidance_mode_respects_config_default(seed_beijing, monkeypatch):
    """strategy_mode=None 回读配置；此处显式传参优先于配置"""
    import importlib

    import app.core.config as cfg
    monkeypatch.setenv("GUIDANCE_STRATEGY", "baseline")
    importlib.reload(cfg)
    try:
        fake = FakeLLM(extract={}, replies=[text_msg("你想去哪个城市？")])
        conv_cfg = convo.chat(None, "想出去走走", llm=fake)   # None → baseline
        assert "你想去哪个城市" in conv_cfg.messages[-1]["content"]

        fake2 = FakeLLM(extract={}, replies=[text_msg("你想去哪个城市？")])
        conv_exp = convo.chat(None, "想出去走走", llm=fake2,
                              strategy_mode="guided")        # 显式覆盖
        assert "你想去哪个城市" not in conv_exp.messages[-1]["content"]
    finally:
        import os
        os.environ.pop("GUIDANCE_STRATEGY", None)
        importlib.reload(cfg)



