# Quickstart Validation: 多源证据模型与交叉验证展示

**Feature**: `specs/007-source-evidence/` | **Date**: 2026-12-25

> ⚠️ **计划指南（实施前）**：本文件是 `/speckit.plan` 产出的离线验收路径，对应 spec FR-001～FR-013 与 SC-001～SC-006。007 尚未实现、`tasks.md` 尚未生成；以下测试文件/接口/命令在 implement 完成前**预期不存在或失败**，不作为已通过证据。实施完成后由 coder 回报、reviewer 只读复核并在 `validation-evidence.md` 留痕。

## 1. 环境前提

- 仓库根：`D:\fs\workspace\projects\wtt_refactored_devprojectsystem`；Python 用 `.venv/Scripts/python.exe`；pytest 一律加 `-o addopts=""`。
- 默认全程**零真实 LLM、零网络、零媒体平台访问、零真实 `data/wtt.db`**：后端测试用 `tests/conftest.py` 的 `_isolated_default_db`/`tmp_db` 临时库（`tmp_db` 自动 `init_db()` 建立 `evidence_records` 表）与假 LLM；CLI subprocess 测试只允许 `--check-only` 或显式环境隔离临时库（**禁止在 subprocess 中默认写真实库**）。
- 前端：纯函数测试 `node --test web/tests/evidence.test.js`；回归 `node --test web/tests/walks.test.js` 与 `Push-Location web; pnpm build; Pop-Location`。

## 2. 计划新增的离线测试（写域以 `/speckit.tasks` 与批准任务书为准，均为独立新文件）

| 测试文件（拟） | 覆盖重点 | 对应 |
|---|---|---|
| `tests/test_evidence_model.py` | `validate_evidence_batch` / `import_evidence_batch`：合法批次通过；13 个错误码逐一触发并核对 `code/index/field`；≥12 类坏包拒绝且零开库零写入；URL 协议拒绝 `javascript:`/`data:`/`file:`、无 URL 有 `source_ref` 通过、demo 允许 `demo://`；`is_demo` 非 bool 与 `inconsistent_demo_flag`；`duplicate_in_batch`；upsert `inserted/updated/unchanged` 与二次导入全 `unchanged`；跨进程/重查后持久保留；写库异常触发器回滚零部分写入；`value` 值域与 `dimension` 绑定 | FR-001/002/003/004/013、SC-001/002、K1–K3 |
| `tests/test_evidence_crosscheck.py` | `cross_check_records` 与 `build_cross_checks`（≥20 场景）：5 种主状态；客观多源一致（同 `source_name` 多条只算 1 源→single_source）；客观 `free` vs `paid` 冲突双方都在 `citations`；主观分歧 `divergent_opinion`；客观一致+主观分歧时主状态取客观且 `subjective.status=="divergent_opinion"`；主观分歧升级主状态（仅主观存在时）；`demo_only`；空记录 `empty`；`citations` 长度 == `record_count` 不截断、13 键齐全；跨城同名「人民公园」过滤隔离 | FR-004/005/006/008/010、SC-003/004/005、K4 |
| `tests/test_evidence_api.py` | `GET /api/evidence`：无参默认返回、按 `city`/`name`/`dimension` 精确过滤、`total_groups` 与 `limit` 截取、非法 `dimension` 与非法/越界 `limit`（`0`/`-1`/`201`/`abc`）返回 400；匿名可访问、不抛 500；导入证据后 `cities.city_names()` 不变（不扩城市边界）；跨城同名不串；`/api/chat` 与 OpenAPI 其余既有路径 schema 不变（baseline 仅 additive `/api/evidence`） | FR-009/010/011、SC-005/006、K5 |
| `tests/test_evidence_cli_prompt.py` | CLI `main(argv)` 进程内临时库导入/坏文件/坏 JSON 退出码 0/1，subprocess `--check-only` 不建 `data/wtt.db`；示例 `data/evidence/demo-samples.json` 校验通过；`build_prompt_evidence_text` 含真实来源名/时间/可信度/冲突双方 value/演示标记与「不得编造链接」约束且不含假 URL；`BuiltinAgent._facts_block` 在无证据时与 `format_facts` 字节一致、有证据时含来源块且保留原「只能用上面清单」段、证据函数抛异常不影响原 facts 返回 | FR-009/013、SC-004/006、K7 |
| `tests/test_evidence_frontend.py` | 两份 `chat.html`（`web/` 与 `app/templates/`）含 `source-evidence-panel` 容器与各自 `evidence.js`/`evidence.css` 引用（模板带 `ASSET_V`）、Vite `type="module"`；两份 JS 含 `/api/evidence`；7 入口文件名与 `app.js`/`style.css` 未改 | FR-007/011、K6 |
| `web/tests/evidence.test.js`（Node `node --test`） | `escapeHtml`（`&<>"'` 全转义）、`safeUrl`（放行 http/https、拦截 `javascript:`/`data:`/`demo://`）、`statusLabel`/`statusBadgeClass`、`renderCitation`（含 `演示` 标签、转义注入文本、安全外链 `rel="noopener noreferrer"`）、`renderDimensionGroup`（主客观双标签、`demo_only` 提示、`citations` 全量输出不截断、空状态文案含「暂无来源记录」） | FR-004/007/012、K6 |

## 3. 后端离线验证（实施后）

```powershell
# 007 新增后端测试（5 个新文件）
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py tests/test_evidence_crosscheck.py tests/test_evidence_api.py tests/test_evidence_cli_prompt.py tests/test_evidence_frontend.py -o addopts="" -q

# 重点回归：多城市/景点事实/地区智能体/推荐/行程/契约
.venv/Scripts/python.exe -m pytest tests/test_agent_facts.py tests/test_agent_runtime.py tests/test_cities.py tests/test_multicity.py tests/test_recommend_hardening.py tests/test_openapi_contract.py -o addopts="" -q
```

预期：全部通过（`test_agent_facts.py` 未改断言即通过，证明无证据时 prompt 未变）；`data/wtt.db` 不存在。

## 4. CLI 与示例批次离线验收（实施后）

```powershell
# 1) 只校验示例批次（不写库，退出码 0）
.venv/Scripts/python.exe -m app.scripts.import_evidence --file data/evidence/demo-samples.json --check-only
```

预期：输出 `ok=True`，退出码 `0`；`data/evidence/demo-samples.json` 中：
- 含 `source_kind="official"`、`is_demo=false` 的真实成都名录 `level` 客观记录（出处指向 `data/raw/chengdu_attractions.csv`）；
- 含 `is_demo=true` 的演示记录，并且至少有一组客观冲突（同 `(city,name,"ticket_free")` 下有 `free` 与 `paid`）与一组主观分歧（`experience` 不同方向值），便于前端与交叉验证一眼演示。

若人工要把示例写入**本地真实库**查看界面（非自动测试流程，须人工明确执行）：
`python -m app.scripts.import_evidence --file data/evidence/demo-samples.json`
（默认测试绝不执行这条无 `--check-only` 的真实库命令。）

## 5. 前端与契约验证（实施后）

```powershell
node --test web/tests/evidence.test.js
node --test web/tests/walks.test.js
Push-Location web; pnpm build; Pop-Location
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py -o addopts="" -q
```

- `openapi-baseline.json` 的 `git diff` 必须只有 `/api/evidence` 新增节点，`POST /api/chat` 等既有路径零改动；`test_frontend_contract.py` 不改断言通过；7 个入口 HTML 文件名不变。

## 6. 端到端离线剧本（临时库 + TestClient + 假模型）

1. **导入与幂等**：向临时库导入示例批次 → `inserted == items 数`；再导一次 → `unchanged == items 数` 且表行数不变。
2. **查询与交叉验证**：`GET /api/evidence?city=<示例城市>&name=<冲突对象名>` → `200`，对应 `ticket_free` 组 `status=="conflicting"`、`citations` 含 `free` 与 `paid` 双方且每条带 13 个元数据字段；示例主观分歧组在 `experience` 上可见 `divergent_opinion` 或在混合子块可见。
3. **坏包原子性**：构造 20 条中第 7 条缺 `credibility`、第 12 条 `is_demo` 与 `source_kind` 不一致的批次 → 校验拒绝（`index` 分别为 7、12），`import_evidence_batch` 后表内行数零变化。
4. **对话配套与喂料**：用 TestClient + 假模型构造内置地区助手（`BuiltinAgent` 配假 `llm`）提问 → 检查捕获到的 system prompt 含真实 `source_name` 与「不得编造链接、日期或来源」，且对话页 `/api/evidence` 返回的引用与库内记录一致；无证据的另一城市返回空列表（前端显示「暂无来源记录」）。
5. **隔离与边界**：两城同名对象分别导入冲突不同证据 → 分别查只返回本城 `citations`；`cities.city_names()` 不受证据导入影响；`POST /api/chat`（假模型）响应字段集合与 005 后基线完全一致。

## 7. 全量回归与反作弊

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

- 运行前后检查 `data/wtt.db`：应 `ABSENT`（如出现 0 字节文件先查来源，不盲删非空文件）。
- 反作弊：不得放宽 `is_demo` 布尔与 `source_kind` 一致性校验、不得让 `citations` 只留一条以「消冲突」、不得把演示数据默认标为官方、不得修改推荐打分/行程排序/004 引导门禁/005 纠正合并、不得绕过 `test_openapi_contract.py` 之外再去改 `/api/chat` schema、不得删改既有测试断言让代码过关（确需更新旧断言须先报人工授权）。不引入网络请求或新依赖。

## 8. 常见失败排查

- **`inconsistent_demo_flag`**：检查 `source_kind` 与 `is_demo` 配对——演示样本必须 `source_kind="demo"` 且 `is_demo=true`；官方/人工来源必须 `is_demo=false`。
- **`invalid_url`**：`source_url` 若填必须是 `http://` 或 `https://`（demo 可用 `demo://`）；没有 http 链接时把出处写进 `source_ref`，`source_url` 留空或省略。
- **`value` 报 `invalid_enum`**：`value` 是编码不是中文标签（如 `ticket_free` 用 `free`/`paid`，不是「免费」；中文说明写进 `summary`）。
- **测试库找不到 `evidence_records` 表**：测试未使用 `tmp_db`（未调 `init_db()`）；服务查询对表不存在已做防御返回空，但导入测试应使用 `tmp_db` fixture 或先 `init_db()`。
- **OpenAPI 契约失败**：只允许 `baseline` 新增 `/api/evidence`；若 `git diff` 出现其他路径改动，立即还原 baseline 后仅插入新路径节点。
