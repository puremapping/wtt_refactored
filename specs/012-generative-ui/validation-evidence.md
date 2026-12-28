# 012 生成式 UI · 验证证据

## T-G4-02：卡片即对话，接模型追问

日期：2026-12-27；分支：`feat/012-g4-implement`。依赖 T-G4-01 已落地，本包未 commit / push。

### 1. 交付结论与未达标项

- **既有实现说明，非全面验收结论**：原实现记录为动机卡确认先保存纠正，再自动发送自然语言到 `/api/chat`；对话流显示该轮输入和回复；刷新前保护已确认的 `primary`；同会话不重复弹卡；失败保留选择且可只重试发送。本次 02A 不复验功能；全量 pytest 无最终结果，安全审计缺失，不能宣称功能与离线验证全部通过。
- **真实模型功能小样通过，但调用预算不通过**：误将同一组小样执行了两次，累计 **8 次真实 `glm-4-flash` 调用**，超过任务书规定的**总计 ≤4 次**。不能把第二次单独的 4 次当作本包总数。真实入口已封存，禁止继续调用。
- 两次小样均接话追问，后端重新 GET 的 `primary` 均为 `文化/沉浸`。第二次回复再次问了首轮已提供的时长，**属于模型表现差异**，并不代表成功追问一个尚未填写的缺口；未为迎合模型修改话术或后端。
- 全量 Python 日志仅到 70%，没有最终汇总，JUnit XML 缺失；撤回此前任何全量通过/全绿表述，状态为未完成、结果未知。编码环境变量诊断属于历史记录，不据此推定全量通过。

### 2. 实现与写域

本包只写入以下四个仓库文件，另有 Temp 下验收脚本/日志：

| 文件 | 关键改动 |
|---|---|
| `web/src/app.js` | 抽取 `exchangeChat()`，手动发送和自动代发共用；`autoSendMotivation()` 复用请求/消息/清单刷新链；`offerMotivation()` 先保存再代发；会话级 `confirmedPrimary`；`clearFollowups()`；`restart()` 清除确认状态 |
| `web/src/g4-cards.js` | `motivationSentence()`、`isSafeAutoText()`、`confirmMotivation()`、`preserveChatPrimary()`、`shouldOfferMotivation()`、`offerChatRetry()` 等 |
| `web/tests/g4-cards.test.js` | 新增纯函数测试与运行真实 `app.js` 的假 DOM/fetch 集成测试 |
| 本文件 | 验收证据、模型差异及预算超限披露 |

关键时序：

1. 确认入口校验 `busy`、面板 `busy`、`epoch`、会话、视图身份与草稿；卡片自身禁用防重入。
2. `panel.submit()` 前释放 `choiceHost` 引用，避免 `onCorrected → clearActions()` 删除正在确认的卡片。纠正成功且面板 `busy` 已恢复后才代发。
3. 代发通过 `exchangeChat()` 递增 `epoch`，确认续接逻辑跟踪新的版本；不会被旧 `version === epoch` 守卫误短路。
4. 自动接话的响应必须有匹配的会话及非空 `reply`；否则按无效回复处理。请求有既有 90 秒超时信号。
5. `/api/chat` 通常没有 `known_info`，先 GET 最新清单；GET 失败则用已保存快照。`preserveChatPrimary()` **在 `refreshFromChat(d)` 前**保留刚确认的 `primary`（包括 profile 和清单），不先展示旧值、不补提交纠正、不改服务端 `ready` 判据。
6. 自动发送完成后先解除 `busy` 再 `loading(false)`，恢复按钮状态。失败提示明确保留清单选择；重试只发送聊天，不重复纠正；重试失败/抛错恢复按钮，重复点击不重入。
7. 重试与晚到响应均校验会话/版本，重开会话后不再追加旧回复或重试入口。

**防覆盖的边界**：前端刷新保护是本地投影，不冒称修改后端存储。真实小样额外通过 GET 验证了该次后端存储没有被模型覆盖。后续用户手工输入仍按既有聊天语义处理。

**自动记忆捕获防误判**：已只读核对 `app/services/long_term_memory.py` 的显式规则及 `app/services/conversation/profile.py` 的证据规则。承接语不复用含「陪伴家人朋友」「放松身心」的卡片标题，而用独立短语（如「想有人同行」「想歇一歇」），避开显式捕获及同伴/节奏证据关键词；`isSafeAutoText()` 再门控一次。不改后端。

### 3. 离线测试：假 fetch / 假 DOM，零真实网络

`web/tests/g4-cards.test.js` 最终 **22 tests 通过**（19 个顶层用例 + 3 个子用例）；原有 11 个顶层用例保留，新增 8 个顶层用例。全套 Node 最终 **127 passed / 0 failed / 0 skipped**。

| 必需类别 | 纯函数与页面集成断言 |
|---|---|
| ① 确认后单发 | 真实 `app.js` 首轮显示动机卡，确认/重复点击后只新增一次 `/api/chat`，带预期自然语言文本；纠正恰好一次；对话流同时显示用户输入和模型追问；发送按钮恢复 |
| ② 防覆盖/防重复 | chat 的旧 profile + GET 的旧清单同时返回时，`refreshFromChat` 后仍展示 `文化/沉浸`，不展示旧动机，不新增第二张卡，不补写纠正 |
| ③ 失败降级 | 网络失败、超时异常、无效 reply 三个页面子用例均保留清单值、恢复发送按钮、出现可点重试按钮；重试成功后纠正次数仍为 1；另测重试失败/成功按钮状态 |
| 补充安全 | 七类承接语逐项避开显式捕获和画像证据关键词；未知动机不造句 |
| 补充过期 | 自动接话过程中重开会话，晚到响应不刷新清单、不追加回复或重试入口 |

### 4. 验证命令与日志

统一临时目录：`[TMP] = C:\Users\mengzhe\AppData\Local\Temp\opencode`。

| 验证命令 | 结果与证据 |
|---|---|
| `node --test web/tests/*.test.js` | 现存日志记录 **127 tests / 127 pass / 0 fail**，303.0751ms；`[TMP]/tg402-node-final.log:128-135`；本次未运行，未独立取得退出码 |
| `pnpm build`（cwd `web/`） | 现存日志第 34 行记录 built in 581ms；`[TMP]/tg402-build-final.log:34`；本次未运行，未独立取得退出码或复核产物 |
| `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -o addopts="" -q` | 现存日志记录 **14 passed in 1.08s**；`[TMP]/tg402-contracts-final.log:2`；本次未运行，未独立取得退出码 |
| `.venv/Scripts/python.exe -m pytest -o addopts="" -q --junitxml=.../tg402-pytest-final.xml` | **未完成/结果未知**：`[TMP]/tg402-pytest-final.log:20` 仅到 70%，无最终汇总；`[TMP]/tg402-pytest-final.xml` **缺失**；不查询进程、不续跑 |
| `git status --short` / `git status --short -uno` / `git diff --stat` | 02A 只读核对当前 status/stat；工作区含既有 010、web 等改动，不能由当前差异追溯原包全部写入归属；状态报告文件缺失，见 §9 |
| `Test-Path data\wtt.db` | 原记录称 False，但最终状态报告缺失；本次未执行该检查，仅保留验收 JSON 当时的 `repo_db_exists=false` 记录 |

诊断历史（不替代最终全量结果）：原记录曾称最初全量 exit 0，并记载添加 `PYTHONIOENCODING=utf-8` 后两次全量出现 `tests/test_city_pack_import.py::test_cli_subprocess_check_only` 失败；这些完整全量诊断报告不在本次已核对证据中，不据此认定通过或确定根因。现存 `[TMP]/tg402-encoding-repro.log` 已核对存在；`[TMP]/tg402-encoding-control.log` 末行仅支持隔离用例 **1 passed / 1.55s**。不称为随机 flaky。最终全量日志没有汇总，撤回全量全绿结论。

### 5. 真实模型验收（宪法第②层 / 关口 6）

**运行方式与隔离**：仅进程内 `load_dotenv` 读取主仓库 `.env`，使用其模型配置（`glm-4-flash`）和凭证。原记录声称未打印/写入凭证值；缺乏现存安全审计，未独立验证。进程内 `FastAPI TestClient`，没有起网络服务、占端口或碰 8010。`app.core.db.DB_PATH` 与 `app.core.config.DB_PATH` 在建表前都指向 `[TMP]/tg402-isolated/acceptance.db`，种入三个北京景区用于覆盖说明。匿名会话走现有内存存储。

**实际调用账本（不可合并成“只有一次 4 调用”）**：

| 执行 | 真实模型调用 | LLM 累计耗时 | HTTP 两轮耗时 | 结果 |
|---|---:|---:|---|---|
| 首次小样 | 4 | 5.55s | 3.45s + 2.23s | 模型接话追问；GET 的 primary 保持 |
| 误重复小样 | 4 | 5.87s | 2.71s + 3.29s | 模型接话，但重复问已提供的时长；GET 的 primary 保持 |
| 离线脚本自检 | **0** | 0s | 桩实现 | 不计真实调用，四次桩方法调用 |
| **本包合计** | **8（超限）** | **11.42s** | — | **预算判据不通过** |

两次都是一轮建会话 + 一轮卡片接话，每轮抽取/回复各一次。HTTP 失败重试为 0；第二次是误重复验收，不能包装成“失败重试”。真实入口已在脚本顶部禁用。

**样本流程**：

1. 首轮输入：`下周末想在北京待一天，先帮我理理思路`。
2. GET 清单确认缺 `primary`，两次均为 `primary=null`，缺口含 `primary` 与 `companions`。
3. 用真实 corrections 端点保存 `primary=文化/沉浸`，返回 `ok=true`。
4. 将前端 `motivationSentence()` 对应文本发送到真实 `/api/chat`：

> 我刚才在卡片里选了「文化/沉浸」，想感受人文，请据此继续了解我的出行需求。

5. 观察回复，并重新 GET 清单核对值。

首次输出摘录（来自首次工具执行输出；原 JSON 后被第二次同路径报告覆盖，账本保留摘要，不冒称原始报告）：

> 明白了，你对人文体验有特别想了解的吗？比如古代建筑、艺术展览或者传统手工艺？

第二次输出摘录（`[TMP]/tg402-acceptance.json`）：

> 好的，那我们重点考虑一些文化氛围浓厚的地方。你对旅行时长有什么要求吗？比如一天还是两天？

**程序结论**：两次均 HTTP 200，模型句子含追问，`ready=true`、`tool_calls=[]`；GET 清单 `primary_after=文化/沉浸`、`primary_preserved=true`，剩余缺口为 `companions`。文本显式触发词扫描为 `[]`。

**人工结论**：连续对话已接通，模型承接动机而非卡片后直接亮“看行程”中断。首次继续询问文化体验细项；第二次又问已知的时长，未严格推进未填缺口，**如实记录这一差异**。没有因模型表现调整后端或放宽断言。调用预算失守，因此不能宣称任务全部机检判据通过。

**失败降级**：由离线页面集成三种失败子用例验证，不为测试失败额外消耗模型额度。已保存 primary 保留、重试入口恢复，重试仅聊天、纠正仅一次。

### 6. 密钥扫描与 DB 隔离

**安全审计缺失，撤回零泄漏保证**：原记录声称已执行凭证值/片段扫描，但所引 `[TMP]/tg402-safety-audit.json` 本次核对**不存在**；`[TMP]/tg402-status-final.txt` 也**不存在**。不得将计划或原记录当作已落盘审计，不生成替代报告，不改写现存日志。本次未读 `.env`、未扫描真实密钥值，不能声称零泄漏。

- `GLM_API_KEY` / `SECRET_KEY` 是凭证变量**标识符**，出现标识符不等于泄漏真实密钥值；原任务对标识符字串另有禁用判据，不能用“无真实密钥”替代该判据。历史日志是否含这些标识符及真实值是否泄漏，本次均未全面扫描，状态为未证实。
- 不追认原记录中“日志已替换占位符”“脚本不含明文”等无现存审计支持的结论；本次没有替换或清洗任何旧日志。
- 现存 `[TMP]/tg402-acceptance.json` 记录 `repo_db_exists=false`、`isolated_db_exists=true`，且 `[TMP]/tg402-isolated/acceptance.db` 核对存在；这仅支持报告当时的隔离记录，不证明最终主库状态或整个执行期间从未触库。
- 关于未触及其它 worktree/进程的旧说明没有独立审计文件支持，本次不操作服务、不查询进程，不补造保证。

### 7. 边界与证据路径

以下为原包边界声明，保留历史内容；02A 的当前 status/diff 不能独立证明原执行期间所有操作，缺失的审计不得追认。本次增量边界另见 §9。

- `app/**`、OpenAPI baseline、CI、`.env`、`constitution.md`、`project-plan.md`、`sessions.md` 均未改。
- `specs/010-memory-candidates/validation-evidence.md` 仍是进入任务时已有的 **22 行增量**；本包未写该文件或其它 010 文档。
- 除两个源码和一个测试文件外，其它 `web/` 源文件未写；`pnpm build` 仅按任务生成 gitignored 的 dist。
- 未 commit/push、未切分支、未 stash/clean、未派生代理。
- 当前 `git status` 包含先前改动/未跟踪文件，不能把它们归因于本包；`git diff --stat` 不显示未跟踪文件，故同时核对完整 status。

| 内容 | 证据路径 |
|---|---|
| 页面与卡片代码 | `web/src/app.js`、`web/src/g4-cards.js` |
| 离线测试 | `web/tests/g4-cards.test.js` |
| 最终验证日志 | `[TMP]/tg402-node-final.log`、`tg402-build-final.log`、`tg402-contracts-final.log`、`tg402-pytest-final.log` / `.xml` |
| 真实验收脚本（真实入口已封存） | `[TMP]/tg402_real_model_check.py` |
| 第二次真实原始报告 | `[TMP]/tg402-acceptance.json`、`[TMP]/tg402-run2.txt` |
| 完整调用账本 | `[TMP]/tg402-real-call-ledger.json` |
| 零真实调用自检报告 | `[TMP]/tg402-acceptance-stub.json` |
| 隔离库 | `[TMP]/tg402-isolated/acceptance.db` |
| 安全与状态核对（缺失） | `[TMP]/tg402-safety-audit.json`、`[TMP]/tg402-status-final.txt` **均不存在**；不作为已完成证据 |

### 8. 偏离项与下一步

1. **明确偏离：真实调用累计 8 次，超过总预算 4 次**。不再调用；请 orchestrator/reviewer 明确评估，不可自行认定预算判据通过。
2. 真实小样通过 TestClient 模拟“纠正 → 自然语言 chat”，不是浏览器端真实模型 UI 点击验收；实际 `app.js` 点击链由离线集成测试覆盖。
3. 自动代发文本在 Temp 脚本显式复制；与前端当前文本一致，未建立新的构建/依赖机制。
4. 主动机刷新保护采用前端权威值合并，不补写第二次纠正，避免重试污染清单；后端存储在真实样本中单独验证保持。
5. 本次 02A 仅收口证据；须经 reviewer 后方可启动 02B，本次不继续 02B；T-G4-03 暂停，不新增真实模型调用。

### 9. T-G4-02A 只读收口（2026-12-27）

**结论：证据已按现存文件收口，不代表原 T-G4-02 验收通过。** 累计真实模型调用 **8 次**，批准上限 **4 次**，**超出 4 次**，预算判据失败，不追认、不追加调用。依据为现存 `[TMP]/tg402-real-call-ledger.json`；首次原报告已被同路径第二次报告覆盖，只保留历史摘录及账本摘要，不重建原始报告。第二次 `[TMP]/tg402-acceptance.json` 记录 4 次、5.87s；账本记录首次 4 次、5.55s，累计 11.42s，首次数据不能视为独立原始报告复核。

- **已核对存在**：§4 的 Node、构建、契约、pytest 日志；两个 encoding 诊断日志；`tg402-acceptance.json`、`tg402-run2.txt`、`tg402-real-call-ledger.json`、`tg402-acceptance-stub.json`、`tg402_real_model_check.py`、`tg402-isolated/acceptance.db`。本次仅检查引用文件存在性并读取必要日志/报告，不运行脚本。
- **明确缺失**：`[TMP]/tg402-pytest-final.xml`、`[TMP]/tg402-safety-audit.json`、`[TMP]/tg402-status-final.txt`。pytest 日志仅 20 行、末行 70%，无最终汇总；全量结果未知，撤回全绿表述。没有安全扫描报告，不能宣称零泄漏；未扫描不等于无泄漏。
- **保证边界**：前端 `primary` 投影保护不等于后端存储保证；第二次 JSON 的 GET 保持结果只支持该样本、该时点，不推广为后端不覆盖的通用保证。第二次追问重复已提供时长，未证实推进未填缺口。
- **本次增量与既有改动**：本次仅编辑本文件；开始时 `git status --short` 已有 010 证据文档、多个 web 文件的已修改/未跟踪项。开始/结束 `git diff --stat` 的已跟踪差异维持 7 文件、542 插入、264 删除，其中 010 为既有 22 行；未写 010 或 web。本文件处于未跟踪的 `specs/012-generative-ui/` 内，故 `git diff -- 本文件` 为空不代表没有文档增量；增量以本次读取版本和编辑替换核对，范围为撤回无据结论、标明缺失及追加本节。
- **验证方式**：仅只读 `git status --short`、`git diff --stat`、`git diff -- specs/012-generative-ui/validation-evidence.md` 与引用文件存在性/内容核对；未测试/构建、未读 `.env`、未调模型、未操作服务、未派生、未 commit/push，未修改旧日志。
- **未完成与下一步**：全量 pytest 最终结果、安全审计、最终状态审计仍缺失；首次原始报告无法恢复。本包不补跑、不补造，交 reviewer 评审后由 orchestrator 决定后续 02B；不继续 02B/03。


---

## 10. T-G4-02C 独立离线验证（2026-12-28，串行单次执行）

**总体结论**：4 条验证命令各执行 1 次、各自独立日志，全部在 10 分钟预算内完成（起始 `2026-12-28T00:02:24.6277256+08:00`，末条命令结束 `2026-12-28T00:08:54.2852320+08:00`，耗时约 6 分 30 秒），无超时中断、无「未运行」命令。但全量 pytest 结果为 **非全绿**（退出码 1：`1 failed, 2041 passed, 3 warnings`），本包不宣称全绿，不重跑诊断、不改代码/测试。

### 10.1 四条验证命令明细（各一次、独立日志）

| # | 命令（cwd） | 开始 → 结束（+08:00） | 退出码 | 最终结果行 / 汇总 |
|---|---|---|---|---|
| 1 | `node --test web/tests/*.test.js`（仓库根） | 00:02:30.394 → 00:02:40.802 | 0 | `tests 129` / `pass 129` / `fail 0` / `cancelled 0` / `skipped 0` / `duration_ms 10254.1085`（含 02B 真实超时测试，约 10.25s 属预期） |
| 2 | `pnpm build`（`web/`） | 00:02:45.372 → 00:02:46.788 | 0 | `built in 612ms`（产物在 gitignored `web/dist`） |
| 3 | `.venv/Scripts/python.exe -m pytest -o addopts="" -q tests/test_frontend_contract.py tests/test_openapi_contract.py`（仓库根） | 00:02:52.797 → 00:02:55.130 | 0 | `14 passed in 1.48s` |
| 4 | `.venv/Scripts/python.exe -m pytest -o addopts="" -q`（仓库根） | 00:03:01.150 → 00:08:54.285 | 1 | `1 failed, 2041 passed, 3 warnings in 352.12s (0:05:52)`（完整跑到 100%，非超时中断） |

日志与元数据目录（每条命令对应唯一 `.log` 与 `.meta.txt`，含完整 stdout/stderr 与起止/退出码）：
`C:\Users\mengzhe\AppData\Local\Temp\opencode\tg402c-20261228-000224\`
- `01-node-test.log` / `01-node-test.meta.txt`
- `02-pnpm-build.log` / `02-pnpm-build.meta.txt`
- `03-pytest-contract.log` / `03-pytest-contract.meta.txt`
- `04-pytest-full.log` / `04-pytest-full.meta.txt`

**命令 4 唯一失败项（如实记录，不豁免）**：`tests/test_city_pack_import.py::test_cli_subprocess_check_only`（`tests/test_city_pack_import.py:527`），报 `TypeError: argument of type 'NoneType' is not a container or iterable`（`assert "ok=True" in proc_ok.stdout ...` 处 `proc_ok.stdout` 为 `None`）；同时出现 3 条 `PytestUnhandledThreadExceptionWarning`，子进程 `_readerthread` 抛 `UnicodeDecodeError: 'gbk' codec can't decode ...`。
- 环境相关性说明：本包执行命令 4 的父 shell 设置了 `PYTHONIOENCODING=utf-8`（仅为让 pytest 日志以 UTF-8 落盘），导致子进程 Python 输出 UTF-8 字节，而测试内 `subprocess.run(..., text=True)` 按 Windows 区域默认 GBK 解码失败，`stdout` 变为 `None`。旁证：02B 既有 Temp 文件 `tg402-encoding-repro.log` 已记录同一测试、同一字节位置（`byte 0x86 in position 45`）的相同失败，`tg402-encoding-control.log` 记录对照组 `1 passed`。
- 按任务书「各链仅一次、严禁重复跑诊断、不放宽断言」约束，本包**未重跑该用例或全量 pytest**，也未修改测试或环境配置；全量验证结论定格为 **退出码 1，1 failed / 2041 passed（非全绿）**。

### 10.2 `primary` 后端保持语义只读核查（未跑真实模型）

- **后端抽取合并链路**：`app/services/conversation/orchestrator.py:97-133` 每轮聊天调用 `llm.json_chat(_build_extract_messages(conv))` 抽取画像，经 `_has_evidence` 用户原话证据过滤与 `guard_filtered_profile` 后执行 `conv.profile = _merge_profile(conv.profile, filtered)`。
- **合并规则无字段级锁定**：`app/services/conversation/profile.py:132-135` 对 `primary` 的规则是「只要新值属于七类 `MOTIVATIONS` 就 `out[k] = v` 覆盖旧值」；代码中没有「用户已通过纠正端点确认 primary 后禁止后续抽取覆盖」的标志位或硬守卫。
- **现有后端守卫的范围**：`correction_guard.py`（FIX-B2）拦截的是 `_void` 墓碑中已被纠正/清除的**旧值复活**（及无证据 `origin`）；`corrections.py:423-450` 的 `apply_profile_corrections` 写入 `_void` 墓碑只封禁被替换/清除的旧值，不锁定刚写入的新值。`prompts.py:242-256` 虽在抽取提示词中声明「当前权威画像（用户已确认，以此为准；除非用户本轮明确给出新信息或改主意，不要推翻）」，但这是**提示词软约束**——当用户后续发言含新动机表述且通过 `_has_evidence` 时，模型抽取新 `primary` 并覆盖后端持久值是代码允许的路径。
- **前端投影保护**：`web/src/g4-cards.js:71-100` 的 `primaryPreserved` / `preserveChatPrimary` 在聊天响应展示层用已确认动机快照覆盖返回的 `profile.primary` 并合并权威 `known_info` 分组（由 `web/src/app.js` 调用），保护的是前端展示/卡片投影。
- **结论**：**后端无「已确认 primary 不被后续抽取覆盖」的强保证，现有保持展示保护主要在前端。** 02A 单次真实样本「聊天后 GET `primary_after` 未变 / `primary_preserved=true`」只能证明该次样本、该 GET 时点未被覆盖，不能外推为后端通用持久保持保证；本结论来自代码只读核查，本包未做任何真实模型调用。

### 10.3 真实密钥值泄漏扫描（区分值与变量标识符）

- 扫描器仅在脚本进程内读取本仓库 `.env` 中非空且键名含 `KEY`/`TOKEN`/`SECRET` 的值，仅对长度 ≥12 的值做字符串匹配，并排除出现在仓库测试源码中的公开占位值；全程不打印、不输出任何密钥值或前缀/后缀。
- 扫描范围（共 39 个文件）：本包 Temp 目录新生成的 `.log`/`.txt` 日志与元数据、`specs/012-generative-ui/` 下证据 Markdown（含本文档扫描时点内容）、最近任务相关的 `%LOCALAPPDATA%\Temp\opencode\tg402*` Temp 报告/日志文件；未扫描全仓 `node_modules` 或第三方库。
- **扫描结果**：`any_real_secret_value_leak = false`（真实密钥值命中文件数 0，无命中项需报告）。
- **变量标识符区分**：`GLM_API_KEY`、`SECRET_KEY` 作为**变量名字符串**在既有文档/脚本中出现，属于标识符引用，不等于真实密钥值泄漏。
- 扫描脚本与结构化结果：`tg402c-20261228-000224\scan_secrets.py`、`secret-scan-result.json`（仅含布尔、文件路径、键名）。

### 10.4 边界与前后快照核对

- `data/wtt.db`：本包开始前与全部命令结束后均**不存在**（`Test-Path data/wtt.db` 两次均为 `False`）。
- 0 次真实模型调用：未调用 `/api/chat` 真实模型接口，未执行任何模型请求脚本；未操作 8010 演示服务，未动 `pr25-demo-wt`。
- 未改产品代码、测试、依赖、配置、`.env`，未 commit/push/stash，未派生子代理，未覆盖或修改任何旧日志。
- **前后快照对比**：本包开始前 `00:02:24` 保存 `git status --short`（`git-status-before.txt`）与 `git diff --stat`（`git-diff-stat-before.txt`），全量 pytest 结束后保存 `git-status-after.txt` / `git-diff-stat-after.txt`；`Compare-Object` 两组结果均为空（完全一致）。`git diff --stat` 仍为原有 7 个已跟踪修改文件（571 insertions / 269 deletions，其中 `specs/010-memory-candidates/validation-evidence.md` 22 行为先前包遗留，本包未触碰）。追加目标文档位于原本就未跟踪的 `specs/012-generative-ui/` 目录内，故 `git status --short` 列表不新增行；文档末尾追加完成后再次核对工作区状态无额外变更。

---

## 全站纸色深绿主题统一验证（U-01 ~ U-05，2026-12-28）

**结论**：U-05 仅做离线统一验证与证据追加，未改任何产品代码/测试/配置/CSS/HTML/JS/CI/`.env`。三条验证命令各只跑一次、串行、各自独立日志，**退出码均为 0**：`pnpm build` 0（543ms，7 入口 HTML 齐全）、`node --test web/tests/*.test.js` 0（**129 passed / 0 failed / 0 skipped**）、契约 pytest 0（**14 passed**）。全量 pytest **本次未运行**，不宣称全绿。零真实模型调用、未碰 8010 演示服务；`data/wtt.db` 不存在。扫描到的旧蓝/低对比度色值均为非阻塞残留，按归属如实列出，不擅自改代码。总耗时约 2 分 15 秒（`12:35:52` 开始只读核对/建目录，`12:38:07` 完成全部核对；三条命令合计 `12:36:08` → `12:36:37.7`，约 30 秒），远在 10 分钟预算内。

### 11.1 三条验证命令（各一次、串行、独立日志与退出码）

统一日志目录：`[U05] = C:\Users\mengzhe\AppData\Local\Temp\opencode\U-05-20261228-123600\`（新建，未覆盖任何旧日志）。每条含 `.log`、`.err.log`、`.meta.txt`（起止时间与退出码）。

| # | 命令（cwd） | 起止（+08:00） | 退出码 | 最终结果行 / 汇总 | 证据 |
|---|---|---|---|---|---|
| 1 | `pnpm build`（`web/`） | 12:36:08.036 → 12:36:09.280 | 0 | `built in 543ms`；`web/dist` 下 7 个入口 HTML 齐全：`admin.html`、`chat.html`、`console-denied.html`、`console.html`、`index.html`、`login.html`、`me.html` | `[U05]\01-pnpm-build.log` / `.err.log` / `.meta.txt` |
| 2 | `node --test web/tests/*.test.js`（仓库根） | 12:36:17.928 → 12:36:28.209 | 0 | `tests 129` / `pass 129` / `fail 0` / `cancelled 0` / `skipped 0` / `todo 0` / `duration_ms 10198.2361` | `[U05]\02-node-test.log` / `.err.log` / `.meta.txt` |
| 3 | `.venv/Scripts/python.exe -m pytest -o addopts="" -q tests/test_frontend_contract.py tests/test_openapi_contract.py`（仓库根） | 12:36:31.934 → 12:36:37.747 | 0 | `14 passed in 3.56s` | `[U05]\03-pytest-contract.log` / `.err.log` / `.meta.txt` |

### 11.2 U-01 归档声明与 U-02 ~ U-04 色板/对比度（引用已落盘复算日志）

- **U-01 归档声明**：`web-classic/ARCHIVE.md:3-7` 标明「暂时归档（2026-12-28）」，定性为历史快照、仅作历史对照、不参与活跃开发与 CI（不参与构建与 CI 流程），不再维护源码；保留目录与源码，旧版从 git 历史 `c816334` 检出重建；A/B 切换说明仅作历史记录保留。
- **U-02 单点定义**：`web/src/style.css:1-16` 的 `:root` 定义纸色深绿语义 token（`--bg:#FBF9F3`、`--card:#FFFFFF`、`--card-2:#EDF3ED`、`--line:#D6E1D9`、`--fg:#163E3B`、`--fg-dim:#475E57`、`--fg-mute:#596B63`、`--muted:var(--fg-mute)`、`--accent:#0B655A`、`--accent-2:#163E3B`、`--ok:#177249`、`--warn:#9A5807`、`--danger:#B93232`、`--focus:#2159A6`）。`web/src/g4.css:1-10` 注释明示「Chat-only layout tokens; semantic colors inherit from :root」，无独立 `:root`，颜色继承全局。
- **对比度口径一致**：各包均使用同一 WCAG 2.1 相对亮度/对比度公式，信息文字判据 ≥4.5:1；本次仅核对各包已落盘日志（未重算），数值与任务书口径一致：
  - U-02：`[TMP]\u02-baseline\wcag.log`（脚本 `wcag_check.py`），29 组 PASS / `FAILURES=0`，最低 **4.941482:1**（`--warn #9A5807` on `--card-2 #EDF3ED`），最高 11.756027:1。
  - U-03：`[TMP]\U-03\verify_u03.log` 与 `wcag_tokens.log`（脚本 `verify_u03.py` / `wcag_check.py`），三个 CSS（`me.css`、`browse.css`、`memory-panel.css`）共 93 处 `color` 声明组合 + 5 组实际成对约束 = **98 组**，最低 **5.03:1**（显示值，精确值 5.028030，`--fg-mute` on `--card-2`），`RESULT: ALL_PASS`；`wcag_tokens.log` 中两处 `FAIL` 为白字置于浅底的无效配对探针，不作为实际生效规则。
  - U-04：`[TMP]\U-04\wcag-after.txt`（脚本 `wcag_check.py`），三个文件（`login.css`、`console.css`、`admin.html` 内联色值）**53 组**，`TOTAL=53 FAIL=0`，最低 **4.941:1**（`coze-warning` / `warn #9A5807` on `--card-2 #EDF3ED`），另 `U-04\residual-blue-scan.txt` 记录 `TOTAL_BLUE_HITS = 0`。

### 11.3 `web/src/*.css` 生效规则色值残留扫描（非阻塞，如实列归属）

扫描方法：只读脚本 `[U05]\scan_residual_css.py` 剥离 `/* ... */` 注释后逐行扫描全部 10 个 `web/src/*.css` 的生效规则，输出到 `[U05]\04-residual-css-scan.txt`（含 legacy 精确色值、全部显式 hex、`:root`/`:focus-visible`/`textarea#input`/`button:disabled` 清单）。legacy 精确靶色 `#0f1115`/`#4c8dff`/`#2f6fed`/`#3457b2`/`#7b5cff`/`#64756e` 为 **0 命中**，有效规则中的残留如下；以下均为**非阻塞**，未影响本次三条命令判据，也未擅自修改：

| 归属位置 | 生效规则残留 | 非阻塞限定 |
|---|---|---|
| `web/src/known-info.css:82` | `.known-info-block .ki-btn:hover { background: rgba(76, 141, 255, .14); }` 旧蓝悬停底色 | `chat.html:8` 引入，仅悬停态蓝 tint，不属于 U-02~U-04 批准的 7 个主题文件 |
| `web/src/evidence.css:26,58,98,172,201,225,300,323,397,478,505,526` | `#6b7280`（12 处）低对比灰；另有 `92-93` `#eff6ff`/`#1d4ed8`、`191` `#2563eb`、`257-258,270` `#2563eb`、`220` `#1e3a8a`、`213` `#dbeafe`、`215` `#f8fbff`、`355,383` `#1d4ed8` 等旧蓝系色值，以及 `#1f2937`/`#374151`/`#475569`/`#d8dee8`/`#e5e7eb`/`#e2e8f0` 等旧灰蓝 | `chat.html:9` 引入的独立旧版证据样式表，不在本次三个主题包写域内 |
| `web/src/discover.css:4-10` | 独立 `:root` 覆盖 `--ink:#163e3b`、`--teal:#0b655a`、`--muted:#61726d`、`--paper:#fbf9f3`、`--rule:#dce1d8`；`22` `:focus-visible` 用 `#df7529`；`60` 占位符 `#74837f`、`96` `#98a49e`、`128` `#51645f` 等 | `index.html:7` 引入的发现页独立 token 作用域，与 `style.css:1-16` 全局 `:root` 并行；`--muted:#61726d` 为旧绿灰，未参与 U-02~U-04 色板复算 |
| `web/src/style.css:155` | `textarea#input` 的 `border: 1px solid var(--line);`（`--line:#D6E1D9` 浅边界） | planner 布局下被 `web/src/g4.css:57` `.planner #input { background: white; border-color: var(--fg-mute); ... }` 覆盖；非 planner 页保持原边界声明 |
| `web/src/style.css:190` | `button:disabled { opacity: .5; cursor: not-allowed; }` | 非 planner 页生效；planner 页由 `web/src/g4.css:26` `.planner button:disabled { opacity: 1; color: var(--fg-dim); background: #edf3ed; }` 覆盖，对应 6.201:1（见 `U-04\wcag-after.txt`） |
| `web/admin.html:12,26,33,40,51` | 中性灰 `#777`（12、51）、`#888`（26、33）、`#999`（40） | U-04 批准范围外的中性灰文字，未计入 U-04 53 组色板；`U-04\residual-blue-scan.txt` 只覆盖旧蓝靶色，故为 0 命中 |
| `web/src/memory-panel.css` | 缺 `:focus-visible`（全文件 0 命中） | `me.html:10` 引入；键盘焦点可见性增强项，非本次主题色/契约判据 |

- `--focus:#2159A6`（`web/src/style.css:15`）是 **U-02 批准的焦点 token**，对比度 6.898245:1（on `--card`）/ 6.124336:1（on `--card-2`）/ 6.552127:1（on `--bg`），**不算违规蓝**；`web/src/discover.css:22` 的 `#df7529` 为发现页焦点轮廓，亦非旧蓝。

### 11.4 写域、契约与 DB 只读核对

- `git status --short -uno` 与 `git diff --stat` 前后一致：25 个已跟踪修改文件、1088 插入 / 495 删除，均为先前包累积基线；本包零文件改动（目标文档位于原本未跟踪的 `specs/012-generative-ui/`，追加后立即核对未产生额外差异）。对照各包基线快照的增量链与任务预期完全吻合：`u02-baseline/status-before.txt` → `status-after.txt` 仅新增 `M web/src/style.css`；→ `U-03/git-status-after.txt` 新增 `browse.css`、`me.css`、`memory-panel.css`；→ `U-04/git-status-final.txt` 新增 `web/admin.html`、`console.css`、`login.css`；→ 本次 `git status --short -uno` 与该终态一致。
- **7 入口 HTML 文件名契约未变**：`web/` 源码与 `web/dist` 均为 `admin.html`、`chat.html`、`console-denied.html`、`console.html`、`index.html`、`login.html`、`me.html`，且 `tests/test_frontend_contract.py` 通过（见 §11.1 命令 3）。
- **`web-classic/` 除 `ARCHIVE.md` 外源码零改动**：`git diff --stat -- web-classic` 仅 `web-classic/ARCHIVE.md | 6 ++++++`，且该文件在 U-02 前基线中已存在。
- **`data/wtt.db` 不存在**：`Test-Path data/wtt.db = False`（命令前后两次核对均为 False）。
- **边界**：零真实模型调用、未调用 `/api/chat` 真实模型接口、未起停服务、未碰 8010 演示服务、未 commit/push/stash、未派生子代理、未覆盖旧日志；未运行全量 pytest，不宣称全量 pytest 全绿。

### 11.5 证据路径

| 内容 | 路径 |
|---|---|
| 本包三条命令日志/元数据、只读核对、残留扫描脚本与结果 | `[U05]\01-pnpm-build.*`、`02-node-test.*`、`03-pytest-contract.*`、`05-readonly-check.txt`、`scan_residual_css.py`、`04-residual-css-scan.txt` |
| U-01 归档声明 | `web-classic/ARCHIVE.md:3-7` |
| U-02 单点 `:root` 与 WCAG | `web/src/style.css:1-16`、`web/src/g4.css:1-10`、`[TMP]\u02-baseline\wcag.log`、`wcag_check.py`、`status-before.txt`、`status-after.txt` |
| U-03 三 CSS 与 WCAG | `[TMP]\U-03\verify_u03.log`、`wcag_tokens.log`、`verify_u03.py`、`wcag_check.py`、`git-status-after.txt` |
| U-04 三文件与 WCAG/旧蓝扫描 | `[TMP]\U-04\wcag-after.txt`、`wcag_check.py`、`residual-blue-scan.txt`、`git-status-final.txt` |

