#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信源反馈与偏好权重服务（009 US1 底座）。

依据 ``specs/009-source-feedback/data-model.md`` §1–§3 与
``contracts/evidence-feedback-contracts.md`` K1–K3 实现：

- 纯函数：``source_key_for`` / ``is_valid_anon_id`` / ``compute_decay`` /
  ``compute_weight`` / ``preference_label``。
- 存储分层：登录用户走 SQLite ``source_feedback`` 表（所有 SQL 强制
  ``WHERE user_id=?``）；匿名用户只进进程内 ``_ANON_STORE``（带锁 + 滑动 TTL），
  绝不写 SQLite。
- 三态写：``up`` / ``down`` 落行（同值同 reason 不改 ``updated_at``），
  ``clear`` 删除该键记录并返回中性项。

本模块不在导入期触发任何数据库连接；DB 连接统一经 ``db_module.connect()``
动态获取，以便测试通过 monkeypatch ``app.core.db.DB_PATH`` 隔离到临时库。
"""
import math
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import app.core.config as config
import app.core.db as db_module
from app.services.evidence import DIMENSIONS

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

REASON_LABELS = {
    "accurate": "信息准",
    "helpful": "有帮助",
    "spammy": "广告多",
    "outdated": "过时了",
    "unreliable": "不靠谱",
}

_VALUES = ("up", "down", "clear")
_VALID_DIMENSIONS = ("*",) + tuple(DIMENSIONS.keys())
_ANON_ID_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")
_MAX_SOURCE_KEY_LEN = 200
_MAX_SOURCE_NAME_LEN = 100

_SOURCE_FEEDBACK_DDL = """
CREATE TABLE IF NOT EXISTS source_feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    source_key  TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    dimension   TEXT NOT NULL DEFAULT '*',
    value       TEXT NOT NULL,
    reason      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (user_id, source_key, dimension)
)
"""

# 匿名反馈内存存储：(subject_id, source_key, dimension) -> row dict（含 expires_at）
_ANON_STORE = {}
_ANON_LOCK = threading.Lock()

# ---------------------------------------------------------------------------
# 纯函数
# ---------------------------------------------------------------------------


def source_key_for(source_url, source_kind, source_name) -> str:
    """http(s) URL → ``domain:<host>``（小写、去开头 ``www.``）；否则 ``kind:<kind>:<name>``。"""
    if isinstance(source_url, str) and source_url.strip():
        try:
            parts = urlsplit(source_url.strip())
            hostname = parts.hostname
        except ValueError:
            parts = None
            hostname = None
        if parts is not None and parts.scheme.lower() in ("http", "https") and hostname:
            host = hostname.lower()
            if host.startswith("www."):
                host = host[4:]
            if host:
                return "domain:" + host
    return (
        "kind:"
        + str(source_kind or "").strip()
        + ":"
        + str(source_name or "").strip()
    )


def is_valid_anon_id(anon_id) -> bool:
    """匿名标识必须是 8–64 位 ``[A-Za-z0-9_-]`` 字符串。"""
    return isinstance(anon_id, str) and _ANON_ID_RE.fullmatch(anon_id) is not None


def compute_decay(age_seconds, half_life_seconds) -> float:
    """半衰期指数衰减：age<=0 或 half_life<=0 返回 1.0。"""
    if age_seconds <= 0 or half_life_seconds <= 0:
        return 1.0
    return 0.5 ** (age_seconds / half_life_seconds)


def _parse_iso(value):
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def compute_weight(
    feedback_rows,
    dimension="*",
    *,
    now=None,
    min_w=None,
    max_w=None,
    step=None,
    half_life_days=None,
) -> float:
    """按维度作用域合成偏好权重因子。

    - 匹配行：``dimension=="*"`` 只算全局行；否则算全局行 + 该维度行。
    - 无匹配行返回精确 ``1.0``。
    - ``min_w/max_w/step/half_life_days`` 为 None 时动态读 config 默认值。
    """
    if min_w is None:
        min_w = config.SOURCE_FEEDBACK_MIN_WEIGHT
    if max_w is None:
        max_w = config.SOURCE_FEEDBACK_MAX_WEIGHT
    if step is None:
        step = config.SOURCE_FEEDBACK_STEP
    if half_life_days is None:
        half_life_days = config.SOURCE_FEEDBACK_HALF_LIFE_DAYS
    if now is None:
        now = datetime.now()

    half_life_seconds = float(half_life_days) * 86400.0
    matched = []
    for row in feedback_rows or []:
        row_dim = row.get("dimension", "*")
        if row_dim == "*" or (dimension != "*" and row_dim == dimension):
            matched.append(row)

    if not matched:
        return 1.0

    net = 0.0
    for row in matched:
        value = row.get("value")
        if value == "up":
            sign = 1.0
        elif value == "down":
            sign = -1.0
        else:
            sign = 0.0
        ts = _parse_iso(row.get("updated_at"))
        if ts is None:
            age = 0.0
        else:
            if ts.tzinfo is not None and now.tzinfo is None:
                ts = ts.replace(tzinfo=None)
            elif ts.tzinfo is None and now.tzinfo is not None:
                ts = ts.replace(tzinfo=now.tzinfo)
            try:
                age = max(0.0, (now - ts).total_seconds())
            except TypeError:
                age = 0.0
        net += sign * compute_decay(age, half_life_seconds)

    factor = 1.0 + float(step) * net
    return min(float(max_w), max(float(min_w), factor))


def preference_label(weight: float) -> str:
    """权重因子 → 中文偏好标签（中性返回空串）。"""
    w = float(weight)
    if abs(w - 1.0) < 1e-9:
        return ""
    if w > 1.0:
        return f"偏好提升（权重 {w:.2f}）"
    return f"偏好降低（权重 {w:.2f}）"


# ---------------------------------------------------------------------------
# 校验辅助
# ---------------------------------------------------------------------------


def _validate_subject(subject_kind, subject_id):
    if subject_kind not in ("user", "anon"):
        raise ValueError("反馈主体类型非法，仅支持 user 或 anon")
    if subject_kind == "anon":
        if not is_valid_anon_id(subject_id):
            raise ValueError("匿名标识格式非法")
    else:
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise ValueError("用户标识非法")
    return subject_kind, subject_id


def _validate_source_key(source_key) -> str:
    if not isinstance(source_key, str):
        raise ValueError("信源键必须为字符串")
    text = source_key.strip()
    if not text:
        raise ValueError("信源键不能为空")
    if len(text) > _MAX_SOURCE_KEY_LEN:
        raise ValueError("信源键过长（最多 200 字符）")
    if any(ord(ch) < 0x20 for ch in text):
        raise ValueError("信源键不能包含控制字符")
    return text


def _validate_dimension(dimension) -> str:
    if not isinstance(dimension, str) or dimension not in _VALID_DIMENSIONS:
        raise ValueError("维度参数非法")
    return dimension


def _validate_reason(reason) -> str:
    if not isinstance(reason, str) or (reason != "" and reason not in REASON_LABELS):
        raise ValueError("反馈原因非法")
    return reason


# ---------------------------------------------------------------------------
# 信源冗余字段解析（直接 source_key vs evidence_id 推导）
# ---------------------------------------------------------------------------


def _derive_source_from_evidence(evidence_id):
    """按 evidence_id 只读查证据并推导 (source_key, source_kind, source_name)。"""
    if type(evidence_id) is not int:
        raise ValueError("证据编号必须为整数")
    if evidence_id <= 0:
        raise ValueError("证据不存在")
    try:
        with db_module.connect() as conn:
            row = conn.execute(
                "SELECT source_url, source_kind, source_name FROM evidence_records WHERE id=?",
                (evidence_id,),
            ).fetchone()
    except sqlite3.OperationalError:
        row = None
    if row is None:
        raise ValueError("证据不存在")
    source_url = row["source_url"] if "source_url" in row.keys() else ""
    source_kind = row["source_kind"] if "source_kind" in row.keys() else ""
    source_name = row["source_name"] if "source_name" in row.keys() else ""
    key = source_key_for(source_url, source_kind, source_name)
    return key, str(source_kind or ""), str(source_name or "")[:_MAX_SOURCE_NAME_LEN]


def _resolve_source(source_key, evidence_id):
    """解析最终 (source_key, source_kind, source_name)；source_key 优先。"""
    if source_key is not None:
        key = _validate_source_key(source_key)
        return key, "", key[:_MAX_SOURCE_NAME_LEN]
    if evidence_id is None:
        raise ValueError("必须提供 source_key 或 evidence_id")
    return _derive_source_from_evidence(evidence_id)


# ---------------------------------------------------------------------------
# FeedbackItem 构造
# ---------------------------------------------------------------------------


def _reason_text(value, reason_label) -> str:
    if value == "up":
        base = "你标记为有用"
    elif value == "down":
        base = "你标记为不靠谱"
    else:
        return "未反馈"
    if reason_label:
        return f"{base}（{reason_label}）"
    return base


def _make_item(row, weight: float) -> dict:
    value = row.get("value") or ""
    reason = row.get("reason") or ""
    reason_label = REASON_LABELS.get(reason, "")
    return {
        "source_key": row.get("source_key") or "",
        "source_kind": row.get("source_kind") or "",
        "source_name": row.get("source_name") or (row.get("source_key") or ""),
        "dimension": row.get("dimension") or "*",
        "value": value,
        "reason": reason,
        "reason_label": reason_label,
        "weight": weight,
        "preference_label": preference_label(weight),
        "updated_at": row.get("updated_at") or "",
        "reason_text": _reason_text(value, reason_label),
    }


def _clear_item(source_key, source_kind, source_name, dimension) -> dict:
    return {
        "source_key": source_key,
        "source_kind": source_kind or "",
        "source_name": source_name or source_key,
        "dimension": dimension,
        "value": "clear",
        "reason": "",
        "reason_label": "",
        "weight": 1.0,
        "preference_label": "",
        "updated_at": "",
        "reason_text": "未反馈",
    }


# ---------------------------------------------------------------------------
# 匿名内存存储辅助（调用方必须持有 _ANON_LOCK）
# ---------------------------------------------------------------------------


def _purge_expired_locked(now) -> None:
    expired = [
        key
        for key, row in _ANON_STORE.items()
        if now >= row["expires_at"]
    ]
    for key in expired:
        del _ANON_STORE[key]


def _anon_max_entries() -> int:
    """匿名存储容量上限（至少 1，避免配置成 0 导致无法写入）。"""
    try:
        value = int(getattr(config, "SOURCE_FEEDBACK_ANON_MAX_ENTRIES", 5000))
    except (TypeError, ValueError):
        value = 5000
    return max(1, value)


def _enforce_anon_capacity_locked() -> None:
    """为即将写入的新条目腾位：先清过期项，仍满则按最早 expires_at 淘汰。"""
    max_entries = _anon_max_entries()
    while len(_ANON_STORE) >= max_entries:
        victim = min(_ANON_STORE.items(), key=lambda kv: kv[1]["expires_at"])[0]
        del _ANON_STORE[victim]


def _anon_rows_locked(subject_id, source_key=None) -> list:
    rows = []
    for (sid, sk, _dim), row in _ANON_STORE.items():
        if sid != subject_id:
            continue
        if source_key is not None and sk != source_key:
            continue
        rows.append(dict(row))
    return rows


def _anon_expires_at(now):
    ttl = int(config.SOURCE_FEEDBACK_ANON_TTL_SECONDS)
    return now + timedelta(seconds=ttl)


# ---------------------------------------------------------------------------
# 登录 DB 存储辅助
# ---------------------------------------------------------------------------


def _ensure_table(conn) -> None:
    """写前防御性建表兜底（临时库未 init_db 时也能写入）。"""
    conn.execute(_SOURCE_FEEDBACK_DDL)


def _db_rows_for_subject(subject_id, source_key=None) -> list:
    try:
        with db_module.connect() as conn:
            if source_key is None:
                rows = conn.execute(
                    "SELECT * FROM source_feedback WHERE user_id=? "
                    "ORDER BY source_key, dimension",
                    (subject_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM source_feedback WHERE user_id=? AND source_key=? "
                    "ORDER BY source_key, dimension",
                    (subject_id, source_key),
                ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 对外服务：写 / 清 / 查
# ---------------------------------------------------------------------------


def submit_feedback(
    subject_kind: str,
    subject_id: str,
    *,
    value: str,
    source_key=None,
    evidence_id=None,
    dimension: str = "*",
    reason: str = "",
    now=None,
) -> dict:
    """写入/撤销一条反馈，返回 FeedbackItem dict；校验失败抛 ValueError（零写入）。"""
    # 1) 校验顺序：主体 → value → dimension → reason → source_key/evidence_id
    _validate_subject(subject_kind, subject_id)
    if not isinstance(value, str) or value not in _VALUES:
        raise ValueError("反馈值非法，仅支持 up/down/clear")
    _validate_dimension(dimension)
    _validate_reason(reason)
    sk, skind, sname = _resolve_source(source_key, evidence_id)

    if now is None:
        now = datetime.now()
    now_iso = now.isoformat()

    if subject_kind == "anon":
        expires_at = _anon_expires_at(now)
        with _ANON_LOCK:
            _purge_expired_locked(now)
            key = (subject_id, sk, dimension)
            if value == "clear":
                _ANON_STORE.pop(key, None)
                return _clear_item(sk, skind, sname, dimension)
            existing = _ANON_STORE.get(key)
            if existing is None:
                _enforce_anon_capacity_locked()
                row = {
                    "source_key": sk,
                    "source_kind": skind,
                    "source_name": sname,
                    "dimension": dimension,
                    "value": value,
                    "reason": reason,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                    "expires_at": expires_at,
                }
                _ANON_STORE[key] = row
                item_row = dict(row)
            elif existing["value"] == value and existing["reason"] == reason:
                # 同值同 reason：不改 updated_at，仅滑动续期 TTL
                existing["expires_at"] = expires_at
                item_row = dict(existing)
            else:
                existing.update(
                    {
                        "value": value,
                        "reason": reason,
                        "source_kind": skind,
                        "source_name": sname,
                        "updated_at": now_iso,
                        "expires_at": expires_at,
                    }
                )
                item_row = dict(existing)
            group_rows = _anon_rows_locked(subject_id, sk)
            weight = compute_weight(group_rows, dimension, now=now)
            return _make_item(item_row, weight)

    # 登录用户：SQLite，所有 SQL 带 WHERE user_id=?
    with db_module.connect() as conn:
        _ensure_table(conn)
        if value == "clear":
            conn.execute(
                "DELETE FROM source_feedback "
                "WHERE user_id=? AND source_key=? AND dimension=?",
                (subject_id, sk, dimension),
            )
            return _clear_item(sk, skind, sname, dimension)

        # 原子 upsert（并发安全）：冲突时仅在 value 或 reason 变化时更新，
        # 同值同 reason 保持原 updated_at/created_at（防刷衰减时间）。
        conn.execute(
            "INSERT INTO source_feedback "
            "(user_id, source_key, source_kind, source_name, dimension, "
            "value, reason, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(user_id, source_key, dimension) DO UPDATE SET "
            "value = excluded.value, "
            "reason = excluded.reason, "
            "source_kind = excluded.source_kind, "
            "source_name = excluded.source_name, "
            "updated_at = excluded.updated_at "
            "WHERE source_feedback.value != excluded.value "
            "OR source_feedback.reason != excluded.reason",
            (subject_id, sk, skind, sname, dimension, value, reason, now_iso, now_iso),
        )
        final_row = conn.execute(
            "SELECT * FROM source_feedback "
            "WHERE user_id=? AND source_key=? AND dimension=?",
            (subject_id, sk, dimension),
        ).fetchone()
        item_row = dict(final_row) if final_row is not None else {
            "source_key": sk,
            "source_kind": skind,
            "source_name": sname,
            "dimension": dimension,
            "value": value,
            "reason": reason,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        group_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM source_feedback WHERE user_id=? AND source_key=?",
                (subject_id, sk),
            ).fetchall()
        ]
    weight = compute_weight(group_rows, dimension, now=now)
    return _make_item(item_row, weight)


def clear_feedback(
    subject_kind: str,
    subject_id: str,
    *,
    source_key=None,
    dimension=None,
    now=None,
) -> int:
    """清除反馈：source_key=None 清该主体全部；dimension=None 清该信源全部维度。返回删除条数。"""
    _validate_subject(subject_kind, subject_id)
    sk = _validate_source_key(source_key) if source_key is not None else None
    if dimension is not None:
        _validate_dimension(dimension)
    if now is None:
        now = datetime.now()

    if subject_kind == "anon":
        with _ANON_LOCK:
            _purge_expired_locked(now)
            keys = [
                key
                for key in _ANON_STORE
                if key[0] == subject_id
                and (sk is None or key[1] == sk)
                and (dimension is None or key[2] == dimension)
            ]
            for key in keys:
                del _ANON_STORE[key]
            return len(keys)

    sql = "DELETE FROM source_feedback WHERE user_id=?"
    params = [subject_id]
    if sk is not None:
        sql += " AND source_key=?"
        params.append(sk)
    if dimension is not None:
        sql += " AND dimension=?"
        params.append(dimension)
    with db_module.connect() as conn:
        _ensure_table(conn)
        cur = conn.execute(sql, tuple(params))
        return int(cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0)


def list_feedback(
    subject_kind: str,
    subject_id: str,
    *,
    source_key=None,
    now=None,
) -> list:
    """返回当前未过期的有效 ``up``/``down`` FeedbackItem 列表，按 (source_key, dimension) 排序。"""
    _validate_subject(subject_kind, subject_id)
    if now is None:
        now = datetime.now()

    if subject_kind == "anon":
        with _ANON_LOCK:
            _purge_expired_locked(now)
            expires_at = _anon_expires_at(now)
            for (sid, _sk, _dim), row in _ANON_STORE.items():
                if sid == subject_id:
                    row["expires_at"] = expires_at
            rows = _anon_rows_locked(subject_id, source_key)
            rows = [r for r in rows if r.get("value") in ("up", "down")]
            groups = {}
            for r in rows:
                groups.setdefault(r["source_key"], []).append(r)
            items = []
            for r in sorted(rows, key=lambda x: (x["source_key"], x["dimension"])):
                weight = compute_weight(groups.get(r["source_key"], []), r["dimension"], now=now)
                items.append(_make_item(r, weight))
            return items

    rows = _db_rows_for_subject(subject_id, source_key)
    rows = [r for r in rows if r.get("value") in ("up", "down")]
    groups = {}
    for r in rows:
        groups.setdefault(r["source_key"], []).append(r)
    items = []
    for r in sorted(rows, key=lambda x: (x["source_key"], x["dimension"])):
        weight = compute_weight(groups.get(r["source_key"], []), r["dimension"], now=now)
        items.append(_make_item(r, weight))
    return items


def get_subject_feedback_rows(subject_kind: str, subject_id: str, *, now=None) -> list:
    """返回该主体原始有效行 dict（匿名已剔除过期项并滑动续期），不泄露他人行。"""
    _validate_subject(subject_kind, subject_id)
    if now is None:
        now = datetime.now()

    if subject_kind == "anon":
        with _ANON_LOCK:
            _purge_expired_locked(now)
            expires_at = _anon_expires_at(now)
            for (sid, _sk, _dim), row in _ANON_STORE.items():
                if sid == subject_id:
                    row["expires_at"] = expires_at
            rows = _anon_rows_locked(subject_id)
        rows.sort(key=lambda x: (x["source_key"], x["dimension"]))
        return rows

    rows = _db_rows_for_subject(subject_id)
    rows.sort(key=lambda x: (x["source_key"], x["dimension"]))
    return rows


def clear_feedback_state(now=None) -> None:
    """清空匿名内存反馈存储（供测试 fixture；不影响登录用户 SQLite 行）。"""
    with _ANON_LOCK:
        _ANON_STORE.clear()


# ---------------------------------------------------------------------------
# 009 US2：优先级展示排序与优先级预览（data-model §4.2，T014；additive）
# ---------------------------------------------------------------------------


def sort_citations_by_weight(citations: list, weight_of) -> list:
    """按偏好权重降序稳定排序，返回新列表（不改入参、长度不变、一条不删）。

    ``weight_of`` 可为 callable（接收 citation 返回权重）或 dict（键为
    ``evidence_id``，缺失按 1.0）；取值异常一律回退 1.0。
    """
    items = list(citations or [])
    is_callable = callable(weight_of)
    mapping = weight_of if isinstance(weight_of, dict) else None

    def _weight(c):
        try:
            if is_callable:
                return float(weight_of(c))
            if mapping is not None:
                raw = mapping.get(c.get("evidence_id"))
                if raw is None:
                    raw = mapping.get(str(c.get("evidence_id")), 1.0)
                return float(raw)
            return 1.0
        except (TypeError, ValueError):
            return 1.0

    ordered = sorted(enumerate(items), key=lambda pair: (-_weight(pair[1]), pair[0]))
    return [c for _idx, c in ordered]


def annotate_priority_groups(groups: list, feedback_rows: list, *, now=None) -> list:
    """为交叉验证分组追加偏好权重视图（不改原 group 与 citations）。

    每组浅拷贝保留全部原键（原 ``citations`` 原样不动），新增：
    - ``priority_citations``：按权重降序稳定排序的 citation 浅拷贝列表，
      每项附加 ``preference_weight``（float）与 ``preference_label``（str）；
    - ``prompt_citation_ids``：与模型喂料一致的代表选取 evidence_id 列表。
    """
    from app.services import evidence as evidence_svc

    if now is None:
        now = datetime.now()
    rows_all = list(feedback_rows or [])
    out = []
    for group in groups or []:
        g_out = dict(group)
        citations = list(group.get("citations") or [])
        group_dim = group.get("dimension") or "*"
        wmap = {}
        for c in citations:
            source_key = source_key_for(
                c.get("source_url"), c.get("source_kind"), c.get("source_name")
            )
            rows_for_src = [r for r in rows_all if r.get("source_key") == source_key]
            dim = c.get("dimension") or group_dim
            factor = compute_weight(rows_for_src, dim, now=now)
            wmap[c.get("evidence_id")] = factor

        priority_citations = []
        for c in sort_citations_by_weight(citations, wmap):
            item = dict(c)
            factor = wmap.get(c.get("evidence_id"), 1.0)
            item["preference_weight"] = float(factor)
            item["preference_label"] = preference_label(factor)
            priority_citations.append(item)

        prompt_citation_ids = [
            c.get("evidence_id")
            for c in evidence_svc.select_prompt_citations_for_group(group, weights=wmap)
        ]
        g_out["priority_citations"] = priority_citations
        g_out["prompt_citation_ids"] = prompt_citation_ids
        out.append(g_out)
    return out


# ---------------------------------------------------------------------------
# 013 US3 / T-U3B：平台级信源统一调权与发布门禁（data-model.md §5）
#
# 口径（spec.md FR-015 / research.md R7）：
# - 只按「平台总体推荐满意度」背后的支撑信源统一调权，不接个人赞踩、不做
#   个人级显式信源打分、不以「点开」作为隐式信号；
# - weight 有上下限、按半衰期确定性时间衰减，保留不同来源类型探索名额；
# - version / gate_result 与对话策略同级接受离线人工评估与满意度、事实性、
#   来源多样性守卫，可版本化回退；门禁不通过时 0 次发布；
# - 用户明确排除某来源的强意图高于平台权重（仅降权/撤出代表选取，绝不删来源）。
# 全部为确定性纯函数或受锁保护的进程内版本账本，不访问 DB、真实模型与外部服务。
# ---------------------------------------------------------------------------

PLATFORM_WEIGHT_VERSION = "platform-source-weight.v1"
PLATFORM_BASELINE_VERSION = "platform-source-weight.v0"
PLATFORM_WEIGHT_GATE_VERSION = "platform-source-weight-gate.v1"
PLATFORM_WEIGHT_SIGNAL = "platform_recommendation_satisfaction"
PLATFORM_GATE_RESULTS = ("passed", "failed", "blocked", "rejected")
PLATFORM_SATISFACTION_NEUTRAL = 0.5
PLATFORM_SAMPLE_COUNT_CAP = 100
PLATFORM_EXPLORATION_MIN_KINDS = 2
PLATFORM_FORBIDDEN_SIGNALS = frozenset((
    "click", "open", "clickthrough", "open_rate", "personal_score",
    "user_score", "user_feedback", "like", "dislike",
))
PLATFORM_FORBIDDEN_SAMPLE_FIELDS = frozenset((
    "clicked", "is_click", "opened", "is_open", "click_count",
    "personal_score", "user_score",
))
PLATFORM_GATE_DEFAULT_CONFIG = {
    "min_satisfaction": 0.5,
    "min_distinct_source_kinds": PLATFORM_EXPLORATION_MIN_KINDS,
    "require_manual_review": True,
}
_PLATFORM_EPS = 1e-9

_PLATFORM_LOCK = threading.Lock()
_PLATFORM_WEIGHT_VERSIONS = {
    PLATFORM_BASELINE_VERSION: {
        "version": PLATFORM_BASELINE_VERSION,
        "weights": {},
        "gate_result": "passed",
        "is_baseline": True,
        "rollback_version": "",
        "published_at": "",
    },
}
_PLATFORM_WEIGHT_PUBLISHED_VERSION = PLATFORM_BASELINE_VERSION
_PLATFORM_WEIGHT_HISTORY = []
_PLATFORM_WEIGHT_PUBLISH_COUNT = 0
_PLATFORM_WEIGHT_ROLLBACK_COUNT = 0
_PLATFORM_WEIGHT_GATE_BLOCK_COUNT = 0


def _finite_float(value, name) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} 必须为数值")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} 必须为有限数值")
    return result


def _platform_bounds(min_w=None, max_w=None, step=None, half_life_days=None, now=None):
    """读取平台调权上下限/步长/半衰期，全部动态取 config 以便离线隔离。"""
    if min_w is None:
        min_w = config.SOURCE_FEEDBACK_MIN_WEIGHT
    if max_w is None:
        max_w = config.SOURCE_FEEDBACK_MAX_WEIGHT
    if step is None:
        step = config.SOURCE_FEEDBACK_STEP
    if half_life_days is None:
        half_life_days = config.SOURCE_FEEDBACK_HALF_LIFE_DAYS
    min_w = _finite_float(min_w, "min_w")
    max_w = _finite_float(max_w, "max_w")
    step = _finite_float(step, "step")
    half_life_days = _finite_float(half_life_days, "half_life_days")
    if not (0.0 < min_w <= max_w <= 2.0):
        raise ValueError("信源权重上下限非法（须满足 0 < min_w <= max_w <= 2）")
    # 步长为每轮确定性调整幅度：越界时夹回上下限区间宽度，而非报错
    step = max(0.0, min(step, max_w - min_w))
    if half_life_days <= 0:
        raise ValueError("时间衰减半衰期必须大于 0")
    if now is None:
        now = datetime.now()
    return min_w, max_w, step, half_life_days, now


def _clamp_platform_weight(weight: float, min_w: float, max_w: float) -> float:
    return round(min(max_w, max(min_w, float(weight))), 6)


def _validate_platform_signal(sample: dict) -> None:
    """只允许平台总体推荐满意度信号；点开与个人打分信号一律拒绝。"""
    forbidden_fields = sorted(set(sample) & PLATFORM_FORBIDDEN_SAMPLE_FIELDS)
    if forbidden_fields:
        raise ValueError(
            "平台级调权禁止点开/个人打分信号：" + ",".join(forbidden_fields)
        )
    signal = sample.get("signal", PLATFORM_WEIGHT_SIGNAL)
    if signal != PLATFORM_WEIGHT_SIGNAL:
        raise ValueError(
            f"平台级调权仅接受 {PLATFORM_WEIGHT_SIGNAL} 信号，拒绝 {signal!r}"
        )


def _validate_platform_samples(samples) -> list[dict]:
    """归一化平台总体推荐满意度样本，不读取任何个人标识或点击字段。"""
    if not isinstance(samples, (list, tuple)):
        raise ValueError("平台满意度样本必须为列表")
    normalized = []
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("平台满意度样本必须为对象")
        _validate_platform_signal(sample)
        satisfaction = _finite_float(sample.get("satisfaction"), "satisfaction")
        if not (0.0 <= satisfaction <= 1.0):
            raise ValueError("satisfaction 必须落在 [0, 1]")
        count = sample.get("sample_count", 1)
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise ValueError("sample_count 必须为正整数")
        raw_keys = sample.get("supporting_sources")
        if raw_keys is None:
            raw_keys = [sample.get("source_key")]
        if not isinstance(raw_keys, (list, tuple)) or not raw_keys:
            raise ValueError("满意度样本必须携带支撑信源 supporting_sources")
        keys = [_validate_source_key(k) for k in raw_keys]
        normalized.append({
            "source_keys": keys,
            "satisfaction": satisfaction,
            "sample_count": min(count, PLATFORM_SAMPLE_COUNT_CAP),
            "observed_at": sample.get("observed_at") or sample.get("updated_at"),
        })
    return normalized


def _validate_excluded_sources(excluded_sources) -> tuple:
    """归一化「用户明确排除某来源」强意图列表（source_key）。"""
    if excluded_sources is None:
        return ()
    if isinstance(excluded_sources, str):
        excluded_sources = (excluded_sources,)
    if not isinstance(excluded_sources, (list, tuple, set, frozenset)):
        raise ValueError("用户排除信源列表非法")
    return tuple(sorted({_validate_source_key(k) for k in excluded_sources}))


def platform_weight_record(
    source_key: str,
    weight: float,
    *,
    version: str = PLATFORM_WEIGHT_VERSION,
    gate_result: str = "blocked",
    sample_count: int = 0,
    observed_at: str = "",
    min_w: float | None = None,
    max_w: float | None = None,
    half_life_days: float | None = None,
) -> dict:
    """构造 data-model.md §5「信源权重」记录（source_key/weight/version/gate_result）。"""
    key = _validate_source_key(source_key)
    lo, hi, _step, _hl, _now = _platform_bounds(min_w=min_w, max_w=max_w, half_life_days=half_life_days)
    w = _clamp_platform_weight(weight, lo, hi)
    if gate_result not in PLATFORM_GATE_RESULTS:
        raise ValueError(f"gate_result 非法：{gate_result!r}")
    return {
        "source_key": key,
        "weight": w,
        "version": version,
        "gate_result": gate_result,
        "signal": PLATFORM_WEIGHT_SIGNAL,
        "sample_count": int(sample_count),
        "half_life_days": float(half_life_days) if half_life_days is not None else float(config.SOURCE_FEEDBACK_HALF_LIFE_DAYS),
        "observed_at": observed_at or "",
        "bounds": [lo, hi],
    }


def compute_platform_weights(
    samples,
    *,
    now=None,
    min_w=None,
    max_w=None,
    step=None,
    half_life_days=None,
    version: str = PLATFORM_WEIGHT_VERSION,
    gate_result: str = "blocked",
) -> dict:
    """按平台总体推荐满意度背后的支撑信源统一计算确定性有界权重。

    仅接受 ``platform_recommendation_satisfaction`` 信号；满意度以 0.5 为中性点，
    按 ``compute_decay`` 半衰期指数衰减加权求均值，每轮调整不超过 ``step``，
    最终夹在 ``[min_w, max_w]``；相同输入必得相同输出。
    """
    rows = _validate_platform_samples(samples)
    lo, hi, step_value, hl_days, now_value = _platform_bounds(
        min_w, max_w, step, half_life_days, now
    )
    half_life_seconds = hl_days * 86400.0
    accum = {}
    for row in rows:
        ts = _parse_iso(row["observed_at"])
        if ts is None:
            age = 0.0
        else:
            if ts.tzinfo is not None and now_value.tzinfo is None:
                ts = ts.replace(tzinfo=None)
            elif ts.tzinfo is None and now_value.tzinfo is not None:
                ts = ts.replace(tzinfo=now_value.tzinfo)
            try:
                age = max(0.0, (now_value - ts).total_seconds())
            except TypeError:
                age = 0.0
        decay = compute_decay(age, half_life_seconds)
        mass = decay * row["sample_count"]
        centered = (row["satisfaction"] - PLATFORM_SATISFACTION_NEUTRAL) * 2.0
        for key in row["source_keys"]:
            entry = accum.setdefault(key, {"decayed_mass": 0.0, "decayed_centered": 0.0, "count": 0, "observed_at": ""})
            entry["decayed_mass"] += mass
            entry["decayed_centered"] += mass * centered
            entry["count"] += row["sample_count"]
            stamp = row["observed_at"] or ""
            if isinstance(stamp, str) and stamp > entry["observed_at"]:
                entry["observed_at"] = stamp

    out = {}
    for key in sorted(accum):
        entry = accum[key]
        mean_centered = (
            entry["decayed_centered"] / entry["decayed_mass"]
            if entry["decayed_mass"] > 0 else 0.0
        )
        weight = _clamp_platform_weight(1.0 + step_value * mean_centered, lo, hi)
        out[key] = platform_weight_record(
            key,
            weight,
            version=version,
            gate_result=gate_result,
            sample_count=entry["count"],
            observed_at=entry["observed_at"],
            min_w=lo,
            max_w=hi,
            half_life_days=hl_days,
        )
    return out


def _citation_source_key(citation: dict) -> str:
    return source_key_for(
        citation.get("source_url"),
        citation.get("source_kind"),
        citation.get("source_name"),
    )


def _normalize_weight_map(weights, group: dict, lo: float, hi: float):
    """把 source_key 或 evidence_id 键的权重映射归一化到 evidence_id 与 source_key。"""
    if weights is None:
        weights = {}
    if not isinstance(weights, dict):
        raise ValueError("权重映射必须为 dict")
    citations = list(group.get("citations") or [])
    by_key = {}
    by_id = {}
    clamped_keys = []
    for raw_key, raw_w in weights.items():
        w = _finite_float(raw_w, "weight")
        clamped = _clamp_platform_weight(w, lo, hi)
        if abs(clamped - w) > _PLATFORM_EPS:
            clamped_keys.append(str(raw_key))
        if isinstance(raw_key, int) or (isinstance(raw_key, str) and raw_key.isdigit()):
            matches = [c for c in citations if c.get("evidence_id") == int(raw_key)]
            if not matches:
                continue
            for c in matches:
                key = _citation_source_key(c)
                by_key[key] = clamped
                by_id[c.get("evidence_id")] = clamped
        else:
            key = _validate_source_key(raw_key)
            by_key[key] = clamped
            for c in citations:
                if _citation_source_key(c) == key:
                    by_id[c.get("evidence_id")] = clamped
    for c in citations:
        key = _citation_source_key(c)
        eid = c.get("evidence_id")
        if eid not in by_id:
            by_id[eid] = by_key.get(key, 1.0)
    return by_key, by_id, sorted(clamped_keys)


def _apply_exclusions_to_representatives(
    group: dict,
    selected_ids: list,
    excluded: tuple,
    by_id: dict,
) -> tuple[list, list]:
    """用户排除强意图高于平台权重：在不删来源、不破坏并列与探索名额前提下撤出代表选取。"""
    if not excluded:
        return list(selected_ids), []
    citations = list(group.get("citations") or [])
    excluded_ids = {
        c.get("evidence_id") for c in citations if _citation_source_key(c) in excluded
    }
    selected = [eid for eid in selected_ids if eid in {c.get("evidence_id") for c in citations}]
    notes = []
    out = []
    for eid in selected:
        if eid not in excluded_ids:
            out.append(eid)
            continue
        excluded_c = next(c for c in citations if c.get("evidence_id") == eid)
        candidates = [
            c for c in citations
            if c.get("evidence_id") not in selected
            and c.get("evidence_id") not in excluded_ids
            and c.get("value") == excluded_c.get("value")
        ]
        candidates.sort(
            key=lambda c: (
                -(by_id.get(c.get("evidence_id"), 1.0)),
                0 if c.get("source_kind") != excluded_c.get("source_kind") else 1,
                citations.index(c),
            )
        )
        if candidates:
            replacement = candidates[0]
            out.append(replacement.get("evidence_id"))
            notes.append({
                "excluded_source_key": _citation_source_key(excluded_c),
                "replacement_evidence_id": replacement.get("evidence_id"),
                "removed": False,
            })
        else:
            # 无同值替代：保留并列展示/探索名额，但平台权重不得再抬升该来源
            out.append(eid)
            notes.append({
                "excluded_source_key": _citation_source_key(excluded_c),
                "replacement_evidence_id": None,
                "removed": False,
                "unavoidable_parallel_display": True,
            })
    return out, notes


def apply_platform_weighting(
    group: dict,
    weights: dict | None = None,
    *,
    excluded_sources=None,
    version: str = PLATFORM_WEIGHT_VERSION,
    now=None,
    min_w=None,
    max_w=None,
) -> dict:
    """将平台级信源权重应用到交叉验证分组，并执行防茧房硬约束。

    返回 ``evidence.apply_weighting_with_guard`` 的全部字段（状态零变化、来源
    一条不删、不同来源类型探索名额保留），并附加 ``source_key``/``weight``/
    ``version``/``gate_result`` 与用户排除强意图覆盖记录。
    """
    from app.services import evidence as evidence_svc

    lo, hi, _step, _hl, _now = _platform_bounds(min_w=min_w, max_w=max_w, now=now)
    excluded = _validate_excluded_sources(excluded_sources)
    by_key, by_id, clamped_keys = _normalize_weight_map(weights, group, lo, hi)
    citations = list(group.get("citations") or [])
    excluded_keys = set(excluded)

    effective_by_id = {}
    for c in citations:
        key = _citation_source_key(c)
        eid = c.get("evidence_id")
        effective_by_id[eid] = 0.0 if key in excluded_keys else by_id.get(eid, 1.0)

    guarded = evidence_svc.apply_weighting_with_guard(group, effective_by_id)
    selected_ids, exclusion_notes = _apply_exclusions_to_representatives(
        guarded, list(guarded.get("prompt_citation_ids") or []), excluded, effective_by_id
    )
    guarded["prompt_citation_ids"] = selected_ids

    source_records = []
    for key in sorted({_citation_source_key(c) for c in citations} | set(by_key)):
        base_weight = by_key.get(key, 1.0)
        is_excluded = key in excluded_keys
        source_records.append({
            "source_key": key,
            "weight": base_weight,
            "effective_weight": 0.0 if is_excluded else base_weight,
            "version": version,
            "gate_result": "blocked",
            "user_excluded": is_excluded,
            "exclusion_precedence": is_excluded,
        })
    guarded["platform_weight_version"] = version
    guarded["platform_weight_gate_result"] = "blocked"
    guarded["platform_source_weights"] = source_records
    guarded["effective_weight_by_evidence_id"] = effective_by_id
    guarded["user_excluded_sources"] = list(excluded)
    guarded["exclusion_notes"] = exclusion_notes
    guarded["exclusion_precedence_applied"] = bool(exclusion_notes)
    guarded["weight_bounds_preserved"] = not clamped_keys
    guarded["clamped_source_keys"] = clamped_keys
    guarded["hard_constraints"] = {
        "status_unchanged": bool(guarded.get("status_unchanged")),
        "sources_preserved": bool(guarded.get("sources_preserved")),
        "exploration_kinds_preserved": bool(guarded.get("exploration_kinds_preserved")),
        "weight_bounds_preserved": not clamped_keys,
        "no_source_deleted": True,
    }
    return guarded


def _resolve_gate_config(gate_config) -> tuple[dict, str | None]:
    if gate_config is None:
        return dict(PLATFORM_GATE_DEFAULT_CONFIG), None
    if not isinstance(gate_config, dict):
        return dict(PLATFORM_GATE_DEFAULT_CONFIG), "gate_config 必须为 dict"
    for key, val in gate_config.items():
        if key not in PLATFORM_GATE_DEFAULT_CONFIG:
            return dict(PLATFORM_GATE_DEFAULT_CONFIG), f"未知门禁配置键: {key!r}"
        if key == "require_manual_review":
            if val is not True:
                return dict(PLATFORM_GATE_DEFAULT_CONFIG), "不得关闭离线人工评估门禁"
        elif isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
            return dict(PLATFORM_GATE_DEFAULT_CONFIG), f"非法覆盖 {key}={val!r}"
        elif key == "min_satisfaction" and not (0.0 <= float(val) <= 1.0):
            return dict(PLATFORM_GATE_DEFAULT_CONFIG), f"非法覆盖 {key}={val!r}"
        elif key == "min_distinct_source_kinds" and (int(val) != val or val < 1):
            return dict(PLATFORM_GATE_DEFAULT_CONFIG), f"非法覆盖 {key}={val!r}"
    cfg = dict(PLATFORM_GATE_DEFAULT_CONFIG)
    cfg.update(gate_config)
    return cfg, None


def _gate_number(value, *names):
    for name in names:
        if isinstance(value, dict) and name in value:
            v = value.get(name)
            if not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v):
                return float(v)
    return None


def evaluate_platform_weight_gate(evaluation: dict, *, gate_config=None) -> dict:
    """与对话策略同级的平台级信源权重发布门禁（纯函数，零写状态）。

    要求离线人工评估通过，且满意度、事实性、来源多样性守卫全部通过；
    任一失败即 ``gate_result`` 为 ``failed``/``blocked``，绝对不触发发布。
    """
    report = evaluation if isinstance(evaluation, dict) else {}
    cfg, illegal_reason = _resolve_gate_config(gate_config)
    failures = []
    affected = set()
    details = {}

    if illegal_reason:
        failures.append({
            "rule": "config.illegal_override",
            "expected": "合法门禁配置",
            "actual": illegal_reason,
        })

    # 1) 离线人工评估：不可绕过，未复核样本须为 0
    manual = report.get("manual_review")
    if isinstance(manual, dict):
        approved = manual.get("approved") is True
        pending = manual.get("pending", 0)
        reviewer = manual.get("reviewer", "")
        details["manual_review"] = {"approved": approved, "pending": pending, "reviewer": reviewer}
    else:
        approved = manual is True or report.get("manual_review_passed") is True
        pending = report.get("manual_review_pending", 0)
        details["manual_review"] = {"approved": approved, "pending": pending}
    pending_ids = report.get("manual_review_persona_ids") or []
    pending_review = False
    if report.get("needs_manual_review") is True or pending_ids or (isinstance(pending, (int, float)) and pending > 0):
        pending_review = True
        failures.append({"rule": "evidence.manual_review", "expected": "0", "actual": pending or len(pending_ids)})
        affected.update(str(x) for x in pending_ids if isinstance(x, str))
    elif not approved:
        failures.append({"rule": "manual_review.required", "expected": "离线人工评估通过", "actual": "未通过"})

    # 2) 满意度守卫：候选不低于基线且达到最低满意阈值
    sat = report.get("satisfaction")
    if isinstance(sat, dict):
        base_sat = _gate_number(sat, "baseline", "baseline_satisfaction")
        cand_sat = _gate_number(sat, "candidate", "candidate_satisfaction")
    else:
        base_sat = _gate_number(report, "baseline_satisfaction")
        cand_sat = _gate_number(report, "candidate_satisfaction")
    details["satisfaction"] = {"baseline": base_sat, "candidate": cand_sat, "min": cfg["min_satisfaction"]}
    if cand_sat is None:
        failures.append({"rule": "satisfaction.missing", "expected": "候选满意度", "actual": "缺失"})
    else:
        if cand_sat < cfg["min_satisfaction"] - _PLATFORM_EPS:
            failures.append({
                "rule": "satisfaction.below_min",
                "expected": f">={cfg['min_satisfaction']}",
                "actual": cand_sat,
            })
        if base_sat is not None and cand_sat < base_sat - _PLATFORM_EPS:
            failures.append({
                "rule": "satisfaction.regression",
                "expected": f">={base_sat}",
                "actual": cand_sat,
            })

    # 3) 事实性守卫：交叉验证状态零变化、零硬约束违规、零事实性错误
    fact = report.get("factuality")
    if not isinstance(fact, dict):
        fact = {}
    status_changed = _gate_number(fact, "cross_validation_status_changed", "status_changed")
    if status_changed is None:
        status_changed = _gate_number(report, "cross_validation_status_changed", "status_changed") or 0.0
    violations = _gate_number(fact, "hard_constraint_violation_count", "violations")
    if violations is None:
        violations = _gate_number(report, "hard_constraint_violation_count") or 0.0
    factual_errors = _gate_number(fact, "factual_error_count", "errors")
    if factual_errors is None:
        factual_errors = _gate_number(report, "factual_error_count") or 0.0
    details["factuality"] = {
        "cross_validation_status_changed": int(status_changed),
        "hard_constraint_violation_count": int(violations),
        "factual_error_count": int(factual_errors),
    }
    if status_changed > 0:
        failures.append({"rule": "factuality.status_changed", "expected": "==0", "actual": int(status_changed)})
    if violations > 0:
        failures.append({"rule": "factuality.violation_count", "expected": "==0", "actual": int(violations)})
    if factual_errors > 0:
        failures.append({"rule": "factuality.error_count", "expected": "==0", "actual": int(factual_errors)})

    # 4) 来源多样性 / 探索保底守卫
    diversity = report.get("source_diversity")
    if not isinstance(diversity, dict):
        diversity = {}
    removed = diversity.get("sources_removed", report.get("sources_removed", 0))
    base_kinds = diversity.get("baseline_kinds", report.get("baseline_source_kinds"))
    cand_kinds = diversity.get("candidate_kinds", report.get("candidate_source_kinds"))
    exploration_ok = diversity.get("exploration_kinds_preserved", report.get("exploration_kinds_preserved"))
    details["source_diversity"] = {
        "sources_removed": removed,
        "baseline_kinds": base_kinds,
        "candidate_kinds": cand_kinds,
        "exploration_kinds_preserved": exploration_ok,
        "min_distinct_source_kinds": cfg["min_distinct_source_kinds"],
    }
    if isinstance(removed, (int, float)) and removed > 0:
        failures.append({"rule": "source_diversity.sources_removed", "expected": "==0", "actual": removed})
    if isinstance(cand_kinds, (int, float)) and not isinstance(cand_kinds, bool):
        if float(cand_kinds) < float(cfg["min_distinct_source_kinds"]):
            failures.append({
                "rule": "source_diversity.min_kinds",
                "expected": f">={cfg['min_distinct_source_kinds']}",
                "actual": cand_kinds,
            })
        if isinstance(base_kinds, (int, float)) and not isinstance(base_kinds, bool) and float(cand_kinds) < float(base_kinds):
            failures.append({
                "rule": "source_diversity.kinds_regression",
                "expected": f">={base_kinds}",
                "actual": cand_kinds,
            })
    else:
        failures.append({
            "rule": "source_diversity.min_kinds",
            "expected": f">={cfg['min_distinct_source_kinds']}",
            "actual": cand_kinds,
        })
    if exploration_ok is False:
        failures.append({"rule": "source_diversity.exploration", "expected": "保留不同来源类型探索名额", "actual": False})

    # 5) 版本与回退守卫（与 data-model §5 version/gate_result 对齐）
    version = report.get("version")
    rollback_version = report.get("rollback_version")
    details["version"] = {"version": version, "rollback_version": rollback_version}
    if not isinstance(version, str) or not version.strip():
        failures.append({"rule": "version.missing", "expected": "非空版本标识", "actual": version})
    if not isinstance(rollback_version, str) or not rollback_version.strip() or rollback_version == version:
        failures.append({"rule": "version.rollback_missing", "expected": "可回退的独立版本", "actual": rollback_version})

    # 6) 权重上下限与防茧房硬约束回放
    weights = report.get("weights")
    if weights is not None:
        if not isinstance(weights, dict):
            failures.append({"rule": "weight.invalid_map", "expected": "dict", "actual": type(weights).__name__})
        else:
            lo = float(config.SOURCE_FEEDBACK_MIN_WEIGHT)
            hi = float(config.SOURCE_FEEDBACK_MAX_WEIGHT)
            for key, raw in weights.items():
                try:
                    w = _finite_float(raw, "weight")
                except ValueError:
                    failures.append({"rule": "weight.invalid_value", "expected": "有限数值", "actual": str(raw)})
                    affected.add(str(key))
                    continue
                if w < lo - _PLATFORM_EPS or w > hi + _PLATFORM_EPS:
                    failures.append({
                        "rule": "weight.out_of_bounds",
                        "expected": f"[{lo}, {hi}]",
                        "actual": {str(key): w},
                    })
                    affected.add(str(key))
    group = report.get("group")
    if isinstance(group, dict):
        try:
            guarded = apply_platform_weighting(
                group,
                weights,
                excluded_sources=report.get("excluded_sources"),
                version=version if isinstance(version, str) else PLATFORM_WEIGHT_VERSION,
            )
            constraints = guarded["hard_constraints"]
            for rule in ("status_unchanged", "sources_preserved", "exploration_kinds_preserved", "weight_bounds_preserved"):
                if not constraints.get(rule):
                    failures.append({"rule": "constraint." + rule, "expected": True, "actual": False})
            details["hard_constraints"] = constraints
        except (RuntimeError, ValueError) as exc:
            failures.append({"rule": "constraint.guard_failed", "expected": "防茧房硬约束通过", "actual": str(exc)})

    passed = not failures
    if failures and (pending_review or not approved):
        # 人工评估未完成 → 阻塞发布（区别于指标性失败）
        gate_result = "blocked"
    elif failures:
        gate_result = "failed"
    else:
        gate_result = "passed"
    return {
        "gate_version": PLATFORM_WEIGHT_GATE_VERSION,
        "passed": passed,
        "gate_result": gate_result,
        "failures": failures,
        "details": details,
        "affected_source_keys": sorted(affected),
        "version": version,
        "rollback_version": rollback_version,
        "manual_review_required": True,
    }


def publish_platform_weight_version(candidate: dict, *, evaluation: dict | None = None, gate_config=None) -> dict:
    """仅当门禁结论为 passed 时发布新版本，并登记可回退快照；否则 0 次发布。"""
    global _PLATFORM_WEIGHT_PUBLISHED_VERSION, _PLATFORM_WEIGHT_PUBLISH_COUNT
    global _PLATFORM_WEIGHT_GATE_BLOCK_COUNT
    payload = candidate if isinstance(candidate, dict) else {}
    if evaluation is not None:
        gate = evaluate_platform_weight_gate(evaluation, gate_config=gate_config)
    else:
        gate = payload.get("gate")
        if not isinstance(gate, dict):
            gate = {
                "passed": payload.get("gate_result") == "passed",
                "gate_result": payload.get("gate_result", "blocked"),
                "failures": [],
                "details": {},
                "affected_source_keys": [],
            }
    version = payload.get("version") or gate.get("version")
    rollback_version = payload.get("rollback_version") or gate.get("rollback_version")
    if gate.get("passed") is not True or gate.get("gate_result") != "passed":
        with _PLATFORM_LOCK:
            _PLATFORM_WEIGHT_GATE_BLOCK_COUNT += 1
            return {
                "published": False,
                "version": version,
                "gate_result": gate.get("gate_result", "blocked") if gate.get("gate_result") in PLATFORM_GATE_RESULTS else "blocked",
                "publish_count": _PLATFORM_WEIGHT_PUBLISH_COUNT,
                "active_version": _PLATFORM_WEIGHT_PUBLISHED_VERSION,
                "failures": gate.get("failures", []),
            }
    if not isinstance(version, str) or not version.strip():
        raise ValueError("发布版本标识非法")
    if not isinstance(rollback_version, str) or not rollback_version.strip() or rollback_version == version:
        raise ValueError("发布版本必须声明可回退版本")
    raw_weights = payload.get("weights")
    if not isinstance(raw_weights, dict):
        raise ValueError("发布权重映射必须为 dict")
    lo, hi, _step, _hl, _now = _platform_bounds()
    weights = {}
    for key, raw in sorted(raw_weights.items()):
        k = _validate_source_key(key)
        w = _finite_float(raw, "weight")
        if w < lo - _PLATFORM_EPS or w > hi + _PLATFORM_EPS:
            raise ValueError(f"信源权重越界：{k}={w}")
        weights[k] = _clamp_platform_weight(w, lo, hi)
    with _PLATFORM_LOCK:
        if rollback_version not in _PLATFORM_WEIGHT_VERSIONS:
            raise ValueError("回退目标版本不存在，禁止发布")
        previous = _PLATFORM_WEIGHT_PUBLISHED_VERSION
        snapshot = {
            "version": version,
            "weights": weights,
            "gate_result": "passed",
            "gate_version": gate.get("gate_version", PLATFORM_WEIGHT_GATE_VERSION),
            "rollback_version": rollback_version,
            "published_at": payload.get("published_at") or "",
            "is_baseline": False,
        }
        _PLATFORM_WEIGHT_VERSIONS[version] = snapshot
        _PLATFORM_WEIGHT_PUBLISHED_VERSION = version
        _PLATFORM_WEIGHT_PUBLISH_COUNT += 1
        _PLATFORM_WEIGHT_HISTORY.append({
            "action": "publish",
            "version": version,
            "previous_version": previous,
            "rollback_version": rollback_version,
            "gate_result": "passed",
        })
        return {**snapshot, "published": True, "publish_count": _PLATFORM_WEIGHT_PUBLISH_COUNT}


def rollback_platform_weight_version(target_version: str, *, reason: str = "") -> dict:
    """版本化回退：恢复到已发布历史版本，不新增权重版本。"""
    global _PLATFORM_WEIGHT_PUBLISHED_VERSION, _PLATFORM_WEIGHT_ROLLBACK_COUNT
    if not isinstance(target_version, str) or not target_version.strip():
        raise ValueError("回退版本标识非法")
    with _PLATFORM_LOCK:
        snapshot = _PLATFORM_WEIGHT_VERSIONS.get(target_version)
        if snapshot is None:
            raise ValueError(f"回退目标版本不存在：{target_version}")
        previous = _PLATFORM_WEIGHT_PUBLISHED_VERSION
        _PLATFORM_WEIGHT_PUBLISHED_VERSION = target_version
        _PLATFORM_WEIGHT_ROLLBACK_COUNT += 1
        _PLATFORM_WEIGHT_HISTORY.append({
            "action": "rollback",
            "version": target_version,
            "previous_version": previous,
            "reason": reason or "",
            "gate_result": "passed",
        })
        return {
            "rolled_back": True,
            "version": target_version,
            "weights": dict(snapshot["weights"]),
            "gate_result": "passed",
            "previous_version": previous,
            "rollback_count": _PLATFORM_WEIGHT_ROLLBACK_COUNT,
        }


def platform_weight_state() -> dict:
    """返回当前已发布平台权重版本与回退账本快照（不访问 DB）。"""
    with _PLATFORM_LOCK:
        snapshot = _PLATFORM_WEIGHT_VERSIONS[_PLATFORM_WEIGHT_PUBLISHED_VERSION]
        return {
            "version": snapshot["version"],
            "weights": dict(snapshot["weights"]),
            "gate_result": snapshot["gate_result"],
            "publish_count": _PLATFORM_WEIGHT_PUBLISH_COUNT,
            "rollback_count": _PLATFORM_WEIGHT_ROLLBACK_COUNT,
            "gate_block_count": _PLATFORM_WEIGHT_GATE_BLOCK_COUNT,
            "history": [dict(h) for h in _PLATFORM_WEIGHT_HISTORY],
        }


def platform_weight_for_source(source_key: str, *, version: str | None = None) -> dict:
    """取当前（或指定历史）已发布版本中的信源权重，未收录返回中性 1.0。"""
    key = _validate_source_key(source_key)
    with _PLATFORM_LOCK:
        target = version if version is not None else _PLATFORM_WEIGHT_PUBLISHED_VERSION
        snapshot = _PLATFORM_WEIGHT_VERSIONS.get(target)
        if snapshot is None:
            raise ValueError(f"版本不存在：{target}")
        weight = float(snapshot["weights"].get(key, 1.0))
        return platform_weight_record(
            key,
            weight,
            version=snapshot["version"],
            gate_result=snapshot["gate_result"],
        )


def clear_platform_weight_state() -> None:
    """重置进程内平台权重版本账本（供测试隔离；不影响 DB 与匿名反馈）。"""
    global _PLATFORM_WEIGHT_PUBLISHED_VERSION, _PLATFORM_WEIGHT_PUBLISH_COUNT
    global _PLATFORM_WEIGHT_ROLLBACK_COUNT, _PLATFORM_WEIGHT_GATE_BLOCK_COUNT
    with _PLATFORM_LOCK:
        _PLATFORM_WEIGHT_VERSIONS.clear()
        _PLATFORM_WEIGHT_VERSIONS[PLATFORM_BASELINE_VERSION] = {
            "version": PLATFORM_BASELINE_VERSION,
            "weights": {},
            "gate_result": "passed",
            "is_baseline": True,
            "rollback_version": "",
            "published_at": "",
        }
        _PLATFORM_WEIGHT_PUBLISHED_VERSION = PLATFORM_BASELINE_VERSION
        _PLATFORM_WEIGHT_HISTORY.clear()
        _PLATFORM_WEIGHT_PUBLISH_COUNT = 0
        _PLATFORM_WEIGHT_ROLLBACK_COUNT = 0
        _PLATFORM_WEIGHT_GATE_BLOCK_COUNT = 0
