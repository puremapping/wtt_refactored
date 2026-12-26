# Dispatch P17：T018 前端 XSS 与属性注入守卫（仅末尾追加到 `web/tests/memory-panel.test.js`）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T018（US3）
- **前置**：R2 通过（`memory-panel.js` 已实现）；`web/tests/memory-panel.test.js` 已存在。
- **目标**：在文件**末尾追加**（不改已有行，前缀 SHA256 自证）≥2 个 XSS/输入鲁棒守卫 `test()`，预期全绿。

## 写域（只允许 1 个文件）

- `web/tests/memory-panel.test.js`（仅末尾追加）

禁止改 `web/src/` 或已有测试行；不 `git add/commit/push`；零网络/LLM。

## 追加内容（≥2 个 `test()`）

1. `test('守卫：renderMemoryItem 恶意字段全转义无属性逃逸', ...)`：
   - 构造恶意 Memory 对象：`id: '"><script>alert(1)</script>'`、`field_label: '<img src=x onerror=alert(1)>'`、`value_text: '"><script>alert(2)</script>'`、`evidence: '"><b onmouseover=alert(3)>hi</b>'`、`source_session_id: '<script>alert(4)</script>'`；
   - 调 `renderMemoryItem` 返回 HTML `h`：断言 `!h.includes('<script>')`、`!h.includes('<img src=')`、`!h.includes('<b onmouseover=')`、`h.includes('&lt;script&gt;')`、`h.includes('&quot;&gt;')`；`parseMemoryInputValue('interests', null)` 返回空数组或字符串输入对应结果不抛异常，`parseMemoryInputValue('pace', 123)` 不抛异常。
2. `test('守卫：renderCandidateItem 恶意字段全转义且不改公开结构', ...)`：
   - 恶意 Candidate（各字段塞 `<script>`、`"><img ...>`、`javascript:alert(1)`）→ `renderCandidateItem` 输出不含 `<script>`、不含 `<img `，保留 `data-cand-act="confirm"`、`data-cand-act="reject"` 按钮，id 属性值内的引号已被 `&quot;` 转义（不存在 `" data-` 被注入属性的形式：`!"h.includes('" data-')` 不可靠因为正常属性间有空格——改为检查恶意标记 `javascript:alert` 若出现只以转义文本出现且不处于未转义引号内：简单断言 `!h.includes('javascript:alert(1)')` 或检查 `<img` 数量为 0 即可，别写过严导致误报，重点保证 `<script>`/`<img` 不生成与 `&quot;` 转义）。
3. `fs` 用 `import.meta.url` 定位仓库根 `data/wtt.db` 断言不存在（沿用源文件末尾已有的 `fileURLToPath(new URL('../../data/wtt.db', import.meta.url))` 写法，在测试体内 `await import('node:fs')` 不改头部 import）。

## 验收判据

- 追加前后已有内容前缀 SHA256 相等（计算并贴进回报）。
- `node --check web/tests/memory-panel.test.js` exit 0；`node --test web/tests/memory-panel.test.js` 全 pass（0 fail，记录总数）。

## 验证命令

```powershell
node --check web/tests/memory-panel.test.js
node --test web/tests/memory-panel.test.js
```

## 体量估计

约 5 分钟：末尾追加 + 一条 node 命令。

## 回报格式

结论（总 pass/fail 数、前缀哈希自证） → 证据路径 → 下一步建议。禁止只读一句就结束。
