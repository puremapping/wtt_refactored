# REAL-GLM-EXPAND-R1：005 多场景多轮真实 GLM 回归

- **批准**：用户 2026-12-25「批准串行」（R1→R2）
- **执行模式**：串行第 1 包；完成后 reviewer 只读验收，通过才开 R2
- **体量**：中（≤15 分钟，≤60 次真实调用）
- **基线**：提交 `40f4d4f`（含 B1–B4 修复）
- **凭证**：共享 `D:\fs\workspace\projects\wtt_refactored\.env`，**仅进程内注入**

## 目标

把 005 的真实 GLM 验证从「1 会话 6 次调用」扩展到 ≥8 个剧本 × 2 轮，检验 B1 墓碑 + B2 确定性守卫 + B3 权威 prompt + B4 字段隔离在真实 `glm-4-flash` 多场景下的稳定性；**任何差异如实记录，绝不改产品代码/守卫/阈值/测试迎合模型**。

## 范围与成本上限

- 模型 `glm-4-flash`（禁用 `glm-4.7`）；**≤60 次真实调用**，失败即停、单次重试 ≤1、总耗时 ≤10 分钟；逐次计调用数并留硬上限守卫。
- ≥8 个剧本，覆盖：`replace` 改城市/同伴、`remove_value` 删列表项、`clear` 清时长、改主意肯定解禁回旧值、否定语境不解禁、无证据 `origin` 确定性拦截、合法「从…出发」写入 `origin`、多值单删、同轮「改去 X 吧，8小时改成6小时」字段隔离；每剧本 2 轮真实 `POST /api/chat` + `GET /api/session/{sid}/known-info` + `POST /api/session/{sid}/corrections`。
- FastAPI TestClient（匿名会话 + 隔离库），不触真实用户数据。

## 写域（唯一允许写入）

- 临时脚本与原始输出：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-005/`（显式 `C:/` 路径，禁 `/c/...` 映射 `D:\c`）
- `specs/005-known-info-list/validation-evidence.md` 追加「§10 真 LLM 多场景加量回归（R1）」

严禁改：产品代码（`app/**`）、既有测试、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js`、004 文件、`wtt_core/**`；不 commit/push、不派生代理、不用 `git add -A`、不写 `.env` 到仓库。

## 硬约束

1. 共享凭证仅进程内注入；**绝不**把任何密钥明文写入脚本、日志、报告、响应或回报；回报只写「已使用共享凭证」。
2. 隔离库临时目录 + `sqlite3.connect` 路径守卫；**绝不创建或改动真实 `data/wtt.db`**。
3. 真实模型输出波动（如某轮未输出 `primary/secondary/summary` 或出现新边界问题）**如实记录**，不改守卫、`prompts.py`、阈值或既有断言迎合模型；如需修复另开任务书。

## 可机检验收判据

1. 调用次数 ≤60、模型 `glm-4-flash`、总耗时与失败情况记录；脚本有调用计数硬上限。
2. 逐剧本记录真实回复与画像断言：纠正后新值生效、旧值（含派生 `summary`）不在 `profile`/`known_info`/顶层摘要、`origin` 无证据不写入且合法出发地写入、同轮字段隔离生效、`/api/chat` 9 字段不变；逐项 PASS/FAIL/DIFF 清单。
3. 密钥明文扫描 `leak_hits=[]`；`git status --porcelain -uall` 不含 `.env` 且仓库内仅 `validation-evidence.md` §10 新增；`data/wtt.db` 前后 absent。
4. §10 如实写明局限：多场景有限样本 ≠ 全量真实效果，004 `scripted_logic` 结论未被替代。

## 验证与回报

- 临时脚本 `.venv/Scripts/python.exe` 运行并逐条记录命令、退出码、调用次数、耗时。
- 回报只写一次：结论 → 证据路径 → 下一步建议。列明真实调用次数/模型/耗时、逐剧本 PASS/FAIL/DIFF 汇总、密钥扫描与 DB 状态、§10 路径。**禁贴密钥、工具日志全文与代码全文。**
