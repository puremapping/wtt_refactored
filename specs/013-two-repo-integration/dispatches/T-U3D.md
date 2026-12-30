# T-U3D · US3 家人词与同伴类首轮抽取补强

- **对应任务**：T027（Phase 5 User Story 3）
- **目标**：扩展 `app/services/conversation/profile.py` 补强家人词、同伴类首轮抽取，解决「带我爸妈」首轮漏抓。
- **写域**：仅允许修改 `app/services/conversation/profile.py`；禁止改 `orchestrator.py`、`policies.py`、`guidance.py`（T-U1B）、`long_term_memory.py`（T-U3C）。
- **可机检验收判据**：
  1. 按 `data-model.md`「用户画像文档与编辑记录.profile_doc」写入并经服务端值域/敏感/归属硬校验；模型语义抽取结果仅作候选，不绕过校验（宪法 II）。
  2. 离线模拟中「带我爸妈」类同伴表述首轮归入同伴字段；既有画像定向测试不退化。
  3. 零真实模型调用、零真实外部服务。
- **验证命令**：既有画像定向测试 + `.venv/Scripts/python.exe -m pytest tests/test_013_trust_and_consent.py -q`。
- **体量估计**：≤10 分钟；单文件独立写域，单独成包。
- **依赖**：Wave 2（T-B1、T-B2、T-B3）完成；与 T-U1A、T-U2A、T-U3A 写域互斥，可并行。
- **硬约束**：不真实调用模型；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
