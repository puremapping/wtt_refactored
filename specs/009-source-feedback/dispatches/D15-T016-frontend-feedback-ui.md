# Dispatch D15：T016 前端反馈 UI、偏好区块与可选渲染参数（US2）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T016
- **前置**：D10（`web/tests/source-feedback.test.js`）与 D11（`tests/test_source_feedback_frontend.py`）测试已落盘；D08/D13 后端反馈与 priorities 路由已就绪（前端测试本身不依赖真实后端在线）。
- **目标**：在双路径 `evidence.js/css` 追加 6 个纯函数、可选渲染参数、反馈按钮与「我的信源偏好」交互；使新 node/静态测试全绿，且 007/008 既有前端测试零改动全绿。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §6；contracts K6；quickstart §3
- `web/tests/source-feedback.test.js`（按测试实际断言对齐属性/键名/字符串）
- `tests/test_source_feedback_frontend.py`
- 现有 `web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`（重点看 `renderCitation`、`renderDimensionGroup`、`initSourceEvidencePanel` 渲染流程与 008 联网区 `MutationObserver` 顶部复位机制）

## 写域（只允许 4 个文件）

- `web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`

**禁止改**：两份 `app.js`、两份 `chat.html`、`web/src/style.css`、后端任何文件、测试文件；不 `git add/commit/push`；测试期间不发真实网络（测试文件本身只测纯函数）；不碰 `.env`。

## 实现要点

1. **6 个纯函数**（双路径同名同逻辑，`web/src/evidence.js` 加 `export`）：
   - `sourceKeyFromCitation(citation)`：与后端 `source_key_for` 完全一致（`http(s)` `new URL` 成功取 `.hostname.toLowerCase()` 去开头 `www.` → `'domain:'+host`；异常/非 http(s) → `'kind:'+String(c.source_kind||'').trim()+':'+String(c.source_name||'').trim()`）。
   - `sortCitationsByWeight(citations, weightByEvidenceId)`：不修改原数组，用 `map((c,i)=>[c,i]).sort(...)` 按 `(weight||1)` 降序、原索引升序返回新数组（权重取值支持 dict `{evidence_id: w}` 或函数——测试用 dict 即可，两者都兼容更好）。
   - `preferenceLabel(w)`：`w = Number(w)`；`Math.abs(w-1) < 1e-9` → `''`；`w > 1` → `'偏好提升（权重 ' + w.toFixed(2) + '）'`；否则 `'偏好降低（权重 ' + w.toFixed(2) + '）'`。
   - `timeBasisLabel(basis)`：映射 `published:'发布时间', collected:'采集整理时间', effective:'生效时间'`，未知/空 → `''`。
   - `onlineTimeLabel(c)`：`c && c.published_date` 非空 → `'发布时间'`；`c && c.retrieved_at` 非空 → `'检索时间'`；否则 `''`。
   - `renderFeedbackControls(c, item)`：输出 HTML 字符串（所有属性值 `escapeHtml`）：
     - 计算 `sk = (item && item.source_key) || sourceKeyFromCitation(c)`；方向 `v = (item && item.value) || 'none'`；
     - 返回 `<div class="ev-fb-actions" data-source-key="${escapeHtml(sk)}">` 内含 3 个 `<button type="button" class="ev-fb-btn[ ev-fb-active]" data-fb-action="up" data-source-key="...">有用</button>`（`value==='up'` 时加 `ev-fb-active`）、`down`（文案「不靠谱」，active 当 `value==='down'`）、`clear`（文案「撤销反馈」）+ 非空 `preference_label(item.weight ?? ...)`（优先用 `item.preference_label` 字符串，若无则算 `preferenceLabel`）包在 `<span class="ev-pref-label">` 里（若非空）+ `</div>`。确保 `data-fb-action="up"`、`data-fb-action="down"`、`data-fb-action="clear"` 字面量原样出现。
2. **既有渲染函数加可选第二参数（关键兼容约束）**：
   - `renderCitation(citation, feedbackItem)`：当 `feedbackItem === undefined || feedbackItem === null` 时**执行完全原代码返回原 HTML**（可以在末尾 return 前加 `if (feedbackItem != null) { ... }`：最干净写法是原函数第一行或末尾分支——**推荐**：函数签名改 `renderCitation(citation, feedbackItem)`，保留原 `parts` 拼装不变，只在 `return` 前判断 `if (feedbackItem != null) { parts.push(renderFeedbackControls(c, feedbackItem)); }` —— 注意原 `c` 是清洗后的局部变量，parts 顺序保持原顺序、在最后 push 控件 div → 单参时 `parts.join('')` 与原版逐字相等）。
   - `renderDimensionGroup(group, options)`：原 `citations` 常量与循环只在传了 `options && Array.isArray(options.priorityCitations)` 时替换列表为 `options.priorityCitations`，并对每条调用 `renderCitation(c, item)`（其中 `item` 从 `options.feedbackBySource` 查：`feedbackBySource[sourceKeyFromCitation(c) + '|' + (c.dimension || g.dimension || '')] || feedbackBySource[sourceKeyFromCitation(c)]`）；当 `options` 为空/null 时走原 `citations.map(function(c){ return renderCitation(c); })` 或保持原 `citations.map(renderCitation)` 表达式（**注意**：若原代码是 `citations.map(renderCitation)`，传第 2 参 index 会误传给 `feedbackItem`！**必须把 `.map(renderCitation)` 改成 `.map(function(c) { return renderCitation(c); })` 或在可选分支处理**——改成 `function(c){ return renderCitation(c, fbItem) }` 在 `fbItem` 为 null 时 `renderCitation` 返回原 HTML，既安全又逐字相等）。这是必查陷阱，请在自测里跑 `evidence.test.js` 15 条全过确认。
3. **CSS**：两份 `evidence.css` 末尾追加 `.ev-fb-actions`、`.ev-fb-btn`、`.ev-fb-btn.ev-fb-active`、`.ev-pref-label`、`.ev-feedback-summary` 等样式（保持两份 CSS 追加段一致）。
4. **面板交互**（IIFE/ESM 各自封装，遵守 007/008 已有挂载风格）：
   - `getAnonFeedbackId()`：localStorage 键 `wtt_feedback_anon_id`，无则生成 UUID 格式 36 位字符串（`crypto.randomUUID` 或随机 hex 拼 8-4-4-4-12）并保存；请求头对象 `{ 'X-Feedback-Anon-Id': anonId }`（fetch 写 header 名必须包含字面量 `X-Feedback-Anon-Id`）。
   - 在 `initSourceEvidencePanel()` 原有 `fetch('/api/evidence?limit=200')` 拿到 groups 后：额外尝试 `fetch('/api/evidence/priorities?limit=200', {credentials:'include', headers:{'X-Feedback-Anon-Id':...}})` 与 `fetch('/api/evidence/feedback', ...)`（任一失败 `.catch` 回退空，不阻塞原列表渲染）：
     - 若 `priorities` 返回 `groups`：用每组 `priority_citations` 建立 `evidence_id → 排序位置` 或直接以 `priority_citations` 顺序排列对应 group（通过 `group key city|name|dimension` 对齐）；传 `options = { priorityCitations: orderedList, feedbackBySource: map }` 给 `renderDimensionGroup` 渲染（或先把排序后的 citations 放入 group 副本再用 `options`）。
     - 「我的信源偏好」区块（`.ev-feedback-summary`）：放在筛选框下方/列表上方，展示 `feedback.items`（信源名/键、方向中文 label「我标记为有用/不靠谱」、`preference_label` 或 weight、`reason_label`、每行一个「重置此项」按钮带 `data-fb-reset-source="<转义 source_key>"`，以及顶部「重置全部」按钮 `data-fb-reset-all="1"`）。
     - 事件委托：`panel` 上绑定一次 `click` 监听（绑定标记防重复），匹配 `e.target.closest('[data-fb-action]')`：从按钮所在容器读 `data-source-key` 与 `data-fb-action`；若 action 与当前该项已选方向相同则发 `value:'clear'`，否则发该 action；`POST /api/evidence/feedback` JSON body `{ source_key, value, reason: '' }`（`dimension` 默认不传即 `"*"`）；成功（200）后重新拉 feedback + priorities 并重渲染面板；匹配 `[data-fb-reset-source]` 发 `POST /api/evidence/feedback/reset` body `{ source_key }`；匹配 `[data-fb-reset-all]` 发 body `{}`。所有重渲染不得破坏现有联网区（沿用现有 render 入口与 MutationObserver 兼容方式；若联网区挂在 panel 内，重绘交叉验证子容器而非整页 `panel.innerHTML` 更安全——看现有代码结构选最小破坏方案）。

## 可机检验收判据

- `node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js` **全 pass**（含旧 15+19 原样全绿）。
- `pytest tests/test_source_feedback_frontend.py tests/test_evidence_frontend.py tests/test_source_search_frontend.py -o addopts="" -q` **全绿**。
- `git diff --name-only` 中本包改动仅 4 个前端文件；`git diff -- web/src/app.js app/static/app.js web/chat.html app/templates/chat.html web/src/style.css` 为空；`node --check` 两份 `evidence.js` 均 exit 0。

## 验证命令

```powershell
node --check web/src/evidence.js
node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_frontend.py tests/test_evidence_frontend.py tests/test_source_search_frontend.py -o addopts="" -q
```

## 体量估计

约 14 分钟：双路径 4 文件 + 前端两条测试链（同前端单域）。

## 回报格式

结论（node pass 数、pytest passed 数、旧测试无回归确认） → 证据路径 → 下一步建议。禁止只读一句就结束。
