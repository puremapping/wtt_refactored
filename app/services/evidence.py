#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多源证据服务（US1）：批次校验、幂等导入（SAVEPOINT 事务）与底层查询。

依据 specs/007-source-evidence/data-model.md §1–§5 与 §6.1 实现。
本模块不在导入期触发任何数据库连接；DB 连接统一经 ``db_module.connect()`` 动态获取，
以便测试通过 monkeypatch ``app.core.db.connect`` 拦截。
"""
import re
import sqlite3
from datetime import date, datetime

import app.core.db as db_module

# ---------------------------------------------------------------------------
# 常量与值域（data-model §1.1 / §1.2）
# ---------------------------------------------------------------------------

DIMENSIONS = {
    "ticket_free": {
        "label": "是否免费",
        "values": {"free": "免费", "paid": "收费"},
    },
    "level": {
        "label": "景区等级",
        "values": {"1A": "1A", "2A": "2A", "3A": "3A", "4A": "4A", "5A": "5A"},
    },
    "crowd": {
        "label": "人流拥挤程度",
        "values": {"low": "宽松", "medium": "适中", "high": "拥挤"},
    },
    "transport": {
        "label": "交通便利度",
        "values": {"convenient": "便利", "moderate": "一般", "inconvenient": "不便"},
    },
    "experience": {
        "label": "主观体验评价",
        "values": {
            "positive": "好评",
            "neutral": "中性",
            "mixed": "褒贬不一",
            "negative": "差评",
        },
    },
}

EVIDENCE_TYPES = {"objective": "客观事实", "subjective": "主观观点"}
SOURCE_KINDS = {"official": "官方来源", "manual": "人工整理", "demo": "演示样本"}
SOURCE_KINDS["web"] = "在线检索"
TIME_BASES = {"published": "发布时间", "collected": "采集整理时间", "effective": "生效时间"}
CREDIBILITIES = {"high": "高", "medium": "中", "low": "低"}

# 长度与批次上限（data-model §2.1 / §4.1）
MAX_CITY_LEN = 30
MAX_NAME_LEN = 100
MAX_SUMMARY_LEN = 200
MAX_SOURCE_NAME_LEN = 100
MAX_SOURCE_URL_LEN = 500
MAX_SOURCE_REF_LEN = 200
MAX_BATCH_SIZE = 500

ERROR_CODES = (
    "invalid_payload",
    "missing_field",
    "invalid_version",
    "empty_batch",
    "batch_too_large",
    "invalid_type",
    "invalid_enum",
    "out_of_range",
    "invalid_time",
    "invalid_url",
    "inconsistent_demo_flag",
    "duplicate_in_batch",
    "db_error",
)

BUSINESS_COLUMNS = (
    "city", "name", "dimension", "evidence_type", "value", "summary",
    "source_kind", "source_name", "source_url", "source_ref", "evidence_time",
    "time_basis", "credibility", "is_demo",
)
# 唯一键之外的、参与幂等比较与 UPDATE 的业务列
_UPDATABLE_COLUMNS = (
    "evidence_type", "value", "summary", "source_kind",
    "evidence_time", "time_basis", "credibility", "is_demo",
)
_SELECT_EXISTING_SQL = (
    "SELECT id, evidence_type, value, summary, source_kind, evidence_time, "
    "time_basis, credibility, is_demo, created_at FROM evidence_records "
    "WHERE city=? AND name=? AND dimension=? AND source_name=? AND source_url=? AND source_ref=?"
)
_INSERT_SQL = (
    "INSERT INTO evidence_records ("
    + ", ".join(BUSINESS_COLUMNS)
    + ", created_at, updated_at) VALUES ("
    + ", ".join(["?"] * (len(BUSINESS_COLUMNS) + 2))
    + ")"
)
_UPDATE_SQL = (
    "UPDATE evidence_records SET "
    + ", ".join(f"{col}=?" for col in _UPDATABLE_COLUMNS)
    + ", updated_at=? WHERE id=?"
)

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAVEPOINT = "evidence_batch"


def _error(index, field, code, message):
    return {"index": index, "field": field, "code": code, "message": message}


def _is_iso_time(value):
    """校验 YYYY-MM-DD 或合法 ISO 日期时间字符串。"""
    try:
        if _ISO_DATE_RE.match(value):
            date.fromisoformat(value)
        else:
            datetime.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def _is_valid_url(url, is_demo):
    """非空 source_url 协议白名单与字符检查（调用前已 strip 且确认非空）。"""
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return False
    if url.startswith("http://"):
        return len(url) > len("http://")
    if url.startswith("https://"):
        return len(url) > len("https://")
    if is_demo is True and url.startswith("demo://"):
        return len(url) > len("demo://")
    return False


# ---------------------------------------------------------------------------
# 1. 批次校验（纯内存，不碰 DB，不改输入 payload）
# ---------------------------------------------------------------------------

def _validate_item(item, index, errors, seen_keys):
    def add(field, code, message):
        errors.append(_error(index, field, code, message))

    # ---- 必填普通字符串：先缺失/类型，再长度 ----
    text_values = {}
    for field, max_len in (
        ("city", MAX_CITY_LEN),
        ("name", MAX_NAME_LEN),
        ("summary", MAX_SUMMARY_LEN),
        ("source_name", MAX_SOURCE_NAME_LEN),
    ):
        if field not in item or item[field] is None:
            add(field, "missing_field", f"{field} 为必填字段")
            continue
        val = item[field]
        if not isinstance(val, str):
            add(field, "invalid_type", f"{field} 必须是字符串")
            continue
        stripped = val.strip()
        if not stripped:
            add(field, "missing_field", f"{field} 不能为空")
        elif len(stripped) > max_len:
            add(field, "out_of_range", f"{field} 长度不能超过 {max_len} 字")
        text_values[field] = stripped

    # ---- 枚举字符串 ----
    enum_values = {}
    for field, allowed in (
        ("dimension", DIMENSIONS),
        ("evidence_type", EVIDENCE_TYPES),
        ("source_kind", SOURCE_KINDS),
        ("time_basis", TIME_BASES),
        ("credibility", CREDIBILITIES),
    ):
        if field not in item or item[field] is None:
            add(field, "missing_field", f"{field} 为必填字段")
            continue
        val = item[field]
        if not isinstance(val, str):
            add(field, "invalid_type", f"{field} 必须是字符串")
            continue
        stripped = val.strip()
        if not stripped:
            add(field, "missing_field", f"{field} 不能为空")
            continue
        if stripped not in allowed:
            add(field, "invalid_enum", f"{field} 非法：{stripped!r}")
        else:
            enum_values[field] = stripped

    # value 依赖 dimension：dimension 非法时跳过以免级联
    dim_ok = "dimension" in enum_values
    if "value" not in item or item["value"] is None:
        add("value", "missing_field", "value 为必填字段")
    elif not isinstance(item["value"], str):
        add("value", "invalid_type", "value 必须是字符串")
    else:
        value_str = item["value"].strip()
        if not value_str:
            add("value", "missing_field", "value 不能为空")
        elif dim_ok and value_str not in DIMENSIONS[enum_values["dimension"]]["values"]:
            add("value", "invalid_enum", f"value 不属于该维度合法值域：{value_str!r}")
        text_values["value"] = value_str

    # ---- evidence_time：缺失/类型 → 时间格式 ----
    if "evidence_time" not in item or item["evidence_time"] is None:
        add("evidence_time", "missing_field", "evidence_time 为必填字段")
    elif not isinstance(item["evidence_time"], str):
        add("evidence_time", "invalid_type", "evidence_time 必须是字符串")
    else:
        time_str = item["evidence_time"].strip()
        if not time_str:
            add("evidence_time", "missing_field", "evidence_time 不能为空")
        elif not _is_iso_time(time_str):
            add("evidence_time", "invalid_time", f"非法 ISO 日期/时间：{time_str!r}")
        text_values["evidence_time"] = time_str

    # ---- 可选 source_url / source_ref：缺失默认 ""，None 视为类型错误 ----
    url_ok_type = True
    ref_ok_type = True
    raw_url = item.get("source_url", "")
    url_str = ""
    if not isinstance(raw_url, str):
        add("source_url", "invalid_type", "source_url 必须是字符串")
        url_ok_type = False
    else:
        url_str = raw_url.strip()
        if len(url_str) > MAX_SOURCE_URL_LEN:
            add("source_url", "out_of_range", f"source_url 长度不能超过 {MAX_SOURCE_URL_LEN}")
        elif url_str and not _is_valid_url(url_str, item.get("is_demo")):
            add("source_url", "invalid_url", f"source_url 协议或格式非法：{url_str!r}")

    raw_ref = item.get("source_ref", "")
    ref_str = ""
    if not isinstance(raw_ref, str):
        add("source_ref", "invalid_type", "source_ref 必须是字符串")
        ref_ok_type = False
    else:
        ref_str = raw_ref.strip()
        if len(ref_str) > MAX_SOURCE_REF_LEN:
            add("source_ref", "out_of_range", f"source_ref 长度不能超过 {MAX_SOURCE_REF_LEN}")

    # ---- is_demo：严格 bool ----
    is_demo_val = item.get("is_demo")
    is_demo_ok = True
    if "is_demo" not in item or is_demo_val is None:
        add("is_demo", "missing_field", "is_demo 为必填字段")
        is_demo_ok = False
    elif not isinstance(is_demo_val, bool):
        add("is_demo", "invalid_type", "is_demo 必须是布尔值（true/false）")
        is_demo_ok = False

    # ---- 跨字段一致性 ----
    if url_ok_type and ref_ok_type and not url_str and not ref_str:
        add("source_ref", "missing_field", "链接 source_url 与出处说明 source_ref 至少填一项")

    if is_demo_ok and "source_kind" in enum_values:
        if (enum_values["source_kind"] == "demo") != is_demo_val:
            add("is_demo", "inconsistent_demo_flag", "is_demo 必须与 source_kind == 'demo' 一致")

    # ---- 批内重复检查：键字段均为合法非空字符串 ----
    key_fields = ("city", "name", "source_name")
    if dim_ok and all(k in text_values and text_values[k] for k in key_fields):
        key = (
            text_values["city"],
            text_values["name"],
            enum_values["dimension"],
            text_values["source_name"],
            url_str,
            ref_str,
        )
        if key in seen_keys:
            add("source_name", "duplicate_in_batch", "同批次内唯一键重复（与此前条目相同）")
        else:
            seen_keys.add(key)


def validate_evidence_batch(payload) -> dict:
    """纯内存校验证据批次，返回 ``{ok, count, errors}``。"""
    if not isinstance(payload, dict):
        return {
            "ok": False,
            "count": 0,
            "errors": [_error(None, None, "invalid_payload", "批次顶层必须是 JSON 对象（dict）")],
        }

    errors = []
    if "version" not in payload:
        errors.append(_error(None, "version", "missing_field", "缺少 version 字段"))
    elif payload["version"] != "1.0":
        errors.append(_error(None, "version", "invalid_version", "version 必须为 '1.0'"))

    if "items" not in payload:
        errors.append(_error(None, "items", "missing_field", "缺少 items 字段"))
        return {"ok": False, "count": 0, "errors": errors}

    items = payload["items"]
    if not isinstance(items, list):
        return {
            "ok": False,
            "count": 0,
            "errors": errors + [_error(None, "items", "invalid_payload", "items 必须是列表")],
        }

    count = len(items)
    if count == 0:
        errors.append(_error(None, "items", "empty_batch", "items 不能为空批次（至少 1 条）"))
    elif count > MAX_BATCH_SIZE:
        errors.append(
            _error(None, "items", "batch_too_large", f"单批次最多 {MAX_BATCH_SIZE} 条，当前 {count} 条")
        )

    seen_keys = set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(_error(i + 1, None, "invalid_payload", "每条证据必须是 JSON 对象（dict）"))
            continue
        _validate_item(item, i + 1, errors, seen_keys)

    return {"ok": len(errors) == 0, "count": count, "errors": errors}


# ---------------------------------------------------------------------------
# 2. 幂等导入（SAVEPOINT 包裹整批，异常整体回滚不外抛）
# ---------------------------------------------------------------------------

def _db_error_result(count, exc):
    return {
        "ok": False,
        "count": count,
        "inserted": 0,
        "updated": 0,
        "unchanged": 0,
        "errors": [_error(None, None, "db_error", f"证据写入失败已整体回滚：{exc}")],
    }


def _normalize_for_db(item):
    return {
        "city": item["city"].strip(),
        "name": item["name"].strip(),
        "dimension": item["dimension"].strip(),
        "evidence_type": item["evidence_type"].strip(),
        "value": item["value"].strip(),
        "summary": item["summary"].strip(),
        "source_kind": item["source_kind"].strip(),
        "source_name": item["source_name"].strip(),
        "source_url": item.get("source_url", "").strip(),
        "source_ref": item.get("source_ref", "").strip(),
        "evidence_time": item["evidence_time"].strip(),
        "time_basis": item["time_basis"].strip(),
        "credibility": item["credibility"].strip(),
        "is_demo": 1 if item["is_demo"] else 0,
    }


def _run_import(conn, items):
    counts = {"inserted": 0, "updated": 0, "unchanged": 0}
    sp_created = False
    try:
        conn.execute(f"SAVEPOINT {_SAVEPOINT}")
        sp_created = True
        for item in items:
            row_data = _normalize_for_db(item)
            key_params = (
                row_data["city"], row_data["name"], row_data["dimension"],
                row_data["source_name"], row_data["source_url"], row_data["source_ref"],
            )
            existing = conn.execute(_SELECT_EXISTING_SQL, key_params).fetchone()
            now = datetime.now().isoformat()
            if existing is None:
                params = tuple(row_data[col] for col in BUSINESS_COLUMNS) + (now, now)
                conn.execute(_INSERT_SQL, params)
                counts["inserted"] += 1
            else:
                # 位置索引兼容 sqlite3.Row 与普通 tuple：1..8 为可更新业务列
                old_tuple = tuple(existing[i] for i in range(1, 9))
                new_tuple = tuple(row_data[col] for col in _UPDATABLE_COLUMNS)
                if old_tuple == new_tuple:
                    counts["unchanged"] += 1
                else:
                    upd_params = new_tuple + (now, existing[0])
                    conn.execute(_UPDATE_SQL, upd_params)
                    counts["updated"] += 1

        conn.execute(f"RELEASE {_SAVEPOINT}")
        return {
            "ok": True,
            "count": len(items),
            "inserted": counts["inserted"],
            "updated": counts["updated"],
            "unchanged": counts["unchanged"],
            "errors": [],
        }
    except Exception as exc:
        if sp_created:
            try:
                conn.execute(f"ROLLBACK TO {_SAVEPOINT}")
            except Exception:
                pass
            try:
                conn.execute(f"RELEASE {_SAVEPOINT}")
            except Exception:
                pass
        return _db_error_result(len(items), exc)


def import_evidence_batch(payload, conn=None) -> dict:
    """校验通过后按唯一键 upsert 导入证据；校验失败绝不打开数据库连接。"""
    vres = validate_evidence_batch(payload)
    if not vres["ok"]:
        return {
            "ok": False,
            "count": vres["count"],
            "inserted": 0,
            "updated": 0,
            "unchanged": 0,
            "errors": vres["errors"],
        }

    items = payload["items"]
    if conn is not None:
        # 外部连接：不擅自 commit 外层事务，由 _run_import 内部负责 SAVEPOINT 回滚
        return _run_import(conn, items)

    try:
        with db_module.connect() as c:
            return _run_import(c, items)
    except Exception as exc:
        return _db_error_result(len(items), exc)


# ---------------------------------------------------------------------------
# 3. 底层查询
# ---------------------------------------------------------------------------

def query_evidence(city=None, name=None, dimension=None, limit=None) -> list[dict]:
    """按可选精确条件查询证据（按 id 升序），``is_demo`` 转为 bool；表不存在返回 []。"""
    with db_module.connect() as conn:
        try:
            conn.row_factory = sqlite3.Row
        except Exception:
            pass
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_records'"
        ).fetchone()
        if not exists:
            return []

        clauses = []
        params = []
        for col, val in (("city", city), ("name", name), ("dimension", dimension)):
            if val is not None:
                clauses.append(f"{col}=?")
                params.append(val)
        sql = "SELECT * FROM evidence_records"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id ASC"
        if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
            sql += " LIMIT ?"
            params.append(limit)

        cur = conn.execute(sql, params)
        col_names = [c[0] for c in cur.description]
        rows = cur.fetchall()
        result = []
        for row in rows:
            d = dict(row) if hasattr(row, "keys") else dict(zip(col_names, row))
            d["is_demo"] = bool(d["is_demo"])
            result.append(d)
        return result


# ---------------------------------------------------------------------------
# 4. 交叉验证计算与查询服务（US2，纯函数不裁决胜负、不截断引用）
# ---------------------------------------------------------------------------

STATUS_LABELS = {
    "consistent": "来源一致",
    "conflicting": "客观事实冲突",
    "divergent_opinion": "主观观点分歧",
    "single_source": "单一来源",
    "empty": "暂无证据",
}


def _block_summary(group_records, kind) -> dict:
    """汇总客观或主观子块的取值、来源数与状态。"""
    records = list(group_records)
    record_count = len(records)
    distinct_values = sorted({r["value"] for r in records})
    distinct_sources = len({r["source_name"] for r in records})

    if record_count == 0:
        status = "empty"
    elif len(distinct_values) >= 2:
        status = "conflicting" if kind == "objective" else "divergent_opinion"
    elif distinct_sources >= 2:
        status = "consistent"
    else:
        status = "single_source"

    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "distinct_values": distinct_values,
        "record_count": record_count,
        "distinct_sources": distinct_sources,
    }


def _source_citation(record, dimension_info) -> dict:
    values = dimension_info.get("values", {})
    evidence_id = record.get("id") if record.get("id") is not None else record.get("evidence_id")
    return {
        "evidence_id": evidence_id,
        "source_name": record["source_name"],
        "source_kind": record["source_kind"],
        "source_url": record["source_url"],
        "source_ref": record["source_ref"],
        "evidence_time": record["evidence_time"],
        "time_basis": record["time_basis"],
        "evidence_type": record["evidence_type"],
        "value": record["value"],
        "value_label": values.get(record["value"], record["value"]),
        "summary": record["summary"],
        "credibility": record["credibility"],
        "is_demo": bool(record["is_demo"]),
    }


def cross_check_records(city, name, dimension, records) -> dict:
    """对同一 ``(city, name, dimension)`` 的证据记录做纯函数交叉验证汇总。"""
    records = list(records)
    objective_records = [r for r in records if r["evidence_type"] == "objective"]
    subjective_records = [r for r in records if r["evidence_type"] == "subjective"]
    objective = _block_summary(objective_records, "objective")
    subjective = _block_summary(subjective_records, "subjective")

    if objective["status"] == "empty" and subjective["status"] == "empty":
        status = "empty"
    elif objective["status"] == "conflicting":
        status = "conflicting"
    elif objective["status"] != "empty":
        status = objective["status"]
    else:
        status = subjective["status"]

    dimension_info = DIMENSIONS.get(dimension) or {}
    citations = [_source_citation(r, dimension_info) for r in records]
    # 多次稳定排序：末次排序键优先级最高（时间降序 > 来源名升序 > ID 升序）
    citations.sort(key=lambda c: c["evidence_id"])
    citations.sort(key=lambda c: c["source_name"])
    citations.sort(key=lambda c: c["evidence_time"], reverse=True)

    record_count = len(records)
    return {
        "city": city,
        "name": name,
        "dimension": dimension,
        "dimension_label": dimension_info.get("label", dimension),
        "status": status,
        "status_label": STATUS_LABELS[status],
        "objective": objective,
        "subjective": subjective,
        "record_count": record_count,
        "distinct_sources": len({r["source_name"] for r in records}),
        "demo_only": record_count > 0 and all(bool(r["is_demo"]) for r in records),
        "citations": citations,
    }


def build_cross_checks(city=None, name=None, dimension=None, limit=50) -> dict:
    """查询匹配记录，按 ``(city, name, dimension)`` 分组汇总并截取前 ``limit`` 组。"""
    rows = query_evidence(city=city, name=name, dimension=dimension)
    grouped = {}
    for row in rows:
        key = (row["city"], row["name"], row["dimension"])
        grouped.setdefault(key, []).append(row)

    all_groups = [
        cross_check_records(key[0], key[1], key[2], grouped[key])
        for key in sorted(grouped)
    ]
    lim = int(limit)
    return {
        "ok": True,
        "filters": {"city": city, "name": name, "dimension": dimension, "limit": lim},
        "total_groups": len(all_groups),
        "groups": all_groups[:lim],
    }


# ---------------------------------------------------------------------------
# 5. 模型喂料证据文本（US3，T019）
# ---------------------------------------------------------------------------

_PROMPT_EVIDENCE_HEADER = "【多源证据与来源（真实记录，供参考出处）】"
_PROMPT_EVIDENCE_FOOTER = (
    "来源约束：提到上述事实时只可引用上面列出的真实来源名；"
    "不得编造链接、日期或来源；不同来源不一致时请如实说明存在不同说法。"
)


def _select_prompt_citations(group: dict) -> list[dict]:
    """冲突/多值组优先覆盖不同 value（上限 4 行），非冲突组取前 2 行。"""
    citations = list(group.get("citations") or [])
    distinct_values = []
    seen_values = set()
    for c in citations:
        val = c.get("value")
        if val not in seen_values:
            seen_values.add(val)
            distinct_values.append(val)

    is_conflict = group.get("status") in ("conflicting", "divergent_opinion")
    if is_conflict or len(distinct_values) > 1:
        selected = []
        selected_ids = set()
        for val in distinct_values[:4]:
            for idx, c in enumerate(citations):
                if c.get("value") == val and idx not in selected_ids:
                    selected.append(c)
                    selected_ids.add(idx)
                    break
        if len(distinct_values) <= 4:
            for idx, c in enumerate(citations):
                if len(selected) >= 4:
                    break
                if idx not in selected_ids:
                    selected.append(c)
                    selected_ids.add(idx)
        return selected
    return citations[:2]


def _format_prompt_citation(c: dict) -> str:
    """格式化单条来源行（不输出 URL，演示数据带「演示」提示）。"""
    summary = str(c.get("summary") or "")[:60]
    value_label = c.get("value_label") or str(c.get("value") or "")
    time_basis_label = TIME_BASES.get(c.get("time_basis"), str(c.get("time_basis") or ""))
    ev_type = "客观" if c.get("evidence_type") == "objective" else "主观"
    credibility_label = CREDIBILITIES.get(c.get("credibility"), str(c.get("credibility") or ""))
    line = (
        f"- 结论：{value_label}（{summary}）— 来源：{c.get('source_name', '')}，"
        f"时间：{c.get('evidence_time', '')}（{time_basis_label}），"
        f"{ev_type}，可信度：{credibility_label}"
    )
    if c.get("is_demo"):
        line += "【演示数据，非真实平台评价】"
    return line


def build_prompt_evidence_text(
    city: str, limit: int = 12, weights: dict | None = None
) -> str:
    """构建供模型参考的真实来源证据文本；空城市、无证据或异常时返回空串。"""
    try:
        if not city or not str(city).strip():
            return ""
        resp = build_cross_checks(city=str(city).strip(), limit=int(limit))
        groups = (resp or {}).get("groups") or []
        if not groups:
            return ""

        lines = [_PROMPT_EVIDENCE_HEADER]
        for group in groups:
            title = (
                f"- {group.get('name', '')} · {group.get('dimension_label', '')}"
                f"：{group.get('status_label', '')}"
            )
            if group.get("demo_only"):
                title += "（仅演示数据）"
            lines.append(title)
            for c in select_prompt_citations_for_group(group, weights):
                lines.append(_format_prompt_citation(c))
        lines.append(_PROMPT_EVIDENCE_FOOTER)
        return "\n".join(lines)
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# 6. 权重代表选取与时间口径 helper（009 US2，T013；additive，不改原默认行为）
# ---------------------------------------------------------------------------

def time_basis_label(basis: str) -> str:
    """时间口径枚举 → 中文标签（未知或空返回空串）。"""
    return TIME_BASES.get(basis, "") if basis else ""


def _prompt_citation_factor(citation: dict, weights: dict) -> float:
    """从 weights 取 citation 的偏好权重因子；缺失或非数值按 1.0。"""
    try:
        raw = weights.get(citation.get("evidence_id"))
        if raw is None:
            raw = weights.get(str(citation.get("evidence_id")), 1.0)
        return float(raw)
    except (TypeError, ValueError):
        return 1.0


def _select_prompt_citations_weighted(group: dict, weights: dict) -> list[dict]:
    """按偏好权重选取模型喂料代表（data-model §4.1 防茧房规则）。

    - 全 1.0（差 < 1e-9）中性短路，委托原 ``_select_prompt_citations``；
    - 冲突/多值组：先按值最大 factor 降序覆盖至多 4 个不同结论值，
      剩余名额优先补未出现的 source_kind，再按 factor 补满；
    - 单值/非冲突组：取 2 个，第 1 个最高 factor，第 2 个优先不同 source_kind。
    不修改入参 group / citations。
    """
    citations = list(group.get("citations") or [])
    if not citations:
        return []

    factors = [_prompt_citation_factor(c, weights) for c in citations]
    if all(abs(f - 1.0) < 1e-9 for f in factors):
        return _select_prompt_citations(group)

    ordered = sorted(
        range(len(citations)), key=lambda idx: (-factors[idx], idx)
    )

    distinct_values = []
    seen_values = set()
    for c in citations:
        val = c.get("value")
        if val not in seen_values:
            seen_values.add(val)
            distinct_values.append(val)

    is_conflict = (
        group.get("status") in ("conflicting", "divergent_opinion")
        or len(distinct_values) > 1
    )

    if is_conflict:
        target = min(len(citations), 4)
        # 每个值的代表：该值中 factor 最大（并列原索引最小）的 citation
        value_best = {}
        for idx in ordered:
            val = citations[idx].get("value")
            if val not in value_best:
                value_best[val] = idx
        value_order = sorted(
            range(len(distinct_values)),
            key=lambda vi: (-factors[value_best[distinct_values[vi]]], vi),
        )
        selected = []
        selected_idx = set()
        for vi in value_order[: min(len(distinct_values), 4)]:
            idx = value_best[distinct_values[vi]]
            if idx not in selected_idx:
                selected.append(citations[idx])
                selected_idx.add(idx)

        if len(selected) < target:
            selected_kinds = {c.get("source_kind") for c in selected}
            for idx in ordered:
                if len(selected) >= target:
                    break
                if idx in selected_idx:
                    continue
                if citations[idx].get("source_kind") not in selected_kinds:
                    selected.append(citations[idx])
                    selected_idx.add(idx)
                    selected_kinds.add(citations[idx].get("source_kind"))
        if len(selected) < target:
            for idx in ordered:
                if len(selected) >= target:
                    break
                if idx in selected_idx:
                    continue
                selected.append(citations[idx])
                selected_idx.add(idx)
        return selected

    # 单值/非冲突分支
    target = min(len(citations), 2)
    first_idx = ordered[0]
    selected = [citations[first_idx]]
    if target >= 2:
        first_kind = citations[first_idx].get("source_kind")
        second_idx = None
        for idx in ordered:
            if idx == first_idx:
                continue
            if citations[idx].get("source_kind") != first_kind:
                second_idx = idx
                break
        if second_idx is None:
            for idx in ordered:
                if idx != first_idx:
                    second_idx = idx
                    break
        if second_idx is not None:
            selected.append(citations[second_idx])
    return selected


def select_prompt_citations_for_group(
    group: dict, weights: dict | None = None
) -> list[dict]:
    """公开的代表选取入口：weights=None 委托原逻辑，否则走加权规则。"""
    if weights is None:
        return _select_prompt_citations(group)
    return _select_prompt_citations_weighted(group, weights)
