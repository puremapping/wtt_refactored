#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""画像：动机七类 / 合并 / 证据校验 / 占位词清洗 / ready 判据

本模块是父项目的画像入口。纯共享部分（常量/占位词清洗/对外投影）
已抽到 wtt_core.profile，这里 re-export 保持原有 import 路径不变。

家人词与同伴类首轮补强（T-U3D / FR-019）：
  - 模型语义抽取结果仅作候选；确定性同伴抽取只产出规范化候选值，
    统一经服务端值域 / 敏感 / 归属硬校验后才进入会话画像（宪法 II）；
  - 候选来源严格限于同一会话的用户消息（归属隔离），不读库、不跨会话、
    不落原始对话文本，也不绕过墓碑与证据校验；
  - 产出值与 `data-model.md`「用户画像文档与编辑记录.profile_doc」一致，
    可继续被长期记忆候选链路的值域/敏感/归属校验消费。
"""
import contextvars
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
    "companions": ["一个人", "独自", "自己", "单独", "独行", "爸妈", "父母", "爸", "妈",
                   "爸爸", "妈妈", "老爸", "老妈", "爹妈", "家里人", "家人", "全家",
                   "长辈", "老人", "爷爷", "奶奶", "外公", "外婆", "姥姥", "姥爷",
                   "女朋友", "男朋友", "女友", "男友", "对象", "老婆", "老公", "妻子",
                   "丈夫", "爱人", "情侣", "伴侣", "另一半", "朋友", "同事", "同学",
                   "室友", "舍友", "闺蜜", "搭子", "孩子", "娃", "宝宝", "儿子",
                   "女儿", "闺女", "带娃", "亲子", "结伴", "带", "陪", "跟", "和"],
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


# ── 家人词 / 同伴类首轮补强（确定性候选 + 服务端硬校验）──
# 值域与 app.services.long_term_memory.COMPANION_VALUES 对齐；
# 这里不直接 import long_term_memory（后者 import conversation，会循环依赖）。
COMPANION_VALUES = ("独自", "情侣", "父母", "朋友", "带娃")
_MAX_COMPANION_LEN = 60
_LONG_DIGIT_RUN_RE = re.compile(r"\d{11,}")
_SNIPPET_RADIUS = 12
_NEG_WINDOW = 8
_TRAVEL_WINDOW = 8

# 否定/撤回/人际抱怨前缀：出现于同伴词前方窗口时，该次提及不构成当前同伴证据
_COMPANION_NEG_RE = re.compile(
    r"(?:不(?:带|陪|跟|和|与|想|要|用|喜欢|是|打算|需要)|"
    r"别(?:带|陪|跟|和)?|没(?:带|陪|跟|和|有)?|"
    r"受不了|讨厌|嫌弃|嫌|怕|烦|"
    r"取消|去掉|删掉|避开|避免|排除)"
)

# 出行同伴语境：仅凭人称词（如「我男朋友」的抱怨）不得推出旅行同伴
_TRAVEL_CONTEXT_RE = re.compile(
    r"(?:带|陪|和|跟|同|与|携|领|一起|结伴|同行|出游|旅行|去玩|去|逛|玩|"
    r"一家|两个人|两口子|三口|亲子|独行|独自|一个人|自己|单独)"
)

# 规则按「规范化值, 家人/同伴词模式」排列；同一起点按声明顺序定优先级
_COMPANION_RULES = (
    ("父母", re.compile(
        r"(?:爸妈|父母|爸爸和妈妈|老爸老妈|老爸|老妈|爸爸|妈妈|爹妈|爹娘|"
        r"家里人|家人|全家|长辈|老人|爷爷奶奶|外公外婆|姥姥|姥爷|"
        r"爷爷|奶奶|外公|外婆)")),
    ("带娃", re.compile(
        r"(?:带娃|带孩子|带小孩|带着孩子|亲子|宝宝|小孩|小孩子|"
        r"闺女|儿子|女儿|孩子|娃)")),
    ("情侣", re.compile(
        r"(?:女朋友|男朋友|女友|男友|对象|老婆|老公|妻子|丈夫|爱人|"
        r"情侣|伴侣|另一半|媳妇|未婚夫|未婚妻)")),
    ("朋友", re.compile(
        r"(?:朋友|同事|同学|室友|舍友|闺蜜|哥们|兄弟|搭子|伙伴|"
        r"结伴|几个人|大家|两三个人|三两好友)")),
    ("独自", re.compile(
        r"(?:一个人|独自|单人|单独|独行|自己(?:去|逛|玩|走|旅行|出游|出行|待着))")),
)

_CLAUSE_SPLIT_RE = re.compile(r"[，,。；;！!？?、\n\r]+")

# 同会话单步上下文：_all_user_text 写入，紧随其后的 _merge_profile 消费一次。
# 绑定 profile 对象 id 保证只用于同一会话，不写进画像、不跨请求、不落库。
_USER_TEXT_CTX = contextvars.ContextVar("wtt_profile_user_text", default=None)


def _is_sensitive_text(text) -> bool:
    """敏感词 / 连续长数字串硬闸（复用长期记忆同一套敏感词表）。"""
    if not isinstance(text, str):
        return True
    if _LONG_DIGIT_RUN_RE.search(text):
        return True
    try:
        from app.services.long_term_memory import is_sensitive
    except ImportError:
        return False
    return bool(is_sensitive(text))


def _validate_companion_candidate(value, evidence_snippet: str = "") -> str:
    """服务端值域 / 占位词 / 长度 / 敏感硬校验；非法返回空串（零写入）。"""
    cleaned = _clean_field_value(value)
    if not cleaned or len(cleaned) > _MAX_COMPANION_LEN:
        return ""
    if cleaned not in COMPANION_VALUES:
        return ""
    if _is_sensitive_text(cleaned):
        return ""
    if evidence_snippet and _is_sensitive_text(evidence_snippet):
        return ""
    return cleaned


def _extract_companion_from_text(text) -> str:
    """从单段用户原话确定性抽取经硬校验的同伴候选值；无证据或非法返回空串。

    按分句独立判定否定与出行语境，避免「不带爸妈，自己一个人」误伤后一分句。
    """
    if not isinstance(text, str) or not text:
        return ""
    # 敏感硬闸：整段原话含敏感词或长数字串时，不产出任何自动写入候选
    if _is_sensitive_text(text):
        return ""
    matches = []
    clauses = []
    cursor = 0
    for sep in _CLAUSE_SPLIT_RE.finditer(text):
        clauses.append((cursor, text[cursor:sep.start()]))
        cursor = sep.end()
    clauses.append((cursor, text[cursor:]))
    for clause_start, clause in clauses:
        if not clause:
            continue
        for priority, (canonical, pattern) in enumerate(_COMPANION_RULES):
            for m in pattern.finditer(clause):
                before = clause[max(0, m.start() - _NEG_WINDOW):m.start()]
                if _COMPANION_NEG_RE.search(before):
                    continue
                window = clause[max(0, m.start() - _TRAVEL_WINDOW):
                                min(len(clause), m.end() + _TRAVEL_WINDOW)]
                # 短答（如「爸妈」「带我爸妈」）无需额外出行动词；长句须有出行同伴语境
                if len(clause) > 8 and not _TRAVEL_CONTEXT_RE.search(window):
                    continue
                snippet = clause[max(0, m.start() - _SNIPPET_RADIUS):
                                 min(len(clause), m.end() + _SNIPPET_RADIUS)]
                matches.append((clause_start + m.start(), priority,
                                canonical, snippet))
    matches.sort(key=lambda item: (item[0], item[1]))
    for _, _, canonical, snippet in matches:
        validated = _validate_companion_candidate(canonical, snippet)
        if validated:
            return validated
    return ""


def _normalize_companion_value(value) -> str:
    """模型抽取的同伴候选归一到服务端值域；不识别的有界自由文本保留。

    模型输出只作候选，绝不绕过占位词清洗、长度与敏感硬校验。
    """
    cleaned = _clean_field_value(value)
    if not cleaned or len(cleaned) > _MAX_COMPANION_LEN:
        return ""
    if _is_sensitive_text(cleaned):
        return ""
    if cleaned in COMPANION_VALUES:
        return cleaned
    return _extract_companion_from_text(cleaned) or cleaned


def extract_companion_candidate(user_text: str) -> str:
    """从用户原话抽取经硬校验的同伴候选值（供离线模拟与画像写入链路复用）。"""
    return _extract_companion_from_text(user_text)


def first_turn_profile_candidates(user_text: str) -> dict:
    """首轮画像补强候选字典（字段键与 PROFILE_FIELDS 对齐）；零模型、零外部服务。"""
    companion = extract_companion_candidate(user_text)
    return {"companions": companion} if companion else {}


def _companion_tombstoned(old: dict, current_text: str) -> bool:
    """用户已清除的 companions 不因历史原话自动复活；本轮明确重提才解禁。"""
    try:
        from app.services.conversation.corrections import void_entries
    except ImportError:
        return False
    for entry in void_entries(old):
        if entry.get("field") != "companions" or entry.get("op") != "clear":
            continue
        if not _extract_companion_from_text(current_text):
            return True
    return False


def _supplement_companions(old: dict, new: dict,
                           current_text: str = "", all_text: str = "") -> dict:
    """首轮/漏抓补强：仅当会话内用户原话有明确证据且经硬校验通过时补候选。"""
    out = dict(new or {})
    if _clean_field_value(out.get("companions")):
        return out
    if _companion_tombstoned(old, current_text):
        return out
    # 已有画像同伴值时，只有本轮明确给出新同伴表述才更新，避免历史原话覆盖纠正结果
    if old and _clean_field_value(old.get("companions")):
        if not _extract_companion_from_text(current_text):
            return out
    candidate = (_extract_companion_from_text(current_text)
                 or _extract_companion_from_text(all_text))
    if candidate:
        out["companions"] = candidate
    return out


def _all_user_text(conv: "Conversation") -> str:
    texts = [m["content"] for m in conv.messages
             if m.get("role") == "user" and isinstance(m.get("content"), str)]
    text = " ".join(texts)
    _USER_TEXT_CTX.set({
        "profile_id": id(conv.profile),
        "current": texts[-1] if texts else "",
        "all": text,
    })
    return text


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


def _merge_profile(old: dict, new: dict, user_text: str = "") -> dict:
    """合并画像

    规则：
      - 标量字段：新值覆盖旧值
      - `primary`：若 `old` 含用户确认锚点 `CONFIRMED_PRIMARY_KEY`，模型抽取的
        不同值不覆盖已确认值（锚点本身不接受 `new` 写入，仅由清单纠正维护）
      - `companions`：模型候选先归一/硬校验；证据缺失时由同会话用户原话
        确定性补强（仅限经值域/敏感/归属校验通过的规范化候选）
      - `xxx_remove`：从 xxx 列表里删掉这些项（新增于 v0.3）
      - 其他列表：去重累加
    """
    out = dict(old or {})
    anchor = out.get(CONFIRMED_PRIMARY_KEY)

    # 模型输出仅作候选：同伴值必须与服务端值域/敏感校验对齐后才允许合并
    normalized = {}
    for k, v in (new or {}).items():
        if k == "companions" and isinstance(v, str):
            v = _normalize_companion_value(v)
            if not v:
                continue
        normalized[k] = v

    # 首轮漏抓补强：显式传 user_text 优先；否则消费 _all_user_text 留下的
    # 同会话单步上下文（绑定 old 的 profile 对象 id，消费一次即失效）。
    if isinstance(user_text, str) and user_text:
        normalized = _supplement_companions(old, normalized, user_text, user_text)
    else:
        ctx = _USER_TEXT_CTX.get()
        if (old is not None and isinstance(ctx, dict)
                and not ctx.get("consumed")
                and ctx.get("profile_id") == id(old)):
            ctx["consumed"] = True
            normalized = _supplement_companions(
                old, normalized, ctx.get("current", ""), ctx.get("all", ""))

    # ① 先处理删除指令 —— 必须在累加之前，否则刚加的又被删
    for k, v in normalized.items():
        if not k.endswith("_remove"):
            continue
        base = k[:-len("_remove")]
        if base not in LIST_FIELDS:
            continue
        cur = out.get(base) or []
        drop = v if isinstance(v, list) else [v]
        out[base] = [x for x in cur if x not in drop]

    # ② 再处理常规字段
    for k, v in normalized.items():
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
