# 信源反馈与优先级学习（防茧房）设计规范（Source Feedback & Priority Learning Standard）

**状态**：规范已冻结（对齐 `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` 契约 K1–K7、`data-model.md` §1–§8、`research.md` R1–R7 与决策 `D-013`） | **日期**：2026-12-26

本文面向**反馈服务实现者、证据/路由维护者、数据库维护者与前端维护者**，定义 009「信源反馈与优先级学习（防茧房）」的信源键归一化、反馈主体隔离与匿名 ID 规则、登录/匿名分层存储与宪法 III 合规、三态设值幂等与 `updated_at` 不刷新规则、原因白名单、有界半衰期衰减权重公式、防茧房模型代表选取与展示排序、4 个 HTTP 操作（3 个 OpenAPI path key）、前端 6 个纯函数与面板交互、来源时间口径标签以及非目标与离线安全边界。字段级约束权威定义为 `data-model.md`，契约权威为 `contracts/evidence-feedback-contracts.md`；本文与二者冲突时以二者为准。

---

## 1. 定位与合规硬边界（K7）

- **特性定位**：009 接在 007「多源证据模型与交叉验证」与 008「在线多源搜索与真实来源接入」之后，让用户对来源表达「有用（赞）/不靠谱（踩）/撤销」，形成**按反馈人隔离、有界、随时间半衰期衰减、可解释、可重置**的个人偏好权重。权重只影响**面板展示顺序与模型参考代表选取**，不篡改证据事实、不改交叉验证统计与结论、不改公开可信度分级。
- **宪法 III（匿名不落库）**：登录用户反馈落 SQLite 新表 `source_feedback`；匿名访客反馈**只存进程内存 `_ANON_STORE`（带锁 + 24h 滑动 TTL + 最大容量 `SOURCE_FEEDBACK_ANON_MAX_ENTRIES` 默认 5000，写入前清过期、仍超限按最早 `expires_at` 淘汰）**，进程重启清空，**绝不写 `source_feedback` 表或任何 SQLite 表**。
- **不改事实库与公开标签**：不修改 `evidence_records` 的 `value`、`summary`、`credibility`、`is_demo`、`source_name` 等字段，不改 `cities`/`attractions` 与用户画像/推荐/行程/引导算法。
- **公开契约最小 additive**：`GET /api/evidence` 默认响应不变；`/api/chat` 9 个响应字段与「抽取 + 回复」两次模型调用不变；OpenAPI baseline 仅新增 3 个 path key（共 4 个 HTTP operation），其余 41 个既有 paths 与 `components` 完全相等。
- **默认离线、密钥无涉**：自动化测试 100% 离线（`tmp_db` 临时库 + TestClient + 内存反馈存储 + 注入假时钟），零真实网络、零真实搜索 Key 依赖、零真实 LLM 调用（本特性代码不 import LLM 客户端）；测试前后 `data/wtt.db`（含 `-wal`/`-shm`）不存在。本特性**不读取 `TAVILY_API_KEY`**；匿名 `anon_id` 只在请求头/URL 参数校验范围内使用，日志不打印完整敏感会话 token；文档与 `.env.example` 不写任何真实 Key。

---

## 2. 配置项（`app/core/config.py` additive，`data-model.md` §1）

| 配置常量（env 变量） | 默认值 | 类型 | 说明 |
|---|---|---|---|
| `Config.SOURCE_FEEDBACK_MIN_WEIGHT`（`SOURCE_FEEDBACK_MIN_WEIGHT`） | `0.6` | float | 偏好权重因子下限（>0） |
| `Config.SOURCE_FEEDBACK_MAX_WEIGHT`（`SOURCE_FEEDBACK_MAX_WEIGHT`） | `1.8` | float | 偏好权重因子上限 |
| `Config.SOURCE_FEEDBACK_STEP`（`SOURCE_FEEDBACK_STEP`） | `0.1` | float | 每单位净贡献的线性步长 |
| `Config.SOURCE_FEEDBACK_HALF_LIFE_DAYS`（`SOURCE_FEEDBACK_HALF_LIFE_DAYS`） | `30` | float | 反馈贡献衰减半衰期（天） |
| `Config.SOURCE_FEEDBACK_ANON_TTL_SECONDS`（`SOURCE_FEEDBACK_ANON_TTL_SECONDS`） | `86400` | int | 匿名反馈内存滑动 TTL（秒，即 24h） |
| `Config.SOURCE_FEEDBACK_ANON_MAX_ENTRIES`（`SOURCE_FEEDBACK_ANON_MAX_ENTRIES`） | `5000` | int | 匿名反馈内存 `_ANON_STORE` 最大条目数（至少 1）；写入前清过期，仍超限按最早 `expires_at` 淘汰 |
| `Config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN`（`SOURCE_FEEDBACK_RATE_ANON_PER_MIN`） | `20` | int | 匿名每分钟写反馈/重置上限 |
| `Config.SOURCE_FEEDBACK_RATE_USER_PER_MIN`（`SOURCE_FEEDBACK_RATE_USER_PER_MIN`） | `60` | int | 登录用户每分钟写反馈/重置上限 |

- 配置读取用 `float(os.environ.get(...))` / `int(...)`；服务/纯函数默认参数为 `None` 时**在调用时动态读 `config` 属性**，方便测试 monkeypatch 后不污染全局。

---

## 3. K1：信源键与反馈主体契约

### 3.1 信源键 `source_key`

后端 `source_key_for(source_url, source_kind, source_name) -> str` 与前端 `sourceKeyFromCitation(citation) -> string` **同一规则**：

1. 若 `source_url` 为字符串且解析为合法 `http`/`https` URL、含非空 hostname：取**小写 hostname、去掉开头的 `www.`**（不含端口），返回 `"domain:" + host`，即 `domain:<host 小写去 www.>`。
   - 带非默认端口也不含端口：`https://WWW.Example.COM:8443/a` → `domain:example.com`（后端 URL 解析 hostname 与 JS `new URL(u).hostname` 一致）。
2. 否则返回 `"kind:" + str(source_kind or "").strip() + ":" + str(source_name or "").strip()`，即 `kind:<source_kind trim>:<source_name trim>`。

样例：

- `https://www.example.com/a?x=1` → `domain:example.com`（`https://WLT.SC.GOV.CN/list` → `domain:wlt.sc.gov.cn`）。
- 空 URL + `source_kind="official"`、`source_name="四川文旅厅"` → `kind:official:四川文旅厅`。

约束：

- `source_key` strip 后长度 **1–200** 字符，且不含控制字符（`\x00`–`\x1f`）；非法返回 **400** 且不写库。
- 请求目标二选一或同时给：`source_key`（可选直接传）与 `evidence_id`（可选 int，须存在于 `evidence_records`，否则 **400**）**至少给一个**；同时传时**以 `source_key` 为准**（忽略不一致的 `evidence_id`），未传 `source_key` 时由 `evidence_id` 查到证据记录推导信源键。

### 3.2 反馈主体 `FeedbackSubject`

| 主体类型 | 身份来源 | `kind` / `id` / 内部键 `key` |
|---|---|---|
| 登录用户 | 服务端 `current_user_optional` 解析出的 `user["id"]`（**绝不采信请求体自报的 `user_id`**） | `kind="user"`，`id=str(user["id"])`，`key=f"user:{id}"` |
| 匿名访客 | 请求头 **`X-Feedback-Anon-Id`**，必须匹配正则 **`^[A-Za-z0-9_-]{8,64}$`** | `kind="anon"`，`id=<anon_id>`，`key=f"anon:{id}"` |

- 请求体里的 `user_id` 字段**一律忽略**（不采信、不报错、不据此读写他人数据）。
- 匿名 header **缺失或格式非法**：
  - 写接口（`POST /api/evidence/feedback`、`POST /api/evidence/feedback/reset`）返回 **400**，`detail` 为可读中文字符串（不含 Key/堆栈），**零写库**。
  - 读接口（`GET /api/evidence/feedback`、`GET /api/evidence/priorities`）按「空匿名主体」处理：返回 **200** 与空权重/中性结果（便于前端首次尚未生成 ID 时直接拉取）。
- 登录请求即使带了 `X-Feedback-Anon-Id` header，后端也以登录 `user["id"]` 为准（忽略匿名头）。
- **隔离保证**：登录用户之间、匿名与登录主体之间读取/写入/重置完全不可达（测试覆盖伪造 `user_id`、登录态带匿名头、重置他人 `source_key` 等越权尝试，结果均为他人数据 0 变化）。**匿名 ID 不是鉴权凭证**：匿名主体以 `X-Feedback-Anon-Id` 为唯一标识，知道他人匿名 ID 即可读写其匿名反馈（见 §10.1），匿名 ID 不得承载敏感信息。

---

## 4. K1/K2：存储分层、三态写契约与原因白名单

### 4.1 登录存储：`source_feedback` 表（SQLite）

在 `app/core/db.py` 的 `SCHEMA` 末尾追加（`CREATE TABLE IF NOT EXISTS`，服务层写前做防御性建表兜底；不改 `_migrate`、不改任何既有表）：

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

> **列数口径说明**：权威 `data-model.md` §2.3 SQL 与 `tasks.md` T005 字段清单定义的是 **10 个表列**（下表 `id` 至 `updated_at`；任务书散文中的「11 列」为计数笔误，以权威 SQL 为准）。对外视图对象 `FeedbackItem` 恰好为 **11 个字段**（见 §4.4），两者不要混淆。

全部 **10 个表列名**及约束：

| # | 列名 | 类型 / 默认值 | 约束与语义 |
|---|---|---|---|
| 1 | `id` | INTEGER 自增主键 | 只读 |
| 2 | `user_id` | TEXT NOT NULL | 登录主体 `user["id"]`；**所有 SQL 强制 `WHERE user_id=?`**（`WHERE user_id = ?`），匿名绝不写本表 |
| 3 | `source_key` | TEXT NOT NULL | 见 §3.1（1–200 字符、无控制字符） |
| 4 | `source_kind` | TEXT NOT NULL DEFAULT `''` | 冗余展示标签，可由 `source_key` 前缀或证据带出，可空串 |
| 5 | `source_name` | TEXT NOT NULL DEFAULT `''` | 冗余展示名，由证据带出或默认取 `source_key`，≤100 截断 |
| 6 | `dimension` | TEXT NOT NULL DEFAULT `'*'` | `"*"` 或 `evidence.DIMENSIONS` 的键；默认 `"*"`，显式传 `""` 或其他值非法 **400** |
| 7 | `value` | TEXT NOT NULL | 持久化列**只存 `"up"` 或 `"down"`**（`"clear"` 删除行，不写入 `value="clear"`） |
| 8 | `reason` | TEXT NOT NULL DEFAULT `''` | `""` 或 `REASON_LABELS` 键，其他值 **400** |
| 9 | `created_at` | TEXT NOT NULL | 首次创建写入 ISO 秒级时间（`datetime.now()` 风格，与 007 一致） |
| 10 | `updated_at` | TEXT NOT NULL | 首次创建或方向/reason 变化时更新；同值重复提交**不刷新** |

唯一约束：`UNIQUE(user_id, source_key, dimension)`（SQL 写法 `UNIQUE (user_id, source_key, dimension)`，SQLite 自动唯一索引 `sqlite_autoindex_source_feedback_1`），保证同一主体同一 `(source_key, dimension)` 至多 1 条有效反馈。

### 4.2 匿名存储：进程内存 `_ANON_STORE`（宪法 III）

- 存放于 `app/services/source_feedback.py` 模块级 `_ANON_STORE` dict + `threading.Lock` 锁保护。
- 条目 key 为 `(anon_id, source_key, dimension)`，每条记录带 `expires_at`；每次访问在锁内清理已过期项，并在有效读写时**滑动续期 TTL**（默认 `86400` 秒 = 24h，由 `SOURCE_FEEDBACK_ANON_TTL_SECONDS` 配置）。
- **最大容量与淘汰策略（N3 审查修复）**：容量上限 `SOURCE_FEEDBACK_ANON_MAX_ENTRIES`（默认 **5000**，至少 1）。新写匿名条目（该 key 尚不存在）前先清过期项（写入前 `_purge_expired_locked`），若仍达到上限则按**最早 `expires_at`** 逐条淘汰直到腾出位置，避免匿名写放大导致进程内存无限增长。
- **进程重启即全部清空**，绝不写 SQLite、不跨重启保留；行为与接口语义对上层与登录主体一致（仅后端存储介质不同）。

### 4.3 三态 `up/down/clear` 设值幂等与 `updated_at` 不刷新规则

- 请求 `value ∈ {"up", "down", "clear"}`（`up`/`down`/`clear` 三态显式设值，后端不做隐式 toggle）：
  - `up`：把该 `(主体, source_key, dimension)` 设为赞（+1 方向）。重复 `up` 不产生第二行。
  - `down`：把该作用域设为踩（-1 方向）。`up` → `down` 更新**同一行**的 `value`（与变化的 `reason`）及 `updated_at`。
  - **`updated_at` 不刷新规则**：重复提交完全相同的 `(value, reason, dimension)`（同 `value` + 同 `reason`）时**不修改 `updated_at`**（也不改 `created_at`），防止「狂点刷新时间戳以维持满权重」刷衰减时钟漏洞；只有首次创建、`value` 改变或 `reason` 改变时才更新 `updated_at`。
  - `clear`：**删除该行**（登录 SQL：`DELETE FROM source_feedback WHERE user_id=? AND source_key=? AND dimension=?`；匿名删 `_ANON_STORE` 对应键）。幂等返回 `cleared=true`（原无记录或重复 clear 也恒为 `true`），响应 `item.value="clear"`、`item.weight=1.0`、`item.updated_at=""`、`item.reason=""`。
- `dimension`：请求省略时默认 `"*"`（全局信源作用域）；显式传 `""`（空串）**非法 → 400**（`""` 不在 `{"*"}` ∪ `set(evidence.DIMENSIONS)` 内）。
- `reason`：省略时默认 `""`；非白名单 code 一律 400。
- `clear` 只删 `dimension` 指定作用域（默认 `"*"`）；`POST /api/evidence/feedback/reset` 负责单信源多维度清空或全主体一键重置（见 §7）。

### 4.4 原因白名单 `REASON_LABELS`（5 个 code + 空串）与 `FeedbackItem`

| 原因 code | 中文 label（`REASON_LABELS`） | 方向倾向示例 |
|---|---|---|
| `accurate` | 信息准 | 正向（常与 `up` 搭配，但 code 本身独立校验） |
| `helpful` | 有帮助 | 正向 |
| `spammy` | 广告多 | 负向（常与 `down` 搭配） |
| `outdated` | 过时了 | 负向 |
| `unreliable` | 不靠谱 | 负向 |

- `reason` 合法值集合：`{"", "accurate", "helpful", "spammy", "outdated", "unreliable"}`；**不收自由文本**（防脏数据/注入/隐私原文）。
- `reason_label(code)`：`code` 为 `""` → `""`；合法键 → 上表中文 label；未知键防御性返回 `""`（正常路径已被 400 拦截）。

对外 `FeedbackItem`（用于 `GET /api/evidence/feedback` 的 `items` 与写接口响应 `item`）共 **11 个字段**：

| 字段 | 说明 |
|---|---|
| `source_key` | 规范化信源键 |
| `source_kind` | 来源类型标签 |
| `source_name` | 信源展示名 |
| `dimension` | `"*"` 或具体维度 key |
| `value` | `GET` 列表项中为 `"up"`/`"down"`（无记录项**不放进 `items`**）；写接口 `clear` 响应为 `"clear"` |
| `reason` | 原因 code 或 `""` |
| `reason_label` | 中文原因 label 或 `""` |
| `weight` | float，该 `(source_key, dimension)` 作用域合成的权重因子（见 §5；`clear` 后为 `1.0`） |
| `preference_label` | `preference_label(weight)` 精确字符串（中性为 `""`） |
| `updated_at` | ISO 秒级时间串，无记录/`clear` 后为 `""` |
| `reason_text` | 可读理由说明，如 `"你标记为有用（信息准）"`、`"你标记为不靠谱"`、`"未反馈"` |

---

## 5. K3：权重公式、衰减与上下界契约

### 5.1 纯函数签名与公式

位于 `app/services/source_feedback.py`：

- `compute_decay(age_seconds: float, half_life_seconds: float) -> float`：
  - `age_seconds <= 0` → `1.0`；`half_life_seconds <= 0` 防御性返回 `1.0`；
  - 否则 `decay = 0.5**(age/half_life)`（即 `0.5 ** (age_seconds / half_life_seconds)`）。
- `compute_weight(feedback_rows, dimension="*", *, now, min_w=None, max_w=None, step=None, half_life_days=None) -> float`：
  - 参数为 `None` 时动态读 §2 `config.SOURCE_FEEDBACK_*` 默认值；默认 `min_w=0.6`、`max_w=1.8`、`step=0.1`、`half_life_days=30`（`half_life_seconds = half_life_days * 86400.0`，默认 `2592000.0`）。
  - **行筛选与 `net` 计算规则**：
    - 计算 `dimension=="*"`（全局作用域）：**只匹配 `row["dimension"] == "*"` 的全局行，只算一次**（绝不重复加两次）。
    - 计算具体 `dimension`（`dimension != "*"`）：匹配**全局行（`"*"`）+ 该维度行（`row["dimension"] == dimension`）**。
    - 每行：`age = max(0.0, (now - parse_iso(row["updated_at"])).total_seconds())`（`updated_at` 解析失败防御性按 `age=0`）；`sign = +1.0`（`value=="up"`）或 `-1.0`（`value=="down"`，其余 0.0）；单行贡献 `sign * decay` 累加得 `net`（即 `net_total = net_global + net_dim`）。
  - **权重因子**：`factor = clamp(1.0 + step*net, min_w, max_w)`，数学等价 `min(max_w, max(min_w, 1.0 + step * net))`；若**匹配行数为 0**，直接返回**精确 `1.0`**（中性恒 1.0）。

### 5.2 数值性质与半衰期验收点

- 默认参数下有效线性区间为 `net ∈ [-4, +8]`（`1.0 + 0.1*(-4) = 0.6`，`1.0 + 0.1*8 = 1.8`），越界进入截断平台期，满足「正反馈在平台期不减、负反馈在平台期不增」的单调性。
- 权重因子永不超出 `[0.6, 1.8]`（默认上下限内）、**永不为负、永不归零**（下限 0.6 防止事实性屏蔽某来源，上限 1.8 防止垄断）。
- **半衰期点（假时钟精确断言）**：单笔 `up` 在 `age = 30天` 时 `decay = 0.5`（净贡献 `0.5`），在 `age = 60天` 时 `decay = 0.25`（净贡献 `0.25`），容差 ≤1e-6；因 `factor` 是 `net` 的线性函数（未达截断平台时），`factor - 1` 同比减半。
- `FeedbackItem.weight` 合成口径：`dimension=="*"` 项按全局净贡献计算；具体维度项按全局 + 该维度净贡献计算；前端展示直接消费后端 `weight` 与 `GET /api/evidence/priorities` 的 `priority_citations`，**前端不重复实现衰减乘法公式**，避免 JS/Python 漂移。

### 5.3 `preference_label` 三档精确格式

`preference_label(weight: float) -> str`（后端）与前端 `preferenceLabel(weight)` 规则完全一致：

- `weight > 1 + 1e-9`：`"偏好提升（权重 " + weight.toFixed(2) + "）"`，例如权重 1.2 → **`偏好提升（权重 1.20）`**；
- `weight < 1 - 1e-9`：`"偏好降低（权重 " + weight.toFixed(2) + "）"`，例如权重 0.8 → **`偏好降低（权重 0.80）`**；
- 约等于 1（`|weight - 1| < 1e-9` 及边界容差内）：**`""`**（空串）。

---

## 6. K4：防茧房优先级契约（模型代表、展示排序与四道护栏）

### 6.1 模型代表选取（`evidence.build_prompt_evidence_text`）

签名扩展为 `evidence.build_prompt_evidence_text(city: str, limit: int = 12, weights: dict | None = None) -> str`：

- **`weights` 键与取值**：`weights` 为 `dict`，**键为 `evidence_id`**（`int`，兼容 `str(evidence_id)` 数字字符串），值为该条引用对应的偏好权重因子 float（由调用方 `source_feedback.build_subject_weight_map(city, subject_rows, *, now=None)` 按每条证据的 `dimension` 预先合成 `{record["id"]: factor}`）。`factor(c)` 查找：`weights.get(c.get("evidence_id"), weights.get(str(c.get("evidence_id")), 1.0))`，转 float 失败按 `1.0`。
- **默认与中性短路（无反馈零变化）**：
  - `weights is None` → **执行原函数体路径**：`build_cross_checks` → `group` 循环 → 原 `_select_prompt_citations(group)` → `_format_prompt_citation`，输出与 007/008 原版**逐字相等**。
  - `weights` 非 `None` 但**中性短路**：组内所有 citation 的 `factor(c)` 与 `1.0` 之差的绝对值均 `< 1e-9`（例如传入 `{}` 或全 1.0 map）→ 直接委托 **`_select_prompt_citations(group)`**，返回与原版完全相同的结果列表（保证 `build_prompt_evidence_text(city, weights={}) == build_prompt_evidence_text(city)`）。
- **非中性分支通用顺序**：`ordered = sorted(enumerate(citations), key=lambda pair: (-factor(pair[1]), pair[0]))`（权重因子降序、原索引升序稳定排序）。
- **冲突/多值分支**（`group["status"] in ("conflicting", "divergent_opinion")` 或 `distinct_values` 数量 `> 1`）：
  1. 收集原顺序不同结论值列表 `distinct_values`，按「该值所有引用中最大 factor 降序、原值顺序升序」排列这些值；
  2. **不同结论值覆盖**：每个结论值取该值中 `factor` 最大（并列取原索引靠前）的 1 条引用作为代表，直到选满 `min(len(distinct_values), 4)` 个不同值 → **`distinct_values` ≤4 时 100% 覆盖全部不同结论值**（保证「免费」与「收费」等对立说法都进模型参考，不因用户只给一方点赞而挤掉另一方）；
  3. **剩余名额探索保底**：目标总数 `target = min(len(citations), 4)`；若还有剩余名额，先从未选引用中挑 **`source_kind` 尚未出现在 `selected` 中**的候选（按 `factor` 降序、原索引升序）补足；仍不满再按 `ordered` 顺序补足到 `target`。
- **单一值/非冲突分支**：目标 `target = min(len(citations), 2)`：第 1 个取 `factor` 最大（并列原索引靠前）的引用；第 2 个名额**优先不同 `source_kind`**——从未选且 `source_kind != 第1个.source_kind` 的候选中取 `factor` 最大的（探索保底），若没有不同 `source_kind` 候选则取剩余中 `factor` 最大的。
- **公开辅助函数**：`evidence.select_prompt_citations_for_group(group: dict, weights: dict | None = None) -> list[dict]`：`weights is None` 时委托 `_select_prompt_citations(group)`，否则走上述加权逻辑；`build_prompt_evidence_text` 加权分支内部调用同一私有函数，保证 `prompt_citation_ids` 与实际模型喂料选入完全一致（不跨模块 import 私有符号，遵守宪法 I）。
- **行格式与头尾约束不变**：每条选出的代表仍由原 `_format_prompt_citation(c)` 输出（含公开「可信度：高/中/低」、`时间：...（发布时间/采集整理时间/生效时间）`、`is_demo` 演示提示），prompt 头部与底部「不得编造/不同说法如实说明」约束文本与原版完全一致。

### 6.2 展示排序纯函数与预览结构

- `source_feedback.sort_citations_by_weight(citations, weight_of) -> list[dict]`：返回**新列表**（不改入参），**长度与入参完全相等、一条不删**；按 `(-float(weight_of(c)), 原索引)` 稳定排序。`weight_of` 支持可调用对象或 dict（dict 键为 `evidence_id`，缺省 `1.0`）。前端同名规则为 `sortCitationsByWeight(citations, weightByEvidenceId)`。
- `source_feedback.build_priority_view(groups, weight_lookup_by_evidence)`：每组浅拷贝原 group（保留全部原键，`citations` 原顺序原样保留），**新增 2 个键**：
  - `priority_citations`：按 `sort_citations_by_weight` 重排后的**全量引用列表**（长度与 `group.citations` 相等），每项为 citation 浅拷贝并 **additive 新增** `preference_weight`（float）与 `preference_label`（str）两个键，原 citation 其余键不变；
  - `prompt_citation_ids`：`list[int]`，按模型代表规则（`select_prompt_citations_for_group` 同逻辑）选出的 `evidence_id` 列表，与 `build_prompt_evidence_text(..., weights=...)` 实际选入一致。

### 6.3 防茧房四道护栏与公开 `credibility` 不改

1. **事实与交叉验证统计不动**：`cross_check_records` / `build_cross_checks` 的 `status`、`status_label`、`objective`/`subjective` 汇总、`distinct_values`、`record_count`、`distinct_sources`、`demo_only` 与 `citations` 顺序/集合在应用权重前后**完全一致**；`evidence_records` 表数据不被反馈修改。
2. **引用全量保留、只重排不删除**：`priority_citations`（及前端 `sortCitationsByWeight` / `renderDimensionGroup` 传 `priorityCitations`）对全量引用做稳定重排，长度与输入严格相等；权重低的来源只是排后，用户仍可查看与点击原文。
3. **冲突结论覆盖 + `source_kind` 探索保底防垄断**：模型代表在冲突/多值组优先覆盖不同结论值（≤4 个值 100% 覆盖），剩余名额与单值组第 2 个名额优先补未出现/不同的 `source_kind`，防止用户长期只赞单一站点或单一来源类型导致少数派/其他类型来源被彻底边缘化。
4. **无反馈零变化**：未反馈主体（含 `{}` 权重 map）权重恒为中性 `1.0`，经中性短路后 `GET /api/evidence` 默认响应、`build_cross_checks` 分组与 `build_prompt_evidence_text(city)` 默认模型喂料文本与 007/008 原版逐字/逐字段一致。
5. **公开 `credibility` 不被改写（独立硬约束）**：`citation["credibility"]`、证据表 `credibility` 列与模型喂料中的「可信度：高/中/低」**始终保持原值**。即使用户给低可信度来源点赞，公开标签仍显示「可信度：低」（演示来源 `is_demo=true` 也仍带「演示数据」标识）；个人偏好只通过 `preference_label`（「偏好提升/降低」）与前端 `renderFeedbackControls` 的独立控件/徽标呈现，绝不冒充客观可信度。

---

## 7. K5：HTTP 接口契约（4 个操作 / 3 个 OpenAPI path key）

路由追加在 `app/routers/evidence.py`。OpenAPI baseline **仅新增 3 个 path key、共 4 个 HTTP operation**：

| OpenAPI path key | 包含方法 | 合计 |
|---|---|---|
| `/api/evidence/feedback` | `get`、`post`（排序后 `["get","post"]`） | 1 个 path / 2 个 operation |
| `/api/evidence/feedback/reset` | `post`（`["post"]`） | 1 个 path / 1 个 operation |
| `/api/evidence/priorities` | `get`（`["get"]`） | 1 个 path / 1 个 operation |

深度比对约束：`set(added_paths)` 等于上述 3 个 path 集合、`len(added_paths) == 3`、`removed_paths == []`，其余 **41 个既有 paths** 与 `components` 与 HEAD 完全相等；`/api/chat` 9 字段不变。

### 7.1 四个 HTTP 操作明细

| 方法与路径 | 请求参数与校验 | 200 成功响应键集合 | 失败状态码 |
|---|---|---|---|
| `GET /api/evidence/feedback` | query：`source_key`（可选 str，传入则过滤）；主体解析见 §3.2（匿名 header 缺失/非法按空主体处理，返回空 `items`） | `ok`（恒 `true`）、`items`（list[`FeedbackItem`]，按 `source_key, dimension` 排序；无反馈/空匿名主体为 `[]`）、`defaults`（dict，含 `min_weight`、`max_weight`、`step`、`half_life_days` 四个数值键） | 正常恒 **200**（内部 DB 异常不泄露栈） |
| `POST /api/evidence/feedback` | body 须 JSON object：`value` ∈ `up`/`down`/`clear`（必填）；`dimension` 默认 `"*"`（`""` 非法）且须合法；`reason` 默认 `""` 且 ∈ `REASON_LABELS` 键或 `""`；`source_key`（1–200 无控制字符）与 `evidence_id`（int 且存在于 `evidence_records`）至少给一个；请求体 `user_id` 忽略 | `ok`（`true`）、`item`（`FeedbackItem`；`clear` 时 `value="clear", weight=1.0, updated_at=""`）、`cleared`（bool：`clear` 时恒 `true`，`up`/`down` 时 `false`） | **400**（非法 JSON / 非 dict body / 非法 value / 非法或空 dimension / 非法 reason / source_key 非法 / 缺目标 / 坏 evidence_id / 匿名头缺失或非法）；**429**（写限流超限，`detail="请求太频繁，请稍后再试"`） |
| `POST /api/evidence/feedback/reset` | body 默认 `{}` 允许（一键清空当前主体全部反馈）；可选 `source_key`（非空时清该信源）、`dimension`（仅在传 `source_key` 时有效：传合法 dimension 只清该维度，不传则清该信源全部维度；`source_key` 超长或 dimension 非法 → 400） | `ok`（`true`）、`cleared`（**int ≥ 0**，实际清除的有效反馈条数；重复重置第二次 `cleared=0`） | **400**（非法 dimension / source_key 超长或非法 / 匿名标识缺失或非法 / 非 JSON 或非 dict body）；**429**（写超限） |
| `GET /api/evidence/priorities` | query：`city`（默认 `""`）、`name`（默认 `""`）、`dimension`（默认 `""`）、`limit`（默认 `"50"`，整数 **1–200**）、`include_prompt`（可选，仅 `"0"` 或 `"1"`，默认 `"0"`）；`city`/`name`/`dimension`/`limit` 校验规则与 007 `GET /api/evidence` 完全一致 | `ok`（`true`）、`groups`（list[`PriorityGroup`]：原 group 全部键含原 `citations` + 新增 `priority_citations`、`prompt_citation_ids`）、`filters`（dict）；当 `include_prompt=1` 时额外含 **`prompt_text`**（str，按主体权重经 `build_prompt_evidence_text(..., weights=weight_map)` 生成） | **400**（`city`/`name`/`dimension`/`limit` 校验同 007 失败，或 `include_prompt` 非 `"0"`/`"1"`）；正常 **200** |

### 7.2 400（而非 FastAPI 422）、429 与写限流顺序

- **手动解析 JSON 保证 400 而非 422**：POST 路由签名采用 `request: Request` 手动 `await request.json()` 解析并校验 JSON object（不用 Pydantic body 模型自动触发 FastAPI 422）；query 参数也以 `Request`/str 手动校验（与 008 风格一致），确保非法 JSON、数组/null body、非法参数一律返回 **400**（`detail` 为可读中文字符串或列表，不含堆栈/Key）。OpenAPI 节点与 baseline 自洽即可，测试断言真实 HTTP 行为。
- **写限流器**：模块级 `_feedback_anon_limiter = SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN, 60)`（匿名默认 **20/分**）与 `_feedback_user_limiter = SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_USER_PER_MIN, 60)`（登录默认 **60/分**），窗口 60 秒。**限流 key（N3 审查修复）**：匿名档按**客户端 IP**（`request.client.host`，无 client 时取 `"unknown"`），与 008 搜索/导入限流口径一致，**不再按 `X-Feedback-Anon-Id` 计数**（换随机匿名 header 不能绕过限流；匿名 header 仍按 §3.2 做主体标识与格式校验）；登录档按 `user["id"]`。提供 `reset_feedback_limiters()`（同步 config 当前值并清 `_hits`，与 008 `reset_web_search_limiters` 同款）供测试 monkeypatch 阈值后重置。
- **固定处理顺序（冻结）**：**先解析主体并校验匿名 header（非法直接 400）→ 再写限流检查（超限直接 429）→ 再校验 body/query 参数（非法 400）→ 最后执行读写**。因此 400 与 429 均**零写库、零部分写入**，已存反馈权重不被破坏；读接口（GET）不消耗写限流配额。
- 所有端点除写端点本身外均不写 `source_feedback`（匿名只写内存），且从不修改 `evidence_records`。

---

## 8. K6：前端纯函数、可选渲染参数与面板交互

改动文件仅限 `web/src/evidence.js` 与 `web/src/evidence.css`（**仅追加** `.ev-fb-*` 样式，如 `.ev-fb-actions`、`.ev-fb-btn`、`.ev-fb-btn.ev-fb-active`、`.ev-pref-label`，不改既有 CSS 规则）。**只维护 `web/` 一套前端（N2 选甲）**：早期双路径的 `app/static/evidence.js`、`app/static/evidence.css` 已删除，不保留回落副本；`app/templates/chat.html` 与 `app/static/app.js` 已恢复原样；相关前端测试只断言 `web/` 与 `web/*.html` 7 入口、`assets/` 契约。

`web/src/evidence.js` 文本中包含字符串 `/api/evidence/feedback`、`/api/evidence/feedback/reset`、`/api/evidence/priorities` 与 `X-Feedback-Anon-Id`。

### 8.1 六个纯函数（名称与契约冻结）

| # | 函数名 | 签名与纯行为（纯函数、无副作用、不改入参） |
|---|---|---|
| 1 | `sourceKeyFromCitation` | `sourceKeyFromCitation(citation) -> string`：与后端 `source_key_for` 同规则（http(s) `new URL` 成功取 `.hostname.toLowerCase()` 去 `www.` 加 `domain:`；否则 `kind:<source_kind trim>:<source_name trim>`） |
| 2 | `sortCitationsByWeight` | `sortCitationsByWeight(citations, weightByEvidenceId) -> array`：不改原数组，按 `(weightByEvidenceId[c.evidence_id] ?? 1.0)` 降序、原索引升序稳定排序，返回**长度不变**的新数组 |
| 3 | `preferenceLabel` | `preferenceLabel(weight) -> string`：与后端 `preference_label` 完全相同三档字符串（`w>1+1e-9` → `'偏好提升（权重 ' + w.toFixed(2) + '）'`；`w<1-1e-9` → `'偏好降低（权重 ' + w.toFixed(2) + '）'`；否则 `''`） |
| 4 | `timeBasisLabel` | `timeBasisLabel(basis) -> string`：`'published'→'发布时间'`、`'collected'→'采集整理时间'`、`'effective'→'生效时间'`，未知 → `''`（与 `TIME_BASIS_LABELS` 一致） |
| 5 | `onlineTimeLabel` | `onlineTimeLabel(citation) -> string`：在线引用卡片时间口径——`c.published_date` 非空 → `'发布时间'`；否则 `c.retrieved_at` 非空 → `'检索时间'`；都空 → `''`（例：`onlineTimeLabel({retrieved_at:'...'})` → `'检索时间'`，`onlineTimeLabel({published_date:'2026-01-01',...})` → `'发布时间'`） |
| 6 | `renderFeedbackControls` | `renderFeedbackControls(citation, item) -> string`：返回反馈控件 HTML 纯字符串：含 `data-fb-action="up"`（赞/有用）、`data-fb-action="down"`（踩/不靠谱）、`data-fb-action="clear"`（撤销）与 `data-source-key="<转义后的 source_key>"`；`item.value` 为 `up`/`down` 时对应按钮带选中类 `ev-fb-active`；有非空 `preference_label` 时展示该文本；**不改写**公开可信度文案（`credibility` 标签仍由外层 `renderCitation` 原样输出） |

安全转义：`renderFeedbackControls` 输出的 `data-source-key` 属性值经 `escapeHtml` 转义，`data-fb-action` 只可能来自白名单 `up`/`down`/`clear`；所有动态字段均经 `escapeHtml`/`safeUrl` 处理，不含未转义输入与内联 `onclick`。

### 8.2 `renderCitation` / `renderDimensionGroup` 可选第二参数（向后兼容铁律）

- `renderCitation(citation, feedbackItem)`：第二参数省略、`undefined` 或 `null`（即单参 `renderCitation(c)`）时，**返回 HTML 字符串与 008 完成后逐字完全相同**；传入非空 `feedbackItem` 对象时，仅在 `<div class="ev-citation">` 内部末尾拼接 `renderFeedbackControls(citation, feedbackItem)`，其余原 HTML 不动。
- `renderDimensionGroup(group, options)`：第二参数省略、`undefined`、`null` 或未含 `priorityCitations`（即单参 `renderDimensionGroup(g)`）时，**返回 HTML 与当前版本逐字相同**（按原 `group.citations` 顺序、调单参 `renderCitation(c)`）；传 `options = { priorityCitations: [...], feedbackBySource: {...} }` 时按 `priorityCitations` 顺序渲染（**全量不删**），并对每条查 `feedbackBySource[sourceKeyFromCitation(c) + '|' + group.dimension]`（缺失再查全局 `'*'` 键）作为第二参传给 `renderCitation(c, feedbackItem)`。

### 8.3 面板交互（挂载在 `#source-evidence-panel` 内，不改 `app.js`）

- **匿名 ID 与请求头**：localStorage 键 **`wtt_feedback_anon_id`**；首次无值时用 `crypto.randomUUID`（可用时）或 `crypto.getRandomValues` 拼 hex 带连字符生成 UUID（36 字符，符合 `^[A-Za-z0-9_-]{8,64}$`）并持久化。所有反馈与优先级请求带 header **`X-Feedback-Anon-Id`**（登录后端自动忽略匿名头）。清空浏览器 localStorage 后原匿名反馈无法找回（提示登录可长期保存）。
- **加载与降级数据流**：面板加载保留先拉 `fetch('/api/evidence?limit=200')` 立即渲染默认可用视图（007/008 字段不动），随后追加拉 `GET /api/evidence/feedback`（读 `items` 构造 `feedbackBySource` 状态映射）与 `GET /api/evidence/priorities?limit=200`（拿各组 `priority_citations` 顺序）。两个权重接口任一失败时**静默降级**为原 `/api/evidence` 顺序渲染，不报错、不白屏。
- **「我的信源偏好」区块与重置按钮**：放在联网区下方或交叉验证列表上方的面板内（折叠/区块形式），列出 `GET /api/evidence/feedback` 的 `items`：信源名/键、方向 label、权重与 `preference_label`、原因 label，以及每项的**「重置此项」按钮**（调 `POST /api/evidence/feedback/reset` 带该 `source_key`）；区块顶部提供**「重置全部」按钮**（`POST /api/evidence/feedback/reset`，body `{}`）。重置后立即刷新并恢复默认中性权重。
- **赞/踩/撤销与事件委托**：使用**事件委托**（`panel.addEventListener('click', ...)` 匹配 `data-fb-action` 与 `data-source-key`），不用内联 `onclick`（满足 CSP 与转义安全）。交互 toggle 体验由前端换算：当前已选中同方向再点同方向 → 发 `value: "clear"`；点击另一方向 → 发对应 `up`/`down`（后端仍保持三态设值幂等，无状态歧义）。POST 成功后重新拉取反馈与优先级接口并重渲染面板，同时保留联网区 DOM 不被破坏（沿用既有 `panel.innerHTML` 写入方式，与 D10 的 MutationObserver 将联网区保持在顶部的机制兼容）。

### 8.4 前端禁改清单

- **不改** `web/src/app.js`（无新增 `wtt:` 事件派发）、`web/chat.html`、`web/src/style.css`；7 个前端入口文件集合不变；`app/static/app.js` 与 `app/templates/chat.html` 已按 N2 选甲恢复原样，`app/static/{known-info.js,known-info.css,known-info-mock.js,evidence.js,evidence.css}` 已删除。
- `web/tests/evidence.test.js` 与 `web/tests/evidence-search.test.js` 原有断言不改且全绿（验证单参调用逐字不变）。

---

## 9. 时间口径标签契约（K6 / FR-015）

来源时间在界面与模型喂料中必须严格区分「内容发布时间」与「采集/检索时间」，绝不把采集或检索时间冒充发布时间：

| 口径 basis / 字段 | 中文标签 | 适用范围与后端/前端 helper |
|---|---|---|
| `published` | **`发布时间`** | 来源自带真实发布时间（`published_date` / `time_basis="published"`） |
| `collected` | **`采集整理时间`** | 原始网页未给发布时间、回退到采集时间入库（如 Tavily basic 无 `published_date` 时 `time_basis="collected"`），`timeBasisLabel('collected')` → `'采集整理时间'` |
| `effective` | **`生效时间`** | 政策/规则生效时间（`time_basis="effective"`） |
| `onlineTimeLabel`（无 `published_date`、有 `retrieved_at`） | **`检索时间`** | 在线引用卡片未提供发布时间但含本次检索时间时标 `'检索时间'`（`onlineTimeLabel({retrieved_at:'...'})` → `'检索时间'`） |

- 后端 `app/services/evidence.py` 新增公开 `def time_basis_label(basis: str) -> str:`：返回 `TIME_BASES.get(basis, "") if basis else ""`（`TIME_BASES` 映射即上表前三项），原 `_format_prompt_citation` 继续用同一映射（或改调 `time_basis_label`，断言结果一致）。
- 前端导出 `timeBasisLabel` 与 `onlineTimeLabel` 纯函数供统一断言；既有 `renderCitation`/`renderOnlineCitation` 时间标签已正确，**不改其原 HTML 字符串**，确保把采集/检索时间标成「发布时间」的次数为 **0**。

---

## 10. 已知边界与非目标（Out of Scope）

### 10.1 已知边界（用户可感知、规格明确接受）

- **匿名反馈跨重启丢失 / 清本地存储丢失 / 容量淘汰**：匿名反馈只存服务端进程内存 `_ANON_STORE`（24h 滑动 TTL + 最大容量 `SOURCE_FEEDBACK_ANON_MAX_ENTRIES` 默认 5000，写入前清过期、仍超限按最早 `expires_at` 淘汰），服务进程重启即清空；浏览器清除 localStorage（`wtt_feedback_anon_id` 丢失）后也无法找回原匿名主体记录。引导文案提示用户登录后可长期保存。
- **匿名主体不迁移合并到登录主体**：登录前后匿名 `anon_id` 与 `user["id"]` 是两套独立主体，匿名反馈不自动合并进账号；后续如需要再单独立项评估。
- **匿名 ID 不是鉴权凭证**：`X-Feedback-Anon-Id` 只是匿名主体的标识，不是秘密、不做签名或鉴权——**知道他人匿名 ID 即可读写（含重置）其匿名反馈**（匿名 ID 仅要求匹配 `^[A-Za-z0-9_-]{8,64}$`，不得承载敏感信息）。写限流已按客户端 IP 计（见 §7.2），匿名 ID 不可被用于绕过限流；因匿名权重只影响该匿名主体的个人偏好视图、不污染他人或全局权重，且匿名反馈不落库、24h TTL / 容量淘汰后自然消失，规格接受此边界。

### 10.2 明确非目标（本特性不做）

1. **查询词改写提升规则命中率不做**：008 联调客观规则命中偏保守属防误判保护；「靠多 query / 改查询词凑规则命中」会改变检索语义、放大 Tavily 配额消耗，明确**不纳入 009**，留作独立搜索优化议题。
2. **不改 `agent_runtime` 或 `/api/chat` 默认 prompt**：模型代表权重只通过**显式参数**（`build_prompt_evidence_text(city, limit=12, weights=...)`）或**独立预览接口**（`GET /api/evidence/priorities?include_prompt=1`）提供；**不改** `agent_runtime.py`（`RegionAgent._facts_block` 原调用不传 `weights`）、`routers/chat.py`、`orchestrator.py`，不接进 `/api/chat` 编排默认喂料，`/api/chat` 9 字段与两次模型调用不变。
3. **不改 `GET /api/evidence` 默认响应与交叉验证状态**：默认接口结构、007 既有测试断言、`build_cross_checks` 的 `status`/计数/排序全部保持原样。
4. **不做黑箱 ML 自学习 / 不调 LLM 训练或计算权重**：不做协同过滤、全局用户画像或机器学习模型；权重 100% 由公开确定性衰减 + 线性 clamp 公式计算，参数公开可查。
5. **不改推荐、行程、引导与公开画像算法**：反馈权重只作用于来源展示优先级与显式模型参考代表预览，不进入 `/api/recommend`、行程排序或跨用户共享画像字段。
6. **不引入额外前端入口与依赖**：不新增 HTML 页面入口，不改 `web/src/app.js`/`web/chat.html`/`web/src/style.css`，不新增 npm 依赖。

---

## 11. 与 007/008 契约兼容矩阵（验收对照）

| 项目 | 是否允许变化 | 验收方式 |
|---|---|---|
| `GET /api/evidence` 默认响应 | **不变** | `tests/test_evidence_api.py` 原样全绿 |
| `cross_check_records` / `build_cross_checks` 状态、计数、`citations` 顺序 | **不变** | `tests/test_evidence_crosscheck.py` 原样全绿 |
| `build_prompt_evidence_text(city)`（不传 `weights`） | **逐字不变** | `tests/test_evidence_prompt.py` 原样全绿 + 显式对比断言（含 `weights={}` 相等） |
| `agent_runtime.py` / `routers/chat.py` / `orchestrator.py` | **不改** | `git diff --name-only` 不含这些文件 |
| `evidence_records` 表数据、`credibility` 与 `is_demo` | **不被反馈修改** | 测试前后对比行内容与标签 |
| OpenAPI baseline | **仅 +3 新 path（4 个 operation）** | `added == 3`、`removed == []`、其余 41 paths 与 `components` 全等，`/api/chat` 9 字段不变 |
| 前端 `web/src/app.js`、`web/chat.html`、`web/src/style.css`、7 入口 | **不改** | diff 为空 + 007/008 前端静态测试全绿；只维护 `web/` 一套（`app/templates/chat.html` 与 `app/static/app.js` 已恢复原样，`app/static/{known-info.js,known-info.css,known-info-mock.js,evidence.js,evidence.css}` 已删除） |
| `evidence.js` 旧导出与单参 `renderCitation`/`renderDimensionGroup` | **逐字不变** | `node --test web/tests/evidence.test.js web/tests/evidence-search.test.js` 全绿 |
| 离线测试与真实库安全 | **零网络/零 LLM/零 Key 依赖** | `tmp_db` 临时库，测试前后 `data/wtt.db`（含 `-wal`/`-shm`）不存在；全量 pytest 与 node 测试全绿 |
