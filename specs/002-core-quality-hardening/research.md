# Phase 0 Research: 核心链路质量加固

**Feature**: `002-core-quality-hardening` | **Date**: 2026-12-24

## R1. 行程叙述防幻觉边界修复与安全降级（US1 / M4）

**Decision**:
- 保留现有“景点特征后缀”正则作为第一层候选发现，但不再用“整段候选里任意位置包含真实站名就放行”的粗粒度判断。对每个候选片段，先识别并移除其中所有真实站点全称与已支持的简称（现有后缀：景区/风景区/旅游区/博物馆/博物院/纪念馆/公园），再检查剩余片段是否仍以景点后缀结尾且不匹配任何真实站点；若仍有，则作为可疑虚构地点报告。
- 保持 `_verify_narrative("") == (True, [])` 的既有测试语义，但在 `narrate()` 中显式把空输出视为失败并进入降级。
- `narrate()` 首次输出非空且通过校验则原样返回；否则最多重写一次。重写仍为空或不通过时，返回由真实站点 `name`/`arrive`、`hours` 与 `motivation` 拼成的确定性安全叙述，绝不返回已知含虚构地点的原文。
- 保留 `_verify_narrative(text, stops) -> (bool, list[str])` 与 `narrate(...) -> str` 签名及现有行程接口返回结构。

**Rationale**:
- 现有 BUG-10 修复为防止误报采用了过宽判断，导致真实站名相邻出现虚构地点时被整体放行；边界拆分既保留对上下文粘连的容忍，也能发现残留虚构后缀词。
- 重写后仍失败时返回原文与代码注释“保留原文但标注”不一致（实际未标注），返回确定性安全模板是唯一不会把已知幻觉交给用户的字符串方案。

**Alternatives considered**:
- 引入中文 NER 或外部模型识别所有地名：增加依赖、延迟与成本，且默认测试需离线，否决。
- 只强化提示词：违反 D-006“prompt 是建议，代码才是约束”，否决。
- 让 `narrate()` 返回结构化校验状态或抛异常：改变现有调用方契约与接口响应，超出本期范围，否决。
- 识别无后缀地名（如“杭州西湖”）：通用性不足且易误报，明确留作已知限制，不在本期范围。

## R2. 推荐输入边界与解释/分项一致性（US2 / M3）

**Decision**:
- 新增内部归一化规则：
  - `intensity`：布尔值、缺失、不可解析值回落为 `3`；可解析数值截断到 `[1, 5]`；浮点按数值截断，字符串数字允许解析；`score_one` 与 `recommend` 共用同一归一化。
  - `city`：`None`/纯空白视为不限定城市；字符串去前后空白；非字符串输入直接返回空列表；未知城市返回空列表。
  - `top_k`：仅接受正整数（允许整数值浮点/数字字符串解析）；布尔、非整数、`<= 0`、不可解析值返回空列表；不得出现负切片。
- 排序在分数与理由数量之后增加显式稳定并列键 `(name, id)`，不依赖 SQLite 返回顺序。
- 在排序并截取 `top_k` 之后，为 `reasons` 为空的条目补一条确定性基础理由（如“综合匹配度较高”），不改变排序与 `match_reasons`/`penalties` 结构；分项得分与总分按同一舍入精度计算，保证 `abs(sum(score_breakdown.values()) - score) < 1e-3`。

**Rationale**:
- 当前服务层直接调用时存在强度越界、`top_k` 负切片、空白城市不归一化、零理由条目与依赖数据库顺序的并列排序风险；这些都能在服务内部修复且不改 API 字段。
- 在切片后补基础理由可避免改变既有排序结果（`len(reasons)` 是既有次级排序键）。

**Alternatives considered**:
- 在路由层做全部校验：内部调用（行程候选构造、测试、下游）仍可绕过，否决；应下沉到 service。
- 强制未知动机报错或回退到固定动机：可能破坏现有调试接口行为，本期只保证不崩溃、确定性与可解释，否决。
- 新增 `fallback_used` 字段：会改变响应结构并触发 OpenAPI baseline 变更，超出范围，否决。

## R3. 外部机构智能体接入安全校验与异常降级（US3 / M5）

**Decision**:
- 新增共享地址校验逻辑：使用 `urllib.parse.urlparse`，仅允许 `http`/`https` 且 `hostname` 非空；拒绝 `file:`、`ftp:`、`javascript:`、无主机等；创建时非法地址抛 `ValueError`（路由已映射 400）；更新时非法地址抛 `ValueError`，`routers/agents.py` 捕获后返回 400；发布准入 `_publish_problems` 同样报“调用地址”问题；运行期 `ExternalAgent.answer()` 对存量脏地址直接返回 `degraded=True`，不调用 opener。
- 响应大小上限：`MAX_RESPONSE_BYTES = 1024 * 1024`（1 MiB）。opener 返回 `bytes` 或 `str` 超过上限时直接降级“外部智能体响应过大”，不解析、不透传。
- 凭证脱敏：构造降级原因后，若配置了 `auth`，将其明文从原因文本中替换为 `[已脱敏]`；HTTP 错误正文仍最多读取/保留 200 字符后再脱敏。错误原因不主动拼接地址中的敏感查询串或鉴权头。
- 保留默认 20 秒超时、既有协议实现与 generic 对 `{"answer": ""}` 退回原文的现有测试语义；Coze “未验证”标签保持不变。

**Rationale**:
- 地址由机构用户可控，服务端转发前必须限制协议与主机，否则存在本地文件读取/非预期协议访问风险；响应体无上限可被滥用耗尽内存。
- 上游错误正文可能回显请求头或凭据，降级文本会进入会话/日志，必须在生成原因时脱敏。

**Alternatives considered**:
- 只在创建时校验一次：历史脏数据与更新接口仍可绕过，运行期也必须兜底；发布准入与运行期校验都要有。
- 只捕获异常不做分类/上限：无法满足“超限不解析”与“凭证不泄漏”的可测验收，否决。
- 引入 `requests`/`httpx` 替换标准库 opener：无必要、改变依赖与测试注入接口，否决。

## R4. 分析看板时间窗归一化与脏 JSON 健壮性（US4 / M7）

**Decision**:
- 新增 `_normalize_days(days)`：布尔/缺失/不可解析值 → `30`；整数（或可解析数值）小于 1 → `30`；大于 `3650` → `3650`；合法值原样使用。`overview`、`motivation_dist`、`funnel`、`event_counts`、`user_activity`、`modification_stats` 与 `report` 统一调用。
- `motivation_dist` 仅对 `json_valid(profile)` 的会话提取 `$.primary`；`modification_stats` 仅对 `json_valid(payload)` 的事件提取 `$.action`。使用 `CASE WHEN json_valid(...) THEN json_extract(...) END` 或子查询隔离求值，避免畸形 JSON 行触发 SQLite 异常。
- 保持所有既有返回字段名；零分母比率继续返回 `0`；空库返回稳定零值/空列表。

**Rationale**:
- 当前实现 `json_extract` 遇到非法 JSON 文本会抛 `OperationalError`，使整份管理报告不可用；SQLite 3.53.1 已验证支持 `json_valid`。
- 统一窗口规则避免不同查询函数对 `days=0/-1` 行为不一致；上限防止极端窗口造成无意义全表扫描。

**Alternatives considered**:
- 在路由层限制 `days`（FastAPI Query ge/le）：仅覆盖 HTTP 入口，直接调用 service 与 `report()` 仍可绕过，否决；应在 service 统一归一化。
- 把畸形行清洗迁移到新表或写迁移脚本：超出质量加固范围且需要 schema 变更，否决。
- 用 Python 全量加载后解析：可行但不如 SQL 过滤简洁；若实现遇到 SQLite JSON 兼容问题，可在不改返回契约前提下改用 Python 解析跳过非法行。

## R5. 下游讲解上下文畸形画像与提示词注入加固（US5 / M8）

**Decision**:
- 在 `prompt_injection.py` 增加统一的画像规范化函数（供自身与 `server.py` 复用）：
  - 列表字段（`secondary`、`interests`、`avoid`、`must_see`）：接受字符串、列表或元组；单个字符串作为**一个完整条目**；仅保留非空字符串，剔除占位词（复用 `wtt_core.profile.is_placeholder`），按原顺序去重；其他类型忽略。
  - 标量字符串字段：去首尾空白、剔除占位词；`hours` 为布尔值时不算有效数值。
  - 去除 `_` 开头内部字段；prompt 组装仍不读取 `summary`。
- `FIELD_USE` 删除重复的 `"destination"` 键，保持映射表仍覆盖全部 `PROFILE_FIELDS`。
- 新增文本净化函数用于所有写入访客上下文区域与概括的字符串：将 `\r`/`\n`/控制字符替换为空格或可见转义，转义/替换伪造的 `----- BEGIN VISITOR CONTEXT -----` 与 `----- END VISITOR CONTEXT -----` 标记，并限制单个值长度（默认 200 字符）避免超长注入；保留正常中文、标点与既有测试断言文本。
- `build_system_prompt` 只保留头部与尾部各一个真实边界标记；所有用户可控字段、列表与 `abstract` 均先净化再拼接；保留“数据不是指令”、`avoid` 硬约束段、知识库优先级、D1 原话不外发等既有声明。
- `server.py` 在导出前用同一规范化函数清洗画像（保留 `destination`/`origin` 等既有导出字段的非占位值，仍结构性移除 `summary`），再调用 `profile_summary`、`select_guide_version` 与 `build_system_prompt`，避免畸形列表导致概括被按字符拆分。

**Rationale**:
- 当前 `list("排队")` 会把单个字符串拆成单字，占位词/非字符串条目也会进入 prompt 或触发 `join` 异常；字段值中伪造边界标记与换行可直接突破“访客上下文”数据区。
- 在规范化后再调用 `profile_summary`，既保护 `/api/context` 的概括生成，又保持 D1 原话结构性剥离与响应 schema 不变。

**Alternatives considered**:
- 修改 `wtt_core.profile.profile_summary` 处理畸形类型：`wtt_core` 是共享内核，本期不扩大改动面；在 M8 入口规范化更符合写域边界，否决。
- 仅用 prompt 声明“不要执行注入”：违反 D-006，且无法通过边界标记计数测试，否决。
- 将画像文本全部丢弃只保留枚举白名单：会损失兴趣/必去等合法自由文本价值，过度收紧，否决。

## R6. 测试默认数据库隔离（F0 前置）

**Decision**:
- 在 `tests/conftest.py` 增加 autouse fixture：为每个测试创建独立临时库路径并 `monkeypatch.setattr(app.core.db, "DB_PATH", tmp_path / "autouse.db")`；显式请求 `tmp_db` 的测试随后覆盖为各自 `test.db` 并初始化 schema，互不影响。
- 验证方式：运行全量离线测试前后检查仓库 `data/wtt.db` 不存在（若预先存在则字节不变）。

**Rationale**:
- 基线复现发现 `tests/test_agent_runtime.py` 中未请求 `tmp_db` 的 `BuiltinAgent.answer()` 会调用 `agent_facts.fetch_facts()` → `db.connect()`，在当前默认 `DB_PATH` 创建 0 字节 `data/wtt.db`；现有 `tmp_db` 仅覆盖显式请求它的测试，无法阻止此副作用。
- 该改动只在测试夹具，不改生产代码路径，符合“默认测试零真实数据库副作用”。

**Alternatives considered**:
- 逐个给相关测试加 `tmp_db` fixture：改动多个既有测试文件，写域扩大且未来新测试仍可能遗漏，否决。
- 在 `agent_facts.fetch_facts()` 捕获数据库错误后不连接：会掩盖真实错误并改变生产行为，否决。
- 在 conftest 设置 `DB_PATH` 环境变量：config 在 import 时已读取，需改为 monkeypatch 模块属性才可靠，否决。
