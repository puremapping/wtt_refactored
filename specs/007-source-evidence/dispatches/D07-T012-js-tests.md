# Dispatch D07：T012 前端证据纯函数测试先行（node --test）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T012（US2 前端测试先行；与 W3a/W3c 并行写域互斥）
- **目标**：编写 `web/tests/evidence.test.js`，用 Node 内置 `node:test` 测 `web/src/evidence.js` 的纯渲染/安全函数（模块当前未建，预期红灯）。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K4、K6）
- `specs/007-source-evidence/data-model.md`（§1.2 状态中文标签、§6.2/§6.3）
- `web/tests/walks.test.js`（参考 Node 测试风格，**不改它**）

## 写域（只允许新建 1 个文件）

- `web/tests/evidence.test.js`

禁止改其他文件；不 `git add/commit/push`；零网络。测试文件本身语法必须合法（`node --check web/tests/evidence.test.js` 退出码 0）。

## 测试内容要求（≥ 10 个 test() 用例）

在文件顶部静态 import 也可接受（模块未建时 `node --test` 报 fail 属预期红灯）；用 `import { test } from 'node:test'; import assert from 'node:assert/strict';` 并从 `../src/evidence.js` import：
`escapeHtml, safeUrl, statusLabel, statusBadgeClass, renderCitation, renderDimensionGroup`。

构造测试 citation 与 group 辅助对象（字段对齐 K4 `SourceCitation` 13 键与 `DimensionCrossCheck`）：
1. `escapeHtml('&<>"\'')`：返回结果不含原始 `<` `>` `"` `'` 且不重复转义（先 `&` 再其他），含 `&amp;`、`&lt;`、`&gt;`。
2. `escapeHtml` 处理非字符串（如 `null`/`undefined`/`123`）：不抛异常，返回字符串（`null/undefined` → `""`）。
3. `safeUrl`：放行 `"https://example.com/a?x=1"`、`"http://gov.cn/"`；拦截 `"javascript:alert(1)"`、`"JavaScript:..."`（或 `safeUrl` 大小写绕过——要求 `safeUrl` 实现要 trim 且小写判断协议！在测试里加大小写混写 `JaVaScRiPt:` 必须返回 `""`）、`"data:text/html,x"`、`"file:///c/x"`、`"demo://abc/1"`、`"https://a b.com"`、空串/null → 一律 `""`。
4. `statusLabel`：`consistent`→`来源一致`、`conflicting`→`客观事实冲突`、`divergent_opinion`→`主观观点分歧`、`single_source`→`单一来源`、`empty`→`暂无证据`（5 个精确相等）。
5. `statusBadgeClass`：5 状态各自返回非空字符串且互不相同，以 `ev-` 开头。
6. `renderCitation` 普通来源：输出字符串含 `source_name`、`evidence_time`、`value_label`（或 `summary`）、`credibility` 标签（「高」等）；若 `source_url` 为安全 https URL → 含 `<a href="`（`href` 经转义）与 `rel="noopener noreferrer"`。
7. `renderCitation` XSS 与危险 URL：把 `source_name` 设为 `<img src=x onerror=alert(1)>`、`summary` 含 `<script>` → 输出**不含**未转义的 `<img` 或 `<script>`，且含 `&lt;img`；`source_url` 为 `javascript:...` 时输出**不含** `href="javascript:`（不生成可点击 javascript 链接）；`is_demo` 来源给 `demo://` 链接时不生成 `href="demo://`。
8. `renderCitation` 演示标识：`is_demo: true` → 输出含文字「演示」；`is_demo: false` 时无演示徽章（不强求无「演示」字，但徽章函数路径测试 true 必含）。
9. `renderDimensionGroup` 冲突全量保留：构造 `status="conflicting"`、`record_count=3`、`citations` 3 条不同值/来源（其中一条 `summary` 带 `<b>x</b>`）→ 输出含主状态「客观事实冲突」、3 个来源名称全部出现（验证未截断成 1 或 2 条）、注入文本被转义。
10. `renderDimensionGroup` 主客观双标签与演示提示：构造 `status="consistent"`（主取客观）但 `objective.status="consistent"`、`subjective.status="divergent_opinion"` → 输出同时含「客观口径」与「主观口径」字样及「主观观点分歧」；`demo_only=true` 时输出含「演示」提示。
11. `renderDimensionGroup` 空状态：`status="empty"`、`citations=[]` → 输出含「暂无证据」或「暂无来源记录」字样，不输出 `<a href`。

## 可机检验收判据

- 文件存在，`node --check web/tests/evidence.test.js` 通过。
- 运行 `node --test web/tests/evidence.test.js` 非退出码 0（当前 `evidence.js` 不存在导致失败 → 符合 TDD 红灯；确认输出中能看到失败摘要），并记录结果。
- 只新增本测试文件，无其他改动。

## 验证命令

```powershell
node --test web/tests/evidence.test.js
```

## 体量估计

约 8 分钟：1 个 Node 测试文件 + 1 条 `node --test` 验证链；与并行 D06/D08 写域互斥。

## 回报格式

结论（`node --check` 与 `node --test` 结果） → 证据路径（测试文件路径 + 输出关键行） → 下一步建议。
