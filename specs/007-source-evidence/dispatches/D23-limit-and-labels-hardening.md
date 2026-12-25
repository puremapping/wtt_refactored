# Dispatch D23：非阻塞加固（limit 400 边界 + 前端 time_basis 标签 + 证据校准）

- **状态**：已批准（人于 2026-12-25 在 BAC 式菜单「B then A」后回复「批准」，针对已展示的完整 B 任务书）
- **目标**：修掉 R2/R3 指出的两个边界小问题，同步校准 `validation-evidence.md` 笔误与 backlog 闭环状态，复跑全量测试并写入最终真实数字。
- **体量估计**：约 13 分钟（单 coder 串行完成，含一次约 3 分钟的全量 pytest，各步 1 条验证命令）。

## 写域（只允许修改以下 6 个文件，均为本特性新建或已改文件）

1. `app/routers/evidence.py`（仅顶部加 `import re` 与 `limit` 校验段）
2. `tests/test_evidence_api.py`（**仅末尾追加**新测试函数，不改任何已有测试行）
3. `web/src/evidence.js`（仅 `TIME_BASIS_LABELS` 常量定义处）
4. `app/static/evidence.js`（仅 `TIME_BASIS_LABELS` 常量定义处）
5. `web/tests/evidence.test.js`（**仅末尾追加** `test()` 用例，不改已有 13 个用例）
6. `specs/007-source-evidence/validation-evidence.md`（仅 `:133` 行数笔误、`:162` 小节标题、`:164`–`:165` backlog 闭环说明、§1 最终全量测试数字同步更新）

禁止改其他文件；不 `git add/commit/push`；零网络/真实 LLM；`data/wtt.db` 不得出现。

## 执行顺序（严格 TDD → 实现 → 全量 → 证据）

### 第 1 步：先追加测试并确认红灯

1. 在 `tests/test_evidence_api.py` 末尾追加参数化测试函数（如 `test_api_limit_hardening_invalid_values`，参数含 `"--1"`、`"²"`、`"1_0"`、`"1.5"`、`"+"`、由 `"9"*5000` 生成的 5000 位数字串、`"+5"`），每个请求 `client.get(f"/api/evidence?limit={value}")`（注意 `"²"` 等需经 URL 编码或用 `params={"limit": value}` 传递——**用 `params={"limit": value}` 最稳妥**）断言 `resp.status_code == 400` 且有 `detail`（当前代码对 `"--1"`/`"²"`/5000 位数字会 500 → 预期失败）。再补 1 个测试断言 `"05"` 与 `"-0"` 中 `"05"` 返回 200（按 `-?\d+` 口径 `"05"` 合法且值为 5）且 `"-0"` 返回 400（值为 0 越界）。
2. 在 `web/tests/evidence.test.js` 末尾追加 2 个 test：
   - `time_basis: "effective"` 的 `renderCitation` 输出含「生效时间」；
   - `time_basis: "collected"` 的输出含「采集整理时间」。
   当前 JS 会失败（预期红灯）。
3. 跑定向测试记录新增用例失败数（确认失败原因是断言/500 状态码，而非测试脚本语法错误）：
   - `.venv/Scripts/python.exe -m pytest tests/test_evidence_api.py -k limit_hardening -o addopts="" -q`
   - `node --test web/tests/evidence.test.js`

### 第 2 步：实现修复并转绿

1. `app/routers/evidence.py`：`limit` 处理改为：
   - `lim_str = limit.strip()`
   - 若 `not re.fullmatch(r"-?\d+", lim_str)` → `raise HTTPException(status_code=400, detail=f"limit 必须为 1~200 的整数: {limit}")`
   - `try: lim = int(lim_str)` 包在 `try/except ValueError:`（捕获 5000 位超长数字触发 Python 安全限制的 `ValueError`）→ 失败抛 `HTTPException(400, ...)`
   - `if lim < 1 or lim > 200:` → 抛 400。
2. 两份 JS 的 `TIME_BASIS_LABELS`：统一为正好三项 `{ published: '发布时间', collected: '采集整理时间', effective: '生效时间' }`（删掉多余键如 `observed`/`updated`；保留方式两种文件各自语法风格不变，Node 测试不含 `export` 于静态版）。
3. 跑定向验证（期望全部转绿）：
   - `.venv/Scripts/python.exe -m pytest tests/test_evidence_api.py tests/test_openapi_contract.py -o addopts="" -q`
   - `node --test web/tests/evidence.test.js`

### 第 3 步：全量离线 pytest 复跑（拿最终真实数字）

跑：
`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
日志写到 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish/d23-post-hardening-full-pytest.log`。记录最终 `passed`/`failed`/`skipped` 与耗时（加固前 D19 数字为 1468 passed，本次新增了测试函数，最终 passed 应 ≥1468；若出现任何 failed 不得改既有断言掩盖，先排查修复或如实停止报告）。跑后确认 `data/wtt.db` 不存在。

### 第 4 步：更新 `validation-evidence.md`（与真实结果一致）

- `:133` `app/main.py（+3/-1...` → `app/main.py（+2/-1...`（其余 diff 描述不动，使各项相加与 138/2 总计吻合；若第 2 步后 tracked 修改数/行数变化需重新核对——本次未改新 tracked 文件，只有 `app/routers/evidence.py` 本身是 untracked 新文件，tracked diff 仍是原 8 个，其中 `main.py` +2/-1 不变）。
- `:162` 标题 `### 非阻塞 backlog（留待后续迭代，本期不改）` 改为 `### 非阻塞 backlog 收口状态（前两项已于 D23 加固闭环，其余留待后续）`。
- `:164`、`:165` 两条改写为「**已修复闭环（D23）**：……」的陈述（说明 `limit` 现用 `re.fullmatch`+try/except 统一返回 400、JS `TIME_BASIS_LABELS` 已对齐 `published/collected/effective` 三项，各自新增测试已通过）。
- §1 中找到记录 D19 全量 `1468` 的位置：保留原始 D19 记录并**追加一行或更新明确标注「收口加固（D23）后全量复跑最终结果」的真实 passed/failed/skipped 数与耗时、日志路径**（不要篡改 D19 原始数字，写清两个阶段数字的关系：`1468` 为加固前，`<新数>` 为含 D23 新增用例后的最终复跑结果）。确保全文 7 个 `## ` 标题数量不变。

## 可机检验收判据

- 定向 API/契约测试、node 测试与最终全量 pytest 均 0 failed。
- `git diff` 核对本任务没有改这 6 个文件之外的仓库文件（`tests/test_evidence_api.py` 等 untracked 测试文件除末尾追加外原有行哈希/前缀不变——自证前 N 行 SHA256 不变并写进回报）。
- `validation-evidence.md` 仍为 7 个 `## ` 标题，`:133` 行数已改对，新增数字与全量日志末行一致。
- `data/wtt.db` 不存在；未 commit/push。

## 验证命令汇总

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_api.py tests/test_openapi_contract.py -o addopts="" -q
node --test web/tests/evidence.test.js
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
.venv/Scripts/python.exe -c "from pathlib import Path; t=Path('specs/007-source-evidence/validation-evidence.md').read_text(encoding='utf-8'); assert sum(1 for l in t.splitlines() if l.startswith('## '))==7; print('H2 OK')"
```

## 回报格式（一次性完整回报，禁止只读一句结束）

结论（TDD 红灯数 → 转绿数、全量复跑最终 passed/failed/skipped 与耗时） → 证据路径（6 个文件路径 + 各验证输出关键行 + 原有测试行未改自证 + `data/wtt.db` 检查） → 下一步建议（reviewer 验收后提交）。
