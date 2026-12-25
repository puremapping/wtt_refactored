# Dispatch D14：T016 `web/tests/evidence-search.test.js` 末尾追加 `extractChatSearchQuery` 用例（US4）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T016
- **前置**：D10 完成（`evidence-search.test.js` 已存在且全绿）。
- **目标**：在 `web/tests/evidence-search.test.js` **末尾追加** `extractChatSearchQuery` 用例（不改已有任何 test 行），当前 `web/src/evidence.js` 未导出该函数 → 预期红灯。

## 必读（只读）

- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.4
- `web/tests/evidence-search.test.js` 现有内容（只追加，不改旧行）
- `web/src/evidence.js`（当前导出列表）

## 写域（只允许 1 个文件）

- `web/tests/evidence-search.test.js`（**仅末尾追加**，不改已有行）

禁止改 `web/src/*` 或其他文件；不 `git add/commit/push`；零网络/LLM。

## 追加内容

- 从 `../src/evidence.js` 导入 `extractChatSearchQuery`（若未导出，导入值为 undefined，调用即抛错 → 测试失败）。
- 用例：
  - `extractChatSearchQuery({ tool_calls: [{ name: "web_search", args: { query: "宽窄巷子 预约" } }] })` → `"宽窄巷子 预约"`；
  - 无 `tool_calls` → `""`；
  - `tool_calls` 中无 `web_search`（如只有 `generate_itinerary`）→ `""`；
  - `args.query` 为空/空白/非字符串 → `""`；
  - 多个 `web_search` → 取第一个非空 query。
- 原有测试行保持字节不变（可在回报里附追加前后文件行数/前缀哈希自证）。

## 验收判据

- `node --check web/tests/evidence-search.test.js` 退出 0。
- `node --test web/tests/evidence-search.test.js` 运行完成：已有用例仍 pass，新增 `extractChatSearchQuery` 用例 fail（缺函数）。
- 只改 1 文件，已有行未改。

## 验证命令

```powershell
node --check web/tests/evidence-search.test.js
node --test web/tests/evidence-search.test.js
```

## 体量估计

约 6 分钟：追加用例 + 1 条 node 测试。

## 回报格式

结论（总 test 数、pass/fail、失败仅新增项） → 证据路径 → 下一步建议。禁止只读一句就结束。
