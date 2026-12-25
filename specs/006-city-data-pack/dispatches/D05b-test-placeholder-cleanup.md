# Dispatch D05b：清理 D02 过时占位断言（T008 收尾，人工已批）

- **状态**：已批准（人于 2026-12-25 回复「批准」）
- **背景**：D02 测试文件第 191–201 行 `test_constants_and_no_import_pack_yet` 含 D02 阶段自加占位断言 `assert not hasattr(svc, "import_pack")`，在 D05 实现 `import_pack` 后必然失败；该断言不属于已批校验规则。
- **目标**：去掉过时占位断言，使导入与校验测试合并全绿。
- **写域**：只允许修改 `tests/test_city_pack_validation.py` 一个文件，且**只允许两处改动**：
  1. 删除第 201 行 `    assert not hasattr(svc, "import_pack")`；
  2. 第 191 行函数名改为 `def test_constants():`。
  - 该用例其余常量断言与文件中其他所有测试函数/行一律不动；不改任何 `app/` 或其他文件。
- **可机检验收判据**：
  - 命令 `tests/test_city_pack_validation.py tests/test_city_pack_import.py` 合并 0 failed（预期 94 passed）；
  - 用 diff/读取自证只改了上述两处（测试文件本身为 untracked，可贴该函数前后文本）；
  - `data/wtt.db` 不存在；不 `git add/commit/push`；零网络/LLM。
- **验证命令**：

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_pack_validation.py tests/test_city_pack_import.py -o addopts="" -q
```

- **体量估计**：约 3 分钟（两行改动 + 一条 pytest 命令链）。
- **reviewer**：不单独派，与 D06 一起交「D03–D06 合并 reviewer」，不标免审。
- **回报格式**：结论（passed/failed 数） → 证据路径（文件路径 + 改后函数片段与行号 + pytest 输出） → 下一步建议。
