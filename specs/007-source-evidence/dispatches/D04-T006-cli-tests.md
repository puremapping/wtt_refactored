# Dispatch D04：T006 证据导入 CLI 测试先行（US1）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T006（与并行 D03/D05 写域互斥）
- **前置**：D01/D02 完成（表已建）；`evidence.py` 与 `import_evidence.py` 尚未实现。
- **目标**：只写 `tests/test_evidence_cli.py`，测试 CLI 行为与示例 JSON 合规性，跑出预期失败（不抛 collection error）。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K1/K2/K3/K7 CLI 节）
- `specs/007-source-evidence/quickstart.md`（§4）
- `app/scripts/import_chengdu.py` 或 `app/scripts/import_city_pack.py`（参考 CLI 结构，**不修改**）
- `tests/conftest.py`（`tmp_db` 临时库机制）

## 写域（只允许新建 1 个文件）

- `tests/test_evidence_cli.py`

禁止改其他文件、禁止写 `assert not hasattr` 类占位断言；不 `git add/commit/push`、零网络/LLM；仓库 `data/wtt.db` 不得被创建。

## 测试用例要求（≥ 6 个测试函数）

1. **进程内 `main(argv)` 导入与幂等**（`tmp_db` fixture 确保 monkeypatch `app.core.db.DB_PATH` 生效；注意 `import_evidence.py` 必须走 `app.core.db.connect()` 默认路径，测试用 `tmp_path` 合成小 JSON 批次文件——3–5 条合法 item）：用 `importlib.import_module("app.scripts.import_evidence")` 在测试函数体内导入（模块不存在时运行时失败而非 collection error）。调 `mod.main(["--file", str(f)])` → 返回 `0`，临时库 `evidence_records` 行数 == 批次数；再调一次 → 返回 `0`，行数不变。
2. **进程内 `--check-only` 零写库**：合成合法 JSON 与含坏 item（`level` 维度错配 `value` 或 `is_demo` 冲突）JSON，分别调 `main(["--file", str(f), "--check-only"])` → 返回 `0` / `1`；两次调用后临时库 `evidence_records` 行数均为 0（未写入）；同时断言坏文件情况 `capsys` 输出含 `ok=False` 或错误码字符串。
3. **文件不存在 / 非法 JSON / 顶层非对象**：进程内分别构造路径不存在、内容为 `{broken`、内容为 `[1,2]` 的文件 → `main` 返回 `1` 且不抛裸异常。
4. **subprocess `--check-only`（不触库）**：用 `subprocess.run([sys.executable, "-m", "app.scripts.import_evidence", "--file", str(f), "--check-only"], cwd=仓库根, capture_output=True, text=True, timeout=60)` 跑一个 `tmp_path` 合法文件 → 返回码 `0`；运行前后断言仓库 `data/wtt.db` 不存在。再跑坏 JSON → 返回码 `1`。（当前 `import_evidence.py` 不存在，subprocess 返回码非 0/非预期 → 断言失败属预期。）
5. **示例文件合规检查**：直接读取 `data/evidence/demo-samples.json`（可能由并行 D05 刚写好；若测试运行时文件尚未落盘，如实记录该用例因文件暂缺失败——后续 D09 汇合时全部转绿），用 `json.loads` 解析后用 `ev.validate_evidence_batch(data)` 断言 `ok is True`（`ev` 同样用 `importlib` 延迟导入）；并断言 `version == "1.0"`、`20 <= len(items) <= 40`。

## 可机检验收判据

- `pytest --collect-only tests/test_evidence_cli.py` 收集成功（≥6 项），0 collection error。
- 当前运行无 passed（或仅纯静态项如有个别通过也如实列出，说明 CLI 相关测试全部 failed），无未捕获进程崩溃；`data/wtt.db` 不存在。
- 本包只新增 `tests/test_evidence_cli.py`。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_cli.py -o addopts="" -q
```

## 体量估计

约 8 分钟：单测试文件 + 单条 pytest 命令；与 D03（模型测试）和 D05（数据 JSON）写域互斥。

## 回报格式

结论（收集数与预期失败数确认） → 证据路径（测试文件路径 + pytest 输出 + `data/wtt.db` 检查） → 下一步建议。
