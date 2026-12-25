# REAL-GLM-EXPAND-R2：004 引导策略真实 GLM 有限对照

- **批准**：用户 2026-12-25「批准串行」（R1→R2）
- **执行模式**：串行第 2 包，R1 验收通过后派发；完成后 reviewer 只读验收
- **体量**：中（≤15 分钟，≤40 次真实调用）
- **基线**：提交 `40f4d4f`
- **凭证**：共享 `D:\fs\workspace\projects\wtt_refactored\.env`，**仅进程内注入**

## 目标

004 的 24 persona 基准与门禁结论全部基于 `scripted_logic`（假模型），本包用真实 `glm-4-flash` 对 `conversation.chat(strategy_mode=baseline/guided)` 做有限对照，实测「目的地开放不抛回、明确指令不压制、缺口一次补一个」等策略在真实模型下的表现，并如实对照基准差异。

## 范围与成本上限

- 3–4 个典型 persona（目的地开放、挤牙膏、改主意、信息前置）× `baseline`/`guided` × 2 轮；用临时脚本驱动 `conversation.chat`（注入假用户话术 + 真实 `LLM` 客户端），每轮两次独立模型调用（抽取 + 回复）均走真实 GLM。
- 模型 `glm-4-flash`（禁用 `glm-4.7`）；**≤40 次真实调用**，失败即停、单次重试 ≤1、总耗时 ≤10 分钟；脚本有调用计数硬上限。
- 记录：每轮真实用户话术、系统回复、画像快照、`GuidanceDecision` 内部决策、工具调用；统计「纯目的地反问次数」「明确生成指令被追问次数」「硬约束违规次数」等可判定观察值。

## 写域（唯一允许写入）

- 临时脚本与原始输出：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/`（显式 `C:/` 路径）
- 新增 `specs/004-dialogue-guidance-eval/real-glm-evidence.md`

严禁改：004 代码（`guidance.py`/`orchestrator.py`/`prompts.py`/`policies.py`/`simulation/**`）、`app/scripts/run_guidance_eval.py`、`tests/baseline/openapi-baseline.json`、既有测试与门禁阈值、报告 baseline、`wtt_core/**`、005 文件；不 commit/push、不派生代理、不用 `git add -A`、不写 `.env` 到仓库。

## 硬约束

1. 共享凭证仅进程内注入；**绝不**把密钥明文写入脚本、日志、报告、响应或回报；回报只写「已使用共享凭证」。
2. 隔离库临时目录 + `sqlite3.connect` 路径守卫；**绝不创建或改动真实 `data/wtt.db`**，不触真实用户数据。
3. 真实模型结果与 `scripted_logic` 基准有差异时**如实记录**，不改策略/提示词/门禁阈值/既有断言迎合模型；如需调整另开任务书。

## 可机检验收判据

1. 调用次数 ≤40、模型 `glm-4-flash`、总耗时与失败情况记录；脚本有调用计数硬上限。
2. `real-glm-evidence.md` 含：persona 与策略矩阵、逐轮真实回复与画像/决策、可判定观察值统计、与 `scripted_logic` 基准的差异对照、明确局限（小样本有限对照 ≠ 全量真实评估，不替代 004 门禁结论）。
3. 密钥明文扫描 `leak_hits=[]`；`git status --porcelain -uall` 不含 `.env` 且仅新增 `real-glm-evidence.md`；`data/wtt.db` 前后 absent；004 既有代码/测试/baseline 零改动。

## 验证与回报

- 临时脚本 `.venv/Scripts/python.exe` 运行并逐条记录命令、退出码、调用次数、耗时。
- 回报只写一次：结论 → 证据路径 → 下一步建议。列明真实调用次数/模型/耗时、关键观察值、与基准差异、密钥扫描与 DB 状态、证据路径。**禁贴密钥、工具日志全文与代码全文。**
