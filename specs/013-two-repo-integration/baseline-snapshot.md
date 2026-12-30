# 013 开工前只读基线快照（T-B0）

- **冻结时间**：2026-12-29
- **A 仓**：`D:\fs\workspace\projects\wtt_refactored_devprojectsystem`，分支 `feat/012-g4-implement`
- **B 仓**：`D:\fs\workspace\projects\WhereToTravel`，HEAD `89ca8d20129ad83c4f4ac03df61231b51cccb2d0`（`git describe --tags --always` = `v2.2.1`，`package.json` 版本 `2.2.1`）
- **核对对象**：`specs/013-two-repo-integration/research.md` R4 / R6 / R7 / R10
- **性质**：只读核对，除本快照外未改动两仓任何代码、测试、配置或台账；未 commit/push/切分支/pull，未读取或打印 `.env` 与密钥，未调用真实模型或外部服务。

## 1. A 仓开工前四项基线事实

| 事实 | 冻结值 | 证据指针 |
|---|---|---|
| OpenAPI 基线路径键数 | **50** | `tests/baseline/openapi-baseline.json` 的 `paths` 键数（只读解析） |
| `web/` 7 入口文件名契约 | **7 个**：`index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html` | `tests/test_frontend_contract.py:118-126`（`test_seven_entry_html_names_and_assets_unchanged`）、`tests/test_evidence_frontend.py:19-26,86`；`web/*.html` 实测清单与契约一致 |
| pytest 基线全量通过数 | **2119 passed**（`2119 passed in 324.06s`，exit 0） | 验证命令 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`；输出留存 `C:\Users\mengzhe\AppData\Local\Temp\opencode\T-B0-pytest.txt` |
| `data/wtt.db` 不存在 | **False（不存在）**，pytest 执行前后均为 False | `Test-Path 'data/wtt.db'` 执行前后各一次；隔离机制见 `tests/conftest.py:19-45`（`autouse` 将 `app.core.db.DB_PATH` 重定向至 `tmp_path`） |

## 2. B 仓 2.2.1 与 research.md R4/R6/R7/R10 一致性核对

| 条目 | 结论 | 核对事实与证据指针 | 差异 / 边界 |
|---|---|---|---|
| **R4 普通地点入口与分层城市数据** | **一致** | B `data/beijing.json` 38 处地点，字段为 `id/name/area/coord/station/...`，**无 `level`/`grade` 字段**（0/38 满足 1A–5A）；`docs/地点资料索引.md:3` 记载 38 处地点关联 124 条资料、112 个不同网址，含官方资料与游客体验参考，且区分不同河段/园区；`data/review-snapshots.json` 29 行、9 处未收录，与 `docs/出行估时与口碑.md:33-39` 一致。 | R4 已明确「保留景区包严格校验、增设无等级普通地点入口」且「不直接拷 B 的 JSON 库」（字段语义、坐标系、同名/分段/周边引用未对齐）；B 的逐地点实景/署名/口碑属内容采集与授权范围，不按工程方式复制到全国。 |
| **R6 天气与雨天备选** | **方法一致，产品范围有意识扩展** | `server/services.mjs:246-288`：`api.open-meteo.com/v1/forecast`、`forecast_days=7`、`forecast_days` 窗口 0–6 天、`daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max`、`timezone=Asia/Shanghai`、`AbortSignal.timeout(5500)`、`boundedJson(res, 70000)`；`server/main.mjs:263-265`：`/api/weather` 限流 `limit(who + ':weather', 12)`。 | B 仅提供公开免密钥天气查询，无「雨天备选预览 + 采纳后才改行程 / 手动晴雨兜底」链路；R6 Decision 的预览与强意图约束为 A 侧新增，B 可借鉴方法与限流口径。 |
| **R7 出处台账、平台级信源权重与发布门禁** | **事实一致，机制有意识偏离（非事实错误）** | B 出处台账实证：`docs/地点资料索引.md:3`、`docs/出行估时与口碑.md:31-39`、`data/review-snapshots.json`（29 行/9 处未收录）。B 的显式个人信源打分与权重：`server/store.mjs:136,143`（`Math.max(0.85, Math.min(1.4, 1 + row.benefit / 450))`、手选优先来源 `+0.30`）、`server/catalog.mjs:129-135`、`docs/对话策略与迭代.md:95-97`、`docs/现场演示.md:64`。B 明确「用户偏好能改变展示顺序，不能改写原始分数。没有把游客星级直接加入去处的匹配分，也没有把平台分数混入对话的满意度实验」（`docs/出行估时与口碑.md:39`）。 | R7 明确否决显式个人信源打分与「我的信源偏好」，改为按平台总体推荐满意度背后的支撑信源统一调权、与对话策略同级接受离线评估与发布门禁、保留防茧房与版本化回退；B 无此平台级统一调权与同级门禁的一手案例，与 R7 Rationale 中「未找到完整一手案例、须自行定义门禁」相符。B 的按账号显式调权口径**不可直接移植**，仅可借鉴出处台账的分平台/分范围标注与冲突并列展示。 |
| **R10 视频外链与素材授权边界** | **一致** | 照片许可统计（`data/photos.json` 38 项）：`CC BY-SA` 23（2.0×3 + 3.0×7 + 4.0×13）、`CC BY` 13（2.0×7 + 3.0×5 + 4.0×1）、`CC0` 2，与 R10 的「23 CC BY-SA / 13 CC BY / 2 CC0」完全吻合；逐图署名与作者/原图链接见 `docs/视觉素材.md` 与 `server/dialogue.mjs:625`、`src/overlays.tsx:660,743-756`。底图与数据库许可分离：`docs/视觉素材.md` 记载 OpenFreeMap/OpenMapTiles/© OpenStreetMap contributors 与 ODbL 1.0，原创主视觉为 `public/lake.webp`、`public/shore.webp`；`docs/THIRD-PARTY-NOTICES.txt` 为前端第三方声明。B 无视频入口（`server/`、`src/`、`index.html` 检索 `bilibili|douyin|xiaohongshu|<video|video/` 零命中），仅有高德导航外链 `src/model.ts:314-318`、`src/overlays.tsx:633-635` 与照片/资料许可外链。两仓根目录均无项目级 `LICENSE` 文件。 | 两仓均无项目级 LICENSE；真实照片、底图与代码跨仓移植须先取得权利人授权与署名口径确认，未授权前仅用合成数据验证。A 侧视频外链纳入证据体系属用户已决策的新增能力，B 无对应实现，仅共享「外链不抓取、不内嵌、不落库」模式。 |

## 3. 两仓工作区状态（开工前 = 开工后）

- **A 仓 `git status --short`**：仅既有未跟踪条目（`.opencode/`、`.specify/`、`docs/research/*`、`handovers/`、`inbox/`、`outbox/`、`project-plan.md`、`sessions.md`、`specs/002-*`、`specs/003-*`、`specs/006-*`、`specs/008-*`、`specs/012-*`、`specs/013-two-repo-integration/`），pytest 前后逐项一致；无新增或修改的业务文件。本快照落盘后仅新增 `specs/013-two-repo-integration/baseline-snapshot.md`。
- **B 仓 `git status --short`**：空（工作区干净，始终只读）。

## 4. 验证命令与结论

- 只读查询：`git status --short`、`git rev-parse HEAD`、`git describe --tags --always`、`Test-Path 'data/wtt.db'`、`ConvertFrom-Json` 统计 `tests/baseline/openapi-baseline.json` 路径键数、`Get-ChildItem web -Filter *.html`、B 仓文件与 JSON 只读统计。
- 基线命令：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` → **2119 passed**（exit 0），`data/wtt.db` 未创建。
- 四项验收判据与 B 仓一致性判据均满足；无偏离任务书之处。
