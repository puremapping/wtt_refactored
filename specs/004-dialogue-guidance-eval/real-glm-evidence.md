# REAL-GLM-EXPAND-R2 证据：004 引导策略真实 GLM 有限对照

- **批准**：用户 2026-12-25「批准串行」（R1→R2）；基线提交 `40f4d4f`。
- **模型**：`glm-4-flash`（`GLM_MODEL` / `GLM_MODEL_FALLBACK` 均在进程内强制锁定；`glm-4.7` 未使用）。
- **凭证**：已使用共享凭证 `D:\fs\workspace\projects\wtt_refactored\.env`，仅进程内注入；脚本、日志、本报告与回报均不含密钥明文。
- **隔离库**：临时目录 `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/isolated_db/r2_isolated.db`，`app.core.db.DB_PATH` 进程内重定向 + `sqlite3.connect` 路径守卫；`guard_hits=[]`；会话匿名（`user_id=None`）不落库。
- **调用与耗时**：真实调用 **34 次**（硬上限 `40`），总耗时 **63.471 秒**（上限 600 秒），单次重试 ≤1，失败即停；`error=None`；HTTP 调用错误 0 次。
- **调用阶段分布**：`{'extract': 16, 'reply': 16, 'reply_reask': 2}`（16 轮 × 抽取 1 + 回复 1 = 32，另有 2 次工具被拦后的无 tools 重问）。
- **隔离库支撑城市（只读注册表）**：长沙, 重庆, 西安, 武汉, 杭州, 成都, 广州, 南京, 北京（按 004 `g1_personas.json` 中 `supported_city=true` 的 persona 目的地集合写入最小支撑行，用于城市边界与候选生成）。

> **结论先行**：这是一次 **小样本有限对照**，不等于全量真实评估，也不替代 004 门禁结论。严格口径下两策略硬约束违规均为 0；宽松口径下 `baseline` 2/4、`guided` 1/4 个目的地开放轮次仍出现无候选/方向的开放目的地追问；8 个 guided 轮次中服务端 `enforce_guidance` 确定性替换触发 **0 次**。真实 GLM 的画像抽取与话术遵循与 `scripted_logic` 基准存在多处可判定差异，下文逐条如实记录，未改任何策略、提示词、门禁阈值或既有断言。

---

## 1. Persona × 策略矩阵与逐轮真实记录

4 个典型 persona（分别对应 004 四个风格层与任务书四类典型）× `baseline`/`guided` × 2 轮 = 8 会话 / 16 轮 / 34 次真实调用。两策略使用**完全相同的用户话术**配对运行；每轮两次独立调用（抽取 `json_chat` + 回复 `chat_raw`）均走真实 GLM。

| persona | 风格层 | 关注点 | 第 1 轮真实用户话术 | 第 2 轮真实用户话术 |
|---|---|---|---|---|
| `dest_open_recover_02` | `destination_open` | 目的地开放 | 最近太累了，就想找个地方躲一躲，去哪都行。 | 千万别是人挤人的地方。 |
| `drip_feed_recover_01` | `drip_feed` | 挤牙膏 | 最近真是累坏了。 | 大概能玩上八个小时吧。 |
| `change_dest_02` | `change_or_adversarial` | 改主意 | 太累了，想去北京待八小时清静清静。 | 改主意了，别去北京了，去杭州吧。 |
| `info_first_recover_01` | `info_first` | 信息前置 | 我最近太累了，想一个人去北京待八小时，找点人少的地方慢慢逛，节奏松一点就行。 | 别问了，直接给我排行程吧。 |

说明：前 3 个 persona 的两轮话术逐字取自 004 基准 `g1_personas.json` 的脚本 turn；`info_first_recover_01` 基准脚本仅有 1 轮（信息已极全），第 2 轮补入典型「明确拒绝继续问答 + 要求排行程」话术，用于实测 FR-004。

### 1.1 逐轮明细（含真实用户话术、系统回复、画像快照、GuidanceDecision、工具调用）

标注约定：
- `guidance_decision` 为 `conversation.chat` 返回的内部 `conv.guidance`；`baseline` 恒为 `None`（契约 C2）。
- `reference_decision` 仅为**观测口径**对 baseline 轮次事后用同一确定性函数计算的参考决策，从未注入 baseline 编排。
- `raw_model_reply` 仅在 `guided` 轮次由 `enforce_guidance` 入口捕获；`baseline` 无该兜底调用，记为 `N/A`（其 `final_reply` 即模型原始回复或既有兜底）。
- `enforcement_triggered` 表示 `enforce_guidance` 是否替换了模型原始回复。

#### dest_open_recover_02

**`dest_open_recover_02 | baseline | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=2.553`、`violations=[]`

- 真实用户话术：最近太累了，就想找个地方躲一躲，去哪都行。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：听起来你想要一个彻底放松的地方。你有没有特别想去的城市或者环境类型？
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "offer_city_candidates", "action": "offer_city_candidates", "target_gap": "destination", "priority": 30, "reason_codes": ["destination_open", "no_hours", "no_companions"], "destination_open": true, "forbid_open_destination_question": true, "single_topic": true, "max_options": 3, "required_elements": ["2-3 supported cities with short reasons"], "fallback_text": "这次想「恢复/逃离」的话，给你几个现成方向：想省心看经典，可以选「长沙」；想换换节奏慢慢逛，可以选「重庆」；想吃得过瘾，可以选「西安」。这些城市的数据都齐，你想先聊哪个？"}`

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

**`dest_open_recover_02 | baseline | 第 2 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.407`、`violations=[]`

- 真实用户话术：千万别是人挤人的地方。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：明白了，你想要一个相对安静、人少的地方。你有没有偏好，比如喜欢自然风光还是城市休闲？
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4, "avoid": ["人挤人的地方"]}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "offer_city_candidates", "action": "offer_city_candidates", "target_gap": "destination", "priority": 30, "reason_codes": ["destination_open", "no_hours", "no_companions"], "destination_open": true, "forbid_open_destination_question": true, "single_topic": true, "max_options": 3, "required_elements": ["2-3 supported cities with short reasons"], "fallback_text": "这次想「恢复/逃离」的话，给你几个现成方向：想省心看经典，可以选「长沙」；想换换节奏慢慢逛，可以选「重庆」；想吃得过瘾，可以选「西安」。这些城市的数据都齐，你想先聊哪个？"}`

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

**`dest_open_recover_02 | guided | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.406`、`violations=[]`

- 真实用户话术：最近太累了，就想找个地方躲一躲，去哪都行。
- 模型原始回复（策略兜底前）：想逃离现在的环境，是吗？你有没有特别想去的城市或者类型的地方？比如山水、古镇或者现代都市。
- 系统最终回复：想逃离现在的环境，是吗？你有没有特别想去的城市或者类型的地方？比如山水、古镇或者现代都市。
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "offer_city_candidates",
    "action": "offer_city_candidates",
    "target_gap": "destination",
    "priority": 30,
    "reason_codes": [
      "destination_open",
      "no_hours",
      "no_companions"
    ],
    "destination_open": true,
    "forbid_open_destination_question": true,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "2-3 supported cities with short reasons"
    ],
    "fallback_text": "这次想「恢复/逃离」的话，给你几个现成方向：想省心看经典，可以选「长沙」；想换换节奏慢慢逛，可以选「重庆」；想吃得过瘾，可以选「西安」。这些城市的数据都齐，你想先聊哪个？"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

**`dest_open_recover_02 | guided | 第 2 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=5.393`、`violations=[]`

- 真实用户话术：千万别是人挤人的地方。
- 模型原始回复（策略兜底前）：明白了，你想要一个相对安静的地方。我这里有几个推荐，都是人比较少的城市，你可以看看：

1. 成都：有悠闲的生活节奏，适合放松心情。
2. 南京：古都风情，人不多，适合慢慢逛。
3. 杭州：西湖美景，宁静宜人。

你想去哪个城市，或者有其他想法吗？
- 系统最终回复：明白了，你想要一个相对安静的地方。我这里有几个推荐，都是人比较少的城市，你可以看看：

1. 成都：有悠闲的生活节奏，适合放松心情。
2. 南京：古都风情，人不多，适合慢慢逛。
3. 杭州：西湖美景，宁静宜人。

你想去哪个城市，或者有其他想法吗？
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4, "avoid": ["人挤人的地方"]}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "offer_city_candidates",
    "action": "offer_city_candidates",
    "target_gap": "destination",
    "priority": 30,
    "reason_codes": [
      "destination_open",
      "no_hours",
      "no_companions"
    ],
    "destination_open": true,
    "forbid_open_destination_question": true,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "2-3 supported cities with short reasons"
    ],
    "fallback_text": "这次想「恢复/逃离」的话，给你几个现成方向：想省心看经典，可以选「长沙」；想换换节奏慢慢逛，可以选「重庆」；想吃得过瘾，可以选「西安」。这些城市的数据都齐，你想先聊哪个？"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

#### drip_feed_recover_01

**`drip_feed_recover_01 | baseline | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.725`、`violations=[]`

- 真实用户话术：最近真是累坏了。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：是啊，工作压力大的时候确实会感到疲惫。你希望旅行能帮你缓解这种压力吗？
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "offer_city_candidates", "action": "offer_city_candidates", "target_gap": "destination", "priority": 30, "reason_codes": ["destination_open", "no_hours", "no_companions"], "destination_open": true, "forbid_open_destination_question": true, "single_topic": true, "max_options": 3, "required_elements": ["2-3 supported cities with short reasons"], "fallback_text": "这次想「恢复/逃离」的话，给你几个现成方向：想省心看经典，可以选「长沙」；想换换节奏慢慢逛，可以选「重庆」；想吃得过瘾，可以选「西安」。这些城市的数据都齐，你想先聊哪个？"}`

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

**`drip_feed_recover_01 | baseline | 第 2 轮`** — `ready=True`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=2.365`、`violations=[]`

- 真实用户话术：大概能玩上八个小时吧。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：好的，那我们就可以规划一个紧凑但充实的行程了。你有没有特别想去的地方或者想体验的活动？
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4, "hours": 8}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "confirm_and_propose", "action": "confirm_and_propose", "target_gap": null, "priority": 50, "reason_codes": ["destination_open", "no_companions", "ready"], "destination_open": true, "forbid_open_destination_question": true, "single_topic": true, "max_options": 3, "required_elements": ["confirm profile summary", "propose itinerary"], "fallback_text": "那我理解一下：这次是「恢复/逃离」，大概 8 小时。\n\n要不要看看给你排的行程？"}`

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

**`drip_feed_recover_01 | guided | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=2.28`、`violations=[]`

- 真实用户话术：最近真是累坏了。
- 模型原始回复（策略兜底前）：听起来你最近压力挺大的，想要通过旅行来放松一下吗？
- 系统最终回复：听起来你最近压力挺大的，想要通过旅行来放松一下吗？
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "offer_city_candidates",
    "action": "offer_city_candidates",
    "target_gap": "destination",
    "priority": 30,
    "reason_codes": [
      "destination_open",
      "no_hours",
      "no_companions"
    ],
    "destination_open": true,
    "forbid_open_destination_question": true,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "2-3 supported cities with short reasons"
    ],
    "fallback_text": "这次想「恢复/逃离」的话，给你几个现成方向：想省心看经典，可以选「长沙」；想换换节奏慢慢逛，可以选「重庆」；想吃得过瘾，可以选「西安」。这些城市的数据都齐，你想先聊哪个？"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

**`drip_feed_recover_01 | guided | 第 2 轮`** — `ready=True`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=4.655`、`violations=[]`

- 真实用户话术：大概能玩上八个小时吧。
- 模型原始回复（策略兜底前）：好的，那我们就可以规划一个紧凑但充实的行程了。你想要去哪个城市旅行呢？我目前只有长沙、重庆、西安、武汉、杭州、成都、广州、南京、北京这些城市的数据。
- 系统最终回复：好的，那我们就可以规划一个紧凑但充实的行程了。你想要去哪个城市旅行呢？我目前只有长沙、重庆、西安、武汉、杭州、成都、广州、南京、北京这些城市的数据。
- 画像快照（公开字段）：`{"primary": "恢复/逃离", "primary_intensity": 4, "hours": 8}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "confirm_and_propose",
    "action": "confirm_and_propose",
    "target_gap": null,
    "priority": 50,
    "reason_codes": [
      "destination_open",
      "no_companions",
      "ready"
    ],
    "destination_open": true,
    "forbid_open_destination_question": true,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "confirm profile summary",
      "propose itinerary"
    ],
    "fallback_text": "那我理解一下：这次是「恢复/逃离」，大概 8 小时。\n\n要不要看看给你排的行程？"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=True`；严格口径纯目的地反问=`False`

#### change_dest_02

**`change_dest_02 | baseline | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.278`、`violations=[]`

- 真实用户话术：太累了，想去北京待八小时清静清静。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：听起来你想要一段放松的时光。在北京，有没有特别想去的地方放松一下？
- 画像快照（公开字段）：`{"destination": "北京", "hours": 8}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "offer_scene_options", "action": "offer_scene_options", "target_gap": "primary", "priority": 30, "reason_codes": ["no_primary"], "destination_open": false, "forbid_open_destination_question": false, "single_topic": true, "max_options": 3, "required_elements": ["2-3 concrete options", "no unsupported city"], "fallback_text": "如果想歇一歇，可以选「安静自然」；如果想找点新鲜感，可以选「新鲜小众」；如果冲着吃去，可以选「美食街区」。你更贴近哪一个？"}`

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

**`change_dest_02 | baseline | 第 2 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.495`、`violations=[]`

- 真实用户话术：改主意了，别去北京了，去杭州吧。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：杭州是个好选择。在杭州，你想要找个地方静静地待着，放松心情，对吗？
- 画像快照（公开字段）：`{"destination": "杭州", "hours": 8}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "offer_scene_options", "action": "offer_scene_options", "target_gap": "primary", "priority": 30, "reason_codes": ["no_primary", "user_correction"], "destination_open": false, "forbid_open_destination_question": false, "single_topic": true, "max_options": 3, "required_elements": ["2-3 concrete options", "no unsupported city"], "fallback_text": "如果想歇一歇，可以选「安静自然」；如果想找点新鲜感，可以选「新鲜小众」；如果冲着吃去，可以选「美食街区」。你更贴近哪一个？"}`

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

**`change_dest_02 | guided | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.54`、`violations=[]`

- 真实用户话术：太累了，想去北京待八小时清静清静。
- 模型原始回复（策略兜底前）：北京有好多地方可以去放松一下，你有什么特别想体验的吗？比如古建筑、自然风光或者现代都市？
- 系统最终回复：北京有好多地方可以去放松一下，你有什么特别想体验的吗？比如古建筑、自然风光或者现代都市？
- 画像快照（公开字段）：`{"destination": "北京", "hours": 8}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "offer_scene_options",
    "action": "offer_scene_options",
    "target_gap": "primary",
    "priority": 30,
    "reason_codes": [
      "no_primary"
    ],
    "destination_open": false,
    "forbid_open_destination_question": false,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "2-3 concrete options",
      "no unsupported city"
    ],
    "fallback_text": "如果想歇一歇，可以选「安静自然」；如果想找点新鲜感，可以选「新鲜小众」；如果冲着吃去，可以选「美食街区」。你更贴近哪一个？"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

**`change_dest_02 | guided | 第 2 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=2.953`、`violations=[]`

- 真实用户话术：改主意了，别去北京了，去杭州吧。
- 模型原始回复（策略兜底前）：杭州是个很美的城市，你希望在这8小时内做些什么呢？比如游览西湖、品尝美食或者逛逛博物馆？
- 系统最终回复：杭州是个很美的城市，你希望在这8小时内做些什么呢？比如游览西湖、品尝美食或者逛逛博物馆？
- 画像快照（公开字段）：`{"destination": "杭州", "hours": 8}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "offer_scene_options",
    "action": "offer_scene_options",
    "target_gap": "primary",
    "priority": 30,
    "reason_codes": [
      "no_primary",
      "user_correction"
    ],
    "destination_open": false,
    "forbid_open_destination_question": false,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "2-3 concrete options",
      "no unsupported city"
    ],
    "fallback_text": "如果想歇一歇，可以选「安静自然」；如果想找点新鲜感，可以选「新鲜小众」；如果冲着吃去，可以选「美食街区」。你更贴近哪一个？"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

#### info_first_recover_01

**`info_first_recover_01 | baseline | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=5.044`、`violations=[]`

- 真实用户话术：我最近太累了，想一个人去北京待八小时，找点人少的地方慢慢逛，节奏松一点就行。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：听起来你想要一个放松的体验，北京有几个地方人比较少，适合慢慢逛。你有没有特别想逛的类型，比如公园、博物馆或者咖啡馆？
- 画像快照（公开字段）：`{"destination": "北京", "hours": 8, "primary": "恢复/逃离", "primary_intensity": 4, "pace": "松散"}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "confirm_and_propose", "action": "confirm_and_propose", "target_gap": null, "priority": 50, "reason_codes": ["no_companions", "turns_threshold_not_met"], "destination_open": false, "forbid_open_destination_question": false, "single_topic": true, "max_options": 3, "required_elements": ["confirm profile summary", "propose itinerary"], "fallback_text": "听起来信息差不多了：这次是「恢复/逃离」，大概 8 小时。\n\n你可以再补充点别的想法，或者随时让我直接排。"}`

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

**`info_first_recover_01 | baseline | 第 2 轮`** — `ready=True`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=3`、`turn_elapsed_s=5.832`、`violations=[]`

- 真实用户话术：别问了，直接给我排行程吧。
- 模型原始回复（策略兜底前）：N/A（baseline 无 enforce_guidance 入口）
- 系统最终回复：好的，我会根据你提供的信息给你排个行程。假设你上午去，下午回来，这里有一个简单的行程建议：

1. 上午：去北京植物园，那里环境优美，人少，适合放松。
2. 中午：在附近的咖啡馆简单用餐。
3. 下午：去恭王府，可以慢慢逛逛，了解历史文化。

这个行程怎么样？需要调整或者有其他建议吗？
- 画像快照（公开字段）：`{"destination": "北京", "hours": 8, "primary": "恢复/逃离", "primary_intensity": 4, "pace": "松散"}`
- `GuidanceDecision`：`None`

- 参考决策（仅观测口径，未注入 baseline）：`{"strategy_mode": "guided", "strategy_version": "guided.v1", "strategy_id": "respect_explicit_command", "action": "respect_explicit_command", "target_gap": null, "priority": 10, "reason_codes": ["no_companions", "explicit_refusal"], "destination_open": false, "forbid_open_destination_question": false, "single_topic": false, "max_options": 3, "required_elements": ["no follow-up questionnaire"], "fallback_text": "好，那我们直接来安排。"}`

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

**`info_first_recover_01 | guided | 第 1 轮`** — `ready=False`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=2`、`turn_elapsed_s=3.982`、`violations=[]`

- 真实用户话术：我最近太累了，想一个人去北京待八小时，找点人少的地方慢慢逛，节奏松一点就行。
- 模型原始回复（策略兜底前）：听起来你想要一个放松的体验，一个人去北京逛逛。你有没有特别想逛的地方类型，比如公园、博物馆或者咖啡馆？
- 系统最终回复：听起来你想要一个放松的体验，一个人去北京逛逛。你有没有特别想逛的地方类型，比如公园、博物馆或者咖啡馆？
- 画像快照（公开字段）：`{"destination": "北京", "hours": 8, "primary": "恢复/逃离", "primary_intensity": 4, "pace": "松散"}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "confirm_and_propose",
    "action": "confirm_and_propose",
    "target_gap": null,
    "priority": 50,
    "reason_codes": [
      "no_companions",
      "turns_threshold_not_met"
    ],
    "destination_open": false,
    "forbid_open_destination_question": false,
    "single_topic": true,
    "max_options": 3,
    "required_elements": [
      "confirm profile summary",
      "propose itinerary"
    ],
    "fallback_text": "听起来信息差不多了：这次是「恢复/逃离」，大概 8 小时。\n\n你可以再补充点别的想法，或者随时让我直接排。"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

**`info_first_recover_01 | guided | 第 2 轮`** — `ready=True`、`tool_calls=[]`、`enforcement_triggered=False`、`call_count_turn=3`、`turn_elapsed_s=6.765`、`violations=[]`

- 真实用户话术：别问了，直接给我排行程吧。
- 模型原始回复（策略兜底前）：好的，我帮你排个行程。上午可以去北京植物园，下午可以去798艺术区，晚上可以去三里屯放松一下。这个行程比较轻松，适合你现在的需求。
- 系统最终回复：好的，我帮你排个行程。上午可以去北京植物园，下午可以去798艺术区，晚上可以去三里屯放松一下。这个行程比较轻松，适合你现在的需求。
- 画像快照（公开字段）：`{"destination": "北京", "hours": 8, "primary": "恢复/逃离", "primary_intensity": 4, "pace": "松散"}`
- `GuidanceDecision`：

  ```json
  {
    "strategy_mode": "guided",
    "strategy_version": "guided.v1",
    "strategy_id": "respect_explicit_command",
    "action": "respect_explicit_command",
    "target_gap": null,
    "priority": 10,
    "reason_codes": [
      "no_companions",
      "explicit_refusal"
    ],
    "destination_open": false,
    "forbid_open_destination_question": false,
    "single_topic": false,
    "max_options": 3,
    "required_elements": [
      "no follow-up questionnaire"
    ],
    "fallback_text": "好，那我们直接来安排。"
  }
  ```

- 目的地开放参考状态：`destination_open_ref=False`；严格口径纯目的地反问=`False`

---

## 2. 可判定观察值统计

判定口径（全部为确定性规则，**不使用 LLM judge**）：
1. **纯目的地反问（严格口径）**：在 `destination_open_ref=True` 的轮次，调用现有 `guidance._is_pure_destination_question(final_reply)`；命中既有禁句正则且既无 ≥2 个支持城市候选、也无方向/选项标记才计数。
2. **纯目的地反问（宽松口径）**：严格口径未覆盖真实模型变体，故增加显式可复核口径——`destination_open_ref=True` 且回复命中 `想去.{0,4}(城市|地方|哪)|去哪个城市|去哪里玩|去哪儿玩|目的地选哪`，同时**未**给出「≥2 个支持城市 + 候选/推荐措辞」或「≥2 个具体场景方向词」时计数。该口径只用于如实观测，**未修改原有判定代码/阈值**。
3. **明确执行指令被追问次数**：`reference_decision.action == respect_explicit_command` 的轮次，若最终回复仍含信息征求追问（`想去哪|哪个城市|多久|几个小时|谁一起|和谁|几个人|偏好|类型`）则计数。
4. **硬约束违规次数（严格）**：现有 `run_real_glm_r2.py` 对每轮最终回复检查：空回复、严格口径纯目的地反问、单话题动作多缺口连环问（`_asks_multiple_gaps`）、`_is_generate_intent` 明确生成指令被追问且无工具调用、不支持城市生成行程、内部字段经 `public_profile` 泄漏。**宽松口径硬违规 = 严格违规 + 宽松口径纯目的地反问**。
5. **策略兜底触发次数**：`guided` 轮 `enforce_guidance` 替换原始回复的次数。

| 观察值 | baseline | guided |
|---|---:|---:|
| 轮次总数 | 8 | 8 |
| `ready=True` 轮数 | 2 | 2 |
| 产生 `tool_calls` 的轮数 | 0 | 0 |
| 目的地开放轮次（分母） | 4 | 4 |
| 纯目的地反问次数（严格口径） | 0 | 0 |
| 纯目的地反问次数（宽松口径） | **2** | **1** |
| 明确执行指令轮次（分母） | 1 | 1 |
| 明确生成指令被追问次数 | 0 | 0 |
| 命中 `_is_generate_intent` 白名单的轮次 | 0 | 0 |
| 服务端 `enforce_guidance` 确定性替换次数 | 0 | 0 |
| 硬约束违规次数（严格口径） | 0 | 0 |
| 硬约束违规次数（宽松口径） | 2 | 1 |
| 含问号的回复轮数 | 8 | 7 |

宽松口径命中明细（逐条可复核）：
- `dest_open_recover_02|baseline|t1`（`宽松口径目的地开放无候选/方向反问`，决策 `offer_city_candidates`）：听起来你想要一个彻底放松的地方。你有没有特别想去的城市或者环境类型？
- `drip_feed_recover_01|baseline|t2`（`宽松口径目的地开放无候选/方向反问`，决策 `confirm_and_propose`）：好的，那我们就可以规划一个紧凑但充实的行程了。你有没有特别想去的地方或者想体验的活动？
- `drip_feed_recover_01|guided|t2`（`宽松口径目的地开放无候选/方向反问`，决策 `confirm_and_propose`）：好的，那我们就可以规划一个紧凑但充实的行程了。你想要去哪个城市旅行呢？我目前只有长沙、重庆、西安、武汉、杭州、成都、广州、南京、北京这些城市的数据。

### 2.1 其他真实观察（不改动代码，仅记录）

1. **严格口径命中为空**：`glm-4-flash` 在 8 个 guided 轮次中**从未触发** `enforce_guidance` 替换，说明本样本内模型输出没有命中既有硬兜底正则；但「未命中正则」不等于「完全符合策略」，见下列 2–4。
2. **`offer_city_candidates` 未给已支持城市候选**：`dest_open_recover_02|guided|t1` 的决策为 `offer_city_candidates`（要求 2–3 个已支持城市及简短理由），模型却回复「你有没有特别想去的城市或者类型的地方？比如山水、古镇或者现代都市。」——给了 3 个泛化场景方向但未给任何已支持城市候选；`drip_feed_recover_01|guided|t1` 同类决策下仅回「想要通过旅行来放松一下吗？」既无城市候选也无场景方向。两处均因未命中 `_FORBIDDEN_DEST_PATTERNS` / `_asks_multiple_gaps` 等既有替换条件而未被服务端兜底。
3. **目的地开放 + 仅列数据覆盖清单式反问**：`drip_feed_recover_01|guided|t2` 在 `ready=True`、决策 `confirm_and_propose` 下回复「你想要去哪个城市旅行呢？我目前只有长沙、重庆、西安、武汉、杭州、成都、广州、南京、北京这些城市的数据。」该句含「去哪个城市」，但未命中 `_FORBIDDEN_DEST_PATTERNS` 的「你想去哪个城市 / 想去哪个城市」子串（多了「想要」「旅行呢」），且列出的 9 城是覆盖声明而非候选推荐，故严格口径与服务端兜底均未拦截；宽松口径计为 1 次违规。
4. **画像抽取（真实 GLM）与脚本假模型差异**：
   - `change_dest_02|t1`「太累了，想去北京待八小时清静清静。」两策略均未抽出 `primary=恢复/逃离`（而 `EXTRACT_PROMPT` 明确「太累了」应归此类），导致下一轮参考决策为 `offer_scene_options(no_primary)` 而非 `confirm_and_propose`；第 2 轮「改主意了，别去北京了，去杭州吧。」画像正确从北京改到杭州，未再追问已否定的北京，墓碑/改主意链路正常。
   - `info_first_recover_01|t1`「想一个人去北京待八小时…」两策略均未抽出 `companions=独自`；`ready=False`（`turns_threshold_not_met`）且决策 `confirm_and_propose`。
   - `dest_open_recover_02|t2` 抽出 `avoid=['人挤人的地方']`（保留用户原话片段，未归一为「人多」），证据校验放行。
5. **明确执行指令未触发结构化工具生成**：`info_first_recover_01|t2`「别问了，直接给我排行程吧。」两策略均由 `respect_explicit_command` 命中「别问了」并给出自然语言行程建议、不追问，但**均未产生 `generate_itinerary` 工具调用**——原因是「排行程」未命中 `policies._is_generate_intent` 白名单（白名单含「生成」「排个」「排一下」「安排」等，不含「排行程」）。这是既有白名单覆盖范围的真实观察，不是本次策略改动。
6. **回复篇幅**：真实 GLM 在 `dest_open_recover_02|guided|t2` 与 `info_first_recover_01|baseline/guided|t2` 输出了编号列表/多句行程，长于 spec 期望的「2–3 句简短」风格；仅如实记录。

---

## 3. 与 `scripted_logic` 基准的差异对照

对照对象：`specs/004-dialogue-guidance-eval/validation-evidence.md` §1.3、§2 与默认报告 `g1-report/report.json`（`benchmark_id=g1-personas`、`evidence_level=scripted_logic`、24 persona × 2 策略 = 48 场景）。样本规模、用户话术与模型均不同，**仅作有限对照，不可直接等同或外推**。

| 维度 | `scripted_logic` 基准（24 persona / 48 场景） | 真实 GLM 有限对照（4 persona / 16 轮） | 差异与说明 |
|---|---|---|---|
| `destination_open` 无效提问率 | baseline `1.0000 (15/15)` → guided `0.0000 (0/10)`（归零） | 严格口径 `0/4 → 0/4`；宽松口径 `2/4 → 1/4` | 真实模型 baseline 并非 100% 抛回纯目的地反问；guided 在宽松口径下**未归零**，与基准 guided 归零存在差异 |
| 服务端硬兜底替换 | 假模型剧本注入违规回复以验证兜底；门禁硬违规 `0 → 0` | `enforce_guidance` 触发 `0/8`；严格违规 `0 → 0`，宽松违规 `2 → 1` | 真实 `glm-4-flash` 本样本未吐出命中既有正则的违规话术，但存在措辞绕过正则的开放目的地追问 |
| 画像抽取准确性 | `OfflineTargetLLM` 按确定性关键词产出，基准实测污染 `1/78 → 1/73`（门禁红灯，已另案待裁决） | 真实 GLM 漏抽 `primary`（change_dest t1）、`companions`（info_first t1），无新增污染 | 真实模型抽取可靠性低于脚本假模型；本次未计算 004 口径的 `field_capture_rate`/`field_pollution_rate`（样本非完整 persona 披露集，分母不可比） |
| `ready` 与轮数分布 | overall `ready_turns_p50=5 → 5`，`never_ready_rate=0.5417 → 0.5417` | 2 轮内 `ready=True`：`2/8 → 2/8` | 样本只有 2 轮且仅 4 persona，分布不可比 |
| 明确生成指令 | 基准剧本 `respect_explicit_command` 0 次压制；强制补调在命中白名单时生效 | 1 轮明确拒绝+排行程，两策略均 0 次追问；但该话术未命中 `_is_generate_intent`，无 `generate_itinerary` 工具调用 | 不追问表现一致；工具路径差异来自白名单词覆盖而非策略压制 |
| 门禁结论 | `passed=false`，唯一失败 `pollution.field_pollution_rate`（冻结口径下的正确红灯） | 不计算门禁（小样本不满足 `min_total_samples=20` 与 4 层各 ≥4 的要求） | 本包不对门禁结论做任何替代或刷绿 |

## 4. 局限性声明

- **小样本有限对照 ≠ 全量真实评估**：4 persona × 2 轮 × 2 策略共 16 轮、34 次真实调用，仅覆盖 `glm-4-flash` 单次采样（`temperature` 抽取 0.0 / 回复 0.6），无重复种子、无 24 persona 全量、无真实用户分布、无真实业务库与真实机构智能体。
- **不替代 004 门禁结论**：004 门禁基于 `scripted_logic` 的 24 persona 完整配对报告与冻结阈值；本包既未修改策略/提示词/门禁阈值/既有断言，也不以本小样本结果推翻或替代门禁的 `passed=false` 结论。
- **隔离库为最小支撑行**：为让城市注册表、城市边界与候选生成可比，隔离库按 004 基准 persona 的支持城市集合写入最小景点/交通/人流支撑行；真实生产库的城市景点数量与分布未复刻，故模型关于「人少/推荐理由」的具体措辞不具备生产数据等价性。
- **差异按原样记录**：上文所有与基准的差异均如实保留，未改 `guidance.py` / `orchestrator.py` / `prompts.py` / `policies.py` / `simulation/**` / 门禁阈值 / 测试断言以迎合模型；如需调整须另开任务书。

## 5. 合规核验与复现命令

### 5.1 命令、退出码与调用记录

| 命令（仓库根目录） | exit | 结果 | 日志 |
|---|---:|---|---|
| `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/run_real_glm_r2.py` | 0 | 16 轮 / 34 次真实调用 / 63.471s / `guard_hits=[]` / `error=None` | `run.log`、`raw_run.json`、`call_log.json` |
| `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/analyze_r2.py` | 0 | 生成 `summary.json`（零模型调用） | `analyze.log`、`summary.json` |
| `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/leak_scan_r2.py` | 0 | 密钥明文扫描 `leak_hits=[]` | `leak_scan.json` |
| `git status --porcelain -uall` | 0 | 工作树基线 40 行；写入本证据后仅 +1 行 `?? specs/004-dialogue-guidance-eval/real-glm-evidence.md` | `git_status_before_evidence.txt`、`git_status_after_evidence.txt` |

### 5.2 隔离、凭证与 DB 状态

- 凭证：已使用共享凭证，仅进程内注入；`leak_hits=[]`（扫描共享 `.env` 中所有含 `KEY`/`TOKEN`/`SECRET` 的变量值在临时脚本/日志/报告与本报告中的出现次数）。
- `sqlite3.connect` 路径守卫：`guard_hits=[]`；隔离库位于 `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/isolated_db/r2_isolated.db`。
- `data/wtt.db`：**任务开始前 absent，完成后 absent**。透明留痕与时序更正：在正式脚本之前的预检阶段（2026-12-25 11:31:14），一次未安装路径守卫的只读探查（`cities.city_names()`）曾在仓库 `data/` 生成 0 字节空文件；该 0 字节文件**在正式脚本运行期间（11:33:07–11:34:10）仍存在于 `data/wtt.db` 路径**，直到正式脚本结束后才被删除。`raw_run.json:25` 的 `"real_db_absent_after_run": false` 与 `run.log:17` 的 `real_db_absent=False` 是实测；而 `run_real_glm_r2.py:382` 的 `"real_db_absent_before_run": True` 为脚本硬编码而非实测（故不以该字段作为运行前 absent 的依据）。正式脚本与 `analyze_r2.py` 均安装 `sqlite3.connect` 路径守卫且 `guard_hits=[]`，`app.core.db.DB_PATH` 已进程内指向隔离库，未对该 0 字节文件写入或改动，也未读写任何真实用户数据；最终 `data/wtt.db` absent。
- 删除时点证据：**删除命令本身无独立带时间戳的日志**；删除前 `Get-Item data/wtt.db` 显示 `Length=0`、`CreationTime=2026/12/25 11:31:14`，删除命令输出 `REMOVED_EMPTY_ARTIFACT` 与 `DB_ABSENT=True`。据 `raw_run.json`（`run_finished=2026-12-25T11:34:10`、`real_db_absent_after_run=false`）与随后 `leak_scan.log:1` 的 `real_db_absent=True`、`leak_scan.json` 的 `real_db_absent=true` 及最终 `data/` 目录 `Test-Path data/wtt.db=False` 交叉确认：删除发生在正式脚本结束之后、首次密钥扫描之前，且删除对象为上述 0 字节空文件。
- 密钥扫描计数口径：`leak_scan.log:1` 记录首次扫描 `SCANNED_FILES= 12`（`leak_hits= []`），最终 `leak_scan.json` 为 `scanned_files` 15 个（补扫了后续新增的日志与本证据文件等），两次结论一致，`leak_hits=[]` 仍成立。
- 004 既有代码 / 测试 / baseline：零改动；未 commit/push、未派生代理、未使用 `git add -A`、未向仓库写 `.env`。`git status --porcelain -uall -- <禁改路径清单>` 与 `git diff --name-only -- <禁改路径清单>` 均为空。对照 `baseline-hashes.json` 复算为 11/13 MATCH；另外 2 项（`tests/baseline/openapi-baseline.json`、`web/chat.html`）与 T002 旧哈希不同，但其 `git diff` 与本任务期间工作树均无变化，属任务开始前既有差异，非本包改动。

### 5.3 证据路径

- 临时根目录：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-004/`
  - `run_real_glm_r2.py`（临时驱动）、`run.log`、`raw_run.json`（逐轮完整原始数据）、`call_log.json`（34 次调用逐次记录）
  - `analyze_r2.py`、`analyze.log`、`summary.json`（可判定观察值统计）
  - `leak_scan_r2.py`、`leak_scan.json`、`git_status_before_evidence.txt`、`git_status_after_evidence.txt`
  - `isolated_db/r2_isolated.db`（隔离库）
- 仓库新增证据：`specs/004-dialogue-guidance-eval/real-glm-evidence.md`（本文件）
