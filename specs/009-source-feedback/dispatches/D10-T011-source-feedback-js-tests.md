# Dispatch D10：T011 前端反馈纯函数 Node 测试先行（`web/tests/source-feedback.test.js`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T011（US2 前端测试先行）
- **前置**：`web/src/evidence.js` 现有 007/008 函数（含 `renderCitation`、`renderDimensionGroup`、`escapeHtml`、`safeUrl`）；尚未有 009 导出。
- **目标**：只写 `web/tests/source-feedback.test.js`，覆盖 6 个新纯函数与 `renderCitation`/`renderDimensionGroup` 可选第二参数；跑出干净红灯（旧导出测试不受影响）。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §6（纯函数与可选参数行为）、§7；contracts K6
- `web/src/evidence.js` 的 `renderCitation`（看现有 HTML 类名与 `evidence_time` 输出）与 `web/tests/evidence.test.js`（测试 fixture 样式）

## 写域（只允许新建 1 个文件）

- `web/tests/source-feedback.test.js`

禁止改 `web/src/*`、`app/static/*` 或其他测试；不 `git add/commit/push`；零网络/LLM。

## 测试写法要求

- `import { test } from 'node:test'; import assert from 'node:assert/strict'; import * as mod from '../src/evidence.js';` 并定义 `function need(name) { const fn = mod[name]; assert.equal(typeof fn, 'function', '尚未导出函数 ' + name); return fn; }` 避免 ESM 链接期崩溃导致 0 tests。
- ≥12 个 `test()`，覆盖（按 data-model §6 精确字符串）：
  1. `sourceKeyFromCitation`：`{source_url:'https://www.example.com/a?x=1', source_kind:'web', source_name:'Example'}` → `'domain:example.com'`；`https://EXAMPLE.com:8443/x` → `'domain:example.com'`（hostname 不含端口且小写）；`{source_url:'demo://x', source_kind:'official', source_name:'四川文旅厅 '}` → `'kind:official:四川文旅厅'`；空 `source_url` → fallback。
  2. `sortCitationsByWeight`：3 个 citation（`evidence_id` 1,2,3）权重映射 `{1:1.0, 2:1.5, 3:1.5}` → 返回新数组 `[2,3,1]`（同权重保持原相对顺序 2 在 3 前），原数组顺序未变（仍是 `[1,2,3]`），返回数组 `!==` 原数组。
  3. `preferenceLabel`：`1.2` → `'偏好提升（权重 1.20）'`、`0.8` → `'偏好降低（权重 0.80）'`、`1` → `''`。
  4. `timeBasisLabel`：`published`/`collected`/`effective`/未知（`'x'`）→ `'发布时间'`/`'采集整理时间'`/`'生效时间'`/`''`；`onlineTimeLabel({published_date:'2026-01-02', retrieved_at:'2026-12-26T10:00:00'})==='发布时间'`、`onlineTimeLabel({retrieved_at:'2026-12-26T10:00:00'})==='检索时间'`（断言 `!== '发布时间'`）、`onlineTimeLabel({})===''`。
  5. `renderFeedbackControls(c, item)`：c 含 `source_url:'https://a.com/x'`、`source_name:'<img src=x onerror=1>'`；item 含 `source_key`（如 `'domain:a.com'` 或含引号测试转义）、`value:'up'`、`preference_label:'偏好提升（权重 1.10）'` → HTML 含 `data-fb-action="up"`、`"down"`、`"clear"` 三个字面量、`data-source-key` 属性值已转义（不含裸 `<img`）、up 按钮区域含 `ev-fb-active`、含偏好 label 文本。
  6. 可选第二参数兼容：
     - `renderCitation(c)` 与 `renderCitation(c, null)` 返回字符串**完全相等**，且不含 `data-fb-action`；
     - `renderDimensionGroup(g)` 与 `renderDimensionGroup(g, null)` 完全相等，且不含 `data-fb-action`；
     - `renderCitation(c, item)` 含 `data-fb-action` 且仍含原 `c.evidence_time` 与 `可信度：`（若 `c.credibility` 有值按现有 HTML 格式核对）；
     - `renderDimensionGroup(g, { priorityCitations: [c3, c1], feedbackBySource: {...} })`：当 `g.citations` 有 `[c1, c3]` 时输出 HTML 中 `c3.source_name` 出现位置在 `c1.source_name` 之前（indexOf 比较），且两者都在、控件已渲染（`data-fb-action` 存在）。`feedbackBySource` 键格式用 `sourceKey + '|' + dimension` 与全局 `sourceKey` 兼容——具体键规则以 data-model §6.2 为准，测试构造两种键都放一份以确保命中。

## 可机检验收判据

- `node --check web/tests/source-feedback.test.js` exit 0。
- `node --test web/tests/source-feedback.test.js` 运行完成：tests 数 ≥12、`pass == 0`（或仅 2 条「旧单参兼容性」守卫测试 pass 属正常——验收允许「缺导出函数的新测试全 failed，旧兼容守卫 pass」；记录精确 pass/fail 数与失败原因）。
- 只新增 1 文件。

## 验证命令

```powershell
node --check web/tests/source-feedback.test.js
node --test web/tests/source-feedback.test.js
```

## 体量估计

约 10 分钟：单 node 测试文件。

## 回报格式

结论（test 数、pass/fail 及哪些属旧兼容守卫 pass） → 证据路径 → 下一步建议。禁止只读一句就结束。
