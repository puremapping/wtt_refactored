# Dispatch D09：T011 `web_search.online_import` 服务（US2）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T011
- **前置**：R1 通过（US1 底座已验收）；D06 测试已先行红灯。
- **目标**：在 `app/services/web_search.py` 末尾追加 `online_import(city, name, citations) -> dict` 及私有校验/映射辅助，使 `pytest tests/test_web_search_api.py -k service_online_import` 全绿。

## 必读（只读）

- `specs/008-source-search/data-model.md` §6（`OnlineImportRequest.*`/`OnlineImportResult.*` 错误码）、§9（Evidence 映射）
- `specs/008-source-search/contracts/evidence-search-contracts.md` K5
- `tests/test_web_search_api.py` 的 `test_service_online_import_*`（对齐签名/错误码/字段）
- `app/services/evidence.py`：`DIMENSIONS`、`import_evidence_batch`、`validate_evidence_batch` 只读复用（不改 evidence 模块）

## 写域（只允许 1 个文件）

- `app/services/web_search.py`（末尾追加；不改 US1 已有函数行为）

禁止改测试/evidence/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现（测试用 tmp_db）。

## 实现要点

- 校验 6 个输入键（city/name/citations 必填，citations 1–10 条；每条：title/url/snippet/published_date/credibility 等按 K5/data-model §6）；非法项收集进 `errors`（固定 code，如 `empty_city`/`empty_name`/`too_many_citations`/`invalid_url`/`invalid_time`/`too_long`，以测试断言为准）；校验失败返回 `ok=False` 且不写库。
- 忽略客户端传入的 `credibility`/`rule_matches`/`dimension`/`value`，服务端重算 `credibility_for` / `extract_rule_matches`。
- 每条 citation：若规则命中则生成 evidence item（`source_kind="web"`、`is_demo=False`、`evidence_type="objective"`、`source_name` 兜底、`source_url`、`source_ref=""`、`summary` 截断 200、`evidence_time/time_basis`：有 published_date → `published` 用 published_date，否则 `collected` 用当前日期、`credibility` 重算）；未命中规则计 `skipped_unmatched` 不入库。
- 调 `evidence.import_evidence_batch` 原子 upsert；返回 7 键 `ok/count/inserted/updated/unchanged/skipped_unmatched/errors`，`count == inserted+updated+unchanged`。
- 不写 `cities`/`attractions`/`events` 等表。

## 验收判据

- `pytest tests/test_web_search_api.py -k service_online_import -o addopts="" -q` 全绿。
- `pytest tests/test_web_search.py tests/test_evidence_model.py -o addopts="" -q` 仍全绿（无回归）。
- `data/wtt.db` 不存在；只改 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_api.py -k service_online_import -o addopts="" -q
```

## 体量估计

约 10 分钟：单服务追加 + 定向 pytest。

## 回报格式

结论 → 证据路径 → 下一步建议。禁止只读一句就结束。
