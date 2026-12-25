# Dispatch D24：T026 写域复核 + `validation-evidence.md` 归档

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T026
- **前置**：D21–D23 已完成（数字来自其真实日志）。
- **目标**：只读复核写域；新建 `specs/008-source-search/validation-evidence.md` 写入 7 个 `## ` 小节与真实数字。

## 写域（只允许 1 个文件）

- 新建 `specs/008-source-search/validation-evidence.md`

禁止改源码/测试/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`。

## 执行

1. 只读跑 `git status --porcelain -uall`、`git diff --name-only`、逐文件 `git diff` 核对 tracked 修改仅为允许范围：
   `app/core/config.py`、`app/services/evidence.py`（仅 1 行）、`app/routers/evidence.py`、`app/services/tools.py`、`app/services/conversation/policies.py`、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`、`web/src/app.js`（1 行）、`app/static/app.js`（1 行）、`docs/README.md`、`docs/decisions.md`、`.env.example`、`tests/baseline/openapi-baseline.json`（仅 +2 路径）。
   禁改清单 diff 必须全空：`app/services/conversation/guidance.py`、`profile.py`、`simulation/*`、`recommend.py`、`itinerary*.py`、`agent_runtime.py`、`wtt_core/`、`web/src/style.css`、`web/chat.html`、`app/templates/chat.html`、既有测试文件（`tests/test_evidence_model.py`、`tests/test_evidence_api.py`、`tests/test_evidence_crosscheck.py`、`tests/test_evidence_frontend.py`、`tests/test_openapi_contract.py`、`tests/test_orchestrator.py`、`tests/test_guidance_*` 等）。
2. 新建 `validation-evidence.md`，恰好 7 个 `## ` 小节标题：
   - `## 1. 基线与最终测试结果`
   - `## 2. 搜索适配缓存与降级`
   - `## 3. 可信度分级与结论规则`
   - `## 4. 在线证据保存与交叉验证`
   - `## 5. 对话助手自动搜索与预算闸门`
   - `## 6. 前端与公开契约`
   - `## 7. 已知局限与非目标`
   数字用 D21–D23 真实输出（全量 passed 数/耗时、node pass 数、契约 passed 数、深度比对结果、各新增测试文件 passed 数），不编造。
3. §7 如实写：真实 Tavily 联调未做（需单独审批 ≤3 次调用）；模型回复正文不合成搜索结果（来源在面板展示）；`online-import` 无登录鉴权但有限流与严格校验；无 Key 时对话工具不提供。
4. 确认 `data/wtt.db` 不存在。

## 验收判据

- 写域复核结论与禁改清单 diff 全空；`validation-evidence.md` 7 个 `## ` 标题齐全、数字与日志一致；只新建 1 文件。

## 验证命令

```powershell
git status --porcelain -uall
git diff --name-only
```

（另用 python 断言 `validation-evidence.md` 恰含 7 个指定 `## ` 标题并把结果写进回报。）

## 体量估计

约 8 分钟：只读复核 + 1 份证据文档。

## 回报格式

结论（写域复核、7 标题、数字来源） → 证据路径 → 下一步建议。禁止只读一句就结束。
