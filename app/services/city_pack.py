"""城市官方数据包规范常量与纯离线校验器（只读文件，零数据库/网络副作用）。

表头口径：三张 CSV 各自 HEADERS 中列出的全部列均为必需表头列
（``missing_header`` 按完整 HEADERS 检查）；行内取值是否允许为空另按字段规则判断。
多余列忽略并记入 ``warnings``。数据行 ``row`` 为 CSV 物理行号（header=1，首数据行=2）。
"""

import csv
import io
import json
import math
import re
from datetime import date, datetime
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

from app.core import db as db_module
from app.services import cities as cities_svc

SCHEMA_VERSION = "1.0"
DATASET_NAMES = ("attractions", "transport", "crowd_index")
LEVELS = frozenset({"1A", "2A", "3A", "4A", "5A"})

ERROR_CODES = frozenset({
    "missing_file",
    "missing_metadata",
    "invalid_metadata",
    "encoding_error",
    "missing_header",
    "empty_dataset",
    "missing_field",
    "invalid_type",
    "invalid_enum",
    "out_of_range",
    "city_mismatch",
    "duplicate_key",
    "missing_reference",
})

HEADERS = {
    "attractions": (
        "name", "city", "district", "level", "address",
        "lon", "lat", "ticket_free", "price_high", "price_low",
    ),
    "transport": (
        "attraction_name", "city", "district", "level", "metro",
        "bus", "highway", "branch_road", "airport", "railway", "town",
    ),
    "crowd_index": ("name", "city", "saturation", "ts"),
}

# 表头必需列（本实现口径：各表全部 HEADERS 列均须在表头出现）。
REQUIRED_COLUMNS = {ds: HEADERS[ds] for ds in DATASET_NAMES}

# 长度与数值范围常量
NAME_MAX_LENGTH = 100
DISTRICT_MAX_LENGTH = 50
TEXT_MAX_LENGTH = 200
LON_RANGE = (73.0, 135.0)
LAT_RANGE = (18.0, 54.0)
SATURATION_RANGE = (0.0, 100.0)
MIN_PRICE = 0.0

_MANDATORY_ROW_FIELDS = {
    "attractions": ("name", "city", "district", "level"),
    "transport": ("attraction_name", "city"),
    "crowd_index": ("name", "city", "saturation", "ts"),
}
_NAME_FIELD = {
    "attractions": "name",
    "transport": "attraction_name",
    "crowd_index": "name",
}
_TRANSPORT_TEXT_FIELDS = (
    "metro", "bus", "highway", "branch_road", "airport", "railway", "town",
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt ]")


def _error(dataset, file, row, field, code, message):
    return {
        "dataset": dataset,
        "file": file,
        "row": row,
        "field": field,
        "code": code,
        "message": message,
    }


def _is_iso_date_or_datetime(value):
    if not isinstance(value, str):
        return False
    text = value.strip()
    if _DATE_RE.match(text):
        try:
            date.fromisoformat(text)
            return True
        except ValueError:
            return False
    if not _DATETIME_PREFIX_RE.match(text):
        return False
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
        return True
    except ValueError:
        return False


def _to_float(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _is_safe_relative_file(file_name):
    if not isinstance(file_name, str) or not file_name.strip():
        return False
    text = file_name.strip()
    paths = (PurePath(text), PureWindowsPath(text), PurePosixPath(text))
    for p in paths:
        if p.is_absolute() or ".." in p.parts:
            return False
    if PureWindowsPath(text).drive:
        return False
    return True


def _validate_dataset_spec(ds, spec, base_dir):
    """校验单个 manifest.datasets.<ds> 项，返回 (kind, info, file_name, path, errors)。"""
    prefix = f"datasets.{ds}"

    def invalid(field, message):
        return _error("manifest", "manifest.json", None, field, "invalid_metadata", message)

    if not isinstance(spec, dict):
        return "invalid", {"status": "invalid"}, None, None, [
            invalid(prefix, f"{ds} 数据集声明必须是 JSON 对象")
        ]

    presence_keys = any(k in spec for k in ("file", "source", "retrieved_at"))
    if "missing" in spec and spec["missing"] is not True:
        return "invalid", {"status": "invalid"}, None, None, [
            invalid(f"{prefix}.missing", "missing 若填写必须为布尔值 true")
        ]

    if spec.get("missing") is True:
        if presence_keys:
            return "invalid", {"status": "invalid"}, None, None, [
                invalid(prefix, "missing:true 不能与 file/source/retrieved_at 存在形态字段混用")
            ]
        reason = spec.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return "invalid", {"status": "invalid"}, None, None, [
                invalid(f"{prefix}.reason", "声明缺失数据集时必须提供非空 reason")
            ]
        return "missing", {"status": "missing", "reason": reason.strip()}, None, None, []

    if not presence_keys:
        return "invalid", {"status": "invalid"}, None, None, [
            invalid(prefix, "数据集声明必须在「存在」与 missing:true「缺失」两种形态中二选一")
        ]

    errors = []
    raw_file = spec.get("file")
    file_name = raw_file.strip() if isinstance(raw_file, str) else ""
    resolved_path = None
    if not _is_safe_relative_file(raw_file):
        errors.append(invalid(f"{prefix}.file", "file 必须是非空相对路径，禁止绝对路径与 .. 路径穿越"))
    else:
        resolved_path = (base_dir / file_name).resolve()
        if not resolved_path.is_relative_to(base_dir):
            errors.append(invalid(f"{prefix}.file", "file 解析后逃逸出数据包目录"))

    source = spec.get("source")
    source_clean = source.strip() if isinstance(source, str) else ""
    if not source_clean:
        errors.append(invalid(f"{prefix}.source", "存在形态数据集必须提供非空 source"))

    retrieved_at = spec.get("retrieved_at")
    retrieved_clean = retrieved_at.strip() if isinstance(retrieved_at, str) else ""
    if not _is_iso_date_or_datetime(retrieved_at):
        errors.append(invalid(
            f"{prefix}.retrieved_at",
            "retrieved_at 必须是合法的 YYYY-MM-DD 或 ISO 8601 日期时间",
        ))

    if errors:
        return "invalid", {"status": "invalid"}, file_name or None, None, errors
    info = {
        "status": "present",
        "rows": 0,
        "source": source_clean,
        "retrieved_at": retrieved_clean,
    }
    return "present", info, file_name, resolved_path, []


def _read_csv_records(ds, csv_path, file_name, errors, warnings, expected_headers=None):
    """读取并解析单个 CSV；返回 (records, structure_ok)，records 为 [(物理行号, 行字典)]。"""
    try:
        raw_bytes = csv_path.read_bytes()
    except OSError as exc:
        errors.append(_error(ds, file_name, None, "file", "missing_file", f"无法读取数据文件：{exc}"))
        return [], False
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        errors.append(_error(
            ds, file_name, None, None, "encoding_error",
            "CSV 必须使用 UTF-8 或 UTF-8-SIG 编码",
        ))
        return [], False

    try:
        reader = csv.reader(io.StringIO(text, newline=""))
        raw_rows = list(reader)
    except csv.Error as exc:
        errors.append(_error(ds, file_name, None, None, "invalid_type", f"CSV 格式解析失败：{exc}"))
        return [], False

    if not raw_rows:
        errors.append(_error(ds, file_name, 1, None, "missing_header", f"{ds} CSV 为空，缺少表头"))
        return [], False

    header = [cell.strip() for cell in raw_rows[0]]
    expected = expected_headers or HEADERS[ds]
    missing_cols = [col for col in expected if col not in header]
    for col in missing_cols:
        errors.append(_error(ds, file_name, 1, col, "missing_header", f"表头缺少必需列 {col}"))
    for extra in header:
        if extra not in expected:
            warnings.append(_error(
                ds, file_name, 1, extra or "<empty>",
                "warning_extra_column", f"忽略多余表头列 {extra or '<empty>'}",
            ))
    if missing_cols:
        return [], False

    index_of = {col: header.index(col) for col in expected}
    records = []
    for row_num, raw_row in enumerate(raw_rows[1:], start=2):
        if not raw_row or all(not cell.strip() for cell in raw_row):
            continue
        row_dict = {
            col: (raw_row[idx].strip() if idx < len(raw_row) else "")
            for col, idx in index_of.items()
        }
        records.append((row_num, row_dict))
    return records, True


def _validate_row(ds, row_num, row, file_name, manifest_city, errors):
    def add(code, field, message):
        errors.append(_error(ds, file_name, row_num, field, code, message))

    name_field = _NAME_FIELD[ds]
    for field in _MANDATORY_ROW_FIELDS[ds]:
        if not row[field]:
            add("missing_field", field, f"必填字段 {field} 不能为空")

    if len(row[name_field]) > NAME_MAX_LENGTH:
        add("out_of_range", name_field, f"{name_field} 长度不能超过 {NAME_MAX_LENGTH} 字")

    district = row.get("district", "")
    if len(district) > DISTRICT_MAX_LENGTH:
        add("out_of_range", "district", f"district 长度不能超过 {DISTRICT_MAX_LENGTH} 字")

    level = row.get("level", "")
    if level and level not in LEVELS:
        add("invalid_enum", "level", "level 必须是 1A/2A/3A/4A/5A 之一")

    city = row["city"]
    if city and manifest_city is not None and city != manifest_city:
        add("city_mismatch", "city", f"行 city={city!r} 与 manifest.city={manifest_city!r} 不一致")

    if ds == "attractions":
        if len(row["address"]) > TEXT_MAX_LENGTH:
            add("out_of_range", "address", f"address 长度不能超过 {TEXT_MAX_LENGTH} 字")
        if row["ticket_free"] not in ("", "0", "1"):
            add("invalid_enum", "ticket_free", "ticket_free 只能为空、0 或 1")

        lon_text, lat_text = row["lon"], row["lat"]
        if lon_text and not lat_text:
            add("missing_field", "lat", "lon 填写时 lat 必须成对填写")
        elif lat_text and not lon_text:
            add("missing_field", "lon", "lat 填写时 lon 必须成对填写")

        lon_val = lat_val = None
        if lon_text:
            lon_val = _to_float(lon_text)
            if lon_val is None:
                add("invalid_type", "lon", "lon 必须是有限数值")
        if lat_text:
            lat_val = _to_float(lat_text)
            if lat_val is None:
                add("invalid_type", "lat", "lat 必须是有限数值")
        if lon_text and lat_text and lon_val is not None and lat_val is not None:
            if not (LON_RANGE[0] <= lon_val <= LON_RANGE[1]):
                add("out_of_range", "lon", f"lon 必须在 [{LON_RANGE[0]:g}, {LON_RANGE[1]:g}] 范围内")
            if not (LAT_RANGE[0] <= lat_val <= LAT_RANGE[1]):
                add("out_of_range", "lat", f"lat 必须在 [{LAT_RANGE[0]:g}, {LAT_RANGE[1]:g}] 范围内")

        for price_field in ("price_high", "price_low"):
            price_text = row[price_field]
            if price_text:
                price_val = _to_float(price_text)
                if price_val is None:
                    add("invalid_type", price_field, f"{price_field} 必须是有限数值")
                elif price_val < MIN_PRICE:
                    add("out_of_range", price_field, f"{price_field} 不能为负数")

    elif ds == "transport":
        for text_field in _TRANSPORT_TEXT_FIELDS:
            if len(row[text_field]) > TEXT_MAX_LENGTH:
                add("out_of_range", text_field, f"{text_field} 长度不能超过 {TEXT_MAX_LENGTH} 字")

    elif ds == "crowd_index":
        sat_text = row["saturation"]
        if sat_text:
            sat_val = _to_float(sat_text)
            if sat_val is None:
                add("invalid_type", "saturation", "saturation 必须是有限数值")
            elif not (SATURATION_RANGE[0] <= sat_val <= SATURATION_RANGE[1]):
                add("out_of_range", "saturation", "saturation 必须在 [0, 100] 范围内")
        ts_text = row["ts"]
        if ts_text and not _is_iso_date_or_datetime(ts_text):
            add("invalid_type", "ts", "ts 必须是 YYYY-MM-DD 或合法 ISO 8601 日期时间")


def _validate_manifest(base_dir, report, errors):
    """返回 (manifest_city, {ds: (kind, info, file_name, resolved_path)})。"""
    datasets_report = report["datasets"]
    manifest_path = base_dir / "manifest.json"
    if not base_dir.is_dir() or not manifest_path.is_file():
        errors.append(_error(
            "manifest", "manifest.json", None, None, "missing_file",
            "数据包目录不存在或缺少 manifest.json",
        ))
        return None, {ds: ("invalid", datasets_report[ds], None, None) for ds in DATASET_NAMES}

    try:
        manifest = json.loads(manifest_path.read_bytes().decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(_error(
            "manifest", "manifest.json", None, None, "invalid_metadata",
            f"manifest.json 不是合法 UTF-8 JSON：{exc}",
        ))
        return None, {ds: ("invalid", datasets_report[ds], None, None) for ds in DATASET_NAMES}

    if not isinstance(manifest, dict):
        errors.append(_error(
            "manifest", "manifest.json", None, None, "invalid_metadata",
            "manifest.json 顶层必须是 JSON 对象",
        ))
        return None, {ds: ("invalid", datasets_report[ds], None, None) for ds in DATASET_NAMES}

    def manifest_error(code, field, message):
        errors.append(_error("manifest", "manifest.json", None, field, code, message))

    schema_raw = manifest.get("schema_version")
    if "schema_version" not in manifest:
        manifest_error("missing_metadata", "schema_version", "manifest 缺少 schema_version")
    elif schema_raw != SCHEMA_VERSION:
        manifest_error("invalid_metadata", "schema_version", f"schema_version 必须为 {SCHEMA_VERSION!r}")
    report["schema_version"] = schema_raw if isinstance(schema_raw, str) else None

    city_raw = manifest.get("city")
    if "city" not in manifest:
        manifest_error("missing_metadata", "city", "manifest 缺少 city")
    elif not isinstance(city_raw, str) or not city_raw.strip():
        manifest_error("invalid_metadata", "city", "city 必须是非空字符串")
    city = city_raw.strip() if isinstance(city_raw, str) and city_raw.strip() else None
    report["city"] = city

    datasets_obj = manifest.get("datasets")
    if "datasets" not in manifest:
        manifest_error("missing_metadata", "datasets", "manifest 缺少 datasets 对象")
        return city, {ds: ("invalid", datasets_report[ds], None, None) for ds in DATASET_NAMES}
    if not isinstance(datasets_obj, dict):
        manifest_error("invalid_metadata", "datasets", "datasets 必须是 JSON 对象")
        return city, {ds: ("invalid", datasets_report[ds], None, None) for ds in DATASET_NAMES}

    specs = {}
    for ds in DATASET_NAMES:
        if ds not in datasets_obj:
            manifest_error("missing_metadata", f"datasets.{ds}", f"datasets 缺少必需键 {ds}")
            datasets_report[ds] = {"status": "invalid"}
            specs[ds] = ("invalid", datasets_report[ds], None, None)
            continue
        kind, info, file_name, path, spec_errors = _validate_dataset_spec(ds, datasets_obj[ds], base_dir)
        errors.extend(spec_errors)
        datasets_report[ds] = info
        specs[ds] = (kind, info, file_name, path)
    return city, specs


def validate_pack(pack_dir) -> dict:
    """离线校验城市数据包目录，返回 C3 ValidationReport（不触碰任何数据库或网络）。"""
    base_dir = Path(pack_dir).resolve()
    errors = []
    warnings = []
    report = {
        "ok": False,
        "city": None,
        "schema_version": None,
        "datasets": {ds: {"status": "invalid"} for ds in DATASET_NAMES},
        "errors": errors,
        "warnings": warnings,
    }

    manifest_city, specs = _validate_manifest(base_dir, report, errors)
    records_by_ds = {}

    for ds in DATASET_NAMES:
        kind, info, file_name, csv_path = specs[ds]
        if kind != "present":
            continue
        if not csv_path.is_file():
            info.clear()
            info["status"] = "invalid"
            errors.append(_error(
                ds, file_name, None, "file", "missing_file",
                f"数据集声明的文件不存在：{file_name}",
            ))
            continue

        records, structure_ok = _read_csv_records(ds, csv_path, file_name, errors, warnings)
        if not structure_ok:
            info.clear()
            info["status"] = "invalid"
            continue

        info["rows"] = len(records)
        records_by_ds[ds] = (records, file_name)
        if not records:
            errors.append(_error(
                ds, file_name, None, None, "empty_dataset",
                f"数据集 {ds} 声明为存在但没有任何有效数据行",
            ))
            continue

        seen_keys = set()
        name_field = _NAME_FIELD[ds]
        for row_num, row in records:
            _validate_row(ds, row_num, row, file_name, manifest_city, errors)
            key = (row[name_field], row["city"])
            if row[name_field] and row["city"]:
                if key in seen_keys:
                    errors.append(_error(
                        ds, file_name, row_num, name_field, "duplicate_key",
                        f"同一数据集内 ({name_field}, city)={key!r} 重复",
                    ))
                else:
                    seen_keys.add(key)

    # 包内引用完整性：仅对 city == manifest.city 且名称非空的行检查。
    attraction_keys = set()
    if "attractions" in records_by_ds:
        for _, row in records_by_ds["attractions"][0]:
            if row["name"] and manifest_city is not None and row["city"] == manifest_city:
                attraction_keys.add((row["name"], row["city"]))

    for ds in ("transport", "crowd_index"):
        if ds not in records_by_ds or manifest_city is None:
            continue
        records, file_name = records_by_ds[ds]
        name_field = _NAME_FIELD[ds]
        for row_num, row in records:
            name = row[name_field]
            if name and row["city"] == manifest_city and (name, row["city"]) not in attraction_keys:
                errors.append(_error(
                    ds, file_name, row_num, name_field, "missing_reference",
                    f"{ds} 引用的 ({name_field}, city)=({name!r}, {row['city']!r}) 不在包内 attractions 中",
                ))

    rank = {"manifest": 0, "attractions": 1, "transport": 2, "crowd_index": 3}
    errors.sort(key=lambda e: (
        rank.get(e["dataset"], 99),
        e["row"] if isinstance(e["row"], int) else 0,
    ))
    report["ok"] = not errors
    return report


# ---------------------------------------------------------------------------
# 城市数据包导入（validate_pack 包级校验 + 事务内目标库引用补查）
# ---------------------------------------------------------------------------

_SAVEPOINT_NAME = "wtt_city_pack_import"
_TRANSPORT_DB_FIELDS = ("district", "level") + _TRANSPORT_TEXT_FIELDS


def _empty_import_counts():
    return {ds: {"inserted": 0, "updated": 0, "unchanged": 0} for ds in DATASET_NAMES}


def _import_summary(ok, city, counts=None, missing_datasets=None, errors=None):
    return {
        "ok": bool(ok),
        "city": city,
        "counts": counts if counts is not None else _empty_import_counts(),
        "missing_datasets": list(missing_datasets or []),
        "errors": list(errors or []),
    }


def _load_import_rows(base_dir, report):
    """在 validate_pack 结构通过后读取 present 数据集，转为 (row_num, typed_row)。"""
    manifest = json.loads((base_dir / "manifest.json").read_bytes().decode("utf-8-sig"))
    datasets_manifest = manifest.get("datasets") or {}
    rows_by_ds = {}
    files_by_ds = {}

    for ds in DATASET_NAMES:
        if report["datasets"].get(ds, {}).get("status") != "present":
            continue
        spec = datasets_manifest.get(ds) or {}
        file_name = spec.get("file") or f"{ds}.csv"
        csv_path = (base_dir / file_name).resolve()
        errors, warnings = [], []
        records, structure_ok = _read_csv_records(ds, csv_path, file_name, errors, warnings)
        if not structure_ok:
            raise ValueError(f"读取 {ds} 数据集失败：{errors}")
        files_by_ds[ds] = file_name

        typed_records = []
        for row_num, raw in records:
            row = dict(raw)
            if ds == "attractions":
                for field in ("lon", "lat", "price_high", "price_low"):
                    row[field] = _to_float(raw[field]) if raw[field] else None
                row["ticket_free"] = int(raw["ticket_free"]) if raw["ticket_free"] else None
            elif ds == "crowd_index":
                row["saturation"] = _to_float(raw["saturation"]) if raw["saturation"] else None
                if raw["ts"] and _DATE_RE.match(raw["ts"]):
                    row["ts"] = f"{raw['ts']}T00:00:00"
            typed_records.append((row_num, row))
        rows_by_ds[ds] = typed_records

    return rows_by_ds, files_by_ds


def _attraction_context(name, city, district, level, address):
    return f"{name}，位于{city}市{district}，等级{level}，地址{address or ''}"


def _upsert_attractions(conn, records, counts):
    bucket = counts["attractions"]
    pack_keys = set()
    select_sql = (
        "SELECT id, level, district, address, lon, lat, ticket_free, price_high, price_low "
        "FROM attractions WHERE name=? AND city=?"
    )
    insert_sql = (
        "INSERT INTO attractions "
        "(name,city,level,district,address,lon,lat,ticket_free,price_high,price_low,context) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)"
    )
    update_sql = (
        "UPDATE attractions SET level=?,district=?,address=?,lon=?,lat=?,ticket_free=?,"
        "price_high=?,price_low=?,context=? WHERE id=?"
    )

    for _, row in records:
        name, city = row["name"], row["city"]
        pack_keys.add((name, city))
        existing = conn.execute(select_sql, (name, city)).fetchone()
        if existing is None:
            address = row["address"] or None
            context = _attraction_context(name, city, row["district"], row["level"], row["address"])
            conn.execute(insert_sql, (
                name, city, row["level"], row["district"], address,
                row["lon"], row["lat"], row["ticket_free"],
                row["price_high"], row["price_low"], context,
            ))
            bucket["inserted"] += 1
            continue

        level = row["level"] or existing["level"]
        district = row["district"] or existing["district"]
        address = row["address"] if row["address"] else existing["address"]
        lon = row["lon"] if row["lon"] is not None else existing["lon"]
        lat = row["lat"] if row["lat"] is not None else existing["lat"]
        ticket_free = row["ticket_free"] if row["ticket_free"] is not None else existing["ticket_free"]
        price_high = row["price_high"] if row["price_high"] is not None else existing["price_high"]
        price_low = row["price_low"] if row["price_low"] is not None else existing["price_low"]
        context = _attraction_context(name, city, district, level, address)

        merged = (level, district, address, lon, lat, ticket_free, price_high, price_low)
        before = tuple(existing[k] for k in (
            "level", "district", "address", "lon", "lat",
            "ticket_free", "price_high", "price_low",
        ))
        if merged != before:
            conn.execute(update_sql, (*merged, context, existing["id"]))
            bucket["updated"] += 1
        else:
            bucket["unchanged"] += 1

    return pack_keys


def _upsert_transport(conn, records, counts):
    bucket = counts["transport"]
    cols_sql = ", ".join(_TRANSPORT_DB_FIELDS)
    select_sql = (
        f"SELECT id, {cols_sql} FROM transport WHERE attraction_name=? AND city=?"
    )
    placeholders = ", ".join("?" for _ in range(2 + len(_TRANSPORT_DB_FIELDS)))
    insert_sql = (
        f"INSERT INTO transport (attraction_name, city, {cols_sql}) "
        f"VALUES ({placeholders})"
    )

    for _, row in records:
        name, city = row["attraction_name"], row["city"]
        existing_rows = conn.execute(select_sql, (name, city)).fetchall()
        if not existing_rows:
            values = [row[field] for field in _TRANSPORT_DB_FIELDS]
            conn.execute(insert_sql, (name, city, *values))
            bucket["inserted"] += 1
            continue

        any_changed = False
        for existing in existing_rows:
            merged = [
                row[field] if row[field] != "" else existing[field]
                for field in _TRANSPORT_DB_FIELDS
            ]
            before = [existing[field] for field in _TRANSPORT_DB_FIELDS]
            if merged != before:
                set_clause = ", ".join(f"{field}=?" for field in _TRANSPORT_DB_FIELDS)
                conn.execute(
                    f"UPDATE transport SET {set_clause} WHERE id=?",
                    (*merged, existing["id"]),
                )
                any_changed = True

        if any_changed:
            bucket["updated"] += 1
        else:
            bucket["unchanged"] += 1


def _upsert_crowd_index(conn, records, counts):
    bucket = counts["crowd_index"]
    for _, row in records:
        name, city = row["name"], row["city"]
        existing = conn.execute(
            "SELECT id, saturation, ts FROM crowd_index WHERE name=? AND city=?",
            (name, city),
        ).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO crowd_index (name,city,saturation,ts) VALUES (?,?,?,?)",
                (name, city, row["saturation"], row["ts"]),
            )
            bucket["inserted"] += 1
            continue

        saturation = row["saturation"] if row["saturation"] is not None else existing["saturation"]
        ts = row["ts"] if row["ts"] else existing["ts"]
        if (saturation, ts) != (existing["saturation"], existing["ts"]):
            conn.execute(
                "UPDATE crowd_index SET saturation=?, ts=? WHERE id=?",
                (saturation, ts, existing["id"]),
            )
            bucket["updated"] += 1
        else:
            bucket["unchanged"] += 1


def _find_db_missing_references(conn, rows_by_ds, files_by_ds, pack_keys):
    """导入事务内补查：本包 attractions（已写入事务）或目标库 attractions 命中即通过。"""
    ref_errors = []
    db_found_cache = set()
    for ds in ("transport", "crowd_index"):
        if ds not in rows_by_ds:
            continue
        name_field = _NAME_FIELD[ds]
        file_name = files_by_ds[ds]
        for row_num, row in rows_by_ds[ds]:
            name, city = row[name_field], row["city"]
            key = (name, city)
            if key in pack_keys or key in db_found_cache:
                continue
            found = conn.execute(
                "SELECT 1 FROM attractions WHERE name=? AND city=? LIMIT 1",
                (name, city),
            ).fetchone()
            if found is not None:
                db_found_cache.add(key)
            else:
                ref_errors.append(_error(
                    ds, file_name, row_num, name_field, "missing_reference",
                    f"{ds} 引用的 ({name_field}, city)=({name!r}, {city!r}) 在包内与目标库 attractions 中均不存在",
                ))
    return ref_errors


def _rollback_savepoint(conn):
    try:
        conn.execute(f"ROLLBACK TO {_SAVEPOINT_NAME}")
    finally:
        try:
            conn.execute(f"RELEASE {_SAVEPOINT_NAME}")
        except Exception:
            pass


def _import_with_savepoint(conn, city, rows_by_ds, files_by_ds, missing_datasets):
    active = {"dataset": "attractions", "file": files_by_ds.get("attractions")}
    conn.execute(f"SAVEPOINT {_SAVEPOINT_NAME}")
    try:
        # 先写 attractions 并统计，再做引用补查，随后写 transport / crowd_index。
        counts = _empty_import_counts()
        pack_keys = set()
        if "attractions" in rows_by_ds:
            pack_keys = _upsert_attractions(conn, rows_by_ds["attractions"], counts)

        active["dataset"], active["file"] = "transport", files_by_ds.get("transport")
        ref_errors = _find_db_missing_references(conn, rows_by_ds, files_by_ds, pack_keys)
        if ref_errors:
            _rollback_savepoint(conn)
            return _import_summary(
                False, city, missing_datasets=missing_datasets, errors=ref_errors,
            )

        if "transport" in rows_by_ds:
            active["dataset"], active["file"] = "transport", files_by_ds["transport"]
            _upsert_transport(conn, rows_by_ds["transport"], counts)

        if "crowd_index" in rows_by_ds:
            active["dataset"], active["file"] = "crowd_index", files_by_ds["crowd_index"]
            _upsert_crowd_index(conn, rows_by_ds["crowd_index"], counts)

        conn.execute(f"RELEASE {_SAVEPOINT_NAME}")
        return _import_summary(
            True, city, counts=counts, missing_datasets=missing_datasets, errors=[],
        )
    except Exception as exc:
        _rollback_savepoint(conn)
        err = _error(
            active["dataset"], active["file"], None, None, "invalid_metadata",
            f"导入失败已回滚: {exc}",
        )
        return _import_summary(
            False, city, missing_datasets=missing_datasets, errors=[err],
        )


def import_pack(pack_dir, conn=None) -> dict:
    """导入城市数据包：包级非引用错误零开库拦截；引用错误在事务内补查目标库后原子写入。"""
    report = validate_pack(pack_dir)
    missing_datasets = [
        ds for ds in DATASET_NAMES
        if report["datasets"].get(ds, {}).get("status") == "missing"
    ]

    fatal_errors = [
        err for err in report["errors"] if err.get("code") != "missing_reference"
    ]
    if fatal_errors or not report["ok"] and not report["errors"]:
        return _import_summary(
            False, report["city"], missing_datasets=missing_datasets,
            errors=report["errors"],
        )

    city = report["city"]
    base_dir = Path(pack_dir).resolve()
    try:
        rows_by_ds, files_by_ds = _load_import_rows(base_dir, report)
        if conn is not None:
            result = _import_with_savepoint(
                conn, city, rows_by_ds, files_by_ds, missing_datasets,
            )
        else:
            with db_module.connect() as own_conn:
                result = _import_with_savepoint(
                    own_conn, city, rows_by_ds, files_by_ds, missing_datasets,
                )
    except Exception as exc:
        result = _import_summary(
            False, city, missing_datasets=missing_datasets,
            errors=[_error(
                "manifest", "manifest.json", None, None, "invalid_metadata",
                f"导入失败已回滚: {exc}",
            )],
        )
    finally:
        cities_svc.invalidate()

    return result


# ---------------------------------------------------------------------------
# 013 US2：无等级普通地点与分层城市资料入口（data-model.md §3）
#
# 景区包 v1 严格校验（validate_pack / import_pack）完全不变；本入口单独校验
# place_kind=ordinary（level 允许为空）与 place_kind=scenic（level 必填 1A–5A），
# 按 (name, city) 组合隔离，source/collected_at 至少填其一且不拿导入时间冒充数据时间。
# ---------------------------------------------------------------------------

PLACE_KINDS = frozenset({"scenic", "ordinary"})
GRANULARITIES = frozenset({"national_coarse", "city_fine"})
INDOOR_OUTDOOR_VALUES = frozenset({"indoor", "outdoor", "unknown"})
ORDINARY_DATASET = "ordinary_places"
ORDINARY_HEADERS = (
    "name", "city", "district", "place_kind", "level", "granularity",
    "lon", "lat", "opening_window", "ticket_info", "indoor_outdoor",
    "source", "collected_at",
)
ORDINARY_REQUIRED_FIELDS = ("name", "city", "place_kind", "granularity")
ORDINARY_OPTIONAL_FIELDS = (
    "lon", "lat", "opening_window", "ticket_info", "indoor_outdoor",
    "source", "collected_at",
)
ORDINARY_SOURCE_FIELDS = ("source", "collected_at")


def _cell(value):
    if value is None:
        return ""
    return value.strip() if isinstance(value, str) else value


def _validate_ordinary_row(row_num, raw, file_name, manifest_city, errors, warnings):
    """校验单条普通地点/分层城市资料，返回规范化行。"""
    row = raw if isinstance(raw, dict) else {}

    def add(code, field, message):
        errors.append(_error(ORDINARY_DATASET, file_name, row_num, field, code, message))

    def text(key):
        return _cell(row.get(key))

    error_count_before = len(errors)
    name, city = text("name"), text("city")
    district = text("district")
    for field, value in (("name", name), ("city", city),
                         ("place_kind", text("place_kind")), ("granularity", text("granularity"))):
        if not value:
            add("missing_field", field, f"必填字段 {field} 不能为空")

    if isinstance(name, str) and len(name) > NAME_MAX_LENGTH:
        add("out_of_range", "name", f"name 长度不能超过 {NAME_MAX_LENGTH} 字")
    if isinstance(city, str) and len(city) > DISTRICT_MAX_LENGTH:
        add("out_of_range", "city", f"city 长度不能超过 {DISTRICT_MAX_LENGTH} 字")
    if isinstance(district, str) and len(district) > DISTRICT_MAX_LENGTH:
        add("out_of_range", "district", f"district 长度不能超过 {DISTRICT_MAX_LENGTH} 字")
    if city and manifest_city is not None and city != manifest_city:
        add("city_mismatch", "city", f"行 city={city!r} 与指定城市 {manifest_city!r} 不一致")

    place_kind = text("place_kind")
    if place_kind and place_kind not in PLACE_KINDS:
        add("invalid_enum", "place_kind", "place_kind 必须是 scenic 或 ordinary")

    granularity = text("granularity")
    if granularity and granularity not in GRANULARITIES:
        add("invalid_enum", "granularity", "granularity 必须是 national_coarse 或 city_fine")

    level = text("level")
    if place_kind == "scenic" and not level:
        add("missing_field", "level", "景区包 scenic 的 level 必填且属 1A–5A")
    if level and level not in LEVELS:
        add("invalid_enum", "level", "level 必须是 1A/2A/3A/4A/5A 之一，普通地点允许为空")

    lon_text, lat_text = text("lon"), text("lat")
    if lon_text and not lat_text:
        add("missing_field", "lat", "lon 填写时 lat 必须成对填写")
    elif lat_text and not lon_text:
        add("missing_field", "lon", "lat 填写时 lon 必须成对填写")

    lon_val = _to_float(lon_text) if lon_text else None
    lat_val = _to_float(lat_text) if lat_text else None
    if lon_text and lon_val is None:
        add("invalid_type", "lon", "lon 必须是有限数值")
    if lat_text and lat_val is None:
        add("invalid_type", "lat", "lat 必须是有限数值")
    if lon_val is not None and not (LON_RANGE[0] <= lon_val <= LON_RANGE[1]):
        add("out_of_range", "lon", f"lon 必须在 [{LON_RANGE[0]:g}, {LON_RANGE[1]:g}] 范围内")
    if lat_val is not None and not (LAT_RANGE[0] <= lat_val <= LAT_RANGE[1]):
        add("out_of_range", "lat", f"lat 必须在 [{LAT_RANGE[0]:g}, {LAT_RANGE[1]:g}] 范围内")

    opening_window, ticket_info = text("opening_window"), text("ticket_info")
    for field, value in (("opening_window", opening_window), ("ticket_info", ticket_info)):
        if value and len(value) > TEXT_MAX_LENGTH:
            add("out_of_range", field, f"{field} 长度不能超过 {TEXT_MAX_LENGTH} 字")

    indoor_outdoor = text("indoor_outdoor")
    if indoor_outdoor and indoor_outdoor not in INDOOR_OUTDOOR_VALUES:
        add("invalid_enum", "indoor_outdoor", "indoor_outdoor 必须是 indoor/outdoor/unknown")

    source, collected_at = text("source"), text("collected_at")
    if not source and not collected_at:
        add("missing_field", "source", "source 与 collected_at 至少填写其一作为时间口径")
        add("missing_field", "collected_at", "source 与 collected_at 至少填写其一作为时间口径")
    if collected_at and not _is_iso_date_or_datetime(collected_at):
        add("invalid_type", "collected_at", "collected_at 必须是合法的 YYYY-MM-DD 或 ISO 8601 日期时间")
    if source and not isinstance(source, str):
        add("invalid_type", "source", "source 必须是字符串")

    missing_fields = [
        field for field in ORDINARY_OPTIONAL_FIELDS if not text(field)
    ]
    for field in missing_fields:
        warnings.append(_error(
            ORDINARY_DATASET, file_name, row_num, field, "warning_missing_field",
            f"可选字段 {field} 缺失，按缺失标注，不虚构数据",
        ))

    normalized = {
        "name": name or None,
        "city": city or None,
        "district": district or None,
        "place_kind": place_kind or None,
        "level": level or None,
        "granularity": granularity or None,
        "lon": lon_val,
        "lat": lat_val,
        "opening_window": opening_window or None,
        "ticket_info": ticket_info or None,
        "indoor_outdoor": indoor_outdoor or None,
        "source": source or None,
        "collected_at": collected_at or None,
        "missing_fields": missing_fields,
    }
    if len(errors) == error_count_before:
        return normalized
    return None


def validate_ordinary_places(records, *, city=None, file_name="ordinary_places.csv") -> dict:
    """离线校验无等级普通地点/分层城市资料（纯函数，零数据库与网络副作用）。"""
    errors, warnings, accepted = [], [], []
    seen_keys = set()
    for row_num, raw in enumerate(records, start=1):
        normalized = _validate_ordinary_row(row_num, raw, file_name, city, errors, warnings)
        if normalized is None:
            continue
        key = (normalized["name"], normalized["city"])
        if key[0] and key[1]:
            if key in seen_keys:
                errors.append(_error(
                    ORDINARY_DATASET, file_name, row_num, "name", "duplicate_key",
                    f"(name, city)={key!r} 重复，跨城同名互不冲突",
                ))
                continue
            seen_keys.add(key)
        accepted.append(normalized)
    errors.sort(key=lambda e: (e["row"] if isinstance(e["row"], int) else 0, e["field"] or ""))
    return {
        "ok": not errors,
        "city": city,
        "rows": len(records),
        "accepted": accepted,
        "errors": errors,
        "warnings": warnings,
    }


def validate_ordinary_places_csv(csv_path, *, city=None) -> dict:
    """校验 UTF-8-SIG CSV 形式的普通地点入口，表头须包含 ORDINARY_HEADERS 全部列。"""
    path = Path(csv_path).resolve()
    errors, warnings = [], []
    records, structure_ok = _read_csv_records(
        ORDINARY_DATASET, path, path.name, errors, warnings,
        expected_headers=ORDINARY_HEADERS,
    )
    if not structure_ok:
        return {
            "ok": False, "city": city, "rows": 0, "accepted": [],
            "errors": errors, "warnings": warnings,
        }
    report = validate_ordinary_places(
        [row for _, row in records], city=city, file_name=path.name,
    )
    # CSV 使用物理行号（表头=1，首数据行=2）
    for err in report["errors"]:
        if isinstance(err["row"], int):
            err["row"] += 1
    for warn in report["warnings"]:
        if isinstance(warn["row"], int):
            warn["row"] += 1
    report["errors"] = errors + report["errors"]
    report["warnings"] = warnings + report["warnings"]
    report["ok"] = not report["errors"]
    return report


def _ordinary_context(row):
    """可读的地点描述，如实标注来源、采集时间与缺失字段，不冒充实时信息。"""
    parts = [f"{row['name']}，位于{row['city']}市，{row['place_kind']}地点"]
    if row["level"]:
        parts.append(f"等级{row['level']}")
    parts.extend([
        f"层级{row['granularity']}",
        f"开放窗口{row['opening_window'] or '缺失'}",
        f"票价{row['ticket_info'] or '缺失'}",
        f"室内外{row['indoor_outdoor'] or '缺失'}",
        f"来源{row['source'] or '暂无来源记录'}",
        f"采集时间{row['collected_at'] or '暂无采集时间'}",
    ])
    return "；".join(parts) + "。"


def _upsert_ordinary_attractions(conn, accepted, counts):
    bucket = counts["attractions"]
    select_sql = (
        "SELECT id, level, district, address, lon, lat, ticket_free, price_high, price_low, context "
        "FROM attractions WHERE name=? AND city=?"
    )
    insert_sql = (
        "INSERT INTO attractions "
        "(name,city,level,district,address,lon,lat,ticket_free,price_high,price_low,context) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)"
    )
    update_sql = "UPDATE attractions SET district=?, context=? WHERE id=?"

    for row in accepted:
        name, city = row["name"], row["city"]
        context = _ordinary_context(row)
        existing = conn.execute(select_sql, (name, city)).fetchone()
        if existing is None:
            conn.execute(insert_sql, (
                name, city, row["level"], row["district"], None,
                row["lon"], row["lat"], None, None, None, context,
            ))
            bucket["inserted"] += 1
            continue
        # 普通地点空等级不得抹掉库内已有的景区等级；其余已有资料保留。
        district = row["district"] or existing["district"]
        if (district, context) != (existing["district"], existing["context"]):
            conn.execute(update_sql, (district, context, existing["id"]))
            bucket["updated"] += 1
        else:
            bucket["unchanged"] += 1


def import_ordinary_places(records, conn=None, *, city=None) -> dict:
    """校验并按 (name, city) 事务写入普通地点/分层城市资料；返回导入摘要。"""
    report = validate_ordinary_places(records, city=city)
    counts = _empty_import_counts()
    if not report["ok"]:
        return _import_summary(False, city, counts=counts, errors=report["errors"])

    def _run(connection):
        connection.execute(f"SAVEPOINT {_SAVEPOINT_NAME}")
        try:
            _upsert_ordinary_attractions(connection, report["accepted"], counts)
            connection.execute(f"RELEASE {_SAVEPOINT_NAME}")
            connection.commit()
        except Exception:
            _rollback_savepoint(connection)
            raise

    try:
        if conn is not None:
            _run(conn)
        else:
            with db_module.connect() as own_conn:
                _run(own_conn)
    except Exception as exc:
        return _import_summary(False, city, counts=counts, errors=[_error(
            ORDINARY_DATASET, None, None, None, "invalid_metadata",
            f"导入失败已回滚: {exc}",
        )])
    finally:
        cities_svc.invalidate()

    return _import_summary(True, city, counts=counts, errors=[])
