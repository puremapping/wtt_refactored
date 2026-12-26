# Dispatch D05：T007 证据示例批次 JSON 生成（US1）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T007（与并行 D03/D04 写域互斥）
- **前置**：D01 规范与契约已冻结。
- **目标**：生成 `data/evidence/demo-samples.json`（真实官方名录客观证据 + 显式演示证据，覆盖冲突/分歧/一致），纯静态文件，不入库。

## 必读输入（只读）

- `specs/007-source-evidence/data-model.md`（§1、§2、§4、§7 全部字段与值域）
- `specs/007-source-evidence/contracts/evidence-contracts.md`（K1/K2）
- `data/raw/chengdu_attractions.csv`（只读：取真实存在的景区 `name` 与 `level`）

## 写域（只允许新建 1 个文件）

- `data/evidence/demo-samples.json`

禁止修改 `data/raw/chengdu_attractions.csv`、不碰 `tests/` 或 `app/`；不导入任何数据库；不 `git add/commit/push`；零网络/LLM。

## 内容规则

顶层 `{"version": "1.0", "items": [...]}`，`20 <= len(items) <= 40`（建议 24–30 条）。每条 item 字段严格为 `EvidenceInput` 键（`city/name/dimension/evidence_type/value/summary/source_kind/source_name/source_url/source_ref/evidence_time/time_basis/credibility/is_demo`，可选 `source_url` 或 `source_ref` 可给 `""` 但至少一项非空）：

1. **官方真实记录（≥10 条）**：从 `data/raw/chengdu_attractions.csv` 挑 ≥10 个真实存在的景区，写 `city="成都"`、`name=<源 CSV 精确 name>`、`district` 不进证据字段（注意：`EvidenceInput` 没有 `district` 字段，多写无关键可以忽略但**严禁写错必填键**；`dimension="level"`、`evidence_type="objective"`、`value=<源 CSV 精确 level（1A–5A）>`、`summary` 中文简述如「官方 A 级景区名录等级为 4A（青羊区）」、`source_kind="official"`、`source_name="四川省文化和旅游厅 A 级景区名录"`、`source_ref="data/raw/chengdu_attractions.csv 条目：<景区 name>"`、`source_url=""`、`evidence_time="2026-10-29"`、`time_basis="collected"`、`credibility="high"`、`is_demo=false`）。
2. **演示记录（≥10 条）**：全部 `source_kind="demo"`、`is_demo=true`、`evidence_time` 合法（如 `2026-12-01`），`time_basis="collected"`、`credibility` 取 `medium` 或 `low`、`summary` 明确像示例描述，`source_url` 可用合法 `demo://demo-sample/...`（非纯前缀）或 `source_ref="演示样本数据（非真实平台）"`：
   - 场景 A（客观冲突，3 条）：同一 `(city="成都", name=<成都真实景区名如「宽窄巷子」>, dimension="ticket_free", evidence_type="objective")` 下，两个不同 `source_name`（如「演示来源甲（非真实平台）」「演示来源乙（非真实平台）」）分别给 `value="free"` 与 `value="paid"`（第 3 条可再给一个不同来源或不同出处 `free`），`citations` 后续应全保留。
   - 场景 B（主观分歧，3 条）：同一 `(city="成都", name="宽窄巷子", dimension="experience", evidence_type="subjective")` 下，两个不同演示 `source_name` 分别给 `value="positive"`（好评）与 `value="negative"`（差评），`summary` 写具体感受。
   - 场景 C（来源一致，2–3 条）：另一个成都景区（如「成都大熊猫繁育研究基地」）的 `dimension="crowd"` 客观演示记录，两个不同 `source_name` 都给 `value="high"`（注意演示一致性展示端由 `demo_only` 提示）。再加 1–2 条单一来源记录（`transport` 维度）展示 `single_source`。
3. 保证任意两条 item 的规范化唯一键 `(city,name,dimension,source_name,source_url,source_ref)` **不重复**（否则触发 `duplicate_in_batch`）；所有 `is_demo` 与 `source_kind` 严格配对；`value` 与该 `dimension` 匹配。

## 可机检验收判据

- JSON 可解析，`version=="1.0"`，items 数量在 `[20, 40]`。
- 每个 item 必填键齐全，`is_demo` 为 bool 且与 `source_kind` 一致，`source_url`/`source_ref` 至少一项非空，`value` ∈ 对应 `dimension` 合法值集；无重复唯一键。
- 所有 `source_kind=="official"` 的 `name` 都能在 `data/raw/chengdu_attractions.csv` 中找到同名行且 `value ==` 该行 `level`。
- `data/wtt.db` 不存在；源 CSV `git diff` 为空。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "import json,csv; d=json.load(open('data/evidence/demo-samples.json',encoding='utf-8')); items=d['items']; src={r['name']:r['level'] for r in csv.DictReader(open('data/raw/chengdu_attractions.csv',encoding='utf-8'))}; keys=[(x['city'],x['name'],x['dimension'],x['source_name'],x.get('source_url',''),x.get('source_ref','')) for x in items]; assert len(keys)==len(set(keys)); assert all(x['is_demo']==(x['source_kind']=='demo') for x in items); off=[x for x in items if x['source_kind']=='official']; assert len(off)>=10 and all(src.get(x['name'])==x['value'] for x in off); print('items=',len(items),'official=',len(off),'OK')"
```

## 体量估计

约 8 分钟：1 个数据 JSON 文件 + 一条 stdlib 自检命令；与 D03/D04 测试文件写域零重叠。

## 回报格式

结论 → 证据路径（JSON 路径 + 条目统计（官方/演示/各场景条数）+ 自检输出） → 下一步建议。
