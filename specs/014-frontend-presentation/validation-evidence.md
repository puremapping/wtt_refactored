# 014 · P13 契约收口与全量回归证据

- 执行时间：2026-12-30 15:40–15:49（本机本地时间）
- 执行 Agent：P13 执行子代理（只读业务/测试/baseline；仅新增本文件与 Temp 证据）
- 工作区：`D:/fs/workspace/projects/wtt_refactored_devprojectsystem`
- 证据目录（工作区外）：`C:/Users/mengzhe/AppData/Local/Temp/opencode/014-final/`
- 机器可读摘要：`Temp/opencode/014-final/p13-summary.json`

## 一、结论

| 验证项 | 命令 | 结果 |
| --- | --- | --- |
| 契约测试 | `.venv\Scripts\python.exe -m pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q` | **exit 0，14 passed**（14 个点；另一次非额外 `-q` 调用汇总为 `14 passed in 0.75s`） |
| 前端构建 | `pnpm --dir web build` | **exit 0**，Vite 构建成功（约 532ms，0 error） |
| 前端单测 | `node --test web/tests/*.test.js` | **exit 0，tests 187 / pass 187 / fail 0 / skipped 0**（约 10.25s） |
| 严格隔离全量 | `.venv\Scripts\python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q --tb=short`（经守卫启动器等价执行） | **exit 1；collected 2307，passed 2306，failed 1，skipped 0**；pytest 430.34s，监督器墙钟 436.22s，未超时、未重跑 |

**全量回归不是全绿：唯一残留失败 1 个**，为当前工作区内容与旧守卫断言的真实冲突（非守卫误拦、非网络/密钥/数据库问题）：

- `tests/test_memory_frontend.py::test_guard_untouched_js_css_no_ltm_markers`（失败于 `tests/test_memory_frontend.py:181`）
- 断言：`"memory-panel" not in _read_text("web/src/app.js")`，失败信息（源码原文）：`web/src/app.js 不应包含 memory-panel（禁改文件）`。
- 实测：当前未提交的 014/US2 改动版 `web/src/app.js`（`git diff --stat`：+784/-74）含 4 处 `memory-panel`：
  - `web/src/app.js:1088`、`:1092` 注释；`:1096` 与 `:1280` 动态 `import('./memory-panel.js')`（`mountProfileDocPanel` 集成）。
- 对照：`git show HEAD:web/src/app.js` 无该字符串；`app/static/app.js` 也无该字符串（且相对 HEAD 未修改）。即标记由当前工作区未提交的 014 改动引入，**不是本次回归运行产生**。
- 排除守卫因素：该用例是纯文件读取 + 子串断言；守卫审计在 pytest 阶段无任何 `workspace_write`/`dotenv_open`/外网/真实模型/SQLite 拒绝事件；同一子串检查已用 `Select-String` 独立复现（4 处命中）。
- 该用例在循环中先检查 `web/src/app.js` 即失败，其后的 `app/static/app.js`、`web/src/style.css` 断言在本用例内未继续执行；但全量仅此 1 个失败，其余用例（含同文件 `test_real_data_wtt_db_absent`、`test_guard_seven_entry_html_unchanged` 等）均通过。
- **需要裁决（P13 未改任何代码/测试，不放宽断言）**：014 US2 有意让 `web/src/app.js` 动态集成记忆面板，与 008 记忆特性遗留守卫“`app.js` 不得出现 `memory-panel` 标记”的前提冲突。修复方向二选一：① 由记忆特性/014 负责人更新该守卫的禁改清单或断言，承认新的集成关系；② 调整 `app.js` 集成方式以避开该标记。裁决后应由独立会话在同等守卫下重跑全量。

## 二、隔离与防污染证据（三防线）

守卫与启动器复制并适配自已验证的 `Temp/opencode/FULL-FINAL-20261230/`（`guard.py`、`sitecustomize.py`、`run_once.py`、`supervise.py`，属任务指定的 r5b2/full1 启动器谱系），应用导入前在进程内安装。

1. **启动前主动探针自检（先自检成功才启动 pytest）**：`selfcheck.json` 显示 7 个阻断探针全部 `denied`——`external_socket`、`dns`、`http`、`real_openai`、`workspace_main_db`、`workspace_alternate_db`、`dotenv_read`；2 个回环探针（`127.0.0.1:65530` 的 `create_connection`/`connect`）未被守卫拒绝（对关闭端口得到 `ConnectionRefusedError` 而非 `IsolationDenied`，证明回环放行）。日志首行 `ALL ISOLATION SELF-CHECKS PASSED`。
2. **运行时守卫**：审计钩子 + 补丁覆盖 `.env` 读取、socket/DNS、`http.client`/`httpx`、真实 OpenAI 构造、工作区 SQLite、工作区写/删/改名、未托管子进程；仅放行 stdlib `socketpair` 与 `127.0.0.1/::1` 回环。
   - 事件总计：`dotenv_exists_masked=26`、`socket_or_dns=2`、`http_transport=1`、`real_openai_constructor=1`、`workspace_sqlite=2`、`dotenv_open=1`、`loopback_allowed=4`、`stdlib_socketpair_allowed=647`、`guarded_python_subprocess=9`。
   - **pytest 阶段**：`stdlib_socketpair_allowed=647`、`loopback_allowed=2`、`guarded_python_subprocess=9`、`dotenv_exists_masked=16`；**无**外网/DNS/HTTP/真实模型/工作区 SQLite/工作区写/`.env` 打开事件。
3. **监督器前后观测 + 硬超时**：`supervise.py` 先存 hash 与主库/`.env` 状态，再以 570s 软超时（`taskkill /PID /T /F`）、900s 硬上限运行；本次 436.22s 正常结束，`timed_out=false`，无残留子 Python 进程。

### 工作区零改动 / 密钥与主库观测

- 业务/测试/数据 hash：对 `app`、`tests`、`wtt_core`、`data` 下非缓存文件（排除 `__pycache__`/`.pytest_cache` 等与 `.pyc/.pyo`）快照，**before 200 个、after 200 个，两份 JSON 原始内容完全一致，`changed=[]`**（见 `before-hashes.json`、`after-hashes.json`、`supervisor-result.json`）。
- `.env`：前后均存在；字节 SHA256 前后均为 `1d9c33282529e5dce635e9a82073d3a2ce9fc137575ccf2195ad25fc376e3362`（**未读取/展示其内容**；监督器仅 `read_bytes()` 后哈希，子进程内任何 `.env` 打开被审计钩子拒绝）。
- 主库：`data/wtt.db*` 前后 glob 均为 `{}`（**前后均缺席**，未创建/删除任何主库文件）；同仓测试 `test_real_data_wtt_db_absent` 亦通过。
- `sessions.md` SHA256 前后一致（`e1648646…e5e9e`）；`git status --porcelain` 运行前后条目集合一致（运行后快照存 `git-status-after.txt`），未新增受版本管理文件；`tests/baseline/openapi-baseline.json` 未被本次运行改动（其工作区修改时间为 2026-12-29 22:22，M 状态为 013 T-P1 既有同步）。
- 命令副产物仅为被忽略的构建/缓存：`web/dist`（`git check-ignore` 命中）、`.pytest_cache`/`__pycache__`（全量守卫另设 `PYTHONDONTWRITEBYTECODE=1` 与 `sys.dont_write_bytecode`）、Temp 下 `pytest-temp/`。

## 三、与参考守卫的差异（如实说明）

- 参考运行 `FULL-FINAL-20261230`（当日 02:40，代码状态早于 15:26 的 `web/src/app.js` 落盘）结果为 `2306 passed / 1 failed`，失败节点是 `tests/test_agent_testbench.py::test_unsaved_form_over_real_loopback_http`。其守卫事件显示该节点触发 `audit_socket_connect` 拒绝、`loopback_fixture_events=[]`：参考守卫仅对“指定节点 + 特定 `connect_fixture` 调用帧 + 端口区间”放行，实际未匹配，属**守卫误拦**（测试本身在本机起 `127.0.0.1` TCPServer）。
- 按 P13“精确放行测试自身 `127.0.0.1/::1` 本机回环 HTTP 与 stdlib socketpair”的要求，本守卫把回环策略放宽为“任意 `127.0.0.1/::1` 连接放行”（DNS/外网仍全拒）。本次该用例 setup/call/teardown 全部 **passed**（pytest 阶段 `loopback_allowed=2`）。放宽后暴露出上文 `memory_frontend` 的真实内容冲突。
- 全量套件**仅运行 1 次**；失败后未自行重跑全量，也未单独重跑失败用例，根因通过 `test-reports.jsonl`、完整日志、源码与 git 证据静态确认。

## 四、实际执行命令与产物索引

工作目录均为仓库根；Python 一律用 `.venv\Scripts\python.exe`。

1. 契约：`... -m pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q` → exit 0 / 14 passed。日志：`contract-tests.log`、`contract2.log`。
2. 构建：`pnpm --dir web build` → exit 0。日志：`build.log`。
3. 前端单测：`node --test web/tests/*.test.js` → exit 0 / 187 pass。日志：`node-tests.log`。
4. 全量：监督器 `... python.exe Temp/opencode/014-final/supervise.py` → 子进程 `run_once.py` 调 `pytest.main`，实际参数：
   `tests/ products/miniapp/mvp/tests/ -o addopts= -q --tb=short -p no:cacheprovider --basetemp=<Temp>/014-final/pytest-temp`
   - 与任务命令等价性：`-o addopts=` 即 `-o addopts=""`（清空 pyproject 的 `-q` 后再显式传 `-q --tb=short`）；额外的 `-p no:cacheprovider` 与 `--basetemp` 仅把缓存/临时目录导出工作区，**不改变测试选择、顺序与断言**。
   - 收集分布：`tests/` 2241 个、`products/miniapp/mvp/tests/` 66 个，合计 2307；无 collection error。
   - 关键产物：`full-pytest.log`（完整进度与 `--tb=short` 失败段）、`pytest-exit.json`、`collected-nodeids.json`、`test-reports.jsonl`（每节点 setup/call/teardown 结果与失败 longrepr）、`guard-events-*.jsonl`、`guard-summary.json`、`selfcheck.json`、`supervisor-result.json`、`process.json`、`before/after-hashes.json`、`env-before/after-hash.json`、`main-db-before/after.json`、`tracked-untracked-inventory.json`、`git-status-after.txt`、`p13-summary.json`。

## 五、偏离任务书之处

1. 全量启动器相对任务书字面命令多了 `-p no:cacheprovider` 与 `--basetemp=<Temp>` 两个**隔离性**参数（理由见上），未放宽任何断言或选择。
2. 步骤①为取得汇总行，在规定 `-q` 命令之外补跑了一次同两文件的 pytest（未加额外 `-q`，但 pyproject `addopts="-q"` 仍生效），得到明确的 `14 passed`；**全量隔离回归未重跑**。
3. 守卫回环放行范围比参考实现更宽（任意回环而非单节点帧白名单），这是依据 P13 明文要求所做的守卫修正，且仅放行本机回环，不触及外网/DNS。
4. 未执行人工验收（真实模型）部分：按 dispatch，人工验收需报明模型 **glm-4-flash**、预计用量**单轮数百 tokens（由用户实际操作产生）**、使用**隔离演示库**，或记录**人批豁免**；人工验收不预设台词、步骤与预期。该项属待用户/人工完成事项，本代理不代行。

## 六、下一步建议

1. 由 orchestrator 组织 014 US2 与记忆特性（008）负责人对唯一失败 `test_guard_untouched_js_css_no_ltm_markers` 做裁决（更新过时守卫前提，或调整 `app.js` 集成），随后在同等严格隔离守卫下重跑全量并更新本证据。
2. 裁决前，014 的前端侧结论维持：前端单测 187/187、构建 0 错误、前后端契约 14/14；但**全量 Python 回归为 2306 passed / 1 failed，不能宣称全绿**。
3. 安排人工验收（glm-4-flash、隔离演示库、用量由用户操作产生）或留存人批豁免记录。
4. 本文件为 P13 在工作区内唯一新增文件；其余证据均在 `Temp/opencode/014-final/`，未 commit、未 push、未删库、未派生子代理。

---

## 七、FIX-G 后最终严格隔离全量复验（v2，2026-12-30）

> **最终状态：2307/2307 全绿，exit 0。** P13 §一记录的唯一残留失败 `test_guard_untouched_js_css_no_ltm_markers` 已由 FIX-G 消除，本节为最终权威结果，P13 的 §一–§六保留为历史运行记录（真实反映 P13 当时状态）。

### 7.1 复验触发与代码变更（外部 FIX-G，本代理只读）

- FIX-G 仅更新 `tests/test_memory_frontend.py`（SHA256 `02ae17c0…` → `8e97e23c…`，mtime 2026-12-30 16:09:48），把过时前提“`web/src/app.js` 不得含 `memory-panel`”改为：014 已合法把画像面板集成进 `web/src/app.js`（`import ./memory-panel.js`）；防双路径目标不变——旧双路径目录 `app/static/` 与 `app/templates/` 不得出现 `memory-panel` 文件名或字节引用；`me.js/me.css`、`web/src/style.css` 的检查不变。
- 本代理**未修改**任何业务/测试/baseline/配置/`.env`；`web/src/app.js` 与 `web/src/memory-panel.js` hash 复验前后一致（`14f1b385…` / `745e18c5…`），mtime 分别为 15:26:51 / 15:23:51，早于 FIX-G（16:09:48），佐证 FIX-G 未改 web。
- guard、启动器、监督器直接复用 P13 的 `Temp/opencode/014-final/` 四件套复制到 `Temp/opencode/014-final-v2/`（未改策略）。

### 7.2 运行结果

| 指标 | 值 |
| --- | --- |
| 命令等价 | `.venv\Scripts\python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q --tb=short` |
| 实际参数 | `tests/ products/miniapp/mvp/tests/ -o addopts= -q --tb=short -p no:cacheprovider --basetemp=<v2>/pytest-temp` |
| collected | **2307**（`tests/` 2241 + `products/miniapp/mvp/tests/` 66） |
| passed | **2307** |
| failed | **0** |
| skipped | **0** |
| exit | **0** |
| pytest 耗时 | 439.22s |
| 监督器墙钟 | 445.72s（16:14:28 → 16:21:54），未超时、未 taskkill |
| collection error | 0 |
| 单次运行、未重跑 | 是 |
| warning | 1（既有 `PytestAssertRewriteWarning`，`fixtures_013` 已导入） |

- 自检：9 探针全部通过（7 阻断 `denied`，2 回环 `ConnectionRefusedError` 而非 `IsolationDenied`），日志首行 `ALL ISOLATION SELF-CHECKS PASSED`。
- 守卫事件 totals 与 P13 完全一致（pytest 阶段：`stdlib_socketpair_allowed=647`、`loopback_allowed=2`、`guarded_python_subprocess=9`、`dotenv_exists_masked=16`；无外网/真实模型/SQLite/`.env` 打开/工作区写事件）。
- 目标节点 `tests/test_memory_frontend.py::test_guard_untouched_js_css_no_ltm_markers`：setup/call/teardown 全 passed；同文件 9 个节点全部 passed。
- 全量日志中无 `FAILED`/`ERROR` 行。

### 7.3 隔离与防污染（v2）

- 受保护文件 hash：`app`/`tests`/`wtt_core`/`data` 非缓存文件 before 200、after 200，两份 JSON 原始内容完全一致，`changed=[]`（唯一差异是 `tests/test_memory_frontend.py` 的 hash 已随 FIX-G 变更为 `8e97e23c…`，v2 自身 before/after 一致）。
- `.env`：前后均存在，字节 SHA256 均为 `1d9c33282529e5dce635e9a82073d3a2ce9fc137575ccf2195ad25fc376e3362`，内容未读取。
- 主库：`data/wtt.db*` 前后均 `{}`（缺席）。
- `sessions.md`：v2 运行前后 hash 均为 `e47dbaff…0132`（运行内未变）；与 P13 记录的 `e1648646…e5e9e` 不同，系 `sessions.md` 于 16:11:58（P13 结束与 v2 开始之间）被外部更新，**非本次运行改动**。
- `git status --porcelain`：99 行，较 P13 的 98 行仅多 FIX-G 的 `M tests/test_memory_frontend.py`；v2 运行前后集合一致（after 快照存 `git-status-after.txt`），运行过程未新增受版本管理文件。
- `web/src/app.js`、`web/src/memory-panel.js` hash 复验前后一致（`14f1b385…` / `745e18c5…`）；无残留子 Python 进程。

### 7.4 证据路径（v2）

- `C:\Users\mengzhe\AppData\Local\Temp\opencode\014-final-v2\`：`full-pytest.log`（`2307 passed, 1 warning in 439.22s`）、`pytest-exit.json`、`collected-nodeids.json`（2307）、`test-reports.jsonl`（2307 call 全 passed）、`guard-summary.json`、`selfcheck.json`、`before/after-hashes.json`、`env-before/after-hash.json`、`main-db-before/after.json`、`supervisor-result.json`、`git-status-after.txt`、`p13-v2-summary.json` 等 31 个文件。

### 7.5 结论与下一步

- 严格隔离条件下 014 全量 Python 回归 **2307/2307 全绿（exit 0）**；P13 的唯一残留失败已由 FIX-G 消除，且未引入新失败。
- 前端单测 187/187、构建 0 error、契约 14/14（P13 已验）维持不变，OpenAPI baseline 未改。
- 本代理未 commit/push、未删库、未读 `.env` 内容、未派生子代理；工作区唯一新增仍仅为 `specs/014-frontend-presentation/validation-evidence.md`（含本复验节）。
- **下一步**：进入人工验收准备——按宪法 v1.1.0 报明模型 **glm-4-flash**、预计用量**单轮数百 tokens（由用户实际操作产生）**、使用**隔离演示库**，或留存**人批豁免**；人工验收不预设台词/步骤/预期。014 Polish 阶段全量回归与契约收口已完成。
