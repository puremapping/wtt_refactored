# PR #16 外部线审查任务书（Issue #9 · 外站地址黑名单与错误体脱敏）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/16 （`feat/issue-9` → `main`，作者 `weige881`）
- **任务书副本**：`specs/003-external-agent-testbench/dispatches/EXT-9.md`
- **CI**：`verify pass`（53s，run 51934514243）
- **文件**：`app/services/agent_runtime.py`（+77/−25）、`tests/test_agent_testbench.py`（+8/−3）、`tests/test_external_agent_hardening.py`（+76/−5）。未改 `tests/test_agent_runtime.py`（白名单内可选），全部在 Issue #9 写域内。PR 自报全量 2004 passed / 0 failed / 0 skipped，node 94 pass。
- **本地基线参考**：当前工作区（`feat/010-auto-extract` 分支）的 `app/services/agent_runtime.py` 与 `tests/test_agent_testbench.py` 均为 PR #6 合并后的版本（本 PR 未动其它部分），reviewer 可直接读取本地这些文件核对上下文。

## Issue #9 验收判据
1. 生产 opener 下私网（10/8、172.16/12、192.168/16）、回环（127/8、::1）与云元数据（169.254.169.254）被拒且外呼次数为 0，返回稳定降级文案。已合并的回环假站用例需迁移为注入 opener 或受控开关，不得放宽生产黑名单迁就测试。
2. 合法公网 http/https 地址行为不变，已合并的接入测试台功能与相关测试不回归。
3. HTTPError 错误正文读取有字节上限与截断，鉴权头、Bearer 字符串及配置片段不出现在降级文案或日志。
4. 全部测试离线，零真实外网、模型、密钥，`data/wtt.db` 测试前后不存在或字节不变。OpenAPI baseline 不变。

## 实现要点（diff 摘要，请逐项审查逻辑正确性）
1. 新增 `_public_ip(address)`（IPv6 v4-mapped 先解包，`ip.is_global and not is_multicast and not is_reserved`）与 `_allowed_host(host)`（拒 localhost/.localhost/% 区域标识；字面 IP 直接 `_public_ip`；域名在保存/校验时不解析 DNS、只要求非冒号），`is_valid_endpoint` 增加 `_allowed_host(parsed.hostname)`。
2. 新增 `_connect_public(host, port, timeout)`：`socket.getaddrinfo` 后要求**所有**解析结果都是 `_public_ip`，再直连已检查 sockaddr（防 DNS rebinding/TOCTOU），失败关闭 socket。
3. `_default_opener` 重写：不用 urllib/proxy，改为 `http.client.HTTPConnection` 或 `HTTPSConnection`，手动把 `_connect_public` 得到的 socket（https 经 `ssl.create_default_context().wrap_socket(sock, server_hostname=host)`）赋给 `conn.sock` 后 `conn.request("POST", target, ...)`；非 2xx 抛 `HTTPError(url, status, ..., {}, None)`；读 `MAX_RESPONSE_BYTES + 1` 字节。保留 Host/TLS SNI/证书校验域名。
4. `answer()` 脱敏：`HTTPError` 只读 `MAX_ERROR_BYTES=512`（`suppress` + `closing`）后返回 `外部智能体返回 {code}：[已脱敏]`；其它异常返回 `外部智能体调用失败：[已脱敏]`；解析异常返回 `解析外部返回失败：[已脱敏]`。`probe()` 捕获 `_BlockedAddress` 返回 `invalid_endpoint`。
5. `test_agent_testbench.py` 的回环假站用例改为注入 `monkeypatch.setattr(agent_runtime, "_connect_public", connect_fixture)` 连真实回环临时 server（保留 HTTP 编码/协议/鉴权/302 不跟随断言）。
6. `test_external_agent_hardening.py` 调整：把 `http://127.0.0.1:9000/chat` 从 GOOD_ENDPOINTS 移到 BAD_ENDPOINTS、替换为 `8.8.8.8`，改旧「200 字符正文保留」断言为 `[已脱敏]`，新增字面 IP 不解析不连接、混合 DNS 拒绝、HTTPS SNI 与证书校验、错误体 512 字节限读不回显测试。

## 重点审查问题（必须给出明确判断）
- **手动赋 `conn.sock` 的隐患**：`http.client` 在非 200 响应、`Connection: keep-alive`、异常断开、`conn.request` 内部状态（`conn.state`/`self.sock` 生命周期）下是否有泄漏或行为偏差；`HTTPError(url, ..., None)` 在 `answer()` 中 `e.read(512)`/`e.close()` 是否安全（`suppress(Exception)` 与 `closing` 组合顺序是否正确）。
- **校验阶段即拒字面私网 IP**：`is_valid_endpoint` 不仅用于生产 opener，还用于 `agents.py` 的创建/更新/发布校验与列表展示。Issue #9 判据 1 写的是「生产 opener 下…被拒」，判据 2 写「合法公网行为不变」；003 原规格假设写「是否禁止私网/回环属后续安全专项」。请判断把字面私网 IP 在保存/校验阶段一并禁掉是否属于可接受的安全收紧（作者已同步改 2 处旧测试断言），还是超判据改动。
- **代理/重定向/TLS**：是否确实不走 `HTTPS_PROXY` 环境代理、不跟随跳转、TLS 证书域名仍按原 host 校验；IPv6 字面量（如 `[::ffff:8.8.8.8]`）在 `http.client` Host header 中的行为是否有明显问题。
- **测试迁移**：回环测试用例改为 monkeypatch `_connect_public` 后是否仍有效覆盖真实 HTTP 传输（而非绕过了全部真实 socket 调用导致覆盖下降）。
- **错误文案变化**：`answer()` 对所有网络错误/HTTP 错误均返回 `[已脱敏]`，是否破坏判据 1「返回稳定降级文案」与既有其他测试（PR 报 CI pass，本地 2004 passed）。

## 回报格式
结论（通过 / 打回 + 逐条判据 + 上述重点问题的明确结论）→ 证据路径（文件:行号）→ 下一步建议（是否可 approve/merge）。
