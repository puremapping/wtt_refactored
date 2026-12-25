# Dispatch D07：T009 前端纯函数 Node 测试先行（`web/tests/evidence-search.test.js`）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T009（US2 前端测试先行）
- **目标**：只写 `web/tests/evidence-search.test.js`，测试 `web/src/evidence.js` 将导出的 `credibilityLabel` / `renderOnlineCitation` / `renderOnlineResults`；跑出干净红灯。

## 必读（只读）

- `specs/008-source-search/data-model.md` §2、§5.2、§8
- `specs/008-source-search/contracts/evidence-search-contracts.md` K6
- `specs/008-source-search/quickstart.md`
- 现有 `web/tests/evidence.test.js`（测试风格：`node:test` + `assert/strict`）、`web/src/evidence.js`（现有导出与 `escapeHtml`/`safeUrl` 实现风格）

## 写域（只允许新建 1 个文件）

- `web/tests/evidence-search.test.js`

禁止改 `web/src/*`、`app/static/*` 或其他测试；不 `git add/commit/push`；零网络/LLM。

## 测试内容（≥10 个 `test()`）

- `credibilityLabel`：`high`→「高可信」、`medium`→「中可信」、`low`→「低可信」、未知回退（如 `medium` 或「未知」按契约，测试按 data-model §8 文案）。
- `renderOnlineCitation`：
  - 含标题、`site_name`、`retrieved_at`、`snippet`、`rule_matches` 中文标签（如「是否免费：免费」/等级）、可信度与 `credibility_reason`。
  - 注入 `<img src=x onerror=alert(1)>`、`<script>` 被转义（不出现未转义标签）。
  - `javascript:` / `data:` / `demo://` URL 不生成 `<a href>`；安全 http(s) 链接带 `rel="noopener noreferrer"` 且 href 转义。
  - `published_date` 与 `retrieved_at` 展示（缺失 `published_date` 不显示空字段）。
- `renderOnlineResults`：
  - `from_cache: true` 含「缓存结果」与检索时间；
  - `ok: false` 显示 `degraded.message`；
  - 空 citations 显示「本次未搜到相关公开来源」；
  - 正常结果渲染全部 citations 不截断。
- 导入方式：`import { credibilityLabel, renderOnlineCitation, renderOnlineResults } from '../src/evidence.js'`（若当前未导出，模块加载后调用 undefined 会抛错 → 测试 failed，可接受；确保文件本身 `node --check` 通过）。

## 验收判据

- `node --check web/tests/evidence-search.test.js` 退出 0。
- `node --test web/tests/evidence-search.test.js` 运行完成、`pass 0`、`fail > 0`（缺函数/断言失败），无语法/导入崩溃导致的 0 tests。
- 只新增 1 文件。

## 验证命令

```powershell
node --check web/tests/evidence-search.test.js
node --test web/tests/evidence-search.test.js
```

## 体量估计

约 8 分钟：单 node 测试文件。

## 回报格式

结论（test 数、pass/fail、失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
