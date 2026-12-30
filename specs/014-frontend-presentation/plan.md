# Implementation Plan: 前端呈现与体验收口（014）

**Branch**: `014-frontend-presentation` | **Date**: 2026-12-30 | **Spec**: [spec.md](./spec.md)

## Summary

以本项目现有网页为唯一代码基座，把 013 已验收的后端能力呈现在用户可操作的界面上：行程生成/重新生成入口、拖拽改序与确认请示、非任务式自然聊天、md 画像渲染与局部编辑、会话级位置与雨天备选预览、出处与视频外链、机构首次知情授权弹层；同时全修既有前端缺陷与视觉残留。不迁移对方前端代码、不换框架、不合并两套前端、不改 013 已验收的后端行为与公开接口契约。

## Technical Context

**Language/Version**: 原生 JavaScript（ES Modules）+ CSS，无 TypeScript 编译层；`web/package.json` 版本 0.8.0。

**Primary Dependencies**: Vite 5.4.x 构建、Leaflet 1.9.4（本地异步分包，无外链 CDN）；无 React、无前端框架替换。

**Storage**: 前端不新增持久化存储；会话状态由后端托管，画像文档、编辑记录、位置与行程表均经既有接口读写，临时 UI 状态仅存在于页面生命周期内（匿名会话不落库，宪法 III）。

**Testing**: `pnpm --dir web build`、`node --test web/tests/*.test.js`、`tests/test_frontend_contract.py` 与 `tests/test_openapi_contract.py`、全量 `pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`；人工验收不预设台词、步骤与预期结果。

**Target Platform**: 单进程同源部署，后端托管 `web/dist`；桌面浏览器为主，窄屏与移动端保持可用（宪法 Additional Constraints 第 1 条）。

**Project Type**: Web 应用前端呈现层（多页应用，7 个固定入口）。

**Performance Goals**: 保持现有首屏与构建体积（Leaflet 本地异步分包 gzip 约 42.57 KiB）；新增控件不引入外部 CDN 或阻塞首屏的资源；交互反馈即时，不因后端附属能力失败而卡住主流程。

**Constraints**: 宪法 v1.1.0 五条原则；7 个前端入口文件名契约（`index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html`）与 `assets/` 挂载不变；接口仅 additive；不接真实地图瓦片与未授权图片；自动记录总闸与高德精准路线默认关闭，页面如实反映；质量门禁不降。

**Scale/Scope**: 7 个入口中的聊天页、个人页、发现/景点页及相关公共样式与脚本；13 条前端功能要求、4 个用户故事、8 条可测成功标准。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 宪法条款 | 检查结论 | 说明 |
|---|---|---|
| I. 业务规则内聚，入口只做编排 | 通过 | 014 只做呈现与交互编排，业务规则与硬校验仍由 013 后端服务执行；前端不自行决定授权、强意图优先级或画像写入。 |
| II. 模型负责表达，代码负责约束 | 通过 | 模式判断与语义抽取由模型给出，代码硬校验与确认门禁在后端；前端只如实渲染判断结果与请示，不绕过确认。 |
| III. 隔离与隐私默认安全 | 通过 | 身份取服务端登录态，位置与画像按用户隔离；前端不缓存敏感原文、不把编辑记录全文送入模型；文本与 md 渲染转义防注入。 |
| IV. 契约先行，写域互斥，离线可验 | 通过 | 以 `specs/013-two-repo-integration/contracts/integration-contracts.md` 为冻结接缝；前端写域按文件族拆包互斥；全部新增交互有离线单测与契约回归。 |
| V. 共享内核克制，实验提取转正 | 通过 | 不向 `wtt_core/` 加符号，不整搬对方前端或实验目录。 |
| Additional Constraints | 通过 | 单进程同源部署、现有 Vite MPA/Leaflet 技术栈、7 入口与 `assets/` 契约、不提交 `.env` 与密钥，全部保持。 |
| Quality Gates 1–9 | 通过 | 走 Spec Kit 链；启动门任务书待人显式批准；共享文件按单一负责人收口；实现→coder、验收→reviewer；离线 CI 与人工验收分层，人工验收不预设。 |

**Post-Design Re-Check**: 见下方「Constitution Check（设计后复核）」。

## Project Structure

### Documentation (this feature)

```text
specs/014-frontend-presentation/
├── plan.md              # 本文件
├── research.md          # Phase 0 输出
├── data-model.md        # Phase 1 输出
├── contracts/
│   └── frontend-presentation-contracts.md  # Phase 1 输出
├── quickstart.md        # Phase 1 输出
├── checklists/
│   ├── requirements.md               # /speckit.specify 质量清单
│   └── six-domain-decisions-20261230.md  # 六域拍板快照
└── tasks.md             # /speckit.tasks 输出（本命令不创建）
```

### Source Code (repository root)

```text
web/
├── chat.html / me.html / index.html / login.html / console.html / console-denied.html / admin.html
├── package.json / pnpm-lock.yaml / vite.config.js
├── src/
│   ├── app.js                # 对话主逻辑、发送/重试、模式与动作呈现
│   ├── g4-cards.js / g4.css  # 卡片类型注册表、动机卡、确认锁、行程时间线
│   ├── trip-view.js / trip-map.js / trip-model.js / walk-view.js / walks.js  # 行程列表、地图与拖拽
│   ├── known-info.js / known-info.css  # 已获知信息清单（含既有吞错缺陷）
│   ├── memory-panel.js / memory-panel.css / me.js / me.css  # 画像文档与编辑记录
│   ├── evidence.js / evidence.css / browse.js / browse.css / discover.css  # 出处、分歧、视频外链
│   ├── place-images.js / style.css / login.js / login.css / console.js / console.css
│   └── art/                  # 本地插画
├── tests/                    # Node 前端单测（web/tests/*.test.js）
└── dist/                     # 构建产物，由后端托管
tests/
├── test_frontend_contract.py # 7 入口与 assets 契约
└── test_openapi_contract.py  # 接口基线
```

**Structure Decision**: 沿用现有单项目 Web 前端结构，不新建顶层项目、不引入 React 或第二套前端；写域集中在 `web/src/`、`web/tests/` 与 `web/*.css`，后端只读。

## Constitution Check（设计后复核）

| 复核项 | 结论 |
|---|---|
| 是否引入新外部服务、跨域部署或外部 CDN | 无；新增控件复用现有同源接口，按需定位与外链视频均由用户主动触发。 |
| 契约是否先冻结再实现 | 是；以 013 冻结接缝与 `contracts/frontend-presentation-contracts.md` 为准，接口仅 additive。 |
| 共享文件写域是否唯一 | 是；`web/src/app.js`、`style.css`、`g4.css`、`tests/baseline/openapi-baseline.json` 等共享文件各由单一负责人收口。 |
| 离线可验与三层测试是否保持 | 是；前端单测、生产构建、契约测试与全量回归按门禁执行，不删旧断言。 |
| 隐私与授权边界是否保持 | 是；拒绝后零外发，画像编辑与位置按用户隔离，渲染转义，不擅自开启自动记录或精准路线。 |

## Complexity Tracking

无宪法违规需要例外说明。自动记录总闸与高德精准路线保持默认关闭，属已定保留项，非违规例外。
