# 调研报告：旅游一日行程地图的交互形式

- 日期：2026-12-24
- 调研背景：本项目前端使用 Leaflet，聊天/行程页已有行程时间线与地图，行程站点已有经纬度。目标：优化"时间线 ↔ 地图"联动体验。
- 方法：联网检索（websearch）+ 读官方文档/插件 README/产品页。文中区分【文档原文/产品描述】与【推断/经验总结】。

---

## 1. 常见地图交互模式盘点

| 模式 | 说明 | 一日行程适配度 |
|---|---|---|
| **Marker（编号点标记）** | 每个站点一个标记，配序号/图标区分类型（景点/餐食/酒店）。一日行程 5–10 个点，无需聚合。 | ★★★★★ 核心 |
| **Polyline（路线连线）** | 按访问顺序连接站点。可选：直线（免费、零依赖）或真实道路路径（需路线服务）。 | ★★★★★ 核心 |
| **Timeline-sync（列表↔地图双向联动）** | 单一选中状态作为唯一数据源；点列表→地图聚焦+高亮；点地图→列表滚动到对应卡片（scroll-into-view）。"高亮但滚出视野的行等于没用"——联动必须双向补齐。 | ★★★★★ 本项目主要目标 |
| **Hover/Highlight** | 桌面端 hover 预览（弱高亮），click 后保持选中（强高亮）；选中态必须明显强于 hover 态，否则用户分不清"悬停"与"已选中"。 | ★★★★ |
| **Click-to-focus** | 点击站点 → `flyTo`/`panTo` + 打开 popup；点击地图空白/关闭 popup → 清除选中。 | ★★★★ |
| **Zoom/Cluster** | 点数超过 ~500–1000 才需要 markercluster。一日行程完全不需要。 | ★（不建议引入） |
| **Directions（真实导航路径）** | 调用 OSRM/OpenRouteService 等返回沿道路的路径折线 + 步行/驾车时长。 | ★★★ 增强项 |
| **Step-by-step route** | 转向指示逐步播放（LRM itinerary 面板）。对"看行程"场景过重，更适合导航场景。 | ★★ |
| **图层切换（Layer toggle）** | Google My Maps 的"一天一层/一类一层"开关。一日行程通常只需"只看地图 vs 全览"即可。 | ★★★ |
| **动画（snake/ant-path）** | 路线描边动画（snakeIn）、蚂蚁线流动，用于强调路线方向感。锦上添花。 | ★★★ |

来源：Map Library《7 Best Map Interaction Patterns》、uxpatterns.dev Timeline 模式、coordinated-data-views 模式、dev.to 上 ~280 点实测评述（见文末来源）。

---

## 2. Google Maps 类与旅游类产品的做法

### Google 系
- **Google My Maps**【产品描述】：按"天"或"类别"建 layer，可逐层开关避免拥挤；pin 支持颜色编码、备注、链接；内置 directions 工具画步行/驾车路线；可分享。弱点：**它是地图不是行程**——没有时间线、没有时长计算，所以常和专门的行程应用搭配使用。
- **Google Maps（Explore / Add Stops）**【产品描述】：在途用 Explore 找周边咖啡、卫生间、临时活动；"Add Stops" 在已有路线中插入中途点。

### 旅游行程类
- **Sygic Travel / Tripomatic**【产品描述】：主打 **map-centric**——把地图放在整个规划界面的中心，而不是"先写清单再看地图"；创建逐日行程后**自动在地图上展示行程**，并提示当天强度（demanding）。
- **Wanderlog / Tripomatic 类**【产品描述】：景点目录 + 地图式日规划；用户普遍反馈"在地图上看到每个点在哪"是核心诉求。
- **现代行程规划 UI 模式**（VP0 的一篇 AI 行程规划 UI kit 文章）【观点/总结】：四个关键面——约束输入、**带交通时间的逐日时间线**（两站之间的"诚实步行 20 分钟"是一等公民行）、**一张与列表双向同步的地图**（selection synced both ways）、拖拽重排。
- 共同点（推断归纳）：① 一张地图 + 一条时间线，双向同步；② 站点间交通时间显式可见；③ 地图永远反映"当前选中/当前日"；④ 移动端用底部 sheet 折叠列表、展开地图。

**适合一日行程的组合**（推断）：编号 marker + 顺序 polyline + 双向选中同步 + 点击聚焦，全部可离线/本地完成；真实道路路线与段间时长作为二期增强。

---

## 3. Leaflet 能力边界

### 原生可做（零插件、零外部服务）
- `L.marker` + 自定义 `divIcon`（编号气泡、选中态样式）、`bindPopup`/`bindTooltip`。
- `L.polyline`（直线路线）+ 样式（颜色/虚线/权重）；`L.polylineDecorator` 式箭头可用插件。
- `L.featureGroup(markers)` + `map.fitBounds(group.getBounds(), {padding, maxZoom})` 一键全览。
- `flyTo` / `panTo` / `setZoom` 聚焦动画；`zoomSnap` 调粒度。
- 事件：marker `click`/`mouseover`/`mouseout`、`map.moveend`。
- 交互式图层管理：`L.control.layers` / `layerGroup`（如"仅显示选中段"）。

### 需要插件（轻量、本地）
- **leaflet-ant-path**：蚂蚁线流动动画，强调路线方向。
- **leaflet-polylinedecorator**：箭头/沿线符号（注意：每个符号是真实 layer，大量符号影响性能；一日行程规模无碍）。
- **Leaflet.markercluster**：点聚合——**一日行程不需要**（经验阈值 ~500–1000 点）。
- **Leaflet.RoutingMachine**：完整的路线编辑 UI（可拖拽 waypoint、文本 itinerary 面板）——对本项目偏重，见下。

### 需要外部服务/自建（成本与风险点）
- **真实道路路径 + 步行/驾车时长**：必须接路线后端。选项：
  - **OSRM demo server**【官方文档原文】：仅适合 demo，"free but comes with a usage policy and without any warranties or SLA"，且经常宕机/限流（有中文实践文章记录 429 限流问题）。生产必须自建 OSRM 或换 OpenRouteService / Mapbox Directions / GraphHopper（各有免费额度，需 API key）。
  - LRM 本身只是前端（waypoint 编辑 + 展示），不含地理编码与地标数据，geocoder 也要另配（Nominatim 等）。
- **地理编码**（如果未来要从地址补经纬度）：需 Nominatim/Mapbox 等服务；本项目站点已有经纬度，暂不需要。

**结论（推断）**：本项目"一日行程"的规模下，核心体验全部可用 Leaflet 原生 + 0–1 个轻量插件实现；真实路线服务是可选增强，接入前用直线 polyline 即可，但要给用户标注"示意路线"。

---

## 4. 推荐交互方案（针对本项目）

### 4.1 数据模型：单一选中状态（最重要）
【推断，综合 coordinated-data-views 与 happydesign 文章】时间线与地图都**不拥有自己的选中状态**，只有一个 `selectedStopId`；两侧渲染都从它读。避免的坑：
- 点列表后地图聚焦触发 `moveend` → 又反过来重排列表 → 丢滚动位置。对策：程序化移动地图时打 `programmaticMove` 标记，在 `moveend` 里跳过；列表滚动定位用卡片 `offsetTop` 像素值，不用百分比。
- 搜索/筛选变化时：若有选中，重渲染后把列表滚回选中卡片；无选中时地图 `fitBounds` 加 500ms debounce，避免打字时镜头乱跳。

### 4.2 时间线 → 地图
- 点击/触摸时间线卡片：`map.flyTo(latLng, max(当前zoom, 15))`（或 `panTo`，移动端避免飞行动画眩晕）；选中 marker 换强样式（放大 + 高亮色 + halo/描边）。
- 时间线 hover（仅桌面，`@media (hover: hover)`）：marker 弱高亮。选中态视觉强度必须 > hover 态。
- 打开绑定 popup 展示站点摘要；popup 内容与时间线卡片信息一致。

### 4.3 地图 → 时间线
- 点击 marker：设 `selectedStopId`，时间线 `scrollIntoView({block:'center', behavior:'smooth'})` 到对应卡片并高亮。
- 点击地图空白/关闭 popup：清选中（可选：回到全览 bounds 或保持不动——建议保持不动，减少镜头跳变）。

### 4.4 路线展示
- **一期（零依赖）**：`L.polyline` 直线按访问顺序连接，灰色/品牌色细线；选中某站时，将其**前一站→当前站**那段换强色（分段 polyline，而非一条整线，方便局部高亮）。标注"示意路线，非实际道路"。
- **二期（增强）**：接 OSRM 自建 / OpenRouteService（步行 profile），返回真实路径折线与每段步行时长，把"段间交通时间"回填到时间线（呼应旅游产品"travel time 一等公民"模式）。接口失败时静默降级回直线 polyline。
- 可选动画：leaflet-ant-path 蚂蚁线仅用于"选中段"，避免整图动画噪音。

### 4.5 视图管理
- 初始与"重置"按钮：`fitBounds(featureGroup.getBounds(), {padding:[50,50], maxZoom:16})`。
- 每个站点 marker 用 `divIcon` 显示序号，与时间线卡片序号一致（色彩编码两视图统一，"表里同色"原则）。
- 站点 < 2 个时只显示 marker 不画线。

### 4.6 空态与降级
- 无站点/无经纬度：地图显示城市中心默认视野 + 居中空态文案（"暂无带位置的站点"），不显示错误样式。
- 部分站点缺经纬度：跳过该点画线（直线只连有效点），时间线上对该站弱化处理或提示"未定位"。
- 路线服务失败：降级直线 + 不弹错误打扰（推断）。

### 4.7 移动端注意点
- **`invalidateSize()`**：任何布局变化（sheet 展开/收起、tab 切换、抽屉）后必须调用，否则瓦片错位/`fitBounds` 失效【官方文档 + gis.stackexchange】。移动浏览器 resize 高频触发，建议 ~150ms debounce。
- `fitBounds` 的 `padding`/`paddingTopLeft`/`paddingBottomRight` 用来给底部 sheet / 顶部 UI 留白，避免目标点被遮挡；注意 padding 过大时可能把镜头拉得过远（Leaflet issue #4528），要配 `maxZoom`。
- 底部 sheet 模式：列表收到 peek 态（~2–3 卡片高）时地图保持对选中点的聚焦，不要因 sheet 收起而重置镜头【happydesign 文章的实测场景】。
- 触屏无 hover：hover 效果只在 hover 设备生效；点按行为统一走 click。
- 手势：保留默认拖动/双指缩放；程序化 `flyTo` 时长短一些，减少与用户手势打架。
- 一日行程点数少：不引入 markercluster，直接渲染。

---

## 5. 结论（一句话版）

核心体验 = **编号 marker + 顺序 polyline + 单一选中状态驱动的双向联动 + fitBounds 全览**，全部 Leaflet 原生可做；真实道路路线与段间时长是二期增强（需 OSRM/OpenRouteService 等路线服务，OSRM demo 不可用于生产）；markercluster、step-by-step 导航对一日行程是过度设计。

---

## 来源

- Leaflet 官方文档（Map options / invalidateSize / fitBounds）：https://leafletjs.com/reference-1.9.4.html
- Leaflet Plugins 页：https://leafletjs.com/plugins
- leaflet-ant-path：https://github.com/rubenspgcavalcante/leaflet-ant-path
- leaflet-polylinedecorator：https://www.npmjs.com/package/leaflet-polylinedecorator
- Leaflet.markercluster：https://github.com/Leaflet/Leaflet.markercluster
- Leaflet Routing Machine 教程（生产需自建 OSRM/付费服务）：https://www.liedman.net/leaflet-routing-machine/tutorials/alternative-routers 、https://www.liedman.net/leaflet-routing-machine/tutorials/interaction
- LRM 429 限流实践（火山引擎）：https://www.volcengine.com/article/898849
- Map Library《7 Best Map Interaction Patterns》：https://www.maplibrary.org?p=10816
- Coordinated data views（列表↔视图同步规则）：https://aiagentskills.net/skill/dembrandt-dembrandt-skills-coordinated-data-views
- 列表与地图同步的四个坑（X/happydesign）：https://x.com/happydesign_/article/2077355668407718211
- Two-Panel Selector（Medium）：https://medium.com/design-bootcamp/side-by-side-exploring-the-power-of-the-two-panel-selector-in-ux-design-5cf8b1905bae
- 行程规划 UI 四面模型（VP0）：https://vp0.com/blogs/travel-itinerary-planner-ai-ui-kit
- 多日行程时间线设计讨论（Figma Forum）：https://forum.figma.com/chat-and-connect-27/how-would-you-design-a-clear-day-by-day-timeline-for-a-multi-day-travel-experience-61234
- Google My Maps 行程用法：https://yopki.com/how-to/create-itinerary-google-maps 、https://nomadicretirementtravel.com/how-to-plan-a-trip-on-google-my-maps
- Sygic Travel map-centric 介绍：https://www.sygic.com/travel 、https://ideausher.com/blog/develop-map-based-travel-planner-app-like-sygic-travel
- 移动端 invalidateSize 实践：https://www.geo-dashboard.com/python-to-web-generation-workflows/responsive-dashboard-layouts/making-python-generated-maps-responsive-on-mobile
- fitBounds 失效/invalidateSize：https://gis.stackexchange.com/questions/297664 、https://github.com/Leaflet/Leaflet/issues/4528
- ~280 点性能经验（cluster 阈值、programmaticMove 守卫）：https://dev.to/ilyoskhuja/optimizing-an-angular-real-estate-app-ssr-a-map-with-hundreds-of-markers-and-a-lighthouse-score-that-went-from-54-to-96-3276

## 不确定处 / 建议下一步
- 【推断】"500–1000 点才上 cluster" 来自单篇实测评述，非官方阈值，但一日行程规模下结论不受影响。
- 未实测：本报告未运行任何代码；`flyTo` 在低端机上的动画表现、polyline 分段高亮的实现细节需在项目里验证。
- 下一步：① 按第 4 节设计状态结构（`selectedStopId` + 分段 polyline 数据）出实现 spec；② 评估是否要二期接路线服务（若要，优先 OpenRouteService 免费额度或自建 OSRM，避免 OSRM demo）；③ 移动端先验证 sheet 展开/收起后 `invalidateSize` 时序。
