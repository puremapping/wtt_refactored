# 任务书 US3 — 外部机构智能体接入安全校验与异常降级（T015–T020）

**状态**：待批准后派发
**模块**：M5 双轨地区智能体与机构开发台
**写域（唯一允许修改/新增）**：`app/services/agents.py`、`app/services/agent_runtime.py`、`app/routers/agents.py`、新增 `tests/test_external_agent_hardening.py`
**体量**：M
**依赖**：F0（T003–T004）完成

## 目标

- 外部智能体地址仅允许 `http`/`https` 且 `hostname` 非空；创建非法地址抛 `ValueError`（路由 400）；更新非法地址由 `routers/agents.py` 捕获 `ValueError` 返回 400 结构化错误且不落库；发布准入 `_publish_problems` 报调用地址问题；运行期存量脏地址直接 `degraded=True` 且不调用 opener。
- `ExternalAgent` 响应体上限 `MAX_RESPONSE_BYTES = 1048576`（1 MiB）：超限直接 `degraded=True`，不解析、不透传原文；超时/HTTP 错误/网络错误/解析异常/空响应继续降级不抛出。
- 降级原因文本中不得出现配置的 `auth` 明文（即使 HTTP 错误正文回显也须替换为 `[已脱敏]`）；保持 HTTP 错误正文最多 200 字符截断规则与默认 20 秒超时；保持既有 generic/Dify 正常行为（含 `{"answer": ""}` 退回原文语义）与 Coze “未验证”标签。
- 测试先行：先写 `tests/test_external_agent_hardening.py` 并确认失败，再实现。

## 必读

- `specs/002-core-quality-hardening/spec.md`（US3、FR-007~FR-009）
- `data-model.md` §3（`ExternalAgentEndpoint`、`ExternalAnswer`）
- `contracts/quality-hardening-contracts.md` C3
- `research.md` R3

## 可机检验收判据

- [ ] 测试覆盖：`file://`、`ftp://`、`javascript:`、无主机地址在创建/更新接口返回 400 且不落库；`_publish_problems` 拒绝；运行期脏地址 `degraded=True` 且 opener 未被调用；合法 `HTTP://`/`HTTPS://`、带端口/路径地址通过；
- [ ] 测试覆盖：响应 > 1 MiB 降级且不解析/不透传；HTTP 错误回显 `auth` 明文时原因中不出现该明文；超时/网络错误/空响应/解析异常降级不抛出；
- [ ] `.venv/Scripts/python.exe -m pytest tests/test_external_agent_hardening.py tests/test_agent_runtime.py tests/test_agent_protocols.py tests/test_console_agents.py tests/test_agent_routing.py -o addopts="" -q` 全绿；
- [ ] `git diff --name-only` 仅含本任务写域文件；不改 OpenAPI baseline、既有测试、`wtt_core/`；零真实外部调用。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_external_agent_hardening.py tests/test_agent_runtime.py tests/test_agent_protocols.py tests/test_console_agents.py tests/test_agent_routing.py -o addopts="" -q
git diff --name-only
```

## 回报格式

结论 → 证据路径（新增测试列表与运行摘要、改动文件列表）→ 下一步建议。
