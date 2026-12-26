# R4 终验（只读）：010 Polish T019–T022 收口复核

- **类型**：reviewer 只读终验（不写代码、不跑命令、不派生）
- **覆盖**：tasks.md T019–T022（P18/P19/P20/P21），其中 P18 全量回归为「免审（人批）」，只采信其回报与日志；R4 复核证据链一致性与写域合规。
- **输入**：
  - `specs/010-memory-candidates/tasks.md`（T019–T022 判据）
  - `specs/010-memory-candidates/dispatches/P18-T019-full-regression.md`、`P19-T020-node-build.md`、`P20-T021-contracts-baseline.md`、`P21-T022-evidence-doc.md`
  - `specs/010-memory-candidates/validation-evidence.md`（P21 产物，需核对 7 个 `## ` 标题与内容）
  - 真实日志（只读）：`[LOCAL_TMP]/opencode/memory-baseline/{summary.txt,full-pytest.log}`、`memory-polish/P18-T019-full-regression.log` + `.meta.txt` + 4 份 collect 日志 + `P21-T022-writescope-review.log`、`memory-polish-node/{node-test.txt,node-test-memory-panel.txt,pnpm-build.txt,dist-audit.json}`、`memory-polish-contract/{deep_compare.log,batch1.log,batch2.log}`
- **验收判据**：
  1. T019–T022 四条任务判据是否逐条有真实日志支撑，数字一致无占位；
  2. `validation-evidence.md` 恰好 7 个规定 `## ` 标题（无 `### `、无其他 `## `），§7 七条局限齐全；
  3. 写域合规：tracked 修改恰 9 个（`app/main.py` +2/-0）、禁改清单 diff 全空、`data/wtt.db` 不存在；
  4. 有无越界改动或证据与日志不符。
- **回报**：结论（通过/打回 + 逐条判据）→ 证据路径 → 下一步建议。
