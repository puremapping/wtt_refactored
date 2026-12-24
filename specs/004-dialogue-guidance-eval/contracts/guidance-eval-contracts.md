# Contracts: 对话引导策略库与离线模拟评估

**Feature**: `004-dialogue-guidance-eval` | **Date**: 2026-12-24

本文件冻结内部契约，供后续 tasks 并行派发。除特别说明，本特性**不改变**公开 `/api/chat` 请求/响应结构、OpenAPI baseline、前端 7 页契约或数据库 schema。

## C1. 服务端策略开关

- `conversation.chat` 新增可选参数：`strategy_mode: str | None = None`。
- 合法值：
  - `None`：读取 `GUIDANCE_STRATEGY` 配置；
  - `baseline`：强制保持改造前行为；
  - `guided`：启用新引导策略。
- 非法值：`ValueError("未知策略模式: ...")`。
- 公开 router 不读取请求 body/query 中的 strategy 参数；不返回 guidance 决策字段。
- `GUIDANCE_STRATEGY` 默认值：`guided`；非法值在模块加载/调用时明确报错，不允许静默回退 baseline。

## C2. GuidanceDecision JSON

所有 guided 模式的决策记录必须包含：

```json
{
  "strategy_mode": "guided",
  "strategy_version": "guided.v1",
  "strategy_id": "offer_scene_options",
  "action": "offer_scene_options",
  "target_gap": "primary",
  "priority": 30,
  "reason_codes": ["no_primary"],
  "destination_open": true,
  "forbid_open_destination_question": true,
  "single_topic": true,
  "max_options": 3,
  "required_elements": [],
  "fallback_text": "..."
}
```

枚举与优先级见 `data-model.md` §2。  
`baseline` 模式不生成该记录；`_build_reply_messages` 与 fallback 输出保持改造前语义。

## C3. Prompt / Reply 硬规则

- 抽取调用与回复调用的结构不变。
- 画像合并仍发生在回复生成前。
- guided prompt 只能追加策略指令，不得删除既有“不编造事实 / 支持城市边界 / 明确指令优先 / 简短风格”等规则。
- 硬策略兜底规则：
  - `destination_open` + 回复只反问目的地、无候选/方向 => 服务端替换为 `fallback_text`；
  - 用户明确要求生成/修改 => 不追加问卷式追问；
  - 多缺口连环追问 => 可替换为单缺口话术；
  - 兜底替换不得新增模型调用。
- 既有数据边界拦截、工具白名单、强制生成补调、机构智能体接管逻辑优先级保持不变。

## C4. PersonaCard JSON

Persona 输入必须可校验，`extra` 字段视为错误。

```json
{
  "persona_id": "string",
  "style": "info_first | drip_feed | destination_open | change_or_adversarial",
  "attributes": {
    "destination": "北京",
    "primary": "恢复/逃离",
    "primary_intensity": 4,
    "hours": 8,
    "companions": "独自"
  },
  "facts": [
    {"fact_id": "primary", "field": "primary", "value": "恢复/逃离"}
  ],
  "turns": [
    {
      "id": "t1",
      "message_template": "太累了，想去人少的地方待着",
      "disclosures": ["primary"],
      "conditions": {"always": true}
    }
  ],
  "forbidden_values": {"destination": ["上海"]},
  "acceptance_rules": {"supported_city": true},
  "patience_turns": 6,
  "destination_flexible": true,
  "max_options_per_question": 3
}
```

校验规则：

- `persona_id` 非空且在基准内唯一。
- `style` 必须在四类枚举内。
- `attributes` 只能包含允许画像业务字段；值必须合法。
- `facts[].field` 必须与允许字段一致。
- `turns[].disclosures` 引用的 fact_id 必须存在。
- `patience_turns` 为正整数。
- `primary` 必须在七类动机中；列表字段必须为字符串列表。

## C5. SimulatedUserTurn JSON

```json
{
  "message": "最近想陪爸妈出去走走，但不知道去哪。",
  "disclosures": [
    {"fact_id": "primary", "evidence_span": "陪爸妈"}
  ],
  "corrections": [],
  "retractions": [],
  "revealed_fact_ids": ["primary"],
  "consistency_warnings": [],
  "needs_manual_review": false
}
```

规则：

- `message` 非空。
- `evidence_span` 必须是 `message` 非空子串。
- `revealed_fact_ids` 为 disclosures 的派生集合。
- `needs_manual_review=true` 的样本不得参与发布门禁通过证据。
- harness 只把 `message` 传给被测系统；其余字段只给评估器。

## C6. MetricReport JSON

顶层：

```json
{
  "report_version": "guidance-eval.v1",
  "benchmark_id": "g1-personas",
  "evidence_level": "scripted_logic",
  "created_at": "2026-12-24T00:00:00Z",
  "run_fingerprint": "sha256:...",
  "strategies": ["baseline", "guided"],
  "personas": {"total": 24},
  "metrics": {"baseline": {}, "guided": {}},
  "failed_scenario_ids": [],
  "warnings": []
}
```

所有比率：

```json
{"value": 0.5, "numerator": 2, "denominator": 4, "sample_size": 4}
```

分层必须包含：`overall`, `info_first`, `drip_feed`, `destination_open`, `change_or_adversarial`。  
分母为 0 时返回 `value=0` 并保留分母样本量；门禁据此拒绝空样本。

## C7. GateResult JSON

```json
{
  "gate_version": "guidance-gate.v1",
  "passed": false,
  "failures": [{"rule": "...", "expected": "...", "actual": "..."}],
  "details": {"baseline": {}, "candidate": {}},
  "affected_persona_ids": []
}
```

门禁函数为纯函数：相同输入必须产生相同输出。  
默认规则见 `data-model.md` §8；阈值可由配置显式覆盖，但不得跳过空样本检查。

## C8. CLI Contract

```bash
python -m app.scripts.run_guidance_eval \
  --benchmark g1-personas \
  --strategies baseline,guided \
  --output-dir <dir> \
  --replay-dir <dir> \
  --record
```

- `--benchmark` 默认 `g1-personas`。
- `--strategies` 默认 `baseline,guided`；只接受 `baseline`/`guided`。
- `--output-dir` 未指定时写系统临时目录；不写仓库目录。
- 默认零真实模型/网络调用。
- 真实模型录制必须显式 `--record --allow-live`，且不在本 feature 默认测试范围。
- CLI 输出 JSON + Markdown；不得输出 `.env`/API key。

## C9. Privacy & Isolation

- Persona ground-truth、披露事实、评估报告不写入生产用户会话或行为事件。
- 模拟器只向被测系统输出用户话术。
- 被测系统不接收 persona 卡、fact ID、ground-truth 或策略评估配置。
- 匿名会话仍只在内存；harness 使用临时库或匿名路径，不触碰 `data/wtt.db`。
- 报告不包含 API key、auth 明文或完整原始对话。
