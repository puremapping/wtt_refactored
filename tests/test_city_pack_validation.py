"""城市数据包离线校验器 validate_pack 的 TDD 契约测试（纯文件、零 DB）。"""
import csv
import hashlib
import importlib
import json
import sqlite3
from pathlib import Path

import pytest

EXPECTED_HEADERS = {
    "attractions": [
        "name", "city", "district", "level", "address",
        "lon", "lat", "ticket_free", "price_high", "price_low",
    ],
    "transport": [
        "attraction_name", "city", "district", "level", "metro",
        "bus", "highway", "branch_road", "airport", "railway", "town",
    ],
    "crowd_index": ["name", "city", "saturation", "ts"],
}
EXPECTED_ERROR_CODES = {
    "missing_file", "missing_metadata", "invalid_metadata",
    "encoding_error", "missing_header", "empty_dataset",
    "missing_field", "invalid_type", "invalid_enum", "out_of_range",
    "city_mismatch", "duplicate_key", "missing_reference",
}


def _service():
    # 延迟导入：实现前让每个测试独立失败（ModuleNotFoundError），便于 TDD 计数。
    return importlib.import_module("app.services.city_pack")


def _write_csv(path, header, rows, encoding="utf-8-sig"):
    with path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)
    return rows[0], rows[1:]


def _rewrite_rows(path, mutate):
    header, rows = _read_csv(path)
    new_header, new_rows = mutate(header, rows)
    _write_csv(path, new_header or header, new_rows, encoding="utf-8")


def _set_cell(path, row_index, column, value):
    def mutate(header, rows):
        rows[row_index][header.index(column)] = value
        return header, rows
    _rewrite_rows(path, mutate)


def _base_pack(tmp_path, name="pack"):
    pack_dir = tmp_path / name
    pack_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "1.0",
        "city": "成都",
        "datasets": {
            "attractions": {
                "file": "attractions.csv",
                "source": "测试官方文旅平台开放名录",
                "retrieved_at": "2026-10-29",
            },
            "transport": {
                "file": "transport.csv",
                "source": "测试官方交通开放平台",
                "retrieved_at": "2026-10-29T08:30:00",
            },
            "crowd_index": {
                "file": "crowd_index.csv",
                "source": "测试官方客流监测平台",
                "retrieved_at": "2026-10-29",
            },
        },
    }
    (pack_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    _write_csv(
        pack_dir / "attractions.csv",
        EXPECTED_HEADERS["attractions"],
        [
            ["武侯祠", "成都", "武侯区", "4A", "武侯祠大街", "104.05", "30.64", "0", "50", "25"],
            ["杜甫草堂", "成都", "青羊区", "4A", "青华路", "104.02", "30.66", "", "50", "25"],
        ],
    )
    _write_csv(
        pack_dir / "transport.csv",
        EXPECTED_HEADERS["transport"],
        [
            ["武侯祠", "成都", "武侯区", "4A", "地铁3号线", "82路", "二环高架", "武侯祠横街", "双流机场", "成都南站", ""],
            ["杜甫草堂", "成都", "青羊区", "", "地铁4号线", "58路", "", "", "", "", ""],
        ],
    )
    _write_csv(
        pack_dir / "crowd_index.csv",
        EXPECTED_HEADERS["crowd_index"],
        [
            ["武侯祠", "成都", "42.5", "2026-10-29T10:00:00"],
            ["杜甫草堂", "成都", "35", "2026-10-29"],
        ],
    )
    return pack_dir, manifest


def _save_manifest(pack_dir, manifest):
    (pack_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )


def _assert_error(report, code, dataset=None, row=..., field=..., file=...):
    assert report["ok"] is False
    assert report["ok"] is (not report["errors"])
    assert code in {e["code"] for e in report["errors"]}
    assert {e["code"] for e in report["errors"]} <= EXPECTED_ERROR_CODES
    matches = []
    for err in report["errors"]:
        if err["code"] != code:
            continue
        if dataset is not None and err["dataset"] != dataset:
            continue
        if row is not ... and err["row"] != row:
            continue
        if field is not ... and err["field"] != field:
            continue
        if file is not ... and err["file"] != file:
            continue
        matches.append(err)
    assert matches, f"未找到匹配错误 code={code} dataset={dataset} row={row} field={field}: {report['errors']}"
    err = matches[0]
    assert set(err) >= {"dataset", "file", "row", "field", "code", "message"}
    assert err["dataset"] in {"manifest", "attractions", "transport", "crowd_index"}
    assert isinstance(err["message"], str) and err["message"]
    return err


# ---------------------------------------------------------------------------
# 正例与常量
# ---------------------------------------------------------------------------

def test_valid_full_pack_ok(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    report = svc.validate_pack(pack_dir)
    assert report["ok"] is True
    assert report["errors"] == []
    assert report["city"] == "成都"
    assert report["schema_version"] == "1.0"
    assert tuple(report["datasets"]) == ("attractions", "transport", "crowd_index")
    assert report["datasets"]["attractions"]["status"] == "present"
    assert report["datasets"]["attractions"]["rows"] == 2
    assert report["datasets"]["transport"]["rows"] == 2
    assert report["datasets"]["crowd_index"]["rows"] == 2
    assert report["datasets"]["attractions"]["source"]
    assert report["datasets"]["attractions"]["retrieved_at"] == "2026-10-29"


def test_valid_missing_datasets_and_levels_and_date_only_ts(tmp_path):
    svc = _service()
    pack_dir, manifest = _base_pack(tmp_path)
    for ds in ("transport", "crowd_index"):
        manifest["datasets"][ds] = {"missing": True, "reason": "官方开放平台未公开，不采第三方转载"}
    manifest["datasets"]["attractions"]["retrieved_at"] = "2026-10-29T12:00:00+08:00"
    _save_manifest(pack_dir, manifest)
    _rewrite_rows(
        pack_dir / "attractions.csv",
        lambda h, rows: (h, [
            ["景区甲", "成都", "武侯区", "1A", "", "", "", "1", "", ""],
            ["景区乙", "成都", "青羊区", "2A", "", "", "", "0", "", ""],
        ]),
    )
    report = svc.validate_pack(str(pack_dir))
    assert report["ok"] is True, report["errors"]
    assert report["datasets"]["attractions"]["status"] == "present"
    for ds in ("transport", "crowd_index"):
        assert report["datasets"][ds]["status"] == "missing"
        assert report["datasets"][ds]["reason"]


def test_constants():
    svc = _service()
    assert svc.SCHEMA_VERSION == "1.0"
    assert tuple(svc.DATASET_NAMES) == ("attractions", "transport", "crowd_index")
    assert set(svc.LEVELS) == {"1A", "2A", "3A", "4A", "5A"}
    assert set(svc.ERROR_CODES) == EXPECTED_ERROR_CODES
    assert len(svc.ERROR_CODES) == 13
    for ds, header in EXPECTED_HEADERS.items():
        assert list(svc.HEADERS[ds]) == header
        assert list(svc.REQUIRED_COLUMNS[ds]) == header


# ---------------------------------------------------------------------------
# manifest / 路径 / 元数据错误
# ---------------------------------------------------------------------------

def test_missing_pack_dir(tmp_path):
    svc = _service()
    report = svc.validate_pack(tmp_path / "not-exist")
    _assert_error(report, "missing_file", dataset="manifest", file="manifest.json")
    assert report["city"] is None
    assert all(v["status"] == "invalid" for v in report["datasets"].values())


def test_missing_manifest_file(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    (pack_dir / "manifest.json").unlink()
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_file", dataset="manifest", file="manifest.json")


@pytest.mark.parametrize("raw", ["{bad json", "[1, 2, 3]"])
def test_broken_or_non_dict_manifest(tmp_path, raw):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    (pack_dir / "manifest.json").write_text(raw, encoding="utf-8")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "invalid_metadata", dataset="manifest", file="manifest.json")


@pytest.mark.parametrize(
    "mutate,code,field",
    [
        (lambda m: m.update(schema_version="2.0"), "invalid_metadata", "schema_version"),
        (lambda m: m.pop("schema_version"), "missing_metadata", "schema_version"),
        (lambda m: m.pop("city"), "missing_metadata", "city"),
        (lambda m: m.update(city="   "), "invalid_metadata", "city"),
        (lambda m: m.update(city=None), "invalid_metadata", "city"),
        (lambda m: m.pop("datasets"), "missing_metadata", "datasets"),
        (lambda m: m.update(datasets=[]), "invalid_metadata", "datasets"),
        (lambda m: m["datasets"].pop("transport"), "missing_metadata", "datasets.transport"),
        (lambda m: m["datasets"].update(crowd_index=None), "invalid_metadata", "datasets.crowd_index"),
    ],
)
def test_manifest_required_and_type_fields(tmp_path, mutate, code, field):
    svc = _service()
    pack_dir, manifest = _base_pack(tmp_path)
    mutate(manifest)
    _save_manifest(pack_dir, manifest)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, code, dataset="manifest", field=field)


@pytest.mark.parametrize(
    "spec,field",
    [
        ({"file": "transport.csv", "retrieved_at": "2026-10-29"}, "datasets.transport.source"),
        ({"file": "transport.csv", "source": "  ", "retrieved_at": "2026-10-29"}, "datasets.transport.source"),
        ({"file": "transport.csv", "source": "官方来源"}, "datasets.transport.retrieved_at"),
        ({"file": "transport.csv", "source": "官方来源", "retrieved_at": "2026-13-01"}, "datasets.transport.retrieved_at"),
        ({"file": "transport.csv", "source": "官方来源", "retrieved_at": "不是日期"}, "datasets.transport.retrieved_at"),
        ({"file": "transport.csv", "source": "官方来源", "retrieved_at": ""}, "datasets.transport.retrieved_at"),
        ({"file": "", "source": "官方来源", "retrieved_at": "2026-10-29"}, "datasets.transport.file"),
        ({"missing": True, "reason": "官方未公开", "file": "transport.csv"}, "datasets.transport"),
        ({"missing": True}, "datasets.transport.reason"),
        ({"missing": True, "reason": "  "}, "datasets.transport.reason"),
        ({"missing": False, "reason": "官方未公开"}, "datasets.transport.missing"),
        ({"missing": "true", "reason": "官方未公开"}, "datasets.transport.missing"),
        ({"reason": "官方未公开"}, "datasets.transport"),
    ],
)
def test_invalid_dataset_metadata_variants(tmp_path, spec, field):
    svc = _service()
    pack_dir, manifest = _base_pack(tmp_path)
    manifest["datasets"]["transport"] = spec
    _save_manifest(pack_dir, manifest)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "invalid_metadata", dataset="manifest", field=field)
    assert report["datasets"]["transport"]["status"] == "invalid"


@pytest.mark.parametrize("bad_file", ["../outside.csv", "..\\outside.csv", "/abs.csv", "sub/../../outside.csv"])
def test_file_path_traversal_and_absolute_rejected(tmp_path, bad_file):
    svc = _service()
    pack_dir, manifest = _base_pack(tmp_path)
    (tmp_path / "outside.csv").write_text("name\n", encoding="utf-8")
    manifest["datasets"]["transport"]["file"] = bad_file
    _save_manifest(pack_dir, manifest)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "invalid_metadata", dataset="manifest", field="datasets.transport.file")
    assert report["datasets"]["transport"]["status"] == "invalid"


def test_declared_dataset_file_missing(tmp_path):
    svc = _service()
    pack_dir, manifest = _base_pack(tmp_path)
    manifest["datasets"]["transport"]["file"] = "missing_transport.csv"
    _save_manifest(pack_dir, manifest)
    report = svc.validate_pack(pack_dir)
    err = _assert_error(report, "missing_file", dataset="transport", file="missing_transport.csv")
    assert err["row"] is None
    assert report["datasets"]["transport"]["status"] == "invalid"


# ---------------------------------------------------------------------------
# CSV 结构、编码与表头口径
# ---------------------------------------------------------------------------

def test_non_utf8_csv_encoding_error(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    (pack_dir / "crowd_index.csv").write_bytes(b"name,city\n\xff\xfe\xfa\n")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "encoding_error", dataset="crowd_index", file="crowd_index.csv")
    assert report["datasets"]["crowd_index"]["status"] == "invalid"


@pytest.mark.parametrize(
    "ds,missing_col",
    [
        ("attractions", "address"),   # 值可空的列也属于必需 header
        ("attractions", "price_low"),
        ("transport", "metro"),
        ("transport", "town"),
        ("crowd_index", "ts"),
    ],
)
def test_missing_any_declared_header_column(tmp_path, ds, missing_col):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    path = pack_dir / f"{ds}.csv"
    _rewrite_rows(path, lambda h, rows: ([c for c in h if c != missing_col], [
        [v for c, v in zip(h, r) if c != missing_col] for r in rows
    ]))
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_header", dataset=ds, field=missing_col, row=1, file=f"{ds}.csv")
    assert report["datasets"][ds]["status"] == "invalid"


def test_completely_empty_csv_reports_missing_header(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    (pack_dir / "attractions.csv").write_bytes(b"")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_header", dataset="attractions", file="attractions.csv")


def test_extra_column_ignored_with_warning_and_bom_ok(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    path = pack_dir / "attractions.csv"
    _rewrite_rows(path, lambda h, rows: (h + ["extra_col"], [r + ["任意额外值"] for r in rows]))
    # 带 BOM 重写以验证 utf-8-sig 兼容
    raw = path.read_bytes()
    path.write_bytes(b"\xef\xbb\xbf" + raw)
    report = svc.validate_pack(pack_dir)
    assert report["ok"] is True, report["errors"]
    assert len(report["warnings"]) >= 1
    assert any(w["dataset"] == "attractions" for w in report["warnings"])


def test_header_only_and_blank_lines_report_empty_dataset(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    path = pack_dir / "transport.csv"
    path.write_text(",".join(EXPECTED_HEADERS["transport"]) + "\n\n   ,,,,,,,,,,\n", encoding="utf-8")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "empty_dataset", dataset="transport", file="transport.csv")
    assert report["datasets"]["transport"]["rows"] == 0


# ---------------------------------------------------------------------------
# 行级字段规则（全部使用物理行号）
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "ds,column,expected_row",
    [
        ("attractions", "name", 2),
        ("attractions", "district", 3),
        ("attractions", "level", 2),
        ("attractions", "city", 2),
        ("transport", "attraction_name", 2),
        ("crowd_index", "saturation", 2),
        ("crowd_index", "ts", 2),
    ],
)
def test_required_row_fields_missing_field(tmp_path, ds, column, expected_row):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / f"{ds}.csv", expected_row - 2, column, "   ")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_field", dataset=ds, row=expected_row, field=column, file=f"{ds}.csv")


def test_half_coordinate_missing_field(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / "attractions.csv", 0, "lat", "")
    _set_cell(pack_dir / "attractions.csv", 1, "lon", "")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_field", dataset="attractions", row=2, field="lat")
    _assert_error(report, "missing_field", dataset="attractions", row=3, field="lon")


@pytest.mark.parametrize(
    "ds,column,value,row",
    [
        ("attractions", "level", "9A", 2),
        ("attractions", "ticket_free", "2", 3),
        ("attractions", "ticket_free", "0.0", 2),
        ("transport", "level", "9A", 2),
    ],
)
def test_invalid_enum_values(tmp_path, ds, column, value, row):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / f"{ds}.csv", row - 2, column, value)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "invalid_enum", dataset=ds, row=row, field=column)


@pytest.mark.parametrize(
    "ds,column,value",
    [
        ("attractions", "price_high", "abc"),
        ("attractions", "lon", "not-a-number"),
        ("attractions", "price_low", "nan"),
        ("crowd_index", "saturation", "abc"),
        ("crowd_index", "ts", "2026/10/29 10:00"),
        ("crowd_index", "ts", "2026-02-30"),
    ],
)
def test_invalid_type_values(tmp_path, ds, column, value):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / f"{ds}.csv", 0, column, value)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "invalid_type", dataset=ds, row=2, field=column)


@pytest.mark.parametrize(
    "ds,column,value",
    [
        ("crowd_index", "saturation", "120"),
        ("crowd_index", "saturation", "-1"),
        ("attractions", "price_low", "-5"),
        ("attractions", "price_high", "-0.01"),
        ("attractions", "name", "景" * 101),
        ("attractions", "district", "区" * 51),
        ("attractions", "address", "路" * 201),
        ("transport", "district", "区" * 51),
        ("transport", "bus", "线" * 201),
        ("crowd_index", "name", "名" * 101),
    ],
)
def test_out_of_range_numeric_and_lengths(tmp_path, ds, column, value):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / f"{ds}.csv", 0, column, value)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "out_of_range", dataset=ds, row=2, field=column)


@pytest.mark.parametrize(
    "lon,lat,bad_field",
    [
        ("200", "30.6", "lon"),
        ("104.0", "80", "lat"),
        ("30.5", "104.0", "lat"),  # 成都经纬颠倒：lat=104 超出 [18,54]
        ("72.9", "17.9", "lon"),
    ],
)
def test_coordinate_out_of_range_and_swapped(tmp_path, lon, lat, bad_field):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / "attractions.csv", 0, "lon", lon)
    _set_cell(pack_dir / "attractions.csv", 0, "lat", lat)
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "out_of_range", dataset="attractions", row=2, field=bad_field)


def test_coordinate_boundaries_accepted(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / "attractions.csv", 0, "lon", "73")
    _set_cell(pack_dir / "attractions.csv", 0, "lat", "18")
    _set_cell(pack_dir / "attractions.csv", 1, "lon", "135")
    _set_cell(pack_dir / "attractions.csv", 1, "lat", "54")
    assert svc.validate_pack(pack_dir)["ok"] is True


@pytest.mark.parametrize("wrong_city", ["北京市", "重庆"])
def test_city_mismatch_strict_and_no_cascade_reference(tmp_path, wrong_city):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / "transport.csv", 0, "city", wrong_city)
    _set_cell(pack_dir / "transport.csv", 0, "attraction_name", "另一城独有的景点")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "city_mismatch", dataset="transport", row=2, field="city")
    assert not [e for e in report["errors"] if e["code"] == "missing_reference"]


def test_duplicate_key_reports_second_and_later_rows(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    path = pack_dir / "attractions.csv"
    _rewrite_rows(path, lambda h, rows: (h, rows + [list(rows[0]), list(rows[0])]))
    report = svc.validate_pack(pack_dir)
    errs = [e for e in report["errors"] if e["code"] == "duplicate_key"]
    assert [(e["row"], e["field"], e["dataset"]) for e in errs] == [
        (4, "name", "attractions"),
        (5, "name", "attractions"),
    ]
    assert all(e["file"] == "attractions.csv" for e in errs)


def test_missing_reference_transport_and_crowd(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    _set_cell(pack_dir / "transport.csv", 1, "attraction_name", "不存在的景点B")
    _set_cell(pack_dir / "crowd_index.csv", 0, "name", "不存在的景点A")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_reference", dataset="transport", row=3, field="attraction_name", file="transport.csv")
    _assert_error(report, "missing_reference", dataset="crowd_index", row=2, field="name", file="crowd_index.csv")


def test_missing_reference_skips_empty_name_and_runs_despite_other_field_error(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    # 第 2 行名称为空 -> 只报 missing_field，不报 missing_reference
    _set_cell(pack_dir / "crowd_index.csv", 0, "name", "")
    # 第 3 行名称非空、同城，虽然 saturation 非数值仍应做引用检查
    _set_cell(pack_dir / "crowd_index.csv", 1, "name", "包内不存在但名称非空")
    _set_cell(pack_dir / "crowd_index.csv", 1, "saturation", "abc")
    report = svc.validate_pack(pack_dir)
    _assert_error(report, "missing_field", dataset="crowd_index", row=2, field="name")
    _assert_error(report, "missing_reference", dataset="crowd_index", row=3, field="name")
    _assert_error(report, "invalid_type", dataset="crowd_index", row=3, field="saturation")
    assert not [e for e in report["errors"] if e["code"] == "missing_reference" and e["row"] == 2]


def test_single_row_reports_multiple_errors_without_short_circuit(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    path = pack_dir / "attractions.csv"
    _set_cell(path, 0, "district", "")
    _set_cell(path, 0, "level", "9A")
    _set_cell(path, 0, "ticket_free", "2")
    report = svc.validate_pack(pack_dir)
    row2_codes = {(e["field"], e["code"]) for e in report["errors"] if e["row"] == 2}
    assert {("district", "missing_field"), ("level", "invalid_enum"), ("ticket_free", "invalid_enum")} <= row2_codes


def test_physical_row_numbers_skip_blank_lines_and_errors_sorted(tmp_path):
    svc = _service()
    pack_dir, _ = _base_pack(tmp_path)
    attr_path = pack_dir / "attractions.csv"
    header, rows = _read_csv(attr_path)
    # 物理行：1 header，2 正常，3 空行，4 非法 level，5 缺 district
    rows[1][header.index("district")] = ""
    rows[0][header.index("level")] = "9A"
    with attr_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerow(rows[0])
        writer.writerow([""] * len(header))
        writer.writerow(rows[1])
    # transport 第 2 行也有错：验证先按 dataset 顺序再按行号排序
    _set_cell(pack_dir / "transport.csv", 0, "level", "8A")
    report = svc.validate_pack(pack_dir)
    pairs = [(e["dataset"], e["row"]) for e in report["errors"]]
    rank = {"manifest": 0, "attractions": 1, "transport": 2, "crowd_index": 3}
    assert pairs == sorted(pairs, key=lambda p: (rank[p[0]], p[1] or 0))
    assert (("attractions", 2) in [(e["dataset"], e["row"]) for e in report["errors"]])
    assert any(e["dataset"] == "attractions" and e["row"] == 4 and e["field"] == "district" for e in report["errors"])
    assert not any(e["dataset"] == "attractions" and e["row"] == 3 for e in report["errors"])


# ---------------------------------------------------------------------------
# 零副作用、零 DB、零网络与真实库隔离
# ---------------------------------------------------------------------------

def _sha256_map(pack_dir):
    return {
        p.relative_to(pack_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(pack_dir).rglob("*")) if p.is_file()
    }


def test_zero_side_effects_no_db_no_network_and_input_unchanged(tmp_path, tmp_db, monkeypatch):
    svc = _service()
    good_pack, _ = _base_pack(tmp_path, "good")
    bad_pack, _ = _base_pack(tmp_path, "bad")
    _set_cell(bad_pack / "attractions.csv", 0, "level", "9A")

    repo_db = Path(__file__).resolve().parent.parent / "data" / "wtt.db"
    assert not repo_db.exists(), "测试运行前仓库 data/wtt.db 不应存在"
    tmp_db_before = tmp_db.read_bytes() if tmp_db.exists() else None
    good_before = _sha256_map(good_pack)
    bad_before = _sha256_map(bad_pack)

    def forbidden(*args, **kwargs):
        raise AssertionError("validate_pack 禁止打开数据库、联网或调用外部连接")

    monkeypatch.setattr(sqlite3, "connect", forbidden)
    import app.core.db as db_module
    monkeypatch.setattr(db_module, "connect", forbidden)

    good_report = svc.validate_pack(good_pack)
    bad_report = svc.validate_pack(bad_pack)
    assert good_report["ok"] is True
    assert bad_report["ok"] is False

    assert _sha256_map(good_pack) == good_before
    assert _sha256_map(bad_pack) == bad_before
    assert (tmp_db.read_bytes() if tmp_db.exists() else None) == tmp_db_before
    assert not repo_db.exists()
