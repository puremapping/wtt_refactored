# Implementation Plan: 开发者模块写者矩阵与契约清单

**Branch**: `001-developer-journey-modules` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

按已收敛的 001 规格产出一份精简、可执行的开发协作文档：`docs/design/DEVELOPER-MODULE-MAP.md`，并在 `docs/README.md` 的设计文档索引中登记。文档包含 9 个执行模块（F0 + M1–M8）标准模块卡、唯一写入者矩阵、跨模块契约与核心不变量清单、三条轻量开发者旅程导航、模块依赖关系图、文档口径冲突记录与典型变更场景速查表。本次只改文档与索引，不改业务代码、接口契约基线、数据库 schema 或既有测试断言。

## Technical Context

**Language/Version**: 中文 Markdown 文档（含文本关系图与表格）；不涉及运行时代码

**Primary Dependencies**: 无新增依赖；事实来源为仓库代码、测试、配置、README/DESIGN/CONTRIBUTING/PROJECT-OVERVIEW、`docs/decisions.md`、`docs/design/*` 与已完成的 002 规格/收口证据

**Storage**: N/A

**Testing**: 只读文档校验（章节/模块卡字段计数、写者矩阵覆盖检查、链接与文件存在性检查、`git diff` 范围检查、契约文件 SHA-256 对照）

**Target Platform**: 仓库文档（Markdown 预览/纯文本可读）

**Project Type**: 文档型交付物（开发者上手与并行开发基线）

**Performance Goals**: 文档精简可读；模块定位速查表覆盖 7 类典型变更场景

**Constraints**: 不修改业务代码、`tests/baseline/openapi-baseline.json`、`app/core/db.py`、`web/`、既有测试断言或 `wtt_core/`；不改写 `docs/archive/`、`docs/research/` 历史；文档核验基线注明日期与提交标识；不调用真实外部服务

**Scale/Scope**: 1 个新增文档 + 1 个索引更新；9 张模块卡、1 张写者矩阵、1 张契约清单、1 张不变量清单、3 条轻量轨道、1 张依赖图、1 张冲突表、1 张速查表

## Constitution Check

- **I. 业务规则内聚，入口只做编排**：PASS（仅文档，不改业务代码；模块卡与写者矩阵显式维护边界）。
- **II. 模型负责表达，代码负责约束**：PASS（不变量清单记录抽取/回复分离、服务端硬校验、行程确定性等约束，不改变实现）。
- **III. 隔离与隐私默认安全**：PASS（不变量清单记录 `user_id`/`team_id` 隔离、匿名不落库、事件不存原文、外部凭据脱敏等；不改数据）。
- **IV. 契约先行，写域互斥，离线可验**：PASS（文档显式冻结写者矩阵与契约；验证只读离线；不触碰基线）。
- **V. 共享内核克制，实验提取转正**：PASS（记录 `wtt_core` 准入与实验/下游生命周期边界，不改 `wtt_core` 或实验目录）。

**Post-Design Re-check**：全部 PASS，无 Complexity Tracking。

## Project Structure

### Documentation (this feature)

```text
specs/001-developer-journey-modules/
├── spec.md
├── plan.md
├── tasks.md
├── checklists/requirements.md
└── dispatches/T001-module-map-doc.md
```

### Repository Docs (deliverables)

```text
docs/
├── README.md                         # 更新设计文档索引（新增一行）
└── design/
    └── DEVELOPER-MODULE-MAP.md       # 新增：模块写者矩阵与契约清单
```

**Structure Decision**：按 `docs/README.md` 写作约定，新文档放入 `docs/design/` 并同步索引；不写入 `docs/archive/` 或 `docs/research/`。

## Complexity Tracking

> 无宪法违规，无需填写。
