# Dispatch D12：T016–T017 写域复核与验证证据归档（B09）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T016、T017
- **前置**：B08a（T014 全量回归）与 B08b（T015 契约/前端验证）已由 coder 跑完并给出真实数字（若 orchestrator 在派发本包时提供了数字，以该数字写入证据文档，不得编造）。如本任务被授权在写文档前重跑一次只读校验以确认数字，仅允许重跑定向测试或按 orchestrator 指令。

## 写域（只允许新建以下 1 个文件）

- `specs/006-city-data-pack/validation-evidence.md`

其余全部只读（git 查询、读源码/文档）；不修改代码/测试/文档/规格其他文件；不 `git add`/`commit`/`push`；零网络/LLM。

## 执行内容

1. **T016 只读写域复核**：跑 `git status --porcelain -uall` 与 `git diff --name-only`，逐项核对：
   - tracked 修改仅允许：`docs/README.md`、`docs/decisions.md`、`docs/design/DESIGN-city-data-pack.md`（前两个 M，第三个为新建 untracked）、`app/services/cities.py`。
   - 用 `git diff -- app/services/cities.py` 核实改动**仅限 `resolve_city` 函数内区名分支与对应 docstring**。
   - 新建 untracked（006 预期产物）：`app/services/city_pack.py`、`app/scripts/import_city_pack.py`、`data/city-packs/chengdu/manifest.json`、`data/city-packs/chengdu/attractions.csv`、`tests/test_city_pack_validation.py`、`tests/test_city_pack_import.py`、`tests/test_city_resolve_ambiguous.py`、`tests/test_city_pack_isolation.py`，以及 006 规格/派发/台账文件（`specs/006-city-data-pack/**`）和既往豁免 untracked（`.opencode/`、`.specify/`、`handovers/`、`project-plan.md`、`sessions.md`、`docs/research/` 2 份、`specs/003-external-agent-testbench/`）。
   - 确认禁改清单 diff 全为空：`app/routers/`、`app/main.py`、`app/services/recommend.py`、`app/services/itinerary_flow.py`、`app/scripts/import_data.py`、`app/scripts/import_chengdu.py`、`wtt_core/`、`tests/baseline/`、`web/` 源文件、`tests/` 下既有 tracked 测试文件（`git diff --name-only` 不应出现任何 `tests/test_*.py` 既有文件）。
   - 确认 `data/wtt.db` 不存在。
2. **T017 写 `specs/006-city-data-pack/validation-evidence.md`**，必须包含以下 7 个二级标题小节（`## ` 开头）：
   - `## 1. 基线与最终测试结果`（T001 基线数、T014 全量最终 passed/failed/skipped 数与命令、006 定向测试通过数、T015 walks/build/契约测试数字）
   - `## 2. 规范文档与决策记录`（`docs/design/DESIGN-city-data-pack.md`、`docs/README.md` 登记、`docs/decisions.md` D-010）
   - `## 3. 示范城市数据包与来源时间`（成都包路径、manifest `source`/`retrieved_at` 原文、103 行、`validate_pack` 输出摘要、transport/crowd `missing` 及 reason）
   - `## 4. 导入、幂等、回滚与隔离验证`（导入后注册表/数据边界、重复导入全 unchanged、保坐标、缺目标库引用触发器回滚零残留、坏包零写入、同名景点与同名区隔离/歧义返回 None 的测试证据文件路径）
   - `## 5. 公开契约与写域边界`（OpenAPI baseline 哈希未变、无新 HTTP 路由、`/api/chat` 与 7 入口不变、T016 写域复核结论）
   - `## 6. 离线、安全与真实库状态`（默认零真实 LLM/网络、`data/wtt.db` 不存在/未变、无密钥/敏感信息写入、不触用户与行为表）
   - `## 7. 已知局限与非目标`（交通/人流官方未公开、名录无坐标、源数据个别行政区笔误原样保留、`retrieved_at` 取仓库提交日期非精确原始下载时间；联网补坐标与全国 300+ 批量不在本期；多源证据模型/交叉验证与信源权重属 G2 后续）

## 可机检验收判据

- `specs/006-city-data-pack/validation-evidence.md` 存在且含上述 7 个 `## ` 标题。
- `git diff --name-only` 中既有 tracked 测试文件、routers、`main.py`、baseline、recommend/itinerary_flow 零改动；`data/wtt.db` 不存在。
- 证据中的测试数字与 D10/D11（或本包实测）真实输出一致，不虚报。

## 验证命令

```powershell
git status --porcelain -uall
git diff --name-only
git diff -- app/services/cities.py
.venv/Scripts/python.exe -c "from pathlib import Path; t=Path('specs/006-city-data-pack/validation-evidence.md').read_text(encoding='utf-8'); hs=[l for l in t.splitlines() if l.startswith('## ')]; print(len(hs), hs); assert len(hs)>=7"
```

## 体量估计

约 8 分钟：只读 git 核对 + 单文件证据写作 + 一条校验命令，单写者收口。

## 回报格式

结论 → 证据路径（`validation-evidence.md` 路径 + 写域核对结果摘要） → 下一步建议（reviewer 终验）。禁止只读一句就结束。
