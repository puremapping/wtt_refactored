# P11 · US3 出处、视频外链与机构授权呈现

- **对应任务**：T018–T022（Phase 5 User Story 3）
- **目标**：证据出处/分歧/平台聚合分并列、视频仅外链、机构首次知情授权弹层。
- **写域**：`web/tests/evidence-consent-014.test.js`（新）、`web/src/evidence.js`、`web/src/browse.js`、`web/src/place-images.js`、`web/src/g4-cards.js`（授权弹层，与 P10 雨天卡段串行）、`web/src/app.js`（授权接线，US1/P9 收口后唯一写入者窗口）。
- **依赖**：P1/P2；US1 已合并；`contracts/frontend-presentation-contracts.md` §5；`data-model.md` 证据/视频/机构授权实体字段。
- **验收**：`evidence-consent-014` 先红后绿；冲突双方并列不隐藏、平台聚合不冒充官方、视频仅 http(s) 外链+主观标注不抓取不嵌入、图片失败降级纯文字；授权一次呈现机构名/部署方/域名/信任询问/隐私说明（协议折叠或外链）、个性化默认不勾、拒绝后零外发且不重复弹窗、`consent_expires_at` 过期重问；`pnpm build` 与既有单测不退化。
- **命令**：`node --test web/tests/evidence-consent-014.test.js`、`node --test web/tests/*.test.js`、`pnpm --dir web build`；隔离 Temp、禁网/FakeLLM/临时库、主库缺席；留 before/hash、纯 diff、逐项结果与 exit。
- **硬约束**：不改后端/OpenAPI 基线/旧断言；不接入未授权真实素材；不联网、不读 `.env`、不删库、不 commit/push；≤15 分钟。
- **回报**：结论 → 证据路径 → 下一步。
