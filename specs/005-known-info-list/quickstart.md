# Quickstart Validation: 已获知信息清单（可读、可纠正）

**Feature**: `specs/005-known-info-list/` | **Date**: 2026-12-24

> ⚠️ **计划指南（实施前）**：本文件是 `/speckit.plan` 产出的离线验收路径，对应 spec FR-001～FR-011 与 SC-001～SC-005。005 尚未实现、任务未拆分（`tasks.md` 待 `/speckit.tasks`）；以下命令与测试文件为 implement/reviewer 的验收清单，**当前运行会因模块/用例不存在而失败**，不作为已通过证据。实施完成后由 coder 回报、reviewer 只读复核并在 `validation-evidence`（如需要）留痕。

## 1. 环境前提

- 仓库根：`D:\fs\workspace\projects\wtt_refactored_devprojectsystem`；Python 解释器 `.venv/Scripts/python.exe`。
- 所有 pytest 必须加 `-o addopts=""`（项目既有 addopts 会干扰），例：
  `.venv/Scripts/python.exe -m pytest <files> -o addopts="" -q`
- 默认全程**零真实 LLM、零网络、零真实 `data/wtt.db`**：测试用假模型/脚本 + 临时/内存库（沿用 004 与 `tests/conftest.py` 的 autouse 临时 DB 隔离）。
- 前端：Node 测试 `node --test web/tests/walks.test.js`；构建 `cd web && pnpm build`（产物 `web/dist/` 被忽略，不提交）。

## 2. 计划新增的离线测试（写域以 `/speckit.tasks`/任务书为准）

| 测试文件（拟） | 覆盖 | 对应 |
|---|---|---|
| `tests/test_known_info_view.py` | `build_known_info_view`：公开字段分组、多值分列、空态、`_`/策略字段不出现；`missing` 与 `_is_ready`/guidance 字段条件一致；`public_profile` 投影 | FR-001/002/003、SC-001 |
| `tests/test_profile_corrections.py` | 纠正服务：replace/add/remove_value/clear；列表单值删不误伤；标量清空 pop；`_remove` 复用；`primary/hours/intensity` 校验；白名单拒绝 `summary`/`_`/`guidance*`/`*_remove` 直写；批次原子性（非法整批不写）；旧值失效/不复活 | FR-004～007、FR-010、SC-002/003 |
| `tests/test_session_corrections_api.py` | 路由 + 归属：匿名内存会话可改且不触库；登录用户改自己会话成功；跨用户/无归属 403/404；匿名写库/持久化会话被拒；400/422 校验；限流；**不调 LLM、不追加 messages/tool_calls**；响应 `CorrectionResult`/`known_info` 形状；`/api/chat` 响应字段不变 | FR-008/009、K2/K5、SC-003/004 |
| 前端/契约：`web/tests/walks.test.js` 追加 + `test_frontend_contract.py` + `test_openapi_contract.py` | 清单渲染已知/缺失、纠正→确认→刷新、错误提示；7 入口与 `assets/` 契约；OpenAPI baseline **有意**更新后通过 | FR-009/011、SC-004/005、K5 |

> 测试文件名为计划建议，最终以 `/speckit.tasks` 与批准的 dispatch 写域为准；新增测试均为独立新文件，不改既有测试断言（与 004 同原则）。

## 3. 后端离线验证（实施后）

```powershell
# 视图 + 纠正服务 + 路由/归属
.venv/Scripts/python.exe -m pytest tests/test_known_info_view.py tests/test_profile_corrections.py tests/test_session_corrections_api.py -o addopts="" -q

# 004 对话/引导/画像回归（确认纠正复用合并未改聊天抽取与引导）
.venv/Scripts/python.exe -m pytest tests/test_guidance_strategy.py tests/test_guidance_enforcement.py tests/test_guidance_mode_config.py tests/test_orchestrator.py tests/test_policies.py tests/test_profile.py tests/test_openapi_contract.py -o addopts="" -q
```

预期：全绿；`data/wtt.db` 运行前后不存在（或字节/哈希不变）；无真实模型/网络。

## 4. 前端与契约验证（实施后）

```powershell
node --test web/tests/walks.test.js
cd web; pnpm build; cd ..
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

- 若新增纠正端点/响应字段：**有意**更新 `tests/baseline/openapi-baseline.json` 与前端契约预期，并在任务书/证据中说明差异仅限 additive 会话清单/纠正面；`POST /api/chat` schema 与 004 C1/C9 不变。
- 不重命名 7 个入口 HTML（`index/chat/me/login/console/console-denied/admin`）与 `assets/`；不引重框架、不让模型直吐 HTML。

## 5. 端到端脚本化离线剧本（假模型/TestClient，不花钱）

1. 新匿名会话，假模型跑两轮：透露动机+目的地+时长/同伴 → `GET /api/session/{sid}` 或 `/api/chat` 响应含 `profile/summary/ready`；清单视图分组显示已知字段、`missing` 不再含已满足项。
2. 提交纠正：目的地改错→对；`must_see` 删一项；`companions` 清空/替换；断言响应 `profile`/`known_info` 更新、旧值不在、列表其他值保留、`turn/messages` 不增加、无 `tool_calls`、无 LLM 调用计数增加。
3. 非法批次：写 `_turns`/`guidance`/`summary`/`strategy_mode`、对列表用标量 op、非法动机/小时 → 400/422 且画像与存储**零变化**（整批原子）。
4. 隔离：匿名 sid 仅内存、不产生 `data/wtt.db`；构造登录用户 A/B，A 对 B 的会话 POST corrections → 404/403 且 B 画像不变；未登录对持久化库会话写 → 拒绝。
5. 再走一轮 `/api/chat`（假模型）确认后续引导/推荐读取纠正后画像，旧值不复活；`/api/chat` 响应字段与 OpenAPI baseline（除有意 additive 外）一致。

## 6. 全量回归与反作弊

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

- 运行前后检查 `data/wtt.db`：应 `ABSENT`（若出现 0 字节副产物，按 004 T032/T033 经验先确认来源再清理，不盲目删非空文件）。
- 反作弊/反退化：不得为让测试通过而改 `_merge_profile` 聊天抽取语义、guidance/门禁阈值、既有断言或 OpenAPI/前端 baseline 来“掩盖”非预期变更；标量清空只在显式纠正服务内生效；归属校验不得照抄只读 `GET /api/session` 的无校验理由。

## 7. 常见失败排查

- **404/403 纠正写**：匿名会话过期/被 TTL 清理、sid 非内存会话、登录会话 `user_id` 不匹配；按 K5 归属模型处理，不要为方便而去掉归属校验。
- **列表删值没生效**：`remove_value` 仅适用 `LIST_FIELDS`（`secondary/interests/avoid/must_see`）；标量（`companions/destination/hours/...`）删除走 `clear`/`pop`，不是 `_remove`。
- **OpenAPI/前端契约失败**：新增端点/字段属有意变更，更新 baseline 与 `walks`/前端契约并在证据说明；`/api/chat` 字段变化属非预期，需回退。
- **`data/wtt.db` 出现**：测试未走临时/内存隔离；检查 `tests/conftest.py` autouse DB fixture 与纠正服务是否误用真实 `connect()`/盲 `load_session`+`save_session`。
