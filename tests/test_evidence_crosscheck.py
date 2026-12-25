"""T010：多源证据交叉验证服务测试先行（US2）。

依据 ``specs/007-source-evidence/data-model.md`` §1、§6.1–6.3 与
``contracts/evidence-contracts.md`` K4。

约定：
- 顶层只导入模块对象 ``ev``，测试体内调用 ``ev.cross_check_records`` /
  ``ev.build_cross_checks``，未实现时以 ``AttributeError`` 失败而非收集错误；
- 纯函数 ``records`` 使用 ``query_evidence`` 同形态的 DB dict（主键 ``id``）；
- 服务层测试只用 ``tmp_db`` + ``import_evidence_batch``，绝不触碰 ``data/wtt.db``。
"""
import pytest

from app.services import evidence as ev

CITATION_KEYS = {
    "evidence_id", "source_name", "source_kind", "source_url", "source_ref",
    "evidence_time", "time_basis", "evidence_type", "value", "value_label",
    "summary", "credibility", "is_demo",
}
BLOCK_KEYS = {
    "status", "status_label", "distinct_values", "record_count", "distinct_sources",
}
GROUP_KEYS = {
    "city", "name", "dimension", "dimension_label", "status", "status_label",
    "objective", "subjective", "record_count", "distinct_sources", "demo_only",
    "citations",
}
STATUS_LABELS = {
    "consistent": "来源一致",
    "conflicting": "客观事实冲突",
    "divergent_opinion": "主观观点分歧",
    "single_source": "单一来源",
    "empty": "暂无证据",
}

_AUTO_ID = 1000


def _rec(
    value="free",
    source_name="源A",
    evidence_type="objective",
    is_demo=False,
    evidence_time="2026-10-01",
    eid=None,
    **overrides,
):
    """构造 DB 形态的纯函数输入记录（主键字段名为 ``id``）。"""
    global _AUTO_ID
    _AUTO_ID += 1
    rid = _AUTO_ID if eid is None else eid
    rec = {
        "id": rid,
        "city": "成都",
        "name": "人民公园",
        "dimension": "ticket_free",
        "evidence_type": evidence_type,
        "value": value,
        "summary": f"{source_name} 给出的结论为 {value}",
        "source_kind": "demo" if is_demo else "official",
        "source_name": source_name,
        "source_url": f"https://example.com/evidence/{rid}",
        "source_ref": "",
        "evidence_time": evidence_time,
        "time_basis": "published",
        "credibility": "high",
        "is_demo": is_demo,
    }
    rec.update(overrides)
    return rec


def _item(value="free", source_name="源A", **overrides):
    """构造可通过 US1 校验的 ``EvidenceInput`` dict。"""
    global _AUTO_ID
    _AUTO_ID += 1
    is_demo = overrides.get("is_demo", False)
    item = {
        "city": "成都",
        "name": "人民公园",
        "dimension": "ticket_free",
        "evidence_type": "objective",
        "value": value,
        "summary": f"{source_name} 证据摘要 {value}",
        "source_kind": "demo" if is_demo else "official",
        "source_name": source_name,
        "source_url": f"https://example.com/import/{_AUTO_ID}",
        "source_ref": "",
        "evidence_time": "2026-10-01",
        "time_basis": "published",
        "credibility": "high",
        "is_demo": is_demo,
    }
    item.update(overrides)
    return item


def _import_items(items):
    res = ev.import_evidence_batch({"version": "1.0", "items": items})
    assert res["ok"] is True, f"测试前置导入失败：{res['errors']}"
    assert res["inserted"] == len(items), res
    return res


# ---------------------------------------------------------------------------
# 1. cross_check_records 纯函数
# ---------------------------------------------------------------------------

def test_cross_check_empty_records_returns_full_shape():
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", [])
    assert res["city"] == "成都"
    assert res["name"] == "人民公园"
    assert res["dimension"] == "ticket_free"
    assert res["dimension_label"] == "是否免费"
    assert res["status"] == "empty"
    assert res["status_label"] == "暂无证据"
    assert res["record_count"] == 0
    assert res["distinct_sources"] == 0
    assert res["citations"] == []
    assert res["demo_only"] is False
    assert res["objective"]["status"] == "empty"
    assert res["subjective"]["status"] == "empty"


def test_cross_check_objective_consistent():
    records = [
        _rec("free", source_name="官方甲", eid=11),
        _rec("free", source_name="官方乙", eid=12),
    ]
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", records)
    assert res["status"] == "consistent"
    assert res["status_label"] == "来源一致"
    assert res["objective"]["status"] == "consistent"
    assert res["objective"]["distinct_sources"] == 2
    assert res["objective"]["distinct_values"] == ["free"]
    assert res["subjective"]["status"] == "empty"
    assert res["record_count"] == 2
    assert res["distinct_sources"] == 2
    assert len(res["citations"]) == 2


def test_cross_check_same_source_name_different_urls_is_single_source():
    records = [
        _rec("free", source_name="同一网站", eid=21,
             source_url="https://same.example.com/a"),
        _rec("free", source_name="同一网站", eid=22,
             source_url="https://same.example.com/b"),
    ]
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", records)
    assert res["objective"]["distinct_sources"] == 1
    assert res["objective"]["record_count"] == 2
    assert res["objective"]["status"] == "single_source"
    assert res["status"] == "single_source"
    assert res["status_label"] == "单一来源"
    assert res["distinct_sources"] == 1
    assert len(res["citations"]) == 2


def test_cross_check_objective_conflict_keeps_all_values():
    records = [
        _rec("free", source_name="来源免费方", eid=31),
        _rec("paid", source_name="来源收费方", eid=32),
    ]
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", records)
    assert res["status"] == "conflicting"
    assert res["status_label"] == "客观事实冲突"
    assert res["objective"]["status"] == "conflicting"
    assert res["objective"]["distinct_values"] == ["free", "paid"]
    assert res["record_count"] == 2
    assert len(res["citations"]) == 2
    assert {c["value"] for c in res["citations"]} == {"free", "paid"}
    assert "winner" not in res
    assert "merged_value" not in res


def test_cross_check_subjective_consistent_without_objective():
    records = [
        _rec("positive", source_name="点评甲", evidence_type="subjective"),
        _rec("positive", source_name="点评乙", evidence_type="subjective"),
    ]
    res = ev.cross_check_records("成都", "人民公园", "experience", records)
    assert res["status"] == "consistent"
    assert res["status_label"] == "来源一致"
    assert res["subjective"]["status"] == "consistent"
    assert res["subjective"]["distinct_values"] == ["positive"]
    assert res["objective"]["status"] == "empty"


def test_cross_check_subjective_divergent_without_objective():
    records = [
        _rec("positive", source_name="点评甲", evidence_type="subjective"),
        _rec("negative", source_name="点评乙", evidence_type="subjective"),
    ]
    res = ev.cross_check_records("成都", "人民公园", "experience", records)
    assert res["status"] == "divergent_opinion"
    assert res["status_label"] == "主观观点分歧"
    assert res["subjective"]["status"] == "divergent_opinion"
    assert res["subjective"]["status_label"] == "主观观点分歧"
    assert res["objective"]["status"] == "empty"
    assert {c["value"] for c in res["citations"]} == {"positive", "negative"}


def test_cross_check_objective_consistent_beats_subjective_divergent():
    records = [
        _rec("positive", source_name="机构甲", evidence_type="objective", eid=41),
        _rec("positive", source_name="机构乙", evidence_type="objective", eid=42),
        _rec("positive", source_name="网友甲", evidence_type="subjective", eid=43),
        _rec("negative", source_name="网友乙", evidence_type="subjective", eid=44),
    ]
    res = ev.cross_check_records("成都", "人民公园", "experience", records)
    assert res["status"] == "consistent"
    assert res["status_label"] == "来源一致"
    assert res["objective"]["status"] == "consistent"
    assert res["subjective"]["status"] == "divergent_opinion"
    assert res["record_count"] == 4
    assert len(res["citations"]) == res["record_count"] == 4


def test_cross_check_objective_conflict_beats_subjective_consistent():
    records = [
        _rec("positive", source_name="机构甲", evidence_type="objective"),
        _rec("negative", source_name="机构乙", evidence_type="objective"),
        _rec("positive", source_name="网友甲", evidence_type="subjective"),
        _rec("positive", source_name="网友乙", evidence_type="subjective"),
    ]
    res = ev.cross_check_records("成都", "人民公园", "experience", records)
    assert res["status"] == "conflicting"
    assert res["status_label"] == "客观事实冲突"
    assert res["objective"]["status"] == "conflicting"
    assert res["subjective"]["status"] == "consistent"
    assert len(res["citations"]) == 4


def test_cross_check_objective_single_source_beats_subjective_divergent():
    records = [
        _rec("positive", source_name="机构甲", evidence_type="objective"),
        _rec("positive", source_name="网友甲", evidence_type="subjective"),
        _rec("negative", source_name="网友乙", evidence_type="subjective"),
    ]
    res = ev.cross_check_records("成都", "人民公园", "experience", records)
    assert res["objective"]["status"] == "single_source"
    assert res["subjective"]["status"] == "divergent_opinion"
    assert res["status"] == "single_source"
    assert res["status_label"] == "单一来源"


@pytest.mark.parametrize(
    "records,dimension,expected_status",
    [
        ([], "ticket_free", "empty"),
        ([_rec("free", "源A"), _rec("free", "源B")], "ticket_free", "consistent"),
        ([_rec("free", "源A"), _rec("paid", "源B")], "ticket_free", "conflicting"),
        ([_rec("free", "同一源"), _rec("free", "同一源")], "ticket_free", "single_source"),
        (
            [
                _rec("positive", "网友甲", evidence_type="subjective"),
                _rec("negative", "网友乙", evidence_type="subjective"),
            ],
            "experience",
            "divergent_opinion",
        ),
    ],
)
def test_cross_check_status_and_label_mapping(records, dimension, expected_status):
    res = ev.cross_check_records("成都", "人民公园", dimension, records)
    assert res["status"] == expected_status
    assert res["status_label"] == STATUS_LABELS[expected_status]


def test_cross_check_citations_sort_tiebreak_exact_sequence():
    records = [
        _rec("free", source_name="b", evidence_time="2026-10-05", eid=70),
        _rec("free", source_name="a", evidence_time="2026-10-05", eid=80),
        _rec("free", source_name="b", evidence_time="2026-10-05", eid=20),
        _rec("free", source_name="c", evidence_time="2026-10-06", eid=10),
        _rec("free", source_name="d", evidence_time="2026-09-01", eid=5),
    ]
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", records)
    assert [c["evidence_id"] for c in res["citations"]] == [10, 80, 20, 70, 5]
    assert [c["source_name"] for c in res["citations"]][:3] == ["c", "a", "b"]


@pytest.mark.parametrize(
    "dimension,value,expected_label,expected_dim_label",
    [
        ("ticket_free", "free", "免费", "是否免费"),
        ("level", "4A", "4A", "景区等级"),
        ("crowd", "high", "拥挤", "人流拥挤程度"),
        ("transport", "convenient", "便利", "交通便利度"),
        ("experience", "positive", "好评", "主观体验评价"),
    ],
)
def test_cross_check_source_citation_contract_and_value_label(
    dimension, value, expected_label, expected_dim_label,
):
    rec = _rec(
        value=value,
        dimension=dimension,
        source_name="投影来源",
        evidence_type="objective",
        evidence_time="2026-10-02T08:30:00",
        eid=777,
        summary="投影摘要原文",
        source_kind="manual",
        source_url="https://example.com/detail/777",
        source_ref="人工整理第 7 条",
        time_basis="collected",
        credibility="medium",
        is_demo=False,
    )
    res = ev.cross_check_records("成都", "人民公园", dimension, [rec])
    assert res["dimension_label"] == expected_dim_label
    assert len(res["citations"]) == 1
    c = res["citations"][0]
    assert set(c.keys()) == CITATION_KEYS
    assert c["evidence_id"] == 777
    assert c["source_name"] == "投影来源"
    assert c["source_kind"] == "manual"
    assert c["source_url"] == "https://example.com/detail/777"
    assert c["source_ref"] == "人工整理第 7 条"
    assert c["evidence_time"] == "2026-10-02T08:30:00"
    assert c["time_basis"] == "collected"
    assert c["evidence_type"] == "objective"
    assert c["value"] == value
    assert c["value_label"] == expected_label
    assert c["summary"] == "投影摘要原文"
    assert c["credibility"] == "medium"
    assert type(c["is_demo"]) is bool and c["is_demo"] is False


@pytest.mark.parametrize(
    "flags,expected",
    [
        ([True, True], True),
        ([True, False, True], False),
        ([False, False], False),
        ([], False),
    ],
)
def test_cross_check_demo_only_flag(flags, expected):
    records = [
        _rec("free", source_name=f"演示源{i}", is_demo=flag,
             source_kind="demo" if flag else "official")
        for i, flag in enumerate(flags)
    ]
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", records)
    assert res["demo_only"] is expected
    for c in res["citations"]:
        assert type(c["is_demo"]) is bool


def test_cross_check_distinct_values_sorted_and_block_keys():
    records = [
        _rec("neutral", source_name="源A", evidence_type="objective"),
        _rec("positive", source_name="源A", evidence_type="objective"),
        _rec("mixed", source_name="源B", evidence_type="objective"),
        _rec("positive", source_name="源B", evidence_type="subjective"),
        _rec("positive", source_name="源C", evidence_type="subjective"),
    ]
    res = ev.cross_check_records("成都", "人民公园", "experience", records)
    assert set(res["objective"].keys()) == BLOCK_KEYS
    assert set(res["subjective"].keys()) == BLOCK_KEYS
    assert res["objective"]["distinct_values"] == ["mixed", "neutral", "positive"]
    assert res["objective"]["status"] == "conflicting"
    assert res["objective"]["distinct_sources"] == 2
    assert res["objective"]["record_count"] == 3
    assert res["subjective"]["distinct_values"] == ["positive"]
    assert res["subjective"]["distinct_sources"] == 2
    assert res["subjective"]["record_count"] == 2
    assert res["distinct_sources"] == 3
    assert res["record_count"] == 5
    assert len(res["citations"]) == 5


def test_cross_check_citations_never_truncated():
    records = [
        _rec("free", source_name=f"来源{i:02d}", eid=500 - i,
             evidence_time=f"2026-09-{i + 1:02d}" if i < 30 else "2026-10-01")
        for i in range(30)
    ]
    res = ev.cross_check_records("成都", "人民公园", "ticket_free", records)
    assert res["status"] == "consistent"
    assert res["record_count"] == 30
    assert len(res["citations"]) == 30
    assert {c["evidence_id"] for c in res["citations"]} == {
        r["id"] for r in records
    }


# ---------------------------------------------------------------------------
# 2. build_cross_checks 服务函数（tmp_db + import_evidence_batch）
# ---------------------------------------------------------------------------

def test_build_cross_checks_response_and_group_shape(tmp_db):
    _import_items([
        _item("free", source_name="源A", name="宽窄巷子"),
        _item("free", source_name="源B", name="宽窄巷子"),
        _item("4A", source_name="源C", name="都江堰", dimension="level"),
    ])
    res = ev.build_cross_checks(city="成都", limit=10)
    assert res["ok"] is True
    assert res["filters"] == {
        "city": "成都", "name": None, "dimension": None, "limit": 10,
    }
    assert res["total_groups"] == 2
    assert len(res["groups"]) == 2
    for g in res["groups"]:
        assert GROUP_KEYS <= set(g.keys())
        assert g["city"] == "成都"
        assert g["dimension_label"] == ev.DIMENSIONS[g["dimension"]]["label"]
        assert g["status"] in STATUS_LABELS
        assert g["status_label"] == STATUS_LABELS[g["status"]]
        assert len(g["citations"]) == g["record_count"]
    ticket_group = next(g for g in res["groups"] if g["dimension"] == "ticket_free")
    assert ticket_group["status"] == "consistent"
    assert ticket_group["status_label"] == "来源一致"


def test_build_cross_checks_city_filter_isolates_same_name(tmp_db):
    _import_items([
        _item("free", source_name="成都源A", city="成都", name="人民公园"),
        _item("free", source_name="成都源B", city="成都", name="人民公园"),
        _item("paid", source_name="重庆源A", city="重庆", name="人民公园"),
        _item("paid", source_name="重庆源B", city="重庆", name="人民公园"),
    ])
    res = ev.build_cross_checks(city="成都", name="人民公园")
    assert res["total_groups"] == 1
    assert len(res["groups"]) == 1
    g = res["groups"][0]
    assert g["city"] == "成都"
    assert g["status"] == "consistent"
    assert {c["value"] for c in g["citations"]} == {"free"}
    assert {c["source_name"] for c in g["citations"]} == {"成都源A", "成都源B"}

    res_cq = ev.build_cross_checks(city="重庆", name="人民公园")
    assert res_cq["total_groups"] == 1
    assert res_cq["groups"][0]["status"] == "consistent"
    assert {c["value"] for c in res_cq["groups"][0]["citations"]} == {"paid"}


def test_build_cross_checks_name_filter_exact_match(tmp_db):
    _import_items([
        _item("free", source_name="源A", name="人民公园"),
        _item("paid", source_name="源B", name="人民公园东门"),
        _item("free", source_name="源C", name="人民公园"),
    ])
    res = ev.build_cross_checks(city="成都", name="人民公园")
    assert res["total_groups"] == 1
    assert all(g["name"] == "人民公园" for g in res["groups"])
    assert len(res["groups"][0]["citations"]) == 2


def test_build_cross_checks_dimension_filter_and_group_sorting(tmp_db):
    _import_items([
        _item("high", source_name="源1", city="成都", name="宽窄巷子",
              dimension="crowd"),
        _item("4A", source_name="源2", city="北京", name="颐和园",
              dimension="level"),
        _item("free", source_name="源3", city="成都", name="人民公园",
              dimension="ticket_free"),
        _item("low", source_name="源4", city="成都", name="人民公园",
              dimension="crowd"),
    ])
    res = ev.build_cross_checks()
    keys = [(g["city"], g["name"], g["dimension"]) for g in res["groups"]]
    assert keys == sorted(keys)
    assert keys == [
        ("北京", "颐和园", "level"),
        ("成都", "人民公园", "crowd"),
        ("成都", "人民公园", "ticket_free"),
        ("成都", "宽窄巷子", "crowd"),
    ]

    res_dim = ev.build_cross_checks(dimension="crowd")
    assert res_dim["total_groups"] == 2
    assert all(g["dimension"] == "crowd" for g in res_dim["groups"])
    assert res_dim["filters"]["dimension"] == "crowd"


def test_build_cross_checks_limit_slices_groups_not_total(tmp_db):
    _import_items([
        _item("free", source_name="源A", city="成都", name="丙景点"),
        _item("free", source_name="源B", city="成都", name="甲景点"),
        _item("free", source_name="源C", city="成都", name="乙景点"),
    ])
    res = ev.build_cross_checks(city="成都", limit=2)
    assert res["total_groups"] == 3
    assert len(res["groups"]) == 2
    assert res["filters"]["limit"] == 2
    # 严格按 Python 字符串码位升序：'丙'(U+4E19) < '乙'(U+4E59) < '甲'(U+7532)
    assert [g["name"] for g in res["groups"]] == ["丙景点", "乙景点"]


def test_build_cross_checks_default_filters_and_limit_50(tmp_db):
    _import_items([
        _item("free", source_name=f"源{i}", name=f"景点{i:02d}")
        for i in range(55)
    ])
    res = ev.build_cross_checks()
    assert res["ok"] is True
    assert res["filters"] == {
        "city": None, "name": None, "dimension": None, "limit": 50,
    }
    assert res["total_groups"] == 55
    assert len(res["groups"]) == 50


def test_build_cross_checks_empty_database(tmp_db):
    res = ev.build_cross_checks(city="不存在城市")
    assert res == {
        "ok": True,
        "filters": {
            "city": "不存在城市", "name": None, "dimension": None, "limit": 50,
        },
        "total_groups": 0,
        "groups": [],
    }


def test_build_cross_checks_db_status_labels(tmp_db):
    _import_items([
        _item("free", source_name="源A", name="一致园"),
        _item("free", source_name="源B", name="一致园"),
        _item("free", source_name="源A", name="冲突园"),
        _item("paid", source_name="源B", name="冲突园"),
        _item("positive", source_name="网友A", name="分歧园",
              dimension="experience", evidence_type="subjective"),
        _item("negative", source_name="网友B", name="分歧园",
              dimension="experience", evidence_type="subjective"),
        _item("free", source_name="同一家", name="单源园",
              source_url="https://one.example.com/1"),
        _item("free", source_name="同一家", name="单源园",
              source_url="https://one.example.com/2"),
    ])
    res = ev.build_cross_checks()
    by_name = {g["name"]: g for g in res["groups"]}
    assert by_name["一致园"]["status"] == "consistent"
    assert by_name["一致园"]["status_label"] == "来源一致"
    assert by_name["冲突园"]["status"] == "conflicting"
    assert by_name["冲突园"]["status_label"] == "客观事实冲突"
    assert by_name["分歧园"]["status"] == "divergent_opinion"
    assert by_name["分歧园"]["status_label"] == "主观观点分歧"
    assert by_name["单源园"]["status"] == "single_source"
    assert by_name["单源园"]["status_label"] == "单一来源"
    for g in res["groups"]:
        if g["subjective"]["status"] == "empty":
            assert g["subjective"]["status_label"] == "暂无证据"
        if g["objective"]["status"] == "empty":
            assert g["objective"]["status_label"] == "暂无证据"


def test_build_cross_checks_demo_only_and_is_demo_bool(tmp_db):
    _import_items([
        _item("positive", source_name="演示号甲", dimension="experience",
              evidence_type="subjective",
              is_demo=True, source_kind="demo", source_url="demo://sample/a"),
        _item("positive", source_name="演示号乙", dimension="experience",
              evidence_type="subjective",
              is_demo=True, source_kind="demo", source_url="demo://sample/b"),
        _item("free", source_name="官方源", name="非演示组", is_demo=False),
        _item("free", source_name="演示号丙", name="非演示组",
              is_demo=True, source_kind="demo", source_url="demo://sample/c"),
    ])
    res = ev.build_cross_checks()
    by_name = {g["name"]: g for g in res["groups"]}
    assert by_name["人民公园"]["demo_only"] is True
    assert all(c["is_demo"] is True for c in by_name["人民公园"]["citations"])
    assert all(set(c.keys()) == CITATION_KEYS for c in by_name["人民公园"]["citations"])
    assert by_name["非演示组"]["demo_only"] is False
    assert {type(c["is_demo"]) for c in by_name["非演示组"]["citations"]} == {bool}


def test_build_cross_checks_combined_filters(tmp_db):
    _import_items([
        _item("free", source_name="源A", city="成都", name="青城山", dimension="ticket_free"),
        _item("4A", source_name="源B", city="成都", name="青城山", dimension="level"),
        _item("free", source_name="源C", city="成都", name="青城山后山", dimension="ticket_free"),
        _item("free", source_name="源D", city="重庆", name="青城山", dimension="ticket_free"),
    ])
    res = ev.build_cross_checks(
        city="成都", name="青城山", dimension="ticket_free", limit=3,
    )
    assert res["filters"] == {
        "city": "成都", "name": "青城山", "dimension": "ticket_free", "limit": 3,
    }
    assert res["total_groups"] == 1
    assert len(res["groups"]) == 1
    g = res["groups"][0]
    assert (g["city"], g["name"], g["dimension"]) == ("成都", "青城山", "ticket_free")


def test_build_cross_checks_source_citation_from_db(tmp_db):
    _import_items([
        _item("free", source_name="源乙", evidence_time="2026-10-03", credibility="low"),
        _item("free", source_name="源甲", evidence_time="2026-10-04", credibility="high"),
    ])
    rows = ev.query_evidence(city="成都", name="人民公园", dimension="ticket_free")
    assert len(rows) == 2
    by_id = {r["id"]: r for r in rows}

    res = ev.build_cross_checks(city="成都", name="人民公园", dimension="ticket_free")
    assert res["total_groups"] == 1
    citations = res["groups"][0]["citations"]
    assert len(citations) == 2
    assert [c["source_name"] for c in citations] == ["源甲", "源乙"]
    for c in citations:
        assert set(c.keys()) == CITATION_KEYS
        row = by_id[c["evidence_id"]]
        assert c["source_name"] == row["source_name"]
        assert c["source_kind"] == row["source_kind"]
        assert c["source_url"] == row["source_url"]
        assert c["source_ref"] == row["source_ref"]
        assert c["evidence_time"] == row["evidence_time"]
        assert c["time_basis"] == row["time_basis"]
        assert c["evidence_type"] == row["evidence_type"]
        assert c["value"] == row["value"]
        assert c["value_label"] == "免费"
        assert c["summary"] == row["summary"]
        assert c["credibility"] == row["credibility"]
        assert type(c["is_demo"]) is bool and c["is_demo"] is row["is_demo"]
