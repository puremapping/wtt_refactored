# Dispatch D09：T013 数据包接入与示范城市核验指南（B07b，与 D08 并行）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T013
- **前置**：US2 已完成（示范包在 `data/city-packs/chengdu/`，CLI 在 `app/scripts/import_city_pack.py`）。
- **目标**：在既有规范文档末尾追加「新城市接入与示范城市核验指南」章节（不改前文规范约束，保持单一真相）。

## 必读输入（只读）

- `docs/design/DESIGN-city-data-pack.md`（D01 已写，读全文避免重复或矛盾）
- `specs/006-city-data-pack/quickstart.md`（§4–§6）
- `specs/006-city-data-pack/spec.md`（US3 验收场景 3、FR-007/010/012）
- `data/city-packs/chengdu/manifest.json`（核对真实 manifest 内容再写文档）

## 写域（只允许修改以下 1 个文件）

- `docs/design/DESIGN-city-data-pack.md`（只在文件末尾**追加**新章节，不改前面章节内容）

禁止碰任何代码/测试/其他文档/数据文件；禁止 `git add`/`commit`/`push`；零网络/LLM。

## 追加章节内容（标题含「接入」与「核验」）

1. **新城市接入步骤**：① 按规范建 `data/city-packs/<slug>/` 目录与 manifest/CSV，`city` 统一为不带「市」后缀的规范城市名，`retrieved_at` 写真实获取日期、推断来源写 `notes`；② 本地只校验不碰库命令：`python -m app.scripts.import_city_pack --pack data/city-packs/<slug> --check-only`；③ 导入命令（人工显式执行）：`python -m app.scripts.import_city_pack --pack data/city-packs/<slug>`；④ 退出码 0 成功 / 1 失败。
2. **接入后核验清单**（全部离线/本地可查）：`cities.city_names()`/`list_cities()` 出现该城市且 `count`/`districts` 与包一致；`cities.is_supported` 为 True、`resolve_city` 能识别城市与区名（同名区歧义会返回 `None`）；`recommend.load_candidates(city=...)` 与 `itinerary_flow.build_candidates` 只返回本城景区；重复导入幂等。
3. **示范城市成都的事实说明**（逐条写清，诚实标注已知局限）：
   - 103 个景区来自四川省文化和旅游厅 A 级景区名录，仓库源文件 `data/raw/chengdu_attractions.csv`（提交 `1b4f9ab`）。
   - `retrieved_at: 2026-10-29` 为原文件随仓库提交的日期，原始下载时间未记录（已在 manifest `notes` 说明）。
   - `transport`（交通）与 `crowd_index`（人流/饱和指数）官方未公开，数据包以 `missing: true` 如实标注原因；导入后这两张表成都不写入，行程按既有缺失交通/人流降级运行。
   - 名录不含经纬度坐标，包内 `lon/lat` 留空，不联网补高德坐标（联网补坐标需单独审批与配额）；依赖坐标的排序/地图按既有缺失坐标行为降级。
   - 源名录中的个别行政区字段笔误（如 `江堰市`、`浦江县`）按官方源数据原样保留、不擅改，已在 manifest `notes` 或本节说明原因。
4. **合规与离线边界**：来源限官方开放数据/公开名录；不采小红书/携程/虎扑等媒体平台、不接逆向 MCP；不编造缺失数据；默认测试零网络、零真实 LLM、零真实 `data/wtt.db`。

## 可机检验收判据

- 文件含新章节且包含字符串：`--check-only`、`data/city-packs/<slug>`、`1b4f9ab`、`2026-10-29`、`江堰市`、`missing`；前文原有 13 个错误码仍在。
- `git diff --name-only` tracked 改动中本任务只有 `docs/design/DESIGN-city-data-pack.md`（注意并行 D08 会改 `app/services/cities.py`，那不是你的改动——你只需保证自己没有碰任何非写域文件）。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "from pathlib import Path; t=Path('docs/design/DESIGN-city-data-pack.md').read_text(encoding='utf-8'); need=['--check-only','1b4f9ab','2026-10-29','江堰市','missing','missing_reference']; missing=[x for x in need if x not in t]; print('missing_in_doc=',missing); assert not missing"
```

## 体量估计

约 8 分钟：单个 docs 文件追加一节 + 一条字符串校验命令；与并行 D08（`cities.py`）写域零重叠。

## 回报格式

结论 → 证据路径（文档路径 + 校验命令输出） → 下一步建议。禁止只读一句就结束。
