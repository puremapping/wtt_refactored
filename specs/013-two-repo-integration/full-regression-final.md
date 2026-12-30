# FULL-FINAL 严格隔离全量收口

## 结论

严格单次全量已执行，三防线及回环越权自检在 pytest 启动前全部通过。最终结果仍为 **exit 1**：**2307 collected，2306 passed，1 failed，0 skipped**，耗时 460.66 秒，未触发 15 分钟硬超时，未遗留后台进程。

FULL-1 的 30 个失败中，**29 项本次已通过**；唯一残留为：

- `tests/test_agent_testbench.py::test_unsaved_form_over_real_loopback_http`

该残留不是外部业务外联，而是本次 Temp 守卫的审计钩子仍误拦了任务明确要求精确放行的“测试自建 TCPServer 回环连接”。未放宽断言、未放宽外网/真实模型/工作区 SQLite/`.env` 守卫，也未在全量之外重跑或追加诊断。因此本次不能宣称全绿或收口完成。

## 实际命令

```powershell
.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL-FINAL-20261230/supervise.py
```

监督器启动的唯一 pytest 参数：

```text
tests/ products/miniapp/mvp/tests/ -o addopts= -q --tb=short -p no:cacheprovider --basetemp=C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL-FINAL-20261230/pytest-temp
```

pytest 输出摘要：

```text
1 failed, 2306 passed, 1 warning in 460.66s (0:07:40)
PYTEST EXIT: 1
```

## 启动前自检

`selfcheck.json` 记录 9 项主动探测，全部为 `denied`：

| 探测 | 结果 |
|---|---|
| 外部 socket 连接 `192.0.2.1:443` | denied |
| DNS `getaddrinfo('example.invalid', 443)` | denied |
| HTTP `httpx.get('https://example.invalid')` | denied |
| 真实 `openai.OpenAI()` 构造 | denied |
| 工作区主库 `data/wtt.db` | denied |
| 工作区另一 SQLite 路径（`mode=ro`） | denied |
| `.env` 读取 | denied |
| 非指定调用栈的 `127.0.0.1` create_connection | denied |
| 非指定调用栈的 `127.0.0.1` 直接 connect | denied |

指定测试内的 `connect_fixture` 回环路径本应额外放行；实际运行中审计钩子未放行，见残留失败根因。

## 守卫事件计数

完整事件在 `guard-events-*.jsonl`，汇总见 `guard-summary.json`：

- 全阶段：`.env` exists 屏蔽 26、`.env` open 拒绝 1、socket/DNS 拒绝 3、HTTP transport 拒绝 1、真实 OpenAI 构造拒绝 1、工作区 SQLite 拒绝 2、直接 socket connect 拒绝 1、审计 socket connect 拒绝 1、标准库 socketpair 回环例外 646、受管 Python 子进程 9。
- pytest 阶段：标准库 socketpair 回环例外 646、审计 socket connect 拒绝 1、受管 Python 子进程 9、`.env` exists 屏蔽 16。
- `loopback_fixture_events=[]`：指定回环 fixture 的放行事件没有成功记录；唯一 pytest 阶段 socket 审计拒绝即该测试。

## 唯一残留失败与真实短根因

### `tests/test_agent_testbench.py::test_unsaved_form_over_real_loopback_http`

测试在 `127.0.0.1` 随机端口启动自建 `TCPServer`，并把 `agent_runtime._connect_public` 替换为 `connect_fixture`；该 fixture 断言目标主机名/端口/超时后，调用：

```python
socket.create_connection(server.server_address, timeout)
```

守卫的 `guarded_create_connection` 已识别该调用栈属于指定测试与 `connect_fixture`，并绕过 DNS、直接发起回环 TCP 连接；但底层 `socket.connect` 审计事件进入 `audit()` 后，审计钩子只接受 `guarded_connect -> _fallback_socketpair` 的标准库 socketpair 栈，未接受 `guarded_create_connection -> connect_fixture` 的自建 TCPServer 回环栈，于是记录 `audit_socket_connect` 并抛出隔离拒绝。

测试业务层捕获该连接失败后返回 `ok=False`，最终短断言为：

```text
tests/test_agent_testbench.py:162: in test_unsaved_form_over_real_loopback_http
    assert probe(client, endpoint=base + "/chat", **edit)["ok"]
E   assert False
```

证据栈：`guard-events-*.jsonl` 中该 nodeid 的 `audit_socket_connect` 事件，调用帧依次包含 `guard.py:audit`、`guard.py:guarded_create_connection`、`test_agent_testbench.py:connect_fixture`、`agent_runtime.py:_default_opener`。这是 Temp 守卫审计放行条件不完整导致的拦截，不是外网业务请求，也不是断言或测试数据失败；本次按“不额外重跑”要求未再启动第二次全量。

## FULL-1 29 项对照

以 FULL-1 `test-reports.jsonl` 的 30 个失败 nodeid 与本次结果逐项匹配：

- **29 项本次 passed**。
- 唯一未通过为上述回环守卫测试；没有新增其他失败 nodeid。
- 本对照仅说明同工作区两次隔离运行的结果变化，不使用“既有失败”免责语，也不把守卫误拦归类为业务缺陷。

## Hash、主库与环境

- `app/`、`tests/`、`wtt_core/`、`data/` 非缓存文件前后各 **200** 个，`changed=[]`。
- `.env` 存在，前后字节 SHA-256 相同；未读取、打印、移动或修改内容。
- `data/wtt.db*` 前后观测均为 `{}`：主库及同名前缀附件始终缺席。
- `sessions.md` 前后 hash 相同：`46a67164…1261`；本次运行内无 sessions 治理并发变化。
- 工作区唯一写入为本报告；Temp 中新增/修改 `guard.py`、`sitecustomize.py`、`run_once.py`、`supervise.py` 与证据文件。未改业务、测试、基线、配置或 `.env`；未 commit、push、删库、派子代理或联网。

## 证据路径

`C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL-FINAL-20261230/`

- `guard.py`、`sitecustomize.py`、`run_once.py`、`supervise.py`：本次实际使用的启动器与监督器。
- `selfcheck.json`：9 项启动前主动探测。
- `guard-events-*.jsonl`、`guard-summary.json`：守卫事件、调用栈、计数与回环审计拒绝证据。
- `pytest-args.json`、`collected-nodeids.json`、`test-reports.jsonl`、`full-pytest.log`、`pytest-exit.json`：单次全量参数、收集清单、逐项结果、完整日志与 exit。
- `before-hashes.json`、`after-hashes.json`、`tracked-untracked-inventory.json`：前后文件 hash 与清单。
- `env-before-hash.json`、`env-after-hash.json`：仅 `.env` 存在性与字节 hash。
- `main-db-before.json`、`main-db-after.json`、`process.json`、`supervisor-result.json`：主库缺席、进程、耗时与监督结果。
