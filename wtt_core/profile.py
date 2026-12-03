#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""画像共享定义：动机七类 / 字段说明 / 占位词清洗 / 对外投影。

这些是纯常量与纯函数，父项目（app.services.conversation.profile）与
子项目（wtt_miniapp）共用同一份定义，避免各自维护导致漂移。

⚠️ 这里只放无依赖的共享部分。带 Conversation 类型的抽取逻辑、
_merge_profile / _is_ready 等业务耦合函数仍在 app.services.conversation.profile。
"""
import re

# ── 动机分类（沿用 PRD 七类）──
MOTIVATIONS = {
    "恢复/逃离": "想放松、逃离日常、需要休息",
    "连接/关系": "和家人朋友一起、增进感情",
    "探索/新奇": "想看没见过的东西、尝鲜",
    "表达/展示": "想拍照、出片、分享",
    "成就/完成": "想打卡、完成心愿清单",
    "文化/沉浸": "想深入了解历史文化",
    "美食/感官": "冲着吃去的",
}

# 画像字段说明（给 LLM 看，用于判断信息是否充分）
PROFILE_FIELDS = {
    "destination": "目的地城市（如「北京」「上海」）。用户提到去哪就填。**没说就省略这个字段**，不要填「未知」。",
    "origin": "出发地城市（可选）。用户提到从哪出发才填。",
    "primary": "主动机（七类之一）",
    "primary_intensity": "主动机强度 1-5",
    "secondary": "次要动机列表（0-2 个）",
    "hours": "可用时长（1-12 整数，小时）",
    "companions": "同伴（独自/情侣/父母/朋友/带娃）",
    "pace": "节奏偏好（紧凑/适中/松散）",
    "interests": "具体兴趣点列表（如『古建筑』『咖啡馆』）",
    "avoid": "明确不想要的列表",
    "must_see": "必去清单",
    "summary": "**用一两句自然语言概括用户这次想要什么**，保留他自己的说法与语气。",
}

# 列表类字段（支持增删）
LIST_FIELDS = {"secondary", "interests", "avoid", "must_see"}

# 「等于没填」的占位词 —— 模型有时会把它们当字面值填进字段
# 公开名 PLACEHOLDER_VALUES（旧私有名 _PLACEHOLDER_VALUES 已提升为公开 API）
PLACEHOLDER_VALUES = {
    "未知", "不清楚", "不确定", "不知道", "待定", "未定", "未提及",
    "未指定", "未提供", "未说明", "暂无", "无", "没有", "none", "null",
    "n/a", "na", "-", "--", "?", "？", "不限", "都可以", "随便", "都行",
    "任意", "其他", "其它",
}

# 兼容旧私有名（父项目内部仍可能引用；新代码请用 PLACEHOLDER_VALUES）
_PLACEHOLDER_VALUES = PLACEHOLDER_VALUES


def is_placeholder(v) -> bool:
    """字段值是否为「等于没填」的占位词/纯符号。"""
    if v is None:
        return True
    s = str(v).strip()
    if not s:
        return True
    if all(c in "-—–_./\\|*#?？!！,，。.、;；:：" for c in s):
        return True
    return s.lower() in PLACEHOLDER_VALUES or s in PLACEHOLDER_VALUES


def clean_field_value(v):
    """清洗字段值：占位词/纯符号 → 空串。

    ⚠️ 实测教训：模型会把「未知」这类占位词当字面值填进 destination，
    下游把「未知」当城市名误判，输出「未知还查不了」这种荒谬回复。
    必须在入口就归一成空。
    """
    return "" if is_placeholder(v) else str(v).strip()


def profile_summary(profile: dict) -> str:
    """画像 → 一句话摘要（过滤内部字段）"""
    if not profile:
        return "还没了解到什么"
    p = {k: v for k, v in profile.items() if not k.startswith("_")}
    if not p:
        return "还没了解到什么"
    parts = []
    if p.get("primary"):
        s = p["primary"]
        if p.get("primary_intensity"):
            s += f"（强度 {p['primary_intensity']}/5）"
        parts.append(s)
    if p.get("secondary"):
        parts.append("次要：" + "、".join(p["secondary"]))
    if p.get("hours"):
        parts.append(f"{p['hours']} 小时")
    if p.get("companions"):
        parts.append(f"同伴：{p['companions']}")
    if p.get("pace"):
        parts.append(f"节奏：{p['pace']}")
    if p.get("interests"):
        parts.append("兴趣：" + "、".join(p["interests"][:3]))
    if p.get("avoid"):
        parts.append("避开：" + "、".join(p["avoid"][:2]))
    if p.get("must_see"):
        parts.append("必去：" + "、".join(p["must_see"][:3]))
    return " · ".join(parts) if parts else "还没了解到什么"


def public_profile(profile: dict) -> dict:
    """对外暴露的画像（剔除 _ 开头的内部字段）"""
    return {k: v for k, v in (profile or {}).items() if not k.startswith("_")}
