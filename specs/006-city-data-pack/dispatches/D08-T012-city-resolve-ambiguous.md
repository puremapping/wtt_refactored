# Dispatch D08：T012 resolve_city 同名区歧义修复（B07a，与 D09 并行）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T012
- **前置**：D07 已完成（`tests/test_city_resolve_ambiguous.py` 已写且歧义用例当前红）。

## 必读输入（只读）

- `app/services/cities.py`（`resolve_city`，当前第 3 步区名匹配循环）
- `tests/test_city_resolve_ambiguous.py`（目标断言）
- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C6）

## 写域（只允许修改以下 1 个文件的指定函数内指定分支）

- `app/services/cities.py`：**只允许改 `resolve_city` 函数体内第 3 步（区名匹配）分支**，不得改第 1/2/4 步、不得改 `list_cities`/`city_names`/`invalidate`/`is_supported` 等其他函数或 `CITY_ALIASES`。
- 允许同步更新 `resolve_city` docstring 中第 3 条说明（一句话，注明多城同名区歧义返回 None）。

禁止碰其他文件；禁止 `git add`/`commit`/`push`；不跑全量联网。

## 修改规格

第 3 步（区名匹配）：
- 遍历 `list_cities()` 中每个城市的 `districts`：若 `dist in d` 或（去后缀简称 `short = dist.rstrip("区县市")` 非空且 `short in d`）命中，则把该城市 `c["city"]` 加入 `matched_cities` 集合（set 去重）。
- 循环结束后：`len(matched_cities) == 1` → 返回 `next(iter(matched_cities))`；`len(matched_cities) >= 2` → 返回 `None`（多城同名区/同名简称歧义，不猜首命中城市）；空集合则继续走第 4 步别名。
- 第 1 步（完全等于城市名）、第 2 步（城市名包含，长的优先）、第 4 步（别名）逻辑与顺序完全不变，确保「我想去临安朝阳区」这类带城市名文本仍先命中城市名。

## 可机检验收判据

- `test_city_resolve_ambiguous.py`、`test_city_pack_isolation.py`、`test_cities.py`、`test_multicity.py` 全部通过（0 failed）。
- `git diff -- app/services/cities.py` 仅含 `resolve_city` 函数内区名分支与对应 docstring 行的变更，无其他函数/文件改动。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_resolve_ambiguous.py tests/test_city_pack_isolation.py tests/test_cities.py tests/test_multicity.py -o addopts="" -q
git diff -- app/services/cities.py
```

## 体量估计

约 8 分钟：单函数单分支小改 + 一条定向 pytest 命令（4 个测试文件一条 pytest 命令），与并行 D09（纯 docs 文件）写域零重叠。

## 回报格式

结论 → 证据路径（`cities.py` diff 摘要 + pytest 通过数） → 下一步建议。禁止只读一句就结束。
