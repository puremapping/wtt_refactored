# Contracts: 核心链路质量加固

**Feature**: `002-core-quality-hardening` | **Date**: 2026-12-24

本文件记录本特性必须保持或新增的内部行为契约与不可破坏边界。**不涉及 HTTP 路径、请求/响应字段、OpenAPI baseline、前端 7 页契约或数据库 schema 变更**；`tests/baseline/openapi-baseline.json` 必须保持字节不变。

## C1. 叙述校验与降级（US1 / M4）

- `_verify_narrative(text: str, stops: list) -> tuple[bool, list[str]]`
  - 空文本返回 `(True, [])`。
  - 含景点特征后缀的虚构地点，即使与真实站点相邻/同处一个候选片段，也必须被报告。
  - 既有正例（干净叙述、真实全称/简称、BUG-10 上下文粘连）不得误报。
  - `suspects` 最多 5 项。
- `narrate(itinerary_dict: dict, motivation: str, llm=None, profile: dict = None) -> str`
  - 首次输出非空且校验通过：返回首次输出，LLM 调用 1 次。
  - 首次为空或校验失败：最多重试 1 次；重试合格返回重试结果（总调用 2 次）。
  - 重试仍为空/不合格：返回确定性安全叙述，只含真实站点信息，不含已知虚构地点。
  - 签名、返回类型、现有 `/api/itinerary*` 响应结构不变。
- 离线约束：测试只注入假 LLM，不访问真实模型。

## C2. 推荐服务（US2 / M3）

- `score_one(item: Scored, motivation: str, intensity: int) -> Scored`
  - 强度按 `data-model.md` 归一化后计算；不修改输入动机/城市数据。
- `recommend(motivation: str, intensity: int = 3, top_k: int = 10, city: str = None) -> list[Scored]`
  - 归一化规则见 `data-model.md` §2。
  - 返回条目每条至少 1 条非空 `reasons`。
  - `score_breakdown` 与 `score` 误差 < 1e-3；`to_dict()` 字段集合保持既有契约。
  - 相同数据与参数下排序稳定；并列规则显式且不依赖数据库返回顺序。
  - 未知城市/非法 `top_k` 返回空列表，不抛异常；空白城市视为不限城市。
- 既有 `/api/recommend` 请求/响应字段不变。

## C3. 外部智能体（US3 / M5）

- 创建/更新/发布：
  - 外部地址仅允许 `http`/`https` 且 `hostname` 非空。
  - 创建/更新非法地址：`ValueError` → HTTP 400 结构化 `{"error": ...}`。
  - 发布准入返回 `{"ok": False, "error": ...}`，包含调用地址问题。
- `ExternalAgent.answer(question: str, context: dict | None = None) -> Answer`
  - 非法存量地址：直接 `degraded=True`，opener 调用次数为 0。
  - 响应体超过 1 MiB：`degraded=True`，不解析/不透传原文。
  - 超时、HTTP 错误、网络错误、解析异常、空响应：`degraded=True`，不抛异常。
  - `reason` 不含配置的 `auth` 明文；HTTP 错误正文最多保留 200 字符后再脱敏。
  - 正常 generic/Dify 响应、默认 20 秒超时、`{"answer": ""}` 退回原文的既有测试语义保持。
  - Coze 的“未验证”标签/描述保持不变。

## C4. 分析服务（US4 / M7）

- `overview(days=30)`、`motivation_dist(days=30)`、`funnel(days=30)`、`event_counts(days=30)`、`user_activity(days=30, limit=20)`、`modification_stats(days=30)`、`report(days=30)`
  - 统一天数归一化：合法 `1..3650`；非法/非正默认 30；超上限截断 3650。
  - 空库、畸形 `sessions.profile`、畸形 `events.payload` 不抛异常；合法行统计正确。
  - 返回字段名与嵌套结构保持既有契约；零分母比率返回 0。
- 管理接口鉴权行为（`ADMIN_TOKEN`、`X-Admin-Token` 优先、兼容 query token）不变。

## C5. 下游讲解上下文（US5 / M8）

- `select_guide_version(profile: dict) -> dict`、`build_system_prompt(profile: dict, guide: dict, abstract: str = "") -> str`、`mapping_table() -> list[dict]`
  - 列表字段接受单字符串/列表/元组；单字符串不拆字；过滤空值、占位词、非字符串、重复项。
  - prompt 中真实 `BEGIN/END VISITOR CONTEXT` 边界各出现 1 次；用户值/概括不能伪造新边界或通过换行注入指令段。
  - `summary` 永不进入 prompt。
  - 保留数据不是指令、知识库优先级、avoid 硬约束、不增删站点、AI 标识等声明。
  - `FIELD_USE` 无重复键并覆盖全部 `PROFILE_FIELDS`。
- `GET /api/context` 响应 schema `wtt.context/v0.2` 与字段集合保持既有契约：
  - 仍不含 `summary`/用户原话，任何查询参数不可打开。
  - 畸形列表不会导致概括按字符拆分；稀薄/占位画像退回通用版。

## C6. 测试隔离（F0）

- 所有 pytest 测试默认使用临时 `DB_PATH`；仓库 `data/wtt.db` 在测试运行前后不存在或字节不变。
- 显式 `tmp_db` 的测试行为与原有断言不变。
- 默认测试零真实 LLM/网络/配额调用；全量离线回归命令：
  - `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -q`
  - `node --test web/tests/walks.test.js`
  - `cd web && pnpm build`
