# T-U3A · US3 测试先行 + 出处台账、平台聚合分与视频外链

- **对应任务**：T023、T024（Phase 5 User Story 3）
- **目标**：先写 US3 离线测试并确认 FAIL，再扩展证据与入口，接入出处台账、按既有公开可信度规则的平台聚合分与视频外链。
- **写域**：仅允许新增 `tests/test_013_trust_and_consent.py` 与修改 `app/services/evidence.py`、`app/routers/evidence.py`；禁止改 `source_feedback.py`、`long_term_memory.py`、`agent_*`。
- **可机检验收判据**：
  1. 测试先写并确认 FAIL（记入回报），再实现后转绿；覆盖 `spec.md` US3 八个验收场景。
  2. 按 `data-model.md`「证据与出处.target」「证据与出处.city」「证据与出处.dimension」「证据与出处.conclusion」「证据与出处.source_name」「证据与出处.source_time」「证据与出处.source_ref」「证据与出处.subjectivity」「证据与出处.credibility」「证据与出处.cross_validation_status」及「地图与视频外链.video_url」「地图与视频外链.platform」「地图与视频外链.source」「地图与视频外链.license_note」校验；冲突并列展示、不静默二选一，视频仅外链不抓内容。
  3. 平台聚合分按既有公开规则分级，不新增另一套打分；`data-model.md`「证据与出处.cross_validation_status」在调权前后零变化。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_trust_and_consent.py -q`（先红后绿）。
- **体量估计**：≤15 分钟；测试与证据服务同属一个可独立验收切片。
- **依赖**：Wave 2（T-B1、T-B2、T-B3）完成；与 T-U1A、T-U2A、T-U2C 写域互斥，可并行。
- **硬约束**：零真实模型调用、零真实外部服务；不接入未授权的真实照片与底图；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
