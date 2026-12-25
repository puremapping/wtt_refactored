# Phase 1 Data Model: 信源反馈与优先级学习（防茧房）

> 本文是字段约束与纯函数签名的**权威来源**。任务书引用约束时使用 `Entity.field` 精确引用（见各节表格「Entity.field」列）。测试全部使用 `tmp_db` 临时库或注入内存存储与 `now` 时钟，不写真实 `data/wtt.db`。

## 1. 配置项（`app/core/config.py` additive）

| 常量 / Entity.field | 默认值 | 类型 | 说明 |
|---|---|---|---|
| `Config.SOURCE_FEEDBACK_MIN_WEIGHT`（env `SOURCE_FEEDBACK_MIN_WEIGHT`） | `0.6` | float | 偏好权重因子下限（>0） |
| `Config.SOURCE_FEEDBACK_MAX_WEIGHT`（env `SOURCE_FEEDBACK_MAX_WEIGHT`） | `1.8` | float | 偏好权重因子上限 |
| `Config.SOURCE_FEEDBACK_STEP`（env `SOURCE_FEEDBACK_STEP`） | `0.1` | float | 每单位净贡献对权重因子的线性步长 |
| `Config.SOURCE_FEEDBACK_HALF_LIFE_DAYS`（env `SOURCE_FEEDBACK_HALF_LIFE_DAYS`） | `30` | float | 反馈贡献衰减半衰期（天） |
| `Config.SOURCE_FEEDBACK_ANON_TTL_SECONDS`（env `SOURCE_FEEDBACK_ANON_TTL_SECONDS`） | `86400` | int | 匿名反馈在内存中的滑动 TTL（秒） |
| `Config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN`（env `SOURCE_FEEDBACK_RATE_ANON_PER_MIN`） | `20` | int | 匿名写反馈/重置每分钟上限 |
| `Config.SOURCE_FEEDBACK_RATE_USER_PER_MIN`（env `SOURCE_FEEDBACK_RATE_USER_PER_MIN`） | `60` | int | 登录用户写反馈/重置每分钟上限 |

- 配置读取用 `float(os.environ.get(...))` / `int(...)`；服务/纯函数默认参数在调用时动态读 `config` 属性（方便测试 monkeypatch）。

## 2. 反馈主体、信源键与反馈记录

### 2.1 反馈主体（`FeedbackSubject`）

| Entity.field | 类型 / 约束 |
|---|---|
| `FeedbackSubject.kind` | `"user"`（登录）或 `"anon"`（匿名），不接受其他值 |
| `FeedbackSubject.id` | `kind="user"` 时为用户 ID 字符串（取自 `current_user_optional` 的 `user["id"]`）；`kind="anon"` 时为请求头 `X-Feedback-Anon-Id` 的值，必须匹配 `^[A-Za-z0-9_-]{8,64}$` |
| `FeedbackSubject.key` | 内部统一字符串：`f"user:{id}"` 或 `f"anon:{id}"` |

- 匿名 `anon_id` 校验失败或缺失：写接口（POST feedback / reset）返回 **400**，`detail` 为可读字符串（测试断言状态码与「未写库」；`detail` 不返回 Key/堆栈）；读接口（GET feedback / GET priorities）匿名 header 缺失或非法时按「空匿名主体」处理返回空权重（200，不 400，便于前端首次未生成 ID 时直接拉取）。

### 2.2 信源键（`source_key`）

- 后端 `source_key_for(source_url, source_kind, source_name) -> str` 与前端 `sourceKeyFromCitation(citation) -> string` **同一规则**：
  1. 若 `source_url` 为字符串且解析为合法 `http`/`https` URL、含非空 hostname：取小写 hostname、去掉开头的 `www.` → `"domain:" + host`（hostname 不含端口；`https://WWW.Example.COM:8443/a` 解析 hostname 为 `example.com`——注意带非默认端口时不含端口，前后端一致：JS `new URL(u).hostname` 也不含端口）。
  2. 否则返回 `"kind:" + str(source_kind or "").strip() + ":" + str(source_name or "").strip()`。
- 示例：`https://www.example.com/a?x=1` → `domain:example.com`；`https://WLT.SC.GOV.CN/list` → `domain:wlt.sc.gov.cn`；空 URL + `source_kind="official"`, `source_name="四川文旅厅"` → `kind:official:四川文旅厅`。

| Entity.field | 类型 / 约束 |
|---|---|
| `SourceFeedback.source_key` | str，`len(strip) >= 1` 且 `<= 200`，不含控制字符（`\x00`–`\x1f`）；可由请求直接传 `source_key`，或由 `evidence_id` 查到证据后推导 |
| `SourceFeedback.evidence_id` | 可选 int（请求输入）；若提供须在 `evidence_records` 中存在，否则 **400**；同时传 `source_key` 与 `evidence_id` 时以 `source_key` 为准（忽略不一致的 evidence_id） |

### 2.3 数据表 `source_feedback`（仅登录用户行）

在 `app/core/db.py` 的 `SCHEMA` 末尾追加：

```sql
CREATE TABLE IF NOT EXISTS source_feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    source_key  TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    dimension   TEXT NOT NULL DEFAULT '*',
    value       TEXT NOT NULL,
    reason      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (user_id, source_key, dimension)
);
```

| Entity.field（列名 / 服务行字段） | 类型 / 约束 | 校验/语义 |
|---|---|---|
| `SourceFeedback.id` | int 自增主键 | 只读 |
| `SourceFeedback.user_id` | str 非空（登录主体 ID） | 所有 SQL 强制 `WHERE user_id=?`；匿名绝不写本表 |
| `SourceFeedback.source_key` | str | 见 §2.2（1–200 字符） |
| `SourceFeedback.source_kind` | str（冗余展示标签） | 由 `source_key` 前缀或查到的证据带出；直接传 `source_key` 时可空字符串 `""` |
| `SourceFeedback.source_name` | str（冗余展示名） | 由查到的证据带出或默认取 `source_key`；≤100 截断 |
| `SourceFeedback.dimension` | str | 默认 `"*"`，或属于 `evidence.DIMENSIONS` 的键；其他值 **400** |
| `SourceFeedback.value` | str | 持久化列只存 `"up"` 或 `"down"`（`"clear"` 不写入/删除行，不存 value=`clear`）；请求可传 `up`/`down`/`clear`，其他值 **400** |
| `SourceFeedback.reason` | str | `""` 或属于 `REASON_LABELS` 的键；其他值 **400** |
| `SourceFeedback.created_at` | str ISO 秒级时间 | 首次创建写入（UTC/服务端本地统一用 `datetime.now()` 的 ISO，与 007 `created_at` 风格一致） |
| `SourceFeedback.updated_at` | str ISO 秒级时间 | 首次创建或方向/reason 变化时更新；**重复提交完全相同的 `(value, reason)` 且不变化时不更新 `updated_at`**（防刷衰减时间） |

- 唯一约束：`UNIQUE (user_id, source_key, dimension)`。`clear` 执行 `DELETE FROM source_feedback WHERE user_id=? AND source_key=? AND dimension=?`（若请求带 `dimension` 默认 `*` 只删该维度作用域；重置接口另支持清空某信源全部作用域，见 §5）。

### 2.4 原因白名单（`REASON_LABELS`）

```python
REASON_LABELS = {
    "accurate": "信息准",
    "helpful": "有帮助",
    "spammy": "广告多",
    "outdated": "过时了",
    "unreliable": "不靠谱",
}
```

- `reason_label(code)`：`code` 空 → `""`；合法键 → 中文 label；未知（理论已被 400 拦住）→ `""`。

## 3. 权重公式与衰减（纯函数，在 `app/services/source_feedback.py`）

### 3.1 纯函数签名

- `compute_decay(age_seconds: float, half_life_seconds: float) -> float`：`age_seconds <= 0` → `1.0`；否则 `0.5 ** (age_seconds / half_life_seconds)`（`half_life_seconds <= 0` 时防御性返回 `1.0`）。
- `compute_weight(feedback_rows: list[dict], dimension: str = "*", *, now: datetime, min_w: float = None, max_w: float = None, step: float = None, half_life_days: float = None) -> float`：
  - 参数为 None 时动态读 §1 `config.SOURCE_FEEDBACK_*`；`half_life_seconds = half_life_days * 86400.0`。
  - 筛选行：`row["dimension"] == "*"`（全局）以及若 `dimension != "*"` 再包括 `row["dimension"] == dimension` 的行（`dimension=="*"` 只算 `"*"` 一次）。
  - 每行贡献：`sign = 1.0 if row["value"]=="up" else (-1.0 if row["value"]=="down" else 0.0)`；`age = max(0.0, (now - parse_iso(row["updated_at"])).total_seconds())`（`updated_at` 解析失败防御性按 `age=0`）；`net += sign * compute_decay(age, half_life_seconds)`。
  - `factor = min(max_w, max(min_w, 1.0 + step * net))`；若 `not rows`（匹配行数为 0）直接返回 `1.0`（浮点精确）。返回值 `round(factor, 6)` 以内或保持原生 float（测试用近似断言 `pytest.approx`）。
  - 默认 `min_w=0.6`、`max_w=1.8`、`step=0.1` → 有效线性区间 `net ∈ [-4, +8]`，越界截断平台期符合「正反馈不减、负反馈不增」。

| Entity.field | 类型 / 约束 |
|---|---|
| `WeightInput.dimension` | `"*"` 或合法维度 key |
| `WeightInput.half_life_seconds` | `half_life_days * 86400.0`，默认 `2592000.0`（30 天） |
| `WeightResult.weight` | float，`min_w <= weight <= max_w`，无匹配行精确 `1.0` |
| `WeightResult.direction` | 根据最近一条有效反馈或净方向给出摘要：`"up"`（权重>1）/`"down"`（权重<1）/`"none"`（权重==1）——对外 item 中按主体在该信源最新有效反馈行方向填 `"up"`/`"down"`，无行填 `"none"` |

### 3.2 对外反馈项（`FeedbackItem`，用于 `GET /api/evidence/feedback` 与写接口响应）

| Entity.field | 类型 / 约束 |
|---|---|
| `FeedbackItem.source_key` | str（§2.2） |
| `FeedbackItem.source_kind` | str |
| `FeedbackItem.source_name` | str |
| `FeedbackItem.dimension` | str（`"*"` 或维度 key） |
| `FeedbackItem.value` | `"up"` / `"down"` / `"clear"`（无反馈查看项或 clear 后响应为 `"none"` 也可——**冻结**：查看无记录项不放进 `items`；写接口 `clear` 后返回的 `item.value == "clear"`，`weight == 1.0`；`GET` 列表 `item.value ∈ {"up","down"}`） |
| `FeedbackItem.reason` | str（原因 code 或 `""`） |
| `FeedbackItem.reason_label` | str（中文原因 label 或 `""`） |
| `FeedbackItem.weight` | float（该作用域对应的权重因子：计算时把全局行与该维度行按 §3.1 合成——对 `dimension=="*"` 项，计算全局净贡献；对具体维度项，计算全局+该维度净贡献。前端展示单个信源时以所展示维度的 factor 或 `dimension=="*"` 全局项为准；优先级排序由后端 `GET /api/evidence/priorities` 精确计算，前端仅展示用 `weight`） |
| `FeedbackItem.preference_label` | str（由 `preference_label(weight)` 生成：`weight>1` → `"偏好提升（权重 1.20）"`，`weight<1` → `"偏好降低（权重 0.80）"`，约等于 1（`|w-1|<1e-9`）→ `""`） |
| `FeedbackItem.updated_at` | str ISO 或 `""`（无记录/clear 后为 `""`） |
| `FeedbackItem.reason_text` | str（可读理由说明，如 `"你标记为有用（信息准）"`、`"你标记为不靠谱"`、`"未反馈"`） |

## 4. 优先级排序、代表选取与探索保底（防茧房核心）

### 4.1 模型代表选取得分映射（`build_prompt_evidence_text` 的 `weights` 参数）

- `evidence.build_prompt_evidence_text(city: str, limit: int = 12, weights: dict | None = None) -> str`：
  - **`weights is None`**：执行原代码（`build_cross_checks` → `group` 循环 → 原 `_select_prompt_citations(group)` → `_format_prompt_citation`），输出与 007/008 **逐字相等**。
  - **`weights` 为 dict**：键为 `evidence_id`（int 或数字 str），值为偏好权重因子 float。对每个 group 调私有 `_select_prompt_citations_weighted(group, weights)`：
    - `factor(c)`：`weights.get(c.get("evidence_id"), weights.get(str(c.get("evidence_id")), 1.0))`，转 float 失败按 1.0。
    - **中性短路**：若所有 `citations` 的 `factor(c)` 与 1.0 之差的绝对值都 `< 1e-9` → 直接 `return _select_prompt_citations(group)`（保证传入全 1.0 map 也与原版结果完全一致）。
    - 非中性：计算 `ordered = sorted(enumerate(citations), key=lambda pair: (-factor(pair[1]), pair[0]))` 的纯索引顺序。
    - **冲突/多值分支**（`group["status"] in ("conflicting","divergent_opinion")` 或 `distinct_values` 数 >1）：
      1. 收集不同结论值列表 `distinct_values`（按原顺序）；按「该值所有引用中最大 factor 降序，原值顺序升序」排列这些值；
      2. 每个值取该值中 factor 最大（并列取原索引靠前）的 1 条引用作为代表，直到取满 `min(len(distinct_values), 4)` 个不同值 → 此阶段得到的 `selected` **至少覆盖前 4 个不同结论值（distinct_values ≤4 时覆盖 100%）**；
      3. 若还有剩余名额（目标总数 `target = min(len(citations), 4)`），先从未选引用中挑 **`source_kind` 尚未出现在 `selected` 中** 的候选（按 factor 降序、原索引升序）补足——**探索保底（补未出现的 `source_kind`）**；仍不满再按 `ordered` 顺序补足到 `target`。
    - **单一值/非冲突分支**：目标 `target = min(len(citations), 2)`：第 1 个取 `factor` 最大（并列原索引靠前）的引用；若还有第 2 个名额，优先从未选且 `source_kind != 第1个.source_kind` 的候选里取 `factor` 最大的（探索保底），没有不同 `source_kind` 时取剩余 `factor` 最大的。
  - 每个选出的 citation 仍调原 `_format_prompt_citation(c)`（其中含公开「可信度：高/中/低」、`时间：...（发布时间/采集整理时间/生效时间）`、`is_demo` 演示提示），行格式不变；标题/结尾来源约束文字与原版完全一致。
- 同文件同时新增公开辅助 `select_prompt_citations_for_group(group: dict, weights: dict | None = None) -> list[dict]`：`weights is None` 时委托 `_select_prompt_citations(group)`，否则返回 `_select_prompt_citations_weighted(group, weights)`；`build_prompt_evidence_text` 在 `weights` 分支内部调用同一私有函数，保证 `prompt_citation_ids` 与实际模型喂料选入完全一致（供 `source_feedback.py` 公开调用，不 import 私有符号）。
  - **不改** `cross_check_records` / `build_cross_checks` 的 `status`、计数或 `citations` 顺序。

### 4.2 展示排序纯函数（`source_feedback.py`）

- `sort_citations_by_weight(citations: list[dict], weight_of) -> list[dict]`：返回新列表（不改入参），长度与入参相同（一条不删），按 `(-float(weight_of(c)), 原索引)` 稳定排序；`weight_of` 为可调用对象或 dict（dict 键为 `evidence_id`，缺省 1.0）。
- `preference_label(weight: float) -> str`：规则同 §3.2（精确字符串）。
- 预览服务 `build_priority_view(groups: list[dict], weight_lookup_by_evidence) -> list[dict]`：每组复制原 group 字典（浅拷贝 + 新列表），保留全部原键（`citations` 原顺序列表不变），新增：
  - `priority_citations`：按 `sort_citations_by_weight` 排序后的列表，每项是 citation 浅拷贝并 additive 加 `preference_weight`（float）与 `preference_label`（str）；
  - `prompt_citation_ids`：调用 `evidence` 的同规则代表选取（后端用 `_select_prompt_citations_weighted` 同逻辑或公开 helper）得到的 `evidence_id` 列表（与模型喂料选入一致）。

| Entity.field | 类型 / 约束 |
|---|---|
| `PriorityCitation.preference_weight` | float，对应 citation 在当前主体下 `(全局+该维度)` 合成后的权重因子 |
| `PriorityCitation.preference_label` | str，`preference_label(weight)` 结果 |
| `PriorityGroup.priority_citations` | list，长度与 `group.citations` 完全相等（全量保留只重排），每个元素含 `preference_weight`/`preference_label` 附加键 |
| `PriorityGroup.prompt_citation_ids` | list[int]，模型代表选取的 `evidence_id` 列表（与 `build_prompt_evidence_text(..., weights=...)` 选入一致） |

### 4.3 模型喂料预览服务函数（`evidence.py` 内或 `source_feedback.py` 调公开函数）

- 在 `source_feedback.py` 提供 `build_subject_weight_map(city, subject_rows, *, now=None) -> dict`：对 `city` 下 `query_evidence` 的所有记录逐条计算 `factor = compute_weight(rows_for_source, record["dimension"], now=now)`，返回 `{record["id"]: factor}`。传给 `evidence.build_prompt_evidence_text(city, limit, weights=weight_map)` 即得到该主体的模型参考文本；无反馈时 `weight_map` 全为 1.0 或返回 `{}`（函数内部 `{}` 全 1.0 触发中性短路 → 与默认逐字相等）。测试需断言：无反馈主体下 `build_prompt_evidence_text(city, weights={})` == `build_prompt_evidence_text(city)` == 007 原版字符串。

## 5. HTTP 端点契约（追加在 `app/routers/evidence.py`，3 个新 path key / 4 个端点操作）

所有路由：参数非法/业务校验失败 → HTTP **400**（`detail` 为可读中文字符串或列表，不用 FastAPI 422——参数用 `Request`/`body: dict = Body(...)` 或 `str` 手动校验，与 008 风格一致）；限流超限 → **429** `{"detail":"请求太频繁，请稍后再试"}` 且**零写库**；响应均不写 `source_feedback`（除写端点本身）不改 `evidence_records`。

| 方法与路径 | 方法名 Entity.field / 参数 | 请求与校验 | 200 响应形状 | 错误码 |
|---|---|---|---|---|
| `GET /api/evidence/feedback` | `FeedbackListResponse.ok`（恒 True）、`FeedbackListResponse.items`（list[FeedbackItem]，按 `source_key, dimension` 排序）、`FeedbackListResponse.defaults`（dict：`min_weight`/`max_weight`/`step`/`half_life_days` 数值）；query：`source_key`（可选 str） | 登录取 `user["id"]`；匿名取 header `X-Feedback-Anon-Id`（缺失/非法按空主体 → `items=[]`）；有 `source_key` 时过滤 | `{"ok":true,"items":[FeedbackItem...],"defaults":{...}}` | 正常 200（内部 DB 异常不泄露栈） |
| `POST /api/evidence/feedback` | `FeedbackWriteRequest.source_key`、`FeedbackWriteRequest.evidence_id`、`FeedbackWriteRequest.value`、`FeedbackWriteRequest.dimension`、`FeedbackWriteRequest.reason`；响应 `FeedbackWriteResponse.ok`、`FeedbackWriteResponse.item`（FeedbackItem）、`FeedbackWriteResponse.cleared`（bool） | 先过限流（按当前主体/客户端 key）；body 须 JSON object；`value` ∈ `up/down/clear`；`dimension` 默认 `"*"` 且合法；`reason` 默认 `""` 且 ∈ `REASON_LABELS` 键或 `""`；`source_key` 与 `evidence_id` 至少给一个（`source_key` 须 1–200 无控制字符；`evidence_id` 须 int 且存在于 `evidence_records`） | `value="clear"`：删记录，`cleared=True`（原无记录也为 True 或 False——**冻结 `cleared` 恒为 `True` 当请求为 clear，重复 clear 幂等仍 True**），`item.value="clear", weight=1.0, updated_at=""`；`up`/`down`：`cleared=False`，upsert 当前态，`item` 为最新 FeedbackItem（其 `weight` 为该 `(source_key, dimension)` 计算出的 factor） | 400（非法 value/dimension/reason/source_key/缺目标/坏 evidence_id/匿名 anon_id 缺失或格式错/非 JSON body）；429（写超限，零写库） |
| `POST /api/evidence/feedback/reset` | `FeedbackResetRequest.source_key`（可选）、`FeedbackResetRequest.dimension`（可选，传 source_key 时有效）；响应 `FeedbackResetResponse.ok`（True）、`FeedbackResetResponse.cleared`（int，清除的有效反馈条数） | 先过限流；body 默认 `{}` 允许（一键重置全部）；若传 `source_key` 非空则清除该主体该信源的匹配记录（传 `dimension` 合法则只清该维度，否则清该信源全部维度）；不传 `source_key` → 清空该主体全部反馈；匿名 anon_id 缺失/非法 400 | `{"ok":true,"cleared":N}`（N≥0 整数，重复重置第二次 `cleared=0`） | 400（非法 dimension/source_key 超长/匿名标识缺失非法/非 JSON）；429（零写库） |
| `GET /api/evidence/priorities` | query：`city`（默认 `""`）、`name`（默认 `""`）、`dimension`（默认 `""`）、`limit`（默认 `"50"`，1–200）、`include_prompt`（可选 `"0"`/`"1"`，默认 `"0"`）；响应 `PriorityListResponse.ok`（True）、`PriorityListResponse.groups`（list[PriorityGroup]）、`PriorityListResponse.prompt_text`（str，仅 `include_prompt=1` 时存在，无主体/匿名空时也可按主体生成） | 复用 007 `GET /api/evidence` 的 city/name/dimension/limit 校验规则（非法 dimension、limit 非整数或越界、`include_prompt` 非 `0/1` → 400）；内部 `evidence.build_cross_checks(city,name,dimension,limit)` 拿 groups（其 `status`/计数/`citations` 原样），再按当前主体权重构造 `priority_citations` 与 `prompt_citation_ids` | `{"ok":true,"groups":[...],"filters":{...}}`（`include_prompt=1` 时多一个 `prompt_text` 字符串） | 400（参数非法）；正常 200 |

- 写限流器：模块级 `_feedback_anon_limiter = SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN, 60)`、`_feedback_user_limiter = SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_USER_PER_MIN, 60)`，加 `reset_feedback_limiters()`（同步 config 当前值并清 `_hits`，与 008 `reset_web_search_limiters` 同款）供测试 monkeypatch 阈值后重置。
- `SlidingWindowLimiter` 的 key：登录用 `user["id"]`，匿名用合法 `anon_id`（非法 anon_id 在校验阶段已 400，限流在校验前还是后？**冻结：先解析主体校验匿名 header → 再限流 → 再校验 body 参数**，保证无效匿名头直接 400、超限请求在写库前被 429 拦住）。

## 6. 前端模型与纯函数（`web/src/evidence.js` 与 `app/static/evidence.js`）

### 6.1 导出/同名函数（`web/src/evidence.js` 用 `export`，`app/static/evidence.js` IIFE 内同名定义）

| 函数 | 签名与纯行为 |
|---|---|
| `sourceKeyFromCitation(citation)` | 与后端 `source_key_for` 同规则（http(s) `new URL` 成功取 `.hostname.toLowerCase()` 去 `www.` 加 `domain:`；否则 `kind:<source_kind>:<source_name trim>`） |
| `sortCitationsByWeight(citations, weightByEvidenceId)` | 纯函数不改原数组：按 `(weightByEvidenceId[c.evidence_id] ?? 1.0)` 降序、原索引升序稳定排序；返回新数组长度不变 |
| `preferenceLabel(weight)` | 与后端 `preference_label` 相同字符串：`w>1+1e-9` → `'偏好提升（权重 ' + w.toFixed(2) + '）'`；`w<1-1e-9` → `'偏好降低（权重 ' + w.toFixed(2) + '）'`；否则 `''` |
| `timeBasisLabel(basis)` | `'published'→'发布时间'`、`'collected'→'采集整理时间'`、`'effective'→'生效时间'`，未知 → `''`（与 `TIME_BASIS_LABELS` 一致） |
| `onlineTimeLabel(citation)` | 在线引用卡片时间口径：`c.published_date` 非空 → `'发布时间'`；否则 `c.retrieved_at` 非空 → `'检索时间'`；都空 → `''` |
| `renderFeedbackControls(citation, item)` | 返回反馈控件 HTML 字符串（纯函数）：含 `data-fb-action="up"`（赞/有用）、`data-fb-action="down"`（踩/不靠谱）、`data-fb-action="clear"`（撤销）、`data-source-key="<转义后的 source_key>"`；当前有效 `item.value` 为 `up`/`down` 时对应按钮带选中类 `ev-fb-active`；含 `preference_label` 文本（若有，非空时）且**不含**改动的公开可信度文案（`credibility` 标签仍由外层 `renderCitation` 原样输出） |

### 6.2 既有渲染函数可选第二参数（向后兼容铁律）

- `renderCitation(citation, feedbackItem)`：第二参数 `undefined`/`null` 时**返回字符串与当前版本逐字相等**；传入非空 `feedbackItem` 对象时在 `<div class="ev-citation">` 内部末尾拼接 `renderFeedbackControls(citation, feedbackItem)`（用 `feedbackItem` 决定选中态与 `preference_label`）。
- `renderDimensionGroup(group, options)`：第二参数 `undefined`/`null`（或未传 `priorityCitations`）时**返回字符串与当前版本逐字相等**（按原 `group.citations` 顺序、调单参 `renderCitation(c)`）；传 `options = { priorityCitations: [...], feedbackBySource: {...} }` 时按 `priorityCitations` 顺序渲染（全量不删），并对每条查 `feedbackBySource[sourceKeyFromCitation(c) + '|' + group.dimension]` 或全局键传为第二参给 `renderCitation`。
- CSS：两份 `evidence.css` 仅追加 `.ev-fb-*`（如 `.ev-fb-actions`、`.ev-fb-btn`、`.ev-fb-btn.ev-fb-active`、`.ev-pref-label`）样式；不改既有 CSS 规则。
- 面板交互（挂载在 `#source-evidence-panel` 内，不碰 `app.js`/`chat.html`）：
  - 匿名 ID 工具：localStorage 键 `wtt_feedback_anon_id`，无则用随机 UUID（`crypto.randomUUID` 可用则用，否则 `crypto.getRandomValues` 拼 hex 带连字符，长度 36 符合正则）；所有反馈请求带 header `X-Feedback-Anon-Id`（登录后端忽略匿名头）。
  - 面板加载时除原 `fetch('/api/evidence?limit=200')` 外，追加拉 `GET /api/evidence/feedback`（读 `items` 构造反馈状态映射）与 `GET /api/evidence/priorities?limit=200`（拿 `priority_citations` 顺序）合并渲染；任一权重接口失败降级为原顺序渲染不报错。
  - 「我的信源偏好」折叠/区块（放在联网区下方或交叉验证列表上方面板内）：列出 `GET /api/evidence/feedback` 的 `items`（信源名/键、方向 label、权重与 `preference_label`、原因 label、「重置此项」按钮），区块顶部有「重置全部」按钮（`POST /api/evidence/feedback/reset` body `{}`）。
  - 点击来源上的赞/踩/撤销：当前已选中同方向再点同方向 → 发 `value: "clear"`（前端换算 toggle 体验，后端仍三态设值幂等）；否则发对应 `up`/`down`；POST 成功后重新拉权重/优先级并局部或整体重渲染面板（保留联网区节点——注意 D10 用 MutationObserver 把联网区复位顶部，渲染时沿用既有 `panel.innerHTML` 写入方式即可被 MutationObserver 保持联网区在顶部，需确保联网区 DOM 不被破坏；可复用 D10 的渲染入口）。

## 7. 时间口径标签（后端公开 helper）

- `app/services/evidence.py` 新增公开 `def time_basis_label(basis: str) -> str:` 返回 `TIME_BASES.get(basis, "") if basis else ""`（`TIME_BASES` 现有映射：`published`→`发布时间`、`collected`→`采集整理时间`、`effective`→`生效时间`）。原 `_format_prompt_citation` 可继续用 `TIME_BASES.get(...)`（值一致）或改调 `time_basis_label`（断言两者结果相同）。

## 8. 与 007/008 契约兼容矩阵（验收必查）

| 项目 | 是否允许变化 | 验收方式 |
|---|---|---|
| `GET /api/evidence` 默认响应 | **不变** | `tests/test_evidence_api.py` 原样全绿 |
| `cross_check_records` 状态/计数/`citations` 排序 | **不变** | `tests/test_evidence_crosscheck.py` 原样全绿 |
| `evidence.build_prompt_evidence_text(city)`（不传 weights） | **逐字不变** | `tests/test_evidence_prompt.py` 原样全绿 + 新增显式对比断言 |
| `agent_runtime.py` / `routers/chat.py` / `orchestrator.py` | **不改** | `git diff --name-only` 不含这些文件 |
| `evidence_records` 表数据与 `credibility` | **不被反馈修改** | 测试前后对比行内容 |
| OpenAPI baseline | **仅 +3 个新 path（4 个 operation）** | 深度比对 `added == 3` 个 path（`/api/evidence/feedback` 含 get+post、reset、priorities）、`removed == []`、其余 41 paths 与 `components` 全等 |
| 前端 `app.js`、`chat.html`、`style.css`、7 入口 | **不改** | diff 为空 + 007/008 前端静态测试全绿 |
| `evidence.js` 旧导出与单参调用输出 | **逐字不变** | `node --test web/tests/evidence.test.js web/tests/evidence-search.test.js` 原样全绿 |
