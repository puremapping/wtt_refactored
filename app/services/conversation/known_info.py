#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清单只读视图：KnownInfoView（005 · data-model §2 / contracts K4 / research R3）

职责：把**公开画像**投影成前端可渲染的「已知事实分组 + 待补缺口」。

硬约束（constitution / contracts）：
  - **纯函数**：零 LLM、零网络、零 DB；同输入同输出；不改入参。
  - **最小暴露**：只由 `public_profile`（已剔 `_` 键）投影；`guidance` /
    策略 / 评估 persona / 密钥等内部域一律不出现。
  - **缺口与 004 对齐**：`missing` 取画像字段级缺口
    （primary / destination / hours / companions + I3-C 的 origin），
    条件与 `_is_ready` 及 `guidance.build_guidance_decision` 的字段条件一致；
    `primary/hours/companions` 标 `blocking_ready=True`；
    destination 与 origin（I3-C）不阻塞 ready，origin 优先级最低。
  - **不复制实时策略**：004 的 `destination_open` 是对话实时话术状态，
    清单只表现为「目的地待确认」，不重算意图文本。
  - `summary` 是派生概括，只读不可编辑。
"""
from __future__ import annotations

from typing import Any

from wtt_core.profile import (
    LIST_FIELDS,
    MOTIVATIONS,
    PROFILE_FIELDS,
    clean_field_value,
    public_profile,
)

# ── 中文展示常量（服务端常量，不来自模型/用户文本）──

FIELD_LABELS = {
    "destination": "目的地",
    "origin": "出发地",
    "primary": "主动机",
    "primary_intensity": "动机强度",
    "secondary": "次要动机",
    "hours": "可用时长",
    "companions": "同伴",
    "pace": "节奏",
    "interests": "兴趣点",
    "avoid": "不想要",
    "must_see": "必去",
    "summary": "一句话概括",
}

# ── 缺口字段（与 _is_ready / guidance 的字段条件一致）──
# 阻塞 ready 的：primary（七类动机）、hours、companions
# 不阻塞 ready 的：destination（目的地待确认不阻断信息齐备判定）、
#                  origin（I3-C：出发地是非阻塞缺口，优先级最低）
GAP_FIELDS = ("primary", "hours", "companions", "destination", "origin")
BLOCKING_READY_FIELDS = {"primary", "hours", "companions"}
GAP_PRIORITY = {"primary": 1, "hours": 2, "companions": 3,
                "destination": 4, "origin": 5}

# 内部/策略域 —— 双保险：即便有人绕过 public_profile 塞进来也不展示
_FORBIDDEN_FIELD_PREFIXES = ("_",)
_FORBIDDEN_FIELD_NAMES = {
    "guidance",
    "strategy_mode",
    "strategy_version",
    "strategy_id",
    "persona",
    "ground_truth",
    "api_key",
    "secret_key",
    "token",
}


def _is_public_field(field: str) -> bool:
    """是否是可展示的公开画像字段。"""
    if not field or field.startswith(_FORBIDDEN_FIELD_PREFIXES):
        return False
    if field in _FORBIDDEN_FIELD_NAMES:
        return False
    if field.startswith("guidance"):
        return False
    if field.startswith("strategy"):
        return False
    return field in PROFILE_FIELDS


def _has_hours(profile: dict) -> bool:
    """是否有有效时长（沿用 `_norm_hours` 的 1–12 归一判据）。"""
    from app.services.conversation.profile import _norm_hours

    return _norm_hours(profile.get("hours")) is not None


def _has_primary(profile: dict) -> bool:
    """是否有七类之一的主动机。"""
    return profile.get("primary") in MOTIVATIONS


def _has_destination(profile: dict) -> bool:
    """目的地是否有有效值（占位词/空 → 视为待确认）。"""
    return bool(clean_field_value(profile.get("destination")))


def _has_companions(profile: dict) -> bool:
    """同伴是否有有效值。"""
    return bool(clean_field_value(profile.get("companions")))


def _has_origin(profile: dict) -> bool:
    """出发地是否有有效值（占位词/空 → 视为缺失；I3-C 非阻塞缺口）。"""
    return bool(clean_field_value(profile.get("origin")))


def _missing_gaps(profile: dict) -> list:
    """字段级缺口（与 `_is_ready` / guidance 字段条件一致）。

    丰富性字段（pace/secondary/interests/avoid/must_see/强度）
    **不计入**任何缺口；origin（I3-C）作为**非阻塞**缺口加入
    （`blocking_ready=False`，优先级低于既有四字段），不改变
    既有四字段的条件与优先级。
    """
    checks = (
        ("primary", _has_primary),
        ("hours", _has_hours),
        ("companions", _has_companions),
        ("destination", _has_destination),
        ("origin", _has_origin),
    )
    gaps = []
    for field, ok in checks:
        if ok(profile):
            continue
        gaps.append({
            "field": field,
            "label": FIELD_LABELS.get(field, field),
            "priority": GAP_PRIORITY.get(field, 99),
            "blocking_ready": field in BLOCKING_READY_FIELDS,
        })
    return gaps


def _group_value(field: str, raw: Any):
    """分组里的公开值：列表字段 → list[str]，标量字段 → 清洗后的 str。"""
    if field in LIST_FIELDS:
        if isinstance(raw, (list, tuple)):
            items = [clean_field_value(x) for x in raw]
        else:
            items = [clean_field_value(raw)]
        return [x for x in items if x]
    return clean_field_value(raw)


def build_known_info_view(profile: dict, turn: int = 0,
                          ready: bool = False) -> dict:
    """构建 KnownInfoView（纯函数 · data-model §2 / contracts K4）。

    Args:
        profile: 会话画像（内部 `_` 键会被剔除）
        turn:    会话轮数
        ready:   会话是否信息齐备（直接取会话值）

    Returns:
        ``{empty, ready, turn, groups[], missing[]}``
    """
    pub = public_profile(profile or {})

    groups = []
    for field in PROFILE_FIELDS:
        if not _is_public_field(field):
            continue
        if field not in pub:
            continue
        value = _group_value(field, pub.get(field))
        if value == "" or value == []:
            continue
        groups.append({
            "field": field,
            "label": FIELD_LABELS.get(field, field),
            "kind": "list" if field in LIST_FIELDS else "scalar",
            "value": value,
            # summary 是派生概括 → 只读不可编辑；其余结构化字段可编辑
            "editable": field != "summary",
            "list_field": field in LIST_FIELDS,
        })

    missing = _missing_gaps(pub)

    return {
        "empty": not groups,
        "ready": bool(ready),
        "turn": int(turn or 0),
        "groups": groups,
        "missing": missing,
    }
