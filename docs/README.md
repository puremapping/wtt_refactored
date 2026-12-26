# docs/ — 文档索引

> 这个目录放什么、哪份该先读、哪份已归档。

## 该先读的

| 文件 | 讲什么 | 谁看 |
|---|---|---|
| `decisions.md` | **决策记录**：为什么这么设计，哪些方案被否了 | 改核心逻辑前必读 |
| `DESIGN-*.md` | 分模块设计（见下） | 改对应模块时 |
| `research/` | 调研报告（竞品、数据源、技术方案） | 做相关决策前 |
| `reference/` | PRD 与竞品分析 | 了解产品意图 |

## 设计文档

| 文件 | 内容 |
|---|---|
| `design/DESIGN-conversation-itinerary-loop.md` | 对话-行程闭环（v0.3）：AI 主动生成行程、修改需确认 |
| `design/DESIGN-three-pages.md` | 三页式产品 + 身份系统（v0.7）：浏览/对话/个人、person\|agency |
| `design/DESIGN-user-system.md` | 用户系统与行为分析（v0.4）：登录、匿名政策、事件留痕 |
| `design/INFORMATION-ARCHITECTURE.md` | 信息组织与标签体系 |
| `design/NAVIGATION-AND-TAGS.md` | 导航与标签设计 |
| `design/DEVELOPER-MODULE-MAP.md` | 开发者模块写者矩阵与契约清单：9 模块卡、写者矩阵、契约/不变量、三条轻量导航 |
| `design/sse-streaming-design.md` | SSE 流式方案（6 步重构、契约变更） |
| `design/DESIGN-city-data-pack.md` | 城市官方数据包规范：目录与 manifest、三类 CSV 字段校验、错误码与 ValidationReport、离线统一导入与多城隔离 |
| `design/DESIGN-source-evidence.md` | 多源证据模型与交叉验证规范：字段值域与 13 错误码、单表 upsert 原子导入、主客观交叉验证、只读 API/侧栏面板与模型喂料 |
| `design/DESIGN-source-search.md` | 在线多源搜索与真实来源接入规范：Tavily 适配器与 `OnlineCitation` 9 键、可信度/结论确定性规则、6h 内存缓存与 5 降级码、`GET /api/evidence/search` + `POST /api/evidence/online-import`、`source_kind="web"` 在线证据映射、对话 `web_search` 闸门 G1–G7、前端联网区与 `wtt:chat-result` 事件 |
| `design/DESIGN-source-feedback.md` | 信源反馈与优先级学习（防茧房）规范：信源键归一化与主体隔离、三态幂等反馈与原因白名单、半衰期有界权重公式、模型代表冲突覆盖与探索保底、4 个反馈/优先级操作与前端 6 纯函数及时间口径 |
| `design/DESIGN-long-term-memory.md` | 长期记忆候选与确认机制规范（010）：4 字段有界值域与敏感双闸、候选表 9 列 / 记忆表 8 列（Memory 接口输出 9 键）与三态幂等状态机、来源证据片段、7 个 HTTP 操作（4 path）与写限流、前端 6 纯函数与 `web/me.html` 挂载（只维护 web/，回落目录已回退/删除） |

## research/ — 调研

**产品与竞品**：`ai-travel-competitive-landscape.md`（赛道盘点）、`competitor-interaction-review.md`（逐产品交互拆解）、`layla-judgments-by-zephyr.md`（阿哲亲测判断）、`conversational-motivation-research.md`、`conversational-guidance-patterns.md`、`engagement-and-progression.md`

**技术方案**：`generative-ui-landscape.md`（生成式 UI 12 产品）、`interactive-video-concept-and-feasibility.md`（交互式视频四方向）、`waiting-and-process-visibility.md`、`lowcode-agent-platform-survey.md`、`coze-studio-hands-on.md`、`reusable-assets.md`、`arxiv-findings.md`、`itinera-verification.md`

**数据与评估**：`data-sources-report.md`、`eval-methods.md`、`quality-and-feasibility-evaluation.md`、`analysis-verification.md`、`eval_metrics_probe.py`（可跑脚本）

## reference/ — 需求与背景

| 文件 | 内容 |
|---|---|
| `PRD.md` | 产品需求文档 V1.2 |
| `analysis.md` | 竞品与学术支撑 |
| `sentences/sentences.txt` | 语料 |

## archive/ — 归档（不再维护）

| 路径 | 是什么 | 状态 |
|---|---|---|
| `archive/REFACTOR_PLAN.md` | v0.8 重构计划（12 个修复项、验收单） | 已完成，留作历史 |

## 写作约定

- 新建文档放进对应子目录，不放 `docs/` 根
- 调研类只追加不改写；设计类改动要同步 `decisions.md`（若是「选了 A 否了 B」型的决策）
- 归档目录的东西不再更新，新内容写回上面四个活目录
