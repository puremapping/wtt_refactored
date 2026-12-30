# 014 开工前只读基线快照（T001 / T002 / T005）

- **核对时间**：2026-12-30
- **仓库 / 分支**：`D:\fs\workspace\projects\wtt_refactored_devprojectsystem`，`feat/012-g4-implement`，HEAD `76a00f98`
- **性质**：只读核对。工作区既有并行 fan-out 改动（如 `app/**`、`web/src/style.css`、`web/tests/helpers-014.js`）非本包所为，本包仅新增本文件。
- **约束遵守**：未联网、未读 `.env`、未重跑全量 pytest、未改任何代码/测试/配置/台账、未 commit/push/切分支。
- **验证命令**：只读查询 + `pnpm --dir web build` + `node --test web/tests/*.test.js` + `pytest tests/test_frontend_contract.py tests/test_openapi_contract.py`。

## 1. 基线事实

| 事实 | 冻结值 | 证据指针 |
|---|---|---|
| 7 入口文件名契约 | `index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html` | `tests/test_frontend_contract.py:118-126`（`test_seven_entry_html_names_and_assets_unchanged`）与 `:57-66`（`cfg.FRONTEND_PAGES` 契约）；`web/*.html` 实测清单一致；`web/dist/*.html` 构建后同名 7 个 |
| OpenAPI 基线路径数 | **53**（`paths` 键数：47 个 `/api` + 6 个页面 `/`、`/chat`、`/me`、`/login`、`/console`、`/admin`） | `tests/baseline/openapi-baseline.json`（只读 `json.load` 统计）；守卫 `tests/test_openapi_contract.py` |
| `pnpm --dir web build` | **exit 0**（`built in 652ms`，产物含 `dist/assets/` 与 7 个入口 HTML） | 本快照第 4 节命令；`web/dist/` 被 `.gitignore:47` 忽略，不污染工作区 |
| `node --test web/tests/*.test.js` | **129 passed / 0 failed / 0 skipped**（10 个测试文件，约 10.3s，exit 0） | 同一命令；测试文件：`agent-testbench`、`evidence`、`evidence-search`、`g4-cards`、`g4-no-city`、`memory-panel`、`place-images`、`source-feedback`、`trip-map`、`walks` |
| `data/wtt.db` 不存在 | **False（不存在）**，核对前后均 False | `Test-Path data/wtt.db` / `pathlib.Path('data/wtt.db').exists()` |
| 全量 pytest 基线 | **2307 collected / 2306 passed / 1 failed / 0 skipped，exit 1**（460.66s）；唯一红项 `tests/test_agent_testbench.py::test_unsaved_form_over_real_loopback_http`（守卫本机回环误拦，非产品回归） | 引用 `specs/013-two-repo-integration/full-regression-final.md`（**本包不重跑全量**） |
| 两条契约 pytest | `tests/test_frontend_contract.py` **12 passed**；`tests/test_openapi_contract.py` **2 passed**；均 exit 0 | 第 4 节命令 |

## 2. 013 接缝（§1.1–§1.5）× 014 契约（§2–§5）字段映射缺口（T002）

对照：`specs/013-two-repo-integration/contracts/integration-contracts.md` §1.1–§1.5 与 `specs/014-frontend-presentation/contracts/frontend-presentation-contracts.md` §2–§5。

### 2.1 已对齐（013 字段在 014 有对应呈现元素）

| 013 字段 | 014 章节 | 备注 |
|---|---|---|
| `stops` / `user_overrides` | §2 行程列表 | 一致 |
| `mode` / `action_result` / `needs_confirmation` | §2 动作结果 | 一致 |
| `session_coordinates` / `weather_context` | §4 | 一致 |
| `agency_name` / `deployer` / `domain` / `trust_decision` / `personal_data_opt_in` | §5 机构首次授权 | 一致 |
| `profile_doc` / `edit_log` / `strong_intent_constraints` | §3 画像文档 / 编辑记录 | 一致 |
| `citations` / `video_links` | §5 出处与分歧 / 视频外链 | 一致（014 进一步细化交叉验证状态枚举） |

### 2.2 缺口清单（需在实现前认领口径，非本包改动）

| # | 类型 | 缺口内容 | 证据 | 建议归宿 |
|---|---|---|---|---|
| G1 | 013 有、014 未列 | `time_basis`（用时口径=参考值；精准路线须标注来源）在 014 §2 无对应呈现条目 | 013 §1.1 第 5 行 | 014 对话页任务显式补「用时口径/来源标注」呈现，或文档记为不做 |
| G2 | 013 有、014 未列字段名 | `consent_expires_at`（授权有效期）014 §5 未映射呈现 | 013 §1.4；后端 `app/routers/chat.py:153` 已返回 | 014 机构授权界面任务补有效期展示，或显式豁免 |
| G3 | 字段名未对齐 | 采纳回传字段名：013 §1.3 为 `weather_backup_adopted`，013 §1.1 仅写「采纳状态回传」，014 §4 只写 `weather_backup` 且未点名回传字段 | 013 §1.1/§1.3；`app/routers/weather.py:147,152-165` 实际为 `weather_backup_adopted` | 014 实现以代码字段 `weather_backup_adopted` 为准，并在 014 契约补字段名 |
| G4 | 014 有、013 §1.1–§1.5 未冻结 | 014 §3 的 `auto_write_state` 三值不在 013 §1.5 字段表内（来源是既有记忆接口，非 013 新增） | `app/routers/memories.py:74,89,131,177`；`app/services/long_term_memory.py:1284` | 014 契约标注为「既有基线字段」，不按 013 接缝回溯 |
| G5 | 014 有、013 未冻结 | 014 §3「编辑后返回必要 `before` 冲突校验」的 `before` 回传字段不在 013 §1.5 表中 | 后端已强制：`app/routers/memories.py:172-176`（缺 `before` 返回 400）；`long_term_memory.py:1364,1643` | 014 画像编辑任务显式写 `before` 回传契约（与代码一致） |
| G6 | 名称/粒度小差 | 014 §2 的「假设」未点名 `assumptions` 字段；014 §4「天气与雨天备选」未区分 `weather_context`（后端返回）与 `weather_backup`（后端返回的预览/采纳记录）两个返回键 | 013 §1.1 第 7 行；`app/services/weather.py:789,841,854,863,903` | 014 任务书引用字段名时按后端实返键 `assumptions` / `weather_context` / `weather_backup` |
| G7 | 013 文档陈旧计数 | 013 契约 §2 第 1 条写「50 个路径键（44 API + 6 页面）」，现行基线为 **53（47 API + 6 页面）**（013 自身的 additive 扩展） | `tests/baseline/openapi-baseline.json`；013 §2 | 014 只需坚持 53 路径不改；013 契约文档不动（域外） |

> 说明：G1–G6 均为文档层映射缺口，后端字段均已存在且与 013 契约一致（`test_openapi_contract.py` 2 passed 佐证）。前端现状：`web/src/*.js` 尚无 `weather_backup` / `session_coordinates` / `weather_context` / `profile_doc` / `auto_write_state` / `action_result` / `needs_confirmation` / `video_links` / `consent_expires_at` 的接线，这些是 014 的 additive 呈现工作，不属缺口。

## 3. 前端外部 CDN 与框架依赖核对（T005）

| 检查项 | 结论 | 证据 |
|---|---|---|
| `web/package.json` 依赖 | 只有 `dependencies: { leaflet: 1.9.4 }`、`devDependencies: { vite: ^5.4.10 }`；**无 React/Vue/Svelte/Preact/jQuery 等框架，无 Tailwind/PostCSS 插件，无新增包** | `web/package.json` 全文 |
| `web/vite.config.js` | 仅 `vite` + `node:path`；`pages` 7 入口与 014 §1 一致；`build.outDir='dist'`、`rollupOptions.input` 映射 7 个 HTML；dev 仅 `/api` 代理到 `process.env.WTT_API || http://127.0.0.1:8100`；**无 CDN 注入、无外部 plugin、无常驻新服务** | `web/vite.config.js` 全文 |
| 外部 CDN 字面检索 | 对 `web/**` 检索 `cdn|unpkg|jsdelivr|cdnjs|fonts.google|gstatic|esm.sh|skypack` 全部 **No matches** | grep 结果 |
| 产物挂载方式 | 继续 `web/dist` → 后端 `FRONTEND_DIST` 单进程托管，7 入口 + `dist/assets/` 不变 | `tests/test_frontend_contract.py:43-64,118-126` 通过；`web/dist/{index,chat,me,login,console,console-denied,admin}.html` + `assets/` 实测存在 |

## 4. 验证命令与结果

| 命令 | 结果 |
|---|---|
| `Get-ChildItem web -Filter *.htm*` / `Get-ChildItem web/dist -Filter *.html` | 源与产物均 7 个同名入口，一致 |
| `python -c "json.load(open('tests/baseline/openapi-baseline.json'))['paths']"`（只读） | 53 键（47 `/api` + 6 页面） |
| `Test-Path data/wtt.db` | `False` |
| `pnpm --dir web build` | **exit 0**，`built in 652ms` |
| `node --test web/tests/*.test.js` | **exit 0**，tests 129 / pass 129 / fail 0 / skipped 0 |
| `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py -q` | **exit 0**，12 passed |
| `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py -q` | **exit 0**，2 passed |
| `grep` 外部 CDN 模式（`web/**`） | 0 命中 |
| 全量 pytest | **未执行**（按任务书引用 `specs/013-two-repo-integration/full-regression-final.md`：2306/2307，唯一红项为守卫本机回环误拦） |

结论：三条验收判据均满足；无偏离任务书之处（`pnpm build` 仅刷新 `.gitignore` 内的 `web/dist/`，不改受版本控制文件）。
