# 媒体/点评/UGC 平台数据接入调研：小红书 · 携程 · 虎扑（含大众点评、马蜂窝、抖音本地生活补充）

- 调研日期：2026-12-24
- 调研方式：联网搜索 + 阅读官方文档/开源仓库 README 与 LICENSE（未实际调用任何平台接口、未抓取任何数据）
- 调研者：researcher 子代理
- 说明：文中标注【推断】的内容为基于来源的合理推理，非原文/实测；所有平台条款类结论建议在正式接入前请法务复核。

---

## 一、结论速览

1. **三家平台都没有面向"第三方读取公开 UGC 内容"的官方 API。** 官方开放能力全部服务于自家业务闭环：小红书是登录/电商店铺/广告投放/分享；携程是分销联盟与企业商旅；虎扑干脆没有任何公开开放平台。
2. **MCP 生态全是社区逆向实现**（Playwright + Cookie/扫码登录），无一官方背书，个人研究可用、生产/商用风险自担。小红书 MCP 生态最活跃（头部项目 13k+ stars）；携程有少量 MCP；虎扑只有"热榜聚合"类浅层 MCP。
3. **开源采集实现**以 MediaCrawler 生态为代表，但许可证几乎全部**禁止商用**（自定义非商业许可 / GPL-3.0 / 无许可证），且依赖逆向签名，属于"source-available"而非 OSI 开源。
4. **法律红线明确**：国内已有成熟判例（大众点评诉百度，反不正当竞争法第二条，判赔 300 万；另诉百度地图案索赔 9000 万），批量抓取平台 UGC 点评/笔记用于替代性服务是高风险行为，与是否遵守 robots 协议无关。
5. **接入建议**：虎扑可走"在线实时查（匿名 SSR 接口，限频）+ 本地证据缓存"；小红书/大众点评/马蜂窝/抖音本地生活建议"演示数据 + 人工导入 + 本地证据缓存"；携程按数据类型分流——价格/库存类在线查（若有联盟商务通道），内容/攻略类用演示数据。所有来源都应保留"来源 URL + 抓取时间 + 原始载荷"的本地证据缓存以保证离线可复现。

---

## 二、小红书（Xiaohongshu / RedNote）

### 2.1 官方 API / 开放平台

有四个官方入口，但**没有一个能读取平台公开笔记/评论**（来源：everyinfra 2026-11-24 逐入口核查 + open.xiaohongshu.com 官方文档）：

| 入口 | 面向 | 资质门槛 | 能拿到什么 |
|---|---|---|---|
| 账号开放平台 openaccount.xiaohongshu.com | 接入"小红书登录"的应用 | 创建应用，审核约 1–3 个工作日 | 登录用户的 nickname/avatar/gender/region；scope 仅 `basic_info` 开放，`read_notes` 等仍为"规划中" |
| 电商开放平台 open.xiaohongshu.com | 商家自研 / 软件服务商 | **企业资质**，仅店铺主账号可授权 | 授权店铺自身的商品/订单/售后/财务；约 11 类 109 个接口，全是店铺经营接口（2026-12-18 腾讯云社区文章核查） |
| 聚光 Marketing API ad.xiaohongshu.com | 投放品牌/代理商 | 由小红书销售发起审批 | 自己广告账户的报表与投放管理 |
| 分享开放平台 agora.xiaohongshu.com | 想分享内容到小红书的 App | 页面介绍即可 | 仅分享/发布能力，**无读取** |

- 鉴权：OAuth 2.0（账号平台）；电商平台为 appId + 签名（授权码 10 分钟、accessToken 7 天、refreshToken 14 天）。
- 费用/配额：官方文档含"接口限流说明"；未见公开定价。【推断】聚光 API 按广告投放体系计费，非数据接口费用。
- **结论：以"获取平台 UGC 内容"为目标，官方 API 路径不存在。**

### 2.2 MCP Server（均为社区项目，无官方）

| 项目 | 技术栈 | 成熟度/维护 | 鉴权 | 能力 | 许可证 |
|---|---|---|---|---|---|
| xpzouying/xiaohongshu-mcp | Go + Playwright | 头部，约 13k stars，活跃维护（2026-12 有更新分支生态） | 本地扫码登录，Cookie 持久化（≈7–30 天有效） | 搜索/推荐/笔记详情/评论/主页 + 发布/点赞/收藏/评论 | **未标注开源许可证**（第三方监测"未检测到开源协议"）→ 默认保留所有权利 |
| sinmentis/xiaohongshu-mcp-readonly | Go | xpzouying 项目的只读改造版，2026-12 更新 | 本机扫码，Cookie 不交给 AI 客户端 | 6 个只读工具（搜索/详情/评论/主页） | Apache-2.0 |
| haoyu-haoyu/xhs-mcp | Python + Playwright | 中等 | 扫码或手工导入 Cookie | 搜索/详情/评论，核心采集逻辑提取自 MediaCrawler | **仅限非商业学习** |
| CubericW/mediacrawler-mcp 等 | Python | 包装 MediaCrawler/Apify | Cookie 或 Apify token | 多平台搜索/详情/创作者内容 | 随上游 MediaCrawler（非商业） |

- 反爬机制：社区实现通过 Playwright 注入页面调用前端签名函数 `window._webmsxyw` 生成 X-S/X-T 头，再构造 x-S-Common；配 stealth.js 反检测；内置 2–5 秒随机请求间隔。
- 风险：所有实现均依赖**非公开 API**，平台可随时改签名/风控导致失效；使用账号可能被风控。

### 2.3 开源抓取实现

| 项目 | 许可证 | 维护 | 依赖 | 备注 |
|---|---|---|---|---|
| NanmiCoder/MediaCrawler（≈67k stars） | **非商业学习使用许可证 1.1**（SPDX: NOASSERTION，禁止商用、禁止大规模爬取） | 活跃（2026 年持续更新） | Python + Playwright | 小红书/抖音/快手/B站/微博/贴吧/知乎七平台；"source-available"而非 OSI 开源 |
| JoeanAmier/XHS-Downloader（≈13k stars） | GPL-3.0 | 活跃 | Python | 链接解析/作品下载，走签名逆向 |
| Spider_XHS、xhs（Python 客户端） | 各异 | 参差 | Python | 数据采集/运营向 |

### 2.4 合规风险

- 直接风险：违反平台用户协议；批量抓取笔记用于产品展示可能触发《反不正当竞争法》第二条诉讼（参考点评诉百度判例逻辑：竞争关系 + 实质性替代 + 平台投入成本）。
- 许可证风险：MediaCrawler 等商用即违反其许可证；xpzouying/xiaohongshu-mcp 无许可证即默认不可用。
- 【推断】小红书 2026 年起对数据合规明显收紧（账号平台权限页近八个月未更新新 scope），官方对第三方内容读取无放开迹象。

### 2.5 在线 vs 本地

- 时效性：笔记内容热榜/搜索结果变化快，但单条笔记内容基本静态 → 适合**按需在线查（仅限个人研究/演示）或演示数据**。
- 授权/条款：无授权通道 → 商用产品内嵌抓取不可行。
- 建议：**演示数据 + 人工导入（JSON/截图/链接清单）+ 本地证据缓存**。如仅做内部研究，可用社区只读 MCP（sinmentis 版，Apache-2.0）配合专用小号，严格限频，产物落本地缓存。

---

## 三、携程（Ctrip / Trip.com）

### 3.1 官方 API / 开放平台

携程没有"公开内容 API"，但有成熟的**分销/商务合作**体系（来源：携程开放平台相关报道与联盟对接文章）：

| 通道 | 面向 | 资质/流程 | 能拿到什么 | 费用 |
|---|---|---|---|---|
| 携程联盟 / 开放平台（CPS 分销） | 内容站点、博主、平台类伙伴；分享推广对**个人开放** | 注册→站点/账号审核；API 合作面向较大平台（文中点名抖音、小红书均接入过携程货源） | 转链、订单同步、佣金数据；**深度库存 API 需单独申请** | 接口本身免费，按成交扣佣金（酒店约 2%–8% 浮动） |
| 酒店直连 / 底价分销（供应商侧） | 供应链伙伴 | 企业资质 + 对公账户 + 商务签约，部分场景保证金 | 库存、房态、价格、预订全流程 API | 商务谈判 |
| 企业商旅 API | 企业客户 | 企业认证 + OAuth2.0 | 差旅预订/审批/报表 | 商务合同 |
| 网站联盟 OpenAPI 2.0（度假等） | 联盟伙伴 | 联盟审核 | 产品物料、推广链接 | 佣金制 |

- 注意：市面上存在"爬虫抓取型"三方 OTA 接口商，行业文章明确提示其**违规且丢单率高**，只认官方或聚合平台的官方直连通道。
- **结论：拿"公开点评/攻略 UGC"无官方通道；拿"价格/库存/可订"有企业级商务通道。**

### 3.2 MCP Server（社区，无官方）

- weber-pan/ctrip-mcp：Playwright 打开携程 m 端 H5 SPA，抓 `ProductInfo_2nd_V3_h5` 等 5 个 GraphQL 接口真实响应，确定性解析出线路/122 天价格日历/酒店/点评/签证信息；携程 5 个工具无需登录，另打包 4 个小红书工具（需 Cookie）。
- Bill666666/trip-mcp：TypeScript + Playwright，携程社区（Trip Moments）笔记查询与图文**发布**，本地扫码登录，0.1.0 开发预览版。
- jimmylang74/flight_search_mcp：Playwright 爬飞猪/携程航班价格；文档明确携程桌面版有 **whaleguard 反爬**无法匿名访问，需走移动版 H5 表单交互，单次查询约 1 分钟。
- 对比：途牛（tuniucorp）有**官方 remote MCP**（openapi.tuniu.cn，API Key 鉴权），说明国内 OTA 中途牛官方 MCP 先行，携程官方暂无。
- 未见官方携程 MCP。

### 3.3 开源抓取与反爬现状

- 携程桌面站风控（whaleguard、登录墙、滑块）较强；移动 H5 相对可读但依赖 SPA 内嵌 GraphQL。
- 公开实现均基于 Playwright 演示级抓取，无大规模生产级开源项目；合法分销数据应走联盟 API。
- 许可证：上述 MCP 项目多为个人项目，接入前需逐个核对 LICENSE。

### 3.4 可获取字段 / 更新频率（社区实现口径）

- 跟团/度假产品：线路、子产品、价格日历（122 天）、酒店、真实点评、签证信息；价格分钟级波动。
- 酒店房价：房型 + 晚均价（约 5 秒/次查询）。
- 航班：航班号/时刻/价格。
- 内容（Trip Moments 笔记）：标题、图文、发布状态（需登录自己的账号）。
- 官方联盟 API：产品物料、推广链接、订单/佣金数据（数据口径以联盟后台为准）。

### 3.5 在线 vs 本地

- 价格/房态/航班：时效极强、波动分钟级 → **必须在线实时查**（缓存只会造成错误报价）；若拿到联盟 API 则按接口限流缓存短 TTL。
- 点评/攻略内容：变化慢 → 可本地缓存证据，长期复用。
- 条款：抓取 H5 接口违反平台协议；联盟 API 数据使用受协议约束（不得转售原始数据）。
- 建议：**价格类在线查（优先争取携程联盟/直连商务通道），内容类演示数据/人工导入**；无论哪条路都保留证据缓存（URL + 时间 + 载荷）。

---

## 四、虎扑（Hupu）

### 4.1 官方 API

- **无任何官方开放平台/开发者 API**（多方来源一致：CSDN 文库问答、社区逆向项目）。所有可用接口均来自其 Web/移动端前端的非公开 HTTP 接口。
- 已被社区梳理清楚的接口面（来源：bidabrain/hupuX 的 `doc/api/` 文档）：
  - 移动端 SSR（m.hupu.com）：首页推荐、专区、帖子详情，解析页面内 `__NEXT_DATA__` JSON，**未登录可用**；
  - 桌面端 REST（bbs.hupu.com）：评论列表、子回复、收藏、点赞、回复、发帖（登录态）；
  - my.hupu.com/pcmapi：个人资料、消息中心（需 Cookie）；
  - 赛程/比分：match-api.hupu.com 的 `getScheduleListByTagForH5`、games.mobileapi.hupu.com 的 `score_tree`，**读匿名可用**，打分/评论需登录。
- 反爬现状：相对较弱（无签名逆向门槛，主要靠 SSR 数据内嵌），匿名读公开内容可行；但服务条款仍禁止采集。

### 4.2 MCP Server

- **无深度虎扑 MCP**。现有"虎扑 MCP"能力全部来自热榜聚合类项目：`@wopal/mcp-server-hotnews`（虎扑热榜等 9 个来源，数据来自第三方聚合 api.vvhan.com）、newsnow-mcp-server（虎扑主干道热帖）、wangtsiao/pulse-cn-mcp（虎扑 BXJ 热搜，标注"🔜"开发中）。这些只能拿到**热榜标题/链接**，拿不到帖子正文与回复。
- 【推断】基于 hupuX/OpenCLI 的接口知识，自建一个只读虎扑 MCP（热帖列表 + 帖子详情 + 回复）技术门槛是三者中最低的。

### 4.3 开源实现

| 项目 | 许可证 | 状态 | 说明 |
|---|---|---|---|
| bidabrain/hupuX | 【未核实，接入前查 LICENSE】 | 活跃 | KMP 第三方客户端，附带最完整的中文接口文档（含移动端/桌面端/图床/赛程评分） |
| tamnd/hupu-cli | 【未核实】 | 活跃 | 纯 Go 单二进制，浏览帖子/回复/用户内容为结构化记录，无需 API key |
| OpenCLI hupu adapter | — | — | 命令行适配器：hot/detail/reply/likes，输出含亮评数、板块、URL |

### 4.4 可获取字段

- 板块热帖：rank、帖子 id/url、标题、发布时间、作者、回复数、浏览数、亮评数、板块名（每页约 50 条）。
- 帖子详情：正文、作者 id、回复/浏览/推荐/亮评数、IP 属地、板块。
- 赛程比分：赛程列表、球员评分、技术统计（匿名可读）。
- 更新频率：热帖列表实时变化；帖子内容基本静态。

### 4.5 在线 vs 本地

- 时效：热帖/比分实时性强；单帖内容静态 → **在线实时查热帖 + 本地缓存帖子全文证据**。
- 条款/风险：无官方授权；但公开页面匿名读取、低频访问的风险等级在三者中最低（【推断】无针对第三方采集的公开诉讼案例，法律风险仍不可为零）。
- 建议：**在线实时查（限频、只读公开内容）+ 本地证据缓存**；若项目需要商用分发，则降级为演示数据 + 人工导入。

---

## 五、补充平台

### 5.1 大众点评（美团体系）

- 官方 API：美团/点评开放接口主要面向**商家经营**（团购核销、报表），**不提供面向第三方的通用商户评价数据接口**；历史上"点评开放 API"门槛极高且已收缩。个人开发者基本拿不到。
- MCP：无可信开源实现。
- 开源抓取：页面数据 Ajax 加密 + 强反爬（频率/设备指纹/登录态），无可靠公开实现。
- **法律风险为全行业最高**：大众点评诉百度案（上海汉涛 v. 百度，2016–2017，判赔 300 万元 + 停止使用）是国内外不正当竞争数据抓取标杆判例；后续大众点评诉百度地图另案索赔 9000 万。法院逻辑：竞争关系 + 实质性替代 + 平台投入成本 → 即使遵守 robots 协议也可能构成不正当竞争。
- 建议：**只做演示数据 / 人工导入**。商户名/地址/电话等少量基础信息可走地图检索等公开渠道；评价文本批量搬运绝不可作为产品数据源。

### 5.2 马蜂窝（Mafengwo）

- 官方 API：有 `open.mafengwo.cn` **旅行商城开放平台**，但仅面向**已入驻商家**：需先在商家后台提交店铺资质、财务结算信息并签署《平台服务协议》，审核 7 个工作日，线下签约需邮寄合同。鉴权为 partnerId + client_credentials token（120 分钟）+ AES256/CBC 加密 data + MD5 签名。接口覆盖商城商品/订单，**不含攻略/游记内容读取**。
- 注意：腾讯云社区出现的"马蜂窝 API 详情接口"类文章（o0b.cn 等短链推广）【推断】为第三方灰产数据服务伪装成"官方"，不是官方通道。
- MCP / 开源抓取：无可信实现；攻略内容爬取同样受反不正当竞争法约束（马蜂窝自身曾因数据问题卷入舆论事件，对其数据权益保护意识强【推断】）。
- 建议：**演示数据 / 人工导入**。

### 5.3 抖音本地生活（抖音开放平台 · 生活服务）

- 官方 API：存在且较完整（POI 关联、门店管理、团购上架、核销、结算），但门槛为**企业主体 + ICP 备案主体一致 + 服务商注册资本 ≥100 万 + 保证金**，且能力服务于"为商家做代运营/核销"，不提供第三方读取公开点评/视频内容的数据接口。
- 内容侧：抖音开放平台提供围绕抖音号的视频/粉丝数据能力，仅限授权自己的账号。
- MCP / 开源抓取：MediaCrawler 支持抖音（非商业许可）；无官方 MCP。
- 建议：**演示数据 / 人工导入**；若未来真做团购核销类业务，走官方服务商路径。

---

## 六、共性问题：可获取字段 / 更新频率 / 合规边界

- 可得字段总表见第七节汇总表；更新频率共性：**列表/热榜/价格 = 分钟级，单条内容 = 静态**。
- 合规可用（相对安全）：平台官方联盟/分销 API 数据、商家自有后台数据、少量公开基础信息（名称/地址）经正常检索获取、用户主动授权导入的自己的内容。
- 不建议：批量抓取 UGC（笔记/点评/回帖）用于产品展示或转售；使用无许可证或禁商用许可证的开源爬虫做商用；使用灰产第三方"数据 API"服务商（合规责任不随外包转移）。
- 隐私：用户手机号、地址、IP 属地、未公开的画像数据一律不碰；《网络数据安全管理条例》与《个保法》适用。

## 七、接入形态建议与本地证据缓存

统一建议：所有来源（无论在线还是演示）都建立**本地证据缓存**（记录：来源 URL、平台、抓取/导入时间、原始 JSON 或截图、字段映射版本），目的有四：离线可复现（演示/评测可重放）、失效降级（在线通道挂了可用缓存兜底）、审计追溯、避免重复请求。

接入形态逐平台建议：

- **小红书**：演示数据 + 人工导入为主；内部研究可用 sinmentis/xiaohongshu-mcp-readonly（Apache-2.0，只读）+ 专用账号 + 严格限频，产物即入本地证据缓存。不建议自建爬虫、不建议商用抓取。
- **携程**：价格/房态在线实时查（短期 TTL 缓存），优先争取携程联盟 API/直连商务通道；内容/攻略用演示数据 + 人工导入。
- **虎扑**：在线实时查热帖/赛程（匿名、限频）+ 帖子全文本地缓存；如需商用分发降级为演示数据。
- **大众点评 / 马蜂窝 / 抖音本地生活**：演示数据 + 人工导入，不做自动采集。

---

## 八、汇总表：平台 × API/MCP/开源实现 × 合规结论 × 建议在线/本地策略

| 平台 | 官方 API | MCP Server | 开源实现 | 合规结论 | 建议策略 |
|---|---|---|---|---|---|
| 小红书 | 有 4 入口（登录/电商/聚光/分享），**均不能读公开笔记**；电商 API 需企业资质 | 社区多个（xpzouying 13k★ 无许可证；sinmentis 只读版 Apache-2.0）；无官方 | MediaCrawler（非商业许可）、XHS-Downloader（GPL-3.0）等 | 商用抓取：高风险 + 许可证禁止；个人研究：可控但违反 ToS | 演示数据 + 人工导入 + 证据缓存；研究场景用只读 MCP 限频 |
| 携程 | 联盟 CPS API（个人可分享、API 需商务）、酒店直连、企业商旅；**无公开内容 API** | 社区 ctrip-mcp / trip-mcp / flight_search_mcp（Playwright 逆向）；无官方 | 少量演示级 Playwright 项目 | 价格走官方联盟合法；抓 H5 违反 ToS | 价格在线查（争取联盟通道）；内容演示数据 + 证据缓存 |
| 虎扑 | **无官方 API** | 无深度 MCP，仅热榜聚合类（第三方数据源） | hupuX（含完整接口文档）、hupu-cli、OpenCLI | 匿名低频读公开页风险最低，但仍违反 ToS | 在线实时查（限频）+ 本地证据缓存；商用则演示数据 |
| 大众点评 | 无可用第三方数据 API（仅商家经营接口） | 无可信实现 | 无可靠公开实现（强加密+强反爬） | **风险最高**，有判赔 300 万标杆判例 | 仅演示数据 / 人工导入 |
| 马蜂窝 | 商城开放平台 API 仅限入驻商家；无攻略内容 API | 无 | 无可信实现 | 商家 API 合法但不适用；抓攻略违规 | 演示数据 / 人工导入 |
| 抖音本地生活 | 生活服务商家应用 API（企业 + ICP + 注册资本门槛），仅商家/服务商经营用 | 无官方 | MediaCrawler 支持（非商业许可） | 经营对接合法但门槛高；内容抓取违规 | 演示数据 / 人工导入 |

---

## 九、一手来源 URL（主要）

- 小红书开放平台文档：https://open.xiaohongshu.com/document/developer/file/52 、https://open.xiaohongshu.com/document/developer/file/295
- 小红书四入口对比核查：https://everyinfra.com/blog/xiaohongshu-api-official-vs-third-party
- xpzouying/xiaohongshu-mcp 生态：https://github.com/topics/xiaohongshu-mcp 、https://github.com/sinmentis/xiaohongshu-mcp-readonly 、https://github.com/haoyu-haoyu/xhs-mcp
- MediaCrawler 许可证原文：https://github.com/TsengX/MediaCrawler_fork/blob/main/LICENSE （镜像官方 Non-Commercial Learning License 1.1）；项目活跃度核查：https://hysenlabs.com/projects/nanmicoder-mediacrawler
- awesome-xiaohongshu-tools：https://github.com/bluescorpio/awesome-xiaohongshu-tools
- 携程联盟/开放平台对接分析：https://www.yunzhanxinxi.com/detail/4817/2.html 、https://www.yunzhanxinxi.com/detail/4980/0.html 、http://tech.sina.cn/csj/2020-09-14/doc-iivhuipp4203431.d.html
- ctrip-mcp：https://github.com/weber-pan/ctrip-mcp ；trip-mcp：https://github.com/Bill666666/trip-mcp ；flight_search_mcp：https://github.com/jimmylang74/flight_search_mcp ；途牛官方 MCP 对照：https://github.com/zackchewa/awesome-china-mcp
- 虎扑接口文档（hupuX）：https://github.com/bidabrain/hupuX 、https://raw.githubusercontent.com/bidabrain/hupuX/main/doc/api/README.md ；hupu-cli：https://github.com/tamnd/hupu-cli ；OpenCLI：https://opencli.info/docs/adapters/browser/hupu.html
- 虎扑热榜 MCP：https://www.npmjs.com/package/@wopal/mcp-server-hotnews
- 大众点评诉百度判例解析：https://juejin.cn/post/7433627584468467762 、https://zhuanlan.zhihu.com/p/114298103 ；点评数据获取现状：https://www.jizhil.com/global-data/19096.html
- 马蜂窝开放平台（官方）：https://open.mafengwo.cn/support/743.html 、https://open.mafengwo.cn/support/6589.html
- 抖音开放平台生活服务：https://partner.open-douyin.com/docs/resource/zh-CN/local-life/introduction/overview 、https://developer.open-douyin.com/docs/resource/zh-CN/thirdparty/overview/businessintroduction/livingService

## 十、不确定处 / 建议下一步

1. hupuX、hupu-cli、ctrip-mcp 等社区项目的 LICENSE 原文未逐个核实，接入前必须查仓库 LICENSE。
2. 小红书账号平台 scope 是否已从 `basic_info` 扩展（页面 2026-08 后状态未再核实）。
3. 携程联盟 API 的具体接口清单、配额与佣金率以联盟后台/商务合同为准，公开资料只有区间值。
4. 各平台反爬策略持续演变，本文"反爬现状"仅为 2026-12 时点快照。
5. 若项目确定要接某一来源，下一步建议：先做一次"人工导出样例数据"验证字段覆盖，再决定是否投入在线通道（虎扑/携程价格除外，这两条有现成在线路径）。
