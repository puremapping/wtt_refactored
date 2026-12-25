"""T005：证据校验 / 导入 / 查询模型测试（US1，TDD 先行）。

约束：
- 顶层不导入 ``app.services.evidence``，统一在测试体内经 ``_svc()`` 延迟导入；
  模块尚未实现时 collect-only 0 error，运行期全部测试 failed。
- 只使用 ``tmp_db`` 临时库与 ``tmp_path`` / 原始 sqlite 连接，绝不触碰仓库 ``data/wtt.db``。
- 断言依据 ``specs/007-source-evidence/data-model.md`` §1–§5 与 contracts K1–K3。
"""
import copy
import importlib
import sqlite3
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_COLUMNS = {
    "id", "city", "name", "dimension", "evidence_type", "value", "summary",
    "source_kind", "source_name", "source_url", "source_ref", "evidence_time",
    "time_basis", "credibility", "is_demo", "created_at", "updated_at",
}


def _svc():
    """延迟导入证据服务模块，保证未实现时收集阶段不报错。"""
    return importlib.import_module("app.services.evidence")


def _item(**overrides):
    item = {
        "city": "成都",
        "name": "人民公园",
        "dimension": "ticket_free",
        "evidence_type": "objective",
        "value": "free",
        "summary": "官方公告免收门票",
        "source_kind": "official",
        "source_name": "测试官方平台",
        "source_url": "https://example.gov.cn/a/1",
        "source_ref": "",
        "evidence_time": "2026-10-29",
        "time_basis": "published",
        "credibility": "high",
        "is_demo": False,
    }
    item.update(overrides)
    return item


def _batch(items):
    return {"version": "1.0", "items": items}


def _errors_with(res, code):
    return [e for e in res["errors"] if e["code"] == code]


def _assert_single_error(res, code, field=None):
    assert res["ok"] is False
    matched = _errors_with(res, code)
    assert matched, f"缺少错误码 {code}: {res['errors']}"
    err = matched[0]
    assert err["index"] == 1
    if field is not None:
        assert err["field"] == field
    for e in res["errors"]:
        assert {"index", "field", "code", "message"} <= set(e.keys())


def _raw_conn(db_file):
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# 1. 正例、五元元数据与持久化查询
# ---------------------------------------------------------------------------

def test_validate_mixed_legal_batch_ok():
    svc = _svc()
    items = [
        _item(source_kind="official", is_demo=False),
        _item(
            source_kind="manual", is_demo=False, name="宽窄巷子",
            source_url="", source_ref="人工走访整理记录 第12条",
            time_basis="collected",
        ),
        _item(
            source_kind="demo", is_demo=True, name="演示公园A",
            source_url="demo://sample/1", source_ref="",
        ),
        _item(
            source_kind="demo", is_demo=True, name="演示公园B",
            source_url="", source_ref="演示样本出处说明",
            dimension="experience", evidence_type="subjective",
            value="mixed", credibility="medium",
            time_basis="effective", evidence_time="2026-10-29T12:00:00",
        ),
        _item(
            name="人民公园", dimension="level", value="4A",
            summary="官方名录评定为 4A 级景区", source_url="https://example.gov.cn/a/2",
            credibility="low",
        ),
    ]
    res = svc.validate_evidence_batch(_batch(items))
    assert res["ok"] is True
    assert res["errors"] == []
    assert res["count"] == len(items)


def test_import_and_query_persist_and_filter(tmp_db):
    svc = _svc()
    items = [
        _item(city="成都", name="人民公园", source_url="https://example.gov.cn/cd/1"),
        _item(
            city="成都", name="人民公园", dimension="level", value="4A",
            source_kind="manual", source_name="人工名录", source_url="",
            source_ref="成都市景区名录整理", is_demo=False, evidence_type="subjective",
        ),
        _item(
            city="成都", name="演示点位", source_kind="demo", is_demo=True,
            source_url="demo://sample/cd2", summary="演示数据摘要",
        ),
    ]
    payload = _batch(items)
    res = svc.import_evidence_batch(payload)
    assert res["ok"] is True
    assert res["errors"] == []
    assert res["count"] == 3
    assert res["inserted"] == 3
    assert res["updated"] == 0
    assert res["unchanged"] == 0
    assert res["inserted"] + res["updated"] + res["unchanged"] == res["count"]

    # 直接新建独立 sqlite 连接打开同一临时库文件，数据仍在（验证真实提交）
    conn = _raw_conn(tmp_db)
    try:
        rows = conn.execute("SELECT * FROM evidence_records ORDER BY id ASC").fetchall()
        assert len(rows) == 3
        assert EVIDENCE_COLUMNS <= set(rows[0].keys())
        assert len(rows[0].keys()) == 17
    finally:
        conn.close()

    all_cd = svc.query_evidence(city="成都")
    assert len(all_cd) == 3
    for rec in all_cd:
        assert EVIDENCE_COLUMNS <= set(rec.keys())
        assert isinstance(rec["is_demo"], bool)
        assert rec["evidence_time"] in {i["evidence_time"] for i in items}
        assert rec["created_at"] and rec["updated_at"]
    demo_flags = {r["name"]: r["is_demo"] for r in all_cd}
    assert demo_flags["演示点位"] is True
    assert demo_flags["人民公园"] is False

    # 精确过滤：city / name / dimension 组合
    by_name = svc.query_evidence(city="成都", name="人民公园")
    assert len(by_name) == 2
    assert all(r["name"] == "人民公园" and r["city"] == "成都" for r in by_name)
    by_dim = svc.query_evidence(city="成都", dimension="level")
    assert len(by_dim) == 1 and by_dim[0]["value"] == "4A"
    assert svc.query_evidence(city="不存在城市") == []


def test_optional_source_url_defaults_to_empty_string(tmp_db):
    svc = _svc()
    item = _item(source_ref="  官方公告第 3 号文  ")
    item.pop("source_url")
    res = svc.import_evidence_batch(_batch([item]))
    assert res["ok"] is True, res
    rows = svc.query_evidence(city="成都")
    assert len(rows) == 1
    assert rows[0]["source_url"] == ""
    assert rows[0]["source_ref"] == "官方公告第 3 号文"


# ---------------------------------------------------------------------------
# 2. 13 个错误码逐一触发与字段规则（db_error 见第 4 节）
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("payload,expected_field", [
    ([_item()], None),                                  # 顶层 list
    ("not-a-dict", None),                               # 顶层非 dict
    (_batch({}), "items"),                              # items 为 dict
    (_batch("abc"), "items"),                           # items 为字符串
])
def test_invalid_payload(payload, expected_field):
    svc = _svc()
    res = svc.validate_evidence_batch(payload)
    assert res["ok"] is False
    matched = _errors_with(res, "invalid_payload")
    assert matched
    assert matched[0]["index"] is None
    assert matched[0]["field"] == expected_field


def _assert_batch_error(res, code, field=None):
    assert res["ok"] is False
    matched = _errors_with(res, code)
    assert matched, f"缺少批次级错误 {code}: {res['errors']}"
    assert matched[0]["index"] is None
    if field is not None:
        assert matched[0]["field"] == field


def test_missing_items_key():
    svc = _svc()
    res = svc.validate_evidence_batch({"version": "1.0"})
    _assert_batch_error(res, "missing_field", "items")


def test_missing_version_key():
    svc = _svc()
    payload = {"items": [_item()]}
    res = svc.validate_evidence_batch(payload)
    _assert_batch_error(res, "missing_field", "version")


@pytest.mark.parametrize("bad_item,field", [
    ({k: v for k, v in _item().items() if k != "city"}, "city"),
    ({k: v for k, v in _item().items() if k != "credibility"}, "credibility"),
    (_item(city="   "), "city"),
    (_item(summary=None), "summary"),
    (_item(summary=""), "summary"),
])
def test_missing_field_on_item(bad_item, field):
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([bad_item]))
    _assert_single_error(res, "missing_field", field)


@pytest.mark.parametrize("kwargs", [
    {"source_url": "", "source_ref": ""},
    {"source_url": "   ", "source_ref": "   "},
    {"source_ref": ""},  # source_url 省略时默认空串，source_ref 也为空
])
def test_source_url_and_ref_both_empty(kwargs):
    svc = _svc()
    item = _item(**kwargs)
    if kwargs == {"source_ref": ""}:
        item.pop("source_url")
    res = svc.validate_evidence_batch(_batch([item]))
    # data-model §2.1 规则 1：两者皆空报 missing_field，field="source_ref"
    _assert_single_error(res, "missing_field", "source_ref")


@pytest.mark.parametrize("version", ["0.9", "2.0", 1.0, ""])
def test_invalid_version(version):
    svc = _svc()
    res = svc.validate_evidence_batch({"version": version, "items": [_item()]})
    _assert_batch_error(res, "invalid_version", "version")


def test_empty_batch():
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([]))
    assert res["count"] == 0
    _assert_batch_error(res, "empty_batch")


def test_batch_too_large_501():
    svc = _svc()
    items = [
        _item(
            source_name=f"来源{i}",
            source_url=f"https://example.gov.cn/u/{i}",
        )
        for i in range(501)
    ]
    res = svc.validate_evidence_batch(_batch(items))
    assert res["count"] == 501
    _assert_batch_error(res, "batch_too_large")
    # 各条 source_name/source_url 不同，不应混入批内重复错误干扰
    assert not _errors_with(res, "duplicate_in_batch")


def test_batch_exactly_500_is_accepted():
    svc = _svc()
    items = [
        _item(source_name=f"来源{i}", source_url=f"https://example.gov.cn/u/{i}")
        for i in range(500)
    ]
    res = svc.validate_evidence_batch(_batch(items))
    assert res["ok"] is True
    assert res["count"] == 500


@pytest.mark.parametrize("kwargs,field", [
    ({"is_demo": 1}, "is_demo"),
    ({"is_demo": 0}, "is_demo"),
    ({"city": 123}, "city"),
    ({"source_url": 12345}, "source_url"),
])
def test_invalid_type(kwargs, field):
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([_item(**kwargs)]))
    _assert_single_error(res, "invalid_type", field)


@pytest.mark.parametrize("kwargs,field", [
    ({"dimension": "foo"}, "dimension"),
    ({"dimension": "ticket_free", "value": "4A"}, "value"),
    ({"credibility": "mid"}, "credibility"),
    ({"evidence_type": "guess"}, "evidence_type"),
    ({"time_basis": "unknown"}, "time_basis"),
])
def test_invalid_enum(kwargs, field):
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([_item(**kwargs)]))
    _assert_single_error(res, "invalid_enum", field)


def test_invalid_source_kind_skips_demo_consistency():
    """data-model §2.1 规则 3：source_kind 非法时跳过 inconsistent_demo_flag。"""
    svc = _svc()
    res = svc.validate_evidence_batch(
        _batch([_item(source_kind="weird_kind", is_demo=False)])
    )
    _assert_single_error(res, "invalid_enum", "source_kind")
    assert not _errors_with(res, "inconsistent_demo_flag")


@pytest.mark.parametrize("kwargs,field", [
    ({"summary": "摘" * 201}, "summary"),
    ({"city": "城" * 31}, "city"),
    ({"name": "名" * 101}, "name"),
    ({"source_ref": "r" * 201, "source_url": ""}, "source_ref"),
])
def test_out_of_range(kwargs, field):
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([_item(**kwargs)]))
    _assert_single_error(res, "out_of_range", field)


def test_exact_max_lengths_are_valid():
    svc = _svc()
    res = svc.validate_evidence_batch(
        _batch([_item(summary="摘" * 200, name="名" * 100, city="成" * 30)])
    )
    assert res["ok"] is True


@pytest.mark.parametrize("bad_time", ["昨天", "2026-13-40", "2026/10/29"])
def test_invalid_time(bad_time):
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([_item(evidence_time=bad_time)]))
    _assert_single_error(res, "invalid_time", "evidence_time")


@pytest.mark.parametrize("kwargs", [
    {"source_url": "javascript:alert(1)"},
    {"source_url": "data:text/html,x"},
    {"source_url": "https://a b.com"},
    {"source_url": "file:///etc/passwd"},
    {"source_url": "demo://abc"},  # 非 demo 来源不允许 demo://
    {"source_url": "demo://", "source_kind": "demo", "is_demo": True},  # 纯前缀
])
def test_invalid_url(kwargs):
    svc = _svc()
    item = _item(**kwargs)
    if item["source_url"] == "demo://":
        item["source_ref"] = "补充出处"
    res = svc.validate_evidence_batch(_batch([item]))
    _assert_single_error(res, "invalid_url", "source_url")


@pytest.mark.parametrize("kwargs", [
    {"source_kind": "official", "is_demo": True},
    {"source_kind": "demo", "is_demo": False, "source_url": "https://example.com/d"},
])
def test_inconsistent_demo_flag(kwargs):
    svc = _svc()
    res = svc.validate_evidence_batch(_batch([_item(**kwargs)]))
    _assert_single_error(res, "inconsistent_demo_flag")
    err = _errors_with(res, "inconsistent_demo_flag")[0]
    assert err["field"] in ("is_demo", "source_kind")


def test_duplicate_in_batch_normalized_key():
    svc = _svc()
    # 仅首尾空格差异，规范化唯一键相同 → 第二条 index==2 报 duplicate_in_batch
    first = _item(city="成都", name="人民公园")
    second = _item(city="  成都 ", name="人民公园  ", summary="另一条摘要")
    res = svc.validate_evidence_batch(_batch([first, second]))
    assert res["ok"] is False
    dup = _errors_with(res, "duplicate_in_batch")
    assert dup and dup[0]["index"] == 2
    assert all(e["index"] != 1 or e["code"] != "duplicate_in_batch" for e in res["errors"])

    # 完全相同的第三、四条中只报后出现的
    third = _item(source_url="https://example.gov.cn/other")
    fourth = _item(source_url="https://example.gov.cn/other")
    res2 = svc.validate_evidence_batch(_batch([third, fourth]))
    dup2 = _errors_with(res2, "duplicate_in_batch")
    assert [e["index"] for e in dup2] == [2]


def test_same_source_name_different_url_not_duplicate():
    svc = _svc()
    a = _item(source_name="同一来源", source_url="https://example.gov.cn/a")
    b = _item(source_name="同一来源", source_url="https://example.gov.cn/b")
    res = svc.validate_evidence_batch(_batch([a, b]))
    assert res["ok"] is True
    assert not _errors_with(res, "duplicate_in_batch")


def test_multiple_errors_not_short_circuited_and_sorted():
    svc = _svc()
    # 第 1 条：summary 为空（missing_field）且 dimension=level 配非法 value（invalid_enum）
    bad1 = _item(summary="", dimension="level", value="9A")
    # 第 2 条：credibility 非法
    bad2 = _item(credibility="bad", source_url="https://example.gov.cn/2")
    res = svc.validate_evidence_batch(_batch([bad1, bad2]))
    assert res["ok"] is False
    codes_at_1 = {e["code"] for e in res["errors"] if e["index"] == 1}
    assert "missing_field" in codes_at_1
    assert "invalid_enum" in codes_at_1
    assert any(e["code"] == "missing_field" and e["field"] == "summary"
               for e in res["errors"] if e["index"] == 1)
    assert any(e["index"] == 2 and e["code"] == "invalid_enum"
               for e in res["errors"])
    indices = [e["index"] for e in res["errors"]]
    assert indices == sorted(indices)


# ---------------------------------------------------------------------------
# 3. 校验失败零开库零写入、输入不被修改
# ---------------------------------------------------------------------------

def test_import_invalid_batch_never_connects_and_keeps_payload(tmp_db, monkeypatch):
    import app.core.db as db_module

    svc = _svc()
    payload = _batch([_item(credibility="mid"), _item(city=123)])
    snapshot = copy.deepcopy(payload)
    opened = []

    def forbidden_connect(*args, **kwargs):
        opened.append(1)
        raise RuntimeError("connect should never be called on invalid payload")

    monkeypatch.setattr(db_module, "connect", forbidden_connect)

    # 纯校验也不碰 DB、不改输入
    vres = svc.validate_evidence_batch(payload)
    assert vres["ok"] is False
    assert vres["count"] == 2

    # 坏包导入不抛 RuntimeError、返回 ok=False 且不调用 connect
    res = svc.import_evidence_batch(payload)
    assert res["ok"] is False
    assert res["errors"]
    assert res["inserted"] == 0
    assert res["updated"] == 0
    assert res["unchanged"] == 0
    assert opened == []
    assert payload == snapshot

    # 直接绕过 db.connect 打开临时库文件，确认零写入
    conn = _raw_conn(tmp_db)
    try:
        n = conn.execute("SELECT COUNT(*) FROM evidence_records").fetchone()[0]
        assert n == 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 4. upsert、幂等、保留 id/created_at 与异常回滚
# ---------------------------------------------------------------------------

def test_import_idempotent_and_upsert_preserves_id_created_at(tmp_db):
    svc = _svc()
    items = [
        _item(source_url="https://example.gov.cn/cd/1", value="free", summary="免收门票"),
        _item(
            name="杜甫草堂", source_url="https://example.gov.cn/cd/2",
            value="paid", summary="需要购票",
        ),
    ]
    first = svc.import_evidence_batch(_batch(items))
    assert first["ok"] is True and first["inserted"] == 2

    conn = _raw_conn(tmp_db)
    try:
        before_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM evidence_records ORDER BY id ASC").fetchall()]
    finally:
        conn.close()
    assert len(before_rows) == 2

    # 第二次完全相同导入 → 全 unchanged，行数与 updated_at 均不变
    second = svc.import_evidence_batch(_batch(copy.deepcopy(items)))
    assert second["ok"] is True
    assert second["inserted"] == 0
    assert second["updated"] == 0
    assert second["unchanged"] == 2
    assert second["inserted"] + second["updated"] + second["unchanged"] == 2

    conn = _raw_conn(tmp_db)
    try:
        mid_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM evidence_records ORDER BY id ASC").fetchall()]
    finally:
        conn.close()
    assert len(mid_rows) == 2
    assert [r["updated_at"] for r in mid_rows] == [r["updated_at"] for r in before_rows]

    # 同唯一键改 value（free→paid）与 summary → updated=1，保留 id 与 created_at
    changed = copy.deepcopy(items)
    changed[0]["value"] = "paid"
    changed[0]["summary"] = "政策调整改为收费"
    third = svc.import_evidence_batch(_batch(changed))
    assert third["ok"] is True
    assert third["updated"] == 1
    assert third["inserted"] == 0
    assert third["unchanged"] == 1

    conn = _raw_conn(tmp_db)
    try:
        after_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM evidence_records ORDER BY id ASC").fetchall()]
    finally:
        conn.close()
    assert len(after_rows) == 2
    assert after_rows[0]["id"] == before_rows[0]["id"]
    assert after_rows[0]["created_at"] == before_rows[0]["created_at"]
    assert after_rows[0]["value"] == "paid"
    assert after_rows[0]["summary"] == "政策调整改为收费"
    assert after_rows[1] == before_rows[1]


def test_db_error_trigger_rolls_back_whole_batch(tmp_db):
    svc = _svc()
    conn = _raw_conn(tmp_db)
    try:
        conn.execute(
            "CREATE TRIGGER fail_ev BEFORE INSERT ON evidence_records "
            "WHEN NEW.name='坏条目' BEGIN SELECT RAISE(ABORT,'boom'); END"
        )
        conn.commit()
    finally:
        conn.close()

    items = [
        _item(name="正常条目", source_url="https://example.gov.cn/ok/1"),
        _item(name="坏条目", source_url="https://example.gov.cn/bad/2"),
    ]
    # 返回 ok=False 且不向外抛 sqlite 异常
    res = svc.import_evidence_batch(_batch(items))
    assert res["ok"] is False
    assert _errors_with(res, "db_error")
    assert res["inserted"] == 0
    assert res["updated"] == 0
    assert res["unchanged"] == 0

    conn = _raw_conn(tmp_db)
    try:
        n = conn.execute("SELECT COUNT(*) FROM evidence_records").fetchone()[0]
        names = [r[0] for r in conn.execute("SELECT name FROM evidence_records").fetchall()]
    finally:
        conn.close()
    assert n == 0
    assert "正常条目" not in names


# ---------------------------------------------------------------------------
# 5. 跨城市隔离、不扩城市边界、不碰真实 data/wtt.db
# ---------------------------------------------------------------------------

def test_cross_city_isolation_and_city_boundaries(tmp_db):
    from app.services import cities

    svc = _svc()
    # 预置 attractions 数据，检验导入证据不触碰其他表
    conn = _raw_conn(tmp_db)
    try:
        conn.execute(
            "INSERT INTO attractions (name, city, level, ticket_free) VALUES (?,?,?,?)",
            ("故宫博物院", "北京", "5A", 0),
        )
        conn.commit()
        attr_before = conn.execute("SELECT COUNT(*) FROM attractions").fetchone()[0]
    finally:
        conn.close()
    cities.invalidate()
    cities_before = set(cities.city_names())

    items = [
        _item(city="成都", name="人民公园", source_url="https://example.gov.cn/cd/rm"),
        _item(city="北京", name="人民公园", source_url="https://example.gov.cn/bj/rm"),
    ]
    res = svc.import_evidence_batch(_batch(items))
    assert res["ok"] is True and res["inserted"] == 2

    cd_rows = svc.query_evidence(city="成都")
    bj_rows = svc.query_evidence(city="北京")
    assert len(cd_rows) == 1 and all(r["city"] == "成都" for r in cd_rows)
    assert len(bj_rows) == 1 and all(r["city"] == "北京" for r in bj_rows)
    assert cd_rows[0]["source_url"] != bj_rows[0]["source_url"]

    # 证据导入不代表城市加入官方景区数据边界，也不改 attractions 或 cities 缓存
    cities.invalidate()
    assert set(cities.city_names()) == cities_before
    conn = _raw_conn(tmp_db)
    try:
        attr_after = conn.execute("SELECT COUNT(*) FROM attractions").fetchone()[0]
    finally:
        conn.close()
    assert attr_after == attr_before

    # 仓库真实库文件绝不出现
    assert not (REPO_ROOT / "data" / "wtt.db").exists()
