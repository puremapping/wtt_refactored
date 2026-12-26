# 003 机构外站智能体接入测试台 · 验证证据

## 归档基线

[Issue #12](https://github.com/puremapping/wtt_refactored/issues/12) 基于上游 `main` 的 [8bbb9b4](https://github.com/puremapping/wtt_refactored/commit/8bbb9b464ef813498d371df49600a29bc12c3e36)。本次只读核对提交差异、已有测试输出和 Actions 日志，未在本地重新安装依赖、构建或运行测试。下列两组结果对应不同版本，不能相加。

### 最新基线的集成验证

[PR #5 的 verify 日志](https://github.com/puremapping/wtt_refactored/actions/runs/51923734404/job/160536828583) 显示，检出的是将 `366dd9e` 合入已含测试台的 `6826ef0` 得到的临时合并提交 `ddba45f`。以 `6826ef0` 为共同起点核对，临时合并提交与最终压缩提交 `8bbb9b4` 的 49 个文件逐项补丁一致。此处引用合并前的集成运行，未将其记作合并后另一次运行。

| 项目 | 日志结果 |
| --- | --- |
| [verify 51923734404](https://github.com/puremapping/wtt_refactored/actions/runs/51923734404) | **success**，构建、Python、Node 步骤均成功 |
| `uv run pytest tests/ products/miniapp/mvp/tests/` | 1983 passed，0 failed，0 skipped，3 warnings，79.54 秒 |
| `node --test web/tests/*.test.js` | 94 pass，0 fail，0 skipped |
| 在 `web` 内执行 `pnpm install --frozen-lockfile` 及 `pnpm build` | 成功，Vite 5.4.21 用时 349 ms，生成 7 个 HTML 入口 |

入口为 `admin.html`、`chat.html`、`console.html`、`console-denied.html`、`index.html`、`login.html` 和 `me.html`。全量 pytest 包含 OpenAPI 和前端契约，CI 未单列两文件小计。下方的 14 项来自实现阶段的独立运行。

### PR #6 修订版的本地验证

来源为 [PR #6](https://github.com/puremapping/wtt_refactored/pull/6) 最终提交 [a025468](https://github.com/puremapping/wtt_refactored/pull/6/commits/a025468a42a56bf63b5eaa07620a2206d848ecac) 的本地执行记录。按[复核意见](https://github.com/puremapping/wtt_refactored/pull/6#issuecomment-8088211682)为两个既有用例补齐发布前离线试调，保留原断言，并增加未知结果码回归。以下为修订后结果。

| 本地验证范围 | 结果 |
| --- | --- |
| `python -m pytest tests/ products/miniapp/mvp/tests/ -o addopts= -q` | 1839 passed，0 failed，0 skipped，1 warning，265.87 秒 |
| `tests/test_agent_testbench.py` | 42 passed，0 failed，0 skipped |
| `tests/test_openapi_contract.py` 与 `tests/test_frontend_contract.py` | 合计 14 passed，0 failed，0 skipped |
| `node --test web/tests/*.test.js` | 79 pass，0 fail，0 skipped，含测试台 7 项 |
| `pnpm --dir web install --frozen-lockfile`、`pnpm --dir web build` | 成功，7 个 HTML 入口 |
| [verify 51919920723](https://github.com/puremapping/wtt_refactored/actions/runs/51919920723/job/160524507363) | **success**，CI 同样通过 1839 项 Python 和 79 项 Node 测试 |

本地全量测试使用干净临时检出 `[LOCAL_TMP]`，其中无 `.env` 和 `data/wtt.db`。测试台通过回环 HTTP 假站、注入传输与模拟表单响应离线验证，未请求真实外站、模型或配额。原工作区 `data/wtt.db` 的 SHA-256 在验证前后相同。Coze 只验证了协议样例，尚无真实服务接入结论。

## 差异核对

- 实现阶段 `git diff --stat 444684e..a025468` 为 14 个文件，新增 1322 行、删除 111 行。该范围内 OpenAPI 基线只增 `POST /api/agents/test`，没有删除或替换已有接口。修订已通过[第二轮复核](https://github.com/puremapping/wtt_refactored/pull/6#pullrequestreview-6513322948)。
- 归档范围仅含本目录的 [plan.md](plan.md)、[tasks.md](tasks.md) 和本文件，不改实现、测试、OpenAPI 基线或 CI 配置。
