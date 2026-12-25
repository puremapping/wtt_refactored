# Dispatch D09：T009 证据导入 CLI 实现与示例 JSON 校验汇合（US1 收口）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T009
- **前置**：D03–D06 已完成（`evidence.py` US1 函数可用、模型测试绿、CLI 测试与示例 JSON 就位）。
- **目标**：实现薄 CLI `app/scripts/import_evidence.py`，使 CLI 测试全绿并复核示例 JSON 合法。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K2/K3/K7 CLI 节）
- `tests/test_evidence_cli.py`（按其断言实现）
- `app/services/evidence.py`（`validate_evidence_batch`/`import_evidence_batch` 签名与返回）
- `app/scripts/import_city_pack.py`（CLI 结构参考，不改它）

## 写域（只允许以下文件）

1. `app/scripts/import_evidence.py`（**新建**，唯一必须写的文件）
2. `data/evidence/demo-samples.json`（**仅当**其存在不符合 K1 的笔误时允许修正使其通过 `validate_evidence_batch`；若本身已合法则不要动）

禁止修改测试文件、`evidence.py` 或其他任何文件；不 `git add/commit/push`；零网络/LLM。

## CLI 实现要求

- `def main(argv=None) -> int:` + `if __name__ == "__main__": raise SystemExit(main())`；`argparse` 参数 `--file`（必填）、`--check-only`（`action="store_true"`）。
- 读文件用 `Path(...).read_text(encoding="utf-8-sig")` + `json.loads`；文件不存在/读取异常/`json.JSONDecodeError` → 打印可读错误（含 `invalid_payload`）并返回 `1`，**绝不抛裸异常**；解析结果非 dict 也按 `validate_evidence_batch` 规则处理（直接交给 `validate_evidence_batch(parsed)` 处理非 dict，或由 `import_evidence_batch` 处理，保证返回 1）。
- `--check-only`：只调 `validate_evidence_batch` 并打印结果摘要与逐条 `index/field/code/message`，**绝不调用 `import_evidence_batch`、绝不打开数据库**；模块顶层**不要**调用 `connect()` 也不要在 `--check-only` 路径触碰数据库（可以顶层只 `import app.services.evidence as ev`，它不连库即可；`import_evidence_batch` 可延迟导入）。`ok=True` → `return 0`，否则 `return 1`。
- 默认导入模式：调 `ev.import_evidence_batch(payload)`（内部走 `app.core.db.connect()` 读 `app.core.db.DB_PATH` → 进程内测试 `tmp_db` monkeypatch 生效），打印 `ok/inserted/updated/unchanged` 与错误；`ok` → `0`，否则 `1`。
- 输出中文可读、不打印密钥。

## 可机检验收判据

- `tests/test_evidence_model.py` 与 `tests/test_evidence_cli.py` **全部通过（0 failed）**（示例 JSON 若微调只改笔误使其符合 K1，不改数量范围与演示语义）。
- 手动跑 `--check-only` 对 `data/evidence/demo-samples.json` 退出码 0，运行后仓库 `data/wtt.db` 仍不存在。
- `git status` 无越界修改。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_cli.py tests/test_evidence_model.py -o addopts="" -q
.venv/Scripts/python.exe -m app.scripts.import_evidence --file data/evidence/demo-samples.json --check-only
```

（第二条 `--check-only` 只读校验，不触库；跑完确认 `data/wtt.db` 不存在。）

## 体量估计

约 8 分钟：薄 CLI（<110 行）+ 单条 pytest 命令链汇合。

## 回报格式

结论（passed 数与 `--check-only` 退出码） → 证据路径（文件路径 + 测试输出 + 示例 JSON 是否微调 + `data/wtt.db` 检查） → 下一步建议。
