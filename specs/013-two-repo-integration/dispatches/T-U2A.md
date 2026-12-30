# T-U2A · US2 测试先行 + 普通地点入口

- **对应任务**：T016、T017（Phase 4 User Story 2）
- **目标**：先写 US2 离线测试并确认 FAIL，再扩展 `app/services/city_pack.py` 新增无等级普通地点入口，保留景区包 1A–5A 严格校验。
- **写域**：仅允许新增 `tests/test_013_city_data_and_weather.py` 与修改 `app/services/city_pack.py`；禁止改 `app/core/*`、`cities.py`、`itinerary.py`、`route_estimate.py`。
- **可机检验收判据**：
  1. 测试先写并确认 FAIL（记入回报），再实现后转绿；覆盖 `spec.md` US2 六个验收场景。
  2. 按 `data-model.md`「普通地点与城市资料.place_kind」「普通地点与城市资料.level」「普通地点与城市资料.granularity」「普通地点与城市资料.source」「普通地点与城市资料.collected_at」校验；空等级对普通地点不构成拒绝，「普通地点与城市资料.name」「普通地点与城市资料.city」组合隔离。
  3. 景区包原有 1A–5A 严格校验与既有城市包测试不退化。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_city_data_and_weather.py -q`（先红后绿）+ 既有城市包定向测试。
- **体量估计**：≤12 分钟；测试与校验器同属一个可独立验收切片。
- **依赖**：Wave 2（T-B1、T-B2、T-B3）完成；与 T-U1A 写域互斥，可并行。
- **硬约束**：零真实模型调用、零真实外部服务、不创建 `data/wtt.db`；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
