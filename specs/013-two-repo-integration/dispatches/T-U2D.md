# T-U2D · US2 用时参考排线 + 精准路线可行性验证

- **对应任务**：T019、T021（Phase 4 User Story 2）
- **目标**：在 `app/services/itinerary.py` 与 `app/services/route_estimate.py` 实现确定性用时参考排线与可插拔精准路线降级；产出外部精准路线接入可行性验证报告。
- **写域**：仅允许修改 `app/services/itinerary.py`、`app/services/route_estimate.py` 与新增 `specs/013-two-repo-integration/route-feasibility.md`；禁止改 `app/core/*`、`app/routers/*`、`cities.py`。
- **可机检验收判据**：
  1. 按 `data-model.md`「行程表.time_basis」标注参考值、按「用户所在地.coordinates」确定出发地；精准路线不可用时退回参考档且不阻断主流程。
  2. 排线保持确定性（宪法 II），模型只做叙述；不把静态拥堵档写成实时饱和度。
  3. `route-feasibility.md` 覆盖配额、费用、许可、降级与单城少量站验证结论，且不把精准路线设为默认硬依赖；`tests/test_013_city_data_and_weather.py` 全绿。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_city_data_and_weather.py -q` + 只读查阅可行性报告。
- **体量估计**：≤15 分钟；排线两文件与可行性结论同属一个验收切片，但与 T-U1C 写域互斥可并行。
- **依赖**：T-U2B 完成且 T-U1A 完成（行程表状态契约已冻结）；与 T-U1C 写域互斥，可并行。
- **硬约束**：零真实外部服务配额消耗；未在任务书批准前不发起真实精准路线调用；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
