#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""长期记忆候选与确认机制（010 US1：候选生成、确认、拒绝与查询；AUTO-1：自动提取开关）。

约束：
- 仅操作 ``memory_candidates``、``long_term_memories``、``memory_auto_extract``
  与 ``memory_rejected_items`` 表，不写 ``events``；
- 会话加载只调公开 ``load_session_for_actor``，不读 ``.env``、零网络/LLM；
- 所有 SQL 强制 ``user_id=?`` 归属过滤；先校验参数与值再写库（非法零写库）；
- 不打含记忆/证据原文的日志。
"""
import json
import re
import sqlite3
from datetime import datetime
from uuid import uuid4

import app.core.config as config
from app.core import db
from app.services.conversation import load_session_for_actor
from wtt_core.profile import clean_field_value

# ── 模块常量（对齐 data-model §1 / §3） ──
MEMORY_FIELDS = ("pace", "companions", "interests", "avoid")
FIELD_LABELS = {
    "pace": "节奏偏好",
    "companions": "常用同伴",
    "interests": "兴趣点",
    "avoid": "避免项",
}
LIST_MEMORY_FIELDS = frozenset({"interests", "avoid"})
PACE_VALUES = ("紧凑", "适中", "松散")
COMPANION_VALUES = ("独自", "情侣", "父母", "朋友", "带娃")
CANDIDATE_STATUSES = ("pending", "accepted", "rejected")
CANDIDATE_ACTIONS = frozenset({"confirm", "reject"})
MAX_ITEM_LEN = 60
MAX_LIST_ITEMS = 30
EVIDENCE_MAX_LEN = 60
MAX_SESSION_ID_LEN = 100
LONG_DIGIT_RUN_LEN = 11  # 连续 11 位及以上数字视为疑似证件/账号串，证据片段直接置空
_LONG_DIGIT_RUN_RE = re.compile(rf"\d{{{LONG_DIGIT_RUN_LEN},}}")

SENSITIVE_KEYWORDS = (
    "身份证", "银行卡", "手机号", "电话号码", "电话", "微信",
    "家庭住址", "住址", "户口本", "护照",
    "健康", "病史", "病历", "癌症", "艾滋", "糖尿病", "高血压",
    "宗教", "佛教", "基督教", "伊斯兰", "道教", "穆斯林",
    "党员", "政治立场", "党派", "同性恋", "异性恋", "性取向",
    "怀孕", "流产", "工资", "收入", "存款", "资产",
)

_UNSET = object()

_FIELD_ORDER = {f: idx for idx, f in enumerate(MEMORY_FIELDS)}

_CANDIDATE_DDL = """
CREATE TABLE IF NOT EXISTS memory_candidates (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    field       TEXT NOT NULL,
    value       TEXT NOT NULL,
    evidence    TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL,
    decided_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (user_id, session_id, field)
)
"""

_MEMORY_DDL = """
CREATE TABLE IF NOT EXISTS long_term_memories (
    id                TEXT PRIMARY KEY,
    user_id           TEXT NOT NULL,
    field             TEXT NOT NULL,
    value             TEXT NOT NULL,
    source_session_id TEXT NOT NULL DEFAULT '',
    evidence          TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (user_id, field)
)
"""


class NotFoundError(Exception):
    """记录或会话不存在（或不属于当前主体）。"""


_AUTO_EXTRACT_DDL = """
CREATE TABLE IF NOT EXISTS memory_auto_extract (
    user_id TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL
)
"""

_REJECTED_ITEMS_DDL = """
CREATE TABLE IF NOT EXISTS memory_rejected_items (
    user_id  TEXT NOT NULL,
    field    TEXT NOT NULL,
    item_key TEXT NOT NULL,
    PRIMARY KEY (user_id, field, item_key)
)
"""


def _ensure_tables(conn) -> None:
    """兜底建长期记忆与拒绝项明细表（幂等，随当前写事务提交）。"""
    conn.execute(_CANDIDATE_DDL)
    conn.execute(_MEMORY_DDL)
    conn.execute(_REJECTED_ITEMS_DDL)


def _ensure_auto_extract_table(conn) -> None:
    """兜底建自动提取用户开关表（仿 source_feedback._ensure_table，不改 db.py）。"""
    conn.execute(_AUTO_EXTRACT_DDL)


def auto_extract_enabled(user_id) -> bool:
    """用户级自动提取开关：纯 SELECT 读取，无记录/未建表默认 True，受 config 总开关约束。"""
    if not bool(getattr(config, "MEMORY_AUTO_EXTRACT_ENABLED", True)):
        return False
    uid = str(user_id or "").strip()
    if not uid:
        return False
    try:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT enabled FROM memory_auto_extract WHERE user_id=?",
                (uid,),
            ).fetchone()
    except sqlite3.OperationalError:
        return True
    return True if row is None else bool(row["enabled"])


def set_auto_extract_enabled(user_id, enabled) -> bool:
    """设置该用户的自动提取开关并返回落库后的布尔值（幂等 UPSERT）。"""
    uid = str(user_id or "").strip()
    if not uid:
        raise ValueError("用户身份不合法")
    flag = 1 if enabled else 0
    with db.connect() as conn:
        _ensure_auto_extract_table(conn)
        conn.execute(
            "INSERT INTO memory_auto_extract (user_id, enabled) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled",
            (uid, flag),
        )
    return bool(flag)


def is_sensitive(text) -> bool:
    """文本含任一敏感关键词子串即返回 True。"""
    s = text if isinstance(text, str) else str(text)
    return any(kw in s for kw in SENSITIVE_KEYWORDS)


def validate_memory_value(field, value):
    """校验并归一化记忆值；非法时抛 ValueError。"""
    if field not in MEMORY_FIELDS:
        raise ValueError("不支持的记忆字段")

    if field == "pace":
        if not isinstance(value, str):
            raise ValueError("节奏偏好必须是字符串")
        v = value.strip()
        if v not in PACE_VALUES or is_sensitive(v):
            raise ValueError("节奏偏好取值不合法")
        return v

    if field == "companions":
        if not isinstance(value, str):
            raise ValueError("常用同伴必须是字符串")
        v = value.strip()
        if v not in COMPANION_VALUES or is_sensitive(v):
            raise ValueError("常用同伴取值不合法")
        return v

    # 列表字段
    if not isinstance(value, list):
        raise ValueError("列表偏好必须是数组")
    result = []
    seen = set()
    for item in value:
        if not isinstance(item, str):
            raise ValueError("列表项必须是字符串")
        cleaned = clean_field_value(item)
        if not cleaned:
            continue  # 空/占位项跳过
        if len(cleaned) > MAX_ITEM_LEN or is_sensitive(cleaned):
            raise ValueError("列表项超长或包含敏感词")
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    if not result:
        raise ValueError("列表偏好不能为空")
    if len(result) > MAX_LIST_ITEMS:
        raise ValueError(f"列表偏好最多 {MAX_LIST_ITEMS} 项")
    return result


def format_value_text(field, value) -> str:
    """生成可读展示文本：列表用顿号连接，标量转字符串。"""
    if field in LIST_MEMORY_FIELDS:
        return "、".join(str(x) for x in value)
    return str(value)


def find_evidence_snippet(messages, field, value, max_len=EVIDENCE_MAX_LEN) -> str:
    """从用户原话中截取首个包含关键词的证据片段（≤max_len 字）。"""
    key = value if field not in LIST_MEMORY_FIELDS else (value[0] if value else "")
    if not isinstance(key, str) or not key or max_len <= 0:
        return ""
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        content = m.get("content")
        if m.get("role") != "user" or not isinstance(content, str):
            continue
        pos = content.find(key)
        if pos >= 0:
            start = max(0, pos - 10)
            # 回看起点落在数字串内部时，向前扩展到完整数字串开头，避免仅截到半截数字
            for run in re.finditer(r"\d+", content):
                if run.start() < start < run.end():
                    start = run.start()
                    break
            snippet = content[start:start + max_len].strip()
            # 敏感闸：命中敏感词或连续 11 位及以上数字时不落库用户原话片段
            if is_sensitive(snippet) or _LONG_DIGIT_RUN_RE.search(snippet):
                return ""
            return snippet
    return ""


def extract_profile_candidates(profile: dict, messages: list) -> list[dict]:
    """按 MEMORY_FIELDS 顺序提取合法稳定字段候选（每项恰 3 键）。"""
    items = []
    src = profile if isinstance(profile, dict) else {}
    for f in MEMORY_FIELDS:
        raw = src.get(f)
        if raw is None:
            continue
        try:
            val = validate_memory_value(f, raw)
        except ValueError:
            continue
        ev = find_evidence_snippet(messages, f, val)
        items.append({
            "field": f,
            "value": val,
            "evidence": ev[:EVIDENCE_MAX_LEN] if isinstance(ev, str) else "",
        })
    return items


# ---------------------------------------------------------------------------
# 行 → 公开 dict 转换
# ---------------------------------------------------------------------------

def _candidate_to_dict(row, mem_value_json) -> dict:
    field = row["field"]
    value = json.loads(row["value"])
    is_update = False
    if mem_value_json is not None:
        try:
            is_update = json.loads(mem_value_json) != value
        except (ValueError, TypeError):
            is_update = mem_value_json != row["value"]
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "field": field,
        "field_label": FIELD_LABELS[field],
        "value": value,
        "value_text": format_value_text(field, value),
        "kind": "update" if is_update else "new",
        "evidence": (row["evidence"] or "")[:EVIDENCE_MAX_LEN],
        "status": row["status"],
        "created_at": row["created_at"],
        "decided_at": row["decided_at"] or "",
    }


def _memory_to_dict(row) -> dict:
    field = row["field"]
    value = json.loads(row["value"])
    return {
        "id": row["id"],
        "field": field,
        "field_label": FIELD_LABELS[field],
        "value": value,
        "value_text": format_value_text(field, value),
        "source_session_id": row["source_session_id"] or "",
        "evidence": (row["evidence"] or "")[:EVIDENCE_MAX_LEN],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _load_memory_map(conn, user_id: str) -> dict:
    rows = conn.execute(
        "SELECT field, value FROM long_term_memories WHERE user_id=?",
        (user_id,),
    ).fetchall()
    return {r["field"]: r["value"] for r in rows}


def _list_candidates_conn(conn, user_id: str, session_id=None) -> list[dict]:
    if session_id:
        rows = conn.execute(
            "SELECT * FROM memory_candidates "
            "WHERE user_id=? AND status='pending' AND session_id=?",
            (user_id, session_id),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM memory_candidates "
            "WHERE user_id=? AND status='pending'",
            (user_id,),
        ).fetchall()
    mem_map = _load_memory_map(conn, user_id)
    items = []
    try:
        has_rejected_table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_rejected_items'"
        ).fetchone() is not None
    except sqlite3.OperationalError:
        has_rejected_table = False

    for r in rows:
        raw_val = json.loads(r["value"])
        if has_rejected_table:
            filtered = _filter_rejected(user_id, r["field"], raw_val, conn=conn)
            if filtered is None:
                continue  # 防御旧库残留脏 pending 行：过滤后为空/同当前记忆则跳过
            if filtered != raw_val:
                patched = dict(r)
                patched["value"] = json.dumps(filtered, ensure_ascii=False)
                r = patched
        c = _candidate_to_dict(r, mem_map.get(r["field"]))
        if c["field"] in mem_map and json.loads(mem_map[c["field"]]) == c["value"]:
            continue  # 与当前记忆值完全相等的 pending 项不返回
        items.append(c)
    items.sort(key=lambda c: _FIELD_ORDER.get(c["field"], len(MEMORY_FIELDS)))
    return items


def _item_key(item) -> str:
    """被拒项规范化键：与标量/列表项一一对应，不受 JSON 排版差异影响。"""
    return json.dumps(item, ensure_ascii=False, sort_keys=True)


def _filter_rejected_conn(conn, user_id, field, value, *, allow_current_memory=False):
    rejected_keys = {
        r["item_key"]
        for r in conn.execute(
            "SELECT item_key FROM memory_rejected_items WHERE user_id=? AND field=?",
            (str(user_id), field),
        ).fetchall()
    }
    if field in LIST_MEMORY_FIELDS:
        if not isinstance(value, list):
            return None
        filtered = [x for x in value if _item_key(x) not in rejected_keys]
        if not filtered:
            return None
        if not allow_current_memory:
            mem_row = conn.execute(
                "SELECT value FROM long_term_memories WHERE user_id=? AND field=?",
                (user_id, field),
            ).fetchone()
            if mem_row is not None:
                try:
                    if json.loads(mem_row["value"]) == filtered:
                        return None
                except (ValueError, TypeError):
                    pass
        return filtered
    return None if _item_key(value) in rejected_keys else value


def _filter_rejected(user_id, field, value, conn=None, *, allow_current_memory=False):
    """过滤已被拒项：列表剔除被拒项（空或等于已生效记忆返回 None），标量被拒返回 None。

    刷新路径传入当前事务 ``conn``，使过滤与 upsert 同事务完成；独立调用时自建只读连接。
    ``allow_current_memory=True`` 仅用于确认守卫：只判被拒项，不把「与已生效值相同」误判为被拒。
    """
    if conn is not None:
        return _filter_rejected_conn(
            conn, user_id, field, value,
            allow_current_memory=allow_current_memory,
        )
    try:
        with db.connect() as own_conn:
            return _filter_rejected_conn(
                own_conn, user_id, field, value,
                allow_current_memory=allow_current_memory,
            )
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return value
        raise


# ---------------------------------------------------------------------------
# 公开服务接口
# ---------------------------------------------------------------------------

def list_memories(user_id: str) -> list[dict]:
    """返回该用户全部长期记忆（9 键，按 MEMORY_FIELDS 顺序）。"""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM long_term_memories WHERE user_id=?",
            (user_id,),
        ).fetchall()
    items = [_memory_to_dict(r) for r in rows]
    items.sort(key=lambda m: _FIELD_ORDER.get(m["field"], len(MEMORY_FIELDS)))
    return items


def list_candidates(user_id: str, session_id: str | None = None) -> list[dict]:
    """返回该用户 pending 候选（11 键；过滤与当前记忆同值项；按字段顺序）。"""
    with db.connect() as conn:
        return _list_candidates_conn(conn, user_id, session_id or None)


def refresh_candidates(user: dict, session_id: str, *, now=None) -> list[dict]:
    """从会话画像刷新该用户的记忆候选（幂等、拒绝同值不复活）。"""
    if not isinstance(user, dict) or not user.get("id"):
        raise ValueError("用户身份不合法")
    if (
        not isinstance(session_id, str)
        or not session_id.strip()
        or len(session_id) > MAX_SESSION_ID_LEN
    ):
        raise ValueError("会话 ID 不合法")
    sid = session_id.strip()
    user_id = user["id"]
    now_iso = (now or datetime.now()).isoformat(timespec="seconds")

    conv = load_session_for_actor(sid, user)
    if conv is None:
        raise NotFoundError("会话不存在")

    extracted = extract_profile_candidates(conv.profile, conv.messages)

    with db.connect() as conn:
        _ensure_tables(conn)
        for item in extracted:
            f = item["field"]
            val = _filter_rejected(user_id, f, item["value"], conn=conn)
            if val is None:
                continue  # 全部被拒或过滤后等于当前记忆 → 不生成/不复活候选
            ev = item["evidence"]
            if val != item["value"]:
                ev = find_evidence_snippet(conv.messages, f, val)[:EVIDENCE_MAX_LEN]
            json_text = json.dumps(val, ensure_ascii=False)

            mem_row = conn.execute(
                "SELECT value FROM long_term_memories WHERE user_id=? AND field=?",
                (user_id, f),
            ).fetchone()
            if mem_row is not None and json.loads(mem_row["value"]) == val:
                continue  # 当前生效记忆已是该值 → 不生成候选

            cand_row = conn.execute(
                "SELECT id, status, value FROM memory_candidates "
                "WHERE user_id=? AND session_id=? AND field=?",
                (user_id, sid, f),
            ).fetchone()
            if cand_row is None:
                conn.execute(
                    "INSERT INTO memory_candidates "
                    "(id, user_id, session_id, field, value, evidence, status, created_at, decided_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, '')",
                    (f"mc_{uuid4().hex}", user_id, sid, f, json_text, ev, now_iso),
                )
            else:
                if cand_row["status"] == "rejected" and cand_row["value"] == json_text:
                    continue  # 拒绝后同值不复活
                if cand_row["status"] != "pending":
                    conn.execute(
                        "UPDATE memory_candidates "
                        "SET value=?, evidence=?, status='pending', decided_at='' "
                        "WHERE id=? AND user_id=?",
                        (json_text, ev, cand_row["id"], user_id),
                    )
                else:
                    conn.execute(
                        "UPDATE memory_candidates "
                        "SET value=?, evidence=? WHERE id=? AND user_id=?",
                        (json_text, ev, cand_row["id"], user_id),
                    )

        return _list_candidates_conn(conn, user_id, sid)


# ---------------------------------------------------------------------------
# 显式「你记住 / 不喜欢 / 别再安排」意图定向捕获（AUTO-3）
# ---------------------------------------------------------------------------

_REMEMBER_TRIGGER_RE = re.compile(r"(你记住|记住我|记住|别忘了|别忘)")
_NEG_PREFIX_RE = re.compile(
    r"(千万别|千万不要|别再给我(?:安排|推荐|去)?|别给我(?:安排|推荐)?|别再(?:安排|推荐)|"
    r"不喜欢|最讨厌|讨厌|受不了|不要|别安排|别推荐|别去|不爱吃|不爱|不吃|不去)"
)
_POS_PREFIX_RE = re.compile(
    r"(我特别喜欢|我非常喜欢|我很喜欢|我超爱|我喜欢)"
)
_POS_LIKE_WORD_RE = re.compile(r"(喜欢|超爱|最爱|偏好|爱)")
_PACE_WORD_RE = re.compile(r"(紧凑|适中|松散)")
# 否定结构：排除「人少」「小众」等含「少」的非否定词组，保留「少安排/少去/少推荐」真否定
_NEG_SIGNAL_RE = re.compile(r"(?:少安排|少去|少推荐|不|别)")
# 双重否定 / 非否定豁免片段：判否定前等长屏蔽（保留字符下标以便回溯原文切片）
_NEG_EXEMPTION_RE = re.compile(
    r"(?:不是不喜欢|没有不喜欢|没不喜欢|并不讨厌|不是讨厌|不是不|不讨厌|没有讨厌|并非不)"
)
# 触发短语紧邻第三人称主语时不视为用户本人偏好
_THIRD_PERSON_BEFORE_RE = re.compile(
    r"(?:男朋友|女朋友|他|她|它|朋友|室友|舍友|同事|同学|家人|老公|老婆|孩子|父母|爸妈|男友|女友)\s*$"
)
# 他人代述信号（「他让我记住他喜欢早起」等）整句跳过
_THIRD_PARTY_RELAY_RE = re.compile(
    r"(?:他|她|它|朋友|室友|舍友|同事|同学|家人|老公|老婆|孩子)(?:让我|告诉我|叫我)"
)
# 纯人称 / 非旅行对象黑名单（人际词不做 avoid 目标）
_NON_TRAVEL_AVOID_TARGETS = frozenset({
    "室友", "舍友", "男朋友", "女朋友", "男友", "女友", "老公", "老婆",
    "对象", "爸妈", "父母", "爸爸", "妈妈", "孩子", "同事", "同学", "朋友",
    "老板", "上司", "别人", "人家",
})
_CLAUSE_SEP_RE = re.compile(r"[，,。！!？?；;\n]")
_TRAILING_TONE_RE = re.compile(r"[了啦吧啊呀呢哦，。、！？!?,.\s]+$")


def _mask_neg_exemptions(text: str) -> str:
    return _NEG_EXEMPTION_RE.sub(lambda m: " " * len(m.group(0)), text)


def _first_personal_neg_match(pattern, text: str):
    """返回首个非紧邻第三人称主语的否定匹配。"""
    for m in pattern.finditer(text):
        if not _THIRD_PERSON_BEFORE_RE.search(text[:m.start()]):
            return m
    return None


def _clean_explicit_target(raw) -> str:
    """清洗触发词后的目标短语：截断子句、去尾部语气词/标点、去「去」前缀与占位词。"""
    if not isinstance(raw, str):
        return ""
    s = _CLAUSE_SEP_RE.split(raw.strip(), maxsplit=1)[0].strip()
    prev = None
    while prev != s:
        prev = s
        s = _TRAILING_TONE_RE.sub("", s).strip()
    if s.startswith("我的") and len(s) > 2:
        s = s[2:].strip()
    elif s.startswith("我") and len(s) > 1:
        s = s[1:].strip()
    if s.startswith("去"):
        s = s[1:].strip()
    cleaned = clean_field_value(s)
    if cleaned.startswith("去"):
        cleaned = cleaned[1:].strip()
    return cleaned


def _explicit_evidence(text, max_len: int = EVIDENCE_MAX_LEN) -> str:
    """显式原话截断 ≤max_len，过敏感词与连续长数字闸（命中置空串）。"""
    if not isinstance(text, str):
        return ""
    snippet = text.strip()[:max_len].strip()
    if not snippet or is_sensitive(snippet) or _LONG_DIGIT_RUN_RE.search(snippet):
        return ""
    return snippet


def _valid_explicit_item(item, field="avoid") -> bool:
    """候选项硬闸：字符串、≤60 字、非占位（avoid 另排人称对象）、非敏感、无长数字、过校验。"""
    if not isinstance(item, str) or not item or len(item) > MAX_ITEM_LEN:
        return False
    if field == "avoid" and any(kw in item for kw in _NON_TRAVEL_AVOID_TARGETS):
        return False
    if is_sensitive(item) or _LONG_DIGIT_RUN_RE.search(item):
        return False
    if not clean_field_value(item):
        return False
    try:
        validate_memory_value("avoid", [item])
    except ValueError:
        return False
    return True


def _extract_explicit_from_message(text: str) -> list[dict]:
    """对单条用户原话做确定性显式意图提取，返回 [{field, value, evidence}]。"""
    if not isinstance(text, str) or not text.strip():
        return []
    text = text.strip()
    if _THIRD_PARTY_RELAY_RE.search(text):
        return []
    ev = _explicit_evidence(text)
    results = []

    m = _REMEMBER_TRIGGER_RE.search(text)
    if m is not None:
        after = text[m.end():].strip(" \t\r\n，,。:：、!！?？")
        if after and after not in ("了", "哦", "啊"):
            body = after
        else:
            body = _TRAILING_TONE_RE.sub("", text[:m.start()]).strip()
        if not body:
            return results

        masked_body = _mask_neg_exemptions(body)
        neg_match = _first_personal_neg_match(_NEG_PREFIX_RE, masked_body)
        sig = _first_personal_neg_match(_NEG_SIGNAL_RE, masked_body)
        if neg_match is not None or sig is not None:
            if neg_match is not None:
                raw = body[neg_match.end():]
            else:
                raw = body[sig.end():]
                raw = re.sub(r"^(?:喜欢|爱)", "", raw)
            item = _clean_explicit_target(raw)
            if _valid_explicit_item(item, "avoid"):
                results.append({"field": "avoid", "value": item, "evidence": ev})
            return results

        # 正向分支同样在等长屏蔽后的 masked_body 上定位，再按同下标回切原文；
        # 避免「你记住我不是不喜欢博物馆」在豁免片段中误搜到「喜欢」。
        if _POS_LIKE_WORD_RE.search(masked_body):
            pace_match = _PACE_WORD_RE.search(masked_body)
            if pace_match is not None:
                results.append({
                    "field": "pace", "value": pace_match.group(0), "evidence": ev
                })
                return results
            lm = _POS_LIKE_WORD_RE.search(masked_body)
            item = _clean_explicit_target(body[lm.end():])
            if _valid_explicit_item(item, "interests"):
                results.append({
                    "field": "interests", "value": item, "evidence": ev
                })
            return results
        # 「记住 / 别忘」句无法确定具体偏好值 → 不猜、不生成（如纯提醒「别忘带伞」）
        return results

    neg_match = _first_personal_neg_match(_NEG_PREFIX_RE, _mask_neg_exemptions(text))
    if neg_match is not None:
        item = _clean_explicit_target(text[neg_match.end():])
        if _valid_explicit_item(item, "avoid"):
            results.append({"field": "avoid", "value": item, "evidence": ev})
        return results

    pos_match = _POS_PREFIX_RE.search(text)
    if pos_match is not None:
        pace_match = _PACE_WORD_RE.search(text)
        if pace_match is not None:
            results.append({
                "field": "pace", "value": pace_match.group(0), "evidence": ev
            })
            return results
        item = _clean_explicit_target(text[pos_match.end():])
        if _valid_explicit_item(item, "interests"):
            results.append({"field": "interests", "value": item, "evidence": ev})
    return results


def refresh_explicit_memory_intents(user: dict, session_id: str, *, now=None) -> list[dict]:
    """显式意图定向捕获 pending 候选（本地确定性规则，零 LLM，绝不自动确认）。

    - 仅写 ``memory_candidates``（``UNIQUE(user_id, session_id, field)`` 复用既有 upsert）；
    - 列表字段合并：已生效记忆 ∪ 上游画像合法列表项 ∪ 显式命中项（保序去重），
      防覆盖已确认记忆与本轮上游画像项，合并后统一经 ``_filter_rejected`` 剔除被拒项；
    - 拒绝项持久记忆在 ``memory_rejected_items``，跨会话/不同值并集均不复活被拒项；
    - 非 pending 重置 pending 并清空 decided_at、保留首次 created_at（重置后值绝不含被拒项）；
    - `别忘` 仅在子句能解析为具体偏好值时产候选，纯提醒事项（如带伞）不产。
    """
    if not isinstance(user, dict) or not user.get("id"):
        raise ValueError("用户身份不合法")
    if (
        not isinstance(session_id, str)
        or not session_id.strip()
        or len(session_id) > MAX_SESSION_ID_LEN
    ):
        raise ValueError("会话 ID 不合法")
    sid = session_id.strip()
    user_id = user["id"]
    now_iso = (now or datetime.now()).isoformat(timespec="seconds")

    conv = load_session_for_actor(sid, user)
    if conv is None:
        raise NotFoundError("会话不存在")

    user_msgs = [
        m.get("content") for m in (conv.messages or [])
        if isinstance(m, dict) and m.get("role") == "user"
        and isinstance(m.get("content"), str)
    ]

    # 汇总该会话内用户消息中的显式信号：列表字段累积去重，pace 取最后一次明确表述
    list_items = {"interests": [], "avoid": []}
    list_evidence = {"interests": "", "avoid": ""}
    pace_val = None
    pace_ev = ""

    for text in user_msgs:
        for it in _extract_explicit_from_message(text):
            f = it["field"]
            if f == "pace":
                pace_val = it["value"]
                pace_ev = it["evidence"]
            elif it["value"] not in list_items[f]:
                list_items[f].append(it["value"])
                if not list_evidence[f]:
                    list_evidence[f] = it["evidence"]

    # 上游 profile 中已通过 validate_memory_value 的列表项（防显式合并覆盖画像独有项）
    profile_list_items = {"interests": [], "avoid": []}
    for f in ("interests", "avoid"):
        raw_p = (conv.profile or {}).get(f)
        if raw_p is None:
            continue
        try:
            profile_list_items[f] = list(validate_memory_value(f, raw_p))
        except ValueError:
            continue

    with db.connect() as conn:
        _ensure_tables(conn)
        for f in ("pace", "interests", "avoid"):
            if f == "pace":
                if pace_val is None:
                    continue
                new_val = pace_val
                ev = pace_ev
            else:
                new_items = list_items[f]
                prof_items = profile_list_items[f]
                if not new_items and not prof_items:
                    continue
                ev = list_evidence[f]

            mem_row = conn.execute(
                "SELECT value FROM long_term_memories WHERE user_id=? AND field=?",
                (user_id, f),
            ).fetchone()
            mem_val = None
            if mem_row is not None:
                try:
                    mem_val = json.loads(mem_row["value"])
                except ValueError:
                    mem_val = None

            if f in LIST_MEMORY_FIELDS:
                merged = []
                if isinstance(mem_val, list):
                    merged.extend(mem_val)
                for x in prof_items:
                    if x not in merged:
                        merged.append(x)
                for x in new_items:
                    if x not in merged:
                        merged.append(x)
                try:
                    val = validate_memory_value(f, merged)
                except ValueError:
                    continue  # 合并值非法（超长/超项数/敏感）→ 整字段跳过
                if any(is_sensitive(x) or _LONG_DIGIT_RUN_RE.search(x) for x in val):
                    continue
            else:
                try:
                    val = validate_memory_value(f, new_val)
                except ValueError:
                    continue

            val = _filter_rejected(user_id, f, val, conn=conn)
            if val is None:
                continue  # 全部被拒或过滤后等于当前已生效记忆 → 跳过
            if mem_val is not None and mem_val == val:
                continue  # 与当前已生效记忆值完全一致 → 无需生成候选

            if not ev and f in LIST_MEMORY_FIELDS:
                ev = find_evidence_snippet(conv.messages, f, val)[:EVIDENCE_MAX_LEN]

            json_text = json.dumps(val, ensure_ascii=False)
            cand_row = conn.execute(
                "SELECT id, status, value FROM memory_candidates "
                "WHERE user_id=? AND session_id=? AND field=?",
                (user_id, sid, f),
            ).fetchone()
            if cand_row is None:
                conn.execute(
                    "INSERT INTO memory_candidates "
                    "(id, user_id, session_id, field, value, evidence, status, created_at, decided_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, '')",
                    (f"mc_{uuid4().hex}", user_id, sid, f, json_text, ev, now_iso),
                )
            else:
                if cand_row["status"] == "rejected" and cand_row["value"] == json_text:
                    continue  # 拒绝后同值不复活
                if cand_row["status"] != "pending":
                    conn.execute(
                        "UPDATE memory_candidates "
                        "SET value=?, evidence=?, status='pending', decided_at='' "
                        "WHERE id=? AND user_id=?",
                        (json_text, ev, cand_row["id"], user_id),
                    )
                else:
                    conn.execute(
                        "UPDATE memory_candidates "
                        "SET value=?, evidence=? WHERE id=? AND user_id=?",
                        (json_text, ev, cand_row["id"], user_id),
                    )

        return _list_candidates_conn(conn, user_id, sid)


def act_on_candidate(user_id: str, candidate_id: str, action: str, *, value=_UNSET, now=None) -> dict:
    """确认（可带编辑值）或拒绝一条候选；非法值/动作零写库。"""
    if not isinstance(action, str) or action not in CANDIDATE_ACTIONS:
        raise ValueError("不支持的操作")

    now_iso = (now or datetime.now()).isoformat(timespec="seconds")

    # 先读候选（带 user_id 归属过滤），确认值在开启写事务前完成校验
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM memory_candidates WHERE id=? AND user_id=?",
            (candidate_id, user_id),
        ).fetchone()
    if row is None:
        raise NotFoundError("记录不存在")

    if action == "reject":
        with db.connect() as conn:
            _ensure_tables(conn)
            cur = conn.execute(
                "SELECT status FROM memory_candidates WHERE id=? AND user_id=?",
                (candidate_id, user_id),
            ).fetchone()
            if cur is None:
                raise NotFoundError("记录不存在")
            if cur["status"] != "accepted":
                conn.execute(
                    "UPDATE memory_candidates SET status='rejected', decided_at=? "
                    "WHERE id=? AND user_id=? AND status != 'accepted'",
                    (now_iso, candidate_id, user_id),
                )
            updated = conn.execute(
                "SELECT * FROM memory_candidates WHERE id=? AND user_id=?",
                (candidate_id, user_id),
            ).fetchone()
            if updated is None:
                raise NotFoundError("记录不存在")
            mem_map = _load_memory_map(conn, user_id)
            if updated["status"] == "rejected":
                rejected_val = json.loads(updated["value"])
                items = rejected_val if isinstance(rejected_val, list) else [rejected_val]
                for rejected_item in items:
                    conn.execute(
                        "INSERT OR IGNORE INTO memory_rejected_items "
                        "(user_id, field, item_key) VALUES (?, ?, ?)",
                        (user_id, updated["field"], _item_key(rejected_item)),
                    )
                # 同事务内 fail-closed 清理该用户该字段的其它 pending 行，
                # 防止跨会话已存在 pending 行复活刚被拒的项。
                field = updated["field"]
                mem_val = None
                if field in mem_map:
                    try:
                        mem_val = json.loads(mem_map[field])
                    except (ValueError, TypeError):
                        pass
                pending_rows = conn.execute(
                    "SELECT id, value FROM memory_candidates "
                    "WHERE user_id=? AND field=? AND status='pending'",
                    (user_id, field),
                ).fetchall()
                for p in pending_rows:
                    try:
                        p_val = json.loads(p["value"])
                    except (ValueError, TypeError):
                        continue
                    kept = _filter_rejected(user_id, field, p_val, conn=conn)
                    if kept is None or mem_val == kept:
                        conn.execute(
                            "DELETE FROM memory_candidates WHERE id=? AND user_id=?",
                            (p["id"], user_id),
                        )
                    elif kept != p_val:
                        conn.execute(
                            "UPDATE memory_candidates SET value=? WHERE id=? AND user_id=?",
                            (json.dumps(kept, ensure_ascii=False), p["id"], user_id),
                        )
        return {
            "candidate": _candidate_to_dict(updated, mem_map.get(updated["field"])),
            "memory": None,
        }

    # action == "confirm"：先校验值并序列化，再开写事务
    raw_value = json.loads(row["value"]) if value is _UNSET else value
    new_value = validate_memory_value(row["field"], raw_value)
    json_text = json.dumps(new_value, ensure_ascii=False)

    # 并发确认同一字段时，INSERT 可能撞 UNIQUE(user_id, field)；
    # 撞唯一约束时对方事务已提交，回滚后在新连接重读候选与记忆，走更新/幂等分支。
    # 每次 attempt 开头在事务内重读候选行，确保并发后 idempotent 判定基于最新状态。
    for attempt in range(3):
        try:
            with db.connect() as conn:
                _ensure_tables(conn)
                cur_row = conn.execute(
                    "SELECT * FROM memory_candidates WHERE id=? AND user_id=?",
                    (candidate_id, user_id),
                ).fetchone()
                if cur_row is None:
                    raise NotFoundError("记录不存在")
                field = cur_row["field"]
                session_id = cur_row["session_id"]
                evidence = cur_row["evidence"]
                if field != row["field"]:
                    raw_value = json.loads(cur_row["value"]) if value is _UNSET else value
                    new_value = validate_memory_value(field, raw_value)
                    json_text = json.dumps(new_value, ensure_ascii=False)

                mem_row = conn.execute(
                    "SELECT * FROM long_term_memories WHERE user_id=? AND field=?",
                    (user_id, field),
                ).fetchone()

                idempotent = (
                    mem_row is not None
                    and mem_row["value"] == json_text
                    and cur_row["status"] == "accepted"
                    and mem_row["source_session_id"] == session_id
                )
                if _filter_rejected(
                    user_id, field, new_value, conn=conn,
                    allow_current_memory=True,
                ) != new_value:
                    raise ValueError("候选包含已拒绝项，无法确认")
                if not idempotent:
                    if mem_row is None:
                        conn.execute(
                            "INSERT INTO long_term_memories "
                            "(id, user_id, field, value, source_session_id, evidence, created_at, updated_at) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                f"m_{uuid4().hex}", user_id, field, json_text,
                                session_id, evidence, now_iso, now_iso,
                            ),
                        )
                    else:
                        conn.execute(
                            "UPDATE long_term_memories "
                            "SET value=?, source_session_id=?, evidence=?, updated_at=? "
                            "WHERE id=? AND user_id=?",
                            (json_text, session_id, evidence, now_iso, mem_row["id"], user_id),
                        )
                    conn.execute(
                        "UPDATE memory_candidates "
                        "SET status='accepted', value=?, decided_at=? WHERE id=? AND user_id=?",
                        (json_text, now_iso, candidate_id, user_id),
                    )

                updated_cand = conn.execute(
                    "SELECT * FROM memory_candidates WHERE id=? AND user_id=?",
                    (candidate_id, user_id),
                ).fetchone()
                updated_mem = conn.execute(
                    "SELECT * FROM long_term_memories WHERE user_id=? AND field=?",
                    (user_id, field),
                ).fetchone()
                return {
                    "candidate": _candidate_to_dict(updated_cand, updated_mem["value"]),
                    "memory": _memory_to_dict(updated_mem),
                }
        except sqlite3.IntegrityError:
            if attempt >= 2:
                raise
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------------------
# US2：长期记忆编辑 / 删除 / 清空
# ---------------------------------------------------------------------------

def update_memory(user_id: str, memory_id: str, value, *, now=None) -> dict:
    """编辑本人某条长期记忆的值；同值幂等不改 updated_at，保留追溯字段。"""
    now_iso = (now or datetime.now()).isoformat(timespec="seconds")
    with db.connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT * FROM long_term_memories WHERE id=? AND user_id=?",
            (memory_id, user_id),
        ).fetchone()
        if row is None:
            raise NotFoundError("记录不存在")

        new_value = validate_memory_value(row["field"], value)
        if json.loads(row["value"]) == new_value:
            return _memory_to_dict(row)

        json_text = json.dumps(new_value, ensure_ascii=False)
        cur = conn.execute(
            "UPDATE long_term_memories SET value=?, updated_at=? WHERE id=? AND user_id=?",
            (json_text, now_iso, memory_id, user_id),
        )
        updated = conn.execute(
            "SELECT * FROM long_term_memories WHERE id=? AND user_id=?",
            (memory_id, user_id),
        ).fetchone()
        if cur.rowcount == 0 or updated is None:
            raise NotFoundError("记录不存在")
        return _memory_to_dict(updated)


def delete_memory(user_id: str, memory_id: str) -> bool:
    """物理删除本人某条长期记忆，并同步清理该字段的全部本人候选；不存在或越权 False。"""
    with db.connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT field FROM long_term_memories WHERE id=? AND user_id=?",
            (memory_id, user_id),
        ).fetchone()
        if row is None:
            return False
        conn.execute(
            "DELETE FROM long_term_memories WHERE id=? AND user_id=?",
            (memory_id, user_id),
        )
        conn.execute(
            "DELETE FROM memory_candidates WHERE user_id=? AND field=?",
            (user_id, row["field"]),
        )
        conn.execute(
            "DELETE FROM memory_rejected_items WHERE user_id=? AND field=?",
            (user_id, row["field"]),
        )
    return True


def clear_memories(user_id: str) -> int:
    """清空本人全部长期记忆、候选与被拒项记录，返回记忆删除条数（幂等，无记忆返回 0）。"""
    with db.connect() as conn:
        _ensure_tables(conn)
        cur = conn.execute(
            "DELETE FROM long_term_memories WHERE user_id=?",
            (user_id,),
        )
        cleared = int(cur.rowcount)
        conn.execute(
            "DELETE FROM memory_candidates WHERE user_id=?",
            (user_id,),
        )
        conn.execute(
            "DELETE FROM memory_rejected_items WHERE user_id=?",
            (user_id,),
        )
    return cleared
