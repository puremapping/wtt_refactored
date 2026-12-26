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
