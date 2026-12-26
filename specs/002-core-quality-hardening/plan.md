# Implementation Plan: 核心链路质量加固

**Branch**: `002-core-quality-hardening` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

**Note**: This plan covers the Phase 1 parallel hardening package: five independent single-module stories plus one F0 test-isolation prerequisite.

## Summary

在不改变公开 HTTP 契约、数据库 schema 与前端 7 页契约的前提下，对五条互不重叠的核心链路做离线可验的质量与安全加固：

1. **M4 叙述防线**：修复“真实站名相邻夹带虚构地点被放过”的校验盲区，重写仍失败时返回确定性安全叙述而非已知含幻觉原文。
2. **M3 推荐健壮性**：统一强度/城市/top_k 边界归一化，保证每条推荐有可读理由、分项与总分一致、排序可复现。
3. **M5 外部智能体安全容错**：限制外部调用地址为合法 http/https、限制响应大小、错误原因不泄露鉴权凭证、非法存量地址运行期直接降级。
4. **M7 分析看板健壮性**：统一天数窗口归一化，畸形 profile/payload JSON 不使报告崩溃，合法统计不受影响。
5. **M8 下游上下文净化**：规范化畸形列表字段、净化上下文边界/换行注入、保持 `summary` 原话结构性不外发。
6. **F0 前置**：让默认测试套件不再在仓库创建 `data/wtt.db`，保证测试隔离。

全部改动位于 service / 纯函数层（M5 仅增加路由校验错误映射），无新依赖、无真实外部调用、写域互斥，可在同一阶段并行派发。

## Technical Context

**Language/Version**: Python >=3.13（基线环境 `uv sync` 解析为 CPython 3.14.7）；Node.js 24 仅用于运行既有前端测试，本次不改前端

**Primary Dependencies**: FastAPI、pytest、标准库 `urllib.parse` / `urllib.request` / `sqlite3` / `json` / `re`；miniapp 使用 FastAPI `TestClient`；不新增第三方依赖

**Storage**: SQLite 临时测试库（`tmp_db` / autouse 隔离库）；无 schema 迁移、无新增表/列

**Testing**: pytest 离线测试（新增 5 个模块专属测试文件）；既有 `tests/` 与 `products/miniapp/mvp/tests/` 全量回归；`node --test web/tests/walks.test.js` 与 `pnpm build` 作为未受影响契约回归

**Target Platform**: 本地单进程同源 Web 服务（Windows PowerShell 开发环境；代码保持跨平台）

**Project Type**: Web 应用（后端服务 + 多页前端）与下游小程序平台桩

**Performance Goals**: 叙述最多 2 次模型调用后降级；外部响应上限 1 MiB；推荐排序保持 `O(n log n)`；分析查询在现有规模下无新增 N+1

**Constraints**: 默认测试零真实 LLM/网络/配额/真实库副作用；不改 OpenAPI baseline、DB schema、前端页面契约；既有测试不得删改削弱；各故事写域互斥；不创建 worktree

**Scale/Scope**: 5 个业务模块故事 + 1 个 F0 前置任务，共 6 个写域、约 7 个生产文件与 6 个新增/修改测试文件

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。所有业务规则在 `app/services/*` 与 miniapp `prompt_injection.py` 内实现；M5 路由仅把 `ValueError` 映射为 400；不新增跨模块私有依赖。
- **II. 模型负责表达，代码负责约束**：PASS。叙述校验与安全降级由确定性代码执行；推荐排序、理由与分项确定性可复算；不改动提示词作为唯一防线的路径。
- **III. 隔离与隐私默认安全**：PASS。M5 限制 URL 协议与响应大小并脱敏鉴权凭证；M8 净化上下文边界并维持 `summary` 原话不出平台；F0 阻止测试写入真实默认库；分析不记录原始对话内容。
- **IV. 契约先行，写域互斥，离线可验**：PASS。不改任何公开契约；5 个故事写域两两不相交；新测试使用独立新文件；全部验证离线、零真实外部调用。
- **V. 共享内核克制，实验提取转正**：PASS。不修改 `wtt_core`、不搬运实验目录；miniapp 继续只通过 `wtt_core` 与自身平台模块工作。

**Post-Design Re-check**：Phase 1 设计产物（research/data-model/contracts/quickstart）完成后再次核对，仍全部 PASS，无 Complexity Tracking 条目。

## Project Structure

### Documentation (this feature)

```text
specs/002-core-quality-hardening/
├── plan.md              # 本文件
├── research.md          # Phase 0：关键实现取舍与理由
├── data-model.md        # Phase 1：实体、字段约束与不变量
├── quickstart.md        # Phase 1：离线验证指南
├── contracts/
│   └── quality-hardening-contracts.md  # 内部契约与不变边界（无 HTTP 契约变更）
├── checklists/
│   └── requirements.md  # 规格质量检查表
└── tasks.md             # /speckit.tasks 输出（本阶段不创建）
```

### Source Code (repository root)

```text
app/
├── services/
│   ├── narrative.py                 # US1/M4：校验边界修复 + 安全降级（修改）
│   ├── recommend.py                 # US2/M3：输入归一化 + 理由/分项一致性 + 稳定排序（修改）
│   ├── agents.py                    # US3/M5：创建/更新/发布地址协议校验（修改）
│   ├── agent_runtime.py             # US3/M5：运行期地址校验、响应上限、错误脱敏（修改）
│   └── analytics.py                 # US4/M7：天数归一化 + 脏 JSON 安全处理（修改）
└── routers/
    └── agents.py                    # US3/M5：更新接口 ValueError → 400（修改）

products/miniapp/mvp/
├── platform/
│   ├── prompt_injection.py          # US5/M8：列表规范化 + 边界净化 + 重复键修复（修改）
│   └── server.py                    # US5/M8：导出前规范化画像，保护 profile_summary/响应（修改）
└── tests/
    └── test_context_hardening.py    # US5/M8 新增测试

tests/
├── conftest.py                      # F0 前置：autouse 默认 DB 隔离（修改）
├── test_narrative_guard.py          # US1/M4 新增测试
├── test_recommend_hardening.py      # US2/M3 新增测试
├── test_external_agent_hardening.py # US3/M5 新增测试
└── test_analytics_robustness.py     # US4/M7 新增测试
```

**Structure Decision**：沿用仓库既有单仓库多工作区结构；不新增目录、不改前端/数据库/接口基线。每个故事严格限定在自己的文件白名单内，新增测试文件互不重名，F0 前置只改 `tests/conftest.py`。

## Complexity Tracking

> 无宪法违规，无需填写。
