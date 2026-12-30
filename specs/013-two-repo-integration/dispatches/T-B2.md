# T-B2 · 数据库增量迁移

- **对应任务**：T004（Phase 2 Foundational）
- **目标**：在 `app/core/db.py` 完成幂等、向后兼容增量迁移，建立 `data-model.md`「行程表.*」「用户所在地.*」的持久化或会话内载体。
- **写域**：仅允许修改 `app/core/db.py`（唯一写入者）；禁止改 `app/core/config.py`、`app/main.py`、路由、测试基线。
- **可机检验收判据**：
  1. `SCHEMA` 在内存库连续执行两次无错，既有表结构与既有数据兼容。
  2. 新增/扩展载体覆盖 `data-model.md`「行程表.session_id」「行程表.city」「行程表.stops」「行程表.time_basis」「行程表.user_overrides」「行程表.assumptions」「行程表.weather_backup」「用户所在地.session_id」「用户所在地.coordinates」「用户所在地.source」「用户所在地.city_hint」。
  3. 主工作区 `data/wtt.db` 运行前后不存在或字节长度不变。
- **验证命令**：定向 pytest（SCHEMA 幂等与兼容检查）+ 只读文件存在性检查。
- **体量估计**：≤12 分钟；跨多表字段，不与配置/路由混包。
- **依赖**：T-B0 完成；与 T-B1 同批并行（写域互斥：本包仅写 `app/core/db.py`，T-B1 仅写 `tests/baseline/openapi-baseline.json`）。
- **硬约束**：迁移必须幂等、向后兼容；不创建主工作区 `data/wtt.db`；不真实调用模型或外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
