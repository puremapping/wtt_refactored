# Dispatch D04：T007 示范城市成都官方数据包生成（B03b，US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T007（与并行任务 D03 写域零重叠）
- **前置**：D02 已完成（`app/services/city_pack.py::validate_pack` 可用）。
- **目标**：从仓库内官方名录 `data/raw/chengdu_attractions.csv` 只读派生成都示范数据包，经 `validate_pack` 校验通过。

## 必读输入（只读）

- `data/raw/chengdu_attractions.csv`（103 行数据 + 1 行表头；列 `seq,name,city,district,level,address`）
- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C1、C2、C7）
- `app/services/city_pack.py`（确认 `validate_pack` 对 `attractions.csv` 表头的要求：D02 口径为 10 列 header 全部存在：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`）

## 写域（只允许新建以下 2 个文件）

1. `data/city-packs/chengdu/manifest.json`
2. `data/city-packs/chengdu/attractions.csv`

禁止修改 `data/raw/chengdu_attractions.csv` 及任何其他文件；禁止导入数据库、禁止联网、禁止补高德坐标；禁止 `git add`/`commit`/`push`。

## 生成规则

1. 用 Python 标准库 `csv` 只读 `data/raw/chengdu_attractions.csv`（`utf-8-sig`），逐行生成 `data/city-packs/chengdu/attractions.csv`（`utf-8`，`newline=""` 用 `csv.writer` 写）：
   - header 精确为：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`
   - 每行：`name`、`district`、`level`、`address` **原样**取源行对应字段（strip 即可，保留官方名录原值，包括「江堰市」「浦江县」等源笔误，不修改）；`city` 固定写 `成都`（源为「成都市」，规范化为不带「市」后缀）；`lon`、`lat`、`ticket_free`、`price_high`、`price_low` 全部写空字符串。
   - 数据行数必须为 **103**；生成后核对包内 `(name, city)` 无重复（若源数据存在同名重复，停止并报告，不自行去重——先核实）。
2. `manifest.json`（`utf-8`、可读缩进 `indent=2, ensure_ascii=False`）：
```json
{
  "schema_version": "1.0",
  "city": "成都",
  "datasets": {
    "attractions": {
      "file": "attractions.csv",
      "source": "四川省文化和旅游厅 A 级景区名录（仓库内 data/raw/chengdu_attractions.csv，提交 1b4f9ab）",
      "retrieved_at": "2026-10-29",
      "notes": "官方名录无坐标、票价与交通/人流数据；city 由源文件「成都市」规范为「成都」；retrieved_at 取原文件随仓库提交日期（commit 1b4f9ab，2026-10-29），原始下载时间未记录。"
    },
    "transport": {
      "missing": true,
      "reason": "成都市官方开放平台未公开景区交通数据集；第三方转载源不合规，不采集（与既有 import_chengdu.py 记录的成都数据缺口一致）。"
    },
    "crowd_index": {
      "missing": true,
      "reason": "成都市官方开放平台未公开景区人流/饱和指数数据集；第三方转载源不合规，不采集（与既有 import_chengdu.py 记录的成都数据缺口一致）。"
    }
  }
}
```
3. 运行 `validate_pack` 确认 `ok=True`、`errors == []`、`datasets.attractions.status == "present"` 且 `rows == 103`、另两项 `status == "missing"`。
4. 全程不打开/不写入任何数据库（`validate_pack` 纯文件级）；确认 `data/wtt.db` 仍不存在。

## 可机检验收判据

- 两个文件均存在；`attractions.csv` 数据行数 == 103，所有行 `city == "成都"`，无重复 `(name, city)`。
- `validate_pack("data/city-packs/chengdu")` 的 `ok` 为 `True`、`errors == []`。
- `data/raw/chengdu_attractions.csv` 未改（`git diff` 为空）；`git status --porcelain -uall` 本包只新增 `data/city-packs/chengdu/` 下 2 个文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "import csv; from app.services.city_pack import validate_pack; r=validate_pack('data/city-packs/chengdu'); rows=list(csv.DictReader(open('data/city-packs/chengdu/attractions.csv',encoding='utf-8'))); assert len(rows)==103 and all(x['city']=='成都' for x in rows), len(rows); print('rows=',len(rows),'ok=',r['ok'],'errors=',r['errors']); assert r['ok']"
git diff --name-only
git status --porcelain -uall
```

## 体量估计

约 8 分钟：两个静态文件生成 + 一条校验命令，写域仅 `data/city-packs/chengdu/`，与 D03 测试文件不重叠。

## 回报格式

结论 → 证据路径（2 个数据文件路径 + 上述命令输出摘要 + `data/wtt.db` 不存在确认） → 下一步建议。禁止只读一句就结束回合。
