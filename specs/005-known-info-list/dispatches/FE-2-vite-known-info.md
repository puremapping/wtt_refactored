# FE-2：Vite 对话页接入清单 + FE-1 轻缺陷修复（T009/T014 收口）

- **批准**：待人工显式批准（禁止未批先派）
- **执行方式**：续接 FE-1 同一前端 coder session（`ses_d57324bebffePjl9ysPA31CWxx`）；与 BE-2 写域零重叠，可真并行
- **审阅**：需要 reviewer 只读验收
- **体量**：中（1 名前端 coder 一轮）
- **起因**：FE-1 reviewer [高] 残留风险——`app/routers/pages.py:24-27` 优先服务 `FRONTEND_DIST`（默认 `web/dist`），`web/dist/chat.html` 源自 `web/chat.html`、`web/src/`，不含 `known-info-block`；当前部署模式下 `/chat` 实际看不到清单与纠正控件。FE-1 只在 Jinja 模板路径接入属派发范围缺口，非 coder 越界。

## 目标

把已实现的 `known-info` 清单与纠正控件接入 **Vite 构建路径**（`web/chat.html` + `web/src/`），让 `pnpm build` 后的 `web/dist/chat.html` 真实包含并渲染清单；同时修复 FE-1 reviewer 的 D1/D2/D3 轻缺陷。保留 Jinja 模板路径既有实现不回退。

## 写域（唯一允许写入）

- `web/chat.html`（Vite 对话页入口）
- `web/src/` 下新增/增量清单模块与样式、对话页入口脚本增量（如 `web/src/known-info.js`、`web/src/known-info.css`、`web/src/chat.js` 或 `web/src/app.js` 增量，按现有结构定）
- `app/static/known-info.js`（D1/D3 修复）、`app/static/known-info-mock.js`（D2 修复）
- `web/tests/walks.test.js`（additive 用例，不删改既有）
- `tests/test_frontend_contract.py`（additive：锁定 Vite 路径 `web/chat.html` 含清单容器与模块引用）

## 严禁改动

一切 `app/**/*.py`、`app/templates/**`（FE-1 已验收 Jinja 路径不回退）、`app/services/**`、`app/routers/**`、`tests/baseline/**`、`specs/**`、`wtt_core/**`、web 构建配置与 7 入口文件名（`index/chat/me/login/console/console-denied/admin.html`）、`assets/` 目录名；不提交 `web/dist/` 产物。不 commit/push、不派生代理、不得 `git add -A`。

## 硬约束

1. Vite 路径生产默认走**真实端点** `GET /api/session/{sid}/known-info` 与 `POST /api/session/{sid}/corrections`，按 K1/K2/K3/K4/K5 字段形状；mock 仅 `?mock=1` 显式开启，生产不加载 mock 数据。
2. 缺口/ready 一律取服务端 `missing`/`ready`，前端不自行重算；所有服务端文本转义后渲染，不渲染模型 HTML/内联脚本、不引重框架；沿用既有 `ASSET_V` 若适用，Vite 侧用构建产物版本机制。
3. **D1**：`app/static/known-info.js` 空输入确认时调用 `ctrl.cancel()` 并提示，不再出现“文案称已取消但草稿条仍在”；失败后保留草稿值（不因 `emit()` 重绘清空），补 confirm/cancel DOM 用例。
4. **D2**：`app/static/known-info-mock.js` 的 `missing` 与 BE-1 `build_known_info_view` 对齐（补 `destination`，priority 4，`blocking_ready:false`；字段顺序 `primary, hours, companions, destination`）。
5. **D3**：`refreshFromChat` 的 GET `/known-info` 失败时 `setError` 并回退/保留整组状态，不混显新 `ready/turn` 与旧 `groups/missing`。
6. D4（既有 `app/static/app.js:146-172` `renderProfile` 未转义）属既有问题，本轮**不改**，记录为后续 backlog。

## 可机检验收判据

1. `cd web; pnpm build` 后 `web/dist/chat.html` 含清单容器与对应模块引用，且 `web/dist` 中清单模块代码引用 K2/K4 真实端点。
2. `node --test web/tests/walks.test.js` 全绿（含新增 Vite 路径/D1 confirm-cancel 用例），原有用例不弱化。
3. `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py -o addopts="" -q` 通过，且新增 additive 断言锁定 `web/chat.html` 含清单容器。
4. `git status --porcelain -uall` 改动仅在写域内；7 入口文件名与 `assets/` 未改名；`web/dist/` 不被 git 跟踪。
5. 无 `app/**/*.py` 或后端测试改动。

## 验证命令（逐条原样执行并记录）

- `cd web; pnpm build`
- `node --test web/tests/walks.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议。须列明：`web/dist/chat.html` 含清单的验证结果、改动文件、新增用例名、D1/D2/D3 逐项修复证据、每条命令退出码与通过数、入口与 assets 未改名确认。禁工具日志与代码全文。
