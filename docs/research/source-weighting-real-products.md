# 真实产品信源 / 内容来源调权案例调研

> 调研编号：research-20261229-source-weighting ｜ 日期：2026-12-29 ｜ 资料范围：公开一手官方文档、工程博客与产品帮助页（不含二手 SEO 断言）
> 记号：表中均为「文档原文」可核查事实；【推断】仅出现在「可借鉴点与风险」一节。未找到的证据一律写「未找到」。

## 一句话结论

真实产品普遍存在**平台级「来源权威 / 内容质量」调权**（Google Search、YouTube、Google News、Bing、Perplexity、ChatGPT 搜索），以及**个人级「偏好 / 屏蔽来源」调权**（Google Preferred Sources/Favorites、YouTube「Don't recommend channel」、Feedly Mute Filters），并配有 A/B、离线人工评估与多样性/非个性化视图；但**未找到**「以平台总体推荐满意度直接反推并统一调信源权重、与对话策略同级发布，且公开可一键回退」的完整一手案例，YouTube 的权威性/边界内容分类器是最接近的公开原型。

## 案例对照表

| # | 产品 / 场景 | 信号来源（文档原文） | 权重作用范围 | 用户控制（查看/撤销/重置） | 防茧房 / 多样性措施 | 公开可评估 / 可回退 | 一手证据 |
|---|---|---|---|---|---|---|---|
| 1 | Google Search（网页搜索：E-E-A-T、站点级有用性信号） | 自动化排序系统用多因素识别 E-E-A-T，trust 最重要、YMYL 加权更重；**E-E-A-T 本身不是单一排名因子**；外部评分员按公开 QRG 打分但「评分不直接进排名算法」；2022 年引入「站点级（site-wide）」且**加权**的有用性信号，2024 年 3 月核心更新后不再由单一信号/系统承担，站点级信号仍被考虑 | **平台级统一**（page 级为主 + 部分 site-wide 信号） | 针对平台级信源/质量权重：未找到查看、撤销、重置入口 | 未找到明确的信源多样性保底指标（Search 排名原则强调各类结果同一标准） | **可评估**：2023 年 4,781 次上线、16,871 次真实流量实验（常从 0.1% 起步）、719,326 次质量测试、124,942 次评分员并排对比；「不能证明更好就不上线」。站点级分类可随内容整改长期消失（恢复机制）。**一键回退：未找到** | [E1][E2][E3][E4] |
| 2 | YouTube（推荐：新闻与信息类权威性 / 边界内容） | 隐式行为 + **满意度调查**（1–5 星「valued watchtime」，评分模型用留出样本持续校准）、点赞/点播、「Not interested」「Don't recommend channel」；另由全球人工评估员按公开 QRG 及认证医学专家判定「authoritative / borderline」，「分数越高，新闻与信息类内容越被提升」「borderline 一律降权」，再用评估结果训练模型**扩展到全站视频** | **平台级统一**（权威性/边界分类全站生效）+ **个人级**反馈叠加 | **个人级**：「Don't recommend channel」「Not interested」，可在 My Activity → YouTube 'Not interested' feedback 删除；可暂停/关闭/删除观看与搜索历史。平台级权威性权重：未找到用户查看/撤销/重置 | 主动展示权威信源（如 Vox、Bloomberg Quicktake）并混入其他主题/形式（「personalized diversity」）；2019 年降权边界内容使美国非订阅推荐边界内容观看时长下降 70%，目标 < 全站观看 0.5%；另公开「从更广主题池拉取推荐」 | **可评估**：公开前后对照指标与留出校验；**一键回退：未找到** | [E5][E6][E7][E8] |
| 3 | Google News / Search Top Stories（新闻聚合） | 相关性、显著性（含被其他来源高度引用/原创报道）、**出版商权威性**（基于特定主题的 E-E-A-T、他人是否重视该来源/权威站链接）、时效性、可用性、地区语言；要求出版商透明披露所有权、署名等 | **平台级统一**：Top Stories、News tab、Headlines、Full Coverage 均非个性化（同国同语言所有人相同）；For you / Discover 为个人级 | 可关注来源/主题、控制 Google 账号活动数据；Top Stories 可设 Favorite/Preferred Sources。**平台级权威性权重：未找到**撤销/重置 | Full Coverage「unpersonalized and everyone sees the same content」、多可信来源 + Fact Check 数据库、Headlines 非个性化；明确「不按政治/意识形态立场排序，也不推断用户立场」 | **可评估**：新功能需通过真实流量测试与数千名外部评分员评估，并在发布前后收集用户反馈。**一键回退：未找到** | [E9][E10][E11][E12] |
| 4 | Google Search Preferred Sources / Favorites（个人信源偏好，含 AI Overviews / AI Mode） | 用户**显式选择**喜欢的站点；Google 称选中后点击率约 2 倍，2026-05 已选 34.5 万+ 独立来源、2026-08 达 60 万+ | **个人级**，叠加在平台级排序之上（Top Stories、AI Overviews、AI Mode；以「Preferred」/「Favorite」徽标标注） | 在搜索个性化偏好页 / `google.com/preferences/favorites` 增删来源，发布商可嵌入一键添加按钮；**未找到**一键重置全部 | 未找到明确的多样性保底比例；官方同时推出「Highly Cited」徽标与多视角轮播帮助发现原始报道 | **可评估**：公开点击率与采用量指标；**一键回退：未找到**（可逐个移除） | [E13][E14][E15] |
| 5 | Feedly（RSS 阅读：Mute Filters） | 用户**显式规则**：关键词、作者、主题或整个站点（`site:[site name]`），作用于已订阅 feeds | **个人级**（仅 Pro+/Enterprise） | 可查看被静音的最近 100 篇文章、开启「Show muted articles」内联显示、设置时长（1 天/1 周/1 月/永久）、Pause 或 Remove 规则；Feedly AI 亦可优先特定作者 | 未找到（纯用户自定过滤，无平台多样性保底） | 评估机制未找到；**规则可暂停/删除即回退**（个人级） | [E16] |
| 6 | Perplexity（AI 问答 / 引用排序） | 自研搜索索引与排序：「uses sophisticated ranking algorithms to ensure high quality, non-SEOed sites are prioritized」；回答附编号引用，展示「Government / Academic / Trusted」信任标签；具体权重公式未公开 | **平台级 / 索引级**（未找到个人级来源权重说明） | 可点击编号引用核对原文；针对平台级信源权重的查看/撤销/重置：**未找到** | 未找到明确多样性保底指标 | **可评估**：公开人工成对评估（helpfulness、factuality、freshness；随机顺序、盲测来源模型、评估员可联网核实准确性）。发布门禁/回退：**未找到** | [E17][E18] |
| 7 | Bing / Copilot Search（搜索与 AI 引用排序） | 「Authority」支柱：能否信任内容/作者/站点，含锚文本图、社交信号、引用来源、知名度、作者身份；按查询类别区别对待（健康类偏好知名机构的专业人士）。2026 索引博客：AI 证据需「clear provenance and varying evidentiary weight」、须检测并呈现冲突、证据不足时可弃答 | **平台级统一**（按查询领域分层，非个人级） | 平台级权重查看/撤销/重置：**未找到** | 未找到明确多样性保底；强调冲突显式呈现与证据不足时弃答 | **可评估**：「每次改排序均系统评估并用 Bing.com 真实用户验证参与度与满意度」；Bing Webmaster Tools「AI Performance」公开引用次数/引用页/grounding queries/Citation Share（声明为观测指标，非排名分）。发布门禁/一键回退：**未找到** | [E19][E20][E21] |
| 8 | OpenAI ChatGPT（搜索 / 医疗 / 企业知识引用） | 与新闻出版商合作、带清晰引文与原文链接；医疗场景基于数百万同行评审文献与指南，deep research 可「set the sources you trust」；企业知识基于所连 Slack/SharePoint/Google Drive/GitHub，展示引用片段 | **平台级可信源筛选** + **用户/租户级指定来源**（医疗 deep research、公司知识开关） | 医疗 deep research 设定信任来源；企业知识需手动开启并可见引用与片段；平台级权重查看/撤销/重置：**未找到** | 未找到明确多样性保底指标（仅见「synthesize across many sources / cross-check」类表述） | **可评估**：医疗发布前 6,924 次医师对话测试，99.6% 被评为安全准确；355 例三位独立医师给出 ground-truth 引文的子集上，ChatGPT 引用这些来源多于人类医师。正式发布门禁/一键回退：**未找到** | [E22][E23][E24] |

## 对本项目「平台级统一调权、与对话策略同级」的可借鉴点与风险

**可借鉴点**
1. 【推断】**平台级信源调权确有成熟先例，但公开形态是「质量/权威/证据权重」而非「满意度单指标反推信源分」**。最接近的原型是 YouTube：人工评估 + 满意度调查训练权威性/边界分类器，再全站统一升降权 [E5][E6]；Google Search 的站点级信号也证明「站点/来源维度」与「页面维度」可并存 [E2][E3]。
2. 【推断】**把「评估」与「排序」解耦是共性做法**：Google 明确评分员数据不直接进排名，只用于发布前的并排对比与质量基准 [E1][E4]；Bing 与 Perplexity 也把线上/人工评估放在发布前。本项目若将信源权重与对话策略同级，应为两者设同一套离线＋分层实验门禁（如从 0.1% 流量起步），并把满意度作为守卫指标之一而非唯一目标。
3. 【推断】**分层控制与可观测性**：个人级「偏好 / 屏蔽 / 清除反馈」在 Google、YouTube、Feedly 均为标配 [E7][E13][E16]；平台级调权则普遍不提供用户撤销，但通过引用标注 [E17][E20]、站点引用观测 [E21] 提供透明度。建议平台级与个人级权重明确分层，避免互相覆盖。
4. 【推断】**防茧房要靠结构性设计而非权重自身**：Google News 的 Full Coverage / Headlines 采用「同国同语言所有人相同」的非个性化视图，并明确不按意识形态立场排序 [E10][E11][E12]；YouTube 以跨主题推荐与权威信源补足个人化 [E5][E6]。项目需要独立的多样性保底/非个性化视图，不能指望满意度最优自动带来多样性。

**风险**
1. 【推断】**满意度与信息质量会冲突**：YouTube 明确指出「有人可能对『地球是平的』非常满意，但这不意味着应推荐」[E6]；以平台总体推荐满意度直接反推信源权重，可能系统性抬高迎合型来源、压低严肃但低点击的来源。
2. 【推断】**平台级站点降权外溢大、恢复慢**：Google 2022 站点级信号需长期无低质内容后才解除分类 [E2]；2024 年又将其并入核心系统、不再保留单一信号 [E3]，说明「单一口径的信源权重」在真实产品中容易被稀释或废弃。第三方「域名权威分」与 Google 自有信号不对应 [E3]，不可直接拿来当权重。
3. 【推断】**马太效应与回音室**：Google Preferred Sources 报告偏好来源点击率翻倍 [E13]，这类正反馈叠加平台级权重会放大头部来源优势；缺乏多样性保底与曝光上限时会加剧茧房。
4. **证据缺口（未找到）**：公开一手资料中未找到「以平台总体推荐满意度统一调整信源权重、与对话策略同级」的完整发布案例，也未找到任何平台级信源权重的一键回退机制；本项目该组合属于需自行设计评估与回退门禁的方案，不宜宣称有现成产品背书。

## 一手证据清单

- [E1] Google Search Central, *Creating helpful, reliable, people-first content*（E-E-A-T、评分员不直接进排名）：https://developers.google.com/search/docs/fundamentals/creating-helpful-content
- [E2] Google Search Central Blog, *What creators should know about Google's August 2022 helpful content update*（站点级加权信号、持续分类与解除）：https://developers.google.com/search/blog/2022/08/helpful-content-update
- [E3] Google Search Central Blog, *What web creators should know about our March 2024 core update and new spam policies*（不再有单一信号、站点级信号仍考虑、第三方权威分不对应）：https://developers.google.com/search/blog/2024/03/core-update-spam-policies
- [E4] Google, *Improving Search with rigorous testing*（2023 实验/测试数量、0.1% 起步、并排评分员实验）：https://www.google.com/search/howsearchworks/how-search-works/rigorous-testing/
- [E5] YouTube Blog, *On YouTube's recommendation system*（满意度调查、人工权威/边界评估、降权效果、personalized diversity）：https://blog.youtube/inside-youtube/on-youtubes-recommendation-system
- [E6] YouTube Help, *How YouTube recommendations work*（80B+ 信号、满意度调查、Don't recommend channel）：https://support.google.com/youtube/answer/16089387?hl=en
- [E7] YouTube Help, *Manage your recommendations & search results*（清除 Not interested / Don't recommend channel 反馈）：https://support.google.com/youtube/answer/6125535?hl=en
- [E8] YouTube Insider, *Continuing our work to improve recommendations on YouTube*（满意度取代播放量、扩大主题池）：https://youtube.googleblog.com/2019/01/continuing-our-work-to-improve.html
- [E9] Google, *How news works on Google*（Top Stories/Full Coverage 非个性化、权威性、不按政治立场排序）：https://www.google.com/search/howsearchworks/how-news-works/
- [E10] Google Publisher Center Help, *Ranking within Google News*（排名因素、个性化范围）：https://support.google.com/news/publisher-center/answer/9606702?hl=en
- [E11] Google Blog, *Building Google News for everyone—a retrospective*（Full Coverage 非个性化、避免过滤气泡、多样可信来源）：https://blog.google/products/news/building-google-news-everyone-retrospective
- [E12] Google Blog, *A look at how news at Google works*（真实流量测试 + 外部评分员 + 发布前后反馈）：https://blog.google/products/news/look-how-news-google-works
- [E13] Google Blog, *New ways to find your favorite sources and original content in AI Search*（Preferred Sources 进入 AI Overviews/AI Mode、2 倍点击、34.5 万来源）：https://blog.google/products-and-platforms/products/search/original-high-quality-content-search
- [E14] Google Blog, *Personalize the content you see on Search, Discover, and News*（60 万来源、发布商嵌入按钮）：https://blog.google/products-and-platforms/products/search/personalize-search-discover-news/
- [E15] Google Search Central, *Help your readers find your site through favorites in Google Search*（Favorites 工具、Top Stories 与 AI 模式标注；Preferred Sources 更名为 Favorites）：https://developers.google.com/search/docs/appearance/preferred-sources
- [E16] Feedly Docs, *Mute Filters*（按站点/作者/主题静音、时长、查看 100 篇、Pause/Remove）：https://docs.feedly.com/article/109-how-can-i-add-create-a-mute-filter
- [E17] Perplexity Blog, *Introducing PPLX Online LLMs*（自研排序优先高质量非 SEO 站点；人工成对盲测评估）。注：正文直连返回 403，引用为搜索索引中的官方页面原文片段：https://blog.perplexity.ai/blog/introducing-pplx-online-llms
- [E18] Perplexity Blog, *Getting started with Perplexity*（编号引用与 Government/Academic/Trusted 信任标签）。注：同上，正文直连返回 403：https://blog.perplexity.ai/getting-started
- [E19] Bing Search Quality Insights, *The Role of Content Quality in Bing Ranking*（Authority 支柱、按查询类别加权、上线前系统评估与真实用户验证）：https://blogs.bing.com/search-quality-insights/December-2014/The-Role-of-Content-Quality-in-Bing-Ranking
- [E20] Bing Search Blog, *Evolving role of the index: From ranking pages to supporting answers*（证据权重不等、冲突需呈现、弃答）：https://blogs.bing.com/search/2026/5/Evolving-role-of-the-index-From-ranking-pages-to-supporting-answers
- [E21] Bing Webmaster Blog, *Introducing AI Performance in Bing Webmaster Tools Public Preview*（引用次数/引用页/grounding queries/Citation Share，声明非排名分）：https://blogs.bing.com/webmaster/2026/2/Introducing-AI-Performance-in-Bing-Webmaster-Tools-Public-Preview
- [E22] OpenAI, *Introducing ChatGPT search*（带来源链接、出版商合作与引用侧栏）：https://openai.com/index/introducing-chatgpt-search
- [E23] OpenAI, *Making ChatGPT better for clinicians*（可信医学来源、用户设定信任来源、6,924 次对话与 355 例引文评估）。注：正文抓取超时，引用为搜索索引中的官方页面原文片段：https://openai.com/index/making-chatgpt-better-for-clinicians
- [E24] OpenAI, *Work smarter with your company knowledge in ChatGPT*（手动开启、引用与片段可见）：https://openai.com/index/introducing-company-knowledge

> 抓取受限说明：[E17][E18][E23] 的正文直连返回 403 或超时，表内对应表述来自搜索引擎所索引的官方页面原文片段；未据此推断任何未公开的权重数值或发布机制。
