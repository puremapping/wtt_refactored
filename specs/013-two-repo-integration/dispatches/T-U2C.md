# T-U2C · US2 会话级坐标天气与雨天备选

- **对应任务**：T020（Phase 4 User Story 2）
- **目标**：新增天气与雨天备选服务及只读入口，按会话级坐标与出行时段查询 7 天预报，提供雨天备选预览与手动晴雨预览兜底。
- **写域**：仅允许新增 `app/services/weather.py` 与 `app/routers/weather.py`；禁止改 `app/main.py`（由 T-U1C 单一负责人收口）、`app/core/*`、`itinerary.py`。
- **可机检验收判据**：
  1. 按 `data-model.md`「用户所在地.session_id」「用户所在地.coordinates」「用户所在地.source」「用户所在地.city_hint」和「行程表.weather_backup」实现；显式超时与响应体上限、限流；预报不可用提供手动晴雨预览，不编造天气。
  2. 雨天备选仅用户采纳后才改变主行程，不采纳则主行程不变；会话级坐标可清空、不静默长期保存。
  3. 默认离线测试零真实外部请求；`tests/test_013_city_data_and_weather.py` 全绿。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_city_data_and_weather.py -q`。
- **体量估计**：≤12 分钟；天气服务与入口独立文件族，单独成包。
- **依赖**：Wave 2（T-B1、T-B2、T-B3）完成；与 T-U1A、T-U2A、T-U3A 写域互斥，可并行。
- **硬约束**：零真实外部服务配额消耗（离线用假传输）；不读取或打印 `.env` 密钥；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
