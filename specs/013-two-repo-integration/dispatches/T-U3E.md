# T-U3E · US3 机构首次知情授权、通用协议与演示态三态

- **对应任务**：T028（Phase 5 User Story 3）
- **目标**：扩展机构服务与入口，实现首次知情与信任授权、通用协议接入与演示态三态模拟，去掉逐次预览。
- **写域**：仅允许修改 `app/services/agent_protocols.py`、`app/services/agent_runtime.py`、`app/services/agent_testbench.py`、`app/routers/agents.py`；禁止改 `app/main.py`（T-U1C 收口）、`app/core/*`。
- **可机检验收判据**：
  1. 按 `data-model.md`「机构授权决定.agency_name」「机构授权决定.deployer」「机构授权决定.domain」「机构授权决定.trust_decision」「机构授权决定.personal_data_opt_in」「机构授权决定.issued_at」「机构授权决定.expires_at」实现一次授权；个性化数据默认不勾选，勾选仅发白名单结构化字段，不发整篇画像、原始聊天与编辑记录；拒绝即强意图，不重复弹窗且继续本地对话。
  2. 演示态三态模拟（正常 / 空返回 / 超时）与真实机构白名单严格分开，模拟答复带标识；未测通形态显式标注未支持；先修现有契约问题。
  3. 零真实外部机构调用、零真实模型调用；`tests/test_013_trust_and_consent.py` 全绿。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_trust_and_consent.py -q` + 既有机构定向测试。
- **体量估计**：≤15 分钟；机构协议与入口同属一个文件族，单独成包。
- **依赖**：Wave 2（T-B1、T-B2、T-B3）完成；与 T-U1A、T-U2A、T-U3A 写域互斥，可并行。
- **硬约束**：零真实外发；不读取或打印 `.env` 密钥；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
