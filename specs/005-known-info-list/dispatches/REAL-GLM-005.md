# REAL-GLM-005：真实 GLM 有限冒烟（共享隔壁 API key，单独审批）

- **批准**：用户 2026-12-25 明确批准「用共享 key 跑真实 GLM 冒烟」
- **执行模式**：串行；完成后需 reviewer 只读验收
- **体量**：小（≤6 次真实模型调用，1 名 coder 一轮）
- **凭证来源**：`D:\fs\workspace\projects\wtt_refactored\.env`（与隔壁项目共用同一套，`GLM_MODEL=glm-4-flash`）

## 目标

用共享凭证对本轮 005 做一次**真实模型**（非假模型）端到端冒烟，补 `scripted_logic` 的证据边界；**不改默认离线测试行为、不改产品代码/阈值/测试**。

## 写域与隔离

- 复制隔壁 `.env` 为本项目根 `.env`（`.gitignore:2-3` 已忽略），或仅在验证进程注入 `GLM_API_KEY`/`SECRET_KEY`；**绝不** commit、绝不把密钥写入报告/日志/响应/临时文件明文；回报只写「已使用共享凭证」，不出现任何密钥串。
- 允许新增临时脚本到 `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/`（真实 `C:/` 绝对路径，禁 MSYS `/c/...`），并在 `specs/005-known-info-list/validation-evidence.md` 追加一节「真实 GLM 有限冒烟（单独审批）」。
- 使用临时/内存库隔离，**不得创建或改动真实 `data/wtt.db`**，不触真实用户数据、不写业务库。
- 严禁改：产品代码、既有测试、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js`、`wtt_core/**`、`app/routers/chat.py`、`app/routers/me.py`、004 guidance/simulation/gate；不 commit/push、不派生代理、不用 `git add -A`。

## 范围与成本上限

- 模型 `glm-4-flash`（最省档）；**总计 ≤ 6 次真实模型调用**，失败即停、重试不超过 1 次。
- 链路：`POST /api/chat`（抽取 + 回复 2 次调用）建会话 → `GET /api/session/{sid}/known-info` → `POST /api/session/{sid}/corrections`（改目的地、删列表项、clear 时长）→ 再 `POST /api/chat` 1 轮（2 次调用）。
- 若真模型抽取与假模型不同导致断言差异，**只如实记录，不回改产品代码/阈值/测试来迎合真实模型**。

## 可机检验收判据

1. 调用次数 ≤ 6、实际模型 `glm-4-flash`、总耗时与失败情况记录。
2. 两轮真实 `/api/chat` + 读清单 + 纠正链路跑通：纠正后新值生效、旧值（含派生 `summary`）不在 `profile`/`known_info`/顶层摘要，`/api/chat` 响应字段不变。
3. 全部输出文件（脚本、日志、报告、响应）**不含 `GLM_API_KEY`/`SECRET_KEY` 明文字串**（扫描命令与结果留证）；`git status --porcelain -uall` 不含 `.env`；`data/wtt.db` 运行前后不存在。
4. 如实写明局限：仅 1 会话有限冒烟，≠ 全量真实模型评估结论；004 的 `scripted_logic` 基准结论未被本次替代。

## 验证命令

- 临时脚本用 `.venv/Scripts/python.exe` 运行，逐条记录命令、退出码、调用次数与耗时。
- `git status --porcelain -uall`、`data/wtt.db` 存在性、密钥明文扫描（脚本/日志/报告/响应与 `validation-evidence.md` 新增节）。

## 回报格式

结论 → 证据路径 → 下一步建议。只报调用次数/结果/泄漏扫描结论与证据路径，禁贴密钥与工具日志全文。
