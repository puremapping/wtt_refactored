# T-U3C · US3 隐式画像、单一画像文档与编辑记录强意图

- **对应任务**：T026（Phase 5 User Story 3）
- **目标**：扩展 `app/services/long_term_memory.py` 与 `app/routers/memories.py` 实现隐式画像自动记录、敏感拦截、单一结构化画像文档与编辑记录强意图提炼。
- **写域**：仅允许修改 `app/services/long_term_memory.py`、`app/routers/memories.py`；禁止改 `app/core/db.py`（T-B2 收口）、`conversation/profile.py`（T-U3D）、`app/main.py`（T-U1C）。
- **可机检验收判据**：
  1. 按 `data-model.md`「用户画像文档与编辑记录.profile_doc」「用户画像文档与编辑记录.auto_write_enabled」「用户画像文档与编辑记录.edit_log」「用户画像文档与编辑记录.strong_intent_constraints」实现：敏感不记、单一画像文档、局部编辑留痕、提炼「别记什么 / 不要搞错」强意图约束，模型不得自动改回，编辑记录可查可清空。
  2. 不修改宪法；自动写入的启用开关默认保持既有确认门禁不被破坏，待人在 `.specify/memory/constitution.md` 同步修订口径后由人开启；代码与离线测试可先行完成。
  3. `tests/test_013_trust_and_consent.py` 全绿，既有 010 记忆测试不退化。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_trust_and_consent.py -q` + 既有记忆定向测试。
- **体量估计**：≤15 分钟；画像与入口独立文件族，单独成包。
- **依赖**：Wave 2（T-B1、T-B2、T-B3）完成；与 T-U1B、T-U2B、T-U3B 写域互斥，可并行。
- **硬约束**：零真实模型调用、零真实外部服务；不写入 `.env` 或密钥；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
