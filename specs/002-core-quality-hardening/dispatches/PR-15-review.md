# PR #15 外部线审查任务书（Issue #11 · 清理 httpx2 弃用警告）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/15 （`feat/issue-11` → `main`，作者 `weige881`）
- **任务书副本**：`specs/002-core-quality-hardening/dispatches/EXT-11.md`（Issue #11 判据）
- **CI**：`verify` pending（run 51934514913，job 160570902552）
- **文件**：仅改 `tests/test_memory_api.py`、`tests/test_memory_manage.py`、`tests/test_source_feedback_api.py` 各 1 行（共 +3/−3），完全在 Issue #11 写域内。

## Issue #11 验收判据
1. 全量 pytest 输出中 httpx2 的 DeprecationWarning 数量为 0。
2. 所有改动的用例请求体字节与断言语义与改前一致，400 响应形状不变。
3. 全量 pytest 与 node 测试全绿，0 failed、0 skipped（既有其他 warning 请如实说明）。
4. 零真实网络、模型、密钥，`data/wtt.db` 测试前后不存在或字节不变。
写域：仅允许修改含 `non_json_body` 用例的既有测试文件。

## PR 完整 diff
```diff
--- a/tests/test_memory_api.py
-            {"data": "bad", "headers": {"Content-Type": "application/json"}},
+            {"content": "bad", "headers": {"Content-Type": "application/json"}},

--- a/tests/test_memory_manage.py
-                "data": "this-is-not-json{",
+                "content": "this-is-not-json{",

--- a/tests/test_source_feedback_api.py
-            {"data": "not json", "headers": {"Content-Type": "application/json"}},
+            {"content": "not json", "headers": {"Content-Type": "application/json"}},
```

## 审查重点
1. `httpx2` 的 `data=` 与 `content=` 对字符串请求体发送的字节是否完全一致（是否影响 `Content-Length` 或编码）。
2. 本地 grep 检查 `tests/` 下是否还有其他 `data=` 配合 `Content-Type: application/json` 的非 JSON 原始体用例会触发同类警告（PR 作者声称全仓扫描确认就这 3 个，全量 1983 通过无警告）。
3. CI 当前 pending：结论中注明「代码层面通过，需 verify CI pass 后合并」。

## 回报格式
结论（通过 / 打回 + 逐条判据）→ 证据路径（本地文件:行号）→ 下一步建议。
