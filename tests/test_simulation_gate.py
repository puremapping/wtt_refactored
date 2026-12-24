"""US3 / T025：发布门禁纯函数 tests。

规则引用：specs/004-dialogue-guidance-eval/data-model.md §8（GateResult / GateFailure / §8.1 默认门禁）
契约引用：specs/004-dialogue-guidance-eval/contracts/guidance-eval-contracts.md C7
  - 纯函数：同输入同输出
  - 空样本 / 缺失分层 / Manual review 未清一律不通过
  - 阈值可显式覆盖，但不得跳过空样本检查

合成报告形状（gate.py 文档同步声明）：
  report = {
      "metrics": {"baseline": {layer...}, "candidate": {layer...}},  # 候选键也接受 "guided"
      "manual_review_persona_ids": [...],       # 可选
      "failed_scenario_ids": [...],             # 可选
  }
  layer = {
      "persona_count": int,
      "field_pollution_rate": {"value": float, ...} 或 float,
      "hard_constraint_violation_count": int,
      "invalid_question_rate": {...} 或 float,
      "ready_turns_p50": float | None,
      "persona_ids": [...],                                 # 可选
      "hard_constraint_violation_persona_ids": [...],       # 可选
      "polluted_persona_ids": [...],                        # 可选
      "manual_review_persona_ids": [...],                   # 可选
  }
"""

STYLES = ("info_first", "drip_feed", "destination_open", "change_or_adversarial")

PERSONA_IDS = {
    "info_first": [f"info_{i:02d}" for i in range(1, 7)],
    "drip_feed": [f"drip_{i:02d}" for i in range(1, 7)],
    "destination_open": [f"dest_{i:02d}" for i in range(1, 7)],
    "change_or_adversarial": [f"adv_{i:02d}" for i in range(1, 7)],
}


def ratio(value, num=0, den=1):
    return {"value": value, "numerator": num, "denominator": den, "sample_size": num}


def style_layer(style, count=6, pollution=0.05, violations=0, invalid_q=0.4, p50=7.0, ids=None):
    return {
        "persona_count": count,
        "scenario_count": count,
        "field_pollution_rate": ratio(pollution, round(pollution * count), count),
        "hard_constraint_violation_count": violations,
        "invalid_question_rate": ratio(invalid_q, round(invalid_q * count), count),
        "ready_turns_p50": p50,
        "persona_ids": list(ids if ids is not None else PERSONA_IDS[style][:count]),
    }


def strategy_metrics(styles=None, **layer_kw):
    """构造一份分层指标 dict；styles=None 表示 4 层齐全。"""
    out = {"overall": style_layer("info_first", count=24 if styles is None else sum(styles.values()), **{"p50": 7.0})}
    if styles is None:
        for s in STYLES:
            out[s] = style_layer(s, **layer_kw)
    else:
        for s, count in styles.items():
            out[s] = style_layer(s, count=count, ids=PERSONA_IDS[s][:count], **layer_kw)
    return out


def make_report(baseline=None, candidate=None, candidate_key="candidate", **extra):
    # 默认候选报告：除无效提问率（0.40 → 0.05，下降 87.5%）外与 baseline 持平，
    # 即一条除目标改进指标外“全部不退步”的干净通过报告
    report = {
        "report_version": "guidance-eval.v1",
        "metrics": {
            "baseline": baseline if baseline is not None else strategy_metrics(),
        },
    }
    report["metrics"][candidate_key] = (
        candidate if candidate is not None else strategy_metrics(invalid_q=0.05)
    )
    report.update(extra)
    return report


# ---------------------------------------------------------------------------
# 正常通过 + GateResult 形状
# ---------------------------------------------------------------------------


def test_pass_report_full_green():
    from app.services.conversation.simulation.gate import evaluate_gate

    result = evaluate_gate(make_report())
    assert result["passed"] is True
    assert result["failures"] == []
    assert result["affected_persona_ids"] == []
    assert result["gate_version"] == "guidance-gate.v1"
    # details 里要有 baseline/candidate 双方摘要（§8 GateResult.details）
    assert set(result["details"]) == {"baseline", "candidate"}


def test_pass_with_guided_candidate_key_and_equal_pollution_and_p50():
    from app.services.conversation.simulation.gate import evaluate_gate

    # 候选键用 "guided"；污染率与 baseline 完全持平（允许误差 0pp）、P50 相等 → 均不退步
    result = evaluate_gate(make_report(candidate_key="guided"))
    assert result["passed"] is True
    assert result["failures"] == []


def test_gate_result_failure_entry_shape():
    from app.services.conversation.simulation.gate import evaluate_gate

    report = make_report(candidate=strategy_metrics({"info_first": 6, "drip_feed": 6, "destination_open": 6,
                                                     "change_or_adversarial": 3}))
    result = evaluate_gate(report)
    assert result["passed"] is False
    failure = next(f for f in result["failures"] if f["rule"] == "sample_size.style.change_or_adversarial")
    assert set(failure) == {"rule", "expected", "actual"}
    assert failure["expected"] == ">=4"
    assert failure["actual"] == 3


# ---------------------------------------------------------------------------
# 样本量与分层覆盖
# ---------------------------------------------------------------------------


def test_empty_samples_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    report = make_report(baseline=strategy_metrics(), candidate=strategy_metrics({}))
    result = evaluate_gate(report)
    assert result["passed"] is False
    rules = {f["rule"] for f in result["failures"]}
    assert "sample_size.total" in rules
    total = next(f for f in result["failures"] if f["rule"] == "sample_size.total")
    assert total["actual"] == 0
    # 空样本时 4 层全部缺失也要逐层点名
    for s in STYLES:
        assert f"style_layer.missing.{s}" in rules
        assert f"sample_size.style.{s}" in rules


def test_total_samples_below_20_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    # 4 层各 3 个 = 12 < 20
    candidate = strategy_metrics({s: 3 for s in STYLES})
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    total = next(f for f in result["failures"] if f["rule"] == "sample_size.total")
    assert total["expected"] == ">=20"
    assert total["actual"] == 12


def test_missing_style_layer_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics({s: 6 for s in STYLES})
    candidate.pop("destination_open")
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    rules = {f["rule"] for f in result["failures"]}
    assert "style_layer.missing.destination_open" in rules
    assert "sample_size.style.destination_open" in rules
    missing = next(f for f in result["failures"] if f["rule"] == "style_layer.missing.destination_open")
    assert missing["expected"] == "存在"
    assert missing["actual"] == "缺失"
    # 缺层受影响 persona 指向该层已知 persona_ids
    assert "dest_01" in result["affected_persona_ids"]


def test_style_layer_sample_below_4_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics({"info_first": 7, "drip_feed": 7, "destination_open": 6,
                                  "change_or_adversarial": 3})
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    failure = next(f for f in result["failures"] if f["rule"] == "sample_size.style.change_or_adversarial")
    assert failure["expected"] == ">=4"
    assert failure["actual"] == 3


# ---------------------------------------------------------------------------
# 硬约束 / 画像污染 / 目的地开放无效提问 / ready P50
# ---------------------------------------------------------------------------


def test_hard_constraint_violation_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics(invalid_q=0.05)
    candidate["overall"]["hard_constraint_violation_count"] = 2
    candidate["drip_feed"]["hard_constraint_violation_count"] = 2
    candidate["drip_feed"]["hard_constraint_violation_persona_ids"] = ["drip_02", "drip_05"]
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    failure = next(f for f in result["failures"] if f["rule"] == "hard_constraint.violation_count")
    assert failure["expected"] == "==0"
    assert failure["actual"] == 2
    assert result["affected_persona_ids"] == ["drip_02", "drip_05"]


def test_pollution_rate_higher_than_baseline_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics(pollution=0.20)
    candidate["overall"]["field_pollution_rate"] = ratio(0.20, 5, 24)
    candidate["info_first"]["polluted_persona_ids"] = ["info_03"]
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    failure = next(f for f in result["failures"] if f["rule"] == "pollution.field_pollution_rate")
    assert "0.2" in failure["actual"] and "0.05" in failure["actual"]
    assert "info_03" in result["affected_persona_ids"]


def test_invalid_question_reduction_below_80pct_and_not_zero_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    # baseline 0.40 → candidate 0.30：下降仅 25%，且未归零
    candidate = strategy_metrics(invalid_q=0.3)
    candidate["destination_open"]["invalid_question_rate"] = ratio(0.30, 3, 10)
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    failure = next(f for f in result["failures"]
                   if f["rule"] == "destination_open.invalid_question_reduction")
    assert failure["expected"] == ">=80% 或归零"
    assert "25" in failure["actual"]


def test_invalid_question_reduction_exact_80pct_passes():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics(invalid_q=0.08)  # 0.40 → 0.08 恰好 80%
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is True
    assert result["failures"] == []


def test_invalid_question_reaches_zero_passes_even_if_reduction_below_80():
    from app.services.conversation.simulation.gate import evaluate_gate

    # 下降 60% 但归零 → 通过（“或降到 0”）
    candidate = strategy_metrics(invalid_q=0.0)
    candidate["destination_open"]["invalid_question_rate"] = ratio(0.0, 0, 10)
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is True
    assert result["failures"] == []


def test_p50_regression_in_drip_feed_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics(p50=7.0)
    candidate["drip_feed"]["ready_turns_p50"] = 8.0
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    failure = next(f for f in result["failures"] if f["rule"] == "ready_efficiency.p50.drip_feed")
    assert failure["expected"] == "<=baseline"
    assert "8" in failure["actual"] and "7" in failure["actual"]
    assert "drip_01" in result["affected_persona_ids"]


def test_p50_regression_in_destination_open_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics(p50=7.0)
    candidate["destination_open"]["ready_turns_p50"] = 9.0
    result = evaluate_gate(make_report(candidate=candidate))
    assert result["passed"] is False
    assert any(f["rule"] == "ready_efficiency.p50.destination_open" for f in result["failures"])


# ---------------------------------------------------------------------------
# 干净证据：needs_manual_review 未复核样本
# ---------------------------------------------------------------------------


def test_manual_review_samples_rejected():
    from app.services.conversation.simulation.gate import evaluate_gate

    result = evaluate_gate(make_report(manual_review_persona_ids=["dest_04", "dest_06", "drip_01"]))
    assert result["passed"] is False
    failure = next(f for f in result["failures"] if f["rule"] == "evidence.manual_review")
    assert failure["expected"] == "0"
    assert failure["actual"] == 3
    assert result["affected_persona_ids"] == ["dest_04", "dest_06", "drip_01"]


# ---------------------------------------------------------------------------
# 阈值覆盖合法性（C7：可覆盖阈值，但不得跳过空样本检查）
# ---------------------------------------------------------------------------


def test_legal_threshold_override_respected():
    from app.services.conversation.simulation.gate import evaluate_gate

    # 抬高总样本门槛到 30：24 个样本原本够 20，现在不满足 → 应按新阈值拒绝
    result = evaluate_gate(make_report(), gate_config={"min_total_samples": 30})
    assert result["passed"] is False
    total = next(f for f in result["failures"] if f["rule"] == "sample_size.total")
    assert total["expected"] == ">=30"

    # 放宽无效提问下降阈值到 0.7：0.40 → 0.30（下降 25% < 0.7）仍拒绝，证明覆盖生效
    result2 = evaluate_gate(make_report(candidate=strategy_metrics(invalid_q=0.3)),
                            gate_config={"invalid_question_reduction": 0.7})
    assert result2["passed"] is False
    assert any(f["rule"] == "destination_open.invalid_question_reduction" for f in result2["failures"])


def test_illegal_threshold_override_cannot_skip_empty_sample_check():
    from app.services.conversation.simulation.gate import evaluate_gate

    # 试图把总样本门槛改成 0 来跳过空样本检查 → 非法，门禁不通过
    result = evaluate_gate(make_report(baseline=strategy_metrics(), candidate=strategy_metrics({})),
                           gate_config={"min_total_samples": 0})
    assert result["passed"] is False
    assert any(f["rule"] == "config.illegal_override" for f in result["failures"])
    assert any(f["rule"] == "sample_size.total" for f in result["failures"])

    # 每层最小样本也不能改成 0
    result2 = evaluate_gate(make_report(), gate_config={"min_style_samples": 0})
    assert result2["passed"] is False
    assert any(f["rule"] == "config.illegal_override" for f in result2["failures"])

    # 未知键同样视为非法覆盖
    result3 = evaluate_gate(make_report(), gate_config={"no_such_threshold": 1})
    assert result3["passed"] is False
    assert any(f["rule"] == "config.illegal_override" for f in result3["failures"])


# ---------------------------------------------------------------------------
# 纯函数确定性 + 受影响 persona 去重排序
# ---------------------------------------------------------------------------


def test_pure_function_deterministic_same_input_same_output():
    import copy

    from app.services.conversation.simulation.gate import evaluate_gate

    report = make_report(
        candidate=strategy_metrics(pollution=0.20, invalid_q=0.3, p50=8.0, violations=1),
        manual_review_persona_ids=["dest_04"],
    )
    a = evaluate_gate(copy.deepcopy(report))
    b = evaluate_gate(copy.deepcopy(report))
    assert a == b
    assert json_dumps(a) == json_dumps(b)


def test_affected_persona_ids_deduped_and_sorted():
    from app.services.conversation.simulation.gate import evaluate_gate

    candidate = strategy_metrics(pollution=0.5, p50=9.0)
    candidate["destination_open"]["polluted_persona_ids"] = ["dest_02"]
    candidate["destination_open"]["persona_ids"] = ["dest_01", "dest_02", "dest_03"]
    candidate["drip_feed"]["ready_turns_p50"] = 9.0
    candidate["drip_feed"]["persona_ids"] = ["drip_01", "dest_02"]  # 故意与上面重叠
    result = evaluate_gate(make_report(candidate=candidate))
    ids = result["affected_persona_ids"]
    assert ids == sorted(set(ids))
    assert ids.count("dest_02") == 1


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def json_dumps(obj):
    import json

    return json.dumps(obj, sort_keys=True, ensure_ascii=False)
