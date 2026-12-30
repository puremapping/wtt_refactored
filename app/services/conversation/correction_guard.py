#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""服务端确定性守卫 —— FIX-B2（方案 B 第 2 包）

纯函数：在 `orchestrator.py` 证据过滤之后、`_merge_profile` 之前拦截
「已被用户纠正/清除的旧值」与「无出发地证据的 origin」，只过滤 `new_profile`，
不改 `_merge_profile` 语义、不新增模型调用、不修改会话状态。

设计要点：
  - 入口只放行 `PROFILE_FIELDS`，剥离所有 `_` 内部键与 `*_remove`，
    防 LLM 输出 `_void` 污染墓碑；
  - 墓碑经 `corr.void_entries(conv.profile)` 读取解码后的旧值，并对
    `decode_void_value` 的数字串→int 兼容做类型归一化；
  - `op == "clear"` 只作废 `old_value` 对应的旧值（`old_value is None` 时不封禁字段，
    不拦截任何新值）；`replace` 记整旧值、`remove_value` 记单列表项；
  - 仅当本轮 `user_text` 明确肯定地重新提起该值才解禁（用户改主意），
    否定语境（「不去西安了」「不是成都」「不要兵马俑」）不触发解禁；
    后续分句无撤回/替换标记（`_revoke_scopes` 为空集）或属于 `origin`
    出发地分句时不连坐其他字段/旧值的合法解禁；
  - `origin` 基于全量历史用户原话 `user_text_all` 校验出发地证据，
    覆盖「从…出发 / 出发地 / 起点 / 成都出发 / 从…坐高铁」等口语表达。
"""
from __future__ import annotations

import re
from typing import Any

from wtt_core.profile import PROFILE_FIELDS

from app.services.conversation import corrections as corr

_CLAUSE_SPLIT = re.compile(r"[，,。；;！!？?、\n\r]+")

# 否定语境：出现在旧值之前（就近窗口）或之后，表示撤回/替换而非重新提起
_NEG_BEFORE = (
    "不去", "别去", "没去", "不想去", "不打算去", "不到", "不是", "不叫",
    "不要", "不用", "不玩", "不看", "不参观", "不加", "不保留", "不想要",
    "删掉", "删了", "去掉", "移除", "取消", "排除", "剔除", "没有", "不含",
    "别", "作废", "无效", "错了", "不对", "而不是",
)
_NEG_AFTER = (
    "不去", "不去了", "不要", "不要了", "不玩了", "不看了", "不对", "错了",
    "删掉", "删了", "去掉", "取消", "作废", "无效", "改成", "改为", "换成",
    "换为", "改去", "改到", "改由", "不去了", "不要了",
)

# 过去时 / 引用语境：提及旧值只是在复述以前说过的话，不是本轮改主意
_PAST_REF_MARKERS = (
    "之前", "以前", "原来", "原本", "本来", "先前", "刚才", "起初",
    "最早", "上次", "说过", "曾说", "定的是", "原先", "早先", "一开始",
    "刚说", "刚才说", "旧", "以前定", "之前定",
)
# 同轮后续分句若替换/撤回了旧值，则前面分句对旧值的提及不算解禁
_LATER_REVOKE_MARKERS = (
    "改成", "改为", "换成", "换为", "改去", "改到", "改由", "为准",
    "删了", "删掉", "去掉", "移除", "取消", "作废", "不去了", "不要了",
    "后来", "现在改", "改主意", "而不是", "不管", "不算",
)

# 肯定语境线索：收窄过宽单字（去/是/定/就/要/换），只保留明确改主意/重提短语
_AFFIRM_CUES = (
    "想去", "要去", "就去", "还是去", "改去", "改回", "换回", "换去", "回到",
    "改成", "改为", "换成", "换为", "为准", "确认", "重新", "改主意",
    "保留", "加回", "添加", "补上", "还要", "还是", "必去", "参观",
    "出发", "起点", "选定", "就定", "定下来", "再选", "重新定", "决定",
    "打算去", "就选", "还是选",
)
_AFFIRM_BARE = frozenset("吧啊嗯哦呢呀啦")
_DURATION_UNIT_RE = re.compile(r"^\s*(?:个)?(?:小时|钟头|hours?)")

# FIX-B4：同轮后续替换/撤回的作用域判定（数值/时长域 vs 文本域）
_NUMERIC_FIELDS = frozenset({"hours", "primary_intensity"})
_NUM_SCOPE_WORDS = ("时长", "小时数", "时间", "天数", "人数", "分钟", "强度")
_NUM_TOKEN_RE = re.compile(r"[0-9]+|[一二两三四五六七八九十]+")
_TEXT_TOKEN_RE = re.compile(r"[\u4e00-\u9fffA-Za-z]{2,}")
_SCOPE_PHRASES = frozenset(
    _LATER_REVOKE_MARKERS + _NEG_BEFORE + _NEG_AFTER
    + _PAST_REF_MARKERS + _AFFIRM_CUES + _NUM_SCOPE_WORDS
    + (
        "现在", "后来", "这次", "然后", "还是", "而且", "接着", "目的地",
        "出发地", "起点", "景点", "同行", "小时", "钟头", "为准", "把",
        "将", "给", "和", "跟", "从", "到", "以", "按", "照", "算", "是",
        "不", "别", "没", "要", "用", "玩", "看", "加", "了", "的", "吧",
        "啊", "嗯", "哦", "呢", "呀", "啦", "也", "就", "又", "再", "还",
        "改", "去", "换", "做", "为", "个", "把",
    ))
_SCOPE_PHRASES_SORTED = tuple(sorted(_SCOPE_PHRASES, key=len, reverse=True))

# origin 证据规则
_ORIGIN_VERBS = (
    "出发", "启程", "动身", "起飞", "过来", "前往", "高铁", "火车", "动车",
    "开车", "自驾", "返程", "开始", "走", "来", "去", "到", "坐", "乘", "飞",
)
_ORIGIN_LABELS = (
    "出发地", "起点", "始发地", "出发城市", "起始城市", "出发地点", "出发位置",
)
_ORIGIN_VERB_RE = "|".join(
    re.escape(v) for v in sorted(_ORIGIN_VERBS, key=len, reverse=True))
_ORIGIN_LABEL_RE = "|".join(
    re.escape(v) for v in sorted(_ORIGIN_LABELS, key=len, reverse=True))
# 「从」与值之间不得跨越出发/到达动词，避免「从西安出发去成都」把成都当出发地
_PRE_VALUE_CHARS = r"[^，,。；;！!？?\s出发启程动身起飞前往去到过来坐乘飞]"
_ORIGIN_NEG_BEFORE = (
    "不是", "不从", "别从", "非", "不对", "错了", "取消", "删掉", "不算",
)
_ORIGIN_NEG_AFTER = ("不对", "错了", "不是出发地", "不是起点", "作废", "无效")
# 明确属于 origin 的分句：「从/由 X 出发」「X 是/为出发地」「出发地是 X」
_ORIGIN_CLAUSE_RE = re.compile(
    r"[从由][^，,。；;！!？?]{0,12}?(?:出发|启程|动身|起飞)"
    r"|[\u4e00-\u9fffA-Za-z]{1,12}(?:作为|是|为)(?:出发地|起点|始发地)"
    r"|(?:出发地|起点|始发地)(?:是|为|在|：|:)?[\u4e00-\u9fffA-Za-z]{1,12}"
)

_CN_DIGITS = {
    "1": ("一",), "2": ("两", "二"), "3": ("三",), "4": ("四",),
    "5": ("五",), "6": ("六",), "7": ("七",), "8": ("八",),
    "9": ("九",), "10": ("十",), "11": ("十一",), "12": ("十二",),
}
_CN_DIGITS_VALUES = frozenset(ch for variants in _CN_DIGITS.values() for ch in variants)


def _value_key(value: Any) -> str:
    """值归一化：int 8 / str "8" / 外部纯文本数字串解码后的 int 8 视为同一值。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        try:
            f = float(value)
            return str(int(f)) if f.is_integer() else str(f)
        except (ValueError, OverflowError, TypeError):
            return str(value)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return ""
        try:
            f = float(s)
            return str(int(f)) if f.is_integer() else str(f)
        except (ValueError, OverflowError):
            return s
    return str(value).strip()


def _flatten_value_keys(value: Any) -> frozenset:
    """把标量或列表墓碑旧值摊成归一化字符串键集合。"""
    if isinstance(value, (list, tuple)):
        return frozenset(
            k for item in value if item is not None
            for k in (_value_key(item),) if k
        )
    key = _value_key(value)
    return frozenset((key,)) if key else frozenset()


def _clauses(text: Any) -> list:
    if not isinstance(text, str) or not text:
        return []
    return [c.strip() for c in _CLAUSE_SPLIT.split(text) if c.strip()]


def _tombstone_rules(profile: dict) -> tuple:
    """读取解码后的墓碑，汇总 (标量禁值, 列表禁项)。

    FIX-C1：clear 只作废被清的旧值本身（只拦等于 old_value 的候选），
    old_value 为 None 时 keys 为空、不封禁字段。
    对应 tests/test_correction_guard.py 明确授权更新的 3 处旧断言：
      1. 原 test_tombstone_clear_field_level_blocks_even_new_value
         → test_tombstone_clear_blocks_old_value_but_allows_new_value
         （hours clear 后 8 不复活且 6 可写入）；
      2. 原 test_tombstone_clear_null_marker_blocks_whole_field
         → test_tombstone_clear_null_marker_does_not_block_new_values
         （old_value=None 的 clear 不封禁 hours 新值）；
      3. 原 test_tombstone_clear_list_blocks_all_old_items
         → test_tombstone_clear_list_blocks_old_items_but_allows_new_items
         （must_see clear 剔除旧项但放行新项）。
    """
    scalar_banned: dict = {}
    list_banned: dict = {}
    for entry in corr.void_entries(profile):
        field = entry.get("field")
        op = entry.get("op")
        if not isinstance(field, str) or field not in PROFILE_FIELDS:
            continue
        if op not in ("replace", "remove_value", "clear"):
            continue
        keys = _flatten_value_keys(entry.get("old_value"))
        if keys:
            scalar_banned.setdefault(field, set()).update(keys)
            list_banned.setdefault(field, set()).update(keys)
    return scalar_banned, list_banned


def _is_negated_mention(clause: str, value_text: str) -> bool:
    idx = clause.find(value_text)
    while idx != -1:
        before = clause[max(0, idx - 20):idx]
        after = clause[idx + len(value_text):idx + len(value_text) + 16]
        if any(neg in before for neg in _NEG_BEFORE):
            return True
        if any(neg in after for neg in _NEG_AFTER):
            return True
        idx = clause.find(value_text, idx + 1)
    return False


def _is_duration_mention(clause: str, value_text: str) -> bool:
    """纯数字/中文数字旧值是否出现在「8小时」「三小时」等明确时长语境。"""
    idx = clause.find(value_text)
    while idx != -1:
        if _DURATION_UNIT_RE.match(clause[idx + len(value_text):]):
            return True
        idx = clause.find(value_text, idx + 1)
    return False


def _scope_has_text_value(window: str) -> bool:
    """撤回标记邻近窗口是否出现非数值字段值（如「成都」「兵马俑」）。"""
    cleaned = _NUM_TOKEN_RE.sub(" ", window)
    for token in _SCOPE_PHRASES_SORTED:
        if token in cleaned:
            cleaned = cleaned.replace(token, " ")
    return any(run not in _SCOPE_PHRASES for run in _TEXT_TOKEN_RE.findall(cleaned))


def _revoke_scopes(later: str) -> frozenset:
    """后续撤回分句的作用域：{"num"} / {"text"}；空集表示无带明确对象的撤回标记。"""
    scopes = set()
    for marker in _LATER_REVOKE_MARKERS:
        start = 0
        while True:
            idx = later.find(marker, start)
            if idx == -1:
                break
            before = later[max(0, idx - 12):idx]
            after = later[idx + len(marker):idx + len(marker) + 12]
            window = before + " " + after
            found = set()
            if _NUM_TOKEN_RE.search(window) or any(w in window for w in _NUM_SCOPE_WORDS):
                found.add("num")
            if _scope_has_text_value(window):
                found.add("text")
            if not found:
                return frozenset()   # 标记无明确作用对象：由调用方保守处理
            scopes.update(found)
            start = idx + 1
    return frozenset(scopes)


def _is_origin_clause(clause: str) -> bool:
    """是否明确属于 origin（从…出发 / 出发地 / 起点）的分句。"""
    return bool(_ORIGIN_CLAUSE_RE.search(clause))


def _is_past_or_revoked(clause: str, clauses: list, index: int,
                        cand: str, field: str) -> bool:
    """复述旧话或同轮后续分句已替换/撤回 → 该分句不构成解禁。

    FIX-B4 / FIX-C1：后续替换/撤回按字段域（数值/时长 vs 文本）或就近旧值判断；
    空撤回标记分句（_revoke_scopes 为空且无撤回标记）与 origin 分句不整轮连坐；
    有撤回/替换标记但未指明对象（如「后来删了」）仍保守按撤回处理。
    """
    if any(marker in clause for marker in _PAST_REF_MARKERS):
        return True
    cand_scope = ("num" if (field in _NUMERIC_FIELDS or cand.isdigit()
                            or cand in _CN_DIGITS_VALUES) else "text")
    cand_variants = (cand,) + (_CN_DIGITS.get(cand, ()) if cand.isdigit() else ())
    for later in clauses[index + 1:]:
        # 就近按旧值：后续分句提到该旧值（含中文数字），否定/替换则撤回，肯定重提则不算
        hits = [v for v in cand_variants if v in later]
        if hits:
            if any(_is_negated_mention(later, v) for v in hits):
                return True
            continue
        if field != "origin" and _is_origin_clause(later):
            continue
        scopes = _revoke_scopes(later)
        if cand_scope in scopes:
            return True
        if not scopes and any(m in later for m in _LATER_REVOKE_MARKERS):
            return True
    return False


def _is_affirmative_clause(clause: str, value_text: str) -> bool:
    rest = clause.replace(value_text, "", 1).strip()
    if not rest.strip("".join(_AFFIRM_BARE) + " ，,。；;！!？?、\t"):
        return True
    # 裸数字/中文数字时长（「8小时」「三小时」）属明确重提，须无否定/过去/撤回语境
    if (value_text.isdigit() or value_text in _CN_DIGITS_VALUES) and \
            _is_duration_mention(clause, value_text):
        return True
    return any(cue in clause for cue in _AFFIRM_CUES)


def _affirmative_remention(value: Any, user_text: Any, field: str = "") -> bool:
    """本轮 `user_text` 是否明确肯定地重新提起该值（否定/引用/撤回语境一律不解禁）。"""
    key = _value_key(value)
    if not key or not isinstance(user_text, str) or not user_text:
        return False
    candidates = [key]
    if key.isdigit():
        candidates.extend(_CN_DIGITS.get(key, ()))
    clauses = _clauses(user_text)
    for cand in candidates:
        for index, clause in enumerate(clauses):
            if cand not in clause:
                continue
            if _is_negated_mention(clause, cand):
                continue
            if _is_past_or_revoked(clause, clauses, index, cand, field):
                continue
            if _is_affirmative_clause(clause, cand):
                return True
    return False


def _is_banned(field: str, value: Any, banned: dict) -> bool:
    return _value_key(value) in banned.get(field, ())


def _allowed_value(field: str, value: Any, user_text: Any, rules: tuple) -> Any:
    """按墓碑规则过滤单个字段值；返回新值（新列表）或 None 表示整字段丢弃。"""
    scalar_banned, list_banned = rules
    if isinstance(value, list):
        kept = []
        for item in value:
            if _is_banned(field, item, list_banned):
                if _affirmative_remention(item, user_text, field):
                    kept.append(item)
            else:
                kept.append(item)
        return kept or None
    if _is_banned(field, value, scalar_banned):
        if not _affirmative_remention(value, user_text, field):
            return None
    return value


def _is_negated_origin(clause: str, value_text: str) -> bool:
    idx = clause.find(value_text)
    while idx != -1:
        before = clause[max(0, idx - 12):idx]
        after = clause[idx + len(value_text):idx + len(value_text) + 8]
        if any(neg in before for neg in _ORIGIN_NEG_BEFORE):
            return True
        if any(neg in after for neg in _ORIGIN_NEG_AFTER):
            return True
        idx = clause.find(value_text, idx + 1)
    return False


def _origin_supported(value: Any, user_text_all: Any) -> bool:
    """全量历史用户原话中是否有「从…出发 / 出发地 / 起点 X」证据且含该值。"""
    key = _value_key(value)
    if not key or not isinstance(user_text_all, str) or key not in user_text_all:
        return False
    escaped = re.escape(key)
    from_re = re.compile(
        r"[从由]\s*" + _PRE_VALUE_CHARS + r"{0,12}" + escaped
        + r"[^，,。；;！!？?]{0,12}(?:" + _ORIGIN_VERB_RE + r")")
    label_re = re.compile(
        r"(?:" + _ORIGIN_LABEL_RE + r")\s*(?:是|为|在|：|:)?\s*"
        + r"[^，,。；;！!？?\s不非]{0,6}" + escaped)
    self_re = re.compile(
        escaped + r"\s*(?:作为|是|为|算)?\s*"
        r"(?:出发地|出发|启程|动身|起飞|过来的|来的|起点)")
    for clause in _clauses(user_text_all):
        if key not in clause or _is_negated_origin(clause, key):
            continue
        if from_re.search(clause) or label_re.search(clause) or self_re.search(clause):
            return True
    return False


def resolve_profile_priority(*, current: dict, session_intents: list,
                             confirmed: dict, candidates: dict) -> dict:
    """四级纯函数接缝；强意图同级按真实时间，等时按输入顺序。

    输入均为服务端已校验资料；不读取数据库，不把模型候选升级为用户要求。
    会话条目使用 field/value/timestamp；clear 用 value=None 表示撤回。
    此处不负责 orchestrator 装配。
    """
    out = {k: v for k, v in (candidates or {}).items() if k in PROFILE_FIELDS}
    out.update({k: v for k, v in (confirmed or {}).items() if k in PROFILE_FIELDS})
    grouped = {}
    for entry in session_intents or []:
        if isinstance(entry, dict) and entry.get("field") in PROFILE_FIELDS:
            grouped.setdefault(entry["field"], []).append(entry)
    for field, entries in grouped.items():
        latest = corr.latest_user_override({"user_overrides": entries})
        out[field] = latest.get("value")
    out.update({k: v for k, v in (current or {}).items() if k in PROFILE_FIELDS})
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def guard_filtered_profile(conv, filtered: dict, user_text: Any,
                           user_text_all: Any) -> dict:
    """纯函数守卫：只过滤 `filtered`，返回可安全交给 `_merge_profile` 的新 dict。

    输入：
      - `conv`：当前会话（只读 `conv.profile["_void"]` 墓碑）；
      - `filtered`：证据过滤后的抽取结果（只读，不修改）；
      - `user_text`：本轮用户新发言（用于「明确肯定重新提起」解禁判定）；
      - `user_text_all`：全量历史用户原话（用于 `origin` 出发地证据判定）。
    """
    rules = _tombstone_rules(getattr(conv, "profile", None) or {})
    out = {}
    for key, value in (filtered or {}).items():
        # 只放行画像公开字段：剥离 `_void` 等所有 `_` 内部键与 `*_remove`
        if not isinstance(key, str) or key not in PROFILE_FIELDS:
            continue
        # 仅保留用户确认过的 primary 单值确认锁；其余字段回到旧墓碑语义
        # （只拦已删/已纠正旧值、放行新值）。列表值按项由 _allowed_value 处理，
        # 不再整段丢弃，也不把列表直接传给只接受标量的 _affirmative_remention。
        profile = getattr(conv, "profile", None) or {}
        if key == "primary":
            confirmed = profile.get(corr.CONFIRMED_PRIMARY_KEY)
            if confirmed is not None and not isinstance(value, (list, tuple, dict)):
                if (_value_key(value) != _value_key(confirmed)
                        and not _affirmative_remention(value, user_text, key)):
                    continue
        kept = _allowed_value(key, value, user_text, rules)
        if kept is None or kept == "" or kept == []:
            continue
        if key == "origin" and not _origin_supported(kept, user_text_all):
            continue
        out[key] = kept
    return out
