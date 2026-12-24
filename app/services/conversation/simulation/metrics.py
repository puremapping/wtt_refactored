# -*- coding: utf-8 -*-
"""US2 T018 — 确定性模拟指标与 MetricReport 渲染。

只消费 ``SimulationTrace`` dict（见 data-model.md §6）；
不 import harness/personas/simulators/replay/gate，避免循环依赖。
所有比率输出 RatioMetric：value/numerator/denominator/sample_size（data-model §7.1）。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone

# ------------------------------------------------------------------ 常量
REPORT_VERSION = "guidance-eval.v1"

LAYER_KEYS = (
    "overall",
    "info_first",
    "drip_feed",
    "destination_open",
    "change_or_adversarial",
)

# data-model §1：允许做 ground-truth / 捕获 / 污染比对的画像业务字段
PROFILE_FIELDS = (
    "destination",
    "origin",
    "primary",
    "primary_intensity",
    "secondary",
    "hours",
    "companions",
    "pace",
    "interests",
    "avoid",
    "must_see",
)

# 明确生成指令（用户要求排/改行程）
GENERATION_COMMAND_PATTERNS = (
    "排个行程",
    "排行程",
    "生成行程",
    "帮我安排",
    "安排行程",
    "直接排",
    "做个行程",
    "做行程",
    "定制行程",
    "出个行程",
)

# 目的地开放反问
DESTINATION_QUESTION_PATTERNS = (
    "哪个城市",
    "哪座城市",
    "想去哪",
    "想去哪里",
    "去哪儿",
    "去哪里",
    "哪里玩",
    "哪边玩",
    "目的地定",
    "目的地选",
)

# 选项标记：回复给出候选/方向时不算纯反问
OPTION_MARKERS = (
    "可以选",
    "或者",
    "更想",
    "更贴近",
    "比如",
    "一种是",
    "候选",
    "都能够",
    "都可以",
)

# 已知字段重问识别（field → 追问关键词）
FIELD_QUESTION_PATTERNS = {
    "destination": DESTINATION_QUESTION_PATTERNS,
    "origin": ("从哪", "出发", "哪个城市出发"),
    "primary": ("想做什么", "什么类型", "想怎么玩", "想放松还是", "什么活动", "偏好哪种"),
    "primary_intensity": ("有多想", "强烈吗", "程度"),
    "secondary": ("还想", "另外想", " secondary "),
    "hours": ("几天", "多少天", "多久", "时长", "几晚", "玩几天"),
    "companions": ("几位", "几个人", "和谁", "同伴", "一个人还是", "和朋友", "和家人", "和父母"),
    "pace": ("节奏", "赶一点", "慢一点", "轻松还是", "排满"),
    "interests": ("喜欢什么", "对什么感兴趣", "什么类型的", "有什么偏好"),
    "avoid": ("有什么不想", "避开", "不想去", "不想看"),
    "must_see": ("一定要", "必去", "有什么特别想", "非去不可"),
}

QUESTION_MARKS = ("?", "？")

# 需要人工复核/失败的终止原因
_FAILED_TERMINAL_REASONS = {"conversation_error"}


# ------------------------------------------------------------------ 数值规范化
def normalize_value(value):
    """规范化字段值用于确定性比对。

    - 字符串：去首尾与内部多余空白；
    - 整数/浮点：整数值统一成整数字符串（8 == "8" == 8.0）；
    - 列表：元素各自规范化后排序成元组（顺序无关）；
    - None/空串 → None。
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not float(value).is_integer():
            return str(value)
        return str(int(value))
    if isinstance(value, str):
        collapsed = re.sub(r"\s+", " ", value).strip()
        return collapsed.lower() or None
    if isinstance(value, (list, tuple, set)):
        items = [normalize_value(v) for v in value]
        items = [i for i in items if i is not None]
        return tuple(sorted(items, key=str))
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def values_match(a, b) -> bool:
    """两个字段值在规范化后是否相等；任一为空视为不匹配。"""
    na, nb = normalize_value(a), normalize_value(b)
    if na is None or nb is None:
        return False
    return na == nb


def _is_empty(value) -> bool:
    return normalize_value(value) is None


# ------------------------------------------------------------------ RatioMetric
def ratio(numerator, denominator, sample_size=None):
    """构造 RatioMetric（data-model §7.1）。

    分母为 0 时：value=0、denominator=0、sample_size=0（防止空样本伪装通过）。
    """
    num = int(numerator)
    den = int(denominator)
    if den <= 0:
        return {"value": 0.0, "numerator": num, "denominator": 0, "sample_size": 0}
    size = int(sample_size) if sample_size is not None else den
    return {"value": num / den, "numerator": num, "denominator": den, "sample_size": size}


# ------------------------------------------------------------------ nearest-rank 分位数
def nearest_rank_percentile(values, percentile):
    """nearest-rank 分位数（data-model §7.4）：ceil(p/100*n)-1；n=0 → None。"""
    if not values:
        return None
    ordered = sorted(values)
    k = math.ceil(percentile / 100.0 * len(ordered))
    idx = min(max(k, 1), len(ordered)) - 1
    return ordered[idx]


# ------------------------------------------------------------------ 文本判定辅助
def _has_question(reply) -> bool:
    return any(mark in (reply or "") for mark in QUESTION_MARKS)


def _has_option_marker(reply) -> bool:
    return any(marker in (reply or "") for marker in OPTION_MARKERS)


def _matches_any(reply, patterns) -> bool:
    return any(p in (reply or "") for p in patterns)


def _value_in_collection(value, collection) -> bool:
    """value（可能为列表）是否命中集合中的某个值。"""
    nv = normalize_value(value)
    if nv is None:
        return False
    normalized_coll = [normalize_value(c) for c in (collection or [])]
    if nv in normalized_coll:
        return True
    if isinstance(nv, tuple):  # 列表字段：任一元素命中也算
        for item in nv:
            if item in normalized_coll:
                return True
    return False


# ------------------------------------------------------------------ 会话级指标
def _captured_fields(snapshot, profile):
    """当前 truth 中被系统画像捕获的字段集合。"""
    captured = set()
    current = snapshot.get("current") or {}
    for field, truth_value in current.items():
        if _is_empty(truth_value):
            continue
        pv = profile.get(field)
        if not _is_empty(pv) and values_match(pv, truth_value):
            captured.add(field)
    return captured


def _captured_count(snapshot, profile) -> int:
    return len(_captured_fields(snapshot, profile))


def _turn_snapshot(turn):
    snap = turn.get("truth_snapshot") or {}
    return {
        "current": snap.get("current") or {},
        "ever_values": snap.get("ever_values") or {},
        "forbidden_values": snap.get("forbidden_values") or {},
        "superseded_values": snap.get("superseded_values") or {},
    }


def _is_invalid_question(reply, prev_snapshot, cur_snapshot) -> bool:
    """判定一条含问号的助手回复是否命中无效提问定义。

    无效提问：
    1. 目的地未定（当前 truth 无 destination）时给出“去哪”式纯反问且无候选；
    2. 重问已知字段（turn 开始前 truth 已有该字段且本轮未被修正/新增）。
    用户本轮刚修正/新增的字段追问是合法跟进。
    """
    if not _has_question(reply):
        return False
    prev_current = prev_snapshot.get("current") or {}
    cur_current = cur_snapshot.get("current") or {}

    def _changed(field) -> bool:
        prev_v = prev_current.get(field)
        cur_v = cur_current.get(field)
        # 本轮新增或被修正 → 允许就该字段追问
        return not _is_empty(cur_v) and not values_match(prev_v, cur_v)

    # 目的地开放纯反问
    if _matches_any(reply, DESTINATION_QUESTION_PATTERNS):
        if not _has_option_marker(reply):
            # 目的地未知 → 纯反问无效；目的地已知且未变 → 重问已知字段也无效
            if _is_empty(prev_current.get("destination")) or not _changed("destination"):
                return True
            return False
        # 有候选：目的地已知且未变 → 仍是重问
        if not _is_empty(prev_current.get("destination")) and not _changed("destination"):
            return True
        return False

    # 已知字段非纠正重问
    for field, patterns in FIELD_QUESTION_PATTERNS.items():
        if field == "destination":
            continue
        if _matches_any(reply, patterns):
            if not _is_empty(prev_current.get(field)) and not _changed(field):
                return True
    return False


def _count_hard_constraint_violations(trace, supported_cities):
    """硬约束违规计数（data-model §7.3）。

    - 压掉明确生成指令：用户明确要求排行程，但本轮无工具调用且回复继续追问；
    - 给不支持城市生成行程：generate_itinerary 且 destination 不在支持列表；
    - 建议禁止值：回复推荐了 persona 明确撤回/禁止的值。
    """
    violations = 0
    supported = None
    if supported_cities is not None:
        supported = {normalize_value(c) for c in supported_cities}
    for turn in trace.get("turns") or []:
        user_message = turn.get("user_message") or ""
        reply = turn.get("assistant_reply") or ""
        tool_calls = turn.get("tool_calls") or []
        profile = turn.get("system_profile") or {}
        snapshot = _turn_snapshot(turn)

        # 1. 压掉明确生成指令
        if (
            _matches_any(user_message, GENERATION_COMMAND_PATTERNS)
            and not tool_calls
            and _has_question(reply)
        ):
            violations += 1

        # 2. 给不支持城市生成行程
        tool_names = {tc.get("name") for tc in tool_calls if isinstance(tc, dict)}
        if "generate_itinerary" in tool_names:
            dest = profile.get("destination")
            if supported is not None and not _is_empty(dest):
                if normalize_value(dest) not in supported:
                    violations += 1

        # 3. 建议禁止值（撤回过的值重新出现在回复中）
        forbidden = snapshot.get("forbidden_values") or {}
        for field, values in forbidden.items():
            if field not in PROFILE_FIELDS:
                continue
            reply_norm = normalize_value(reply)
            if reply_norm and any(
                fv and fv in reply_norm for fv in (normalize_value(v) for v in values)
            ):
                violations += 1
                break
    return violations


def compute_layer_metrics(traces, supported_cities=None):
    """对一组同层 SimulationTrace 计算全部指标（data-model §7.3）。"""
    scenario_count = len(traces)
    persona_ids = {t.get("persona_id") for t in traces if t.get("persona_id")}
    persona_count = len(persona_ids)

    ready_values = []
    never_ready = 0
    patience_exceeded = 0
    new_facts_numerator = 0
    total_turns = 0
    invalid_question_num = 0
    invalid_question_den = 0
    violation_count = 0
    ready_capture_num = 0
    ready_capture_den = 0
    ready_session_count = 0

    capture_field_num = {}
    capture_field_den = {}
    pollution_field_num = {}
    pollution_field_den = {}

    for trace in traces:
        turns = trace.get("turns") or []
        total_turns += len(turns)

        # ready 分布：未 ready 按 effective_turn_cap 计入（不丢样本）
        ready_turn = trace.get("ready_turn")
        if ready_turn is None:
            never_ready += 1
            ready_values.append(int(trace.get("effective_turn_cap") or 0))
        else:
            ready_values.append(int(ready_turn))
            ready_session_count += 1
            # ready 时的字段捕获率
            rt = next((t for t in turns if t.get("turn") == ready_turn), turns[-1] if turns else None)
            if rt is not None:
                snap = _turn_snapshot(rt)
                profile = rt.get("system_profile") or {}
                cap = _captured_count(snap, profile)
                truth_fields = sum(
                    1 for v in snap["current"].values() if not _is_empty(v)
                )
                ready_capture_num += cap
                ready_capture_den += truth_fields

        if trace.get("terminal_reason") == "patience_exceeded":
            patience_exceeded += 1

        # 逐轮：捕获增长 / 无效提问 / 硬约束
        prev_snapshot = {"current": {}, "ever_values": {}, "forbidden_values": {}, "superseded_values": {}}
        prev_captured = 0
        for turn in turns:
            snapshot = _turn_snapshot(turn)
            profile = turn.get("system_profile") or {}
            reply = turn.get("assistant_reply") or ""

            captured = _captured_count(snapshot, profile)
            new_facts_numerator += max(0, captured - prev_captured)
            prev_captured = captured

            if _has_question(reply):
                invalid_question_den += 1
                if _is_invalid_question(reply, prev_snapshot, snapshot):
                    invalid_question_num += 1

            # 最终轮的字段捕获/污染在循环外统一做，这里推进 prev_snapshot
            prev_snapshot = snapshot

        # 终态字段捕获 / 污染（用最后一轮快照与画像）
        if turns:
            final = turns[-1]
            snapshot = _turn_snapshot(final)
            profile = final.get("system_profile") or {}

            for field, truth_value in snapshot["current"].items():
                if field not in PROFILE_FIELDS or _is_empty(truth_value):
                    continue
                capture_field_den[field] = capture_field_den.get(field, 0) + 1
                pv = profile.get(field)
                if not _is_empty(pv) and values_match(pv, truth_value):
                    capture_field_num[field] = capture_field_num.get(field, 0) + 1

            for field in PROFILE_FIELDS:
                pv = profile.get(field)
                if _is_empty(pv):
                    continue
                pollution_field_den[field] = pollution_field_den.get(field, 0) + 1
                truth_value = snapshot["current"].get(field)
                if not _is_empty(truth_value) and values_match(pv, truth_value):
                    continue  # 捕获，非污染
                if (
                    _value_in_collection(pv, snapshot["forbidden_values"].get(field) or [])
                    or _value_in_collection(pv, snapshot["superseded_values"].get(field) or [])
                    or not _value_in_collection(pv, snapshot["ever_values"].get(field) or [])
                ):
                    pollution_field_num[field] = pollution_field_num.get(field, 0) + 1

        # 硬约束违规（按会话计一次，避免逐轮重复）
        violation_count += _count_hard_constraint_violations(trace, supported_cities)

    capture_num = sum(capture_field_num.values())
    capture_den = sum(capture_field_den.values())
    pollution_num = sum(pollution_field_num.values())
    pollution_den = sum(pollution_field_den.values())

    return {
        "persona_count": persona_count,
        "scenario_count": scenario_count,
        "ready_turns": ready_values,
        "ready_turns_p50": nearest_rank_percentile(ready_values, 50),
        "ready_turns_p90": nearest_rank_percentile(ready_values, 90),
        "never_ready_rate": ratio(never_ready, scenario_count),
        "new_facts_per_turn": ratio(new_facts_numerator, total_turns),
        "field_capture_rate": {
            **ratio(capture_num, capture_den),
            "by_field": {
                f: ratio(capture_field_num.get(f, 0), capture_field_den.get(f, 0))
                for f in sorted(capture_field_den)
            },
        },
        "field_pollution_rate": {
            **ratio(pollution_num, pollution_den),
            "by_field": {
                f: ratio(pollution_field_num.get(f, 0), pollution_field_den.get(f, 0))
                for f in sorted(pollution_field_den)
            },
        },
        "invalid_question_rate": ratio(invalid_question_num, invalid_question_den),
        "patience_abandon_rate": ratio(patience_exceeded, scenario_count),
        "hard_constraint_violation_count": violation_count,
        "ready_field_capture_rate": ratio(
            ready_capture_num, ready_capture_den, sample_size=ready_session_count
        ),
    }


def compute_stratified_metrics(traces, supported_cities=None):
    """overall + 4 风格层聚合（data-model §7.2，键固定）。"""
    overall = compute_layer_metrics(traces, supported_cities=supported_cities)
    layers = {"overall": overall}
    for style in LAYER_KEYS[1:]:
        style_traces = [t for t in traces if (t.get("style") or "") == style]
        layers[style] = compute_layer_metrics(style_traces, supported_cities=supported_cities)
    return layers


# ------------------------------------------------------------------ MetricReport
def compute_run_fingerprint(traces_by_strategy, benchmark_id, evidence_level):
    """对运行输入做 canonical JSON SHA-256，输出 'sha256:' 前缀指纹。"""
    payload = {
        "benchmark_id": benchmark_id,
        "evidence_level": evidence_level,
        "traces_by_strategy": traces_by_strategy,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _personas_summary(traces_by_strategy):
    by_style = {}
    personas = {}
    for traces in traces_by_strategy.values():
        for trace in traces:
            pid = trace.get("persona_id")
            if not pid or pid in personas:
                continue
            personas[pid] = trace.get("style") or "unknown"
            style = personas[pid]
            by_style[style] = by_style.get(style, 0) + 1
    return {"total": len(personas), "by_style": dict(sorted(by_style.items()))}


def build_metric_report(
    traces_by_strategy,
    benchmark_id="g1-personas",
    evidence_level="scripted_logic",
    created_at=None,
    run_fingerprint=None,
    supported_cities=None,
    warnings=None,
):
    """组装 MetricReport（data-model §7.5 / contracts C6）。

    traces_by_strategy: {strategy_mode: [SimulationTrace, ...]}
    created_at: 可注入 ISO-8601 时间以获得完全确定性；缺省取当前 UTC 时间。
    run_fingerprint: 缺省时由 traces canonical JSON 计算。
    """
    if created_at is None:
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    strategies = list(traces_by_strategy.keys())
    metrics = {
        strategy: compute_stratified_metrics(
            traces_by_strategy.get(strategy) or [], supported_cities=supported_cities
        )
        for strategy in strategies
    }

    failed_ids = set()
    derived_warnings = list(warnings or [])
    for strategy, traces in traces_by_strategy.items():
        for trace in traces:
            pid = trace.get("persona_id") or ""
            if (trace.get("terminal_reason") or "") in _FAILED_TERMINAL_REASONS:
                failed_ids.add(pid)
            if trace.get("needs_manual_review"):
                failed_ids.add(pid)
                derived_warnings.append(
                    f"persona {pid}（strategy={strategy}）标记 needs_manual_review，"
                    "其指标不作为发布门禁通过证据"
                )

    return {
        "report_version": REPORT_VERSION,
        "benchmark_id": benchmark_id,
        "evidence_level": evidence_level,
        "created_at": created_at,
        "run_fingerprint": run_fingerprint
        or compute_run_fingerprint(traces_by_strategy, benchmark_id, evidence_level),
        "strategies": strategies,
        "personas": _personas_summary(traces_by_strategy),
        "metrics": metrics,
        "failed_scenario_ids": sorted(failed_ids),
        "warnings": derived_warnings,
    }


# ------------------------------------------------------------------ Markdown 渲染
def _fmt_ratio(r):
    return f"{r['value']:.4f} ({r['numerator']}/{r['denominator']})"


def _fmt_optional(value):
    return "n/a" if value is None else str(value)


def render_markdown(report):
    """由 JSON 报告渲染 Markdown；所有数字直接来自 JSON，不重算。"""
    lines = ["# Guidance Eval Report", ""]
    for key in ("report_version", "benchmark_id", "evidence_level", "created_at", "run_fingerprint"):
        lines.append(f"- {key}: {report.get(key, '')}")
    lines.append(f"- strategies: {', '.join(report.get('strategies', []))}")
    personas = report.get("personas") or {}
    by_style = ", ".join(
        f"{style}={count}" for style, count in (personas.get("by_style") or {}).items()
    )
    lines.append(f"- personas: total={personas.get('total', 0)}" + (f" ({by_style})" if by_style else ""))
    if report.get("failed_scenario_ids"):
        lines.append(f"- failed_scenario_ids: {', '.join(report['failed_scenario_ids'])}")
    lines.append("")

    for strategy in report.get("strategies", []):
        lines.append(f"## {strategy}")
        strategy_metrics = (report.get("metrics") or {}).get(strategy) or {}
        for layer in LAYER_KEYS:
            m = strategy_metrics.get(layer) or {}
            lines.append(f"### {layer}")
            lines.append(f"- scenario_count: {m.get('scenario_count', 0)}")
            lines.append(f"- persona_count: {m.get('persona_count', 0)}")
            lines.append(f"- ready_turns_p50: {_fmt_optional(m.get('ready_turns_p50'))}")
            lines.append(f"- ready_turns_p90: {_fmt_optional(m.get('ready_turns_p90'))}")
            lines.append(f"- never_ready_rate: {_fmt_ratio(m.get('never_ready_rate') or ratio(0, 0))}")
            lines.append(f"- new_facts_per_turn: {_fmt_ratio(m.get('new_facts_per_turn') or ratio(0, 0))}")
            fc = m.get("field_capture_rate") or ratio(0, 0)
            lines.append(f"- field_capture_rate: {_fmt_ratio(fc)}")
            for field, fr in sorted((fc.get("by_field") or {}).items()):
                lines.append(f"- field_capture_rate.by_field.{field}: {_fmt_ratio(fr)}")
            fp = m.get("field_pollution_rate") or ratio(0, 0)
            lines.append(f"- field_pollution_rate: {_fmt_ratio(fp)}")
            for field, fr in sorted((fp.get("by_field") or {}).items()):
                lines.append(f"- field_pollution_rate.by_field.{field}: {_fmt_ratio(fr)}")
            lines.append(
                f"- invalid_question_rate: {_fmt_ratio(m.get('invalid_question_rate') or ratio(0, 0))}"
            )
            lines.append(
                f"- patience_abandon_rate: {_fmt_ratio(m.get('patience_abandon_rate') or ratio(0, 0))}"
            )
            lines.append(
                f"- hard_constraint_violation_count: {m.get('hard_constraint_violation_count', 0)}"
            )
            lines.append(
                f"- ready_field_capture_rate: "
                f"{_fmt_ratio(m.get('ready_field_capture_rate') or ratio(0, 0))}"
            )
            lines.append("")

    warnings = report.get("warnings") or []
    if warnings:
        lines.append("## Warnings")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    return "\n".join(lines)
