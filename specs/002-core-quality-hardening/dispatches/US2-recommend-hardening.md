# 任务书 US2 — 推荐输入边界归一化与解释/分项一致性（T010–T014）

**状态**：待批准后派发
**模块**：M3 城市数据与可解释推荐
**写域（唯一允许修改/新增）**：`app/services/recommend.py`、新增 `tests/test_recommend_hardening.py`
**体量**：M
**依赖**：F0（T003–T004）完成

## 目标

- `recommend()` 与 `score_one()` 共用强度归一化：布尔/缺失/不可解析回落 `3`，数值截断到 `1..5`；城市去首尾空白，空/纯空白视为不限城市，未知城市/非字符串城市返回空列表；`top_k` 仅接受正整数（允许整数值浮点/数字字符串），布尔/非整数/`<=0`/不可解析返回空列表，不出现负切片。
- 排序在 `(-score, -len(reasons))` 后增加显式稳定并列键（如 `(name, id)`），保证不同插入顺序/重复调用结果一致。
- 排序并截取 `top_k` 后，为 `reasons` 为空的条目补一条确定性基础理由；保证每条返回条目至少 1 条非空 `reasons`，分项得分之和与 `score` 误差 < 1e-3；`to_dict()` 字段集合与 `match_reasons`/`penalties` 语义不变。
- 测试先行：先写 `tests/test_recommend_hardening.py` 并确认失败，再实现。

## 必读

- `specs/002-core-quality-hardening/spec.md`（US2、FR-004~FR-006）
- `data-model.md` §2（`RecommendationRequest`、`ScoredItem`）
- `contracts/quality-hardening-contracts.md` C2
- `research.md` R2

## 可机检验收判据

- [ ] 测试覆盖：强度 0/负数/>5/非数值/布尔/缺失、城市空串/纯空白/未知/非字符串、`top_k` 0/负数/浮点/布尔/非数值/超大值；
- [ ] 测试覆盖：7 类动机 × 归一化强度 1–5 下 `reasons` 非空、`abs(sum(score_breakdown.values()) - score) < 1e-3`、`to_dict()` 字段集合不变、重复/不同插入顺序排序一致；
- [ ] `.venv/Scripts/python.exe -m pytest tests/test_recommend_hardening.py tests/test_recommend_p2.py tests/test_multicity.py tests/test_api.py -o addopts="" -q` 全绿；
- [ ] `git diff --name-only` 仅含本任务写域文件；不改路由/OpenAPI baseline/既有测试。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_recommend_hardening.py tests/test_recommend_p2.py tests/test_multicity.py tests/test_api.py -o addopts="" -q
git diff --name-only
```

## 回报格式

结论 → 证据路径（新增测试列表与运行摘要、改动文件列表）→ 下一步建议。
