# Dispatch D21：T022 写域复核与 `validation-evidence.md` 归档（009）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T022
- **前置**：D18、D19、D20 已完成（数字来自它们的真实日志与回报）。
- **目标**：只读复核写域与禁改清单；新建 `specs/009-source-feedback/validation-evidence.md` 写入恰好 7 个规定 `## ` 小节与真实数字。

## 写域（只允许 1 个文件）

- 新建 `specs/009-source-feedback/validation-evidence.md`

禁止改源码/测试/其他；不 `git add/commit/push`；零网络/LLM；绝不读取/打印 `.env`。

## 执行

1. **写域复核**（只读 `git status --porcelain -uall`、`git diff --name-only`、`git diff --numstat`）：
   - 允许的 tracked 修改恰 12 个：`app/core/config.py`、`app/core/db.py`、`app/services/evidence.py`、`app/routers/evidence.py`、`web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`、`docs/README.md`、`docs/decisions.md`、`.env.example`、`tests/baseline/openapi-baseline.json`（若 orchestrator 在过程中修改了 `specs/009-source-feedback/` 下文档不在 tracked diff 因为未跟踪，如实记录）。
   - 允许的 009 新增文件：`app/services/source_feedback.py`、`docs/design/DESIGN-source-feedback.md`、`tests/test_source_feedback.py`、`tests/test_source_feedback_api.py`、`tests/test_source_feedback_prompt.py`、`tests/test_source_feedback_frontend.py`、`web/tests/source-feedback.test.js`、以及 `specs/009-source-feedback/**` 下的规格/plan/任务书/本证据文件（009 其他 untracked 目录如 `.specify`、`.opencode`、`sessions.md`、`project-plan.md`、`specs/003-*`、作废 `specs/008-source-feedback/` 属历史既有未跟踪项，如实说明非 009 代码写域）。
   - **禁改清单 diff 必须全空**（逐项 `git diff --name-only -- <path>` 检查并列结果）：`web/src/app.js`、`app/static/app.js`、`web/chat.html`、`app/templates/chat.html`、`web/src/style.css`、`app/services/agent_runtime.py`、`app/services/agent_facts.py`、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`、`app/services/conversation/policies.py`、`app/services/tools.py`、`app/services/conversation/guidance.py`、`app/services/conversation/profile.py`、`app/services/recommend.py`、`app/services/itinerary*.py`（实际按文件名核对）、`app/services/conversation/simulation/`、`wtt_core/`、以及全部既有测试文件（如 `tests/test_evidence_model.py`、`test_evidence_api.py`、`test_evidence_crosscheck.py`、`test_evidence_prompt.py`、`test_evidence_frontend.py`、`test_openapi_contract.py`、`test_web_search*.py`、`web/tests/evidence.test.js`、`web/tests/evidence-search.test.js` 等）。若发现某项非空，原样列出（不要修改它们），并在证据中如实写「发现差异」。
   - 确认 `data/wtt.db` 不存在。
2. **新建 `validation-evidence.md`**，**恰好 7 个 `## ` 小节标题**（标题文字逐字如下，不得添加其他 `## ` 或 `### ` 标题——小节内用粗体或列表，不用三级标题）：
   - `## 1. 基线与最终测试结果`
   - `## 2. 反馈三态幂等与隔离`
   - `## 3. 权重公式衰减与限流`
   - `## 4. 防茧房优先级与模型代表`
   - `## 5. 来源时间口径与前端契约`
   - `## 6. 公开契约与基线比对`
   - `## 7. 已知局限与非目标`
   内容数字全部来自真实日志与 coder 回报（向 orchestrator 提供的关键数字以实际日志复核为准：基线约 1672 passed；`test_source_feedback.py`、`test_source_feedback_api.py`、`test_source_feedback_prompt.py` 各自测试数可用 `pytest --collect-only` 只读统计核实，**collect-only 日志落 Temp**；node 测试数、契约数、全量最终数取 D18–D20 真实日志；baseline diff numstat 与 DEEP_COMPARE 结果）。
   - §1–§6 分别如实记录对应验收证据与关键设计落点（三态幂等/不刷 `updated_at`/匿名不落表与 TTL/隔离；公式 `clamp(1+step*net)` 与半衰期、限流 429 零写库；冲突全值覆盖、探索保底、全量引用不删、公开 `credibility` 不改、无反馈中性逐字相等；时间标签矩阵与前端纯函数测试；baseline 仅 3 新 path/4 operation、`/api/chat` 9 字段未动、7 入口与 `app.js` 未改）。
   - §7 如实写已知局限与非目标：
     ① 匿名反馈仅存进程内存带 TTL（默认 24h），重启清空、跨浏览器不共享（宪法 III 合规取舍）；
     ② 模型喂料的偏好权重通过显式 `weights` 参数与 `GET /api/evidence/priorities` 提供，未自动改写 `agent_runtime.py` 或 `/api/chat` 的默认 prompt（需未来单独评估编排接线）；
     ③ 「查询词改写提升规则命中率」明确不做（避免放宽规则或放大搜索配额）；
     ④ 权重公式在上下限外存在 clamp 平台期（单调不减/不增但不再继续变化）；维度作用域为「全局净分 + 维度净分」线性相加后截断；
     ⑤ 无跨用户共享信源权重（不同用户之间权重互不影响）；「我的信源偏好」UI 未做真实浏览器人工点击测试（Node 纯函数 + API 离线测试验证），无头浏览器 E2E 未跑；
     ⑥ 匿名反馈合并到登录账号未做。

## 验收判据

- 写域复核结果如实记录；`validation-evidence.md` 用 Python 断言 `## ` 标题行恰好 7 行且文本与指定顺序完全一致；数字与日志一致不编造；只新建 1 文件。

## 验证命令

```powershell
git status --porcelain -uall
git diff --name-only
```

## 体量估计

约 8 分钟：只读复核 + collect-only 统计 + 1 份证据文档。

## 回报格式

结论（写域复核结论、7 标题机检结果、写入的关键数字） → 证据路径 → 下一步建议。禁止只读一句就结束。
