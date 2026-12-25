# Dispatch D17：T019 `build_prompt_evidence_text` 模型喂料文本实现

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T019
- **前置**：D16 `tests/test_evidence_prompt.py` 已写。
- **目标**：在 `app/services/evidence.py` 末尾追加 `build_prompt_evidence_text`，使 `test_prompt_text_*` 组通过（`test_facts_block_*` 组留给 D18）。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K7 模型喂料节）
- `tests/test_evidence_prompt.py`（`test_prompt_text_*` 断言）
- `app/services/evidence.py`（现有 `build_cross_checks`、`DIMENSIONS` 等常量与标签映射）

## 写域（只允许修改 1 个文件）

- `app/services/evidence.py`（**仅末尾追加** `build_prompt_evidence_text` 及私有辅助，不改已有任何函数）

禁止改测试或其他文件；不 `git add/commit/push`；零网络/LLM。

## 实现规格

`def build_prompt_evidence_text(city: str, limit: int = 12) -> str:`

1. `if not city or not str(city).strip(): return ""`；整体包 `try/except Exception: return ""`（表不存在或 DB 异常静默返回空串）。
2. 调 `resp = build_cross_checks(city=str(city).strip(), limit=int(limit))`（注意 `build_cross_checks` 的 `limit` 是组数截取，满足 `limit=12`）；若 `not resp.get("groups")` → 返回 `""`。
3. 文本结构：
   - 首行：`【多源证据与来源（真实记录，供参考出处）】`
   - 对每个 `group`：
     - 组标题行：`- {group['name']} · {group['dimension_label']}：{group['status_label']}`（若 `group['demo_only']` 加 `（仅演示数据）`）
     - 该组的来源行（基于 `group['citations']` 选择代表）：
       - 选择规则：当 `group["status"] in ("conflicting", "divergent_opinion")` 或该组存在多个不同 `value` 时，**先按 `value` 顺序（保持出现顺序或排序）为每个不同 `value` 各取第 1 条代表**，确保每个不同结论值至少 1 条且 `value` 方向对应的标签（如「免费」「收费」）都能出现在文本里；然后再补充其他来源直到该组上限 **4 行**（若不同 `value` 数本身 >4 则取前 4 个不同 `value` 各 1 条）；非冲突组取前 **2 行**。
       - 每个来源行格式：`- 结论：{value_label}（{summary[:60]}）— 来源：{source_name}，时间：{evidence_time}（{time_basis_label}），{客观/主观}，可信度：{credibility_label}`；`is_demo` 为 True 时在末尾加 `【演示数据，非真实平台评价】`（保证来源所在行含「演示」字样）。
       - 可选：当 `value` 为 `free`/`paid` 时 `value_label` 本身已是「免费/收费」，保证测试同时找「免费」与「收费」通过。
   - 末尾固定一行约束：`来源约束：提到上述事实时只可引用上面列出的真实来源名；不得编造链接、日期或来源；不同来源不一致时请如实说明存在不同说法。`（包含子串「不得编造链接、日期或来源」）。
4. 用 `"\n".join(lines)` 返回；不要输出库外的任何 URL（本函数不输出 `source_url`，只写 `source_name` 等，安全）。

## 可机检验收判据

- `pytest tests/test_evidence_prompt.py -k prompt_text -o addopts="" -q` 全部通过（0 failed）。
- `tests/test_evidence_model.py`、`tests/test_evidence_crosscheck.py` 保持全绿（未改旧函数行为）。
- 只修改 `app/services/evidence.py`；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_prompt.py -k prompt_text -o addopts="" -q
```

## 体量估计

约 8 分钟：单文件追加一个格式化函数（<60 行）+ 一条 `-k prompt_text` pytest 命令。

## 回报格式

结论 → 证据路径（文件路径 + pytest 输出） → 下一步建议（D18 拼接 `_facts_block`）。
