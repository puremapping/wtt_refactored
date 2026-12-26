# Dispatch D06：T009 数据包导入 CLI（B05，US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T009
- **前置**：B04（`import_pack` 已实现，`tests/test_city_pack_import.py` 与 `tests/test_city_pack_validation.py` 均绿）。
- **目标**：新增薄 CLI `app/scripts/import_city_pack.py`（`--pack` 与 `--check-only`），并在 `tests/test_city_pack_import.py` 追加 CLI 用例。

## 必读输入（只读）

- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C4.1 CLI 契约）
- `app/scripts/import_chengdu.py`、`app/scripts/import_data.py`（既有脚本风格：`sys.path` 引导、`main()` 入口）
- `app/services/city_pack.py`（`validate_pack` / `import_pack` 签名与返回结构）
- `tests/conftest.py`（`monkeypatch` `DB_PATH` 临时库机制）

## 写域（只允许修改/新建以下 2 个文件）

1. `app/scripts/import_city_pack.py`（**新建**）
2. `tests/test_city_pack_import.py`（**仅追加** CLI 相关测试函数，不修改已有测试函数断言）

禁止碰其他文件；禁止 `git add`/`commit`/`push`；禁止网络/LLM；禁止在测试中以默认方式真实写 `data/wtt.db`。

## CLI 实现要求

- 用法：`python -m app.scripts.import_city_pack --pack <dir> [--check-only]`；`--pack` 必填（`argparse`）。
- 提供 `def main(argv=None) -> int:`（便于测试进程内直接调用 `main([...])`）；文件末尾 `if __name__ == "__main__": raise SystemExit(main())`。
- `--check-only`：只调用 `validate_pack(pack_dir)`（**绝不 import/调用 `import_pack`、绝不 import 或打开 `app.core.db` 数据库连接——注意模块顶层不要触发 `connect()`**）；打印：`ok`、city、各数据集 status 与 rows/source/retrieved_at 或 reason、若失败逐条打印 `dataset file row field code message`（可用紧凑单行格式）；`ok` → 返回 `0`，否则返回 `1`。
- 默认模式（无 `--check-only`）：调用 `import_pack(pack_dir)`（其内部用 `app.core.db.connect()`，读取 `app.core.db.DB_PATH`——注意若模块顶部写了 `from app.core.config import DB_PATH` 会绕过 monkeypatch，必须让 `connect()` 走 `app.core.db` 的 `DB_PATH` 全局，测试 monkeypatch `app.core.db.DB_PATH` 才能生效）；打印 `ok`、city、`counts` 各表 `inserted/updated/unchanged`、`missing_datasets`；失败打印逐条错误；`ok` → `0`，否则 `1`。
- 输出用 `print`，中文可读；不输出任何密钥；不联网；不调模型。

## 追加测试要求（写入 `tests/test_city_pack_import.py`）

1. **进程内默认导入**（用 `tmp_db` fixture，确保 `app.core.db.DB_PATH` 已被 monkeypatch 到临时库）：调 `cli.main(["--pack", str(pack_dir)])`（pack_dir 用 `tmp_path` 合成的小包，避免污染）→ 返回 `0`，临时库中景区行数等于包内行数；再次调 `cli.main(["--pack", str(pack_dir)])` → 返回 `0`，数据库行数不变（幂等）。
2. **进程内坏包**：调 `cli.main(["--pack", str(bad_dir)])` → 返回 `1`，临时库行数不变（坏包零写入）；`capsys` 捕获输出含错误信息。
3. **subprocess `--check-only`**（纯校验不触库，可用 `subprocess.run([sys.executable, "-m", "app.scripts.import_city_pack", "--pack", ..., "--check-only"], cwd=仓库根, capture_output=True, text=True, timeout=60)`）：
   - 对 `data/city-packs/chengdu` → `returncode == 0`；运行前后断言仓库 `data/wtt.db` **不存在**（若意外创建立即停止报告）。
   - 对合成坏包（如 `level` 写 `9A`）→ `returncode == 1`，输出含 `invalid_enum`。

## 可机检验收判据

- 新 CLI 文件存在，`main([])` 或缺 `--pack` 由 argparse 报 SystemExit(2)（不要求测此项）。
- `tests/test_city_pack_import.py` 与 `tests/test_city_pack_validation.py` 全绿（原有测试断言零修改——`git diff` 无 tracked 测试文件变动，因为测试文件本身也是本 feature 新建 untracked，需自证原有用例未删改）。
- 仓库 `data/wtt.db` 不存在；无网络/LLM。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_pack_import.py tests/test_city_pack_validation.py -o addopts="" -q
```

## 体量估计

约 10 分钟：新建一个薄 CLI 脚本（<100 行）+ 在既有新测试文件追加 3 个测试函数，单条 pytest 验证命令。

## 回报格式

结论 → 证据路径（2 个文件路径 + pytest 输出 + `data/wtt.db` 不存在确认） → 下一步建议。禁止只读一句就结束。
