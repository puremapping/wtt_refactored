# Phase 0 Research: 长期记忆候选与确认机制

## R1. 稳定偏好范围与候选值域：4 个字段、枚举严格匹配、非枚举跳过

### Decision

- 稳定偏好字段固定为 `pace`（节奏）、`companions`（常用同伴）、`interests`（兴趣点）、`avoid`（避免项）；其余画像字段（`destination`/`origin`/`hours`/`primary`/`secondary`/`primary_intensity`/`must_see`/`summary`）一律视为本次旅行参数，不生成候选。
- 值域（在 `long_term_memory.py` 自有常量定义，不 import 私有校验符号）：
  - `pace`：`("紧凑", "适中", "松散")`（与 `PROFILE_FIELDS["pace"]` 说明一致）；
  - `companions`：`("独自", "情侣", "父母", "朋友", "带娃")`（与 `PROFILE_FIELDS["companions"]` 说明一致）；
  - `interests`/`avoid`：字符串列表，每项 `isinstance(item, str)`、`clean_field_value` 非空（去占位词/纯符号）、长度 1–60 字、去重保序、1–30 项。
- **非标准标量（如 `pace="慢"`、`companions="和爸妈一起"`）在候选生成阶段直接跳过**，不强行映射造词；在用户「确认/编辑」接口提交非枚举值时抛 `ValueError`（路由转 400）。

### Rationale

- 长期记忆要求跨会话稳定、可读、可比较（「同字段同值去重、异值提示更新」需要精确相等比较）；自由文本近义词会造成「慢」与「松散」互相覆盖或重复提示。
- 非枚举值跳过是**保守宁缺毋滥**（符合 FR-002「公开规则」与 FR-008「不把推断/模糊值当事实」）；后续若要支持更宽自由文本，须先定义归一词表再单独评估。
- `spec.md` 中 US1 示例已由 `pace="慢"` 改为 `pace="松散"`，假设也已写明两个枚举集合，消除 spec 内部矛盾。

### Alternatives considered

- **允许任意 ≤60 字字符串作 `pace`/`companions`**：自由词会导致去重与更新提示失真；**否决**（保留列表项短字符串是因为兴趣/避免项天然是开放标签词）。
- **把 `primary` 动机也纳入长期记忆**：动机多为本次旅行动机（如这次想放松、下次想美食），不稳定；**否决**（排除在一次性字段）。

## R2. 路由与路径：独立 `memories.py`（前缀 `/api/memories`）+ `main.py` +2 行

### Decision

新建 `app/routers/memories.py`（`router = APIRouter(prefix="/api/memories", tags=["memories"])`），在 `app/main.py` 的 import 行导入模块并在路由元组末尾加 `memories.router`（共 +2 行 additive）。端点 7 个操作占 **4 个 path key**（见 K4/data-model §6）。全部路由用 `Depends(require_user)`（未登录 FastAPI 返回 401 `{"detail":"请先登录"}`）。

### Rationale

- 核对现状：`me.py` 已有 `GET /api/me/memories`（**旅游回忆**：有行程的历史会话），若把长期记忆也放 `/api/me/...` 容易与「旅游回忆」混淆；独立 `/api/memories` 语义明确，且与 spec FR-011 的 `/api/memories*` 字面一致。
- `main.py` 的注册元组是显式列出（第 64–67 行），不能靠自动发现；只加 2 行由单一 owner 收口，不违反宪法 IV（`main.py` 单写者）。
- `require_user` 是项目现成登录依赖，401 行为与现有个人页接口完全一致。

### Alternatives considered

- **挂 `me.py` 下 `/api/me/long-term-memories`**：零改 `main.py`，但路径长且与 `/api/me/memories` 旅游回忆相近；**未选**（也可接受，作为备选保留在 Complexity Tracking）。
- **复用 `/api/me/memories` 扩展**：会改变 007 之前已有的「旅游回忆」接口返回结构，破坏既有前端 `me.js`；**否决**。

## R3. 存储：两张独立新表 + 会话画像只读加载

### Decision

- 新增 `memory_candidates` 与 `long_term_memories` 两张表（DDL 见 data-model §2），追加进 `db.py` `SCHEMA` 末尾；`long_term_memory.py` 写前执行 `_ensure_tables(conn)`（`CREATE TABLE IF NOT EXISTS` 两句）兜底临时库未跑全量 init 的情况。
- 会话画像与消息读取：调用 `app.services.conversation` 公开导出的 `load_session_for_actor(session_id, user)`。对登录 `user`（含 `id`）其内部走 `load_session(session_id, user_id=uid)`（`WHERE id=? AND user_id=?`），归属不符/不存在返回 `None` → 服务抛自定义 `NotFoundError`（路由转 **404**）。返回 `conv.profile`（已拆包装的画像 dict）与 `conv.messages`（每条 `{role, content}`）。
- 长期记忆写入只写 `long_term_memories` 表，**绝不回写 `sessions.profile`**，也不修改 005 会话画像。

### Rationale

- 会话画像属于「这一次」，长期记忆属于「这个人跨会话的稳定偏好」——分表避免互相污染；用户确认长期记忆不应改写某次会话的历史画像（否则 005 known-info 语义混乱）。
- `load_session_for_actor` 是 005 专门做的归属感知公开接口，正好复用，避免手写 SQL 遗漏 `user_id` 过滤；`load_session` 内部已兼容旧会话 JSON 包装格式（`profile` 外层包裹）。

### Alternatives considered

- **候选也纯内存不落库**：重启后「拒绝过的候选」会再次弹出骚扰用户，且无法区分已确认候选与待确认候选；候选落表（仅登录用户）才满足「拒绝后不反复出现」与状态可追溯；**否决纯内存方案**。
- **回写 `sessions.profile`**：混淆会话与长期边界；**否决**。

## R4. 候选粒度与状态机：按字段一条 + 三态幂等

### Decision

- **按字段一条候选、按字段一条记忆**：`UNIQUE(user_id, session_id, field)`（候选）与 `UNIQUE(user_id, field)`（记忆）。列表字段（`interests`/`avoid`）的值是该字段当前归一后的完整字符串列表；用户确认时可传编辑后的 `value`（增删后的完整列表）再写入。
- 候选状态 `status ∈ {"pending", "accepted", "rejected"}`：
  - 提取时：无既有候选 → INSERT `pending`；已有候选且新值不同 → 更新 `value`/`evidence` 为 `pending`（`decided_at` 置空）；已有 `pending` 同值 → 不动；已有 `accepted` 同值但记忆后来变了？统一处理：若值与当前生效记忆相等 → 不生成（或已有 pending 行若值等于记忆则不返回）；已有 `rejected` 且记录值 == 新值 → **不更新、不返回**（拒绝不复活）；已有 `rejected` 但新值不同 → 重置为 `pending` 新值。
  - 候选对外 `kind`：`"update"` 当该用户该字段已有生效长期记忆（且候选值与记忆不同）时，否则 `"new"`。
  - `confirm`（`action="confirm"`，可带可选 `value`）：值校验后写入/更新 `long_term_memories`，候选置 `accepted`、`decided_at=now`；**若候选已是 `accepted` 且目标记忆值未变 → 不改 `updated_at`（幂等）**。允许对 `rejected` 候选再次显式 `confirm`（用户反悔改主意时合法）——但常规 UI 只对 `pending` 展示按钮。
  - `reject`（`action="reject"`）：仅把候选置 `rejected`、`decided_at=now`（`value` 保留用于「同值不复活」判断，但 `reject` 响应里的 candidate 照常返回该候选，列表只返回 `pending`）；**不修改已存在的长期记忆**（若该字段已有长期记忆，用户拒绝「更新候选」表示保留旧记忆，非常符合直觉！）。

### Rationale

- 列表按字段一条比「每个兴趣标签一条记忆」清爽：4 个字段每用户最多 4 条长期记忆，一屏看全、一键清空/单条编辑简单直观。
- 「拒绝更新候选 = 保留旧记忆不动」比「拒绝连旧记忆也删掉」更符合用户心智，也与 spec「拒绝后不写入记忆」一致。

### Alternatives considered

- **列表项逐条候选/逐条记忆**：会导致 `interests` 有几十条记忆、清空与覆盖语义复杂（删除某标签 vs 清空列表）；**否决**。

## R5. 敏感双闸与证据片段追溯

### Decision

- **双闸拦截**：
  - 生成候选时：字段值（含列表每项）若命中 `SENSITIVE_KEYWORDS` → 跳过该项/该字段（不生成候选）；
  - 确认/编辑时：`validate_memory_value` 对任何字符串值/列表项检查 `is_sensitive`，命中即抛 `ValueError`（400，零写库）——防止用户手动或调用方绕过候选直接把敏感信息塞入长期记忆表。
- `SENSITIVE_KEYWORDS`（模块常量，小写匹配 `text.lower()` 包含即可，中文原样）：
  `("身份证", "银行卡", "手机号", "电话号码", "电话", "微信", "家庭住址", "住址", "户口本", "护照", "健康", "病史", "病历", "癌症", "艾滋", "糖尿病", "高血压", "宗教", "佛教", "基督教", "伊斯兰", "道教", "穆斯林", "党员", "政治立场", "党派", "同性恋", "异性恋", "性取向", "怀孕", "流产", "工资", "收入", "存款", "资产")`
  （注意：只放明确敏感类别词，不放「政治」二字以免误伤「政治历史景点」这类兴趣词；不放「病」单字以免误伤「看病景点」无关但保守过度。）
- 证据片段 `evidence`：从 `conv.messages` 倒序/正序找 `role=="user"` 且 `content` 为字符串的消息中，**第一条包含候选值文本**（标量用值本身；列表用第一个项）的消息；取该消息中匹配位置往前 10 字起到总长 ≤60 字的窗口（`snippet[:60]`），strip 后存 `evidence`；找不到 → `""`（显示时来源会话/时间仍在）。`evidence` 最长 60 字符（Python len）。

### Rationale

- 双闸保证「敏感永不进入长期记忆」对 API 直接调用也成立，而不只靠生成候选时的过滤。
- 词表刻意避免「政治」「病」这种宽泛单字误伤「逛博物馆了解政治史」「药材文化」类正常兴趣，测试包含正常兴趣不误伤样例。
- 60 字证据片段足够用户辨认「哪句话让我以为你偏好这个」，又不会变成整段聊天记录库。

### Alternatives considered

- **存完整用户原话多条**：隐私与最小化不符；**否决**。
- **用 LLM 判断敏感**：违反 FR「零 LLM」与确定性要求；**否决**。

## R6. 前端落点：独立 `memory-panel.js/css` 复用 `me.js` 的通用 tab 切换

### Decision

核对现状：`web/me.html`（Vite `/src/me.js` ESM）与 `app/templates/me.html`（`/static/me.js` 经典脚本）的 `.me-tab` 点击逻辑均为通用逻辑（`me.js:26-37`：`btn.onclick = ...` 移除所有 `.me-tab` 的 `active`、给点击按钮加 `active`、隐藏所有 `.pane`、显示 `#pane-` + `data-pane`；只对 `memories/posts/messages` 有额外加载调用，对其他 pane 无额外副作用）。且没有任何测试断言 `me.html` 的固定结构或 `me.js` 行数。

方案：
- 新增 `web/src/memory-panel.js`（ESM，`export` 5 个纯函数 `escapeHtml`/`memoryFieldLabel`/`formatProvenance`/`renderMemoryItem`/`renderCandidateItem` + 底部 `if (typeof document !== "undefined") { ...自动挂载 DOM... }` 使 Node 可直接 import 纯函数不触发 DOM）与 `web/src/memory-panel.css`。
- 新增 `app/static/memory-panel.js`（IIFE 封装同名函数与逻辑，不污染全局）与 `app/static/memory-panel.css`（与 Vite CSS 内容一致）。
- `web/me.html`：`<head>` 在 `me.css` 后加 `<link rel="stylesheet" href="/src/memory-panel.css">`；tab 区在 `settings` 按钮后加 `<button class="me-tab" data-pane="longterm">长期记忆</button>`；`pane-settings` 后加 `<section id="pane-longterm" class="pane hidden">`（内含会话 ID 输入/选择提示 +「从这次会话提取偏好候选」输入框与按钮 + `#ltm-candidates` 候选列表 + `#ltm-list` 记忆列表 +「清空全部」按钮 + 状态提示 `#ltm-msg`）；在 `<script type="module" src="/src/me.js"></script>` 后加 `<script type="module" src="/src/memory-panel.js"></script>`。
- `app/templates/me.html`：同结构插入，资源路径用 `/static/memory-panel.css?v={{ ASSET_V }}` 与普通 `<script src="/static/memory-panel.js?v={{ ASSET_V }}"></script>`（放在 `/static/me.js` 后，确保 `me.js` 的 `.me-tab` 绑定先执行、我们的点击监听在其后触发读数据）。

### Rationale

- `me.js` 零改动 → 原有「旅游回忆/我发布的/消息/设置」逻辑零回归风险（也没有测试断言 `me.js`）。
- Vite 构建时 `memory-panel.js` 作为 `me.html` 的 module script 自动被打进 me 入口 bundle，不会引入第 8 个 HTML 入口。
- 纯函数导出放 `memory-panel.js`（而非 `me.js`）使 Node 测试无需模拟整个个人页数据请求。

### Alternatives considered

- **把面板塞进「旅游回忆」或「设置」pane 内**：不需加 tab，但「长期记忆」与「旅游回忆（历史行程）」概念混在一起；**未选**（独立第 5 tab 更清晰，且切 pane 逻辑现成通用）。
