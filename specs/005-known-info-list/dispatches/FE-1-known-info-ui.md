# FE-1：Web 对话页清单与纠正 UI（T009 + T014，mock 端点）

- **批准**：用户 2026-12-25 明确批准「第一波」；与 BE-1 并行，写域零重叠
- **执行模式**：流水线并行
- **审阅**：需要 reviewer 只读验收
- **体量**：中（1 名前端 coder 一轮）
- **权威清单**：`specs/005-known-info-list/tasks.md` T009（只读清单）+ T014（编辑/撤回控件），按**已冻结契约**用 mock 端点实现

## 目标

在现有 Web 对话页侧边/对应区域交付「已获知信息清单」：只读分组展示 + 待补缺口 + 空态；并提供修改/新增/删除/撤回控件、确认/取消与可读错误提示。后端真实 `GET`/`POST` 端点由 BE-1/BE-2 落地，本轮前端按冻结 JSON 契约用 mock 对接，不写任何后端代码。

## 写域（唯一允许写入）

- `app/templates/chat.html`（现有对话页，增量）
- `app/static/` 对话页相关 JS/CSS（新增或增量；不改其他页面资源语义）
- `web/tests/walks.test.js`（**additive** 追加清单/纠正走查用例，不删改既有用例）
- `tests/test_frontend_contract.py`（**仅 additive** 必要预期补充）

## 严禁改动

一切 `app/**/*.py`、`tests/**/*.py`（除 `tests/test_frontend_contract.py`）、`tests/baseline/**`、`specs/**`、`web/` 构建配置与 7 个入口 HTML 文件名、`app/services/**`、`wtt_core/**`。不 commit/push、不派生代理、不得 `git add -A`。

## 硬约束

1. 契约以 `contracts/known-info-contracts.md` K1/K2/K3/K4/K5 为准；只使用其中的 JSON 形状，不自造字段名或端点路径。
2. 只读区：`KnownInfoView`（`groups[]` 的 `field/label/kind/value/editable/list_field`、`missing[]` 的 `field/label/priority/blocking_ready`、`empty/ready/turn`）；多值字段按值分列。
3. 编辑区：`CorrectionOp`（`field/op/value/values`，`op ∈ replace|add|remove_value|clear`）；提交到 `POST /api/session/{sid}/corrections`；成功用返回的 `profile/summary/ready/turn/known_info` 就地刷新，不重开会话。
4. 前端**不得**自行重算缺口/ready 规则（服务端 `missing` 为准）；不得渲染模型的 HTML/内联脚本；不引重框架。
5. 保留 7 个入口文件名契约（`index/chat/me/login/console/console-denied/admin`）与 `assets/`；沿用既有 `ASSET_V` 缓存机制。
6. 纠正失败的 400/422/403/404/429 必须有可读提示，且不把已展示画像就地改脏。
7. mock 只在测试/开发期使用；生产路径走真实端点，不得把 mock 数据硬编码成默认展示。

## 可机检验收判据

1. `node --test web/tests/walks.test.js` 全绿，且新增用例覆盖：只读清单渲染、空态、多值分列、纠正提交成功刷新、撤回、非法/失败提示。
2. `cd web && pnpm build` 成功，产物不入库。
3. `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py -o addopts="" -q` 通过。
4. `git status --porcelain -uall` 显示改动仅在写域内；7 个入口 HTML 与 `assets/` 未被重命名。
5. 无任何 Python 业务代码/后端测试/baseline 改动。

## 验证命令（逐条原样执行并记录）

- `node --test web/tests/walks.test.js`
- `cd web; pnpm build`
- `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议。须列明：改动的模板/静态文件、新增 walks 用例名、mock 契约来源（K2/K4 字段）、每条命令退出码与通过数。禁工具日志与代码全文。
