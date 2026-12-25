# Dispatch D03：T005 `SOURCE_KINDS` 追加 `web`「在线检索」

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T005（与 W1 其他包写域互斥）
- **目标**：在 `app/services/evidence.py` 的 `SOURCE_KINDS` additive 加一项 `"web": "在线检索"`（仅此 1 行）。

## 必读输入（只读）

- `app/services/evidence.py` 中 `SOURCE_KINDS` 定义（约文件前部常量区）
- `specs/008-source-search/data-model.md` §9 Evidence 映射、contracts K5/K7
- `tests/test_evidence_model.py:318` 非法枚举样例用 `weird_kind`（不受影响）

## 写域（只允许修改 1 个文件，且仅 1 行）

- `app/services/evidence.py`：仅 `SOURCE_KINDS` dict 增加 `"web": "在线检索"`；不改校验/导入/查询/交叉验证/喂料任何函数，不改 `ERROR_CODES`/`DIMENSIONS` 等其他常量。

禁止改测试或其他文件；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 可机检验收判据

- `tests/test_evidence_model.py` 原样全绿（57 passed）；可另用 python 断言 `"web" in evidence.SOURCE_KINDS` 且 `SOURCE_KINDS["web"]=="在线检索"`，且 `validate_evidence_batch` 对 `source_kind="web", is_demo=False` 合法、`source_kind="web", is_demo=True` 报 `inconsistent_demo_flag`。
- `git diff -- app/services/evidence.py` 仅 1 行新增。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py -o addopts="" -q
.venv/Scripts/python.exe -c "from app.services import evidence as ev; assert ev.SOURCE_KINDS.get('web')=='在线检索'; it={'city':'成都','name':'宽窄巷子','dimension':'ticket_free','evidence_type':'objective','value':'free','summary':'免费开放','source_kind':'web','source_name':'example.gov.cn','source_url':'https://example.gov.cn/a','source_ref':'','evidence_time':'2026-12-25','time_basis':'collected','credibility':'high','is_demo':False}; r=ev.validate_evidence_batch({'version':'1.0','items':[it]}); assert r['ok'] is True, r; it2=dict(it, is_demo=True); r2=ev.validate_evidence_batch({'version':'1.0','items':[it2]}); assert any(e['code']=='inconsistent_demo_flag' for e in r2['errors']); print('WEB_KIND_OK')"
```

## 体量估计

约 4 分钟：1 行枚举 + 模型测试回归 + 一条 python 断言。

## 回报格式

结论 → 证据路径（`evidence.py` diff 摘要 + 测试输出） → 下一步建议。禁止只读一句就结束。
