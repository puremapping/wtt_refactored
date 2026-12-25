# FIX-A：真实 GLM 纠正后旧值复活——根因定位与方案（只读）

- **批准**：用户 2026-12-25 明确批准「包 A」（只读定位与方案）
- **执行模式**：串行；完成后交 reviewer 只读验收
- **体量**：小（≤15 分钟，只读 + 如确需复现 ≤2 次真实调用）
- **背景**：REAL-GLM-005 有限冒烟（4 次 `glm-4-flash`）中，纠正当刻旧值清干净，但**第二轮真实 `/api/chat` 从完整历史重新抽回「西安/兵马俑/8 小时」并把纠正后的「成都」误抽为 `origin`**，与 `scripted_logic` 有 9 项 DIFF；离线 1077 项未覆盖（假模型第二轮返回 `{}`）。证据：`specs/005-known-info-list/validation-evidence.md` §8、`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_report.json` 的 `diffs`。

## 目标

只读查清真实 `glm-4-flash` 旧值复活的确切链路，并给出 ≥2 个候选修法与代价/工期/回归风险评估及推荐方案，供人工选定包 B 实施方案。**本轮不改任何产品代码/测试/baseline。**

## 范围（只读）

- 读 `app/services/conversation/prompts.py`（尤其 `:190-213` 抽取 prompt 携带当前画像与全部用户原话并要求「综合以上全部内容抽取」）、`orchestrator.py`、`models.py`、`store.py`、`profile.py`、`corrections.py`、`known_info.py`，以及 004 的 `guidance.py`/`policies.py`（只读核对不变量）。
- 读真实冒烟产物：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_report.json`（`diffs` 9 项）、`real_glm.log`、`real_glm_smoke.py`；对照 `validation-evidence.md` §8。
- 如需复现/验证假设：共享凭证 `D:\fs\workspace\projects\wtt_refactored\.env` **仅进程内注入**，隔离库临时目录 `C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-a/`（显式 `C:/` 路径），**≤2 次真实调用**、失败即停；绝不写密钥明文到任何文件/回报；绝不创建或改动真实 `data/wtt.db`。

## 写域（唯一允许写入）

- 新增 `specs/005-known-info-list/dispatches/FIX-RESURRECTION-PLAN.md`（方案文档）
- 临时复现脚本与输出仅可放 `C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-a/`

严禁改产品代码、既有测试、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js`、`wtt_core/**`、004 文件；不 commit/push、不派生代理、不用 `git add -A`、不写 `.env` 到仓库。

## 可机检验收判据

1. `FIX-RESURRECTION-PLAN.md` 包含：
   - **根因链路**：从纠正后会话历史（含旧值原话）→ 抽取 prompt 组装 → 真实 GLM 抽取 → `_merge_profile` 覆盖 → 画像/顶层摘要/known_info 旧值复原的完整链路，附文件行号与关键 prompt 文本摘录（不含密钥）。
   - **≥2 个候选方案**，逐个写明：改动文件与机制、对既有不变量的影响（004 两次独立模型调用、画像先合并再回复、工具白名单/数据边界、`_merge_profile` 聊天抽取语义、既有 1077 项测试断言、OpenAPI/前端契约、宪法 II「代码负责约束」）、代价/工期、真实模型回归验证策略、优缺点；至少覆盖「抽取 prompt 历史裁剪/纠正标注」与「纠正后历史显式标注或会话内失效值墓碑 + 服务端确定性守卫」两类思路，并明确各自是否足以阻止 `origin` 误标。
   - **推荐方案**与理由，以及包 B 的建议写域/验收判据/真实调用预算。
2. 若做了真实调用复现：真实调用次数 ≤2、模型 `glm-4-flash`、耗时与结果如实记录；`secret_scan` 类核对确认输出文件不含凭证明文；`git status --porcelain -uall` 不含 `.env`；`data/wtt.db` 前后 absent。
3. 全仓 `git status` 相对提交 `12081a7` 仅新增方案文档（与临时目录产物），无产品代码/测试/baseline 变化。

## 回报格式

结论 → 证据路径 → 下一步建议。禁贴密钥、工具日志全文与代码全文。
