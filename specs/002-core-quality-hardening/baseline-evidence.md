# Baseline Evidence — 002 核心链路质量加固（T001–T002）

**记录时间**：2026-12-24
**执行者**：orchestrator（只读验证）

## T001 离线基线

| 检查 | 命令 | 结果 |
|---|---|---|
| 后端 + 小程序离线测试 | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` | **318 passed**（37.15s，基线首次运行） |
| 前端 Node 测试 | `node --test web/tests/walks.test.js` | **4 pass / 0 fail** |
| 前端生产构建 | `cd web && pnpm build` | 成功（7 个 HTML 入口与 assets 产物齐全） |
| 仓库真实库状态 | `Test-Path data/wtt.db` | **False**（运行前不存在；已清理先前基线复现产生的 0 字节临时文件） |

补充基线缺陷（已纳入 F0 T003–T004）：单独运行 `tests/test_agent_runtime.py` 会在仓库创建 0 字节 `data/wtt.db`（未显式请求 `tmp_db` 的内建智能体测试触发 `agent_facts` → `connect()` 默认路径）。

## T002 契约冻结哈希（SHA-256）

| 文件 | SHA-256 |
|---|---|
| `tests/baseline/openapi-baseline.json` | `D237EA3F03C3C92B514E6BED95FE15ACC75324725D37515D1A071104889EEEE1` |
| `app/core/db.py` | `722D9E0CEA690424CAD1512253C2415F738DD2DD8A42C4D7D84942175925151A` |
| `tests/test_openapi_contract.py` | `E4A063F3E774C570F3DC0F8F1150EDD1E2DC434D4A09D7F42DF316E6A5284EC8` |
| `tests/test_frontend_contract.py` | `5F239DBF16D40213188B9E10C3E16DA222A0A01A76226A638F61867F3DC97CA6` |
| `web/vite.config.js` | `1236028E06B69DEB6CF59BB59292417B7A993028D71F095A0AACECA5700C92BC` |
| `web/index.html` | `D3B3DC53A2E1B318D02F2DC457CB263B467723FDD2B90546CDEE912260119DBD` |
| `web/chat.html` | `A2915209D99B0B144204AD06F1932655168E15893FC439278E24F89D1D499E6C` |
| `web/me.html` | `D95C1CEE1B9CD7AEDE1825C388F8C5B454022F4852403365D325D6C35477DF87` |
| `web/login.html` | `52FA88179E26C4C6E586E008C4D1AA9A30882C3F3B313F3DF1141308E0018D32` |
| `web/console.html` | `E212B50B5106801673D18B7212E662A4E7CBB800BCE1FCC058FCCA4575515CCE` |
| `web/console-denied.html` | `8E6BD09746342105DA7AF7A188471C6D5585D3473ED08232E2CF8DD3187C21E4` |
| `web/admin.html` | `5AE56DDEFB65F9BB7F0018DCDFF4657838A14BC13C8B497B8EB3330A57A87C39` |

收口时（T034）重新计算上述哈希并确认与基线一致；若出现差异必须上报人工，不得擅自更新基线。
