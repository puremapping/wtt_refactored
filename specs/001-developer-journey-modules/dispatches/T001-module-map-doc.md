# 任务书 001 — 开发者模块写者矩阵与契约清单（T001–T007）

**状态**：已获人工“1->2”批准，派发 coder
**模块**：F0 / 文档（跨模块开发基线文档）
**写域（唯一允许修改/新增）**：
- 新增 `docs/design/DEVELOPER-MODULE-MAP.md`
- 修改 `docs/README.md`
**体量**：M
**禁止触碰**：任何 `app/`、`tests/`、`web/`、`products/`、`wtt_core/`、`.specify/`、`specs/`、`docs/archive/`、`docs/research/`、契约基线、既有测试断言；不 commit/push/派生。

## 目标

按 `specs/001-developer-journey-modules/spec.md`（收敛版）与 `plan.md`、`tasks.md`（T001–T007），产出简洁但完整可执行的开发者文档：

1. **核验基线与证据分级**：注明核验日期 2026-12-24、代码基线（主分支提交 `e255037` + 本分支 002 提交 `1e773cc`）；区分已落地/正在推进/实验未实测/明确未做；关键事实给证据文件/路径，不把易变测试数量写成永久保证（可注明 2026-12-24 离线基线为 573 passed，仅作核验快照）。
2. **9 张标准模块卡**（F0 + M1–M8；每张必须含 11 类字段）：使命、纳入范围、明确非目标、独占文件/页面、对外契约/入口、上游依赖、下游被依赖方、不可破坏的不变量、独立验证方式、当前成熟度与已知缺口、主要证据位置。模块命名与边界严格采用：
   - F0 平台基座与契约守门
   - M1 身份认证与用户资产
   - M2 动机对话与画像
   - M3 城市数据与可解释推荐
   - M4 行程编排、修改与叙述
   - M5 双轨地区智能体与机构开发台
   - M6 对话与行程前端工作台
   - M7 发现社区与行为分析
   - M8 小程序与下游集成
3. **写者矩阵**：覆盖 FR-004 全部共享文件/热点，唯一写入模块：`app/main.py`、`app/core/*`、`app/routers/deps.py`、`app/routers/pages.py`、`app/routers/chat.py`（M2）、`app/routers/itinerary.py`（M4，含 `/api/recommend` 透传 M3 说明）、`app/services/llm.py`、`app/services/conversation/*`（`routing.py` 归 M5 的目录例外）、`wtt_core/*`（F0 准入，M2/M8 共用）、OpenAPI baseline、前端契约测试、`tests/conftest.py`（F0）、共享 CSS `style.css`/`browse.css` 与各页面入口（login/me→M1、console→M5、chat→M6、index/admin→M7）。
4. **契约与不变量清单**：FR-005 全部契约类型（OpenAPI 基线、前端 7 页产物契约、外部智能体协议与 context 结构、`analytics.track` 事件接口、画像公开字段契约、DB 增量迁移规则、`wtt_core` 准入三判据、默认离线测试边界）+ FR-006 全部业务/安全不变量（两次 LLM 调用、画像先合并再回复、证据校验与占位词清洗、服务端硬校验工具与数据边界、行程确定性、LLM 只叙述、换一批排除、外部智能体不接管本地行程、`user_id`/`team_id` 强制过滤、匿名不落库、事件不存原文、外部凭据脱敏、城市 `(名称, 城市)` 隔离、默认测试零真实外部调用）。
5. **三条轻量旅程导航**：核心平台贡献者、机构接入开发者、下游/替代前端集成开发者；每条含入口/前置条件、关键步骤与触点、常见卡点与排障方向、完成/验证信号、对应模块。需反映 002 已完成的质量加固（测试隔离、叙述安全降级、推荐边界、外部智能体安全校验、分析脏 JSON 健壮性、下游上下文净化）。
6. **模块依赖关系图**：文本/Markdown 图展示主要调用/依赖方向（F0/M1–M8 关系），并用表格/文字保证纯文本可读。
7. **口径冲突记录表**：至少覆盖前后端形态（D-001 vs D-009）、支持城市（README“仅北京”与成都导入/多城市测试）、目录索引路径（`docs/README.md` 中 `design/` 引用与实际）、测试是否触碰真实库（README“不碰真实数据” vs 002 前 `test_agent_runtime.py` 创建 0 字节 `data/wtt.db`，002 F0 已修复）；每条含文档说法、当前证据口径、影响、建议核对位置；不改写归档/调研。
8. **典型变更场景速查表**：至少覆盖 7 类：单模块算法优化、Prompt/画像策略优化、接口字段变更、数据库迁移、新增页面、外部服务接入、下游上下文导出；列主责模块、协作模块、必守契约/验证关口。

## 写作要求

- 中文 Markdown，结构清晰（建议：核验基线 → 模块依赖图 → 9 模块卡 → 写者矩阵 → 契约清单 → 不变量清单 → 三条轻量导航 → 口径冲突 → 场景速查 → 证据索引）。
- 所有事实必须可追溯到仓库证据（代码/测试/文档路径）；不编造未实现能力；不写“待定/略/同上”。
- 保持“精简、可扫读”：避免复制整篇 README/DESIGN，用表格与短句；模块卡可统一模板。
- 不修改 `README.md`/`DESIGN.md`/`CONTRIBUTING.md`/`docs/decisions.md` 的既有职责内容；只更新 `docs/README.md` 索引新增一行 `design/DEVELOPER-MODULE-MAP.md`。

## 验证命令

- 只读检查文档结构（9 张模块卡、关键小节、FR 覆盖），可用 `Select-String`/`grep` 自查；
- `git diff --name-only` 确认仅 `docs/design/DEVELOPER-MODULE-MAP.md`、`docs/README.md`（新增文件为 untracked，用 `git status --short` 确认）；
- 不改任何代码/测试/契约基线；不调用真实外部服务。

## 回报格式

结论 → 证据路径（新增/修改文档、关键章节与覆盖自查结果、`git diff --name-only`/`git status --short`）→ 下一步建议。不要贴大段文档全文。
