# Dispatch D01：T001–T003 基线快照 + 多源证据规范文档 + D-011

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T001、T002、T003
- **目标**：先跑基线与只读快照确认 006 后干净起点，再按冻结契约写出多源证据规范文档、登记文档索引、追加决策 D-011。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K1–K7 全部）
- `specs/007-source-evidence/data-model.md`（§1–§7 全部）
- `specs/007-source-evidence/research.md`（R1–R6）、`spec.md`（Non-Functional & Out-of-Scope Boundaries）
- `docs/README.md`（设计文档表格式）、`docs/decisions.md`（末尾已有 `D-010`，格式参照）
- `.gitignore`、`tests/conftest.py`

## 写域（只允许修改/新建这 3 个文件）

1. `docs/design/DESIGN-source-evidence.md`（新建）
2. `docs/README.md`（仅「设计文档」表加一行 `design/DESIGN-source-evidence.md`，不改其他行）
3. `docs/decisions.md`（仅末尾追加 `D-011` 段，不改既有条目）

禁止改代码/测试/数据/baseline/其他 specs；不 `git add/commit/push`；零网络/LLM；绝不创建/写入 `data/wtt.db`。

## 执行内容（按顺序：先跑 T001/T002，再写文档）

1. **T001 基线**：在仓库根跑全量离线 pytest（见验证命令），记录 passed/failed/skipped 与耗时；运行前后确认 `data/wtt.db` 不存在；阅读 `tests/conftest.py` 确认 `tmp_db` fixture 调 `init_db()` 可用于新表测试。
2. **T002 只读快照**（结果写进回报，不写仓库新文件）：`tests/baseline/openapi-baseline.json` 的 SHA256；`node --test web/tests/walks.test.js` 与 `pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q` 当前结果；`git status --porcelain -uall` 与 `git diff --name-only`（预期 tracked 0 修改）。
3. **T003 规范文档** `docs/design/DESIGN-source-evidence.md`，章节必须覆盖：
   - **1. 定位与合规边界**：G2 #2 定位（单条结论级证据，区别于 006 数据集级 manifest 来源）；只用人工导入与显式演示数据；不采媒体平台爬虫、不接逆向 MCP；演示数据与真实来源严格区分；可信度为静态标签（不做 G2 #3 自学习）。
   - **2. 事实维度与值域表**：5 个 `dimension`（`ticket_free`/`level`/`crowd`/`transport`/`experience`）中文标签及各自合法 `value` 码 → 中文标签完整表；其余枚举（`evidence_type`、`source_kind`、`time_basis`、`credibility`）码与中文标签表。
   - **3. 字段约束与校验规则**：全部字段必填/可选、strip 后长度上限（city 30/name 100/summary 200/source_name 100/source_url 500/source_ref 200）、`source_url` 协议白名单（`http(s)://`，demo 额外 `demo://`）与危险协议拒绝、`source_url`/`source_ref` 至少一项非空、`evidence_time` ISO 日期/时间与 `time_basis` 口径（不得拿入库时间冒充）、`is_demo` 严格布尔且与 `source_kind=="demo"` 强一致（`inconsistent_demo_flag`）；批次格式 `{"version":"1.0","items":[...]}`（1–500 条）。
   - **4. 错误码与报告**：13 个固定错误码完整表（与 `data-model.md` §4.1 拼写一致）；`ValidationError`（`index` 1 起始、批次级 `null`，`field/code/message`）与 `ImportResult`（`ok/count/inserted/updated/unchanged/errors`）结构；`validate_evidence_batch` 纯内存零 DB。
   - **5. 存储、唯一键与导入原子语义**：`evidence_records` 17 列表说明、`UNIQUE(city,name,dimension,source_name,source_url,source_ref)` 业务唯一键；同键 upsert 更新业务字段与 `updated_at`、保留 `id/created_at`、无差异计 `unchanged`；幂等；单事务 `SAVEPOINT evidence_batch` 异常整体回滚；导入只写 `evidence_records`，不改 `attractions`、不扩 `cities` 城市边界。
   - **6. 交叉验证规则与来源引用模型**：客观块/主观块各自子状态判定（含「同 `source_name` 去重计来源数、防同一家刷屏」规则）与 `status_label` 5 中文标签；主状态 4 步优先级；`objective`/`subjective` 子块与 `demo_only`；`SourceCitation` 固定 13 键与 `citations` 永不截断（冲突双方全保留）；不设 `winner/merged_value`。
   - **7. 只读 API 与前端展示契约**：`GET /api/evidence` 参数（`city/name/dimension/limit`，`limit` 1–200 默认 50，非法参数 400）与 `CrossCheckResponse`（`ok/filters/total_groups/groups`）；OpenAPI baseline 仅 additive 加此路径；侧栏容器 `source-evidence-panel` 双路径文件位置；5 状态展示、`demo_only` 提示、演示徽章、「暂无来源记录」空态；前端 `escapeHtml` 与 `safeUrl` 防 XSS 规则（`rel="noopener noreferrer"`）；不改 `app.js`/`style.css`/7 入口。
   - **8. 模型喂料契约**：`build_prompt_evidence_text` 内容要求（真实 `source_name`、时间、可信度、冲突双方 value 代表各至少 1 条、演示提示、「不得编造链接、日期或来源」约束句、无证据返回空串）与 `BuiltinAgent._facts_block` 拼接规则（无证据时与原字符串字节一致、异常兜底不拖垮 facts、不新增 LLM 调用）。
   - **CLI 使用**：写出 `python -m app.scripts.import_evidence --file data/evidence/demo-samples.json --check-only` 与正式导入命令、退出码 `0`/`1`。
4. `docs/README.md` 加一行；`docs/decisions.md` 末尾按「决策 / 为什么 / 被否」追加 `D-011 多源证据采用编码值判一致、只读查询与侧栏展示`（被否 4 项：自由文本判冲突、改 `/api/chat` 塞证据字段、在线 HTTP 导入写端点、主客观混判冲突）。

## 可机检验收判据

- 基线全量 pytest 退出码 0（0 failed）；`data/wtt.db` 运行前后不存在。
- `DESIGN-source-evidence.md` 含 13 个错误码全部字符串、`source-evidence-panel`、5 个 dimension 码、5 个 `status` 码、`D-011` 决策在 `decisions.md` 中、README 含文档路径。
- `git diff --name-only` 只有 `docs/README.md`、`docs/decisions.md` 两项；无代码/测试/baseline 改动。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/walks.test.js
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

辅助（只读）：用 `.venv/Scripts/python.exe -c` 校验 baseline SHA256、文档关键字与 `D-011` 存在；`git status --porcelain -uall`、`git diff --name-only`。

## 体量估计

约 12 分钟：先顺序跑基线与快照，再写 3 份同属 docs 的文件；单文档写作包，不派实现代码。

## 回报格式（一次性回报，禁止只读一句结束）

结论（基线与快照数字、文档/D-011 完成情况） → 证据路径（3 文件路径 + 验证输出关键行 + `data/wtt.db` 状态 + `git diff --name-only`） → 下一步建议。
