# Dispatch D13：T014 优先级预览服务函数与 `GET /api/evidence/priorities`（US2）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T014
- **前置**：D07（`source_feedback.py` 底座）、D12（`evidence.py` 公开 `select_prompt_citations_for_group` 等）完成。
- **目标**：在 `source_feedback.py` 末尾追加 `sort_citations_by_weight` 与 `annotate_priority_groups`，在 `routers/evidence.py` 末尾追加 `GET /api/evidence/priorities`；使 `tests/test_source_feedback_prompt.py` 与 `test_source_feedback.py` 全绿。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §4.2、§5（`priorities` 行）；contracts K4、K5
- `tests/test_source_feedback_prompt.py` 的 `test_prio_api_*`（按测试断言对齐）
- `app/services/source_feedback.py`（现有 `compute_weight`/`preference_label`/`source_key_for`/`get_subject_feedback_rows`）、`app/routers/evidence.py`（现有 US1 反馈路由的 `_resolve_feedback_subject`/匿名头处理模式与 007 `list_evidence` 的参数校验写法）

## 写域（只允许 2 个文件）

1. `app/services/source_feedback.py`（**仅末尾追加**函数，不改已有 US1 函数）
2. `app/routers/evidence.py`（**仅末尾追加** `GET /api/evidence/priorities` 路由；不改已有路由）

禁止改测试/`evidence.py`/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得被创建或修改。

## 实现要点

- `sort_citations_by_weight(citations: list[dict], weight_of) -> list[dict]`：
  - `weight_of` 若是 callable → `w = float(weight_of(c))`（异常回 1.0）；若是 dict → `w = float(weight_of.get(c.get("evidence_id"), weight_of.get(str(c.get("evidence_id")), 1.0)))`（异常回 1.0）。
  - 用 `sorted(enumerate(citations), key=lambda p: (-w_of(p[1]), p[0]))` 生成新列表返回（不修改入参，长度与入参完全相等）。
- `annotate_priority_groups(groups: list[dict], feedback_rows: list[dict], *, now=None) -> list[dict]`：
  - `from app.services import evidence as evidence_svc`（模块顶部或函数内公开导入）；
  - 对每个 group：浅拷贝 `g_out = dict(group)`；`citations = group.get("citations") or []`；为每个 citation 计算其 `source_key = source_key_for(c.get("source_url"), c.get("source_kind"), c.get("source_name"))` → `rows_for_src = [r for r in feedback_rows if r.get("source_key") == source_key]` → `factor = compute_weight(rows_for_src, c.get("dimension", "*"), now=now)`（`now` 为 None 时传 `datetime.now()` 或让 compute_weight 内部处理）；建立 `wmap[c["evidence_id"]] = factor`。
  - `priority_citations`：用 `sort_citations_by_weight(citations, wmap)` 排序，然后对每个 item 浅拷贝并加 `preference_weight: float(factor)` 与 `preference_label: preference_label(factor)`。
  - `prompt_citation_ids`：`[c["evidence_id"] for c in evidence_svc.select_prompt_citations_for_group(group, weights=wmap)]`（与模型喂料选入完全一致）。
  - `g_out["priority_citations"] = ...`；`g_out["prompt_citation_ids"] = ...`；原 `citations` 等所有键原样保留；返回列表。
- `GET /api/evidence/priorities`（追加在 `routers/evidence.py` 末尾）：
  - 签名参数 `city: str = "", name: str = "", dimension: str = "", limit: str = "50", include_prompt: str = "0"`，依赖 `Depends(current_user_optional)` 与 `Request` 取 header（或统一在函数参数放 `request: Request` 在最前）。
  - 校验（失败 400 `HTTPException(status_code=400, detail=...)`）：`dimension.strip()` 非空时必须在 `evidence_svc.DIMENSIONS`；`limit.strip()` 匹配 `r"-?\d+"` 且转 int 在 1–200；`include_prompt.strip()` 在 `{"0","1"}`。
  - 主体：登录 `user["id"]` → `get_subject_feedback_rows("user", str(user["id"]))`；匿名 header 合法 → `get_subject_feedback_rows("anon", anon_id)`；匿名 header 缺失/非法 → `feedback_rows=[]`（空匿名主体）。
  - `cross = evidence_svc.build_cross_checks(city=city_s or None, name=name_s or None, dimension=dim_s or None, limit=lim)`；`groups = annotate_priority_groups(cross["groups"], feedback_rows)`。
  - `prompt_text`：若 `include_prompt.strip()=="1"` 且 `city.strip()` 非空：算 `weights_map`（对 `city.strip()` 下该主体相关 citation 的 factor map——简单做法：遍历 groups 中各 `priority_citations` 的 `(evidence_id, preference_weight)` 收集成 dict）→ `evidence_svc.build_prompt_evidence_text(city.strip(), limit=lim, weights=weights_map)`；否则 `""`。
  - 返回 `{"ok": True, "filters": cross["filters"], "groups": groups, "prompt_text": prompt_text}`——**注意**：K5 规定 `prompt_text` 只在 `include_prompt=1` 时附加。为严格遵循契约同时满足测试对「无 `include_prompt=1` 时键集合不含 `prompt_text`」的断言（若测试有），**冻结**：`include_prompt=="1"` 时返回 dict 加 `"prompt_text"` 键；`include_prompt=="0"` 时**不**加 `"prompt_text"` 键（即 `{"ok": True, "filters": cross["filters"], "groups": groups}`，需要时加）。这样与 contracts K5「`include_prompt=1` 时额外含 `prompt_text`」完全一致。若测试对此有不同断言，在回报说明并按 contracts 处理。
- 本路由为 GET 只读，**不加写限流**（不被写限流误伤）。

## 可机检验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_source_feedback_prompt.py tests/test_source_feedback.py -o addopts="" -q` 全绿。
- 只改上述 2 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_prompt.py tests/test_source_feedback.py -o addopts="" -q
```

## 体量估计

约 12 分钟：两文件各追加一段 + 一条 pytest 链。

## 回报格式

结论（passed 数） → 证据路径 → 下一步建议。禁止只读一句就结束。
