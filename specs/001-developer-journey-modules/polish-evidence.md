# Polish Evidence — 001 开发者模块写者矩阵与契约清单（T001–T009）

**记录时间**：2026-12-24
**执行者**：orchestrator
**状态**：T001–T009 全部完成并通过 reviewer 复核

## 交付物

- 新增：`docs/design/DEVELOPER-MODULE-MAP.md`（389 行）
  - 核验基线：2026-12-24，主分支提交 `e255037` + 002 提交 `1e773cc`，离线 573 passed 快照
  - 证据分级、002 已完成六项加固事实
  - 模块依赖关系图（ASCII + 纯文本依赖表）
  - 9 张标准模块卡（F0 + M1–M8，每张 11 类字段，共 99 个字段标签）
  - 写者矩阵（FR-004 全部共享文件/热点 → 唯一写入模块，含 `routing.py` 归 M5 目录例外）
  - 契约清单 C1–C8（FR-005 全部类型）、不变量清单 I1–I14（FR-006 全部条目）
  - 三条轻量开发者旅程导航（核心平台贡献者 / 机构接入开发者 / 下游与替代前端集成开发者）
  - 文档口径冲突表 X1–X7、8 类典型变更场景速查表、证据索引
- 修改：`docs/README.md` 设计文档表新增一行 `design/DEVELOPER-MODULE-MAP.md`（原有 6 篇 + 本文档 = 7 行）

## T008 只读验收

| 检查 | 结果 |
|---|---|
| 模块卡 | 9 张（F0、M1–M8）；11 类字段标签 99 处（9×11） |
| 文档结构 | 10 个二级章节（核验基线/依赖图/模块卡/写者矩阵/契约/不变量/三条导航/口径冲突/场景速查/证据索引）齐全 |
| 写者矩阵覆盖 | FR-004 共享文件/热点 14 项全部命中且唯一写入模块 |
| 契约/不变量覆盖 | C1–C8、I1–I14 全覆盖；三条导航各 5 类信息；冲突表 7 行；场景表 8 行 |
| 索引 | `docs/README.md` 新增 `design/DEVELOPER-MODULE-MAP.md` 一行，路径可解析 |
| 写域边界 | `git diff --name-only` 仅 `docs/README.md`；新增文档为 `docs/design/DEVELOPER-MODULE-MAP.md`；未修改任何代码/测试/契约基线/归档/调研 |
| 契约基线 | 12 份契约文件 SHA-256 与 `specs/002-core-quality-hardening/baseline-evidence.md` 一致（12/12） |
| 真实库副作用 | `Test-Path data/wtt.db` → False |

## 审查与返修记录

- 初审 reviewer（session `ses_d591557f8ffef4LvVp5206Iaa7`）：**打回**，指出 5 处行级事实/措辞修正（`/console-denied` 非独立路由、`DESIGN.md` §八已更新、docs 表实为 7 行、M4 漏检措辞、X6 示例范围）。
- coder（session `ses_d591b1da6ffeUF7KycnijbcwUL`）按 5 点修正，仅改 `docs/design/DEVELOPER-MODULE-MAP.md`。
- 复核 reviewer：**通过**（5 处均正确，结构/字段/覆盖未破坏）。

## T009 收口

- `tasks.md` T001–T009 全部勾选 `[X]`。
- 提交：`[parent] docs: add developer module map and writer matrix (001)`，仅包含 `docs/design/DEVELOPER-MODULE-MAP.md`、`docs/README.md` 与 `specs/001-developer-journey-modules/` 规格/证据产物。
- 已知残留（文档已标注、未改代码）：`pages.py` 在 `/console` 拒绝态使用下划线模板名 `console_denied.html`，而构建产物文件名为 `console-denied.html`；按 FR-010 仅记录不改代码，建议另立 Backlog。
