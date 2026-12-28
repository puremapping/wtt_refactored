#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""画像：动机七类 / 合并 / 证据校验 / 占位词清洗 / ready 判据

本模块是父项目的画像入口。纯共享部分（常量/占位词清洗/对外投影）
已抽到 wtt_core.profile，这里 re-export 保持原有 import 路径不变。
"""
import re
from typing import TYPE_CHECKING

from wtt_core.profile import (
    MOTIVATIONS,
    PROFILE_FIELDS,
    LIST_FIELDS,
    PLACEHOLDER_VALUES,
    _PLACEHOLDER_VALUES,
    is_placeholder,
    clean_field_value as _clean_field_value,
    profile_summary,
    public_profile,
)

if TYPE_CHECKING:
    from app.services.conversation.models import Conversation

# 各字段的"证据要求"：用户话里必须出现这些词，才接受该字段
_FIELD_EVIDENCE = {
    "companions": ["一个人", "独自", "自己", "单独", "爸妈", "父母", "爸", "妈",
                   "女朋友", "男朋友", "对象", "老婆", "老公", "朋友", "同事",
                   "孩子", "娃", "家人", "全家", "情侣", "带", "陪", "跟", "和"],
    "pace": ["赶", "紧凑", "慢", "松", "悠闲", "不赶", "轻松"],
}


def _has_evidence(field: str, user_text: str) -> bool:
    """检查用户话里是否有该字段的证据。

    实测教训：glm-4-flash 会无视 prompt 里「不要推测」的要求，
    在用户没说同伴时自己补一个 companions。这类需在代码层拦。
    """
    words = _FIELD_EVIDENCE.get(field)
    if not words:
        return True
    return any(w in user_text for w in words)


def _all_user_text(conv: "Conversation") -> str:
    return " ".join(m["content"] for m in conv.messages if m.get("role") == "user")


def _norm_hours(h):
    """时长规范化（复刻 v0.1 的逻辑）"""
    if h is None:
        return None
    if isinstance(h, (int, float)):
        iv = int(h)
        return iv if 1 <= iv <= 12 else None
    s = str(h).strip().lower()
    num = None
    if "一天半" in s or "1.5" in s:
        num = 1.5
    elif "半天" in s:
        num = 0.5
    elif any(x in s for x in ("上午", "早上", "下午")):
        num = 4
    elif "晚上" in s:
        num = 3
    elif "中午" in s:
        num = 2
    else:
        m = re.search(r"(\d+(?:\.\d+)?)", s)
        if m:
            num = float(m.group(1))
        else:
            for ch, v in {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4,
                          "五": 5, "六": 6, "七": 7, "八": 8}.items():
                if ch in s:
                    num = v
                    break
    if num is None:
        return None
    if "day" in s or "天" in s or "日" in s:
        num *= 8
    iv = int(round(num))
    return iv if 1 <= iv <= 12 else None


# 用户经清单确认的主动机锚点（内部 `_` 键，存于 conv.profile 随会话持久化；
# public_profile / profile_summary / known_info / prompt 均自动剔除 `_` 键）
CONFIRMED_PRIMARY_KEY = "_confirmed_primary"


def _merge_profile(old: dict, new: dict) -> dict:
    """合并画像

    规则：
      - 标量字段：新值覆盖旧值
      - `primary`：若 `old` 含用户确认锚点 `CONFIRMED_PRIMARY_KEY`，模型抽取的
        不同值不覆盖已确认值（锚点本身不接受 `new` 写入，仅由清单纠正维护）
      - `xxx_remove`：从 xxx 列表里删掉这些项（新增于 v0.3）
      - 其他列表：去重累加
    """
    out = dict(old or {})
    anchor = out.get(CONFIRMED_PRIMARY_KEY)

    # ① 先处理删除指令 —— 必须在累加之前，否则刚加的又被删
    for k, v in (new or {}).items():
        if not k.endswith("_remove"):
            continue
        base = k[:-len("_remove")]
        if base not in LIST_FIELDS:
            continue
        cur = out.get(base) or []
        drop = v if isinstance(v, list) else [v]
        out[base] = [x for x in cur if x not in drop]

    # ② 再处理常规字段
    for k, v in (new or {}).items():
        if k.endswith("_remove") or k == CONFIRMED_PRIMARY_KEY:
            continue
        if v is None or v == "" or v == []:
            continue
        if isinstance(v, list):
            prev = out.get(k) or []
            merged = list(prev)
            for item in v:
                if item and item not in merged:
                    merged.append(item)
            out[k] = merged
        elif k == "primary_intensity":
            try:
                iv = int(v)
                out[k] = max(1, min(5, iv))
            except (ValueError, TypeError):
                continue
        elif k == "hours":
            iv = _norm_hours(v)
            if iv:
                out[k] = iv
        elif k == "primary":
            # 校验：必须是七类之一，否则忽略（防止模型自造分类）
            if v in MOTIVATIONS:
                if anchor in MOTIVATIONS and anchor != v:
                    out[k] = anchor
                else:
                    out[k] = v
        else:
            out[k] = v
    return out


def _is_ready(profile: dict) -> bool:
    """服务端判据：至少聊过 2 轮，且动机明确 +（时长或同伴）有一个

    加轮数门槛的原因：实测第 1 轮「想去北京玩一天」就被判成「探索/新奇」，
    但那句话里根本没有动机信息。动机要聊几句才显出来。
    """
    if profile.get("_turns", 0) < 2:
        return False
    has_motive = bool(profile.get("primary"))
    has_ctx = bool(profile.get("hours")) or bool(profile.get("companions"))
    return has_motive and has_ctx


# profile_summary / public_profile 已从 wtt_core.profile re-export（见文件头）
