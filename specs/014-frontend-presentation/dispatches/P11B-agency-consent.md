# P11-B · 机构首次知情授权弹层与接线（US3 剩余）

依据：014 已批 T021；P11-A 已完成证据/视频独立文件，I2 已完成 app.js 挂载 P10；机构授权弹层写域与二者互斥且须串行。
写域：`web/src/g4-cards.js`（授权弹层，勿动 I1 生成/假设与 P10 雨天卡段）、`web/src/app.js`（授权接线，唯一写入者，勿动 I1/I2 已收口逻辑）、`web/tests/evidence-consent-014.test.js`（追加授权用例，保留 P11-A 11 项断言不删不改）。不改后端/baseline/其他测试/style.css。
实现：按 `data-model.md`「机构授权呈现对象」六字段与 `contracts/frontend-presentation-contracts.md` §5，`renderAgencyConsent` 一次呈现机构名、部署方、域名级位置、信任询问与隐私说明（协议折叠或外链），个性化数据 `personal_data_opt_in` 默认不勾，给出「仅这次 / 本次会话信任此机构 / 留在本地」（或等价接受/拒绝）选项；app.js 接真实响应披露字段与用户决定落地，拒绝后零外发继续本地对话、本次会话不再弹窗，`consent_expires_at` 过期或接收方/用途/字段范围/服务版本变更重问；文本转义防注入。
验收：追加测试先红后绿（正常、拒绝零外发不重弹、勾选仅白名单、过期重问、协议折叠/外链、XSS 断言）；`node --test web/tests/*.test.js`（既有 169 不退化）、`pnpm --dir web build`、前端/接口契约 14/14；主库缺席。
验证：先存 before/hash；纯 before→after diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库与主库证据留 Temp。
≤15分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。
