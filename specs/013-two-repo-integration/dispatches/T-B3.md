# T-B3 · 配置与离线测试夹具

- **对应任务**：T005、T007（Phase 2 Foundational）
- **目标**：在 `app/core/config.py` 增加会话级坐标、天气、精准路线可插拔与模式判断开关；新增 `tests/fixtures_013.py` 提供合成城市资料、合成证据、可控假模型与假天气传输。
- **写域**：仅允许修改 `app/core/config.py`（唯一写入者）与新增 `tests/fixtures_013.py`；禁止改 `app/core/db.py`、`app/main.py` 与其他测试。
- **可机检验收判据**：
  1. 新增配置只经环境变量注入，有安全默认值，不提交密钥、不读取或打印 `.env` 中真实值。
  2. `tests/fixtures_013.py` 可被 pytest 正常收集，夹具零真实模型调用、零真实外部服务配额消耗。
  3. 不改 7 入口文件名契约与既有配置语义。
- **验证命令**：`.venv/Scripts/python.exe -m pytest --collect-only -q tests/fixtures_013.py`。
- **体量估计**：≤10 分钟；两文件写域独立且同属基础件，与 T-B2 可同批并行。
- **依赖**：T-B0 完成；与 T-B1、T-B2 同批并行（写域互斥：本包仅写 `app/core/config.py` 与新增 `tests/fixtures_013.py`）。
- **硬约束**：不真实调用模型或外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
