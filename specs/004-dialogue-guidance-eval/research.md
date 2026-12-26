# Phase 0 Research: 对话引导策略库与离线模拟评估

**Feature**: `004-dialogue-guidance-eval` | **Date**: 2026-12-24  
**主要输入**：`specs/004-dialogue-guidance-eval/spec.md`、`docs/research/dialogue-strategy-evaluation-simulation-research-2026-12-24.md`、`docs/research/generative-ui-intelligent-ui-open-source-research-2026-12-24.md`、`experiments/ux-refactor/generative-ui-interactive-video-diagnosis.md`、`experiments/genui-probe/SELECT_THEN_ROUTE.md`、`docs/research/layla-judgments-by-zephyr.md`

## R1. 引导决策是否新增 LLM 调用？

**Decision**: 不新增。引导决策由服务端纯 Python 函数基于公开画像、轮数、当前用户文本意图信号和策略配置计算；正常轮仍保持“画像抽取 + 回复生成”两次调用。

**Rationale**: 用户已经明确要求对话质量提升，但每次多一个策略分类模型调用会提高成本、延迟并破坏既有“两次调用”不变量。当前画像与策略状态足够确定性，不需要模型来判断“缺什么”。

**Alternatives considered**:
- 让回复模型自己选择策略：被否；模型会忽略/违反策略，且无法稳定断言。
- 单独策略分类模型调用：被否；增加成本/延迟，违反两次调用约束。
- 每轮先调用规则 + 再调用模型校验：被否；规则已足够，且增加不必要调用。

## R2. 策略如何保证不被模型忽略？

**Decision**: 分两层执行。

1. **Prompt 注入**：guided 模式在第二次回复调用的 system/context 中加入当前策略目标，例如“目的地开放，给 2–3 个场景/城市方向；一次只补一个缺口；不要只问去哪个城市”。
2. **服务端硬兜底**：对模型回复做确定性检查。若命中硬违规（如目的地开放场景只抛出目的地问题、无任何方向/候选；或明显压过用户明确执行指令），服务端用策略认可的确定性话术替换/修正回复，不额外调用模型。

**Rationale**: 既有项目经验证明“prompt 是建议，代码才是约束”。只靠 prompt 无法满足可测验收；逐字硬替换虽然可能不如模型自然，但保证“绝不把问题抛回用户”这一硬规则成立。

**Alternatives considered**:
- 只改 prompt：被否；无法满足 `guided` 硬指标。
- 每次违规后再让模型重写：被否；增加模型调用且可能再次违规。
- 完全放弃模型回复、全部模板化：被否；会失去自然语气，只在硬违规时兜底。

## R3. baseline / guided 如何切换？

**Decision**: 服务端配置 `GUIDANCE_STRATEGY` 默认 `guided`；`conversation.chat` 增加可选 `strategy_mode`，测试/评估器可显式传 `"baseline"` 或 `"guided"`。公开 `/api/chat` 不读取客户端策略参数。

**Rationale**: 评估必须能配对运行新旧策略；生产可回退；不新增公开 API 字段即可避免契约变更。

**Alternatives considered**:
- 增加 `/api/chat?strategy=`：被否；暴露实验参数、增加越权/作弊面。
- 只用环境变量、不给内部参数：被否；评估器无法在同一进程内配对比较。
- 写入数据库开关：被否；当前不需要持久配置，增加迁移复杂度。

## R4. 模拟用户如何避免“知道答案作弊”？

**Decision**: 严格分离三层数据。

1. **PersonaCard** 保存 ground-truth 属性、披露脚本、风格层、耐心上限、接受准则；只给模拟器。
2. **SimulatedUserTurn** 输出用户话术、本轮披露事实 ID/evidence span；harness 只把 `message` 文本传给被测系统。
3. **被测系统** 只看到用户话术和自己的画像；不看到 persona 属性、ground truth、披露规则或“目标该学什么”。

**Rationale**: 如果模拟器或 harness 把 ground truth 塞进对话上下文，评估就变成作弊；如果只看最终 persona 属性而不记录每轮披露，无法区分“漏记已说事实”和“用户本来没说”。

**Alternatives considered**:
- 直接把 persona 属性作为 system prompt 给被测系统：被否；这是训练答案泄漏。
- 只保存最终 persona 属性：被否；无法计算逐轮披露与未 ready 会话问题。
- 只用真实用户日志：被否；公开仓库无日志，且涉及隐私；留作后续真人校准，不进默认离线评估。

## R5. 模拟用户如何表达“本轮说了什么”？

**Decision**: 每轮模拟器输出结构化 `SimulatedUserTurn`：

```json
{
  "message": "太累了，想去人少的地方待着",
  "disclosures": [
    {"fact_id": "primary", "evidence_span": "太累"}
  ],
  "corrections": [],
  "retractions": [],
  "consistency_warnings": [],
  "needs_manual_review": false
}
```

- `disclosures[].fact_id` 对应 persona 事实。
- `evidence_span` 必须是 `message` 的非空子串；harness 机械校验。
- `corrections` 把旧 fact 替换为新 fact；旧值进入历史已披露集合，不再作为当前 truth。
- `retractions` 把旧值加入禁止集合；若系统仍保留该值，计为污染。
- 校验失败时标记 `needs_manual_review=true`，该样本不得作为发布门禁的干净证据。

**Rationale**: 只靠自然语言无法稳定判断“用户说了什么”。让模拟器自己声明披露事实，并用 evidence span 机械校验，可以做到零 LLM judge。

**Alternatives considered**:
- 用 LLM 从话术里反推披露事实：被否；引入 judge 偏差且不可复现。
- 只标 persona 属性不标轮次：被否；无法区分“未说”与“说了但系统漏记”。

## R6. 指标如何避免虚报？

**Decision**: 指标定义必须输出分子/分母；分母为 0 时返回 0 并保留样本量，发布门禁在样本不足时拒绝。

- **ready 轮数**：未 ready 会话按有效耐心/最大轮数上限计入 P50/P90，并单独报告未 ready 率，避免只统计成功会话。
- **字段捕获率**：只对“当前已披露且未撤回”的事实计算；persona 有但未披露不算漏。
- **画像污染率**：画像中出现从未披露、被撤回，或被修正后仍残留旧值的情况计为污染。
- **无效提问率**：只统计含问句/疑问结构的助手轮；重复问已知字段、或在 `destination_flexible` 场景抛出无方向纯目的地反问计入无效。
- **硬约束违规数**：包括压掉明确生成指令、给不支持城市生成行程、策略建议不受支持城市等；必须为 0。

**Rationale**: 朴素平均值会掩盖“某类用户全崩”；分母为 0 也不能当作通过。这与模拟调研报告的 persona 分层、未 ready 率、确定性检查建议一致。

**Alternatives considered**:
- 只报平均轮数：被否；不报告 P50/P90 和未 ready 率会误导。
- 只报总体指标：被否；会掩盖某风格层的失败。
- 用 LLM judge 判画像是否正确：被否；ground truth 已知，必须用确定性比对。

## R7. 发布门禁怎么定？

**Decision**: 门禁是纯函数，输入 baseline/candidate 两份 `MetricReport` 和配置，输出 `GateResult`。

默认硬门禁：
1. 总有效 persona 样本 >= 20；
2. 四个风格层每层 >= 4；
3. candidate 硬约束违规数为 0；
4. candidate 画像污染率 <= baseline 画像污染率（允许误差 0 个绝对百分点）；
5. `destination_open` 层无效提问率相对基线下降 >= 80%，或降至 0；
6. `drip_feed` 与 `destination_open` 层 ready 轮数 P50 不高于基线；
7. 任一必需层样本为 0 或报告不完整 => 不通过。

**Rationale**: 既要求“不退步”，又要求在用户最关心的场景上有可量化改进。阈值可在配置中调整，但默认值写入契约，避免随意放水。

**Alternatives considered**:
- 只看总体指标：被否；会掩盖分层失败。
- 引入主观 judge：被否；一期不引入不可复现评估。
- 门禁只提示不阻止：被否；无法支撑“策略上线前有证据”。

## R8. 默认基准规模与样本类型

**Decision**: 默认基准 24 个 persona，四个风格层各 6 个：

- `info_first`：信息前置型
- `drip_feed`：挤牙膏型
- `destination_open`：犹豫/目的地开放型
- `change_or_adversarial`：改主意或对抗型

每层覆盖不同属性组合（缺目的地、缺时长、缺同伴、有必去/避忌、中途改需求等）。默认执行器为脚本模拟器；LLM persona 模拟器仅作为可插拔接口和测试用假实现。

**Rationale**: 满足规格最小样本量，同时保持本地 <60 秒可跑；脚本模拟器可保证披露事实与 evidence span 完全一致。

**Alternatives considered**:
- 12 个 persona：被否；每层 3 个不足以证明分层稳定性。
- 全用 LLM persona：被否；默认必须零成本、零外部调用。
- 每层 10 个：被否；超出一期收益，后续可扩展。

## R9. Record-Replay 如何实现？

**Decision**: 为目标模型与 LLM persona 模拟器提供统一 replay adapter。

- 缓存键：`SHA-256(canonical_json(component, messages, kwargs, model_config, prompt_fingerprint))`。
- 缓存文件包含 envelope：请求哈希 + 元数据指纹（persona/脚本版本、策略版本、提示词哈希、模型标识）+ 响应。
- 模式：`passthrough`（默认测试直接用 fake）、`record`（显式批准且允许真实调用时写缓存）、`replay`（只读缓存，缺失/失配直接报错）。
- 回放时除时间戳外，轨迹与指标内容必须一致；元数据不匹配拒绝静默复用。

**Rationale**: 真实模型评估可能消耗费用且不稳定；record-replay 能保证后续回归零成本。默认脚本基准完全不使用该路径。

**Alternatives considered**:
- 只缓存响应不校验指纹：被否；策略/prompt/persona 改变后可能静默用旧结果。
- 每次真实调用：被否；违反默认零成本约束。
- 将录制文件提交仓库：被否；默认不提交，避免仓库体积与隐私问题，后续按需人工决定。

## R10. CLI 与报告落点？

**Decision**: 提供 `app/scripts/run_guidance_eval.py`。

- 默认运行 `g1_personas` 基准；
- `--strategies baseline,guided`；
- `--output-dir` 显式指定；未指定时写系统临时目录，避免仓库出现未跟踪产物；
- 输出 JSON + Markdown；
- 默认模式零真实模型/网络请求；真实模型录制必须显式 `--allow-live` 且单独批准。

**Rationale**: 与既有 `app/scripts/*` 约定一致；开发者能一键复现；不污染仓库。

**Alternatives considered**:
- 写入仓库固定目录：被否；会产生大量未跟踪报告。
- 只提供库函数不提供 CLI：被否；人工难以复现基准。
- 强制输出 Markdown 覆盖 JSON：被否；机器可读与人工可读都需要。
