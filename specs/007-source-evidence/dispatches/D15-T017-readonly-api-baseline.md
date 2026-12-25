# Dispatch D15：T017 只读 `GET /api/evidence` 路由、main 接线与 OpenAPI baseline

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T017
- **前置**：D12 `build_cross_checks` 已实现并绿（`evidence.py` 由本任务只读调用，**不改它**）。
- **目标**：新增薄只读 router，additive 注册进 `main.py`，使 OpenAPI baseline 只多出 `/api/evidence` 一条路径，`test_evidence_api.py` 与既有契约测试全绿。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K5）
- `tests/test_evidence_api.py`（按其断言实现）
- `app/main.py`、`app/routers/session_profile.py`（薄 router 风格参考，不改它）
- `app/services/evidence.py`（`DIMENSIONS` 常量与 `build_cross_checks` 签名）

## 写域（只允许修改/新建以下 3 个文件）

1. `app/routers/evidence.py`（新建）
2. `app/main.py`（仅两处 additive：import 的 tuple 中加 `evidence`；`for r in (...)` 元组中加 `evidence.router`）
3. `tests/baseline/openapi-baseline.json`（**只允许新增 `/api/evidence` 节点**，其余字节/结构不动）

禁止改测试、`evidence.py` 或其他文件；不 `git add/commit/push`；零网络/LLM。

## Router 实现要求

- `router = APIRouter(tags=["evidence"])`，`@router.get("/api/evidence")`。
- 签名参数全部用 str 接收：`async def list_evidence(city: str = "", name: str = "", dimension: str = "", limit: str = "50"):`（或 `Query(default="")`，但类型必须 `str` 以便自己控制 400 而非 FastAPI 422）。
- 处理：
  - `city_s = city.strip() or None`、`name_s = name.strip() or None`、`dim_s = dimension.strip() or None`。
  - `dim_s` 非 None 且不在 `evidence_svc.DIMENSIONS` → 返回 `JSONResponse({"detail": f"不支持的事实维度: {dim_s}"}, status_code=400)`（或 `raise HTTPException(status_code=400, detail=...)`，确保 body 含 `detail` 且状态码 400）。
  - `limit`：`lim_str = limit.strip()`，尝试 `int(lim_str)`（注意 `int("1_0")` Python 允许下划线解析——若要严格只数字可加 `.isdigit()` 判断；要求非纯数字或越界都 400，推荐 `if not lim_str.lstrip('-').isdigit()` 拒掉 `'abc'`/`'1.5'`/`'1_0'`）；`int` 值 `<1` 或 `>200` → 400。`limit=+5` 等非数字格式若拒掉返回 400 也合规。
  - 调用 `evidence_svc.build_cross_checks(city=city_s, name=name_s, dimension=dim_s, limit=lim)` 直接返回 dict（FastAPI 自动转 JSON）。
- 只读：不 import LLM、不写库、不写 events、不用 `connect()` 之外任何写操作（只调 `build_cross_checks`）。

## OpenAPI baseline 更新方法（确保零意外 diff）

推荐用 `.venv/Scripts/python.exe` 脚本：**不要**直接全量重排整个 baseline 文件（若原文件格式非标准 indent 会造成全文件 diff）。先读 `tests/baseline/openapi-baseline.json` 看格式（indent/键顺序），然后用 python 读取当前 JSON dict，从 `app.main.app.openapi()["paths"]["/api/evidence"]` 取新生成的节点插入 `baseline["paths"]["/api/evidence"]`，再按**原文件相同的序列化格式**（先检查原文件末尾换行与 indent，如 `json.dumps(..., ensure_ascii=False, indent=2)`）写回；写完后用 python 对比「改前备份的 JSON dict」与「新 JSON dict」：**递归断言除 `paths["/api/evidence"]` 新增外其他所有 key 与值深度相等**（把对比脚本断言放进验证步骤，若发现其他路径或 components schema 有非预期差异立即修正——正常 `build_cross_checks` 返回 plain dict 不会影响其他 schema）。同时运行 `test_openapi_contract.py` 验证实质一致（注意该测试比较逻辑可能忽略字典 key 顺序，直接跑测试通过即可）。

## 可机检验收判据

- `tests/test_evidence_api.py` 与 `tests/test_openapi_contract.py` 全部通过（0 failed）。
- `git diff --stat -- tests/baseline/openapi-baseline.json` 仅为小范围新增（无大规模删除）；python 深度对比证明 `paths` 除 `/api/evidence` 外无差异、components 无差异。
- `app/main.py` diff 仅两行级 additive（import 名与 router 列表项）。
- 仓库 `data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_api.py tests/test_openapi_contract.py -o addopts="" -q
git diff -- tests/baseline/openapi-baseline.json
git diff -- app/main.py
```

## 体量估计

约 12 分钟：薄 router + main 两行 + baseline 单节点插入与深度 diff 核对 + 一条 pytest 命令链。

## 回报格式

结论（passed 数与 baseline 深度对比结果） → 证据路径（3 文件路径 + pytest 输出 + baseline diff 摘要） → 下一步建议。
