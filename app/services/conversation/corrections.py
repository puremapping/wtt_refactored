#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话画像确定性纠正 —— 005 · contracts K2/K3/K5/K6 / data-model §1/§3

职责：把清单 UI 的结构化纠正命令（replace/add/remove_value/clear）经
**白名单 + 形态 + 值校验**后合并进当前会话画像，零额外 LLM 调用。

硬约束（constitution / contracts）：
  - `EDITABLE_FIELDS = PROFILE_FIELDS − {summary}`；拒绝 `_` 内部键、
    `guidance*`/`strategy*`/persona/ground-truth/密钥与客户端直写 `*_remove`。
  - 列表 `remove_value` 由服务端构造 `{"<field>_remove": [...]}` 走既有
    `_merge_profile`（先删后加、去重累加）。
  - 标量 `clear` 因 `_merge_profile` 空值跳过且 `_remove` 仅列表生效，
    由本服务在**合并结果上显式 `pop(field)`**；绝不改 `_merge_profile`
    或聊天抽取语义。
  - **批次原子性**：先全量校验，任一非法则抛 `CorrectionError`、零写入。
  - 值校验/归一复用 `clean_field_value`、`MOTIVATIONS`、`_norm_hours`；
    用户主动纠正给可读错误（区别于 LLM 抽取时的宽容忽略）。
  - 城市/目的地不在画像写入新造硬白名单（数据边界在下游行程/对话）。
"""
from __future__ import annotations

import math
from typing import Any

from wtt_core.profile import (
    LIST_FIELDS,
    MOTIVATIONS,
    PROFILE_FIELDS,
    clean_field_value,
    profile_summary,
    public_profile,
)

from app.services.conversation.known_info import build_known_info_view
from app.services.conversation.profile import (
    _is_ready,
    _merge_profile,
    _norm_hours,
)

# ── 字段白名单与禁用域 ──

_FORBIDDEN_NAMES = {
    "guidance", "strategy_mode", "strategy_version", "strategy_id",
    "persona", "ground_truth", "api_key", "secret_key", "token",
}
_FORBIDDEN_TOKENS = ("guidance", "strategy", "persona", "ground_truth",
                     "secret", "api_key", "token")


def _is_forbidden_field(field: Any) -> bool:
    if not isinstance(field, str) or not field:
        return True
    if field.startswith("_") or field.endswith("_remove"):
        return True
    if field in _FORBIDDEN_NAMES:
        return True
    low = field.lower()
    return any(tok in low for tok in _FORBIDDEN_TOKENS)


EDITABLE_FIELDS = frozenset(
    f for f in PROFILE_FIELDS
    if f != "summary" and not _is_forbidden_field(f)
)

OPS = frozenset({"replace", "add", "remove_value", "clear"})

# 有界字符串 / 列表项长度（防滥用）
MAX_STR_LEN = 60
MAX_LIST_ITEMS = 30
MAX_LIST_ITEM_LEN = 60

_SCALAR_STR_FIELDS = frozenset({"destination", "origin", "companions", "pace"})


class CorrectionError(Exception):
    """整批纠正校验失败（任一非法 → 整批不写）。"""

    def __init__(self, errors: list, status_code: int = 422):
        self.errors = list(errors)
        self.status_code = status_code
        self.detail = "；".join(
            f"{e.get('message') or '纠正参数不合法'}" for e in self.errors
        ) or "纠正参数不合法"
        super().__init__(self.detail)


def _safe_label(value: Any) -> str:
    """把错误上下文里的 field/op 收敛为可安全 JSON 序列化的字符串。

    ⚠️ Starlette JSONResponse 默认 allow_nan=False：若把 NaN 原样放进错误响应
    会再次抛 ValueError → 500，故非 str 一律 repr 成字符串。
    """
    return value if isinstance(value, str) else repr(value)


def _err(field: Any, op: Any, message: str) -> dict:
    return {"field": _safe_label(field), "op": _safe_label(op),
            "message": message}


def _extract_ops(batch) -> list:
    """从 CorrectionBatch（dict 或 op 列表）取出 corrections 数组。"""
    if isinstance(batch, dict):
        ops = batch.get("corrections")
    elif isinstance(batch, list):
        ops = batch
    else:
        raise CorrectionError(
            [_err("", "", "corrections 必须是非空数组")], 400)
    if not isinstance(ops, list) or not ops:
        raise CorrectionError(
            [_err("", "", "corrections 必须是非空数组")], 400)
    return ops


def _clean_str(value: Any, field: Any, op: Any, max_len: int) -> str:
    """清洗并校验有界非空字符串；失败抛 CorrectionError。"""
    if not isinstance(value, str):
        raise CorrectionError(
            [_err(field, op, f"{field} 必须是字符串")])
    cleaned = clean_field_value(value)
    if not cleaned:
        raise CorrectionError(
            [_err(field, op, f"{field} 不能为空或占位词")])
    if len(cleaned) > max_len:
        raise CorrectionError(
            [_err(field, op, f"{field} 长度不能超过 {max_len} 个字符")])
    return cleaned


def _normalize_items(raw: Any, field: str, op: str) -> list:
    """把列表值归一为有界非空字符串列表（去重、保序）。"""
    if not isinstance(raw, (list, tuple)):
        raise CorrectionError(
            [_err(field, op, f"{field} 需要字符串数组")])
    items = []
    for item in raw:
        cleaned = _clean_str(item, field, op, MAX_LIST_ITEM_LEN)
        if cleaned not in items:
            items.append(cleaned)
    if not items:
        raise CorrectionError(
            [_err(field, op, f"{field} 列表不能为空，清空请用 clear")])
    if len(items) > MAX_LIST_ITEMS:
        raise CorrectionError(
            [_err(field, op, f"{field} 最多 {MAX_LIST_ITEMS} 项")])
    return items


def _pick_raw(op_dict: dict, field: str, op: str, allow_scalar: bool = False):
    """取 `values` 或 `value`；`values` 必须是列表，`value` 按需允许单值。"""
    has_values = "values" in op_dict and op_dict["values"] is not None
    has_value = "value" in op_dict and op_dict["value"] is not None
    if has_values:
        raw = op_dict["values"]
        if not isinstance(raw, (list, tuple)):
            raise CorrectionError(
                [_err(field, op, "values 必须是字符串数组")])
        return raw
    if has_value:
        raw = op_dict["value"]
        if not allow_scalar and not isinstance(raw, (list, tuple)):
            raise CorrectionError(
                [_err(field, op, f"{field} 需要字符串数组")])
        return [raw] if not isinstance(raw, (list, tuple)) else raw
    raise CorrectionError([_err(field, op, "缺少 value / values")])


def _validate_scalar_value(field: str, op: str, value: Any) -> Any:
    """标量字段值校验与归一；非法给明确可读反馈。"""
    if field == "primary":
        if not isinstance(value, str) or value not in MOTIVATIONS:
            raise CorrectionError(
                [_err(field, op, "主动机 primary 必须是七类动机之一")])
        return value

    if field == "hours":
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise CorrectionError(
                [_err(field, op, "可用时长 hours 必须是 1–12 的整数")])
        if isinstance(value, float) and not math.isfinite(value):
            raise CorrectionError(
                [_err(field, op, "可用时长 hours 必须是 1–12 的有效时长")])
        try:
            iv = _norm_hours(value)
        except (ValueError, OverflowError, TypeError):
            raise CorrectionError(
                [_err(field, op, "可用时长 hours 必须是 1–12 的有效时长")])
        if iv is None:
            raise CorrectionError(
                [_err(field, op, "可用时长 hours 必须是 1–12 的有效时长")])
        return iv

    if field == "primary_intensity":
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise CorrectionError(
                [_err(field, op, "动机强度 primary_intensity 必须是 1–5 的整数")])
        try:
            iv = int(value)
        except (ValueError, TypeError, OverflowError):
            raise CorrectionError(
                [_err(field, op, "动机强度 primary_intensity 必须是 1–5 的整数")])
        if not (1 <= iv <= 5):
            raise CorrectionError(
                [_err(field, op, "动机强度 primary_intensity 必须在 1–5 之间")])
        return iv

    if field in _SCALAR_STR_FIELDS:
        return _clean_str(value, field, op, MAX_STR_LEN)

    raise CorrectionError([_err(field, op, f"不支持的字段 {field}")])


def validate_corrections(corrections) -> tuple:
    """全量校验纠正批次（纯函数，不触碰会话）。

    Returns:
        ``(merge: dict, clears: list[str], applied: list[dict])``
        其中 `merge` 含常规键和由 `remove_value` 内部生成的 `<field>_remove` 键；
        `clears` 是需要在合并结果上显式 `pop` 的字段列表。

    Raises:
        CorrectionError: 任一 op 非法；`errors` 逐项可读。

    注：`clears` 是「合并前需 pop 的字段」，包含显式 `clear` 与列表
    `replace`（为覆盖 `_merge_profile` 的累加语义，先 pop 旧值再追加新值）。
    """
    ops = _extract_ops(corrections)
    merge: dict = {}
    clears: list = []
    applied: list = []

    for idx, op_dict in enumerate(ops):
        if not isinstance(op_dict, dict):
            raise CorrectionError(
                [_err("", "", f"第 {idx + 1} 项纠正必须是对象")])
        field = op_dict.get("field")
        op = op_dict.get("op")

        if not isinstance(field, str) or field not in EDITABLE_FIELDS:
            raise CorrectionError(
                [_err(field, op, f"字段 {field!r} 不可纠正")])
        # ⚠️ 先做类型守卫再做集合成员判断：op 传 list/dict 时直接 in frozenset
        # 会抛 TypeError: unhashable type（冒泡 500）
        if not isinstance(op, str) or op not in OPS:
            raise CorrectionError(
                [_err(field, op, f"不支持的操作 {op!r}")])

        is_list = field in LIST_FIELDS

        if op == "clear":
            if op_dict.get("value") is not None or op_dict.get("values") is not None:
                raise CorrectionError(
                    [_err(field, op, "clear 不接受 value / values")])
            if field not in clears:
                clears.append(field)
            merge.pop(field, None)
            merge.pop(f"{field}_remove", None)

        elif op == "replace":
            if is_list:
                raw = _pick_raw(op_dict, field, op)
                if not isinstance(raw, (list, tuple)):
                    raise CorrectionError(
                        [_err(field, op, f"{field} 需要字符串数组")])
                items = _normalize_items(raw, field, op)
                # 整列表替换：先 pop 旧值，再经 _merge_profile 追加新值
                # （_merge_profile 对列表本身是去重累加，不覆盖）
                if field not in clears:
                    clears.append(field)
                merge.pop(f"{field}_remove", None)
                merge[field] = items
            else:
                if "values" in op_dict and op_dict["values"] is not None:
                    raise CorrectionError(
                        [_err(field, op, f"标量字段 {field} 不接受 values")])
                if "value" not in op_dict:
                    raise CorrectionError(
                        [_err(field, op, "缺少 value")])
                merge[field] = _validate_scalar_value(field, op,
                                                      op_dict["value"])

        elif op in ("add", "remove_value"):
            if not is_list:
                raise CorrectionError(
                    [_err(field, op, f"{op} 仅适用于列表字段")])
            raw = _pick_raw(op_dict, field, op, allow_scalar=True)
            items = _normalize_items(raw, field, op)
            if op == "add":
                prev = merge.get(field)
                if prev is None:
                    merge[field] = list(items)
                else:
                    merged = list(prev)
                    for it in items:
                        if it not in merged:
                            merged.append(it)
                    merge[field] = merged
            else:
                # 只能由服务端内部生成 `_remove` 键；先删后加交给 _merge_profile
                key = f"{field}_remove"
                prev = merge.get(key)
                merged = list(prev) if prev else []
                for it in items:
                    if it not in merged:
                        merged.append(it)
                merge[key] = merged

        applied.append({"field": field, "op": op, "ok": True})

    return merge, clears, applied


def apply_profile_corrections(conv, batch) -> dict:
    """校验并合并一批纠正到 `conv.profile`（仅在全部通过后写入）。

    返回的 CorrectionResult 形状见 contracts K2 / data-model §5：
    ``ok/session_id/profile/summary/ready/turn/known_info/applied``。

    不调用 LLM、不追加 messages/tool_calls、不触发行程生成。
    """
    merge, clears, applied = validate_corrections(batch)

    # 先按 clears 剔除旧值/撤回值，再经 _merge_profile 合并（原子）
    new_profile = dict(conv.profile)
    for field in clears:
        new_profile.pop(field, None)
    new_profile = _merge_profile(new_profile, merge)
    # 派生 summary 由旧画像生成，结构化事实一经用户纠正即失效；
    # 直接 pop 失效（不在纠正端点调 LLM 重算），由后续聊天轮重新抽取。
    # 客户端仍不能直写 summary（EDITABLE_FIELDS 不含它）。
    new_profile.pop("summary", None)
    conv.profile = new_profile
    conv.ready = _is_ready(conv.profile)

    return {
        "ok": True,
        "session_id": conv.session_id,
        "profile": public_profile(conv.profile),
        "summary": profile_summary(conv.profile),
        "ready": conv.ready,
        "turn": conv.turn,
        "known_info": build_known_info_view(conv.profile, conv.turn, conv.ready),
        "applied": applied,
    }
