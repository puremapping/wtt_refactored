# P11-A · US3 独立文件：证据出处与视频外链（不含 app.js/g4-cards）

依据：014 已批 tasks.md T018–T020（US3 独立文件部分）；app.js/g4-cards 由 I2/P11-B 串行处理。
写域：新增 `web/tests/evidence-consent-014.test.js`、修改 `web/src/evidence.js`、`web/src/browse.js`、`web/src/place-images.js`。不改 app.js/g4-cards.js/其他/测试/baseline。
任务：按 `data-model.md`「证据与视频外链呈现对象.citations」「.platform_aggregate」「.video_links」与 `contracts/frontend-presentation-contracts.md` §5，实现出处/时间/客观主观/可信度/演示标识/交叉验证状态展示（冲突双方并列不隐藏）、平台聚合分与官方数据并列不冒充官方、视频仅 http(s) 外链+主观标注+「新窗口打开」不抓取不嵌入、图片失败降级纯文字；文本转义。可复用 `helpers-014.js`。
验收：新测试先红后绿覆盖 US3 证据/外链相关场景；既有 Node 单测不退化；`pnpm --dir web build` exit0；未接入授权弹层的部分如实声明（归 I2/P11-B）。
验证：先存 before/hash；纯 before→after diff；完整命令/逐项输出/exit/主库缺席留 Temp。
≤12分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。
