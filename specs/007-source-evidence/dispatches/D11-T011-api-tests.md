# Dispatch D11：T011 `GET /api/evidence` API 测试先行（US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T011
- **前置**：D06 `evidence.py` 导入函数已可用；router 与 `main.py` 尚未接入 `evidence`。
- **目标**：编写 `tests/test_evidence_api.py`，验证只读端点过滤/分页/400/隔离/公开契约不变；当前预期失败。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K4/K5）
- `specs/007-source-evidence/data-model.md`（§6.3 `CrossCheckResponse`、§7 HTTP 契约）
- `tests/test_session_known_info_api.py` 或 `tests/test_openapi_contract.py`（TestClient 用法参考，不改它们）
- `app/core/db.py`（临时库 `init_db`）

## 写域（只允许新建 1 个文件）

- `tests/test_evidence_api.py`

禁止改 `app/main.py`、router、`evidence.py` 或其他文件；禁止写 `assert not hasattr`；不 `git add/commit/push`、零网络/LLM（TestClient 只打本进程内 ASGI，不对外发网络）。

## 测试要求（≥ 8 个测试函数）

- 使用 `from app.main import app` + `from fastapi.testclient import TestClient`（现有模块可导入），配 `tmp_db` 先用 `app.services.evidence.import_evidence_batch` 导入合成证据（注意：`TestClient(app)` 若触发 `lifespan` 的 `init_db()` 会读 monkeypatch 后的 `app.core.db.DB_PATH`——参考项目既有 API 测试写法，如 `test_openapi_contract.py` 或 `test_session_corrections_api.py` 怎么起 TestClient；建议用 `with TestClient(app) as client:` 或普通 `TestClient(app)` 均可，只要断言正确且测试间临时库互不干扰）。helper 造两城（「成都」「北京」）各有同名「人民公园」且多维度（`ticket_free`、`level`、`experience`）证据（每城 ≥2 个不同对象名便于测 limit）。
- 用例：
  1. 路由存在且 200：`client.get("/api/evidence")` 当前应返回非 200（未接线时 404 → 断言 `resp.status_code == 200` 失败，属预期 TDD 红灯）。接线后断言 200 且 body 含 `ok/filters/total_groups/groups` 四键、`ok is True`。
  2. 按 `city` 过滤：`?city=成都` → 所有 `group["city"]=="成都"`，不含「北京」同名对象组；`?city=成都&name=人民公园` → 只回该 `(city,name)` 维度组。
  3. `dimension` 过滤：`?dimension=ticket_free` → 所有 `group["dimension"]=="ticket_free"`。
  4. `limit` 截取与 `total_groups`：`?limit=1`（库内准备 ≥3 个不同维度组）→ `len(groups)==1`、`total_groups >= 3`。
  5. 非法 `dimension` 400：`?dimension=bad_dim` → `status_code == 400` 且响应 JSON 有 `detail`。
  6. 非法/越界 `limit` 400：分别 `limit=0`、`limit=-1`、`limit=201`、`limit=abc` → 全部 `status_code == 400`（注意默认应**不是** 422——契约要求 400，测试明确断言 400）。
  7. 匿名可读与只读：不传 cookie/登录态请求返回 200；请求前后临时库 `evidence_records` 行数不变（只读不写）。
  8. 隔离与边界：导入证据后 `cities.city_names()` 与导入前一致（不扩城市支持范围）；跨城同名证据不串在 `citations`（核对 `city` 过滤组内 `citations` 与库内该城记录一致）。
  9. 既有公开契约未改：`app.openapi()["paths"]["/api/chat"]["post"]` 存在；若读 baseline 对比 `paths` 中除 `/api/evidence` 外的 key 集合与 `openapi-baseline.json` 的 paths key 集合完全一致（用 `json.load` 读 `tests/baseline/openapi-baseline.json` 比较集合——这条在 T017 baseline 更新后通过，当前未加 `/api/evidence` 时也成立）。

## 可机检验收判据

- `pytest --collect-only` 收集成功（≥8 项，无 collection error）。
- 当前运行多数用例失败（`failed ≥ 6`），失败原因为 `/api/evidence` 返回 404；不改其他文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_api.py -o addopts="" -q
```

## 体量估计

约 8 分钟：单测试文件 + 1 条 pytest 命令；与并行 D10（交叉验证测试）、D09（CLI）写域互斥。

## 回报格式

结论（收集数与预期失败数） → 证据路径（测试文件 + pytest 输出） → 下一步建议。
