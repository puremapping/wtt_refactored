# Contracts K1–K7: 信源反馈与优先级学习（防茧房）

> 冻结于 `/speckit.plan`（2026-12-26）。实现与验收以此契约为准；字段级约束权威定义见 [data-model.md](../data-model.md)。

## K1. 信源键与反馈主体契约

- **信源键** `source_key_for(source_url, source_kind, source_name)`（后端）与 `sourceKeyFromCitation(citation)`（前端）：http(s) 合法 URL → `"domain:" + hostname小写去www.`；否则 `"kind:" + source_kind.strip() + ":" + source_name.strip()`。长度 1–200、无控制字符。
- **主体**：登录取服务端 `current_user_optional` → `(kind="user", id=str(user["id"]))`；匿名取 header `X-Feedback-Anon-Id`，格式 `^[A-Za-z0-9_-]{8,64}$`。请求体里的 `user_id` 字段一律不采信（忽略）。
- **隔离**：登录读写 SQL 全部带 `WHERE user_id=?`；匿名只在进程内 `_ANON_STORE`（带锁 + 滑动 TTL 默认 86400s），**绝不写 `source_feedback` 表**。跨主体读取/写入/重置完全不可达（测试覆盖伪造 `user_id`、他人 `source_key` 重置等越权尝试）。

## K2. 反馈记录与三态写契约

- `value` ∈ `{"up", "down", "clear"}`；`dimension` ∈ `{"*"}` ∪ `set(evidence.DIMENSIONS)`（默认 `"*"`）；`reason` ∈ `{"", "accurate", "helpful", "spammy", "outdated", "unreliable"}`（映射 `REASON_LABELS`）。
- 存储列（`source_feedback` 表）与 `FeedbackItem` 字段严格遵循 data-model §2.3 / §3.2。
- 设值幂等：`up`/`up` 不产生第二行；`up`→`down` 更新同一行 `value`（与 `reason`）及 `updated_at`；**相同 `(value, reason, dimension)` 重复提交不改变 `updated_at`**。`clear` 删除该行，幂等返回 `cleared: true` 与 `item.weight=1.0, item.value="clear"`。
- 所有校验失败返回 **400** 且不写库；写接口超限返回 **429** 且不写库。

## K3. 权重公式、边界与衰减契约

- 纯函数 `compute_weight(feedback_rows, dimension="*", *, now, min_w=None, max_w=None, step=None, half_life_days=None)`：
  - `age = max(0, now - updated_at)`；`decay = 0.5 ** (age / (half_life_days*86400))`；`net` 为匹配行（`dimension=="*"` 时只算全局行；否则算全局行 + 该维度行）的贡献和（`up`=+1、`down`=-1）。
  - `weight = min(max_w, max(min_w, 1.0 + step * net))`；无匹配行精确 `1.0`。默认 `min_w=0.6, max_w=1.8, step=0.1, half_life_days=30`。
- 半衰期点：单笔 `up` 在 `age = 30天` 时贡献为 `0.5`、在 `60天` 时为 `0.25`（容差 ≤1e-6），`factor - 1` 同比减半；权重因子不超出 `[0.6, 1.8]`、不为负、中性恒 1.0。

## K4. 防茧房优先级契约

1. **事实与状态不动**：`cross_check_records`/`build_cross_checks` 的 `status`、`status_label`、`objective`/`subjective` 汇总、`distinct_values`、`record_count`、`distinct_sources`、`demo_only` 与 `citations` 顺序/集合不因权重改变。
2. **展示排序**：`priority_citations`（及前端 `sortCitationsByWeight`）对全量引用做稳定重排（按 `preference_weight` 降序、原顺序升序），**长度与输入相等、不删除任何引用**；每条附 `preference_weight` 与 `preference_label`。
3. **模型代表**（`evidence.build_prompt_evidence_text(city, limit=12, weights=None)`）：
   - `weights=None` 或对所有 citation 解析出的 factor 全为 1.0（容差 1e-9）→ 走/返回 `_select_prompt_citations(group)`，输出与原版逐字一致。
   - 非中性时：多值/冲突组先按值优选覆盖不同结论值（≤4 个值时 100% 覆盖）；剩余名额优先补未出现的 `source_kind`（探索保底）再按权重补；单值组第 1 个权重最高、第 2 个优先不同 `source_kind`。
   - 每条代表行仍由 `_format_prompt_citation` 输出（含公开可信度标签、时间口径标签、演示提示）；头部与底部「不得编造/不同说法如实说明」约束文本不变。
4. **公开可信度不被改写**：`citation["credibility"]` 与模型喂料中的「可信度：高/中/低」保持原值；前端个人偏好只用 `renderFeedbackControls` 的独立控件/徽标呈现。

## K5. HTTP 接口契约（OpenAPI baseline 仅新增这 4 条路径）

| 路径 | 方法 | 成功响应键集合 | 失败状态码 |
|---|---|---|---|
| `/api/evidence/feedback` | GET | `ok, items, defaults`（`defaults` 含 `min_weight,max_weight,step,half_life_days`） | 200（匿名无 header 返回空 `items`） |
| `/api/evidence/feedback` | POST | `ok, item, cleared` | 400（参数/目标/匿名头）或 429（写限流，零写库） |
| `/api/evidence/feedback/reset` | POST | `ok, cleared`（int ≥0） | 400（参数/匿名头）或 429（零写库） |
| `/api/evidence/priorities` | GET | `ok, groups, filters`（`include_prompt=1` 时额外含 `prompt_text`） | 400（`city/name/dimension/limit/include_prompt` 校验同 007 + `include_prompt` 仅 `0/1`） |

- 每个 `PriorityGroup` 在原 group 全部键基础上**新增** `priority_citations` 与 `prompt_citation_ids`（`priority_citations` 各项在原 citation 键基础上新增 `preference_weight`、`preference_label`）；原 `citations` 键原样保留。
- OpenAPI 的 requestBody：为严格保证非法 JSON/非 dict body 返回 400 而非 FastAPI 422，POST 路由采用 `request: Request` 手动解析 JSON 并校验（不用 Pydantic body 模型触发 422）。OpenAPI 节点与 baseline 自洽即可；测试断言 HTTP 行为。
- `tests/baseline/openapi-baseline.json` 仅新增 **3 个 path key**：`/api/evidence/feedback`（含 `get` 与 `post` 两个 operation）、`/api/evidence/feedback/reset`（仅 `post`）、`/api/evidence/priorities`（仅 `get`）。HTTP operation 共 4 个，新 path 共 3 个。深度比对断言：`set(added_paths) == {"/api/evidence/feedback","/api/evidence/feedback/reset","/api/evidence/priorities"}` 且 `len(added_paths) == 3`、`removed_paths == []`、其余 41 个 paths 与 `components` 与 HEAD 完全相等；`/api/evidence/feedback` 方法排序后为 `["get","post"]`，其余两新路径分别为 `["post"]` 与 `["get"]`。

## K6. 前端纯函数与可选渲染参数契约

- `web/src/evidence.js` 导出（`app/static/evidence.js` 同名 IIFE 内函数）以下标识符：`sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、`renderFeedbackControls`；且两份文件文本含 `/api/evidence/feedback`、`/api/evidence/feedback/reset`、`/api/evidence/priorities` 与 `X-Feedback-Anon-Id`。
- `renderCitation(c)`（单参）与 `renderDimensionGroup(g)`（单参）输出 HTML 与 008 完成后**完全相同**；传第二参数时只在 citation 内追加 `renderFeedbackControls` 或按 `priorityCitations` 排序渲染，全部动态字段仍 `escapeHtml`/`safeUrl`。
- `renderFeedbackControls` 输出的 `data-source-key`、`data-fb-action` 属性值经过转义/白名单（action 只可能是 `up`/`down`/`clear`）；不含未转义输入。
- `timeBasisLabel('collected')` → `'采集整理时间'`、`onlineTimeLabel({retrieved_at:'...'})` → `'检索时间'`、`onlineTimeLabel({published_date:'2026-01-01',...})` → `'发布时间'`；绝不把采集/检索时间标成 `'发布时间'`。
- 不改 `web/src/app.js`、`app/static/app.js`（无 `wtt:` 新增派发，两份 diff 为空）、两份 `chat.html`、`web/src/style.css`；7 入口文件集合不变。

## K7. 离线、安全与写域契约

- 测试默认：无真实网络（不访问 Tavily/任何外网）、无真实 Key 依赖、零真实 LLM 调用（本特性代码不 import LLM 客户端）；`tmp_db` 临时库 + 内存反馈存储；测试前后 `data/wtt.db`（含 `-wal`/`-shm`）不存在。
- 密钥无涉（本特性不读取 `TAVILY_API_KEY`）；匿名 `anon_id` 只在请求头/URL 参数校验范围内使用，日志不打印完整敏感会话 token。
- OpenAPI baseline 更新必须先冻结路由再执行，仅 +3 新 path；`/api/chat` 9 字段不变；全量 pytest（`tests/ products/miniapp/mvp/tests/ -o addopts=""`）、node 测试、`pnpm build` 全绿；tracked 写域仅限 plan「Source Code」列出文件。
