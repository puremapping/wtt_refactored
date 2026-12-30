# Implementation Plan: 两仓迁移整合 · 后端契约与数据层（013）

**Branch**: `013-two-repo-integration` | **Date**: 2026-12-29 | **Spec**: [spec.md](./spec.md)

**Note**: 本计划由 `/speckit.plan` 生成；模板解析与 setup-plan 脚本因 orchestrator shell 权限被拒，已核实 `.specify/templates/` 仅有 core 模板、无覆盖层，按 core 模板结构执行。

## Summary

以本项目（A 仓）为主仓，把对方北京版（B 仓）的可核查资料、行为约定与验收方法整合进后端契约与数据层，消除「模型承诺但系统未执行」的失耦，确立行程表为对话内持久对象、用户强意图优先级与模式判断机制；分层组织全国粗粒度名录与演示城市细粒度数据，补齐普通地点入口、用时参考排线、天气与雨天备选；接入出处与授权台账、平台级信源统一调权、隐式画像与编辑记录强意图、机构首次知情授权与通用协议。界面呈现与视觉合作留待后续 feature（014），本 feature 先冻结前后端接缝契约。

## Technical Context

**Language/Version**: Python 3.13+（`pyproject.toml` 要求 `>=3.13`），Node 22+ 仅用于前端构建与契约测试，本 feature 不新增前端源码。

**Primary Dependencies**: FastAPI、SQLite（`sqlite3` 标准库）、现有 `app/services/conversation/` 编排、现有 `wtt_core` 纯计算内核、OpenAI 兼容模型封装；外部按需依赖为公开天气查询与可选精准路线服务，均须可插拔、可离线降级。

**Storage**: SQLite 单库（`app/core/db.py` 的 `SCHEMA` 幂等增量迁移），城市资料与静态资产随仓文件/城市包；会话内行程表与会话级坐标按会话生命周期维护，匿名会话不落库（宪法 III）。

**Testing**: pytest（离线全量回归 + 新增定向用例）、`web/tests/*.test.js` 与前端/接口契约基线不改或仅有意识 additive 更新；`tests/baseline/openapi-baseline.json` 冻结 50 路径；004 离线模拟评估与发布门禁用于新机制择优。

**Target Platform**: 单进程同源部署，后端托管前端构建产物；本机演示与课堂环境，默认零外部服务配额消耗。

**Project Type**: Web 服务（后端契约与数据层）。

**Performance Goals**: 默认离线路径不引入可感知延迟（单次请求不因新增状态注入或证据查询产生额外真实网络调用）；天气与精准路线查询有显式超时上限与缓存/降级。

**Constraints**: 宪法 v1.1.0 五条原则与质量关口；CI 默认零真实模型调用、零真实外部服务配额、零真实业务库读写；两仓无项目级 LICENSE，真实素材与代码移植须授权先行；不破坏 7 个前端入口文件名契约与现有 OpenAPI 基线的非预期变更。

**Scale/Scope**: 全国粗粒度静态名录 + 北京/成都/上海三座演示城市细粒度资料；6 个功能域的后端部分，共 24 条功能需求、9 条可测成功标准。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 宪法条款 | 检查结论 | 说明 |
|---|---|---|
| I. 业务规则内聚，入口只做编排 | 通过 | 新增规则下沉到 `app/services/` 对应主责模块，路由只校验、调用与组装；行程表与强意图判定归 `conversation`，城市包归 `city_pack`，证据归 `evidence`，画像归 `long_term_memory`，机构归 `agent_protocols`/`agent_runtime`。 |
| II. 模型负责表达，代码负责约束 | 通过 | 每轮保持画像抽取与回复生成两次独立调用；模式判断与语义抽取为模型职责，输出仅作候选/建议，强意图、敏感闸、值域与归属硬校验由代码执行；行程排序保持确定性，模型只做叙述。 |
| III. 隔离与隐私默认安全 | 通过 | 用户资产带 `user_id`，机构带 `team_id`，城市按名称与城市组合隔离；会话级坐标与行程表不静默长期保存；行为事件不存对话原文；密钥只经 `.env`；机构外发默认不携带个性化数据。 |
| IV. 契约先行，写域互斥，离线可验 | 通过 | 先冻结 `contracts/integration-contracts.md` 与 OpenAPI additive 基线，再并行实现；共享文件由单一负责人收口；三层测试分层与宪法第 6 条真实模型验收证据/人批豁免保持；每个用户故事有离线可独立回归。 |
| V. 共享内核克制，实验提取转正 | 通过 | 不扩张 `wtt_core/`，纯计算增量先在生产模块验证；调研与只读核对结论留档 `docs/research/`，不把实验目录整搬入生产。 |
| Additional Constraints | 通过 | 保持单进程同源部署、现有 FastAPI/SQLite/Vite 多页/Leaflet 技术栈；本 feature 不改前端源码与 7 入口契约；不提交 `.env`、数据库或原始研究数据。 |
| Quality Gates 1–9 | 通过（含一项人侧前置） | 走 Spec Kit 链；启动门任务书待人显式批准；不建 worktree；实现→coder、验收→reviewer；真实模型验收按宪法报成本获批或人批豁免；**宪法 v1.1.0 II 的「用户确认门禁」口径需人同步修订为「隐式自动写入 + 画像文档可检查/局部改/清空/关闭」**，orchestrator 不代改宪法。 |

**Post-Design Re-Check**: 见下方「Constitution Check（设计后复核）」，无新增违规，无需 Complexity Tracking 例外。

## Project Structure

### Documentation (this feature)

```text
specs/013-two-repo-integration/
├── plan.md              # 本文件
├── research.md          # Phase 0 输出
├── data-model.md        # Phase 1 输出
├── quickstart.md        # Phase 1 输出
├── contracts/
│   └── integration-contracts.md  # Phase 1 输出（前后端接缝与公开契约）
├── checklists/
│   └── requirements.md  # /speckit.specify 质量清单
└── tasks.md             # /speckit.tasks 输出（本命令不创建）
```

### Source Code (repository root)

```text
app/
├── main.py                       # 应用装配（共享文件，单一负责人收口）
├── core/
│   ├── config.py                 # 环境变量与策略开关（共享）
│   └── db.py                     # SQLite SCHEMA 与幂等迁移（共享）
├── routers/
│   ├── chat.py                   # 对话入口（共享，接缝契约）
│   ├── itinerary.py              # 行程入口（共享，接缝契约）
│   ├── evidence.py               # 证据与在线来源入口
│   ├── memories.py               # 长期记忆与画像文档入口
│   ├── agents.py                 # 机构智能体与授权入口
│   ├── session_profile.py        # 会话画像与已获知信息入口
│   └── pages.py                  # 页面契约（本 feature 不改）
├── services/
│   ├── conversation/             # 编排、策略、画像、纠正、已知信息、模拟评估
│   │   ├── orchestrator.py
│   │   ├── policies.py
│   │   ├── guidance.py
│   │   ├── profile.py
│   │   ├── corrections.py
│   │   ├── known_info.py
│   │   ├── models.py
│   │   ├── store.py
│   │   └── simulation/
│   ├── city_pack.py              # 城市包校验（普通地点入口）
│   ├── cities.py                 # 城市数据访问
│   ├── itinerary.py              # 行程编排（确定性排序）
│   ├── itinerary_flow.py         # 行程流程
│   ├── route_estimate.py         # 用时参考与外部精准路线可插拔
│   ├── evidence.py               # 证据与交叉验证
│   ├── source_feedback.py        # 平台级信源权重与发布门禁
│   ├── web_search.py             # 在线来源适配器
│   ├── long_term_memory.py       # 画像自动写入与编辑记录
│   ├── agent_protocols.py        # 通用协议适配
│   ├── agent_runtime.py          # 机构调用与授权
│   ├── agent_testbench.py        # 演示态三态模拟
│   └── llm.py                    # 模型封装
└── scripts/                      # 数据导入与评估 CLI

tests/
├── test_*.py                     # 后端离线回归与新增定向用例
├── baseline/openapi-baseline.json
└── sim-output/
specs/013-two-repo-integration/
```

**Structure Decision**: 沿用现有单项目 Web 服务结构（Option 1 + 现有 `web/` 构建产物目录），不新增顶层项目、不引入 React 或第二套前端；本 feature 的写域集中在 `app/core/`、`app/routers/`、`app/services/`、`tests/` 与 Spec Kit 产物，前端目录 `web/` 只读（契约基线守门）。

## Constitution Check（设计后复核）

| 复核项 | 结论 |
|---|---|
| 设计是否引入违反宪法的新外部服务或跨域部署 | 无；天气与精准路线均为可插拔、可离线降级的可选依赖，保持单进程同源。 |
| 契约是否先冻结再实现 | 是；`contracts/integration-contracts.md` 在 `tasks.md` 之前产出，OpenAPI 变更限定 additive。 |
| 共享文件写域是否唯一 | 是；`app/core/db.py`、`app/core/config.py`、`app/main.py`、共享路由与 OpenAPI baseline 由单一负责人收口。 |
| 离线可验与三层测试是否保持 | 是；所有新增机制均有离线模拟用例与发布门禁，真模型验收按宪法报成本获批或人批豁免。 |
| 数据隔离与隐私边界是否保持 | 是；会话级坐标与行程表不长期静默保存，机构外发默认不携带画像，编辑记录可查可清空。 |

## Complexity Tracking

无宪法违规需要例外说明。唯一人侧前置是宪法 v1.1.0 II「用户确认门禁」口径需人同步修订，已列入 Assumptions 与 Constitution Check，不由本计划代改。
