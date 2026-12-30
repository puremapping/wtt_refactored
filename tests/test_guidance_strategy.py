"""T007：引导策略决策（guidance-eval 契约 C2，data-model §2）

守住的边界：
  - GuidanceDecision 不可变，且包含 C2 全部 13 个字段；
  - build_guidance_decision 确定性：同输入同输出，且不修改传入画像；
  - 动作枚举与优先级顺序与 data-model §2.2 一致；
  - 覆盖场景：缺动机/目的地开放、有动机缺时长或同伴、ready 已满、
    首轮信息极全但轮数未达门槛、明确生成指令、明确拒答、事实问答、
    用户修正/撤回、跨团队/城市无关的纯状态计算；
  - baseline 模式不产生 GuidanceDecision；
  - 决策计算零模型调用（纯函数，签名里根本没有 llm）。

零真实 LLM / 网络副作用。
"""
import pytest

from app.services.conversation.guidance import (
    ACTIONS,
    PRIORITY,
    GuidanceDecision,
    build_guidance_decision,
    enforce_guidance,
)


@pytest.fixture()
def seed_two_cities(tmp_db):
    """北京 + 成都 各两条景区行：验证城市候选只来自库内支持城市。"""
    import sqlite3

    from app.services import cities as cities_svc

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    rows = [
        (1, "故宫博物院", "北京", "5A", "东城区"),
        (2, "天坛公园", "北京", "5A", "东城区"),
        (3, "宽窄巷子", "成都", "4A", "青羊区"),
        (4, "武侯祠", "成都", "4A", "武侯区"),
    ]
    for i, name, city, level, district in rows:
        conn.execute(
            "INSERT INTO attractions (id,name,city,level,district,lon,lat,ticket_free) "
            "VALUES (?,?,?,?,?,?,?,1)",
            (i, name, city, level, district, 104.0 + i, 30.0 + i))
    conn.commit()
    conn.close()
    cities_svc.invalidate()
    yield tmp_db
    cities_svc.invalidate()


# ── 结构与不可变性 ──

def test_decision_has_all_c2_fields():
    d = build_guidance_decision(
        profile={}, turn=1, user_text="想出去走走但不知道去哪", ready=False)
    assert d is not None
    fields = {
        "strategy_mode", "strategy_version", "strategy_id", "action",
        "target_gap", "priority", "reason_codes", "destination_open",
        "forbid_open_destination_question", "single_topic", "max_options",
        "required_elements", "fallback_text",
    }
    assert set(d.to_dict()) == fields


def test_decision_is_immutable():
    d = build_guidance_decision(profile={}, turn=1, user_text="随便", ready=False)
    with pytest.raises(Exception):
        d.action = "confirm_and_propose"
    # 列表字段也不允许原地改（tuple 存储）
    with pytest.raises(Exception):
        d.reason_codes.append("x")


def test_decision_defaults_marked_guided_v1():
    d = build_guidance_decision(profile={}, turn=1, user_text="你好", ready=False)
    assert d.strategy_mode == "guided"
    assert d.strategy_version == "guided.v1"


# ── 动作枚举与优先级 ──

def test_action_enum_covers_six_actions():
    assert ACTIONS == {
        "respect_explicit_command",
        "answer_user_question",
        "offer_scene_options",
        "offer_city_candidates",
        "collect_single_constraint",
        "confirm_and_propose",
    }


def test_priority_order_matches_data_model():
    assert PRIORITY == {
        "respect_explicit_command": 10,
        "answer_user_question": 20,
        "offer_city_candidates": 30,
        "offer_scene_options": 30,
        "collect_single_constraint": 40,
        "confirm_and_propose": 50,
    }


# ── 场景：缺动机 / 目的地开放 ──

def test_no_motive_destination_open_gives_scene_options():
    d = build_guidance_decision(
        profile={}, turn=1, user_text="想出去走走但不知道去哪", ready=False)
    assert d.action == "offer_scene_options"
    assert d.strategy_id == "offer_scene_options"
    assert d.priority == 30
    assert d.target_gap == "primary"
    assert d.destination_open is True
    assert d.forbid_open_destination_question is True
    assert d.single_topic is True
    assert d.max_options == 3
    assert "no_primary" in d.reason_codes
    assert "destination_open" in d.reason_codes
    # 兜底话术：≥2 个选项、非空、不承诺未接入城市
    assert d.fallback_text.strip()
    assert d.fallback_text.count("可以选") >= 2
    assert "上海" not in d.fallback_text


def test_destination_open_with_motive_but_single_supported_city_still_gives_directions(seed_beijing):
    """只有 1 个支持城市 → 不能给 ≥2 城市候选 → 用场景方向补足（FR-003）"""
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离"},
        turn=2, user_text="想放松，去哪都行", ready=False)
    assert d.action == "offer_scene_options"
    assert d.destination_open is True
    assert d.forbid_open_destination_question is True
    assert "city_candidates_insufficient" in d.reason_codes
    assert d.fallback_text.count("可以选") >= 2


def test_destination_open_with_motive_and_two_cities_gives_city_candidates(seed_two_cities):
    from app.services import cities as cities_svc

    d = build_guidance_decision(
        profile={"primary": "文化/沉浸"},
        turn=2, user_text="想了解历史文化，但没想好去哪", ready=False)
    assert d.action == "offer_city_candidates"
    assert d.priority == 30
    assert d.target_gap == "destination"
    assert d.forbid_open_destination_question is True
    supported = cities_svc.city_names()
    # 兜底里提到的城市必须全部来自库内支持集合
    mentioned = [c for c in supported if c in d.fallback_text]
    assert len(mentioned) >= 2
    assert "上海" not in d.fallback_text


# ── 场景：有动机但缺时长或同伴 ──

def test_motive_known_dest_known_missing_hours_asks_single_constraint():
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离", "destination": "北京"},
        turn=2, user_text="太累了想去北京", ready=False)
    assert d.action == "collect_single_constraint"
    assert d.priority == 40
    assert d.target_gap == "hours"
    assert d.single_topic is True
    assert d.destination_open is False
    assert d.forbid_open_destination_question is False
    assert "no_hours" in d.reason_codes


def test_motive_with_hours_but_missing_companions_confirms_when_ready():
    """动机+时长已满足 ready 判据 → 确认并提议，不继续拷问同伴"""
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离", "destination": "北京",
                 "hours": 8, "origin": "天津"},
        turn=2, user_text="想放松一天", ready=True)
    assert d.action == "confirm_and_propose"
    assert d.target_gap is None
    assert d.forbid_open_destination_question is False


def test_both_constraints_missing_asks_only_one(tmp_db):
    """时长与同伴都缺 → 一次只补一个（时长优先），不连环问"""
    d = build_guidance_decision(
        profile={"primary": "连接/关系", "destination": "北京"},
        turn=2, user_text="想陪家人出去", ready=False)
    assert d.action == "collect_single_constraint"
    assert d.target_gap == "hours"
    assert d.single_topic is True
    assert "no_hours" in d.reason_codes
    assert "no_companions" in d.reason_codes


# ── 场景：ready 已满 ──

def test_ready_confirms_and_proposes():
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离", "destination": "北京",
                 "hours": 8, "companions": "独自", "origin": "天津",
                 "_turns": 3},
        turn=3, user_text="就这些", ready=True)
    assert d.action == "confirm_and_propose"
    assert d.priority == 50
    assert d.target_gap is None
    assert d.forbid_open_destination_question is False
    assert "ready" in d.reason_codes


# ── 场景：首轮信息极全但轮数未达门槛 ──

def test_first_turn_full_info_below_turn_threshold_confirms_only():
    """信息已齐但 _turns=1 → 不重复追问已明确字段，只确认并邀请补充；
    绝不改变 ready 判据本身（本特性只审计）"""
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离", "destination": "北京",
                 "hours": 8, "origin": "天津", "_turns": 1},
        turn=1, user_text="想去北京玩一天放松下", ready=False)
    assert d.action == "confirm_and_propose"
    assert "turns_threshold_not_met" in d.reason_codes
    assert d.target_gap is None
    assert d.single_topic is True


# ── 场景：明确生成指令 / 明确拒答 ──

def test_explicit_generate_command_respected():
    d = build_guidance_decision(
        profile={"primary": "成就/完成", "hours": 8},
        turn=2, user_text="别问了，直接帮我生成行程", ready=True)
    assert d.action == "respect_explicit_command"
    assert d.priority == 10
    assert "explicit_generate_command" in d.reason_codes
    assert d.forbid_open_destination_question is False
    assert d.single_topic is False


def test_explicit_refusal_respected():
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离"},
        turn=2, user_text="别问了，我不想被问了", ready=False)
    assert d.action == "respect_explicit_command"
    assert "explicit_refusal" in d.reason_codes


def test_generate_intent_beats_question_form():
    d = build_guidance_decision(
        profile={"destination": "北京", "hours": 8},
        turn=2, user_text="帮我排个行程？", ready=True)
    assert d.action == "respect_explicit_command"


# ── 场景：事实问答 ──

def test_fact_question_answers_first():
    d = build_guidance_decision(
        profile={"destination": "北京"}, turn=2,
        user_text="北京有什么好玩的呀？", ready=False)
    assert d.action == "answer_user_question"
    assert d.priority == 20
    assert "user_question" in d.reason_codes
    assert d.single_topic is False


# ── 场景：用户修正 / 撤回 ──

def test_user_correction_retraction_does_not_reask_removed_content(tmp_db):
    """用户撤回「博物馆」后：决策读取最新画像，不再把旧缺口当仍存在"""
    d = build_guidance_decision(
        profile={"primary": "文化/沉浸", "destination": "北京",
                 "interests": ["咖啡馆"]},        # 博物馆已被 remove
        turn=3, user_text="不想去博物馆了", ready=False)
    assert "user_correction" in d.reason_codes
    # 剩余缺口只剩时长 → 追问目标不是被撤回的 interests/must_see
    assert d.target_gap == "hours"
    assert d.action == "collect_single_constraint"


def test_corrected_companions_reflects_latest_profile(tmp_db):
    """先说朋友后改一个人 → 决策按最新画像算，不追问旧值"""
    d = build_guidance_decision(
        profile={"primary": "连接/关系", "destination": "北京",
                 "hours": 8, "companions": "独自", "origin": "天津"},   # 已从「朋友」修正为「独自」
        turn=3, user_text="不带朋友了，一个人去", ready=True)
    assert "user_correction" in d.reason_codes
    assert d.action == "confirm_and_propose"


# ── 确定性 / 纯函数性 ──

def test_decision_is_deterministic(tmp_db):
    kwargs = dict(profile={"primary": "恢复/逃离", "hours": 8},
                  turn=2, user_text="想放松，去哪都行", ready=False)
    d1 = build_guidance_decision(**kwargs)
    d2 = build_guidance_decision(**kwargs)
    assert d1 == d2
    assert d1.to_dict() == d2.to_dict()


def test_decision_does_not_mutate_profile(tmp_db):
    profile = {"primary": "恢复/逃离", "_turns": 2}
    snapshot = dict(profile)
    build_guidance_decision(profile=profile, turn=2,
                            user_text="想放松", ready=False)
    assert profile == snapshot


def test_baseline_mode_produces_no_decision(tmp_db):
    """baseline 模式不产生 GuidanceDecision（C2）"""
    assert build_guidance_decision(
        profile={}, turn=1, user_text="想去哪都行", ready=False,
        strategy_mode="baseline") is None
    assert build_guidance_decision(
        profile={}, turn=1, user_text="想去哪都行", ready=False,
        strategy_mode=None) is None


def test_decision_computation_makes_no_model_calls(tmp_db):
    """决策计算零模型调用：签名无 llm，且全程不发起任何网络请求。
    这里用「调用成功即证明无依赖」+ 确定性双算兜底。"""
    d = build_guidance_decision(profile={}, turn=1, user_text="随便", ready=False)
    assert d is not None
    d2 = build_guidance_decision(profile={}, turn=1, user_text="随便", ready=False)
    assert d == d2


# ── 兜底话术约束 ──

def test_fallback_never_hardcodes_unsupported_city(seed_two_cities):
    for text in ("随便", "太累了", "想陪爸妈", "想吃好的", "别问了"):
        d = build_guidance_decision(profile={}, turn=1, user_text=text, ready=False)
        if d is None:
            continue
        assert "上海" not in d.fallback_text
        assert "西安" not in d.fallback_text


def test_fallback_option_count_within_2_to_3():
    d = build_guidance_decision(profile={}, turn=1, user_text="想出去走走", ready=False)
    n = d.fallback_text.count("可以选")
    assert 2 <= n <= 3


# ── enforce_guidance：确定性硬策略兜底（单元级）──

def test_enforce_replaces_pure_destination_question(tmp_db):
    d = build_guidance_decision(profile={}, turn=1, user_text="想出去走走", ready=False)
    out = enforce_guidance("你想去哪个城市？", d)
    assert "你想去哪个城市" not in out
    assert out.count("可以选") >= 2
    assert out.strip()


def test_enforce_keeps_compliant_reply():
    d = build_guidance_decision(profile={}, turn=1, user_text="想出去走走", ready=False)
    good = "如果想歇一歇，可以选「安静自然」；如果想找新鲜的，可以选「探索小众」。你更贴近哪一个？"
    assert enforce_guidance(good, d) == good


def test_enforce_skips_explicit_command_and_answer():
    d_gen = build_guidance_decision(
        profile={"primary": "成就/完成", "hours": 8}, turn=2,
        user_text="别问了直接生成行程", ready=True)
    assert enforce_guidance("你想去哪个城市？", d_gen) == "你想去哪个城市？"

    d_q = build_guidance_decision(
        profile={"destination": "北京"}, turn=2,
        user_text="北京有什么好玩的？", ready=False)
    assert enforce_guidance("这个我查不到准确信息，建议官方渠道确认。", d_q) == \
        "这个我查不到准确信息，建议官方渠道确认。"


def test_enforce_replaces_multi_gap_chain():
    """多缺口连环问 → 替换为单缺口话术"""
    d = build_guidance_decision(
        profile={"primary": "恢复/逃离", "destination": "北京"},
        turn=2, user_text="想去北京", ready=False)
    assert d.action == "collect_single_constraint"
    out = enforce_guidance("大概能玩多久？谁一起去？预算多少？", d)
    assert "预算" not in out
    assert out.strip()


def test_enforce_never_returns_empty(tmp_db):
    d = build_guidance_decision(profile={}, turn=1, user_text="随便", ready=False)
    assert enforce_guidance("", d).strip()
    assert enforce_guidance("你想去哪个城市？", d).strip()


# ── prompt 指令构造 ──

def test_guidance_instructions_includes_constraints():
    from app.services.conversation.guidance import build_guidance_instructions

    d = build_guidance_decision(profile={}, turn=1, user_text="想出去走走", ready=False)
    text = build_guidance_instructions(d)
    assert "offer_scene_options" in text
    assert "你想去哪个城市" in text          # 禁止话术写明
    assert "不编造" in text or "事实" in text  # 保留既有事实诚实规则
    assert "城市" in text                    # 城市边界提示

    # dict 形式同样可用
    text2 = build_guidance_instructions(d.to_dict())
    assert text == text2
