# Dispatch D17：T018 前端时间口径守卫测试（仅末尾追加到 `web/tests/source-feedback.test.js`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T018（US3）
- **前置**：R2 通过（`renderCitation`/`timeBasisLabel`/`onlineTimeLabel` 已实现）。
- **目标**：在 `web/tests/source-feedback.test.js` **末尾追加**（不改任何已有行）时间口径防误标测试（≥3 个 `test()`），预期全绿。

## 写域（只允许 1 个文件）

- `web/tests/source-feedback.test.js`（仅末尾追加）

禁止改 `web/src/`、其他测试；不 `git add/commit/push`；零网络/LLM。

## 追加测试内容

1. `test('守卫：timeBasisLabel 全矩阵精确映射', ...)`：遍历 `[['published','发布时间'],['collected','采集整理时间'],['effective','生效时间'],['bogus',''],['', '']]` 断言 `timeBasisLabel` 结果严格相等。
2. `test('守卫：onlineTimeLabel 无发布时间绝不标发布时间', ...)`：5 个样例——`{published_date:'2026-01-02', retrieved_at:'...'}`→`'发布时间'`；`{retrieved_at:'2026-12-26T10:00:00'}`→`'检索时间'`；`{published_date:'', retrieved_at:'2026-12-26T10:00:00'}`→`'检索时间'`；`{published_date:null, retrieved_at:'...'}`→`'检索时间'`；`{}`→`''`；额外循环断言当 `!c.published_date` 时 `onlineTimeLabel(c) !== '发布时间'`。
3. `test('守卫：renderCitation 对 collected 时间标签不含发布时间', ...)`：构造 citation `{source_name:'在线资讯', source_url:'https://a.com/x', time_basis:'collected', evidence_time:'2026-12-26', evidence_type:'objective', credibility:'medium', value_label:'免费', summary:'摘要', is_demo:false}` → `renderCitation(c)` 含 `<span class="ev-time-basis">采集整理时间</span>`，且该 HTML 不含 `>发布时间<`（或不含 `ev-time-basis">发布时间`）。
4. 确认 `Path('data/wtt.db')` 不存在（可用 `fs.existsSync` 或只读 python 检查；node 里 `import fs from 'node:fs'` 用 `assert.equal(fs.existsSync('data/wtt.db'), false)`）。

## 验收判据

- 追加前后已有行字节前缀 SHA256 不变（脚本计算自证）。
- `node --check web/tests/source-feedback.test.js` exit 0；`node --test web/tests/source-feedback.test.js` 全 pass（0 fail）。
- 只改 1 文件且仅末尾追加。

## 验证命令

```powershell
node --check web/tests/source-feedback.test.js
node --test web/tests/source-feedback.test.js
```

## 体量估计

约 5 分钟：单文件追加 + 1 条 node 测试。

## 回报格式

结论（总 pass/fail 数、前缀哈希自证） → 证据路径 → 下一步建议。禁止只读一句就结束。
