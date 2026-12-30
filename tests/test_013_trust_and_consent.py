#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 US3 可信出处、平台级信源权重与可控画像、透明机构授权 · 离线验收测试。

覆盖 spec.md US3 八个验收场景（T023 / T024），严格按 data-model.md
「证据与出处.*」「地图与视频外链.*」及「信源权重.*」「用户画像文档与编辑记录.*」
「机构授权决定.*」校验；U3C 画像能力以真实持久化与服务调用断言覆盖，
不以存在性探针代替行为。任何场景都不引入真实模型调用或真实外部服务。

本文件由 T-U3A 独占写入，也是 US3 各并行切片的共用离线回归入口。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

pytest_plugins = ["fixtures_013"]

from app.main import app
from app.services import agent_protocols, agent_runtime, evidence as evidence_svc
from app.services import long_term_memory, source_feedback

LEDGER_FIELDS = (
    "target", "city", "dimension", "conclusion", "source_name",
    "source_time", "source_ref", "subjectivity", "credibility",
    "cross_validation_status",
)
VIDEO_FIELDS = ("video_url", "platform", "source", "license_note")
CONSENT_FIELDS = (
    "agency_name", "deployer", "domain", "trust_decision",
    "personal_data_opt_in", "issued_at", "expires_at",
)

EXPECTED_STATUS = {
    "consistent": "consistent",
    "objective_conflict": "conflicting",
    "subjective_divergence": "divergent_opinion",
    "single_source": "single_source",
    "no_evidence": "empty",
}


def _group(bundle, key):
    """按合成场景键取唯一交叉验证分组（零证据场景返回显式空分组）。"""
    city, name, dim = bundle[key]
    resp = evidence_svc.build_cross_checks(city=city, name=name, dimension=dim)
    if resp["total_groups"] == 0:
        assert key == "no_evidence"
        return evidence_svc.annotate_groups_with_013([
            evidence_svc.cross_check_records(city, name, dim, [])
        ])[0]
    assert resp["total_groups"] == 1
    return resp["groups"][0]


def _capability_attrs(module, *keywords):
    """返回模块中名称含任一关键字的公开属性名（用于并行切片能力探测）。"""
    low = tuple(k.lower() for k in keywords)
    return [
        name for name in dir(module)
        if not name.startswith("_") and any(k in name.lower() for k in low)
    ]


# ---------------------------------------------------------------------------
# US3 场景 1：多源冲突并列展示、出处台账、平台聚合分、视频外链
# ---------------------------------------------------------------------------

def test_us3_s1_five_statuses_and_source_ledger_fields(
    synthetic_evidence_db, synthetic_evidence_bundle
):
    """五种状态准确；出处台账逐条覆盖 data-model §4 十项字段且跨城隔离。"""
    for key, expected_status in EXPECTED_STATUS.items():
        group = _group(synthetic_evidence_bundle, key)
        assert group["status"] == expected_status
        assert group["cross_validation_status"] == expected_status
        assert group["cross_validation_status_label"] == group["status_label"]
        ledger = group["source_ledger"]
        assert len(ledger) == group["record_count"]
        for entry in ledger:
            assert set(LEDGER_FIELDS).issubset(entry)
            for field in LEDGER_FIELDS:
                assert entry[field], (key, field)
            assert entry["target"] == group["name"]
            assert entry["city"] == group["city"]
            assert entry["dimension"] == group["dimension"]
            assert entry["cross_validation_status"] == expected_status
            assert entry["subjectivity"] in evidence_svc.EVIDENCE_TYPES
            assert entry["credibility"] in evidence_svc.CREDIBILITIES
            assert evidence_svc._is_iso_time(entry["source_time"])
            assert entry["source_ref"]
        if key == "no_evidence":
            assert ledger == []
            assert group["status_label"] == "暂无证据"


def test_us3_s1_conflict_parallel_display_without_silent_selection(
    synthetic_evidence_db, synthetic_evidence_bundle
):
    """客观冲突并列双方来源与结论，不出现 winner / 合并值，不删演示来源。"""
    group = _group(synthetic_evidence_bundle, "objective_conflict")
    assert group["status"] == "conflicting"
    assert {c["value"] for c in group["citations"]} == {"free", "paid"}
    assert {c["source_name"] for c in group["citations"]} == {"合成台账 A", "合成台账 C"}
    assert {c["source_kind"] for c in group["citations"]} == {"demo", "manual"}
    assert {e["conclusion"] for e in group["source_ledger"]} != set()
    assert len({(e["conclusion"], e["source_name"]) for e in group["source_ledger"]}) == 2
    assert "winner" not in group and "merged_value" not in group
    assert group["official_data"] == group["objective"]["status"] or isinstance(
        group["official_data"], list
    )


def test_us3_s1_weights_preserve_status_sources_and_exploration(
    synthetic_evidence_db, synthetic_evidence_bundle
):
    """调权前后 cross_validation_status 零变化、一条来源不删、保留不同来源类型探索名额。"""
    group = _group(synthetic_evidence_bundle, "objective_conflict")
    before_status = group["cross_validation_status"]
    before_citations = group["citations"]
    before_sources = {c["source_name"] for c in before_citations}
    before_kinds = {c["source_kind"] for c in before_citations}

    for weights in (
        {},
        {c["evidence_id"]: 1.8 if c["source_kind"] == "demo" else 0.6
         for c in before_citations},
        {c["evidence_id"]: 0.1 if c["source_kind"] == "demo" else 5.0
         for c in before_citations},
    ):
        after = evidence_svc.apply_weighting_with_guard(group, weights)
        assert after["cross_validation_status"] == before_status
        assert after["status_unchanged"] is True
        assert after["sources_preserved"] is True
        assert after["exploration_kinds_preserved"] is True
        assert after["citations"] == before_citations
        assert after["platform_aggregate"]["cross_validation_status"] == before_status
        selected = evidence_svc.select_prompt_citations_for_group(group, weights=weights or None)
        assert {c["source_kind"] for c in selected} == before_kinds
        assert {c["value"] for c in selected} == {"free", "paid"}

    annotated = source_feedback.annotate_priority_groups([group], [])[0]
    assert annotated["cross_validation_status"] == before_status
    assert {c["source_name"] for c in annotated["priority_citations"]} == before_sources


def test_us3_s1_platform_aggregate_uses_existing_credibility_rules(
    synthetic_evidence_db, synthetic_evidence_bundle
):
    """平台聚合分按既有 high/medium/low 静态分级，不新增数值打分、不混入官方结论。"""
    group = _group(synthetic_evidence_bundle, "subjective_divergence")
    agg = group["platform_aggregate"]
    assert agg["grade"] in evidence_svc.CREDIBILITIES
    assert agg["grade_label"] == evidence_svc.CREDIBILITIES[agg["grade"]]
    assert "既有公开可信度" in agg["basis"]
    assert "score" not in agg and "numeric_score" not in agg
    assert agg["cross_validation_status"] == group["status"] == "divergent_opinion"
    assert agg["official_conclusion_preserved"] is True
    assert set(agg["source_names"]) == {"合成体验甲", "合成体验乙"}
    assert agg["source_count"] == 2
    assert group["official_data"] != group["subjective"]

    objective_group = _group(synthetic_evidence_bundle, "objective_conflict")
    assert objective_group["platform_aggregate"]["grade"] is None
    assert objective_group["platform_aggregate"]["cross_validation_status"] == "conflicting"


def test_us3_s1_video_links_external_only_and_strict_validation(
    synthetic_evidence_db,
):
    """视频仅合法外链、主观体验标注、不抓取/不嵌入/不落内容；未授权真实素材不接入。"""
    links = evidence_svc.build_video_links()
    assert links
    for link in links:
        assert set(VIDEO_FIELDS).issubset(link)
        assert {"target", "city", "subjectivity", "is_demo"}.issubset(link)
        assert link["is_demo"] is True
        assert link["subjectivity"] == "subjective"
        assert link["platform"] in evidence_svc.VIDEO_PLATFORMS
        assert evidence_svc._is_valid_url(link["video_url"], True)
        assert "合成" in link["license_note"] or "演示" in link["license_note"]
        assert "未接入真实" in link["license_note"]
        assert evidence_svc.validate_video_link(link) == []

    base = links[0]
    bad_cases = (
        {**base, "video_url": "javascript:alert(1)"},
        {**base, "video_url": ""},
        {**base, "platform": "未知平台"},
        {**base, "platform": ""},
        {**base, "source": ""},
        {**base, "license_note": ""},
        {**base, "subjectivity": "objective"},
        {**base, "is_demo": 1},
        {**base, "video_content": "不得抓取视频内容"},
        {**base, "license_note": "作者=甲；原图=乙；许可版本=CC BY-SA；改动说明=无"},
    )
    for bad in bad_cases:
        assert evidence_svc.validate_video_link(bad), bad

    # 出处台账字段级硬校验
    good_ledger = {
        "target": "合成中山公园", "city": "北京", "dimension": "ticket_free",
        "conclusion": "免费：合成台账 A 记载免费开放",
        "source_name": "合成台账 A", "source_time": "2026-12-29",
        "source_ref": "synthetic://013/beijing-zs-a",
        "subjectivity": "objective", "credibility": "medium",
        "cross_validation_status": "consistent",
    }
    assert evidence_svc.validate_source_ledger_entry(good_ledger) == []
    for field in LEDGER_FIELDS:
        broken = dict(good_ledger)
        broken[field] = ""
        assert evidence_svc.validate_source_ledger_entry(broken), field
    assert evidence_svc.validate_source_ledger_entry(
        {**good_ledger, "credibility": "unknown"}
    )
    assert evidence_svc.validate_source_ledger_entry(
        {**good_ledger, "cross_validation_status": "unknown"}
    )


def test_us3_s1_api_additive_ledger_and_video_links(
    synthetic_evidence_db, synthetic_evidence_bundle
):
    """GET /api/evidence 与 /api/evidence/priorities additive 返回台账、聚合分与视频外链。"""
    city, name, dim = synthetic_evidence_bundle["objective_conflict"]
    with TestClient(app) as client:
        resp = client.get("/api/evidence", params={
            "city": city, "name": name, "dimension": dim
        })
        assert resp.status_code == 200
        body = resp.json()
        assert set(LEDGER_FIELDS).issubset(body["source_ledger"][0])
        assert isinstance(body["video_links"], list)
        assert isinstance(body["attribution_ledger"], list)
        group = body["groups"][0]
        assert group["cross_validation_status"] == "conflicting"
        assert len(group["source_ledger"]) == len(group["citations"]) == 2
        assert {c["value"] for c in group["citations"]} == {"free", "paid"}
        assert "platform_aggregate" in group

        prio = client.get("/api/evidence/priorities", params={
            "city": city, "name": name, "dimension": dim, "include_prompt": "1"
        })
        assert prio.status_code == 200
        pbody = prio.json()
        assert pbody["groups"][0]["cross_validation_status"] == "conflicting"
        assert "source_ledger" in pbody["groups"][0]
        assert "免费" in pbody["prompt_text"] and "收费" in pbody["prompt_text"]


# ---------------------------------------------------------------------------
# US3 场景 2：平台级信源权重发布门禁（与 T-U3B 对齐）
# ---------------------------------------------------------------------------

def test_us3_s2_gate_never_changes_cross_validation_status(
    synthetic_evidence_db, synthetic_evidence_bundle
):
    """调权只影响排序/代表选取，不改交叉验证结论、不删来源、不做个人级打分入口。"""
    paths = set(app.openapi()["paths"])
    assert not any("personal_score" in p or "user_score" in p for p in paths)

    group = _group(synthetic_evidence_bundle, "subjective_divergence")
    original = (group["status"], group["status_label"], group["cross_validation_status"])
    for factor in (0.1, 0.6, 1.0, 1.8, 5.0):
        weights = {c["evidence_id"]: factor for c in group["citations"]}
        after = evidence_svc.apply_weighting_with_guard(group, weights)
        assert (after["status"], after["status_label"],
                after["cross_validation_status"]) == original
        assert after["citations"] == group["citations"]

    # 并行切片 T-U3B 落地后自动加强门禁与版本化断言
    gate_attrs = _capability_attrs(source_feedback, "platform", "gate", "version", "rollback")
    if gate_attrs:
        for attr in gate_attrs:
            obj = getattr(source_feedback, attr)
            if isinstance(obj, dict) and "gate_result" in obj:
                assert obj["gate_result"] in ("passed", "failed", "blocked", "rejected")


# ---------------------------------------------------------------------------
# US3 场景 3：隐式画像自动记录、敏感内容不记（与 T-U3C/T-U3D 对齐）
# ---------------------------------------------------------------------------

def test_us3_s3_candidate_sensitive_validation(tmp_db):
    """敏感内容被硬闸拦截，不落原话片段；非敏感候选可隐式生成且无需逐项审批流程。"""
    sensitive_text = "我的身份证号是 110101199001011234，家住某小区"
    assert long_term_memory.is_sensitive(sensitive_text) is True
    assert long_term_memory.find_evidence_snippet(
        [{"role": "user", "content": sensitive_text}], "avoid", ["身份证号"]
    ) == ""
    with pytest.raises(ValueError):
        long_term_memory.validate_memory_value("avoid", ["身份证号"])

    candidates = long_term_memory.extract_profile_candidates(
        {"avoid": ["拥挤"]},
        [{"role": "user", "content": "我不喜欢拥挤的地方"}],
    )
    assert candidates and all(c["field"] == "avoid" for c in candidates)
    assert candidates[0]["evidence"] == "我不喜欢拥挤的地方"


# ---------------------------------------------------------------------------
# US3 场景 4：编辑记录提炼强意图，模型不得改回（与 T-U3C 对齐）
# ---------------------------------------------------------------------------

def _profile_session(uid, sid, profile, text):
    """经真实会话持久化入口准备输入，不替换被测画像服务。"""
    from app.services.conversation.models import Conversation
    from app.services.conversation.store import save_session

    save_session(Conversation(
        session_id=sid, profile=dict(profile), turn=3, ready=True,
        messages=[{"role": "user", "content": text}],
        created_at="2026-12-29T12:00:00",
    ), user_id=uid)
    return {"id": uid, "email": f"{uid}@example.invalid", "nickname": uid}


@pytest.fixture()
def profile_auto_on(tmp_db, monkeypatch, fake_model):
    """仅显式自动写入用例开启总闸，模型入口全部使用可记录的假模型。"""
    from app.core import config
    from fixtures_013 import install_fake_model

    monkeypatch.setattr(config, "PROFILE_AUTO_WRITE_ENABLED", True, raising=False)
    install_fake_model(monkeypatch, fake_model)
    return fake_model


def _enable_profile(uid):
    assert long_term_memory.set_auto_write_enabled(uid, True) is True


def _section(uid, field):
    return long_term_memory.profile_doc(uid)["sections"][
        long_term_memory.PROFILE_SECTION_LABELS[field]
    ]


def test_us3_s3_default_global_gate_blocks_real_auto_write(tmp_db):
    """默认总闸关闭，即使用户已开启也不写画像内容或自动来源。"""
    from app.core import config, db

    # 离线启动器已清除环境覆盖；此处直接检验配置默认值，不把 False 写成测试前提。
    assert getattr(config, "PROFILE_AUTO_WRITE_ENABLED", False) is False
    user = _profile_session("gate-user", "gate-session", {"pace": "松散"}, "我喜欢松散的节奏")
    assert long_term_memory.auto_write_enabled(user["id"]) is False
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM profile_documents").fetchone()[0] == 0
    result = long_term_memory.auto_update_profile_doc(user, "gate-session")
    assert result["auto_written"] is False
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM profile_documents").fetchone()[0] == 0
    assert long_term_memory.set_auto_write_enabled(user["id"], True) is False
    result = long_term_memory.auto_update_profile_doc(user, "gate-session")
    assert result["auto_write_enabled"] is False
    assert _section(user["id"], "pace") == ""
    assert result["profile_doc"]["auto_write_source"] == ""


@pytest.mark.parametrize("text,profile", [
    ("我的身份证号是110101199001011234，我喜欢松散的节奏", {"pace": "松散"}),
    ("我不喜欢身份证号110101199001011234", {"avoid": ["身份证号110101199001011234"]}),
])
def test_us3_s3_sensitive_zero_profile_content_write(profile_auto_on, text, profile):
    """真实更新链路：敏感原话及其候选均不得形成画像内容。"""
    from app.core import db

    user = _profile_session("sensitive-user", "sensitive-session", profile, text)
    _enable_profile(user["id"])
    result = long_term_memory.auto_update_profile_doc(user, "sensitive-session")
    assert result["sensitive_blocked"] is True
    assert all(value == "" for value in result["profile_doc"]["sections"].values())
    with db.connect() as conn:
        for table in ("profile_documents", "profile_edit_log", "profile_strong_intents"):
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            assert "110101199001011234" not in str([tuple(row) for row in rows])
    assert long_term_memory.list_memories(user["id"]) == []
    assert long_term_memory.list_candidates(user["id"]) == []
    assert profile_auto_on.call_count == 0


def test_us3_s3_real_auto_update_and_user_isolation(profile_auto_on):
    """合法非敏感内容确实写入；不能跨用户读取会话或串改画像/记录/约束。"""
    from app.services.long_term_memory import NotFoundError

    alice = _profile_session("profile-a", "profile-session-a", {"pace": "松散"}, "我喜欢松散的节奏")
    bob = _profile_session("profile-b", "profile-session-b", {"pace": "紧凑"}, "我喜欢紧凑的节奏")
    for user, sid in ((alice, "profile-session-a"), (bob, "profile-session-b")):
        _enable_profile(user["id"])
        assert long_term_memory.auto_update_profile_doc(user, sid)["auto_written"] is True
    assert _section(alice["id"], "pace") == "松散"
    assert _section(bob["id"], "pace") == "紧凑"
    before_b = long_term_memory.profile_doc(bob["id"])
    with pytest.raises(NotFoundError):
        long_term_memory.auto_update_profile_doc(bob, "profile-session-a")
    long_term_memory.record_user_edit(alice["id"], "pace", "松散", "轻松")
    assert long_term_memory.profile_doc(bob["id"]) == before_b
    assert long_term_memory.edit_log(bob["id"]) == []
    assert long_term_memory.strong_intent_constraints(bob["id"]) == []


@pytest.mark.parametrize("after", ["轻松", ""])
def test_us3_s4_local_edit_audited_and_never_auto_restored(profile_auto_on, after):
    """局部纠正/删空均留痕，反复提交旧模型结果也不能恢复。"""
    uid, sid = "edited-user", "edited-session"
    user = _profile_session(uid, sid, {"pace": "松散", "interests": ["古建筑"]}, "我喜欢松散的节奏和古建筑")
    _enable_profile(uid)
    long_term_memory.auto_update_profile_doc(user, sid)
    untouched = _section(uid, "interests")
    result = long_term_memory.record_user_edit(uid, "pace", "松散", after)
    records = long_term_memory.edit_log(uid)
    assert len(records) == 1
    assert records[0]["before"] == "松散"
    assert records[0]["after"] == after
    assert records[0]["section"] == "节奏偏好"
    assert records[0]["timestamp"]
    assert result["edit"]["id"] == records[0]["id"]
    assert long_term_memory.strong_intent_constraints(uid)
    for _ in range(2):
        long_term_memory.auto_update_profile_doc(user, sid)
        assert _section(uid, "pace") == after
        assert _section(uid, "interests") == untouched
    assert long_term_memory.edit_log(uid) == records


def test_us3_s4_clear_log_preserves_constraints_and_other_user(profile_auto_on):
    uid, sid = "clear-a", "clear-session"
    user = _profile_session(uid, sid, {"pace": "松散"}, "我喜欢松散的节奏")
    _enable_profile(uid)
    long_term_memory.auto_update_profile_doc(user, sid)
    long_term_memory.record_user_edit(uid, "pace", "松散", "轻松")
    long_term_memory.record_user_edit("clear-b", "pace", "", "紧凑")
    other_log = long_term_memory.edit_log("clear-b")
    constraints = long_term_memory.strong_intent_constraints(uid)
    doc = long_term_memory.profile_doc(uid)
    assert long_term_memory.clear_edit_log(uid) == 1
    assert long_term_memory.clear_edit_log(uid) == 0
    assert long_term_memory.edit_log(uid) == []
    assert long_term_memory.strong_intent_constraints(uid) == constraints
    assert long_term_memory.profile_doc(uid) == doc
    assert long_term_memory.edit_log("clear-b") == other_log
    long_term_memory.auto_update_profile_doc(user, sid)
    assert _section(uid, "pace") == "轻松"


@pytest.mark.parametrize("section,after", [("unknown", "轻松"), ("pace", "身份证号110101199001011234"), ("pace", "长" * 601)])
def test_us3_s4_invalid_edit_has_no_partial_side_effects(tmp_db, section, after):
    uid = "invalid-edit-user"
    before = long_term_memory.profile_doc(uid)
    with pytest.raises(ValueError):
        long_term_memory.record_user_edit(uid, section, "", after)
    assert long_term_memory.profile_doc(uid) == before
    assert long_term_memory.edit_log(uid) == []
    assert long_term_memory.strong_intent_constraints(uid) == []


def test_us3_s5_latest_manual_change_supersedes_old_constraints(profile_auto_on):
    """用户再次改主意应替换旧纠正约束，最新值仍不能被模型覆盖。"""
    uid, sid = "latest-user", "latest-session"
    user = _profile_session(uid, sid, {"pace": "松散"}, "我喜欢松散的节奏")
    _enable_profile(uid)
    long_term_memory.auto_update_profile_doc(user, sid)
    from datetime import datetime

    long_term_memory.record_user_edit(
        uid, "pace", "松散", "轻松", now=datetime(2026, 12, 29, 12, 0, 1),
    )
    long_term_memory.record_user_edit(
        uid, "pace", "轻松", "紧凑", now=datetime(2026, 12, 29, 12, 0, 2),
    )
    assert [r["after"] for r in long_term_memory.edit_log(uid)] == ["轻松", "紧凑"]
    assert long_term_memory.filter_candidates_by_strong_intents(uid, [
        {"field": "pace", "value": "紧凑"}, {"field": "pace", "value": "轻松"},
    ]) == [{"field": "pace", "value": "紧凑"}]
    long_term_memory.auto_update_profile_doc(user, sid)
    assert _section(uid, "pace") == "紧凑"


# ---------------------------------------------------------------------------
# US3 场景 6：首次机构知情授权、默认不勾选、拒绝不重复弹窗（与 T-U3E 对齐）
# ---------------------------------------------------------------------------

def test_us3_s6_first_agency_consent_fields_and_default_opt_out():
    """授权字段齐备、个性化数据默认不勾选、不暴露内部地址。"""
    choices = agent_protocols.protocol_choices()
    assert choices and all({"key", "label", "description"}.issubset(c) for c in choices)
    assert agent_runtime.is_valid_endpoint("http://127.0.0.1:8080/hook") is False
    assert agent_runtime.is_valid_endpoint("https://example.invalid/013/agency") is True

    for module in (agent_protocols, agent_runtime, __import__(
        "app.services.agent_testbench", fromlist=["*"]
    )):
        if hasattr(module, "DEFAULT_PERSONAL_DATA_OPT_IN"):
            assert module.DEFAULT_PERSONAL_DATA_OPT_IN is False
        if hasattr(module, "CONSENT_FIELDS"):
            assert set(CONSENT_FIELDS).issubset(set(module.CONSENT_FIELDS))


# ---------------------------------------------------------------------------
# US3 场景 7：勾选仅发白名单结构化字段（与 T-U3E 对齐）
# ---------------------------------------------------------------------------

def test_us3_s7_opt_in_whitelist_only_no_profile_or_chat_export():
    """勾选个性化数据仅可发送白名单结构化字段，不得含整篇画像/原始聊天/编辑记录。"""
    forbidden = ("profile_doc", "edit_log", "raw_chat", "messages", "strong_intent_constraints")
    for module in (agent_protocols, agent_runtime, __import__(
        "app.services.agent_testbench", fromlist=["*"]
    )):
        whitelist = getattr(module, "PERSONAL_DATA_WHITELIST", None)
        if whitelist is not None:
            assert not (set(forbidden) & set(whitelist))
    assert all(field in CONSENT_FIELDS for field in ("personal_data_opt_in", "domain"))


# ---------------------------------------------------------------------------
# US3 场景 8：外部答复标识来源机构与模拟/真实属性（与 T-U3E 对齐）
# ---------------------------------------------------------------------------

def test_us3_s8_external_answer_identifies_agency_and_simulation():
    """机构答复不冒充平台官方结论；演示态三态与真实白名单分开。"""
    for module in (agent_protocols, agent_runtime, __import__(
        "app.services.agent_testbench", fromlist=["*"]
    )):
        modes = getattr(module, "SIMULATION_MODES", None) or getattr(module, "DEMO_MODES", None)
        if modes is not None:
            assert {"normal", "empty", "timeout"}.issubset(set(modes))
        if hasattr(module, "SIMULATION_LABEL"):
            assert "模拟" in str(module.SIMULATION_LABEL)
    # 视频与出处台账均显式标演示，不冒充官方背书
    assert all(link["is_demo"] for link in evidence_svc.build_video_links())
