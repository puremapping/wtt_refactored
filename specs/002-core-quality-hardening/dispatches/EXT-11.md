# EXT-11：清理 httpx2 non_json_body 弃用警告

- **状态**：外部线·已完成（PR #15 已 squash 合并，Issue #11 已关闭）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/11
- **写域**：仅含 `non_json_body` 用例的既有测试文件（`tests/test_source_feedback_api.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`，基于最新 main 全量扫描为准）
- **判据摘要**：`data=` 改 `content=`；全量 pytest httpx2 DeprecationWarning 为 0；请求体字节与 400 断言语义不变；全量 pytest/node 全绿。
- **交付**：基于最新 origin/main 开 `feat/issue-11` 提 PR 到 main，正文写 `Refs #11`，禁直推 main/禁自合并，附验证报告与文件清单。
