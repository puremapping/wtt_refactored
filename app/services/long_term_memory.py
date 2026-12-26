#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""长期记忆候选与确认机制（010 US1：候选生成、确认、拒绝与查询）。

约束：
- 仅操作 ``memory_candidates`` 与 ``long_term_memories`` 两张表，不写 ``events``；
- 会话加载只调公开 ``load_session_for_actor``，不读 ``.env``、零网络/LLM；
- 所有 SQL 强制 ``user_id=?`` 归属过滤；先校验参数与值再写库（非法零写库）；
- 不打含记忆/证据原文的日志。
"""
import json
import re
import sqlite3
from datetime import datetime
from uuid import uuid4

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


def _ensure_tables(conn) -> None:
    """兜底建两张长期记忆表（幂等，随当前写事务提交）。"""
    conn.execute(_CANDIDATE_DDL)
    conn.execute(_MEMORY_DDL)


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
    for r in rows:
        c = _candidate_to_dict(r, mem_map.get(r["field"]))
        if c["field"] in mem_map and json.loads(mem_map[c["field"]]) == c["value"]:
            continue  # 与当前记忆值完全相等的 pending 项不返回
        items.append(c)
    items.sort(key=lambda c: _FIELD_ORDER.get(c["field"], len(MEMORY_FIELDS)))
    return items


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
            val = item["value"]
            ev = item["evidence"]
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
    return True


def clear_memories(user_id: str) -> int:
    """清空本人全部长期记忆与候选，返回记忆删除条数（幂等，无记忆返回 0）。"""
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
    return cleared
