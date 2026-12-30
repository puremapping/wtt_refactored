# T-U2B · US2 分层城市数据访问与隔离

- **对应任务**：T018（Phase 4 User Story 2）
- **目标**：扩展 `app/services/cities.py` 实现全国粗粒度名录与演示城市细粒度资料的分层访问，按名称与城市组合隔离，不串跨城同名数据。
- **写域**：仅允许修改 `app/services/cities.py`；禁止改 `app/core/db.py`（由 T-B2 单一负责人收口）、`city_pack.py`、`itinerary.py`。
- **可机检验收判据**：
  1. 按 `data-model.md`「普通地点与城市资料.name」「普通地点与城市资料.city」「普通地点与城市资料.lon」「普通地点与城市资料.lat」「普通地点与城市资料.opening_window」「普通地点与城市资料.ticket_info」「普通地点与城市资料.indoor_outdoor」访问并诚实标注缺失字段，不虚构坐标、票价或实时信息。
  2. 跨城同名地点查询零串数据；粗粒度与细粒度层级可区分。
  3. `tests/test_013_city_data_and_weather.py` 与既有城市定向测试全绿。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_city_data_and_weather.py -q`。
- **体量估计**：≤12 分钟；城市数据访问独立文件族，单独成包。
- **依赖**：T-U2A 完成；与 T-U1B、T-U3B、T-U3C 写域互斥，可并行。
- **硬约束**：零真实模型调用、零真实外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
