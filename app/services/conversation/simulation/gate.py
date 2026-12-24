"""US3 / T026：策略发布门禁纯函数。

规则来源：specs/004-dialogue-guidance-eval/data-model.md §8（GateResult / GateFailure / §8.1 默认门禁）
契约来源：specs/004-dialogue-guidance-eval/contracts/guidance-eval-contracts.md C7 / FR-015

公开接口：
    evaluate_gate(report: dict, gate_config: dict | None = None) -> dict

纯函数约束：不读全局状态、不写文件、不用随机/时间；相同输入必得相同输出
（dict 形状的 GateResult，字段与 §8 JSON 完全一致，含 gate_version/passed/
failures/details/affected_persona_ids）。

---------------------------------------------------------------------
输入 report 的接受形状（两等价形式，文档化如下）：

1) MetricReport 形式（data-model.md §7.5）:
    {
      "metrics": {"baseline": {层名: layer, ...},
                  "candidate": {层名: layer, ...}},   # 候选键也接受 "guided"
      "manual_review_persona_ids": [...],   # 可选：needs_manual_review=true 未复核样本
      "failed_scenario_ids": [...],         # 可选：失败/异常 persona（§7.5）
    }
2) 平铺形式：report 本身就是 {"baseline": {层...}, "candidate": {层...}, ...}。

layer（分层指标，§7.2/§7.3）接受键：
    persona_count / sample_size / scenario_count   —— 样本量（取第一个存在的）
    field_pollution_rate                           —— 比率结构 §7.1 或裸数值
    hard_constraint_violation_count                —— 整数
    invalid_question_rate                          —— 比率结构或裸数值
    ready_turns_p50                                —— 数值或 null（n=0）
    persona_ids                                    —— 可选：该层覆盖的 persona
    hard_constraint_violation_persona_ids          —— 可选：违规样本
    polluted_persona_ids                           —— 可选：污染样本
    manual_review_persona_ids                      —— 可选：该层未复核样本

gate_config 可覆盖阈值（缺省用 §8.1 默认）：
    min_total_samples（int, >=1）                  默认 20
    min_style_samples（int, >=1）                  默认 4
    invalid_question_reduction（float, (0,1]）     默认 0.8
    pollution_tolerance（float, [0,1]）            默认 0.0（0 个绝对百分点）
非法覆盖（越界/类型错误/未知键，包括试图把样本门槛改成 0 来跳过空样本检查）
一律输出 rule="config.illegal_override" 的失败项并回退默认阈值继续评估，
门禁必不通过 —— 覆盖阈值合法，但不得跳过空样本/分层检查（C7）。

§8.1 规则与 GateFailure.rule 命名：
    sample_size.total                            总样本 >= 20
    style_layer.missing.<style>                  4 层必须存在
    sample_size.style.<style>                    每层 >= 4（缺层时 actual=0）
    hard_constraint.violation_count[.<style>]    candidate 违规数 == 0
    pollution.field_pollution_rate[.<style>]     candidate 不高于 baseline（0pp 容差）
    destination_open.invalid_question_reduction  相对 baseline 下降 >=80% 或归零
    ready_efficiency.p50.<style>                 drip_feed / destination_open 的
                                                 ready P50 不高于 baseline
    evidence.manual_review                       未复核样本数必须为 0
    report.missing_baseline                      baseline 指标缺失（比较规则跳过）
    config.illegal_override                      非法阈值覆盖

affected_persona_ids 收集口径（去重 + 排序）：
    样本量类失败 → 该层 persona_ids（总样本失败 → 全部层）；
    硬约束 → 违规 persona_ids；污染 → polluted_persona_ids；
    无效提问 / P50 → 对应层 persona_ids；未复核 → 未复核样本本身；
    门禁不通过时 failed_scenario_ids 一并并入。
"""

from __future__ import annotations

GATE_VERSION = "guidance-gate.v1"

REQUIRED_STYLES = ("info_first", "drip_feed", "destination_open", "change_or_adversarial")
P50_RULE_STYLES = ("drip_feed", "destination_open")

DEFAULT_CONFIG: dict = {
    "min_total_samples": 20,
    "min_style_samples": 4,
    "invalid_question_reduction": 0.8,
    "pollution_tolerance": 0.0,
}

# 比较用浮点容差：仅抵消二进制浮点表示误差，不构成实质阈值放宽
_EPS = 1e-9


def evaluate_gate(report: dict, gate_config: dict | None = None) -> dict:
    """按 §8.1 对合成/真实评估报告做发布门禁判定，返回 §8 GateResult JSON dict。"""
    report = report if isinstance(report, dict) else {}

    cfg, illegal_reason = _resolve_config(gate_config)

    baseline, candidate, has_baseline = _extract_strategies(report)
    failures: list[dict] = []
    affected: set[str] = set()

    # ---- 非法阈值覆盖：记录失败项，但回退默认阈值继续评估（空样本检查不可跳过）----
    if illegal_reason:
        failures.append(
            {"rule": "config.illegal_override", "expected": "合法门禁配置", "actual": illegal_reason}
        )

    # ---- baseline 指标缺失 ----
    if not has_baseline:
        failures.append(
            {"rule": "report.missing_baseline", "expected": "存在 baseline 指标", "actual": "缺失"}
        )

    # ---- 规则 1：总样本量 >= min_total_samples ----
    total_samples = _total_sample_count(candidate)
    if total_samples < cfg["min_total_samples"]:
        failures.append(
            {
                "rule": "sample_size.total",
                "expected": f">={cfg['min_total_samples']}",
                "actual": total_samples,
            }
        )
        affected |= _all_layer_persona_ids(candidate)

    # ---- 规则 2：4 个风格层均存在且每层 >= min_style_samples ----
    for style in REQUIRED_STYLES:
        layer = candidate.get(style)
        if not isinstance(layer, dict):
            failures.append(
                {"rule": f"style_layer.missing.{style}", "expected": "存在", "actual": "缺失"}
            )
        count = _sample_count(layer)
        if count < cfg["min_style_samples"]:
            failures.append(
                {
                    "rule": f"sample_size.style.{style}",
                    "expected": f">={cfg['min_style_samples']}",
                    "actual": count,
                }
            )
            # 缺层/样本不足时，受影响 persona 从 candidate 与 baseline 对应层回溯
            affected |= _persona_ids(layer) | _persona_ids(baseline.get(style))

    # ---- 规则 3：candidate 硬约束违规数 == 0（总体 + 逐层）----
    overall_layer = candidate.get("overall")
    overall_violations = _int_metric(
        overall_layer.get("hard_constraint_violation_count") if isinstance(overall_layer, dict) else 0
    )
    if overall_violations > 0:
        failures.append(
            {"rule": "hard_constraint.violation_count", "expected": "==0", "actual": overall_violations}
        )
        for style in REQUIRED_STYLES:
            affected |= _violation_persona_ids(candidate.get(style))
    for style in REQUIRED_STYLES:
        layer = candidate.get(style)
        if not isinstance(layer, dict):
            continue
        layer_violations = _int_metric(layer.get("hard_constraint_violation_count"))
        if layer_violations > 0:
            failures.append(
                {
                    "rule": f"hard_constraint.violation_count.{style}",
                    "expected": "==0",
                    "actual": layer_violations,
                }
            )
            affected |= _violation_persona_ids(layer)

    # ---- 比较类规则：需要 baseline 存在 ----
    if has_baseline:
        # ---- 规则 4：画像污染率不高于 baseline（总体 + 逐层，容差 pollution_tolerance）----
        for name in ("overall", *REQUIRED_STYLES):
            cand_v = _value(_layer(candidate, name).get("field_pollution_rate"))
            base_v = _value(_layer(baseline, name).get("field_pollution_rate"))
            if cand_v is None or base_v is None:
                continue
            if cand_v > base_v + cfg["pollution_tolerance"] + _EPS:
                rule = "pollution.field_pollution_rate"
                if name != "overall":
                    rule += f".{name}"
                failures.append(
                    {
                        "rule": rule,
                        "expected": f"<=baseline(+{cfg['pollution_tolerance']:.0f}pp)",
                        "actual": f"candidate={cand_v:.4f}, baseline={base_v:.4f}",
                    }
                )
                affected |= _polluted_persona_ids(candidate.get(name))

        # ---- 规则 5：destination_open 无效提问率相对下降 >= 阈值 或 归零 ----
        cand_iv = _value(_layer(candidate, "destination_open").get("invalid_question_rate"))
        base_iv = _value(_layer(baseline, "destination_open").get("invalid_question_rate"))
        if cand_iv is not None and base_iv is not None:
            reduction = (base_iv - cand_iv) / base_iv if base_iv > 0 else None
            reached_zero = cand_iv <= _EPS
            if not reached_zero and (reduction is None or reduction < cfg["invalid_question_reduction"] - _EPS):
                if base_iv > 0:
                    actual = f"{reduction * 100:.1f}%"
                else:
                    actual = f"candidate={cand_iv:.4f}, baseline=0"
                failures.append(
                    {
                        "rule": "destination_open.invalid_question_reduction",
                        "expected": ">=80% 或归零"
                        if cfg["invalid_question_reduction"] == DEFAULT_CONFIG["invalid_question_reduction"]
                        else f">={cfg['invalid_question_reduction'] * 100:.0f}% 或归零",
                        "actual": actual,
                    }
                )
                affected |= _persona_ids(candidate.get("destination_open"))

        # ---- 规则 6：drip_feed / destination_open 的 ready P50 不高于 baseline ----
        for style in P50_RULE_STYLES:
            cand_p = _p50(candidate.get(style, {}).get("ready_turns_p50"))
            base_p = _p50(baseline.get(style, {}).get("ready_turns_p50"))
            if cand_p is None or base_p is None:
                continue  # P50 为 null（n=0）时由样本量规则拒绝，此处跳过比较
            if cand_p > base_p + _EPS:
                failures.append(
                    {
                        "rule": f"ready_efficiency.p50.{style}",
                        "expected": "<=baseline",
                        "actual": f"candidate={cand_p:g}, baseline={base_p:g}",
                    }
                )
                affected |= _persona_ids(candidate.get(style))

    # ---- 规则 7：干净证据 —— 存在 needs_manual_review=true 未复核样本则不通过 ----
    manual_ids = _manual_review_ids(report, baseline, candidate)
    if manual_ids:
        failures.append(
            {"rule": "evidence.manual_review", "expected": "0", "actual": len(manual_ids)}
        )
        affected |= manual_ids

    # ---- 受影响 persona：门禁不通过时并入失败/异常样本（§7.5 failed_scenario_ids）----
    if failures:
        affected |= _str_ids(report.get("failed_scenario_ids"))

    passed = not failures
    return {
        "gate_version": GATE_VERSION,
        "passed": passed,
        "failures": failures,
        "details": {
            "baseline": _summarize(baseline),
            "candidate": _summarize(candidate),
        },
        "affected_persona_ids": sorted(affected),
    }


# ---------------------------------------------------------------------------
# 内部辅助（全部为纯函数）
# ---------------------------------------------------------------------------


def _resolve_config(overrides) -> tuple[dict, str | None]:
    """校验阈值覆盖；返回 (生效配置, 非法原因或 None)。非法时回退默认值。"""
    if overrides is None:
        return dict(DEFAULT_CONFIG), None
    if not isinstance(overrides, dict):
        return dict(DEFAULT_CONFIG), f"gate_config 必须为 dict，实际为 {type(overrides).__name__}"
    for key, val in overrides.items():
        if key not in DEFAULT_CONFIG:
            return dict(DEFAULT_CONFIG), f"未知门禁配置键: {key!r}"
        if not _valid_override(key, val):
            return dict(DEFAULT_CONFIG), f"非法覆盖 {key}={val!r}（不得跳过空样本/分层检查）"
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(overrides)
    return cfg, None


def _valid_override(key, val) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    if key in ("min_total_samples", "min_style_samples"):
        # >=1：把样本门槛改成 0 视为试图跳过空样本检查，非法
        return int(val) == val and val >= 1
    if key == "invalid_question_reduction":
        return 0 < float(val) <= 1
    if key == "pollution_tolerance":
        return 0 <= float(val) <= 1
    return False


def _extract_strategies(report) -> tuple[dict, dict, bool]:
    """从 report 提取 (baseline 层集, candidate 层集, baseline 是否存在)。"""
    metrics = report.get("metrics")
    if not isinstance(metrics, dict):
        metrics = report  # 平铺形式
    baseline = metrics.get("baseline")
    has_baseline = isinstance(baseline, dict)
    candidate = metrics.get("candidate")
    if not isinstance(candidate, dict):
        candidate = metrics.get("guided")
    if not isinstance(candidate, dict):
        candidate = {}
    return (baseline if has_baseline else {}), candidate, has_baseline


def _sample_count(layer) -> int:
    if not isinstance(layer, dict):
        return 0
    for key in ("persona_count", "sample_size", "scenario_count"):
        v = layer.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(v)
    return 0


def _total_sample_count(candidate: dict) -> int:
    overall = candidate.get("overall")
    if isinstance(overall, dict) and any(
        k in overall for k in ("persona_count", "sample_size", "scenario_count")
    ):
        return _sample_count(overall)
    return sum(_sample_count(candidate.get(style)) for style in REQUIRED_STYLES)


def _value(metric) -> float | None:
    """比率结构（§7.1）或裸数值 → float；缺失/非法返回 None。"""
    if isinstance(metric, dict):
        metric = metric.get("value")
    if isinstance(metric, bool) or not isinstance(metric, (int, float)):
        return None
    return float(metric)


def _int_metric(metric) -> int:
    if isinstance(metric, bool) or not isinstance(metric, (int, float)):
        return 0
    return int(metric)


def _p50(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _layer(metrics: dict, name) -> dict:
    """取层字典；键不存在或值为 None 时返回空 dict，避免 .get 链上出现 None。"""
    layer = metrics.get(name)
    return layer if isinstance(layer, dict) else {}


def _str_ids(v) -> set[str]:
    if not isinstance(v, (list, tuple)):
        return set()
    return {str(x) for x in v if isinstance(x, str) and x}


def _persona_ids(layer) -> set[str]:
    if not isinstance(layer, dict):
        return set()
    return _str_ids(layer.get("persona_ids"))


def _violation_persona_ids(layer) -> set[str]:
    if not isinstance(layer, dict):
        return set()
    return _str_ids(layer.get("hard_constraint_violation_persona_ids"))


def _polluted_persona_ids(layer) -> set[str]:
    if not isinstance(layer, dict):
        return set()
    return _str_ids(layer.get("polluted_persona_ids"))


def _all_layer_persona_ids(candidate: dict) -> set[str]:
    out: set[str] = set()
    for name in ("overall", *REQUIRED_STYLES):
        out |= _persona_ids(candidate.get(name))
    return out


def _manual_review_ids(report: dict, baseline: dict, candidate: dict) -> set[str]:
    out = _str_ids(report.get("manual_review_persona_ids"))
    for strategy in (baseline, candidate):
        for name in ("overall", *REQUIRED_STYLES):
            layer = strategy.get(name)
            if isinstance(layer, dict):
                out |= _str_ids(layer.get("manual_review_persona_ids"))
    return out


def _summarize(strategy_metrics: dict) -> dict:
    """details 摘要：总体 + 各风格层的关键指标值（确定性顺序）。"""
    out: dict = {}
    for name in ("overall", *REQUIRED_STYLES):
        layer = strategy_metrics.get(name)
        if not isinstance(layer, dict):
            continue
        out[name] = {
            "persona_count": _sample_count(layer),
            "field_pollution_rate": _value(layer.get("field_pollution_rate")),
            "hard_constraint_violation_count": _int_metric(
                layer.get("hard_constraint_violation_count")
            ),
            "invalid_question_rate": _value(layer.get("invalid_question_rate")),
            "ready_turns_p50": _p50(layer.get("ready_turns_p50")),
        }
    return out
