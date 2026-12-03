# wtt_genui_probe — 消息内嵌生成式 UI 原型

**性质**：独立探针项目，跟 `wtt_refactored` 主项目完全隔离。不复制主项目代码，不修改主项目任何文件。

**目的**：验证「界面作为消息的一个 part 长在对话流里」这个形态，对照主项目 `/chat` 右栏持久行程卡的现状。

**参考**：assistant-ui 的消息模型（MIT）—— 一条 assistant 消息由多个 part 组成，其中一种 part 是 `generative-ui`：
- `https://github.com/assistant-ui/assistant-ui/blob/main/packages/core/src/types/message.ts`
- `https://github.com/assistant-ui/assistant-ui/blob/main/examples/with-generative-ui/components/assistant-message-gui.tsx`

代码不能直接用（React + 构建链），只抄三层设计：
1. 消息 = `parts[]`，界面是其中一种 part
2. 组件名走 allowlist，白名单是安全边界，未命中走 fallback
3. 未知组件名降级，绝不整屏崩

**运行**：`cp .env.example .env`（填 GLM key）→ `python server.py` → 打开 `http://127.0.0.1:8765/`

模型：智谱 GLM-4-Flash（与主项目同款）。零构建链、零前端依赖。

## 一个对话流，三个阶段

不再有「看图示例 / 先选点后串线」分区按钮，全部在一个对话里自然发生：

```
探询（MotiveCheck，可点选项，低成本问偏好）
   ↓ 画像够了
选点（SpotCandidate，一次推荐一个景点，带真图+署名，用户「要这个 / 换一个」）
   ↓ 用户点「🗺 排路线」或说「够了」
串线（ItineraryCard，固定算法按距离最近邻排序 + 时间预算，站点带图）
```

服务端 session 记已选/已拒/已确认；「排路线」是纯算法，不调模型。

## 接口

单个端点 `/api/chat`，靠 `action` 区分意图：

| 请求 | 说明 |
|---|---|
| `{session_id, text, history}` | 普通发言，模型决定回文本 / MotiveCheck / SpotCandidate |
| `{session_id, action:"accept", spot}` | 要这个景点 |
| `{session_id, action:"reject", spot}` | 换一个 |
| `{session_id, action:"route"}` | 把已选点串成路线 |

## 目录

- `server.py` — HTTP 服务 + `/api/chat` 编排（调模型、校验、配图、串线）
- `select_flow.py` — 统一提示词、输出解析、SpotCandidate 校验、串线卡
- `session_store.py` — session 状态（已选/已拒/已确认）
- `images.py` — Wikimedia Commons 配图 + 署名（URL 白名单）
- `spots.py` — 景区名录（含坐标）+ 最近邻串线算法
- `static/app.js` — part 渲染分派 + allowlist + fallback + 交互
- `messages.json` — 首屏回放示例
- `tests/test_contract.py` — 契约断言（`python tests/test_contract.py`，11 项）

## 纪律

- 模型不输出图片 URL（服务端查图，防幻觉链接），图带 author/license/source
- 景点名必须解析到真实名录，选过/拒过的不再推荐
- 组件名走白名单，未命中降级
- 行程卡只由服务端串线算法生成，不接受模型自出
