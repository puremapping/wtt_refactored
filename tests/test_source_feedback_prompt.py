#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""009 T010：模型喂料权重代表与 priorities 接口测试先行。

覆盖 ``specs/009-source-feedback/dispatches/D09-T010-prompt-priority-tests.md``：
- ``test_prompt_*``：``evidence`` 权重代表选取 / 防茧房探索保底 / 时间口径纯逻辑；
- ``test_prio_api_*``：``GET /api/evidence/priorities`` 端点（400 参数、200 结构、
  priority_citations 排序与全量保留、prompt_citation_ids 与喂料一致、
  无反馈中性顺序、include_prompt=1 的 prompt_text、GET /api/evidence 无新键）。

约定：
- 当前实现阶段 ``evidence`` 尚无 ``weights`` 参数 / ``select_prompt_citations_for_group`` /
  ``time_basis_label``，``source_feedback`` 尚无 ``sort_citations_by_weight``，
  路由尚无 ``/api/evidence/priorities``；本文件应 collect 0 error、运行全部 failed。
- 证据写入统一走 ``evidence.import_evidence_batch``（临时库 ``tmp_db``）。
- 登录态经 ``app.dependency_overrides[deps.current_user_optional]`` 注入；
  匿名经合法 ``X-Feedback-Anon-Id`` 请求头，两种主体均有覆盖。
- 零网络 / 零真实 LLM / 不读 ``.env`` / 不创建真实 ``data/wtt.db``。
"""
import copy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.core.config as config
import app.services.evidence as evidence
from app.core.ratelimit import SlidingWindowLimiter
from app.main import app
from app.routers import deps, evidence as evidence_router
from app.services import source_feedback

PRIO_URL = "/api/evidence/priorities"
EVIDENCE_URL = "/api/evidence"
FEEDBACK_URL = "/api/evidence/feedback"
ANON_HEADER = "X-Feedback-Anon-Id"
VALID_ANON_ID = "anon-prio-fresh-01"

USER_A = {
    "id": "prio-user-A",
    "email": "prio-a@example.test",
    "nickname": "用户A",
    "role": "person",
    "org_id": None,
    "org_name": None,
}


# ---------------------------------------------------------------------------
# 公共辅助
# ---------------------------------------------------------------------------

_AUTO_ID = 0


def _item(value="free", source_name="源A", source_kind="official", **overrides):
    """构造可通过 K1 校验的 EvidenceInput dict（每次生成唯一 source_url）。"""
    global _AUTO_ID
    _AUTO_ID += 1
    item = {
        "city": "成都",
        "name": "武侯祠",
        "dimension": "ticket_free",
        "evidence_type": "objective",
        "value": value,
        "summary": f"{source_name} 证据摘要 {value}",
        "source_kind": source_kind,
        "source_name": source_name,
        "source_url": f"https://example.com/source-feedback-prompt/{_AUTO_ID}",
        "source_ref": "",
        "evidence_time": "2026-10-01",
        "time_basis": "published",
        "credibility": "high",
        "is_demo": source_kind == "demo",
    }
    item.update(overrides)
    if "is_demo" not in overrides:
        item["is_demo"] = item["source_kind"] == "demo"
    return item


def _import_items(items):
    res = evidence.import_evidence_batch({"version": "1.0", "items": items})
    assert res["ok"] is True, f"测试前置导入失败：{res['errors']}"
    assert res["inserted"] == len(items), res
    return res


def _evidence_ids_by_source(city="成都", name=None):
    rows = evidence.query_evidence(city=city, name=name)
    return {row["source_name"]: row["id"] for row in rows}


def _find_group(groups, name, dimension):
    for group in groups:
        if group.get("name") == name and group.get("dimension") == dimension:
            return group
    raise AssertionError(
        f"未找到分组 name={name!r} dimension={dimension!r}，现有："
        f"{[(g.get('name'), g.get('dimension')) for g in groups]}"
    )


def _login(user):
    app.dependency_overrides[deps.current_user_optional] = lambda: dict(user)


def _logout():
    app.dependency_overrides.pop(deps.current_user_optional, None)


def _reset_feedback_limiters():
    """容错重置反馈写限流器（优先公开 reset 函数，兜底清已有 limiter 计数）。"""
    fn = getattr(evidence_router, "reset_feedback_limiters", None)
    if callable(fn):
        try:
            fn()
        except Exception:
            pass
    for val in vars(evidence_router).values():
        if isinstance(val, SlidingWindowLimiter) and val is not getattr(
            evidence_router, "_web_search_anon_limiter", None
        ) and val is not getattr(
            evidence_router, "_web_search_user_limiter", None
        ):
            try:
                val._hits.clear()
            except Exception:
                pass


def _clear_feedback_state():
    fn = getattr(source_feedback, "clear_feedback_state", None)
    if callable(fn):
        try:
            fn()
        except Exception:
            pass


def _assert_no_repo_db():
    assert not Path("data/wtt.db").exists(), "不允许出现真实 data/wtt.db"
    assert not Path("data/wtt.db-wal").exists(), "不允许出现真实 data/wtt.db-wal"
    assert not Path("data/wtt.db-shm").exists(), "不允许出现真实 data/wtt.db-shm"


# ---------------------------------------------------------------------------
# Fixtures：默认反馈配置 + 限流/内存清理 + 临时库 + 登录 override 清理
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _prompt_feedback_clean_state(monkeypatch):
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 20, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 60, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_MIN_WEIGHT", 0.6, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_MAX_WEIGHT", 1.8, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_STEP", 0.1, raising=False)
    monkeypatch.setattr(config, "SOURCE_FEEDBACK_HALF_LIFE_DAYS", 30, raising=False)
    monkeypatch.setattr(
        config, "SOURCE_FEEDBACK_ANON_TTL_SECONDS", 86400, raising=False
    )
    _reset_feedback_limiters()
    _clear_feedback_state()
    yield
    _logout()
    _clear_feedback_state()
    _reset_feedback_limiters()
    _assert_no_repo_db()


@pytest.fixture()
def client(tmp_db):
    with TestClient(app) as c:
        yield c
    _logout()


# ---------------------------------------------------------------------------
# 1. 中性逐字相等：weights=None / 全 1.0 / {} 与默认完全一致
# ---------------------------------------------------------------------------


def test_prompt_neutral_identical(tmp_db):
    """weights=None、全 1.0 map、空 dict 三种中性输入都与默认输出逐字相等。"""
    city = "成都"
    _import_items([
        # 冲突组：free / paid
        _item(
            name="武侯祠", value="free", source_name="冲突源甲",
            source_kind="official", source_url="https://n1.example.com/a",
        ),
        _item(
            name="武侯祠", value="paid", source_name="冲突源乙",
            source_kind="web", source_url="https://n2.example.com/b",
        ),
        # 单值多源组：全部 free
        _item(
            name="宽窄巷子", value="free", source_name="单值源甲",
            source_kind="official", source_url="https://n3.example.com/c",
        ),
        _item(
            name="宽窄巷子", value="free", source_name="单值源乙",
            source_kind="manual", source_url="https://n4.example.com/d",
        ),
    ])

    rows = evidence.query_evidence(city=city)
    w_all1 = {row["id"]: 1.0 for row in rows}
    assert len(w_all1) == 4, f"测试前置：应有 4 条证据，实际 {len(w_all1)}"

    default_text = evidence.build_prompt_evidence_text(city)
    none_text = evidence.build_prompt_evidence_text(city, weights=None)
    all1_text = evidence.build_prompt_evidence_text(city, weights=w_all1)
    empty_text = evidence.build_prompt_evidence_text(city, weights={})

    assert default_text
    assert "【多源证据与来源" in default_text
    assert none_text == default_text, "weights=None 必须与默认逐字相等"
    assert all1_text == default_text, "全 1.0 map 必须与默认逐字相等（中性短路）"
    assert empty_text == default_text, "weights={} 必须与默认逐字相等（中性短路）"


# ---------------------------------------------------------------------------
# 2. 冲突覆盖：free + paid 两值均保留、原 group 字段不变、行含公开可信度
# ---------------------------------------------------------------------------


def test_prompt_conflict_values_covered(tmp_db):
    """高权重同值 free（1.5/1.4）与低权重 paid（0.6）仍覆盖两种结论值。"""
    city = "成都"
    _import_items([
        _item(
            value="free", source_name="来源A官方", source_kind="official",
            source_url="https://a.example.com/notice",
        ),
        _item(
            value="free", source_name="来源A2官方", source_kind="official",
            source_url="https://a2.example.com/notice",
        ),
        _item(
            value="paid", source_name="来源B点评", source_kind="web",
            source_url="https://b.example.com/post",
        ),
    ])

    ids = _evidence_ids_by_source(city)
    weights = {
        ids["来源A官方"]: 1.5,
        ids["来源A2官方"]: 1.4,
        ids["来源B点评"]: 0.6,
    }

    group = _find_group(
        evidence.build_cross_checks(city=city)["groups"], "武侯祠", "ticket_free"
    )
    assert group["status"] == "conflicting"
    snapshot = copy.deepcopy(group)

    selected = evidence.select_prompt_citations_for_group(group, weights=weights)
    selected_values = {c.get("value") for c in selected}
    assert selected_values == {"free", "paid"}, (
        f"冲突组代表必须覆盖 free 与 paid，实际 {selected_values}"
    )
    assert selected[0].get("value") == "free", "最高权重值 free 应排首位"

    # 原 group 的 status / distinct_values / distinct_sources / citations 完全不变
    assert group["status"] == snapshot["status"]
    assert group.get("distinct_values") == snapshot.get("distinct_values")
    assert group["distinct_sources"] == snapshot["distinct_sources"]
    assert group["citations"] == snapshot["citations"], "原 citations 顺序与内容不得改变"
    assert group == snapshot, "select_prompt_citations_for_group 不得改写原 group"
    again = _find_group(
        evidence.build_cross_checks(city=city)["groups"], "武侯祠", "ticket_free"
    )
    assert again == snapshot, "交叉验证事实字段不因权重改变"

    text = evidence.build_prompt_evidence_text(city, weights=weights)
    assert "客观事实冲突" in text
    assert "来源A官方" in text
    assert "来源B点评" in text
    source_lines = [
        line
        for line in text.splitlines()
        if "来源A官方" in line or "来源B点评" in line
    ]
    assert source_lines
    assert all("可信度：" in line for line in source_lines), (
        "模型喂料行必须含公开「可信度：」字样"
    )


# ---------------------------------------------------------------------------
# 3. 防茧房：单值组探索保底、多值组剩余名额补未出现 source_kind、稳定排序
# ---------------------------------------------------------------------------


def test_prompt_diversity_and_weight_order(tmp_db):
    """单值组第 2 个保底不同 source_kind；多值组剩余名额补未出现 source_kind；排序不改入参。"""
    city = "成都"
    _import_items([
        # 单值组（ticket_free 全 free）：official 高/次高，web 高/低
        _item(
            name="单值景点", value="free", source_name="官方高",
            source_kind="official", source_url="https://s1.example.com/a",
        ),
        _item(
            name="单值景点", value="free", source_name="官方次高",
            source_kind="official", source_url="https://s2.example.com/b",
        ),
        _item(
            name="单值景点", value="free", source_name="在线高",
            source_kind="web", source_url="https://s3.example.com/c",
        ),
        _item(
            name="单值景点", value="free", source_name="在线低",
            source_kind="web", source_url="https://s4.example.com/d",
        ),
        # 多值组（crowd：low / medium / high），3 个 official + 1 个 web + 1 个 official 剩余
        _item(
            name="多值景点", dimension="crowd", value="low",
            source_name="拥挤官方1", source_kind="official",
            source_url="https://s5.example.com/e",
        ),
        _item(
            name="多值景点", dimension="crowd", value="medium",
            source_name="拥挤官方2", source_kind="official",
            source_url="https://s6.example.com/f",
        ),
        _item(
            name="多值景点", dimension="crowd", value="high",
            source_name="拥挤官方3", source_kind="official",
            source_url="https://s7.example.com/g",
        ),
        _item(
            name="多值景点", dimension="crowd", value="low",
            source_name="拥挤在线", source_kind="web",
            source_url="https://s8.example.com/h",
        ),
        _item(
            name="多值景点", dimension="crowd", value="low",
            source_name="拥挤官方4", source_kind="official",
            source_url="https://s9.example.com/i",
        ),
    ])

    ids = _evidence_ids_by_source(city)

    # ---- 单值组 ----
    single_group = _find_group(
        evidence.build_cross_checks(city=city, name="单值景点")["groups"],
        "单值景点", "ticket_free",
    )
    single_w = {
        ids["官方高"]: 1.5,
        ids["官方次高"]: 1.4,
        ids["在线高"]: 1.2,
        ids["在线低"]: 1.1,
    }
    selected_single = evidence.select_prompt_citations_for_group(
        single_group, weights=single_w
    )
    assert len(selected_single) == 2, (
        f"单值组应选 2 个代表，实际 {len(selected_single)}"
    )
    assert selected_single[0]["evidence_id"] == ids["官方高"], "第 1 个应取最高 factor"
    assert selected_single[1]["source_kind"] == "web", (
        "第 2 个应探索保底不同 source_kind（web）"
    )
    assert selected_single[1]["evidence_id"] == ids["在线高"]

    # ---- 多值组：剩余名额优先补未出现的 source_kind ----
    multi_group = _find_group(
        evidence.build_cross_checks(city=city, name="多值景点")["groups"],
        "多值景点", "crowd",
    )
    multi_w = {
        ids["拥挤官方1"]: 1.5,
        ids["拥挤官方2"]: 1.4,
        ids["拥挤官方3"]: 1.3,
        ids["拥挤在线"]: 1.0,
        ids["拥挤官方4"]: 1.25,
    }
    selected_multi = evidence.select_prompt_citations_for_group(
        multi_group, weights=multi_w
    )
    multi_ids = [c["evidence_id"] for c in selected_multi]
    assert len(selected_multi) == 4, (
        f"多值组应选满 min(5,4)=4 个代表，实际 {len(selected_multi)}"
    )
    assert {c["value"] for c in selected_multi} == {"low", "medium", "high"}, (
        "多值组必须覆盖全部 3 种结论值"
    )
    assert ids["拥挤在线"] in multi_ids, (
        "剩余名额应优先补未出现的 source_kind（web），而非按权重取官方"
    )
    assert ids["拥挤官方4"] not in multi_ids

    # ---- sort_citations_by_weight：排序正确且不改原 list ----
    citations = [
        {"evidence_id": 101, "value": "a"},
        {"evidence_id": 102, "value": "b"},
        {"evidence_id": 103, "value": "c"},
        {"evidence_id": 104, "value": "d"},
    ]
    original_order = [c["evidence_id"] for c in citations]
    weights_by_id = {101: 1.5, 102: 0.6, 103: 1.5, 104: 1.2}

    sorted_list = source_feedback.sort_citations_by_weight(citations, weights_by_id)
    assert sorted_list is not citations, "必须返回新列表"
    assert len(sorted_list) == len(citations), "长度与入参相同（一条不删）"
    assert [c["evidence_id"] for c in citations] == original_order, (
        "不得修改入参 list 顺序"
    )
    assert [c["evidence_id"] for c in sorted_list] == [101, 103, 104, 102], (
        "应按 weight 降序、并列保持原索引稳定顺序"
    )

    # dict 缺省 1.0
    sorted_missing = source_feedback.sort_citations_by_weight(citations, {101: 0.7})
    assert [c["evidence_id"] for c in sorted_missing] == [102, 103, 104, 101]
    assert [c["evidence_id"] for c in citations] == original_order

    # callable weight_of
    sorted_callable = source_feedback.sort_citations_by_weight(
        citations,
        lambda c: weights_by_id.get(c["evidence_id"], 1.0),
    )
    assert [c["evidence_id"] for c in sorted_callable] == [101, 103, 104, 102]
    assert [c["evidence_id"] for c in citations] == original_order


# ---------------------------------------------------------------------------
# 4. 时间口径：time_basis_label 映射与喂料行采集时间
# ---------------------------------------------------------------------------


def test_prompt_time_basis_label(tmp_db):
    """time_basis_label 四个断言 + collected 喂料行标「采集整理时间」且不含「发布时间」。"""
    label_fn = getattr(evidence, "time_basis_label")
    assert label_fn("published") == "发布时间"
    assert label_fn("collected") == "采集整理时间"
    assert label_fn("effective") == "生效时间"
    assert label_fn("unknown") == ""
    assert label_fn("") == ""

    city = "成都"
    _import_items([
        _item(
            name="采集景点", value="free", source_name="采集时间来源",
            summary="该景点免费开放，无需门票", time_basis="collected",
            evidence_time="2026-12-20",
        ),
    ])

    text = evidence.build_prompt_evidence_text(city)
    lines = [line for line in text.splitlines() if "采集时间来源" in line]
    assert lines, "喂料文本应包含采集时间来源行"
    for line in lines:
        assert "（采集整理时间）" in line, f"时间口径标签缺失：{line}"
        assert line.count("发布时间") == 0, (
            f"collected 时间口径不得标成「发布时间」：{line}"
        )


# ---------------------------------------------------------------------------
# 5. GET /api/evidence/priorities 端点
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "params",
    [
        {"limit": "0"},
        {"limit": "201"},
        {"limit": "abc"},
        {"dimension": "bogus"},
        {"include_prompt": "2"},
    ],
    ids=["limit_0", "limit_201", "limit_abc", "dimension_bogus", "include_prompt_2"],
)
def test_prio_api_400_matrix(client, params):
    """非法 limit / dimension / include_prompt 一律 400（带可读 detail）。"""
    _logout()
    resp = client.get(PRIO_URL, params=params)
    assert resp.status_code == 400, (
        f"params={params!r} 期望 400，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert "detail" in body and body["detail"] not in (None, "", [])


def test_prio_api_200_structure_and_ordering(client):
    """登录主体写反馈后：200 结构、priority_citations 排序/全量、prompt_citation_ids 一致、原 citations 不变。"""
    city = "成都"
    _import_items([
        # 冲突组
        _item(
            name="武侯祠", value="free", source_name="来源A官方",
            source_kind="official", source_url="https://pa.example.com/1",
        ),
        _item(
            name="武侯祠", value="paid", source_name="来源B点评",
            source_kind="web", source_url="https://pb.example.com/1",
        ),
        # 单值多源组：同结论候选里高权重排前
        _item(
            name="宽窄巷子", value="free", source_name="宽巷来源高",
            source_kind="official", source_url="https://ph.example.com/1",
        ),
        _item(
            name="宽窄巷子", value="free", source_name="宽巷来源中",
            source_kind="web", source_url="https://pm.example.com/1",
        ),
        _item(
            name="宽窄巷子", value="free", source_name="宽巷来源低",
            source_kind="manual", source_url="https://pl.example.com/1",
        ),
    ])
    ids = _evidence_ids_by_source(city)

    # 登录主体写入非中性权重（经 POST /api/evidence/feedback）
    _login(USER_A)
    feedback_specs = [
        (ids["来源A官方"], "up"),
        (ids["来源B点评"], "down"),
        (ids["宽巷来源高"], "up"),
        (ids["宽巷来源低"], "down"),
    ]
    for evid, value in feedback_specs:
        r = client.post(
            FEEDBACK_URL,
            json={
                "evidence_id": evid,
                "value": value,
                "reason": "accurate" if value == "up" else "unreliable",
            },
        )
        assert r.status_code == 200, (
            f"写入反馈失败 evidence_id={evid}: {r.status_code} {r.text[:200]}"
        )

    resp = client.get(PRIO_URL, params={"city": city, "limit": "50"})
    assert resp.status_code == 200, (
        f"GET {PRIO_URL} 期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert body.get("ok") is True
    assert isinstance(body.get("groups"), list) and body["groups"]
    assert isinstance(body.get("filters"), dict)
    assert "prompt_text" not in body, "include_prompt 默认 0 时不应返回 prompt_text"

    orig_resp = client.get(EVIDENCE_URL, params={"city": city, "limit": "50"})
    assert orig_resp.status_code == 200
    orig_body = orig_resp.json()
    orig_groups = {
        (g["city"], g["name"], g["dimension"]): g for g in orig_body["groups"]
    }

    # GET /api/evidence 默认响应无新键
    for g in orig_body["groups"]:
        assert "priority_citations" not in g
        assert "prompt_citation_ids" not in g
        for c in g["citations"]:
            assert "preference_weight" not in c
            assert "preference_label" not in c

    for pg in body["groups"]:
        key = (pg["city"], pg["name"], pg["dimension"])
        assert key in orig_groups, f"priorities 出现原接口不存在的组：{key}"
        og = orig_groups[key]

        # 原 group 全部键原样保留，原 citations 与 GET /api/evidence 完全相等
        for k, v in og.items():
            assert pg.get(k) == v, f"priorities 组字段 {k} 与原接口不一致"
        assert pg["citations"] == og["citations"]

        assert "priority_citations" in pg
        assert "prompt_citation_ids" in pg
        pc = pg["priority_citations"]
        assert isinstance(pc, list)
        assert len(pc) == len(og["citations"]), (
            "priority_citations 长度必须与原 citations 相等（全量不删）"
        )

        orig_by_id = {c["evidence_id"]: c for c in og["citations"]}
        for c in pc:
            assert "preference_weight" in c and "preference_label" in c
            base = orig_by_id[c["evidence_id"]]
            assert set(c.keys()) == set(base.keys()) | {
                "preference_weight", "preference_label"
            }
            for k, v in base.items():
                assert c.get(k) == v, f"priority citation 原键 {k} 被改写"
            assert c["preference_label"] == source_feedback.preference_label(
                c["preference_weight"]
            )

        # 稳定重排校验：按 (-preference_weight, 原索引)
        pos = {c["evidence_id"]: i for i, c in enumerate(og["citations"])}
        wmap = {c["evidence_id"]: c["preference_weight"] for c in pc}
        expected_order = sorted(
            [c["evidence_id"] for c in og["citations"]],
            key=lambda eid: (-float(wmap[eid]), pos[eid]),
        )
        assert [c["evidence_id"] for c in pc] == expected_order

        # prompt_citation_ids 与 evidence 公开选取函数一致（与模型喂料一致）
        selected = evidence.select_prompt_citations_for_group(og, weights=wmap)
        assert pg["prompt_citation_ids"] == [c["evidence_id"] for c in selected]

    # 冲突组：权重非中性下 prompt 代表仍覆盖 free 与 paid
    conflict = _find_group(body["groups"], "武侯祠", "ticket_free")
    assert conflict["status"] == "conflicting"
    conflict_selected = set(conflict["prompt_citation_ids"])
    conflict_values = {
        c["value"]
        for c in conflict["citations"]
        if c["evidence_id"] in conflict_selected
    }
    assert conflict_values == {"free", "paid"}

    # 单值组：同结论候选里高权重排前（1.1 > 1.0 > 0.9）
    single = _find_group(body["groups"], "宽窄巷子", "ticket_free")
    pc_ids = [c["evidence_id"] for c in single["priority_citations"]]
    assert pc_ids.index(ids["宽巷来源高"]) < pc_ids.index(ids["宽巷来源中"])
    assert pc_ids.index(ids["宽巷来源中"]) < pc_ids.index(ids["宽巷来源低"])
    weights_by_id = {
        c["evidence_id"]: c["preference_weight"] for c in single["priority_citations"]
    }
    assert weights_by_id[ids["宽巷来源高"]] == pytest.approx(1.1)
    assert weights_by_id[ids["宽巷来源中"]] == pytest.approx(1.0)
    assert weights_by_id[ids["宽巷来源低"]] == pytest.approx(0.9)

    _assert_no_repo_db()


def test_prio_api_no_feedback_neutral_and_include_prompt(client):
    """全新匿名主体无反馈：顺序与原 citations 一致；include_prompt=1 的 prompt_text 等于默认喂料。"""
    city = "成都"
    _import_items([
        _item(
            name="武侯祠", value="free", source_name="中性来源甲",
            source_kind="official", source_url="https://na.example.com/1",
        ),
        _item(
            name="武侯祠", value="paid", source_name="中性来源乙",
            source_kind="web", source_url="https://nb.example.com/1",
        ),
        _item(
            name="宽窄巷子", value="free", source_name="中性来源丙",
            source_kind="official", source_url="https://nc.example.com/1",
        ),
        _item(
            name="宽窄巷子", value="free", source_name="中性来源丁",
            source_kind="manual", source_url="https://nd.example.com/1",
        ),
    ])

    _logout()
    headers = {ANON_HEADER: VALID_ANON_ID}
    resp = client.get(
        PRIO_URL,
        params={"city": city, "limit": "50", "include_prompt": "1"},
        headers=headers,
    )
    assert resp.status_code == 200, (
        f"匿名 GET {PRIO_URL} 期望 200，实际 {resp.status_code}: {resp.text[:200]}"
    )
    body = resp.json()
    assert body.get("ok") is True
    assert isinstance(body.get("groups"), list) and body["groups"]
    assert isinstance(body.get("filters"), dict)
    assert isinstance(body.get("prompt_text"), str)
    assert body["prompt_text"] == evidence.build_prompt_evidence_text(city), (
        "include_prompt=1 的 prompt_text 必须与默认喂料逐字相等"
    )

    orig_resp = client.get(
        EVIDENCE_URL, params={"city": city, "limit": "50"}, headers=headers
    )
    assert orig_resp.status_code == 200
    orig_groups = {
        (g["city"], g["name"], g["dimension"]): g
        for g in orig_resp.json()["groups"]
    }

    for pg in body["groups"]:
        og = orig_groups[(pg["city"], pg["name"], pg["dimension"])]
        assert [c["evidence_id"] for c in pg["priority_citations"]] == [
            c["evidence_id"] for c in og["citations"]
        ], "无反馈主体 priority_citations 顺序应与原 citations 一致"
        for c in pg["priority_citations"]:
            assert c["preference_weight"] == pytest.approx(1.0)
            assert c["preference_label"] == ""
        assert pg["prompt_citation_ids"] == [
            c["evidence_id"]
            for c in evidence.select_prompt_citations_for_group(og, weights=None)
        ]

    _assert_no_repo_db()
