# wtt_refactored_devprojectsystem — orchestrator 交接 s3

- **日期**：2026-12-26
- **项目**：wtt_refactored_devprojectsystem（仓库根 `D:\fs\workspace\projects\wtt_refactored_devprojectsystem`）
- **agent**：orchestrator（主调度；新会话请先确认实际选中的 agent 是 orchestrator）
- **会话序号**：s3（接 s2；s2 在 `handovers/wtt_refactored_devprojectsystem-orchestrator-s2.md`，仅作 004/005 背景；s3 只装本轮新坑与决策）
- **交接类型**：session 级
- **事实源指针**：010 进度看 `specs/010-memory-candidates/tasks.md`（T001–T018 已 `[X]`，T019–T022 待勾）与 `sessions.md` 顶部（最新记录在最前）；PR #2 审查原文见 https://github.com/puremapping/wtt_refactored/pull/2#issuecomment-8086025955 （也可 `gh pr view 2 --json comments` 重新拉取）；本文件只装「不看就会踩的坑」与用户口头决策，不复制 spec/tasks 全文。

---

## ① 一句话现状

- **010「长期记忆候选与确认机制」已实现到收尾**：P01–P17 全部完成（含 R1/R2/R3 三轮 reviewer 通过，R2 曾打回 1 阻塞——`act_on_candidate` 重试幂等——已修并复核通过）；Polish 只读验证 **P18（全量 1925 passed / 0 failed，281.71s；基线 1790 + 新增 135；4 新测试文件收集数 76/24/26/9；`data/wtt.db` 不存在；**用户已批「这个在跑的小 coder 免审」→ 已勾 T019**）**、P19（node 85 pass、pnpm build exit 0、dist `assets/me-CJXIdb7j.js` 命中 `/api/memories` 与 `/api/memories/candidates`、7 个禁改前端文件 SHA256 与 P01 基线逐一完全一致）、P20（契约 59 passed、005 回归 209 passed、baseline 仅 +4 path 深度比对 `DEEP_COMPARE_PASS=True`）全部回报。**P21（证据文档）未派、R4 终验未做、T020–T022 未勾、010 未提交**。
- **PR #2 收到 owner 独立审查**（`puremapping`，https://github.com/puremapping/wtt_refactored/pull/2#issuecomment-8086025955）：CI `verify` 已过（CI 里 1788 passed + 2 skipped，因 CI 未构建 web/dist）；列出 **1 阻塞 B1 + N1–N6**，要求改完 push 再复核。**用户已拍板修复方案，尚未开始修**。
- 本地分支 `parent/dialogue-guidance-eval`，HEAD `ec84754`（= 远端 `origin/parent/dialogue-guidance-eval`，即 PR #2 的头）；远端只有 `origin`（`https://github.com/puremapping/wtt_refactored.git`，**无 upstream**）。`origin/main` 审查期间已前进到 `e5a257f`（PR 可干净合并）。

## ② 用户口头决策（必须遵守，文件里没有）

1. **010 免批直派**：用户原话「开始实现，免批派子代理」→ 010 任务书直接派 coder，不逐批等人工批准（`dispatches/P01–P21` 已落盘，`sessions.md` 已记账）。
2. **仅 P18 免审**：用户澄清「我是说现在这个在跑的小coder免审」→ 只对 P18（全量回归小 coder）免审，收口注明「免审（人批）」；其他 coder/后续 reviewer 仍按常规（P21、R4 未获免审，是否做请按常规或再问用户）。
3. **PR #2 修复裁决**（用户原话要点）：
   - **N2 选甲**：只维护 `web/`；回退 PR 中 `app/templates/` 与 `app/static/` 的改动（不保留第二套前端）。
   - **PR #2 修复必须基于 `ec84754` 的干净分支**（新建分支或 cherry-pick），**010 不混进来**。
   - 修复范围：**B1 + N1 + N2(甲) + N3 + N4(前三小点) + N6**；**N5 的 `specs/` 本机路径脱敏顺手做**，`dispatches/` 精简留后面。
   - **N6 改 `.github/workflows/` 已获用户明确授权**（「就是要它补，不补 CI 永远只跑 1/4 的 node 测试、2 个前端契约用例恒 skip」）。
   - **010 先在本地 commit（留着，不 push）**；PR #2 修复走独立分支；**010 等 PR #2 合并后再单独提 PR**。
4. **待确认小项**：我向用户提议「010 也按 N2甲 去掉回落目录改动（删 `app/static/memory-panel.js/css`、回退 `app/templates/me.html`、`tests/test_memory_frontend.py` 改只断言 web/）」，用户未明确回复 → 建议：010 先按现状本地 commit（遵守「010 先 commit」），等 PR #2 合并后准备 010 PR 时再对齐甲（或先问用户）。
5. **PR 书签约束（已向用户说明并获默认）**：GitHub 不允许改已有 PR 的源分支，系统物理 deny force push → 修复分支推送后**新开一个 PR**（`--base main`），在 PR #2 评论说明「按审查意见已在 #新PR 修复」，然后**关闭 PR #2**（评论/关闭/建 PR 都走弹窗 ask 批准）。`git commit`/`git push`/`gh pr create` 永远需要弹窗批准，不自行做。

## ③ PR #2 审查意见要点（写修复任务书时直接引用；原文可用 gh 重新拉）

- **B1（阻塞）**：`POST /api/evidence/online-import` 现用 `current_user_optional` 允许匿名写全局 `evidence_records`（匿名可编 snippet 命中规则判 `objective`、进 `GET /api/evidence` 与 `build_prompt_evidence_text` 喂料、同唯一键覆盖）。修：
  1. 仅此写端点改 `Depends(require_user)`（未登录 401「请先登录」）；`GET /api/evidence`、`GET /api/evidence/search` 保持匿名。
  2. `tests/test_web_search_api.py`：原匿名调用的 `test_api_online_import_invalid_payload_returns_400`、`test_api_online_import_success_shape_and_idempotent` 改登录态（可参考 `tests/test_session_corrections_api.py:48` 的注册/登录写法）；**新增**：匿名提交合法 body → 401 且 `query_evidence()` 为空（零入库）。
  3. 前端 `web/src/evidence.js` 保存收到 401 给明确提示「保存证据需先登录」（甲后只剩 web/ 一份）。
- **N1（强烈建议）**：`tests/test_session_corrections_api.py:47` 与 `:54` 的 `_register` 默认密码是工具链误替换后的占位符字面串（大括号包 `SECRET_` 开头那种）。改成**普通假密码字符串**（如 `test-pass-1234`）——**千万不要再写双大括号占位符语法**（工具层会把它替换成真实值，就是此 bug 的来源）。
- **N2（甲）**：回退 PR 对 `app/templates/` 与 `app/static/` 的全部改动：`app/templates/chat.html`、`app/static/app.js` 恢复 `origin/main`（或 `ec84754` 之前 main）版本；删除 PR 新增的 `app/static/known-info.js`、`known-info.css`、`known-info-mock.js`、`app/static/evidence.js`、`evidence.css`（先 `git ls-files`/`git show origin/main:...` 核对精确清单）。相应把只针对回落目录/双路径的测试断言改掉：`tests/test_frontend_contract.py` 的模板 known-info 测试、`tests/test_evidence_frontend.py`、`tests/test_source_search_frontend.py`、`tests/test_source_feedback_frontend.py`（改为只断言 `web/` 与 `web/*.html` 7 入口、`assets/` 契约）；docs 中若写「双路径/回落目录」的表述同步（如 `docs/design/DESIGN-source-evidence.md` 等，核对后改）。`web-classic/`、`web/` 不动。
- **N3**：009 匿名反馈写限流现在按 `X-Feedback-Anon-Id` 计数（换随机 header 可绕过）；改按 IP（或 `(IP, anon_id)`），与搜索/导入限流口径一致（`routers/evidence.py:86-90` 用 `request.client.host`）；给 `_ANON_STORE` 加最大容量与淘汰策略；文档注明「知道他人匿名 ID 即可读写其匿名反馈」的边界。
- **N4（前三小点）**：① `app/routers/chat.py:133-145` 在 async 路由里同步调 `search_with_cache` → 用 `asyncio.to_thread` 包裹；② 预算扣减 `consume_chat_budget` 移到确认会发起上游请求时（至少 `not_configured`、缓存命中不扣）；③ 在 PR 描述/文档写明「聊天触发搜索只预热服务端缓存，当轮 `reply` 正文不含搜索结果（来源在面板展示）」。（第 4 小点「429 重试退避」用户没选，不做。）
- **N5（顺手）**：`specs/` 中 31 个文件 94 处 `C:/Users/mengzhe/AppData/Local/Temp/opencode/...` 本机路径替换为占位写法（如 `<LOCAL_TMP>/...` 或 `[LOCAL_TMP]/...`——由 coder 用 edit 工具写文件没问题；注意 shell 命令里别用 `<`/`>`）。`dispatches/` 精简留后面。
- **N6**：`.github/workflows` 的 `verify`：node 改为跑 `web/tests/*.test.js` 全部（现只跑 `walks.test.js` 16 条）；pytest 前加 `pnpm --dir web install --frozen-lockfile && pnpm --dir web build`，让 2 个依赖 `web/dist` 的用例在 CI 真实执行（不再 skip）。改 `.github` 已获用户授权。
- 修复后需跑：相关定向测试 + 全量 `pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` + node 全量 + `pnpm build` + 契约测试；再 commit → push → 新 PR → 评论 PR #2 → 关闭 PR #2（后 4 个都弹窗）。

## ④ 环境 / 工具硬坑（本轮踩过）

- **shell 白名单**：`git remote -v`、`git config`、`gh api` 会被拒（Permission denied）；可用：`git status/log/branch/show/diff/ls-files`、`git add`（allow）、`git commit/push`（ask 弹窗）、`gh pr create/view/checks`、`gh pr comment/close`（ask 弹窗待实测）。`git switch -c`/`git checkout -b` **未实测**，若被拒请用户手动切分支或申请权限。
- **单条命令内禁止**：多行字符串、`<`/`>`（如 HTML `<br>`）、反引号包裹、`;`/`&&` 链——会报 `Portable shell scanner cannot analyze command: invalid-structure` 被拒。PR 正文用**单行 + 纯中文标点**（`，。；：（）`、`/`、`-`）。
- `git add` 必须**单条裸跑**并显式列出每个文件路径（禁 `.`、`-A`、`-u`）；`git -C` 也不匹配白名单。
- **绝不写双大括号占位符语法**（`{{SECRET_...}}` 这类）到任何文件/提示词——工具层会把它替换成真实值（N1 的根因；009 时也踩过一次）。假密码/假 Key 用普通字面串（如 `tvly-TEST-...`、`test-pass-1234`）。
- **绝不读取/打印 `.env` 或真实 Key**；`data/wtt.db` 测试期间不得出现（DDL 校验用 `tempfile` + `executescript(SCHEMA)`，禁止对真实路径调 `init_db()`）。
- **`validation-evidence.md` 不在 orchestrator 写域**（edit 会 `Permission denied`）→ 必须派 coder 写；orchestrator 可写：`sessions.md`、`specs/*/dispatches/*.md`、`tasks.md`、`handovers/*.md`、spec/plan/research/data-model/quickstart/checklists/contracts 等 Spec Kit 产物、`.specify/feature.json`；`project-plan.md` 需弹窗。
- **规格数字已更正**（本轮发现）：`SENSITIVE_KEYWORDS` 实际 **35 词**（曾写 38）；`memory_candidates` 物理 **9 列**、`long_term_memories` 物理 **8 列**（`Memory` 接口输出 9 键）。`data-model.md`/`contracts`/`tasks`/dispatches/design 文档均已同步，写修复任务书时别再写错。
- `sessions.md` 结构：顶部 `# Sessions 台账` 后是说明行与最新 session 节；新节插入在既有节前（用足够唯一的 oldString 做 edit）。子代理背景结果异步到达（`<background-result>`），**不要 sleep/轮询**。
- 子代理只能派 `coder` / `reviewer` / `researcher`；reviewer 只读无 shell；coder 不得 commit/push。
- 010 期间 R1/R2/R3 非阻塞 backlog（未修，可留 010 收口后）：`docs/design/DESIGN-long-term-memory.md:126` 括号旧口径残留；`app/static/memory-panel.css:1` 注释自指（甲对齐后该文件可能删除）；`reset_memory_limiter` 用 `_memory_limiter._hits` 私有属性；reject 已 accepted 候选返回 200 但 `memory=None` 语义略别扭；`load_session_for_actor` 经包 `__init__` 传递导入 llm（同 `routers/session_profile.py` 既有模式）；`refresh_candidates` 与 confirm 极端并发改值竞态；两项加固（reject 保护/update 判空）无专门单测；P12/P13/P15 green 日志未全落盘。

## ⑤ 下一步顺序（建议照做）

1. **收 P18（已完成）**：P18 已回报并记入 `sessions.md`（全量 **1925 passed**，281.71s；收集 76/24/26/9=135；日志 `Temp/opencode/memory-polish/P18-T019-*`），T019 已勾。无需重跑。
2. **P21（T022）**：派 coder 执行 `specs/010-memory-candidates/dispatches/P21-T022-evidence-doc.md` 写 `validation-evidence.md`（7 个规定 `## ` 标题；数字用真实日志：基线 1790 → 最终全量 **1925**（+135）；4 个新后端测试文件收集数 76/24/26/9；node 85 pass；build exit 0；契约 59 passed + 005 回归 209 passed；baseline +4 path `DEEP_COMPARE_PASS=True`；7 个禁改文件 SHA256 与 P01 一致已核；`data/wtt.db` 不存在）。P21 是否免审：用户只批了 P18 → 按常规派 R4 终验（覆盖 T019–T022，P18 免审仅采信回报与日志）；或再问用户。
3. **R4 终验**（reviewer 只读）→ 通过后勾 `T019–T022` → 收口汇报（注明执行模式=流水线、P18 免审（人批））。
4. **本地 commit 010（不 push，弹窗批）**：显式清单 = tracked 修改 9 个（`.env.example`、`docs/README.md`、`docs/decisions.md`、`app/core/config.py`、`app/core/db.py`、`app/main.py`、`web/me.html`、`app/templates/me.html`、`tests/baseline/openapi-baseline.json`）+ 新增（`app/services/long_term_memory.py`、`app/routers/memories.py`、`docs/design/DESIGN-long-term-memory.md`、`tests/test_long_term_memory.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`、`tests/test_memory_frontend.py`、`web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`、`web/tests/memory-panel.test.js`、`specs/010-memory-candidates/**` 全部含 dispatches/validation-evidence）。提交信息如 `feat(010): 长期记忆候选与确认机制`。**不 push**（用户明确）。
5. **切修复分支**：`git switch -c fix/pr2-review ec84754`（若被拒 → 请用户执行或放权限）。在该分支拆包派 coder 做 **B1 + N1 + N2甲 + N3 + N4(前三) + N5 脱敏 + N6**（任务书落 `specs/` 外或直接 prompt；写域互斥：如 B1 组=evidence router+test_web_search_api+evidence.js；N2甲 组=static/templates 回退+相关测试+docs；N3/N4 组=source_feedback/web_search/chat router+对应测试+docs；N5 组=specs 路径批量替换；N6 组=.github/workflows）。全部测试过 → commit（弹窗）→ `git push origin fix/pr2-review`（弹窗）→ `gh pr create --base main --head fix/pr2-review ...`（单行 body，弹窗）→ `gh pr comment 2 --body ...`（弹窗）→ `gh pr close 2`（弹窗）。
6. **010 PR**：等新 PR（PR #2 的修复）合并后，再处理 010：按 N2甲 对齐（删 `app/static/memory-panel.js/css`、回退 `app/templates/me.html`、改 `tests/test_memory_frontend.py` 只断言 `web/`、docs 同步）→ push `parent/dialogue-guidance-eval` → 新开 010 PR。

## ⑥ 关键文件指针

- 010 规格：`specs/010-memory-candidates/{spec,plan,tasks,research,data-model,quickstart}.md`、`contracts/memory-contracts.md`、`dispatches/P01–P21-*.md`、`validation-evidence.md`（待 P21 写）
- 010 实现：`app/services/long_term_memory.py`、`app/routers/memories.py`、`app/core/{config,db}.py`、`app/main.py`、`web/src/memory-panel.{js,css}`、`app/static/memory-panel.{js,css}`、`web/me.html`、`app/templates/me.html`、`web/tests/memory-panel.test.js`、`tests/test_{long_term_memory,memory_api,memory_manage,memory_frontend}.py`
- PR #2 相关：`app/routers/evidence.py`、`app/services/{evidence,web_search,source_feedback}.py`、`app/routers/chat.py`、`web/src/evidence.js`、`app/static/evidence.{js,css}`、`app/templates/chat.html`、`app/static/app.js`、`tests/test_web_search_api.py`、`tests/test_session_corrections_api.py`、`.github/workflows/`、`specs/**`、`docs/design/*`
- 本轮日志：`C:/Users/mengzhe/AppData/Local/Temp/opencode/{memory-baseline,memory-t006,memory-p09,memory-guard-t017,memory-polish,memory-polish-node,memory-polish-contract}/`、`p08_pytest.log`
- 前情：`handovers/wtt_refactored_devprojectsystem-orchestrator-s1.md`、`-s2.md`；`sessions.md`（顶部最新）
