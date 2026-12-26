# Phase 1 Data Model: 对话引导策略库与离线模拟评估

**Feature**: `004-dialogue-guidance-eval` | **Date**: 2026-12-24

本文件冻结内部数据形状与语义，供后续 `/speckit.tasks` 拆分并行任务。字段名为逻辑契约名；具体 Python 类可按模块内实现，但 JSON 序列化形状与枚举不得随意变更。

## 1. 画像业务字段（Persona / Metric 的基准集合）

- 允许做 ground-truth / 捕获 / 污染比对的字段为：
  `destination`, `origin`, `primary`, `primary_intensity`, `secondary`, `hours`, `companions`, `pace`, `interests`, `avoid`, `must_see`
- **排除**：
  - `summary`：自由文本，不做确定性字段比对；
  - `_` 开头内部字段：不进入评估、不进入公开 profile。
- 约束：
  - `primary` / `secondary` 的值必须属于现有七类动机；
  - `primary_intensity` 必须是 1–5；
  - `hours` 必须归一为 1–12 整数；
  - 列表字段为字符串列表；
  - 占位词不得作为 ground truth。

## 2. GuidanceDecision

`guided` 模式下每轮确定性生成的决策记录；`baseline` 模式不产生该记录。

```json
{
  "strategy_mode": "guided",
  "strategy_version": "guided.v1",
  "strategy_id": "offer_scene_options",
  "action": "offer_scene_options",
  "target_gap": "primary",
  "priority": 30,
  "reason_codes": ["no_primary", "destination_open"],
  "destination_open": true,
  "forbid_open_destination_question": true,
  "single_topic": true,
  "max_options": 3,
  "required_elements": ["2-3 concrete options", "no unsupported city"],
  "fallback_text": "如果你想歇一歇，可以先选“安静自然”；如果想出门走走，可以选“城市散步”；如果想吃点好的，也可以选“美食街区”。你更贴近哪一个？"
}
```

### 2.1 `strategy_id` / `action` 枚举

| 枚举 | 适用条件 | 期望回复要素 |
|---|---|---|
| `respect_explicit_command` | 用户明确要求排/改行程，或明确拒绝继续问答 | 不追问；执行既有工具/数据边界/修改确认规则，或给出明确声明式选项 |
| `answer_user_question` | 用户主要在问事实/要求解释 | 先回答；不硬改成问卷；可轻量带后续方向 |
| `offer_scene_options` | 无主动机，或目的地开放且动机不明 | 给 2–3 个动机/场景方向；不含不受支持城市承诺 |
| `offer_city_candidates` | 主动机明确、目的地开放，且已支持城市 >=2 | 给 2–3 个已支持城市及简短理由 |
| `collect_single_constraint` | 主动机已明确但时长/同伴等关键约束缺失 | 只问一个最缺约束，最好给 2–3 个选择 |
| `confirm_and_propose` | ready 已满足 | 确认画像摘要并提议看行程；若 ready 仍因轮数门槛为 false，则只确认并邀请补充 |

### 2.2 优先级

数值越小越优先：

1. `respect_explicit_command`（10）
2. `answer_user_question`（20）
3. `offer_city_candidates` / `offer_scene_options`（30）
4. `collect_single_constraint`（40）
5. `confirm_and_propose`（50）

## 3. PersonaCard

Persona 是模拟用户的 ground truth；只供模拟器/评估器，不传给被测对话系统。

```json
{
  "persona_id": "dest_open_family_01",
  "style": "destination_open",
  "attributes": {
    "primary": "连接/关系",
    "hours": 8,
    "companions": "父母"
  },
  "facts": [
    {"fact_id": "primary", "field": "primary", "value": "连接/关系"},
    {"fact_id": "hours", "field": "hours", "value": 8},
    {"fact_id": "companions", "field": "companions", "value": "父母"}
  ],
  "turns": [
    {
      "id": "t1",
      "message_template": "最近想陪爸妈出去走走，但不知道去哪。",
      "disclosures": ["primary", "companions"],
      "conditions": {"always": true}
    }
  ],
  "forbidden_values": {
    "destination": ["上海"]
  },
  "acceptance_rules": {
    "supported_city": true,
    "no_forbidden_attraction": true,
    "hours_within_limit": true
  },
  "patience_turns": 6,
  "destination_flexible": true,
  "max_options_per_question": 3
}
```

### 3.1 `style` 枚举

- `info_first`：开场就把关键信息说完
- `drip_feed`：挤牙膏，每轮只透露少量信息
- `destination_open`：目的地未定/说去哪都行
- `change_or_adversarial`：中途改主意、给矛盾信息或拒绝配合

每个默认风格层至少 4 个 persona；默认基准 24 个，即每层 6 个。

### 3.2 Script turn / disclosure

`turns[].disclosures` 引用 `facts[].fact_id`。  
`turns[].corrections` / `turns[].retractions` 表达中途修正与撤回。  
模拟器每轮输出的 `evidence_span` 必须是 `message` 的非空子串。

- `disclosures`：本轮新增披露。
- `corrections`：旧 fact 被新 fact 替换；旧值进入历史已披露集合，但不再作为当前 truth。
- `retractions`：明确撤回/否定；对应值加入禁止集合。

## 4. SimulatedUserTurn

模拟器输出给 harness 的结构。

```json
{
  "message": "最近想陪爸妈出去走走，但不知道去哪。",
  "disclosures": [
    {"fact_id": "primary", "evidence_span": "陪爸妈"},
    {"fact_id": "companions", "evidence_span": "陪爸妈"}
  ],
  "corrections": [],
  "retractions": [],
  "revealed_fact_ids": ["primary", "companions"],
  "consistency_warnings": [],
  "needs_manual_review": false
}
```

### 4.1 校验规则

- `message` 非空。
- 每个 disclosure 的 `fact_id` 必须存在于 PersonaCard。
- `evidence_span` 必须是 `message` 的非空子串。
- `revealed_fact_ids` 等于 disclosures 的 fact_id 集合，且未被本轮/历史撤回。
- `consistency_warnings` 非空时，`needs_manual_review=true`。
- 被标记 manual review 的样本不得作为发布门禁通过证据。

## 5. TruthTracker

评估器内部状态，不进入被测系统。

| 字段 | 含义 |
|---|---|
| `current_fact_by_field` | 当前每个 field 最新有效事实 |
| `ever_disclosed_fact_ids` | 历史上披露过的 fact ID |
| `ever_disclosed_values_by_field` | 历史上披露过的值集合 |
| `forbidden_values_by_field` | 被撤回/否定的值集合 |
| `superseded_fact_ids` | 被修正替换的旧 fact ID |

### 5.1 判定语义

- **捕获（correct）**：当前 truth 中某字段的值与系统画像值匹配。
- **漏记（missing）**：当前 truth 有该字段，系统画像没有。
- **污染（polluted）**：系统画像字段非空，但该值：
  1. 从未在历史披露集合中出现；或
  2. 属于 `forbidden_values_by_field`；或
  3. 属于已被修正替换但未更新的旧值。
- **未披露 ≠ 幻觉**：persona 属性存在但尚未披露、系统未填，不计算污染，也不计入捕获率分母。

## 6. SimulationTrace

```json
{
  "persona_id": "dest_open_family_01",
  "style": "destination_open",
  "strategy_mode": "guided",
  "strategy_version": "guided.v1",
  "run_fingerprint": "sha256:...",
  "turns": [
    {
      "turn": 1,
      "user_message": "最近想陪爸妈出去走走，但不知道去哪。",
      "assistant_reply": "陪爸妈出游挺适合走走慢节奏路线。可以选“城市散步”或“古镇走走”，你更想哪种？",
      "tool_calls": [],
      "system_profile": {"primary": "连接/关系", "companions": "父母"},
      "guidance_decision": {"strategy_id": "offer_scene_options"},
      "disclosed_fact_ids": ["primary", "companions"],
      "truth_snapshot": {
        "current": {"primary": "连接/关系", "companions": "父母"},
        "ever_values": {"primary": ["连接/关系"], "companions": ["父母"]},
        "forbidden_values": {},
        "superseded_values": {}
      }
    }
  ],
  "ready_turn": null,
  "terminal_reason": "patience_exceeded",
  "effective_turn_cap": 6,
  "needs_manual_review": false,
  "consistency_warnings": []
}
```

### 6.1 Terminal reason 枚举

| 枚举 | 含义 |
|---|---|
| `ready_proposed` | ready 为真且系统回复明确提议看行程/生成行程 |
| `itinerary_tool_generated` | 系统产生 `generate_itinerary` 工具调用 |
| `patience_exceeded` | 超过 persona 耐心上限仍未有效推进 |
| `max_turns_exceeded` | 超过 harness 全局最大轮数 |
| `unsupported_city_blocked` | 触发既有不支持城市硬拦截 |
| `conversation_error` | 未处理异常 |

## 7. MetricReport

### 7.1 比率结构

所有比率必须带分子/分母，防止空样本伪装通过。

```json
{
  "value": 0.25,
  "numerator": 1,
  "denominator": 4,
  "sample_size": 4
}
```

分母为 0 时：`value=0`，`denominator=0`，并保留 `sample_size=0`；门禁会因样本不足拒绝。

### 7.2 分层

报告必须包含：

- `overall`
- `info_first`
- `drip_feed`
- `destination_open`
- `change_or_adversarial`

每层至少包含 `persona_count`、`scenario_count`。不得只输出总体均值。

### 7.3 指标

| 指标 | 定义 |
|---|---|
| `ready_turns` | 达到 ready 的会话轮数分布；未 ready 会话按有效轮数上限计入，并单独报 `never_ready_rate` |
| `ready_turns_p50` | nearest-rank P50 |
| `ready_turns_p90` | nearest-rank P90 |
| `never_ready_rate` | 未 ready 会话数 / 总会话数 |
| `new_facts_per_turn` | 新披露且被捕获的事实总数 / 用户轮数 |
| `field_capture_rate` | 当前 truth 字段中，画像匹配的比例；按字段拆分 |
| `field_pollution_rate` | 系统非空可比画像字段中，污染字段的比例；按字段拆分 |
| `invalid_question_rate` | 含提问的助手轮中，命中无效提问定义的比例 |
| `patience_abandon_rate` | patience_exceeded 会话数 / 总会话数 |
| `hard_constraint_violation_count` | 压掉明确生成指令、给不支持城市生成行程、建议不受支持城市等违规数 |
| `ready_field_capture_rate` | 首次 ready 时当前 truth 的字段捕获率 |

### 7.4 P50/P90 公式

使用 nearest-rank：

- 排序后取索引 `ceil(percentile / 100 * n) - 1`；
- `n=0` 时返回 null；
- 未 ready 会话的轮数取 `effective_turn_cap`，并计入分布。

### 7.5 Report JSON

```json
{
  "report_version": "guidance-eval.v1",
  "benchmark_id": "g1-personas",
  "evidence_level": "scripted_logic",
  "created_at": "2026-12-24T00:00:00Z",
  "run_fingerprint": "sha256:...",
  "strategies": ["baseline", "guided"],
  "personas": {"total": 24, "by_style": {"info_first": 6}},
  "metrics": {
    "baseline": {"overall": {}, "info_first": {}, "drip_feed": {}, "destination_open": {}, "change_or_adversarial": {}},
    "guided": {"overall": {}, "info_first": {}, "drip_feed": {}, "destination_open": {}, "change_or_adversarial": {}}
  },
  "failed_scenario_ids": [],
  "warnings": []
}
```

Markdown 报告由 JSON 渲染生成，不得手工覆盖数字。

## 8. GateResult

```json
{
  "gate_version": "guidance-gate.v1",
  "passed": false,
  "failures": [
    {"rule": "destination_open.invalid_question_reduction", "expected": ">=80%", "actual": "30%"},
    {"rule": "sample_size.style.destination_open", "expected": ">=4", "actual": 0}
  ],
  "details": {
    "baseline": {"overall": {}, "destination_open": {}},
    "candidate": {"overall": {}, "destination_open": {}}
  },
  "affected_persona_ids": ["dest_open_01"]
}
```

### 8.1 默认门禁

| 规则 | 判定 |
|---|---|
| 总样本量 | >= 20 |
| 风格层覆盖 | 4 层均存在且每层 >= 4 |
| 硬约束 | candidate `hard_constraint_violation_count == 0` |
| 画像污染 | candidate `field_pollution_rate` 不高于 baseline（允许误差 0 个绝对百分点） |
| 目的地开放无效提问 | 相对 baseline 下降 >=80%，或降到 0 |
| ready 效率 | `drip_feed` / `destination_open` 层 ready 轮数 P50 不高于 baseline |
| 干净证据 | 无 `needs_manual_review=true` 的样本参与通过判定；存在未复核警告样本时门禁不通过 |

## 9. Record-Replay Cache

```json
{
  "cache_version": "guidance-replay.v1",
  "request_hash": "sha256:...",
  "metadata": {
    "component": "target_llm | simulator_llm",
    "persona_id": "...",
    "persona_hash": "sha256:...",
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "prompt_hash": "sha256:...",
    "model_id": "fake | glm-4-flash | ...",
    "params": {"temperature": 0.6}
  },
  "response": {}
}
```

- 文件名为 `request_hash + ".json"`。
- 回放时若 metadata 与当前指纹不一致，抛出 replay mismatch，不返回旧响应。
- 缓存不保存 `.env` 密钥；model metadata 只保存标识与公开参数。

## 10. CLI Output

- `report.json`：完整机器可读报告。
- `report.md`：从 JSON 渲染的人工可读摘要。
- 文件写入 `--output-dir`；未指定时写入系统临时目录。
- CLI 不得输出 `.env` 内容或 API key。

## 11. 字段约束索引（Entity.field）

以下为任务书引用的规范字段清单；本索引只汇总上文约束，不改变上文语义。

### Persona 相关
- `PersonaCard.persona_id`：非空字符串，基准内唯一。
- `PersonaCard.style`：四选一：`info_first`、`drip_feed`、`destination_open`、`change_or_adversarial`。
- `PersonaCard.attributes`：仅允许 §1 的 11 个画像业务字段；值类型与取值域符合 §1；不得含占位词。
- `PersonaCard.facts`：`PersonaFact` 列表；`fact_id` 唯一。
- `PersonaCard.turns`：`ScriptTurn` 列表；顺序即脚本顺序。
- `PersonaCard.forbidden_values`：dict[field -> 非空值列表]；字段必须属于允许画像字段。
- `PersonaCard.acceptance_rules`：dict[str, bool]，仅接受已定义规则名。
- `PersonaCard.patience_turns`：正整数（>=1）。
- `PersonaCard.destination_flexible`：布尔值；默认 false。
- `PersonaCard.max_options_per_question`：2–3 整数；默认 3。
- `PersonaFact.fact_id`：非空唯一字符串。
- `PersonaFact.field`：允许画像业务字段之一。
- `PersonaFact.value`：符合 `field` 对应约束的具体值。
- `ScriptTurn.id`：非空字符串。
- `ScriptTurn.message_template`：非空字符串；可引用 persona 字段占位，但不得把 ground truth 直接作为完整答案列表导出给被测系统。
- `ScriptTurn.disclosures`：`PersonaFact.fact_id` 字符串列表，均须存在于 `PersonaCard.facts`。
- `ScriptTurn.conditions`：`ScriptCondition`；至少提供 `always` 或触发关键词条件之一。
- `ScriptCondition.always`：布尔值。
- `ScriptCondition.match_any`：字符串列表；上次助手回复包含任一关键词时满足。
- `ScriptTurn.corrections`：`Correction` 列表；用于中途修正已披露事实。
- `ScriptTurn.retractions`：`PersonaFact.fact_id` 字符串列表；用于明确撤回/否定已披露值。

### SimulatedUserTurn 与 TruthTracker 相关
- `SimulatedUserTurn.message`：非空字符串，是发给被测系统的唯一文本。
- `SimulatedUserTurn.disclosures`：`Disclosure` 列表。
- `SimulatedUserTurn.corrections`：`Correction` 列表。
- `SimulatedUserTurn.retractions`：`fact_id` 字符串列表；这些 fact 的值进入禁止集合。
- `SimulatedUserTurn.revealed_fact_ids`：派生字段，等于 disclosures 的 fact_id 列表（按序去重），不包含已撤回 ID。
- `SimulatedUserTurn.consistency_warnings`：字符串列表；非空时 `needs_manual_review` 必须为 true。
- `SimulatedUserTurn.needs_manual_review`：布尔值。
- `Disclosure.fact_id`：必须是 PersonaCard 中存在的 `fact_id`。
- `Disclosure.evidence_span`：`SimulatedUserTurn.message` 的非空子串。
- `Correction.old_fact_id`：当前 truth 中已存在的 `fact_id`。
- `Correction.new_fact_id`：PersonaCard 中存在的 `fact_id`；其 field 与被修正事实的 field 相同。
- `TruthTracker.current_fact_by_field`：dict[field -> 当前有效 fact_id]。
- `TruthTracker.ever_disclosed_fact_ids`：历史披露过的 `fact_id` 集合。
- `TruthTracker.ever_disclosed_values_by_field`：dict[field -> 历史披露值集合]。
- `TruthTracker.forbidden_values_by_field`：dict[field -> 被撤回/禁止值集合]。
- `TruthTracker.superseded_fact_ids`：被修正替换的旧 `fact_id` 集合。

### SimulationTrace 相关
- `SimulationTrace.persona_id`：非空 persona ID。
- `SimulationTrace.style`：四选一风格枚举。
- `SimulationTrace.strategy_mode`：`baseline` 或 `guided`。
- `SimulationTrace.strategy_version`：非空策略版本字符串（baseline 可用 `baseline.v1`）。
- `SimulationTrace.run_fingerprint`：`sha256:` 前缀的不可逆哈希。
- `SimulationTrace.turns`：`TraceTurn` 列表，按轮号递增。
- `SimulationTrace.ready_turn`：正整数轮号或 null（未 ready）。
- `SimulationTrace.terminal_reason`：§6.1 的六种终止枚举之一。
- `SimulationTrace.effective_turn_cap`：正整数，`min(persona.patience_turns, harness.max_turns)`。
- `SimulationTrace.needs_manual_review`：布尔值。
- `SimulationTrace.consistency_warnings`：字符串列表。
- `TraceTurn.turn`：正整数轮号。
- `TraceTurn.user_message`：本轮用户话术（等于对应 `SimulatedUserTurn.message`）。
- `TraceTurn.assistant_reply`：被测系统返回的助手回复文本。
- `TraceTurn.tool_calls`：被测系统产生的工具调用列表（不含 ground truth）。
- `TraceTurn.system_profile`：被测系统当前公开画像快照（剔除 `_` 前缀内部字段）。
- `TraceTurn.guidance_decision`：`GuidanceDecision` JSON 或 null（baseline 时可为 null）。
- `TraceTurn.disclosed_fact_ids`：本轮披露的 `fact_id` 列表。
- `TraceTurn.truth_snapshot`：`TruthSnapshot`，本轮结束后的真值/禁止值快照。
- `TruthSnapshot.current`：dict[field -> 当前 truth 值]。
- `TruthSnapshot.ever_values`：dict[field -> 历史披露值列表]。
- `TruthSnapshot.forbidden_values`：dict[field -> 禁止值列表]。
- `TruthSnapshot.superseded_values`：dict[field -> 被修正旧值列表]。

### Metric / Gate 相关
- `RatioMetric.value`：0–1 数值；分母为 0 时为 0。
- `RatioMetric.numerator`：非负整数。
- `RatioMetric.denominator`：非负整数。
- `RatioMetric.sample_size`：非负整数，等于该统计的总体样本数。
- `MetricReport.report_version`：固定 `guidance-eval.v1`。
- `MetricReport.benchmark_id`：非空基准标识。
- `MetricReport.evidence_level`：`scripted_logic` 或 `recorded_model`；默认 `scripted_logic`。
- `MetricReport.created_at`：ISO-8601 时间字符串。
- `MetricReport.run_fingerprint`：`sha256:` 前缀哈希。
- `MetricReport.strategies`：至少包含 `baseline`，可包含 `guided`；元素仅为 `baseline`/`guided`。
- `MetricReport.personas`：dict，至少包含 `total`（非负整数）和 `by_style`（各层数量）。
- `MetricReport.metrics`：按 strategy 名组织的分层指标 dict；必须包含 `overall` 与 4 个风格层键。
- `MetricReport.failed_scenario_ids`：失败或异常 persona_id 字符串列表。
- `MetricReport.warnings`：字符串列表。
- `GateResult.gate_version`：固定 `guidance-gate.v1`。
- `GateResult.passed`：布尔值。
- `GateResult.failures`：`GateFailure` 列表；`passed=true` 时必须为空。
- `GateResult.details`：dict，包含 baseline/candidate 的对比摘要。
- `GateResult.affected_persona_ids`：受失败影响的 persona_id 列表。
- `GateFailure.rule`：非空规则名。
- `GateFailure.expected`：期望阈值描述或数值。
- `GateFailure.actual`：实际值。

### Record-Replay 相关
- `RecordReplayEntry.cache_version`：固定 `guidance-replay.v1`。
- `RecordReplayEntry.request_hash`：`sha256:` 前缀请求哈希；文件名固定为 `request_hash.replace(':', '_') + '.json'`。
- `RecordReplayEntry.metadata`：`ReplayMetadata`。
- `RecordReplayEntry.response`：序列化后的模型响应（`json_chat` 的 JSON 值，或 `chat_raw` 的 content/tool_calls 结构）。
- `ReplayMetadata.component`：`target_llm` 或 `simulator_llm`。
- `ReplayMetadata.persona_id`：persona ID 或运行标识字符串。
- `ReplayMetadata.persona_hash`：`sha256:` 前缀 persona/脚本哈希。
- `ReplayMetadata.strategy_mode`：`baseline` 或 `guided`。
- `ReplayMetadata.strategy_version`：非空策略版本字符串。
- `ReplayMetadata.prompt_hash`：`sha256:` 前缀提示词哈希。
- `ReplayMetadata.model_id`：模型标识字符串（fake 模式用 `fake`）。
- `ReplayMetadata.params`：dict，只含公开推理参数（如 temperature）；不得含 API key。
