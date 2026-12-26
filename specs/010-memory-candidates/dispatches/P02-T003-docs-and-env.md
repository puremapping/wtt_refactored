# Dispatch P02：T003 长期记忆设计规范 + D-014 + `.env.example`

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26），直接派发
- **覆盖 tasks.md**：T003
- **目标**：写设计规范、登记索引、追加决策 D-014、在 `.env.example` 加配置示例。

## 写域（只允许这 4 个文件）

1. `docs/design/DESIGN-long-term-memory.md`（新建）
2. `docs/README.md`（设计文档表 +1 行）
3. `docs/decisions.md`（末尾追加 D-014 段）
4. `.env.example`（末尾追加 `MEMORY_RATE_USER_PER_MIN=60`）

禁止改代码/测试/baseline；禁止读取或写入 `.env`；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得创建；不写任何真实 Key。

## 必读（只读）

- `specs/010-memory-candidates/contracts/memory-contracts.md`（K1–K7）
- `specs/010-memory-candidates/data-model.md`（§1–§8）
- `specs/010-memory-candidates/research.md`（R1–R6）
- 现有 `docs/README.md`、`docs/decisions.md`（末尾 D-013 格式参考）、`.env.example` 末尾

## 执行内容

1. `docs/design/DESIGN-long-term-memory.md` 覆盖 K1–K7 全部细节：
   - 4 字段 `pace`/`companions`/`interests`/`avoid` 与中文标签；两个枚举集合（`紧凑/适中/松散` 与 `独自/情侣/父母/朋友/带娃`）及非枚举标量在候选生成时跳过不猜、确认/编辑时 400；列表 1–60 字/项、1–30 项、去重保序、占位项跳过；按字段一条候选/记忆；
   - `SENSITIVE_KEYWORDS` 38 词（按 data-model §3 列表全列）与双闸（候选提取跳过 + 确认/编辑写入 400），说明刻意不放宽泛单字防误伤正常兴趣；
   - 两张表完整 DDL（10 列候选? 注意候选表是 **9 列**：`id,user_id,session_id,field,value,evidence,status,created_at,decided_at`；记忆表也是 **9 列**：`id,user_id,field,value,source_session_id,evidence,created_at,updated_at`——各 **9 列**不要写错）与 `UNIQUE(user_id, session_id, field)` / `UNIQUE(user_id, field)`；
   - 候选状态机 `pending`/`accepted`/`rejected`：同值已有记忆跳过、rejected 同值不复活、异值更新候选 `kind="update"` 确认前不覆盖、拒绝不动已有旧记忆、`updated_at` 幂等不变规则；Candidate 11 键与 Memory 9 键逐字段列出；
   - `find_evidence_snippet` 规则（只找 `role=="user"` 含目标关键词的消息、匹配位置前 10 字起 ≤60 字）；
   - 7 个 HTTP 操作（4 个 OpenAPI path key：写清楚 `/api/memories` 含 get+delete、`/api/memories/candidates` 含 get+post、`/api/memories/candidates/{cid}` post、`/api/memories/{mid}` put+delete）的精确响应键集合与 401/400/404（detail 统一「记录不存在」或「会话不存在」）/429 执行顺序、写限流 `MEMORY_RATE_USER_PER_MIN`（60）；
   - 前端 6 个纯函数名与行为、两份 `me.html` 固定节点 ID 与 `<script>` 顺序、`me.js` 零改动、7 入口不变；
   - 非目标与已知边界（不自动注入对话/推荐/行程、非枚举跳过、匿名 401 不落库、无跨用户共享）。
2. `docs/README.md` 设计文档表加一行 `design/DESIGN-long-term-memory.md`。
3. `docs/decisions.md` 末尾按现有格式追加 `D-014 长期记忆采用候选确认制 + 四字段有界值域 + 按主体独立建表`，被否写齐 6 项：自动写入 `sessions.profile`、一次性参数全纳入、自由文本标量强行映射枚举、localStorage 存长期记忆、LLM 抽取候选、回写会话画像。
4. `.env.example` 末尾加中文注释段 `# ---- 长期记忆候选确认（010）----` 和 `MEMORY_RATE_USER_PER_MIN=60`。

## 验收判据（用 Python 断言）

- 文档含上述 4 个字段名、两个枚举各值、`SENSITIVE_KEYWORDS` 全部 38 词、两张表 9 列字段名、Candidate 11 键名、Memory 9 键名、4 个 path 字符串、6 个前端函数名、全部固定 HTML 节点 ID（`ltm-candidates`、`ltm-list`、`ltm-session-input`、`ltm-btn-extract`、`ltm-btn-clear-all`、`ltm-msg`）；
- `docs/README.md` 含 `design/DESIGN-long-term-memory.md`；`docs/decisions.md` 含 `D-014` 与 6 项被否；`.env.example` 恰 1 行 `MEMORY_RATE_USER_PER_MIN=60`；
- 本包 `git diff --name-only` 仅 `.env.example`、`docs/README.md`、`docs/decisions.md`（加 untracked 新设计文档）。

## 体量估计

约 10 分钟：单设计文档 + 2 行登记 + 1 行 env 示例；不碰代码。

## 回报格式

结论 → 证据路径（4 文件路径 + Python 断言输出 + `git diff --name-only`） → 下一步建议。禁止只读一句就结束。
