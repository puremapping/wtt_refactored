# FIX-RESURRECTION-PLAN：真实 GLM 纠正后旧值复活——根因定位与修法方案

- **批准**：用户 2026-12-25 明确批准包 A 任务书 `specs/005-known-info-list/dispatches/FIX-A-resurrection-plan.md` 全文（只读定位 + 方案）
- **日期**：2026-12-25
- **基线提交**：`12081a7`
- **结论一句话**：根因在 `_build_extract_messages` 把「纠正后权威画像」降级为可推翻的提示、同时把全量历史用户原话与「综合以上全部内容抽取」一并交给真实 GLM，而服务端仅对 `companions`/`pace` 有证据校验、对 `origin` 与已被用户纠正/清除的旧值无确定性守卫，导致第二轮真实抽取把「西安/兵马俑/8 小时」重新抽回并误把「成都」标为 `origin`；推荐「会话内失效值墓碑 + 服务端确定性守卫 + prompt 权威标注」组合方案（方案 B）。

---

## 1. 根因链路（文件行号 + 关键 prompt 摘录）

### 1.0 实测事实锚点

`specs/005-known-info-list/validation-evidence.md` §8 与 `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_report.json` 的 `diffs`（9 项）记录：REAL-GLM-005 有限冒烟共 4 次 `glm-4-flash` 调用、9.323s、28 项硬判据全通过；STEP3 纠正当刻旧值全清（PASS），但 STEP4 第二轮 `POST /api/chat` 真实抽取返回：

```
{"destination": "西安", "origin": "成都", "primary_intensity": 3,
 "secondary": ["美食/感官"], "companions": "父母",
 "must_see": ["大雁塔", "兵马俑"], "hours": 8}
```

`chat2_profile`、`chat2_summary`、`conv_after_profile` 三个表面派生出 9 项 DIFF（西安、兵马俑、8 小时复活；`destination` 从成都退回西安；`origin` 被误标成都；`hours` 从空变为 8；`must_see` 加回兵马俑）。顶层 `summary` 由 `profile_summary(conv.profile)` 派生（`app/routers/chat.py:84-85`、`:147-148`；`wtt_core/profile.py:78-105`），故画像一旦被覆盖，摘要与后续 `GET /api/session/{sid}/known-info`（`app/routers/session_profile.py:53-56`、`app/services/conversation/known_info.py:141-182`）必然同步复活。

### 1.1 纠正后会话历史与画像状态（旧值原话仍在）

- `app/services/conversation/orchestrator.py:93` 每轮把用户原话追加进 `conv.messages`，`:256` 追加 assistant 回复；首轮用户原话为「想去西安和父母一起吃美食，必去兵马俑和大雁塔，玩8小时」，第二轮为「继续聊聊」。
- `app/services/conversation/corrections.py:317-348`（`apply_profile_corrections`）只写 `conv.profile`/`conv.ready`；**不追加 `messages`/`tool_calls`、不增 `turn`、不调 LLM**（`real_glm_smoke.py:290-295` 已硬断言）。`POST /corrections`（`app/routers/session_profile.py:59-97`）经 `validate_corrections`（`corrections.py:217-314`）把三项操作合并为 `destination=成都`、`must_see=["大雁塔"]`、`hours` pop，并 `new_profile.pop("summary", None)`（`:335`）。
- 因此 STEP4 调用前内存会话为：`messages` 仍含首轮「西安/兵马俑/8小时」原话；`profile={"destination":"成都","primary_intensity":3,"secondary":["美食/感官"],"companions":"父母","must_see":["大雁塔"],"_turns":1}`。

### 1.2 抽取 prompt 组装（核心缺陷点）

`app/services/conversation/prompts.py:190-213` 的 `_build_extract_messages(conv)`：

- `:200` `user_lines = [m["content"] for m in conv.messages if m.get("role") == "user"]` —— 取**全部历史用户原话**（注释 `:199`「取用户的完整发言（不只是最近几句）—— 动机往往在后面的话里才显出来」），包含已被纠正否决的「西安/兵马俑/8小时」。
- `:203-205` 当前画像以**可推翻的弱提示**注入：
  > `已抽取到的信息（**如有新信息，可以修正之前的判断**）：` + `json.dumps(conv.profile, ensure_ascii=False)`
- `:206-207` 紧接把旧值原话按时间顺序完整列出：
  > `用户的完整发言（按时间顺序）：\n1. 想去西安和父母一起吃美食，必去兵马俑和大雁塔，玩8小时\n2. 继续聊聊`
- `:208-211` 收尾指令要求模型把它们揉在一起：
  > `请综合以上全部内容抽取结构化信息，只返回 JSON。`
  > `注意：**如果后面的发言推翻了前面的判断，以最新的为准**。`
- 系统 prompt `EXTRACT_PROMPT`（`prompts.py:54-120`）中：
  - `:77-80` `destination`：用户提到「去北京」「上海玩」就填；`origin`：出发地，用户说「从天津出发」才填，没说省略；
  - `:112-115` 规则 1「**只输出本轮新得知或修正的字段**，没提到的一律省略」、规则 3「用户纠正时以最新为准」，但**没有「当前画像为权威、历史原话中被纠正的旧值已作废」的声明，也没有「origin 必须有出发地证据」的服务端对应校验**。

### 1.3 真实 GLM 抽取与「成都」为何被误抽为 `origin`

`app/services/conversation/orchestrator.py:96-106` 调用 `llm.json_chat(_build_extract_messages(conv), temperature=0.0)`；`app/services/llm.py:52-66` 开启 `response_format={"type":"json_object"}` 并要求 JSON 解析。

**FIX-A 只读复现（2 次真实调用，见 §4）**：用 `conv.profile` 与 `conv.messages` 精确复刻 STEP3 后状态，仅调用 `_build_extract_messages` 送 `glm-4-flash`，调用 #1 返回与 REAL-GLM-005 STEP4 **完全一致**的旧值集合与 `origin=成都`（3.343s）。证明复活由**抽取 prompt 本身**决定，与持久化/测试脚手架无关。

**「成都」误标机制**：prompt 把纠正后的 `destination=成都` 放在「已抽取到的信息（如有新信息，可以修正之前的判断）」里，语义上是「可被推翻的过往抽取结果」；而「想去西安…」在「用户的完整发言」中是**用户直接原话**，与 `EXTRACT_PROMPT:77` 的「用户提到『去北京』就填 destination」高度匹配。模型在「综合以上全部内容」与「以最新为准」的双重指示下调和冲突：把有显式「去…」原话支撑的「西安」恢复为 `destination`，把结构化状态里无法归类的「成都」另寻语义角色塞进 `origin`，尽管全程没有任何「从成都出发」的用户表述（违反 `EXTRACT_PROMPT:80`）。服务端 `_FIELD_EVIDENCE`（`profile.py:27-32`）只覆盖 `companions` 与 `pace`，**`origin` 无证据校验**，故该幻觉被原样放行。

### 1.4 `_merge_profile` 覆盖 → 全表面旧值复原

`orchestrator.py:112-127` 的证据过滤与合并：

1. `user_text_all = _all_user_text(conv)`（`profile.py:47-48` 拼接全部用户原话，包含「西安」「兵马俑」「玩8小时」「父母」）。
2. `:114-116` 仅对 `k in _FIELD_EVIDENCE`（`companions`/`pace`）校验：`companions=父母` 因首轮原话含「父母」而通过；`destination`/`origin`/`hours`/`must_see` 均不在表中，直接通过；清洗（`:117-126`）去掉占位词后 `filtered` 保留了全部旧值 + `origin=成都`。
3. `:127 conv.profile = _merge_profile(conv.profile, filtered)`（`profile.py:88-138`）：
   - `:137 else: out[k] = v` → `destination` 由「成都」被标量覆盖为「西安」，`origin=成都` 写入；
   - `:128-131` → `hours` 经 `_norm_hours` 写回 8（此前已被 `corrections.py` 显式 pop 清除）；
   - `:115-121` → `must_see` 列表**去重累加**，已删的「兵马俑」重新并入 `["大雁塔","兵马俑"]`；
   - 无任何「已被用户纠正/清除的值不得由聊天抽取重新引入」的守卫，也不改 `_merge_profile` 本身语义（`corrections.py:14-15` 明确要求保持其聊天抽取语义）。
4. `:132` 写 `_turns=2`，`:135` 重算 `ready`；`:150` 之后的回复 prompt `_build_reply_messages`（`prompts.py:166-175`）把污染后的 `conv.profile` 作为「已知信息」；`:197-198` 数据边界据此判定 `dest=西安`；`app/routers/chat.py:84-85` 输出 `public_profile(conv.profile)` 与 `profile_summary(conv.profile)`（含「8 小时」「必去：大雁塔、兵马俑」），`known_info` 视图亦从同一画像投影。旧值在画像/顶层摘要/known_info 三处全面复活。

### 1.5 为何离线 FakeLLM 第二轮返回 `{}` 未暴露

- `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_smoke.py:131-142` 的 `--dry-run` `_DryLLM.json_chat`：第 1 次返回固定首轮画像，第 2 次起 `return {}`；
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/smoke_e2e.py:87-99` 的 `FakeLLM.json_chat` 同样第 2 次 `return {}`；
- 当 `new_profile={}` 时 `filtered={}`，`_merge_profile(conv.profile, {})` 原样返回纠正后的画像，因此离线 1077 项测试与 55 项端到端冒烟**从未覆盖「模型从全量历史再次抽出旧值」这一真实模型行为**，SC-002「纠正生效、旧值失效」的离线证据在真实 GLM 下不成立。

---

## 2. 候选方案逐个评估

公共不变量基线（每个方案均逐项对照）：
- 004 两次独立模型调用（`orchestrator.py:6-10`、宪法 II）：`json_chat` 抽取 + `chat_raw` 回复，不得合并为一次；
- 画像先合并再回复（BUG-11，`orchestrator.py:9-10`、`:108-127` 早于 `:149`）：保持时序；
- 工具白名单 `_sanitize_tool_calls`（`policies.py`）、数据边界 `_is_supported_destination` + `blocked` 拦截（`orchestrator.py:173-176`、`:193-198`、`:231-238`）：不动；
- `_merge_profile` 聊天抽取语义（`profile.py:88-138`，列表去重累加、标量覆盖、`_remove` 先删后加）：不动；
- 既有 1077 项离线测试断言、OpenAPI baseline（仅 2 条 additive 路径，`/api/chat` 零差异）、前端 9/5/8 字段契约（Jinja + Vite 双路径）：不得弱化或修改断言迎合模型；
- 宪法 II「模型负责表达，代码负责约束」（`.specify/memory/constitution.md:28-35`）：可复算、可解释的约束必须由服务端代码硬性执行，不得只依赖提示词。

### 方案 A：抽取 Prompt 历史裁剪 + 纠正标注（纯 prompt 侧）

| 维度 | 内容 |
|---|---|
| 改动文件与机制 | `app/services/conversation/prompts.py:190-213`：将 `user_lines` 从全量裁剪为「仅本轮用户原话」或「最近 N 轮 + 明确标注已失效旧值」；把 `conv.profile` 标注为「权威当前事实（用户已确认，覆盖历史原话）」，追加「只输出本轮新得知/修正字段，无新信息返回 `{}`」「已被纠正/清除的旧值禁止再抽」「`origin` 仅在用户明确说『从某地出发』时填」。若需失效值清单，另在 `models.py`/`corrections.py` 增内部标注字段。 |
| 对 004 两次独立调用/画像先合并再回复 | 不变（仅改抽取消息内容，调用次数与时序不变）。 |
| 工具白名单/数据边界 | 不变。 |
| `_merge_profile` 语义 | 不变。 |
| 既有 1077 项测试断言 | 现有测试无对 `_build_extract_messages` 全文的断言（全仓 grep 无命中），风险低；需补离线单测锁定裁剪行为。 |
| OpenAPI/前端契约 | 零变更（响应字段集、baseline 均不变）。 |
| 宪法 II 影响 | **弱**：主要把约束交给提示词，仅靠 prompt 不满足「代码负责约束」。 |
| 是否足以阻止 `origin` 误标 | **否（不充分）**。FIX-A 诊断调用 #2 的裁剪+权威标注变体本轮返回 `{}`，说明可缓解；但仅 1 次调用、非确定性保证，且 `origin` 无服务端证据守卫，换措辞/换轮次仍可能把画像中城市改标 `origin`。只能作纵深防御层。 |
| 代价/工期 | 1–2 文件，约 0.5–1 人日（含单测 + ≤2 次真实调用验证）。 |
| 真实模型回归策略 | 复用 REAL-GLM-005 链路（4 次 `glm-4-flash`，隔离库 + 进程内凭证），断言 9 项 DIFF 消失；另需多措辞/多轮次抽样才敢评估泛化，样本成本高。 |
| 优点 | 最小改动、无会话状态扩展、token 下降（历史裁剪）、不触碰持久化。 |
| 缺点 | 过度裁剪会损失 `prompts.py:199` 注释所述「动机往往在后面才显出来」的多轮抽取能力；提示词不能给出确定性不变量；注入旧值清单会增加 token 与提示词注入面。 |

### 方案 B：纠正后历史显式标注 / 会话内失效值墓碑 + 服务端确定性守卫（推荐）

由三层组成，核心是 B2：

| 维度 | 内容 |
|---|---|
| 改动文件与机制 | **B1 墓碑**：`app/services/conversation/models.py` 增内部默认字段（如 `_void` / 纠正账本，`_` 前缀、`to_dict()` 不输出）；`app/services/conversation/corrections.py:317-348` 在 `apply_profile_corrections` 写入时记录 `(field, op, old_value, turn)`：`replace`/`clear` 记旧值或整字段清空，`remove_value` 记被删列表项；`app/services/conversation/store.py:111-136` 反序列化旧会话缺字段时兼容默认空墓碑；`prompts.py` 的抽取消息把 `conv.profile` 声明为权威并附「已作废的失效值（禁止再抽）」段。<br>**B2 确定性守卫（核心）**：新增纯函数模块 `app/services/conversation/correction_guard.py`，在 `orchestrator.py:112-127` 证据过滤之后、`_merge_profile` 之前执行：① 墓碑拦截——丢弃 `filtered` 中命中墓碑的标量/列表项/已 clear 字段，**仅当本轮用户新发言 `user_text` 明确重新提起该值时解禁**（允许用户改主意）；② `origin` 证据守卫——要求 `origin` 必须在用户原话中有「从…出发/出发地/起点」证据且值出现在用户原话中（与 `profile.py:27-44` 的 `_FIELD_EVIDENCE`/`_has_evidence` 同模式），无证据则丢弃。<br>**B3 prompt 侧配合**：`prompts.py:203-211` 明确「已确认画像为权威；历史原话中已被纠正的旧值作废；无新信息返回 `{}`」。 |
| 对 004 两次独立调用/画像先合并再回复 | 不变；守卫与合并仍全部发生在步骤 4（早于步骤 5 ready、步骤 6 回复），回复上下文读到的是干净画像。 |
| 工具白名单/数据边界 | 不变；间接受益（不会因旧值 `西安` 误触数据边界拦截与错误话术）。 |
| `_merge_profile` 语义 | **不改**（`corrections.py:14-15` 要求保持聊天抽取语义）；守卫以「过滤 `new_profile`」方式前置，对既有 `_merge_profile` 单测零影响。 |
| 既有 1077 项测试断言 | 新增 `_` 内部字段不进 `to_dict()`（`models.py:22-30`）、不进 `public_profile`（`wtt_core/profile.py:108-110`）、不进 `known_info`（`known_info.py:70-80`）；旧会话 JSON 用默认空墓碑兼容；新增纯函数单测与端到端用例，不修改既有断言。 |
| OpenAPI/前端契约 | 零变更：`/api/chat` 9 字段、KnownInfoView 5 字段、CorrectionResult 8 字段均不变；baseline 维持仅 2 条 additive 路径、`/api/chat` 零差异。 |
| 宪法 II 影响 | **正向兑现**：旧值不复活与 `origin` 证据要求成为代码层确定性约束，而非 prompt 祈求；与既有 `_has_evidence`（`profile.py:35-44`）、数据边界硬拦（`orchestrator.py:193-195`）同构。 |
| 是否足以阻止 `origin` 误标 | **是**。即使模型在任意轮次输出 `origin=成都`，守卫 ② 因用户原话无「从成都出发」证据而确定性丢弃；守卫 ① 同步阻止 `destination=西安`、`hours=8`、列表项「兵马俑」复活。 |
| 代价/工期 | 新增 1 个纯函数模块 + 改 5 个服务文件 + 新增 ≥20 项单测；约 1.5–2.5 人日。主要风险是墓碑生命周期与「用户后续改主意」的交互需定义清晰，以及登录会话序列化兼容回归。 |
| 真实模型回归策略 | 复用 REAL-GLM-005 链路（4 次 `glm-4-flash`，隔离库、进程内凭证、调用计数硬上限、sqlite 路径守卫、secret_scan）：断言原 9 项 DIFF 全消、28 项硬判据全过、`origin` 不在画像、三表面无旧值、9 字段不变；另补 1 组「用户明确重新提起旧值 / 明确说从某地出发」用例（≤2 次调用）验证不过度拦截。 |
| 优点 | 唯一给出确定性不变量；最小暴露与隔离天然安全；不动 `_merge_profile`、不动 004 冻结模块、不动契约；可离线 100% 单测覆盖守卫逻辑。 |
| 缺点 | 引入会话内内部状态（墓碑）与序列化兼容面；墓碑解禁规则需仔细设计；prompt 注入墓碑略增 token。 |

### 方案 C：抽取 Prompt 历史裁剪/权威标注 + 仅 `origin` 服务端证据守卫（轻量中间态）

| 维度 | 内容 |
|---|---|
| 改动文件与机制 | `prompts.py:190-213` 同方案 A 的历史裁剪/权威标注；`orchestrator.py`/`profile.py` 仅增加 `origin` 证据校验（把 `origin` 纳入 `_FIELD_EVIDENCE` 或独立守卫）；**不引入会话内墓碑**，`models.py`/`store.py`/`corrections.py` 不动。 |
| 对不变量影响 | 两次独立调用、先合并再回复、工具白名单/数据边界、`_merge_profile`、1077 项断言、OpenAPI/前端契约均不变；宪法 II 部分满足（`origin` 由代码约束，旧值不复活仍主要靠 prompt）。 |
| 是否足以阻止 `origin` 误标 | **部分**：`origin` 误标可被确定性阻止；但旧值复活仅靠 prompt 抑制，非确定性保证（诊断 #2 仅 1 次返回 `{}` 不构成泛化证据），不满足「代码负责约束」对「旧值不再复活」的强要求。 |
| 代价/工期 | 约 1–1.5 人日；无会话状态/持久化兼容风险。 |
| 真实模型回归策略 | 同方案 A（4 次主链路），但必须额外做多轮/多措辞抽样以评估旧值复活残留概率，预算高于方案 B 的确定性验证。 |
| 优点 | 比 B 少改 3 个文件、无墓碑生命周期问题；能立即堵住 `origin` 误标这一明显错误。 |
| 缺点 | 旧值复活仍为概率性风险，真实 GLM 换场景可能再次触发验收判据 2 失败。适合作为人工不愿引入会话内状态时的降级备选。 |

---

## 3. 推荐方案与包 B 建议

### 3.1 推荐：方案 B（B2 服务端确定性守卫为核心 + B1 会话内墓碑 + B3 prompt 权威标注）

理由：

1. **证据指向 prompt 与服务端双重缺口**：FIX-A 调用 #1 仅凭 `_build_extract_messages` 就确定性复现了 STEP4 全部旧值 + `origin=成都`；调用 #2 的裁剪 prompt 虽返回 `{}`，但 1 次样本无法作为确定性保证，且 `origin` 仍无服务端证据校验。
2. **契合宪法 II 与项目既有实测教训**：`profile.py:35-44` 因「glm-4-flash 会无视 prompt 不要推测」而引入 `_has_evidence`，`orchestrator.py:193-195` 因「光靠 prompt 告知无效」而引入数据边界硬拦；旧值复活与 `origin` 幻觉同属模型不可靠类问题，必须落到代码层。
3. **不破坏既有冻结面**：不改 `_merge_profile` 语义、不动 `wtt_core/**`、不动 004 guidance/policies、不改 OpenAPI baseline 与前端契约、不弱化 1077 项断言；墓碑用 `_` 内部字段，最小暴露天然成立。
4. **用户改主意仍被尊重**：墓碑解绑于「本轮新发言明确重新提起」而非永久封禁，兼顾 SC-002 旧值失效与正常对话演化。

### 3.2 包 B 建议写域

- **允许新增/修改**：`app/services/conversation/correction_guard.py`（新纯函数守卫）、`app/services/conversation/models.py`、`app/services/conversation/corrections.py`、`app/services/conversation/orchestrator.py`、`app/services/conversation/prompts.py`、`app/services/conversation/store.py`（仅兼容反序列化）、`tests/test_correction_guard.py`（新增测试；可另增既有测试文件末尾的 additive 用例，不改既有断言）。
- **禁止触碰**：`wtt_core/**`、004 `guidance.py`/`policies.py`、既有测试断言、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js`、`app/routers/chat.py`、`app/routers/me.py`、`.env`、台账与流程文件；不 commit/push、不 `git add -A`。

### 3.3 包 B 验收判据

1. **离线全量回归**：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` → 全通过且总数 ≥1077；`test_openapi_contract.py` + `test_frontend_contract.py` → 全通过；`node --test web/tests/walks.test.js` → 16 passed；`cd web; pnpm build` → exit 0；OpenAPI baseline 保持仅 2 条 additive 路径、`/api/chat` 零差异。
2. **新增离线单测（≥20 项）**：墓碑写入/读取/旧会话兼容、标量旧值/已 clear 字段/列表已删项拦截、用户本轮明确重新提起旧值解禁、`origin` 无出发地证据被拒与有证据放行、守卫不触库/零 LLM/不追加 messages、`public_profile`/`known_info`/`to_dict()` 不泄漏墓碑字段、匿名会话不触库、纠正因为批次原子性不变。
3. **真实模型回归（单独审批）**：复用 REAL-GLM-005 链路与隔离措施（隔离库、`sqlite3.connect` 路径守卫、进程内凭证、网络/调用计数硬上限）：`glm-4-flash`、28 项硬判据全过、9 项 DIFF 全消、`origin` 不在画像、`profile`/顶层 `summary`/`known_info` 三表面无旧值、`/api/chat` 9 字段与 `known_info` 5 字段不变、`data/wtt.db` absent、secret_scan `LEAK_HITS=0`。
4. **禁止**通过回改产品断言、阈值或 baseline 迎合真实模型。

### 3.4 包 B 真实调用预算

建议 **≤6 次 `glm-4-flash`**：主链路 4 次（chat1 抽取+回复、corrections 零调用、chat2 抽取+回复）+ 1 组「用户改主意明确重新确认旧值 / 明确说从某地出发」变体 2 次；失败即停；凭证仅进程内注入、隔离库临时目录、绝不写凭证明文、绝不触碰真实 `data/wtt.db`。若人工希望更保守，可先只批主链路 4 次。

---

## 4. FIX-A 真实调用复现记录（只读诊断）

- **位置**：脚本与输出均在 `C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-a/`（`repro_probe.py`、`exact_chat2_extract_prompt.txt`、`hardened_extract_prompt.txt`、`probe_report.json`）；未新增/修改任何产品代码、测试或 baseline。
- **隔离**：共享凭证仅进程内注入；纯内存构造 `Conversation`（不建库不写库）；`sqlite3.connect` 路径守卫；`data/wtt.db` 运行前后 **ABSENT**。
- **模型与次数**：`glm-4-flash`，**2 次**（上限 2，失败即停，实际 0 失败），总 4.036s：
  - `#1` 原样 `_build_extract_messages(conv)`（3.343s）：返回 `destination=西安, origin=成都, hours=8, must_see=["兵马俑","大雁塔"], primary_intensity=3, secondary=["美食/感官"], companions="父母"`，与 REAL-GLM-005 STEP4 的旧值复活及 `origin` 误标完全一致 → 确认根因在抽取 prompt + 缺少服务端守卫。
  - `#2` 历史裁剪 + 当前画像权威 + `origin` 证据约束变体（0.693s）：返回 `{}` → 说明 prompt 侧可缓解，但仅 1 次样本不足以作为确定性保证，需服务端守卫兜底。
- **密钥扫描**：对临时目录全部 4 个文件与共享凭证中的 8 个秘密值逐项比对，`LEAK_HITS=0`、`LEAK_FREE=True`（`GLM_MODEL` 等非秘密配置值不计入）。

---

## 5. 证据路径

- 任务书：`specs/005-known-info-list/dispatches/FIX-A-resurrection-plan.md`
- 主验收证据：`specs/005-known-info-list/validation-evidence.md` §1、§2、§4、§5、§8
- REAL-GLM-005 产物：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_report.json`（`diffs` 9 项）、`real_glm.log`、`real_glm_smoke.py`、`secret_scan.txt`
- 离线冒烟对照：`C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/smoke_e2e.py`、`smoke_e2e.output.txt`
- FIX-A 诊断：`C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-a/probe_report.json`、`exact_chat2_extract_prompt.txt`、`hardened_extract_prompt.txt`
- 只读核对源码：`app/services/conversation/prompts.py:54-120,190-213`、`orchestrator.py:93-106,112-127,149,193-198,256`、`profile.py:27-48,88-138`、`corrections.py:14-15,217-348`、`known_info.py:141-182`、`store.py:50-136`、`models.py:8-30`、`app/routers/chat.py:84-85,147-148`、`app/routers/session_profile.py:53-56,59-97`、`wtt_core/profile.py:78-110`、`app/services/llm.py:52-66`、`app/services/conversation/guidance.py:1-19`、`.specify/memory/constitution.md:28-35`
