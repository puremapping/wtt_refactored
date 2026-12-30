"""I3-C：出发地（origin）纳入已获知信息清单缺口与引导策略（反馈第 54/58 条后端部分）

覆盖任务书 specs/014-frontend-presentation/dispatches/I3C-origin-guidance-backend.md：

  - build_known_info_view：origin 有值正常进 groups；缺失时作为**非阻塞**
    缺口进 missing（blocking_ready=False，优先级低于既有四字段），
    既有四字段的条件与优先级不变；
  - build_guidance_decision：guided 模式下其余缺口齐/接近齐而 origin 缺失时，
    允许 collect_single_constraint 单一话题按需询问一次（不阻塞 ready、
    不重复追问、拒绝/忽略即止）；strategy_mode != "guided" 绝不问 origin；
  - 纯函数：零 LLM、零网络、零 DB；同输入同输出；不改入参。

零真实 LLM、零网络、零真实 data/wtt.db。
"""
from app.services.conversation.guidance import (
    ORIGIN_ASKED_KEY,
    build_guidance_decision,
    mark_origin_asked,
)
from app.services.conversation.known_info import build_known_info_view

_FULL = {"primary": "恢复/逃离", "destination": "北京",
         "hours": 8, "companions": "独自"}


def _gap_fields(view):
    return [m["field"] for m in view["missing"]]


# ── 清单视图：origin 有值进 groups ──

def test_origin_with_value_goes_into_groups():
    """origin 有值 → 正常进 groups（scalar、可编辑、中文 label）。"""
    view = build_known_info_view({"origin": "天津", "destination": "北京"})
    group = next(g for g in view["groups"] if g["field"] == "origin")
    assert group["label"] == "出发地"
    assert group["kind"] == "scalar"
    assert group["value"] == "天津"
    assert group["editable"] is True
    assert "origin" not in _gap_fields(view)


# ── 清单视图：origin 缺失 → 非阻塞低优先级缺口 ──

def test_missing_origin_is_nonblocking_lowest_priority_gap():
    """origin 缺失进 missing：blocking_ready=False，优先级低于既有四字段。"""
    view = build_known_info_view(dict(_FULL))
    gaps = {m["field"]: m for m in view["missing"]}
    assert set(gaps) == {"origin"}
    assert gaps["origin"]["label"] == "出发地"
    assert gaps["origin"]["blocking_ready"] is False
    # 既有四字段优先级为 1-4（另见 test_origin_priority_is_five_below_existing_four）
    assert gaps["origin"]["priority"] > 4


def test_origin_priority_is_five_below_existing_four():
    """空画像：既有四字段优先级 1-4 不变，origin 恒为 5 且排最后。"""
    view = build_known_info_view({})
    prio = {m["field"]: m["priority"] for m in view["missing"]}
    assert prio["primary"] == 1
    assert prio["hours"] == 2
    assert prio["companions"] == 3
    assert prio["destination"] == 4
    assert prio["origin"] == 5
    order = _gap_fields(view)
    assert order[-1] == "origin"
    assert order == sorted(order, key=lambda f: prio[f])


def test_existing_four_field_conditions_unchanged():
    """既有四字段条件与优先级不变；origin 有值时 missing 为空。"""
    view = build_known_info_view({**_FULL, "origin": "天津"})
    assert view["missing"] == []

    # 占位词 origin 视为缺失（与 destination 同一清洗判据）
    view2 = build_known_info_view({**_FULL, "origin": "未知"})
    assert _gap_fields(view2) == ["origin"]


# ── 引导决策：guided 模式按需询问一次 ──

def test_guided_asks_origin_when_rest_complete():
    """其余缺口齐/接近齐且目的地已定、origin 缺失 → 单一话题问 origin。"""
    d = build_guidance_decision(
        profile=dict(_FULL), turn=3, user_text="就这些", ready=True,
        strategy_mode="guided")
    assert d.action == "collect_single_constraint"
    assert d.target_gap == "origin"
    assert d.priority == 40
    assert d.single_topic is True
    assert d.forbid_open_destination_question is False
    assert "no_origin" in d.reason_codes
    assert d.fallback_text.strip()
    assert "出发" in d.fallback_text


def test_guided_asks_origin_in_near_ready_case_too():
    """齐/接近齐（动机+时长，同伴未给）且目的地已定 → 也可问 origin。"""
    profile = {"primary": "恢复/逃离", "destination": "北京", "hours": 8}
    d = build_guidance_decision(
        profile=profile, turn=2, user_text="想放松一下", ready=False,
        strategy_mode="guided")
    assert d.target_gap == "origin"
    assert d.action == "collect_single_constraint"


def test_origin_not_asked_while_other_gaps_exist(tmp_db):
    """既有缺口未齐（缺动机 / 目的地开放）→ 不问 origin，既有分支不变。"""
    d = build_guidance_decision(
        profile={}, turn=1, user_text="想出去走走", ready=False)
    assert d.target_gap == "primary"

    d2 = build_guidance_decision(
        profile={"primary": "恢复/逃离"}, turn=2,
        user_text="想去哪都行", ready=False)
    assert d2.target_gap == "destination"


def test_origin_not_asked_when_already_answered():
    """origin 有值 → 不再问（回到确认/既有动作）。"""
    d = build_guidance_decision(
        profile={**_FULL, "origin": "天津"}, turn=3,
        user_text="就这些", ready=True)
    assert d.action == "confirm_and_propose"
    assert d.target_gap is None


def test_origin_asked_once_no_repeat_after_mark():
    """已问标记 → 不重复追问（忽略/拒绝即止的判定依据）。"""
    profile = dict(_FULL)
    mark_origin_asked(profile)
    assert profile[ORIGIN_ASKED_KEY] is True
    d = build_guidance_decision(
        profile=profile, turn=4, user_text="随便", ready=True,
        strategy_mode="guided")
    assert d.action == "confirm_and_propose"
    assert d.target_gap is None
    assert "no_origin" not in d.reason_codes


def test_refusal_never_intercepted_by_origin():
    """用户拒绝话术 → respect_explicit_command，origin 分支不触发。"""
    d = build_guidance_decision(
        profile=dict(_FULL), turn=3, user_text="别问了", ready=True)
    assert d.action == "respect_explicit_command"
    assert d.target_gap is None


def test_non_guided_never_asks_origin():
    """strategy_mode != guided（baseline/None）绝不产生 origin 追问。"""
    for mode in ("baseline", None, ""):
        assert build_guidance_decision(
            profile=dict(_FULL), turn=3, user_text="就这些", ready=True,
            strategy_mode=mode) is None


# ── 纯函数 / 不改入参 ──

def test_origin_decision_is_deterministic_and_does_not_mutate_profile():
    profile = dict(_FULL)
    snapshot = dict(profile)
    d1 = build_guidance_decision(profile=profile, turn=3,
                                 user_text="就这些", ready=True)
    d2 = build_guidance_decision(profile=profile, turn=3,
                                 user_text="就这些", ready=True)
    assert d1 == d2
    assert d1.to_dict() == d2.to_dict()
    assert profile == snapshot, "决策函数不得写画像（含 _origin_asked）"


def test_known_info_origin_view_is_deterministic_and_does_not_mutate():
    profile = dict(_FULL)
    snapshot = dict(profile)
    v1 = build_known_info_view(profile, 3, True)
    v2 = build_known_info_view(profile, 3, True)
    assert v1 == v2
    assert profile == snapshot
