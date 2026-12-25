# Dispatch D20：T022 安全/配额/合规审计测试（`tests/test_web_search_safety.py`）（US3）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T022
- **前置**：US1/US2/US4 实现已完成（D05–D19）；审计应直接绿，若失败回报失败点（不自行改实现，由 orchestrator 退回对应实现包返工）。
- **目标**：只写 `tests/test_web_search_safety.py`，跨切面机检无 Key 零网络、密钥零泄漏、限流 429、失败不缓存/重试≤1、预算、输入边界、离线隔离。

## 必读（只读）

- `specs/008-source-search/data-model.md` §1、§5.1/§5.2、§7 错误码、§10.2 G1–G7
- `specs/008-source-search/contracts/evidence-search-contracts.md` K3、K4、K7、K8
- `tests/test_web_search.py`、`tests/test_web_search_api.py`、`tests/test_web_search_chat_tool.py`（复用假 provider / TestClient / tmp_db / 假时钟写法）
- `app/core/ratelimit.py`、`app/routers/evidence.py`（限流器重置方式）

## 写域（只允许新建 1 个文件）

- `tests/test_web_search_safety.py`

禁止改 `app/` 或既有测试；假 Key 只用纯文本假串（如 `tvly-SAFETY-FAKE-KEY-9`，**非真实 Key**）；不读/打印 `.env`；不 `git add/commit/push`；零真实网络/LLM；`data/wtt.db` 不得出现。

## 测试内容

1. **无 Key 零网络**：`config.TAVILY_API_KEY=""` → `GET /api/evidence/search?q=测试` 200 降级 `not_configured` 且 provider/httpx 调用计数 0；`/api/chat` 不向 LLM 提供 `web_search` 工具且不调上游。
2. **密钥零泄漏**：monkeypatch 假 Key 跑成功/超时/429/500/畸形 JSON/无 Key 各路径，收集响应 JSON 文本、异常 repr、caplog 记录，断言均不含该假 Key 串。
3. **限流 429**：monkeypatch `WEB_SEARCH_RATE_ANON_PER_MIN=1`（重置限流器）→ 连续两次 `GET /api/evidence/search` 第 2 次 429；`POST /api/evidence/online-import` 同样受控。
4. **失败不缓存 + 重试 ≤1**：mock provider 第一次失败后同查询再请求会重新调上游；超时场景 provider 调用次数 ≤2；401 场景 ==1。
5. **预算**：对话每会话 3 次 / 登录用户每日 20 次生效；超限 provider 计数不增。
6. **输入边界**：`q` 201 字、`max_results=11`、`citations` 11 条、URL 超 500 字 → 均 400 且零上游调用（搜索类）/零写库（保存类）。
7. **离线隔离**：`data/wtt.db` 全程不存在；`attractions`/`cities` 不被写；临时库若有 `events` 表行数不变。

## 验收判据

- `pytest tests/test_web_search_safety.py -o addopts="" -q` 全绿；若某条失败，原样回报失败测试名与错误摘要，**不改实现**。
- 只新增 1 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_safety.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单测试文件。

## 回报格式

结论（passed/failed 列表） → 证据路径 → 下一步建议（失败则指明应退回哪个实现包）。禁止只读一句就结束。
