"""FIX-C2：R2 真实 GLM 反例回归 —— 覆盖清单豁免缺口与城市候选兜底

纯离线确定性测试：
  - 城市注册表只读 tmp_db 临时库，绝不触碰真实 data/wtt.db；
  - LLM 一律 FakeLLM，零真实模型调用、零网络；
  - 不修改 004 任何既有测试断言。
"""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.services import cities as cities_svc
from app.services import conversation as convo
from app.services.conversation.guidance import (
    GuidanceDecision,
    _CANDIDATE_STRUCTURE_RE,
    _is_pure_destination_question,
    _strip_coverage_clauses,
    build_guidance_decision,
    enforce_guidance,
)

R2_SUPPORTED_CITIES = (
    "长沙", "重庆", "西安", "武汉", "杭州", "成都", "广州", "南京", "北京",
)

# R2 drip_feed_recover_01 | guided | 第 2 轮 模型原始回复
R2_COVERAGE_REPLY = (
    "好的，那我们就可以规划一个紧凑但充实的行程了。"
    "你想要去哪个城市旅行呢？"
    "我目前只有长沙、重庆、西安、武汉、杭州、成都、广州、南京、北京这些城市的数据。"
)

# R2 dest_open_recover_02 | guided | 第 1 轮 模型原始回复
R2_GENERIC_SCENE_REPLY = (
    "想逃离现在的环境，是吗？"
    "你有没有特别想去的城市或者类型的地方？比如山水、古镇或者现代都市。"
)


@pytest.fixture()
def seed_r2_cities(tmp_db):
    """在临时库写入 R2 的 9 个支持城市，城市列表完全来自 cities.city_names()。"""
    import sqlite3

    conn = sqlite3.connect(tmp_db)
    city_rows = []
    cid = 1
    for city in R2_SUPPORTED_CITIES:
        city_rows.append((cid, f"{city}示例景区", city, "4A", "中心区",
                          104.0 + cid, 30.0 + cid))
        cid += 1
    conn.executemany(
        "INSERT INTO attractions (id,name,city,level,district,lon,lat,ticket_free) "
        "VALUES (?,?,?,?,?,?,?,1)",
        city_rows,
    )
    conn.commit()
    conn.close()
    cities_svc.invalidate()
    yield tmp_db
    cities_svc.invalidate()


@pytest.fixture(autouse=True)
def _clean_anon():
    convo._ANON_SESSIONS.clear()
    yield
    convo._ANON_SESSIONS.clear()


def _mentioned_supported(text):
    supported = cities_svc.city_names()
    return [c for c in supported if c in text]


def _city_candidates_decision():
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离"}, turn=1,
        user_text="最近太累了，就想找个地方躲一躲，去哪都行。", ready=False,
        strategy_mode="guided")
    assert d is not None
    assert d.action == "offer_city_candidates"
    assert d.forbid_open_destination_question is True
    return d


# ── 1. 覆盖清单 ≠ 候选：R2 真实话术识别与替换 ──

def test_r2_coverage_list_question_is_pure_destination_question(seed_r2_cities):
    assert _is_pure_destination_question(R2_COVERAGE_REPLY) is True


def test_r2_coverage_list_replaced_by_city_fallback_with_supported_cities(seed_r2_cities):
    d = _city_candidates_decision()
    assert len(_mentioned_supported(d.fallback_text)) >= 2

    out = enforce_guidance(R2_COVERAGE_REPLY, d)
    assert out == d.fallback_text
    assert out != R2_COVERAGE_REPLY
    assert "你想要去哪个城市旅行呢" not in out
    assert len(_mentioned_supported(out)) >= 2


def _confirm_decision():
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离", "hours": 8}, turn=2,
        user_text="大概能玩上八个小时吧。", ready=True, strategy_mode="guided")
    assert d.action == "confirm_and_propose"
    assert d.forbid_open_destination_question is True
    return d


@pytest.mark.parametrize("raw", [
    R2_COVERAGE_REPLY,
    # 中文逗号分隔的 R2 9 城完整覆盖清单
    "你想去哪个城市旅行呢？我目前只有长沙，重庆，西安，武汉，杭州，成都，广州，南京，北京这些城市的数据。",
    # 顿号 + 逗号 + 「以及」混合连接
    "只有北京、成都，以及杭州、南京的数据，你想去哪个城市？",
    # 新增 A：「等 9 个城市」收尾，只点名 2 城，不依赖「数据」
    "你想去哪个城市旅行呢？我目前只有长沙、重庆等 9 个城市，你想先了解哪个？",
    # 新增 B：「这几个城市 / 三个城市」收尾
    "只支持北京、成都、杭州这几个城市，你想去哪个城市？",
    "只有北京、成都、杭州三个城市，你想去哪个？",
    # 新增 C：支持/覆盖声明且中文逗号分隔列表
    "目前支持的城市包括北京，成都，杭州，你想去哪个城市？",
    "覆盖的城市有北京，成都，杭州，你想去哪个城市？",
    # 新增 D：不依赖固定收尾词的覆盖语义
    "只有北京、成都、西安这几个城市，请问你想去哪？",
])
def test_coverage_lists_replaced_with_city_fallback_in_both_actions(seed_r2_cities, raw):
    """覆盖清单在 offer_city_candidates / confirm_and_propose 下均替换为含 ≥2 城市的兜底。"""
    outside = _strip_coverage_clauses(raw)
    assert len(_mentioned_supported(outside)) == 0
    assert _is_pure_destination_question(raw) is True

    d_city = _city_candidates_decision()
    out_city = enforce_guidance(raw, d_city)
    assert out_city == d_city.fallback_text
    assert len(_mentioned_supported(out_city)) >= 2

    d_confirm = _confirm_decision()
    out_confirm = enforce_guidance(raw, d_confirm)
    assert out_confirm != raw and out_confirm.strip()
    assert d_confirm.fallback_text in out_confirm
    assert len(_mentioned_supported(out_confirm)) >= 2


def test_r2_turn2_confirm_decision_also_replaces_coverage_question(seed_r2_cities):
    """与 R2 t2 同动作（confirm_and_propose、目的地开放）下替换结果含 ≥2 支持城市。"""
    d = _confirm_decision()
    out = enforce_guidance(R2_COVERAGE_REPLY, d)
    assert out != R2_COVERAGE_REPLY and out.strip()
    assert d.fallback_text in out
    assert len(_mentioned_supported(out)) >= 2


@pytest.mark.parametrize("reply", [
    "你想去哪个城市旅行？我目前只有北京、成都、杭州这些城市的数据。",
    "你想去哪个城市旅行？我能查的只有北京、成都、杭州的数据。",
    "我目前只有北京、成都、杭州这些城市的数据，你更想去哪个？",
    "你有没有特别想去的城市？",
    "有没有特别想去的地方？",
    "有没有想去的城市吗？",
])
def test_coverage_and_open_destination_variants_detected(seed_r2_cities, reply):
    assert _is_pure_destination_question(reply) is True
    d = _city_candidates_decision()
    assert enforce_guidance(reply, d) == d.fallback_text


# ── 2. 真给候选不误伤 ──

@pytest.mark.parametrize("reply", [
    "北京还是成都，你更想去哪个？",
    "北京、成都二选一，你更想去哪个？",
    "推荐北京或者成都，你想去哪个城市旅行？",
    "我目前只有北京、成都的数据。北京还是成都，你更想去哪个？",
    # 发现 2 反向边界：「只有 A、B 可选/二选一」是真候选，不得按覆盖清单剥离
    "只有北京、成都可选，你想去哪个城市？",
    "只有北京、成都二选一，你想去哪个城市？",
    "你想去哪个城市？我给你两个城市北京、成都，只有这些可选。",
    "只有北京、成都可选，你想去哪个城市的数据？",
    # 第 3 轮阻塞：逗号衔接的「覆盖声明 + 真候选」不得整段吞掉
    "我目前只有北京、成都的数据，北京还是成都，你更想去哪个？",
    "我目前只有北京、成都的数据，推荐北京或者成都，你想去哪个城市？",
    "我目前只有北京、成都的数据，你可以选北京或者成都，你更想去哪个？",
])
def test_real_city_candidates_are_not_replaced(seed_r2_cities, reply):
    outside = _strip_coverage_clauses(reply)
    assert len(_mentioned_supported(outside)) >= 2
    assert _is_pure_destination_question(reply) is False
    d = _city_candidates_decision()
    assert enforce_guidance(reply, d) == reply

    scene_d = build_guidance_decision(
        profile={}, turn=1, user_text="想出去走走，不知道去哪", ready=False)
    assert scene_d.forbid_open_destination_question is True
    assert enforce_guidance(reply, scene_d) == reply


# ── 3. offer_city_candidates 确定性兜底触发边界 ──

def test_offer_city_candidates_generic_scene_direction_replaced(seed_r2_cities):
    """决策要求给城市候选时，拿开放城市追问 + 泛化场景词代替城市候选 → 替换。"""
    d = _city_candidates_decision()
    out = enforce_guidance(R2_GENERIC_SCENE_REPLY, d)
    assert out == d.fallback_text
    assert len(_mentioned_supported(out)) >= 2


def test_offer_city_candidates_non_destination_question_retained(seed_r2_cities):
    """保留边界：非目的地追问（仅确认旅行动机、未追问去哪）不触发城市兜底替换。"""
    d = _city_candidates_decision()
    reply = "听起来你最近压力挺大的，想要通过旅行来放松一下吗？"
    assert enforce_guidance(reply, d) == reply


def test_offer_city_candidates_without_forbid_flag_not_replaced(seed_r2_cities):
    """触发边界：只有 forbid_open_destination_question=True 才启用该候选兜底。"""
    d = replace(_city_candidates_decision(), forbid_open_destination_question=False)
    assert enforce_guidance(R2_GENERIC_SCENE_REPLY, d) == R2_GENERIC_SCENE_REPLY


# ── 4. respect_explicit_command / 非空 / baseline 零变化 ──

@pytest.mark.parametrize("raw", [
    R2_COVERAGE_REPLY,
    "你想去哪个城市？",
    R2_GENERIC_SCENE_REPLY,
    "大概能玩多久？谁一起去？预算多少？",
])
def test_respect_explicit_command_never_overridden(seed_r2_cities, raw):
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离"}, turn=2,
        user_text="别问了，直接帮我生成行程", ready=False)
    assert d.action == "respect_explicit_command"
    assert enforce_guidance(raw, d) == raw
    assert enforce_guidance("", d).strip()


def test_baseline_decision_is_none_and_enforce_passthrough(seed_r2_cities):
    assert build_guidance_decision(
        profile={"primary": "恢复/逃离"}, turn=1,
        user_text="最近太累了，去哪都行", ready=False,
        strategy_mode="baseline") is None
    assert enforce_guidance(R2_COVERAGE_REPLY, None) == R2_COVERAGE_REPLY

    # 即使外部直接构造 strategy_mode="baseline" 的决策对象，enforce_guidance 也不纠偏
    baseline_d = GuidanceDecision(
        strategy_mode="baseline", strategy_version="guided.v1",
        strategy_id="offer_city_candidates", action="offer_city_candidates",
        target_gap="destination", priority=30,
        destination_open=True, forbid_open_destination_question=True,
        fallback_text="不应被使用的兜底")
    assert enforce_guidance(R2_COVERAGE_REPLY, baseline_d) == R2_COVERAGE_REPLY


class _FakeLLM:
    def __init__(self, extract, reply):
        self._extract = extract
        self._reply = reply
        self.calls = []

    def json_chat(self, messages, **kw):
        self.calls.append("extract")
        return dict(self._extract)

    def chat_raw(self, messages, **kw):
        self.calls.append("reply")
        return SimpleNamespace(content=self._reply, tool_calls=None)


def test_baseline_orchestrator_keeps_r2_reply_and_guided_replaces_without_extra_calls(
        seed_r2_cities):
    user_text = "最近太累了，就想找个地方躲一躲，去哪都行。"

    fb = _FakeLLM({"primary": "恢复/逃离"}, R2_COVERAGE_REPLY)
    cb = convo.chat(None, user_text, llm=fb, strategy_mode="baseline")
    assert cb.messages[-1]["content"] == R2_COVERAGE_REPLY
    assert cb.guidance is None
    assert fb.calls == ["extract", "reply"]

    fg = _FakeLLM({"primary": "恢复/逃离"}, R2_COVERAGE_REPLY)
    cg = convo.chat(None, user_text, llm=fg, strategy_mode="guided")
    final = cg.messages[-1]["content"]
    assert final != R2_COVERAGE_REPLY
    assert "你想要去哪个城市旅行呢" not in final
    assert len(_mentioned_supported(final)) >= 2
    assert fg.calls == ["extract", "reply"]
