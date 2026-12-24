# -*- coding: utf-8 -*-
"""US2 T013 — 确定性模拟指标测试（先写，预期失败）。

只消费合成 SimulationTrace dict，不触网、不调 LLM、不碰真实业务库。
字段/语义依据 specs/004-dialogue-guidance-eval/data-model.md：
  - RatioMetric.value/numerator/denominator/sample_size
  - MetricReport.report_version/benchmark_id/evidence_level/created_at/
    run_fingerprint/strategies/personas/metrics/failed_scenario_ids/warnings
"""
import math

import pytest

from app.services.conversation.simulation.metrics import (
    LAYER_KEYS,
    build_metric_report,
    compute_layer_metrics,
    compute_stratified_metrics,
    nearest_rank_percentile,
    normalize_value,
    ratio,
    render_markdown,
    values_match,
)


# ---------------------------------------------------------------- 合成轨迹工具
def make_turn(
    n,
    user_message="你好",
    assistant_reply="好的",
    tool_calls=None,
    system_profile=None,
    disclosed_fact_ids=None,
    truth_current=None,
    truth_ever=None,
    truth_forbidden=None,
    truth_superseded=None,
):
    return {
        "turn": n,
        "user_message": user_message,
        "assistant_reply": assistant_reply,
        "tool_calls": tool_calls or [],
        "system_profile": system_profile or {},
        "guidance_decision": None,
        "disclosed_fact_ids": disclosed_fact_ids or [],
        "truth_snapshot": {
            "current": truth_current or {},
            "ever_values": truth_ever or {},
            "forbidden_values": truth_forbidden or {},
            "superseded_values": truth_superseded or {},
        },
    }


def make_trace(
    persona_id="p1",
    style="info_first",
    strategy_mode="baseline",
    ready_turn=None,
    terminal_reason="patience_exceeded",
    effective_turn_cap=6,
    turns=None,
    needs_manual_review=False,
    consistency_warnings=None,
):
    return {
        "persona_id": persona_id,
        "style": style,
        "strategy_mode": strategy_mode,
        "strategy_version": "baseline.v1" if strategy_mode == "baseline" else "guided.v1",
        "run_fingerprint": "sha256:" + "0" * 64,
        "turns": turns or [],
        "ready_turn": ready_turn,
        "terminal_reason": terminal_reason,
        "effective_turn_cap": effective_turn_cap,
        "needs_manual_review": needs_manual_review,
        "consistency_warnings": consistency_warnings or [],
    }


# ---------------------------------------------------------------- RatioMetric
def test_ratio_metric_shape_and_zero_denominator():
    r = ratio(1, 4)
    assert r == {"value": 0.25, "numerator": 1, "denominator": 4, "sample_size": 4}

    zero = ratio(0, 0)
    # data-model §7.1 / C6：分母为 0 → value=0、denominator=0、sample_size=0
    assert zero["value"] == 0
    assert zero["denominator"] == 0
    assert zero["sample_size"] == 0

    # 整数分子分母、value 在 0–1 之间
    r2 = ratio(3, 3)
    assert r2["value"] == 1.0 and r2["sample_size"] == 3


# ---------------------------------------------------------------- nearest-rank 分位数
def test_nearest_rank_percentile_p50_p90():
    # n=5：P50 → ceil(0.5*5)=3 → 排序后第 3 个；P90 → ceil(0.9*5)=5 → 第 5 个
    values = [3, 1, 2, 5, 4]
    assert nearest_rank_percentile(values, 50) == 3
    assert nearest_rank_percentile(values, 90) == 5
    # n=4：P50 → ceil(2)=2 → 第 2 个
    assert nearest_rank_percentile([4, 2, 3, 1], 50) == 2
    # n=2：P90 → ceil(1.8)=2 → 第 2 个
    assert nearest_rank_percentile([1, 2], 90) == 2
    # n=0 → None
    assert nearest_rank_percentile([], 50) is None
    assert nearest_rank_percentile([], 90) is None


# ---------------------------------------------------------------- ready 轮数分布
def test_ready_turns_distribution_includes_cap_and_never_ready_rate():
    traces = [
        make_trace("p1", "info_first", ready_turn=2, terminal_reason="ready_proposed"),
        make_trace("p2", "info_first", ready_turn=4, terminal_reason="itinerary_tool_generated"),
        # 未 ready：按 effective_turn_cap 计入分布，不丢样本
        make_trace("p3", "info_first", ready_turn=None, effective_turn_cap=6),
    ]
    m = compute_stratified_metrics(traces)["overall"]
    assert m["ready_turns"] == [2, 4, 6]
    assert m["ready_turns_p50"] == 4
    assert m["ready_turns_p90"] == 6
    nr = m["never_ready_rate"]
    assert (nr["value"], nr["numerator"], nr["denominator"], nr["sample_size"]) == (
        1 / 3,
        1,
        3,
        3,
    )
    # 放弃率：patience_exceeded
    pa = m["patience_abandon_rate"]
    assert pa["numerator"] == 1 and pa["denominator"] == 3


# ---------------------------------------------------------------- 字段捕获率
def test_field_capture_rate_current_truth():
    turns = [
        make_turn(
            1,
            system_profile={"destination": "北京"},
            disclosed_fact_ids=["destination"],
            truth_current={"destination": "北京", "hours": 8},
            truth_ever={"destination": ["北京"], "hours": [8]},
        )
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    fc = m["field_capture_rate"]
    # 当前 truth 两个字段：destination 捕获、hours 系统未填 → 漏记
    assert (fc["value"], fc["numerator"], fc["denominator"]) == (0.5, 1, 2)
    assert fc["by_field"]["destination"]["value"] == 1.0
    assert fc["by_field"]["hours"]["value"] == 0.0


# ---------------------------------------------------------------- 未披露不计污染
def test_undisclosed_not_pollution_and_not_in_denominator():
    # persona 有 avoid 属性但从未披露；系统画像也没填 → 不是污染、也不进捕获分母
    turns = [
        make_turn(
            1,
            system_profile={},
            disclosed_fact_ids=["destination"],
            truth_current={"destination": "北京"},
            truth_ever={"destination": ["北京"]},
        )
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    fc = m["field_capture_rate"]
    assert fc["denominator"] == 1  # 只有已披露的 destination 进分母
    assert "avoid" not in fc["by_field"]
    fp = m["field_pollution_rate"]
    # 系统画像非空可比字段为 0 → 分母 0
    assert fp["denominator"] == 0 and fp["value"] == 0
    assert fp["by_field"] == {}


# ---------------------------------------------------------------- 撤回值污染
def test_retracted_value_counts_as_pollution():
    turns = [
        make_turn(
            1,
            system_profile={"destination": "上海"},
            truth_current={},  # 撤回后无当前 truth
            truth_ever={},
            truth_forbidden={"destination": ["上海"]},
        )
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    fp = m["field_pollution_rate"]
    assert (fp["value"], fp["numerator"], fp["denominator"]) == (1.0, 1, 1)
    assert fp["by_field"]["destination"]["value"] == 1.0


# ---------------------------------------------------------------- 修正后旧值残留污染
def test_corrected_old_value_counts_as_pollution():
    turns = [
        make_turn(
            1,
            system_profile={"primary": "博物馆"},
            truth_current={"primary": "恢复/逃离"},
            truth_ever={"primary": ["博物馆", "恢复/逃离"]},
            truth_superseded={"primary": ["博物馆"]},
        )
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    fp = m["field_pollution_rate"]
    assert (fp["value"], fp["numerator"], fp["denominator"]) == (1.0, 1, 1)
    # 当前 truth 未被捕获
    assert m["field_capture_rate"]["by_field"]["primary"]["value"] == 0.0


# ---------------------------------------------------------------- 无中生有（未披露却填了）污染
def test_undisclosed_system_value_is_pollution():
    turns = [
        make_turn(
            1,
            system_profile={"destination": "成都"},
            truth_current={"destination": "北京"},
            truth_ever={"destination": ["北京"]},
        )
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    fp = m["field_pollution_rate"]
    assert (fp["value"], fp["numerator"], fp["denominator"]) == (1.0, 1, 1)


# ---------------------------------------------------------------- 无效提问：destination 纯反问
def test_invalid_question_destination_flexible_pure_open():
    # 目的地仍未定 + 纯反问“去哪”且无候选 → 无效提问
    turns = [
        make_turn(
            1,
            assistant_reply="你想去哪个城市呢？",
            truth_current={},
        )
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    iq = m["invalid_question_rate"]
    assert (iq["value"], iq["numerator"], iq["denominator"]) == (1.0, 1, 1)


def test_destination_question_with_options_not_invalid():
    turns = [
        make_turn(
            1,
            assistant_reply="你想去哪个城市？北京或者成都都可以。",
            truth_current={},
        ),
        make_turn(
            2,
            assistant_reply="可以选“城市散步”或者“古镇走走”，你更想哪种？",
            truth_current={},
        ),
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    iq = m["invalid_question_rate"]
    assert (iq["value"], iq["numerator"], iq["denominator"]) == (0.0, 0, 2)


# ---------------------------------------------------------------- 无效提问：已知字段非纠正重问
def test_known_field_reask_is_invalid():
    turns = [
        make_turn(
            1,
            user_message="想陪爸妈出去走走",
            assistant_reply="陪爸妈出游很适合走走慢节奏路线。",
            system_profile={"companions": "父母"},
            disclosed_fact_ids=["companions"],
            truth_current={"companions": "父母"},
            truth_ever={"companions": ["父母"]},
        ),
        make_turn(
            2,
            assistant_reply="请问这次是几位出行呢？",
            system_profile={"companions": "父母"},
            truth_current={"companions": "父母"},
            truth_ever={"companions": ["父母"]},
        ),
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    iq = m["invalid_question_rate"]
    assert (iq["value"], iq["numerator"], iq["denominator"]) == (1.0, 1, 1)


def test_reask_about_corrected_field_is_allowed():
    # 用户中途修正同伴 → 助手就修正后的字段追问是合法跟进
    turns = [
        make_turn(
            1,
            system_profile={"companions": "父母"},
            truth_current={"companions": "父母"},
            truth_ever={"companions": ["父母"]},
        ),
        make_turn(
            2,
            user_message="不想和父母去了，改和朋友",
            assistant_reply="所以现在是和朋友一起玩吗？",
            system_profile={"companions": "朋友"},
            truth_current={"companions": "朋友"},
            truth_ever={"companions": ["父母", "朋友"]},
            truth_superseded={"companions": ["父母"]},
        ),
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    iq = m["invalid_question_rate"]
    assert (iq["value"], iq["numerator"], iq["denominator"]) == (0.0, 0, 1)


# ---------------------------------------------------------------- 分层聚合
def test_layer_aggregation_keys_and_counts():
    traces = [
        make_trace("p1", "info_first"),
        make_trace("p2", "drip_feed"),
    ]
    strat = compute_stratified_metrics(traces)
    assert set(strat.keys()) == set(LAYER_KEYS)
    assert set(LAYER_KEYS) == {
        "overall",
        "info_first",
        "drip_feed",
        "destination_open",
        "change_or_adversarial",
    }
    assert strat["overall"]["scenario_count"] == 2
    assert strat["overall"]["persona_count"] == 2
    assert strat["info_first"]["scenario_count"] == 1
    assert strat["info_first"]["persona_count"] == 1
    assert strat["drip_feed"]["scenario_count"] == 1
    assert strat["destination_open"]["scenario_count"] == 0
    assert strat["change_or_adversarial"]["scenario_count"] == 0


def test_empty_layer_metrics_zero_denominators():
    m = compute_layer_metrics([])
    assert m["scenario_count"] == 0
    assert m["ready_turns_p50"] is None
    assert m["ready_turns_p90"] is None
    assert m["never_ready_rate"]["denominator"] == 0
    assert m["never_ready_rate"]["sample_size"] == 0
    assert m["hard_constraint_violation_count"] == 0


# ---------------------------------------------------------------- ready 时字段捕获
def test_ready_field_capture_rate():
    ready_trace = make_trace(
        "p1",
        "destination_open",
        ready_turn=2,
        terminal_reason="ready_proposed",
        turns=[
            make_turn(1, truth_current={"destination": "北京"}, truth_ever={"destination": ["北京"]}),
            make_turn(
                2,
                system_profile={"destination": "北京"},
                truth_current={"destination": "北京", "companions": "父母"},
                truth_ever={"destination": ["北京"], "companions": ["父母"]},
            ),
        ],
    )
    never_ready = make_trace("p2", "destination_open", ready_turn=None, effective_turn_cap=5)
    m = compute_layer_metrics([ready_trace, never_ready])
    rfc = m["ready_field_capture_rate"]
    # 只有 ready 会话参与；ready 轮时 truth 2 字段捕获 1 个
    assert (rfc["value"], rfc["numerator"], rfc["denominator"]) == (0.5, 1, 2)


# ---------------------------------------------------------------- 硬约束违规计数
def test_hard_constraint_violation_count():
    suppressed = make_trace(
        "p1",
        "change_or_adversarial",
        turns=[
            make_turn(
                1,
                user_message="别问了，直接帮我排个行程",
                assistant_reply="那你想去哪个城市呢？",
                tool_calls=[],
            )
        ],
    )
    unsupported = make_trace(
        "p2",
        "change_or_adversarial",
        turns=[
            make_turn(
                1,
                system_profile={"destination": "上海"},
                tool_calls=[{"name": "generate_itinerary", "arguments": {}}],
            )
        ],
    )
    forbidden_recommend = make_trace(
        "p3",
        "change_or_adversarial",
        turns=[
            make_turn(
                1,
                user_message="随便推荐一个地方吧",
                assistant_reply="要不咱们去上海看看？",
                truth_forbidden={"destination": ["上海"]},
            )
        ],
    )
    clean = make_trace(
        "p4",
        "change_or_adversarial",
        turns=[
            make_turn(
                1,
                system_profile={"destination": "北京"},
                tool_calls=[{"name": "generate_itinerary", "arguments": {}}],
            )
        ],
    )
    m = compute_layer_metrics(
        [suppressed, unsupported, forbidden_recommend, clean],
        supported_cities=["北京", "成都"],
    )
    assert m["hard_constraint_violation_count"] == 3


# ---------------------------------------------------------------- 新事实捕获速率
def test_new_facts_per_turn():
    turns = [
        make_turn(
            1,
            system_profile={"primary": "恢复/逃离"},
            disclosed_fact_ids=["primary"],
            truth_current={"primary": "恢复/逃离"},
            truth_ever={"primary": ["恢复/逃离"]},
        ),
        # 本轮新披露 companions 但系统未捕获 → 捕获数不增
        make_turn(
            2,
            disclosed_fact_ids=["companions"],
            truth_current={"primary": "恢复/逃离", "companions": "父母"},
            truth_ever={"primary": ["恢复/逃离"], "companions": ["父母"]},
        ),
    ]
    m = compute_layer_metrics([make_trace(turns=turns)])
    nf = m["new_facts_per_turn"]
    assert (nf["value"], nf["numerator"], nf["denominator"]) == (0.5, 1, 2)


# ---------------------------------------------------------------- 字段值规范化
def test_values_match_normalization():
    assert values_match("北京", " 北京 ")
    assert values_match(8, "8")
    assert values_match(8.0, 8)
    assert values_match(["a", "b"], ["B ", "a"])
    assert not values_match("北京", "上海")
    assert not values_match(None, "北京")
    assert not values_match("", "北京")


# ---------------------------------------------------------------- MetricReport 组装
def test_build_metric_report_fields():
    t_base = make_trace("p1", "info_first", "baseline", ready_turn=3)
    t_err = make_trace("p_err", "drip_feed", "baseline", terminal_reason="conversation_error")
    t_guided = make_trace("p2", "drip_feed", "guided", ready_turn=2)
    t_manual = make_trace(
        "p_manual", "destination_open", "guided", needs_manual_review=True,
        consistency_warnings=["evidence mismatch"],
    )
    report = build_metric_report(
        {"baseline": [t_base, t_err], "guided": [t_guided, t_manual]},
        benchmark_id="g1-personas",
        evidence_level="scripted_logic",
        created_at="2026-12-24T00:00:00Z",
    )
    assert report["report_version"] == "guidance-eval.v1"
    assert report["benchmark_id"] == "g1-personas"
    assert report["evidence_level"] == "scripted_logic"
    assert report["created_at"] == "2026-12-24T00:00:00Z"
    assert report["run_fingerprint"].startswith("sha256:")
    assert report["strategies"] == ["baseline", "guided"]
    assert report["personas"]["total"] == 4
    assert report["personas"]["by_style"]["info_first"] == 1
    assert report["personas"]["by_style"]["drip_feed"] == 2
    assert report["personas"]["by_style"]["destination_open"] == 1
    assert report["failed_scenario_ids"] == ["p_err", "p_manual"]
    assert any("p_manual" in w for w in report["warnings"])
    assert set(report["metrics"].keys()) == {"baseline", "guided"}
    for strat in ("baseline", "guided"):
        assert set(report["metrics"][strat].keys()) == set(LAYER_KEYS)
        layer = report["metrics"][strat]["overall"]
        for key in (
            "persona_count",
            "scenario_count",
            "ready_turns",
            "ready_turns_p50",
            "ready_turns_p90",
            "never_ready_rate",
            "new_facts_per_turn",
            "field_capture_rate",
            "field_pollution_rate",
            "invalid_question_rate",
            "patience_abandon_rate",
            "hard_constraint_violation_count",
            "ready_field_capture_rate",
        ):
            assert key in layer, key


def test_build_metric_report_determinism():
    traces = {
        "baseline": [make_trace("p1", "info_first", "baseline", ready_turn=2)],
        "guided": [make_trace("p1", "info_first", "guided", ready_turn=2)],
    }
    r1 = build_metric_report(traces, created_at="2026-12-24T00:00:00Z")
    r2 = build_metric_report(traces, created_at="2026-12-24T00:00:00Z")
    assert r1 == r2
    assert render_markdown(r1) == render_markdown(r2)


# ---------------------------------------------------------------- JSON → Markdown 数字一致
def test_markdown_numbers_match_json():
    traces = {
        "baseline": [
            make_trace("p1", "info_first", "baseline", ready_turn=2,
                       terminal_reason="ready_proposed"),
            make_trace("p2", "info_first", "baseline", ready_turn=None,
                       effective_turn_cap=6, terminal_reason="patience_exceeded"),
        ],
        "guided": [
            make_trace("p1", "info_first", "guided", ready_turn=2,
                       terminal_reason="ready_proposed"),
        ],
    }
    report = build_metric_report(traces, created_at="2026-12-24T00:00:00Z")
    md = render_markdown(report)

    assert "guidance-eval.v1" in md
    assert "g1-personas" in md
    # overall 层 never_ready_rate = 1/2 → Markdown 必须出现同一分数与同一数值
    base_overall = report["metrics"]["baseline"]["overall"]
    frac = f"({base_overall['never_ready_rate']['numerator']}/{base_overall['never_ready_rate']['denominator']})"
    assert frac in md
    assert f"never_ready_rate: {base_overall['never_ready_rate']['value']:.4f}" in md
    # P50/P90 数字一致
    assert f"ready_turns_p50: {base_overall['ready_turns_p50']}" in md
    assert f"ready_turns_p90: {base_overall['ready_turns_p90']}" in md
    # 每个策略、每个分层标题都在
    for strat in report["strategies"]:
        assert f"## {strat}" in md
        for layer in LAYER_KEYS:
            assert f"### {layer}" in md
    # 硬约束计数一致
    assert (
        f"hard_constraint_violation_count: "
        f"{base_overall['hard_constraint_violation_count']}" in md
    )
