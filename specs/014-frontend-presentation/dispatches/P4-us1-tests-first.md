# P4 · US1 测试先行（行程操作与对话呈现）

- **对应任务**：T006（Phase 3 User Story 1）
- **目标**：新增 `web/tests/g4-actions-014.test.js`，先写 US1 五个验收场景测试并确认 FAIL，再交后续实现包转绿。
- **写域**：仅允许新增 `web/tests/g4-actions-014.test.js`；禁止改业务文件与其他测试。
- **验收判据**：
  1. 覆盖 spec.md US1 五场景：信息不全生成、已有行程重新生成入口文案、拖拽改序与确认请示、非任务式不追问不弹卡、先闲聊后转推荐。
  2. 断言引用 `data-model.md`「行程表呈现对象.stops」「行程表呈现对象.user_overrides」「模式与动作呈现状态.mode」「模式与动作呈现状态.needs_confirmation」的呈现与回传语义。
  3. 当前未实现状态下运行确认 FAIL（记录 red 输出），不跳过、不恒真。
- **验证命令**：`node --test web/tests/g4-actions-014.test.js`（先红）。
- **体量估计**：≤12 分钟；单新测试文件。
- **依赖**：P1、P2 完成（token 与夹具就绪）。
- **硬约束**：不联网、不读 `.env`、不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与源码全文。
