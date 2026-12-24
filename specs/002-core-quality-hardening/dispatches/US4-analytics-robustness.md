# 任务书 US4 — 分析看板时间窗归一化与脏 JSON 健壮性（T021–T025）

**状态**：待批准后派发
**模块**：M7 发现社区与行为分析
**写域（唯一允许修改/新增）**：`app/services/analytics.py`、新增 `tests/test_analytics_robustness.py`
**体量**：S
**依赖**：F0（T003–T004）完成

## 目标

- 新增 `_normalize_days(days)`：非法/非正/布尔/缺失回落 `30`，大于 `3650` 截断为 `3650`，合法值原样使用；`overview`、`motivation_dist`、`funnel`、`event_counts`、`user_activity`、`modification_stats` 与 `report` 统一使用；`overview(days)["days"]` 返回归一化值；零分母比率仍为 0。
- `motivation_dist` 仅对 `json_valid(profile)` 为真的行提取 `$.primary`；`modification_stats` 仅对 `json_valid(payload)` 为真的行提取 `$.action`（或等价安全解析），畸形 JSON 行被安全跳过而不抛异常，合法行统计不变。
- 保持返回字段名与嵌套结构不变，不新增原始对话文本记录；管理鉴权行为不变。
- 测试先行：先写 `tests/test_analytics_robustness.py` 并确认失败，再实现。

## 必读

- `specs/002-core-quality-hardening/spec.md`（US4、FR-010~FR-012）
- `data-model.md` §4（`AnalyticsWindow`、`AnalyticsRows`）
- `contracts/quality-hardening-contracts.md` C4
- `research.md` R4

## 可机检验收判据

- [ ] 测试覆盖：days 为 0/负数/非数值/布尔/超大值归一化；空库下各查询与报告返回稳定零值/空列表且可 `json.dumps`；
- [ ] 测试覆盖：临时库插入合法与畸形 `sessions.profile`、`events.payload`（含 NULL/空串/数组/对象/损坏文本），`motivation_dist`、`modification_stats`、`report` 不抛异常、畸形行被跳过、合法统计正确；
- [ ] `.venv/Scripts/python.exe -m pytest tests/test_analytics_robustness.py tests/test_api.py -o addopts="" -q` 全绿（含 `test_analytics_token_via_header`）；
- [ ] `git diff --name-only` 仅含本任务写域文件；不改 `app/routers/analytics.py`、既有测试、OpenAPI baseline。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_analytics_robustness.py tests/test_api.py -o addopts="" -q
git diff --name-only
```

## 回报格式

结论 → 证据路径（新增测试列表与运行摘要、改动文件列表）→ 下一步建议。
