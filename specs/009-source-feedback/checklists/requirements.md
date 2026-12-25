# Specification Quality Checklist: 信源反馈与优先级学习（防茧房）

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-26
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- 校验结果：16/16 通过（2026-12-26）。目录独立为 `specs/009-source-feedback/`，未复用作废的 `specs/008-source-feedback/`。
- 覆盖：US1（P1 反馈闭环：三态幂等/撤销/查看/重置/主体隔离）验收场景 4 条、US2（P2 优先级应用到面板与模型喂料 + 硬防茧房）验收场景 4 条、US3（P3 时间衰减/限流/透明解释/来源时间口径）验收场景 4 条（均 Given/When/Then）；Edge Cases 12 项；FR-001～FR-018；SC-001～SC-007；Key Entities 5 项。
- 防茧房四道硬护栏（FR-009–FR-012 / SC-004）：① 交叉验证状态/计数/全量引用不受权重影响；② 冲突组模型代表优先覆盖全部不同结论值；③ 探索保底（非主导 `source_kind` 名额）；④ 无反馈权重恒 1.0 且默认输出与原版一致。公开可信度分级标签不被个人反馈改写。
- 明确排除：改 `evidence_records.credibility`/`value` 等事实字段、改交叉验证结论、改推荐/行程/引导/画像算法、黑箱机器学习/LLM 训练权重、`app.js` 改动、查询词改写凑规则命中率（留后续独立议题）、匿名反馈合并到登录账号（后续需要再评）。
- 对照清单首条「不含实现细节」：按 007/008 本仓惯例，允许引用既有领域概念名（如 `time_basis`、`source_kind`、`citations`、`GET /api/evidence` 等公开契约字段）以保证契约边界无歧义，不含文件路径/代码行/算法代码实现。
- 真实 008 联调结论已吸收：`published_date` basic 不返回 → `collected` 时间口径明确标「采集时间」纳入 FR-015 / SC-007；规则命中保守属防误判保护，不放宽规则。
