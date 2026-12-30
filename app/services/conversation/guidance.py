#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引导策略库（guidance-eval 契约 C2/C3，data-model §2）

职责（guidance-eval US1）：
  - GuidanceDecision：不可变决策记录，guided 模式每轮确定性生成，
    baseline 不产生；
  - build_guidance_decision：纯函数决策 —— 只读公开画像 / 轮数 / 本轮
    用户话术，不修改画像、不发起任何模型调用（FR-001）；
  - build_guidance_instructions：给回复 prompt 追加的策略指令（只追加，
    不删既有「事实诚实 / 城市边界 / 明确指令优先 / 简短风格」规则，C3）；
  - enforce_guidance：服务端确定性硬策略兜底（FR-003/FR-005）——
    识别「你想去哪个城市 / 想去哪里玩」式纯反问与多缺口连环问，
    用合规话术替换，绝不新增模型调用。

⚠️ 只读复用 policies.py 的意图白名单（_is_generate_intent），
   不复制其逻辑；城市候选只能来自 cities.city_names()（数据库支持集合），
   场景方向只能映射到七类动机语义 —— 不硬编码任何未接入城市（FR-006）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional, Union

from app.services import cities
from app.services.conversation.itinerary_state import TIME_BASIS_REFERENCE
from app.services.conversation.policies import _is_generate_intent
from app.services.conversation.profile import MOTIVATIONS, _clean_field_value
from wtt_core.profile import is_placeholder

if TYPE_CHECKING:
    from app.services.conversation.models import Conversation

STRATEGY_VERSION = "guided.v1"

# ── 动作枚举与优先级（data-model §2.1/§2.2，数值越小越优先）──

ACTIONS = {
    "respect_explicit_command",
    "answer_user_question",
    "offer_scene_options",
    "offer_city_candidates",
    "collect_single_constraint",
    "confirm_and_propose",
}

PRIORITY = {
    "respect_explicit_command": 10,
    "answer_user_question": 20,
    "offer_city_candidates": 30,
    "offer_scene_options": 30,
    "collect_single_constraint": 40,
    "confirm_and_propose": 50,
}

# ── 话术模式库（全部从动机语义 / 支持城市集合派生，不编造景点能力）──

# 七类动机 → 场景方向短语（映射既有动机语义，FR-006）
_SCENE_OPTIONS = {
    "恢复/逃离": "安静自然",
    "连接/关系": "亲友同行",
    "探索/新奇": "新鲜小众",
    "表达/展示": "拍照出片",
    "成就/完成": "经典打卡",
    "文化/沉浸": "老街古建",
    "美食/感官": "美食街区",
}

# 每个动机的「如果想……」引入语
_SCENE_HINTS = {
    "恢复/逃离": "如果想歇一歇",
    "连接/关系": "如果想有人陪",
    "探索/新奇": "如果想找点新鲜感",
    "表达/展示": "如果想拍点好看的照片",
    "成就/完成": "如果想打卡经典",
    "文化/沉浸": "如果想深入逛逛历史",
    "美食/感官": "如果冲着吃去",
}

# 无动机时给的三个差异鲜明方向（顺序固定 → 确定性）
_DEFAULT_SCENE_ORDER = ("恢复/逃离", "探索/新奇", "美食/感官")

# 城市候选的通用理由（不声称具体景点能力，只描述平台已有数据维度）
_CITY_REASONS = ("省心看经典", "换换节奏慢慢逛", "吃得过瘾")

# ── 用户话术信号 ──

_DEST_OPEN_PHRASES = (
    "不知道去哪", "不知道该去哪", "不知道想去哪", "没想好去哪", "没想好",
    "去哪都行", "哪里都行", "去哪儿都行", "随便", "都行", "不限",
    "你推荐", "你来推荐", "你决定", "你看着办", "听你的",
)

_REFUSAL_PHRASES = (
    "别问了", "不要问了", "不用问了", "不问了", "别再问",
    "不想被问", "别追着问", "不想聊行程", "不想聊了", "别推荐",
    "不想回答", "我自己随便看看",
)

_FACT_QUESTION_MARKERS = (
    "吗", "什么", "哪家", "多少", "几点", "为什么", "凭什么",
    "怎么走", "怎么去", "怎么坐", "哪些", "什么时候", "介绍一下",
    "解释", "推荐理由", "区别",
)

_CORRECTION_MARKERS = (
    "不想去", "不去了", "别去", "去掉", "删掉", "不要了", "不算了",
    "不带", "换一个", "换别的", "改主意", "其实",
)

# 违规「纯目的地反问」识别（FR-003 典型话术；含 R2 真实模型措辞变体）
_FORBIDDEN_DEST_PATTERNS = (
    "你想去哪个城市", "想去哪个城市", "想去哪座城市", "去哪个城市",
    "哪个城市旅行", "哪座城市旅行",
    "你想去哪里玩", "想去哪里玩", "想去哪儿玩", "想去哪玩", "去哪里玩",
    "你想去哪里", "想去哪里", "想去哪儿", "想去哪", "目的地选哪",
    "特别想去的城市", "特别想去的地方",
    "有没有想去的城市", "有没有想去的地方",
)

# 有这些内容说明回复给了方向/候选 → 不算纯反问
_DIRECTION_MARKERS = (
    "可以选", "可以走", "可以逛", "可以看", "或者", "还是", "比如",
    "推荐", "方向", "选项", "选一个", "更想", "要么", "先看", "先聊",
)

# 数据覆盖说明：按「触发词起点 → 下一个询问分句起点 / 句末标点」界定片段，
# 不靠固定收尾词（兼容「这些城市的数据」「等 9 个城市」「这几个城市」等写法），
# 也不在中文逗号/顿号处截断；候选结构由 _CANDIDATE_STRUCTURE_RE 守卫排除。
_COVERAGE_CLAUSE_RE = re.compile(
    r"(?:目前只有|目前支持|能查的只有|只有|仅有|只支持|仅支持|只能查|仅能查"
    r"|支持的城市(?:包括|有)|覆盖的城市(?:包括|有))"
    r"[^\n]*?"
    r"(?=你想先|你更想|你想|请问|你要|去哪|哪个城市|哪个地方|哪一个"
    r"|[。！？!?；;\n]|$)"
)

# 候选结构守卫：含这些词的片段是「二选一/可选/候选/推荐/选项」语义，
# 不是纯数据覆盖声明（逗号衔接「覆盖声明 + 真候选」时保留整段，避免误吞候选）。
_CANDIDATE_STRUCTURE_RE = re.compile(
    r"可选|二选一|二挑一|候选|选择|挑选|还是|或者|推荐|可以选|选项"
)

# 剥离覆盖清单后用于豁免的明确选项/推荐引导：
# 去掉「更想」「还是」——「你更想去哪个」本身只是开放式问句，不代表给了选项。
_OPTION_GUIDANCE_MARKERS = tuple(
    m for m in _DIRECTION_MARKERS if m not in ("更想", "还是")
)

# 多缺口连环问的关键词（collect_single_constraint 的单话题约束）
_GAP_KEYWORDS = (
    "多久", "几个小时", "几天", "多少天", "谁一起", "和谁", "几个人",
    "带娃", "预算", "什么节奏",
)

# ── 硬策略兜底参数 ──

_REQUIRED_ELEMENTS = {
    "offer_scene_options": ["2-3 concrete options", "no unsupported city"],
    "offer_city_candidates": ["2-3 supported cities with short reasons"],
    "collect_single_constraint": ["ask only one gap", "offer 2-3 choices"],
    "confirm_and_propose": ["confirm profile summary", "propose itinerary"],
    "respect_explicit_command": ["no follow-up questionnaire"],
    "answer_user_question": ["answer first", "honest about unknown facts"],
}

# 单话题动作（受「多缺口连环问」替换约束）
_SINGLE_TOPIC_ACTIONS = {
    "offer_scene_options",
    "offer_city_candidates",
    "collect_single_constraint",
}


# ── GuidanceDecision ──

@dataclass(frozen=True)
class GuidanceDecision:
    """C2 决策记录。不可变；reason_codes 等列表字段以 tuple 存储。"""

    strategy_mode: str
    strategy_version: str
    strategy_id: str
    action: str
    target_gap: Optional[str]
    priority: int
    reason_codes: tuple = ()
    destination_open: bool = False
    forbid_open_destination_question: bool = False
    single_topic: bool = False
    max_options: int = 3
    required_elements: tuple = ()
    fallback_text: str = ""

    def to_dict(self) -> dict:
        """C2 JSON 形状：列表字段序列化为 list。"""
        return {
            "strategy_mode": self.strategy_mode,
            "strategy_version": self.strategy_version,
            "strategy_id": self.strategy_id,
            "action": self.action,
            "target_gap": self.target_gap,
            "priority": self.priority,
            "reason_codes": list(self.reason_codes),
            "destination_open": self.destination_open,
            "forbid_open_destination_question": self.forbid_open_destination_question,
            "single_topic": self.single_topic,
            "max_options": self.max_options,
            "required_elements": list(self.required_elements),
            "fallback_text": self.fallback_text,
        }


# ── 话术构造（确定性，从动机语义 / 支持城市集合派生）──

def _scene_fallback(primary: Optional[str]) -> str:
    """给 2–3 个场景方向（FR-003）。有动机时动机方向打头。"""
    order = list(_DEFAULT_SCENE_ORDER)
    if primary in _SCENE_OPTIONS:
        order = [primary] + [m for m in _DEFAULT_SCENE_ORDER if m != primary]
    parts = [f"{_SCENE_HINTS[m]}，可以选「{_SCENE_OPTIONS[m]}」" for m in order[:3]]
    return "；".join(parts) + "。你更贴近哪一个？"


def _city_fallback(primary: Optional[str]) -> str:
    """给 2–3 个已支持城市候选及简短理由（FR-003）。

    ⚠️ 城市只来自 cities.city_names()，理由是通用数据能力描述，
       不编造景点细节 —— 调用前已确认支持城市 >= 2。
    """
    names = [c for c in cities.city_names() if c][:3]
    lead = f"这次想「{primary}」的话，" if primary else ""
    parts = [f"想{_CITY_REASONS[i % len(_CITY_REASONS)]}，可以选「{name}」"
             for i, name in enumerate(names)]
    return lead + "给你几个现成方向：" + "；".join(parts) + "。这些城市的数据都齐，你想先聊哪个？"


def _hours_fallback(primary: Optional[str]) -> str:
    lead = f"明白，这次是「{primary}」。" if primary else "好。"
    return lead + "那你大概能空出多久？可以选半天（4 小时左右），或一整天（8 小时左右）。"


def _companions_fallback(primary: Optional[str]) -> str:
    lead = f"明白，这次是「{primary}」。" if primary else "好。"
    return lead + "这次谁一起去？可以选一个人、约上朋友，或者带上家人。"


# ── I3-C：出发地（origin）按需询问 ──
# 「询问一次、不重复追问」需要跨轮状态：决策函数只读内部标记
# `_origin_asked`（`_` 键，public_profile / known_info 均不暴露）；
# 调用方在选定 target_gap="origin" 后调用 mark_origin_asked() 并随会话
# 画像持久化，用户拒绝或忽略即不再追问。

ORIGIN_ASKED_KEY = "_origin_asked"


def mark_origin_asked(profile: dict) -> None:
    """标记本会话已按需询问过出发地（写内部 `_` 键，不对外暴露）。

    `build_guidance_decision` 是纯函数，只读该标记、绝不写画像；
    持久化由调用方（编排层）完成。未标记时同一画像可能再次命中
    origin 分支——这正是「询问一次」与「忽略即止」的判定依据。
    """
    if isinstance(profile, dict):
        profile[ORIGIN_ASKED_KEY] = True


def _has_origin(profile: dict) -> bool:
    """出发地是否有有效值（占位词/空 → 视为缺失）。"""
    return bool(_clean_field_value(profile.get("origin")))


def _origin_fallback(primary: Optional[str]) -> str:
    lead = f"明白，这次是「{primary}」。" if primary else "好。"
    return (lead + "你打算从哪个城市出发？可以选离家近的城市，"
            "或者先不定出发地。")


def _confirm_fallback(profile: dict, turn_threshold_only: bool) -> str:
    p = profile or {}
    parts = []
    if p.get("primary"):
        parts.append(f"这次是「{p['primary']}」")
    if p.get("hours"):
        parts.append(f"大概 {p['hours']} 小时")
    if p.get("companions"):
        parts.append(f"和{p['companions']}一起")
    summary = "，".join(parts) if parts else "你的想法"
    if turn_threshold_only:
        return (f"听起来信息差不多了：{summary}。\n\n"
                "你可以再补充点别的想法，或者随时让我直接排。")
    return f"那我理解一下：{summary}。\n\n要不要看看给你排的行程？"


# ── 信号判定（纯文本规则，无模型）──

def _is_destination_open(profile: dict, user_text: str) -> bool:
    dest = _clean_field_value(profile.get("destination"))
    if not dest or is_placeholder(dest):
        return True
    # 画像里还有目的地、但用户本轮明确说没想好 → 仍视为目的地开放
    return any(k in user_text for k in _DEST_OPEN_PHRASES)


def _is_fact_question(user_text: str) -> bool:
    t = user_text.strip()
    if not t:
        return False
    if any(k in t for k in _FACT_QUESTION_MARKERS):
        return True
    return t.endswith("？") or t.endswith("?")


def _strip_coverage_clauses(reply: str) -> str:
    """剥离数据覆盖声明片段，保留真正的城市候选表述。

    片段范围 = 覆盖触发词起点到下一个询问分句起点（你想/请问/去哪/哪个城市…）
    或句末标点之前；若片段命中「可选/二选一/候选」等候选结构守卫则原样保留。
    被剥离片段替换为单个空格，避免前后文字误连产生新的城市名或短语。
    """
    if not reply:
        return reply

    def _replace(match) -> str:
        segment = match.group(0)
        if _CANDIDATE_STRUCTURE_RE.search(segment):
            return segment
        return " "

    return _COVERAGE_CLAUSE_RE.sub(_replace, reply)


def _is_pure_destination_question(reply: str) -> bool:
    """识别「只反问目的地、无候选/方向」的违规回复（FR-003）。

    豁免条件：给出 ≥2 个支持城市候选，或给了方向/选项/动机类内容。
    只提 1 个支持城市的开放反问仍算违规（不足 2 个选项）。
    """
    if not reply:
        return False
    if not any(k in reply for k in _FORBIDDEN_DEST_PATTERNS):
        return False
    # ≥2 个支持城市候选 → 不算纯反问；但只出现在数据覆盖清单里的城市不算候选
    outside = _strip_coverage_clauses(reply)
    mentioned = [c for c in cities.city_names() if c in outside]
    if len(mentioned) >= 2:
        return False
    if outside != reply:
        # 存在覆盖清单时，只认清单之外明确的选项/推荐引导，
        # 避免「只有 A、B、C 的数据，你更想去哪个」靠「更想」误豁免。
        return not any(k in outside for k in _OPTION_GUIDANCE_MARKERS)
    # 有方向/选项内容 → 不算纯反问（动机回显不算方向，必须给具体选项）
    if any(k in reply for k in _DIRECTION_MARKERS):
        return False
    return True


def _asks_multiple_gaps(reply: str) -> bool:
    """识别一次抛出多个缺口的连环问（C3：可替换为单缺口话术）。

    ⚠️ 不能只看问号数量：单缺口话术也常带两个问句
       （「大概能空出多久？半天还是一整天？」= 同一话题的选项），
       按「命中的不同缺口关键词 >= 2」判定。
    """
    return sum(1 for k in _GAP_KEYWORDS if k in reply) >= 2


# ── 决策构造 ──

def build_guidance_decision(profile: dict, turn: int, user_text: str,
                            ready: bool,
                            strategy_mode: Optional[str] = "guided"
                            ) -> Optional[GuidanceDecision]:
    """确定性引导决策（FR-001）。

    纯函数：同输入同输出；只读 profile（绝不修改）；零模型调用。
    strategy_mode != "guided" 时返回 None（baseline 不产生决策，C2）。

    I3-C：其余缺口齐/接近齐且目的地已定时，若出发地缺失且未问过
    （`_origin_asked` 标记，见 mark_origin_asked），允许以
    collect_single_constraint 单一话题按需询问一次 origin；
    该分支不阻塞 ready，baseline/纯聊天模式绝不产生。
    """
    if strategy_mode != "guided":
        return None

    p = dict(profile or {})
    text = (user_text or "").strip()

    primary = p.get("primary") if p.get("primary") in MOTIVATIONS else None
    dest_open = _is_destination_open(p, text)
    has_hours = bool(p.get("hours"))
    has_companions = bool(p.get("companions"))
    has_origin = _has_origin(p)
    origin_asked = bool(p.get(ORIGIN_ASKED_KEY))
    # 与 _is_ready 的信息条件对齐：动机 +（时长或同伴）
    full_info = primary is not None and (has_hours or has_companions)

    reasons: list = []
    if dest_open:
        reasons.append("destination_open")
    if primary is None:
        reasons.append("no_primary")
    if primary is not None and not has_hours:
        reasons.append("no_hours")
    if primary is not None and not has_companions:
        reasons.append("no_companions")
    if any(k in text for k in _CORRECTION_MARKERS):
        reasons.append("user_correction")

    # ── 动作选择（按 §2.2 优先级从高到低）──
    generate_intent = _is_generate_intent(text)
    refusal = any(k in text for k in _REFUSAL_PHRASES)
    if generate_intent or refusal:
        action = "respect_explicit_command"
        target_gap = None
        reasons.append("explicit_generate_command" if generate_intent
                       else "explicit_refusal")
    elif _is_fact_question(text):
        action = "answer_user_question"
        target_gap = None
        reasons.append("user_question")
    elif (full_info and not dest_open and not has_origin
            and not origin_asked):
        # I3-C：其余缺口齐/接近齐但出发地缺失 → 以单一话题按需询问一次
        # origin（非阻塞；已问过或用户拒绝/忽略即不再追问）。
        action = "collect_single_constraint"
        target_gap = "origin"
        reasons.append("no_origin")
    elif full_info:
        # 信息已齐（含首轮信息极全但轮数未达门槛）：只确认，不重复追问
        action = "confirm_and_propose"
        target_gap = None
        reasons.append("ready" if ready else "turns_threshold_not_met")
    elif dest_open and primary is not None:
        n_cities = len(cities.city_names())
        if n_cities >= 2:
            action = "offer_city_candidates"
            target_gap = "destination"
        else:
            # 候选城市不足 2 个 → 用其余场景方向补足（FR-003）
            action = "offer_scene_options"
            target_gap = "destination"
            reasons.append("city_candidates_insufficient")
    elif primary is None:
        action = "offer_scene_options"
        target_gap = "primary"
    elif not has_hours:
        action = "collect_single_constraint"
        target_gap = "hours"
    elif not has_companions:
        action = "collect_single_constraint"
        target_gap = "companions"
    else:
        action = "confirm_and_propose"
        target_gap = None
        reasons.append("ready" if ready else "turns_threshold_not_met")

    # ── 话术 ──
    if action == "respect_explicit_command":
        fallback = "好，那我们直接来安排。"
    elif action == "answer_user_question":
        fallback = ("这个问题我查得到就直说，查不到会明说；"
                    "想继续聊行程随时讲。")
    elif action == "offer_city_candidates":
        fallback = _city_fallback(primary)
    elif action == "offer_scene_options":
        fallback = _scene_fallback(primary)
    elif action == "collect_single_constraint":
        if target_gap == "hours":
            fallback = _hours_fallback(primary)
        elif target_gap == "companions":
            fallback = _companions_fallback(primary)
        else:  # origin（I3-C）
            fallback = _origin_fallback(primary)
    else:  # confirm_and_propose
        fallback = _confirm_fallback(
            p, "turns_threshold_not_met" in reasons)

    # 目的地开放是状态硬规则（FR-003）：任何提问型动作都不得只抛开放式
    # 目的地反问；仅「明确执行指令」例外 —— 它的回复不归策略管（FR-004）。
    forbid = dest_open and action != "respect_explicit_command"
    single_topic = action in ("offer_scene_options", "offer_city_candidates",
                              "collect_single_constraint",
                              "confirm_and_propose")

    return GuidanceDecision(
        strategy_mode="guided",
        strategy_version=STRATEGY_VERSION,
        strategy_id=action,
        action=action,
        target_gap=target_gap,
        priority=PRIORITY[action],
        reason_codes=tuple(reasons),
        destination_open=dest_open,
        forbid_open_destination_question=forbid,
        single_topic=single_topic,
        max_options=3,
        required_elements=tuple(_REQUIRED_ELEMENTS[action]),
        fallback_text=fallback,
    )


# ── 用时口径中英文映射（挂账⑨）──────────────────────────────
# ⚠️ itinerary_state.TIME_BASIS_REFERENCE = "参考值"（领域对象口径）
#    session_itineraries.time_basis = 'reference'（持久层存储口径）
#    两者分叉会让 roundtrip 校验炸掉（validate_time_basis 只接受「参考值」）。
#    映射只认这两个确定值，其余一律回落到「参考值」/reference ——
#    绝不静默改写语义，也不把精准路线冒充参考值。

TIME_BASIS_STORAGE_REFERENCE = "reference"

_TIME_BASIS_TO_STORAGE = {
    TIME_BASIS_REFERENCE: TIME_BASIS_STORAGE_REFERENCE,
}

_TIME_BASIS_FROM_STORAGE = {
    TIME_BASIS_STORAGE_REFERENCE: TIME_BASIS_REFERENCE,
    TIME_BASIS_REFERENCE: TIME_BASIS_REFERENCE,
}


def map_time_basis_to_storage(time_basis: Union[str, None]) -> str:
    """领域口径「参考值」→ 持久层口径 'reference'。

    未知值一律回落为 'reference'（与 session_itineraries 默认值一致），
    绝不把精准路线等口径写进持久层冒充参考值。
    """
    key = str(time_basis or TIME_BASIS_REFERENCE).strip()
    if key not in (TIME_BASIS_REFERENCE, TIME_BASIS_STORAGE_REFERENCE):
        raise ValueError("未知行程用时口径，不得冒充参考值")
    return TIME_BASIS_STORAGE_REFERENCE


def map_time_basis_from_storage(time_basis: Union[str, None]) -> str:
    """持久层口径 'reference' → 领域口径「参考值」（ItineraryState 校验用）。

    未知值一律回落为「参考值」，保证 from_dict → validate_time_basis 往返不炸。
    """
    key = str(time_basis or TIME_BASIS_STORAGE_REFERENCE).strip()
    if key not in _TIME_BASIS_FROM_STORAGE:
        raise ValueError("未知行程用时口径，不得冒充参考值")
    return _TIME_BASIS_FROM_STORAGE[key]


# ── prompt 指令构造（C3：只追加，不删既有规则）──

def build_guidance_instructions(
        decision: Union[GuidanceDecision, dict, None]) -> str:
    """给回复 prompt 追加的策略指令段。

    接受 GuidanceDecision 或其 to_dict() 形状；None/空 → 空串（不追加）。
    """
    if decision is None:
        return ""
    d = decision.to_dict() if isinstance(decision, GuidanceDecision) else decision
    if not d.get("action"):
        return ""

    lines = [
        "## 本轮引导策略（服务端生成，请遵循）",
        f"- 动作：{d['action']}（优先级 {d.get('priority', '')}）",
        f"- 目标缺口：{d.get('target_gap') or '无'}",
    ]
    if d.get("single_topic"):
        lines.append("- 一次只聊一个话题，最多问一件事；给选项时每组 2–3 个")
    if d.get("forbid_open_destination_question"):
        lines.append("- **禁止**只抛出「你想去哪个城市 / 想去哪里玩」这类"
                     "无方向的纯目的地反问；必须先给 2–3 个具体场景方向，"
                     "或给出已支持城市内的候选")
    for el in d.get("required_elements") or ():
        lines.append(f"- 要求：{el}")
    lines += [
        "- 城市候选只能来自已支持城市，不得承诺未接入城市的行程",
        "- 既有规则不变：不编造事实 / 只有支持城市的数据 / "
        "用户明确指令优先 / 回复简短（2–3 句）",
    ]
    return "\n".join(lines)


# ── 服务端确定性硬策略兜底（FR-003 / FR-005）──

def _pure_destination_fallback(decision: GuidanceDecision) -> str:
    """纯目的地反问的替换话术，保证非空。

    confirm_and_propose 的默认 fallback 只是确认摘要，本身不含城市候选；
    在覆盖清单冒充候选的反问下，保留原确认话术并拼接确定性城市候选话术，
    使替换结果含 ≥2 个已支持城市，同时保留原 fallback 语义（兼容既有断言）。
    """
    fb = decision.fallback_text or ""
    if decision.action == "confirm_and_propose":
        m = re.search(r"这次是「([^」]+)」", fb)
        city_fb = _city_fallback(m.group(1) if m else None)
        return (fb + "\n" + city_fb).strip() if fb else city_fb
    return fb or _city_fallback(None)


def enforce_guidance(reply: str,
                     decision: Optional[GuidanceDecision]) -> str:
    """对模型回复做硬策略检查与确定性替换。

    规则（C3）：
      - 非 guided 决策：原样透传（baseline 零影响）；
      - respect_explicit_command：绝不因策略纠偏压制（FR-004）；
      - 目的地开放 + 纯反问目的地、无候选/方向 → 替换为 decision.fallback_text
        （FR-003）；answer_user_question 轮同样不许拿纯反问当答案；
      - offer_city_candidates 受目的地开放硬规则约束时：若仍在开放式追问
        目的地（含「有没有特别想去的城市」等变体）而清单外支持城市 <2 个，
        替换为城市候选 fallback_text；
      - 单话题动作 + 多缺口连环问 → 替换为单缺口话术；
      - 替换零模型调用；绝不返回空串（兜底回复非空，FR-005）。
    """
    if decision is None:
        return reply

    if not (reply or "").strip():
        return decision.fallback_text or "好的，我们继续。"

    if decision.strategy_mode != "guided":
        return reply

    # 明确执行指令优先：本轮回复不归策略管
    if decision.action == "respect_explicit_command":
        return reply

    # 纯目的地反问：目的地开放场景禁抛；问答轮它也不是答案
    if ((decision.forbid_open_destination_question
         or decision.action == "answer_user_question")
            and _is_pure_destination_question(reply)):
        return _pure_destination_fallback(decision) or reply

    # offer_city_candidates 候选兜底（触发边界收紧说明）：
    # 不一刀切按「全文城市名 <2」替换 —— 否则会误伤模型确认旅行动机等
    # 非目的地追问（如「想要通过旅行来放松一下吗？」），也不破坏 004 既有
    # 关于合规回复不改写的语义。仅当：
    #   ① 动作确为 offer_city_candidates；② 硬规则禁止开放目的地反问；
    #   ③ 回复含开放目的地追问特征；④ 覆盖清单之外的支持城市 <2 个
    # 同时成立才替换为 decision.fallback_text。
    # 非目的地类泛化确认问句属于保留边界，不触发本条替换。
    if (decision.action == "offer_city_candidates"
            and decision.forbid_open_destination_question
            and any(k in reply for k in _FORBIDDEN_DEST_PATTERNS)):
        outside = _strip_coverage_clauses(reply)
        mentioned = [c for c in cities.city_names() if c in outside]
        if len(mentioned) < 2:
            return decision.fallback_text or reply

    # 多缺口连环问 → 单缺口话术（C3）
    if decision.action in _SINGLE_TOPIC_ACTIONS and _asks_multiple_gaps(reply):
        return decision.fallback_text or reply

    return reply
