# Dispatch D22：T023 写域复核与 `validation-evidence.md` 归档（Polish 收口）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T023
- **前置**：D19/D20/D21 全部完成（orchestrator 在派发本任务时会把它们的真实数字附在 prompt 里）。
- **目标**：核对全特性写域与禁改清单，写出如实、数字有据的 `validation-evidence.md`。

## 写域（只允许新建 1 个文件）

- `specs/007-source-evidence/validation-evidence.md`

其余一律只读；不改代码/测试/docs/其他规格文件；不 `git add/commit/push`；零网络/LLM。

## 执行内容

1. **写域与禁改核对**（运行并保存输出）：
   - `git status --porcelain -uall` 与 `git diff --name-only`。
   - tracked 修改仅允许这 6 个文件：`app/core/db.py`、`app/main.py`、`app/services/agent_runtime.py`、`app/templates/chat.html`、`web/chat.html`、`tests/baseline/openapi-baseline.json`（外加文档类的 `docs/README.md`、`docs/decisions.md` 共 8 个 tracked 上限；请逐一核对，出现这 8 个以外的 tracked M 文件即为越界并如实上报）。
   - 定向 diff 检查：`app/services/agent_runtime.py` 仅 `_facts_block`；`app/core/db.py` 仅 SCHEMA 新增段；`app/main.py` 仅 import 与 include 元组；`web/chat.html` 与 `app/templates/chat.html` 仅 additive 面板与资源标签；`app/services/recommend.py`、`itinerary_flow.py`、`itinerary.py`、`guidance.py`、`profile.py`、`agent_facts.py`、`app/routers/chat.py`、`wtt_core/`、`web/src/app.js`、`app/static/app.js`、`style.css`、既有 `tests/test_*.py` diff **全部为空**。
   - 新建 untracked（007 预期产物）：`app/services/evidence.py`、`app/routers/evidence.py`、`app/scripts/import_evidence.py`、`data/evidence/demo-samples.json`、`docs/design/DESIGN-source-evidence.md`、4 个前端静态文件（`web/src/evidence.{js,css}`、`app/static/evidence.{js,css}`）、6 个新后端测试文件 + `web/tests/evidence.test.js`、`specs/007-source-evidence/` 规格与 dispatches 目录；其余为既往豁免 untracked（`.opencode/`、`.specify/`、`handovers/`、`project-plan.md`、`sessions.md`、`docs/research/` 2 份、`specs/003-*`）。`data/wtt.db` 不存在。
2. 撰写 `specs/007-source-evidence/validation-evidence.md`，**必须包含且只按这 7 个二级标题**（每个都是 `## ` 开头）：
   - `## 1. 基线与最终测试结果`（T001 基线数、T021 全量最终 passed/failed/skipped/耗时、007 定向测试数、node 测试 pass 数、`pnpm build` 与 dist 检查、契约 pytest 数）
   - `## 2. 证据模型与导入校验`（五元元数据、`is_demo` 强绑定、URL 白名单、13 错误码覆盖、坏批零开库/零写入、幂等 upsert/回滚、示例 JSON 官方 vs 演示组成；对应测试文件路径）
   - `## 3. 交叉验证与来源引用`（5 状态与优先级、客观/主观分块、`citations` 全量不截断与 13 键、`demo_only`、跨城隔离；场景数与测试文件路径）
   - `## 4. 只读 API 与前端面板`（`GET /api/evidence` 过滤/limit/400 行为、OpenAPI baseline 深度比对仅增 `/api/evidence`、双路径面板 DOM/脚本接线、XSS 转义与 `safeUrl` 测试结果、`app.js`/`style.css` 未改证据）
   - `## 5. 模型喂料与公开契约`（`build_prompt_evidence_text` 与 `_facts_block` 验证、无证据 prompt 字节一致、单次模型调用不增加、`/api/chat` 与推荐/行程 schema 零变化、7 入口不变、`test_agent_facts.py` 原断言通过）
   - `## 6. 隔离离线与写域复核`（默认零真实 LLM/零网络、`data/wtt.db` 前后状态、导入不扩 `cities` 城市边界、本任务 T016 的 `git status`/`git diff` 实测写域清单与核对结论）
   - `## 7. 已知局限与非目标`（证据目前需人工导入/CLI 写本地库才在界面可见、内置地区助手 `_facts_block` 是模型喂料落点而本地主对话未强插证据文本、侧栏面板为手动查看+本地筛选而非跟随每轮聊天自动定位（未改 `app.js`）、可信度为静态标签不参与排序或权重自学习；非目标：媒体爬虫/逆向 MCP、信源反馈学习 G2 #3、推荐/行程/引导算法改动、LLM 自动抽证据入库、G3/G4 范围）。

## 可机检验收判据

- `validation-evidence.md` 存在且恰好含上述 7 个 `## ` 标题。
- 证据中所有测试数字与 D19/D20/D21（或 prompt 提供）实测一致；`git status` 本任务仅新增该证据文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
git status --porcelain -uall
git diff --name-only
.venv/Scripts/python.exe -c "from pathlib import Path; t=Path('specs/007-source-evidence/validation-evidence.md').read_text(encoding='utf-8'); hs=[l for l in t.splitlines() if l.startswith('## ')]; print(len(hs), hs); assert len(hs)==7"
```

## 体量估计

约 8 分钟：只读 git 核对 + 单文件证据写作 + 一条断言命令。

## 回报格式

结论（写域复核是否全符合、7 节是否齐全） → 证据路径（`validation-evidence.md` 路径 + 关键 git 核对输出） → 下一步建议（R4 终验 reviewer）。
