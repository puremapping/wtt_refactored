# Dispatch P10：T011 前端纯函数 Node 测试先行（`web/tests/memory-panel.test.js`）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T011（US2 前端测试先行，与 R1 流水线并行）
- **目标**：只写 `web/tests/memory-panel.test.js`，覆盖 6 个导出纯函数（模块加载零 fetch 副作用）；跑出干净红灯。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §7.1；contracts K6
- `web/tests/source-feedback.test.js`（`import * as mod` + `need` 模式参考）

## 写域（只允许新建 1 个文件）

- `web/tests/memory-panel.test.js`

禁止改 `web/src/*` 或其他文件；不 `git add/commit/push`；零网络/LLM。

## 测试写法要求

- 顶部 `import { test } from 'node:test'; import assert from 'node:assert/strict';`；**在 import 模块前设置 `let fetchCalls = 0; const origFetch = globalThis.fetch; globalThis.fetch = (...a) => { fetchCalls++; throw new Error('unexpected fetch'); };`** 然后 `const mod = await import('../src/memory-panel.js');`（顶层 await import 在 ESM 中合法），断言 `fetchCalls === 0`（模块加载不拉数据），测试结束保持或还原 fetch（因为后续 `need` 纯函数不发请求）。用 `need(name)` 检查 `typeof mod[name] === 'function'`（避免静态命名导入在缺导出时 ESM 链接崩溃）。
- ≥10 个 `test()`，覆盖任务书全部：
  1. 6 个导出存在且为函数：`escapeHtml`、`memoryFieldLabel`、`formatProvenance`、`renderMemoryItem`、`renderCandidateItem`、`parseMemoryInputValue`；并加断言模块加载时 `fetchCalls === 0`。
  2. `escapeHtml`：`&<>"'` → `&amp; &lt; &gt; &quot; &#39;`；`escapeHtml('&lt;') === '&amp;lt;'`（先转 `&` 不重复转）；`escapeHtml(null)===''`、`escapeHtml(undefined)===''`、`escapeHtml(123)==='123'`。
  3. `memoryFieldLabel`：`pace`→`节奏偏好`、`companions`→`常用同伴`、`interests`→`兴趣点`、`avoid`→`避免项`，未知字段回退为非空字符串（断言 typeof string，不强绑未知值）。
  4. `parseMemoryInputValue`：列表字段（`interests`、`avoid`）`"古建筑， 咖啡馆、美食  " ` → `['古建筑','咖啡馆','美食']`、空段/纯空格被过滤；标量（`pace`）`" 适中 "` → `'适中'`。
  5. `formatProvenance`：对 `Memory`（含 `source_session_id:'ses_abc'`、`created_at`/`updated_at`、`evidence`）与 `Candidate`（含 `session_id:'ses_abc'`、`created_at`、`evidence`）均返回 `string`，包含 `'ses_abc'`；传入含 `<b>` 的 `evidence` 时返回的是纯文本包含原字符（断言 render 结果中会被转义，而非 format 必须转义——按 data-model：format 返回纯文本未转义）。
  6. `renderMemoryItem`：给完整 `Memory`（`id:'m_1'`, `field:'pace'`, `field_label:'节奏偏好'`, `value:'松散'`, `value_text:'松散'`, `source_session_id:'ses_1'`, `evidence:'我想松散'`, `created_at:'2026-12-26T10:00:00'`, `updated_at:'2026-12-26T11:00:00'`）→ HTML 含 `节奏偏好`、`松散`、`ses_1`、`data-mem-edit`、`data-mem-del` 与 `data-mem-id`（含 `"m_1"`）。
  7. `renderCandidateItem`：`kind:'update'` 时 HTML 含「更新偏好」与「松散/紧凑」文本、`data-cand-act="confirm"` 与 `data-cand-act="reject"` 及 `data-cand-id`；`kind:'new'` 时不含「更新偏好」（按契约 `item.kind === 'update'` 才提示）；`evidence` 为空字符串时不出现 `undefined` 或 `null` 字样。
  8. XSS 转义：`renderMemoryItem` 与 `renderCandidateItem` 接收 `value_text:'<script>alert(1)</script>'`、`evidence:'<img src=x onerror=alert(1)>'`、`field_label:'"><b>x</b>'`、`id:'"><script>'` → 输出 HTML **不含 `<script>`、不含 `<img `、不含 `"><b>`**，包含 `&lt;script&gt;` 和 `&quot;`。

## 验收判据

- `node --check web/tests/memory-panel.test.js` exit 0。
- `node --test web/tests/memory-panel.test.js` 运行完成：除「模块加载零 fetch」类若因文件不存在失败外，全部因模块不存在而 failed（`Cannot find module`/`ERR_MODULE_NOT_FOUND`），记录精确 tests/pass/fail 数（若模块文件不存在导致顶层 `await import` reject 使测试文件 0 tests 失败：**为避免 0 tests 情况，改用文件存在性容错**：用 `let mod = {}; try { mod = await import('../src/memory-panel.js'); } catch (e) { /* 模块不存在时 mod 为空对象 */ }` 包 try/catch，并在第一个 test 里 `assert.fail('memory-panel 模块不存在或加载失败: ...')`，这样 node --test 会稳定跑出 ≥10 个 test 全 failed 的红灯，而非文件级崩溃 0 tests）。请按这个 try/catch 容错方式写，确保 `tests >= 10` 且 `fail >= 10`。

## 验证命令

```powershell
node --check web/tests/memory-panel.test.js
node --test web/tests/memory-panel.test.js
```

## 体量估计

约 10 分钟：单 node 测试文件。

## 回报格式

结论（tests/pass/fail 数、无 0-tests 崩溃确认） → 证据路径 → 下一步建议。禁止只读一句就结束。
