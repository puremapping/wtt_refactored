# FIX-B3：prompt 权威标注 + 真实 GLM 回归（方案 B 第 3 包）

- **批准**：用户 2026-12-25「批准 B1–B3 全部」
- **执行模式**：串行 B1→B2→B3，依赖 B2 验收通过；本包完成后 reviewer 只读验收
- **体量**：小（≤15 分钟，1 名 coder 一轮，≤6 次真实调用）
- **方案依据**：`specs/005-known-info-list/dispatches/FIX-RESURRECTION-PLAN.md` §2 方案 B（B3）
- **基线**：B2 验收通过后的工作区

## 目标

在抽取 prompt 声明权威画像与失效值，复跑 REAL-GLM-005 真实模型链路验证原 9 项 DIFF 全消、旧值不再复活；如实写入证据，不改代码迎合模型。

## B2 验收后 prompt 暴露面要求（reviewer 把关项）

- `app/services/conversation/prompts.py:205` 现把含 `_void` 的 `conv.profile` 直接 `json.dumps` 送入抽取 prompt；B3 **必须改为只送权威公开画像（剔除 `_void` 等 `_` 内部键）+ 失效值声明**，不得把墓碑内部结构喂给模型，也不得放宽 B2 守卫迎合模型。
- 真实 GLM「改主意/出发地变体」若暴露启发式规则残留风险（B2 reviewer 提示：同轮「还是改去西安吧，8小时改成6小时」可能误拦 `西安`），**如实记录、不擅自放宽守卫**；如需改守卫须另开任务书。

## 写域（唯一允许写入）

- `app/services/conversation/prompts.py`（`_build_extract_messages` 权威标注配合）
- 新增离线测试 `tests/test_extract_prompt_authority.py`（仅 additive，不弱化既有断言）
- `specs/005-known-info-list/validation-evidence.md` 追加一节「方案 B 真实 GLM 回归（B3）」
- 临时脚本与输出仅放 `C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/`（显式 `C:/` 路径）

## 硬约束

1. 凭证共享 `D:\fs\workspace\projects\wtt_refactored\.env`，**仅进程内注入**；绝不把密钥明文写入脚本、日志、报告、响应或回报；**绝不创建或改动真实 `data/wtt.db`**（隔离库临时目录 + sqlite 路径守卫）。
2. **≤6 次真实 `glm-4-flash` 调用**（主链路 4 次 + 改主意/出发地变体 ≤2 次），失败即停、重试不超过 1 次；调用计数硬上限与耗时记录。
3. 若真实模型仍有差异：**如实记录，不改产品代码/阈值/测试迎合模型**；不得放宽 B2 守卫或既有断言。
4. 不改 `_merge_profile`、004 guidance/simulation/gate、`wtt_core/**`、`app/routers/chat.py`/`me.py`、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js` 既有断言；不 commit/push、不派生代理、不用 `git add -A`、不写 `.env` 到仓库。

## 可机检验收判据

1. 真实 GLM 主链路（建会话 → GET known-info → corrections → 再 `/api/chat`）：原 9 项 DIFF 全消，`destination=成都`、`origin` 不在画像、旧值「西安/兵马俑/8 小时」不在 `profile`/`known_info`/顶层摘要，`/api/chat` 9 字段不变；28 项硬判据全过。
2. 改主意/出发地变体：用户明确重新提起旧值或明确说「从某地出发」时守卫正确解禁/写入 `origin`，不过度拦截。
3. 真实调用 ≤6、模型 `glm-4-flash`、耗时与失败情况记录；密钥明文扫描 `leak_hits=[]`；`git status` 不含 `.env`；`data/wtt.db` 前后 absent。
4. 离线全量回归 ≥1077+（含 B1/B2 新增）、walks 16 passed、契约 14 passed；`validation-evidence.md` 新节如实写明局限（有限冒烟、≠ 全量真实评估、004 scripted_logic 结论未被替代）。

## 验证命令

- 临时脚本 `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/...`（逐条记录命令、退出码、真实调用次数与耗时）
- `.venv/Scripts/python.exe -m pytest tests/test_extract_prompt_authority.py tests/test_correction_guard.py tests/test_correction_tombstone.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall` 与密钥明文扫描

## 回报格式

结论 → 证据路径 → 下一步建议。只报调用次数/结果/泄漏扫描结论与证据路径，禁贴密钥、工具日志与代码全文。
