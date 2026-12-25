# Dispatch D13：文档文字同步收尾（B 步骤，人工已批）

- **状态**：已批准（人于 2026-12-25 回复「批准」，针对 BAC 方案中的完整 B 任务书）
- **目标**：只修正文档中 reviewer 指出的文字措辞与代码/实测事实不同步之处，**不改任何代码、测试、数据、CSV 或实测数字**。
- **体量估计**：约 6 分钟（2 个文档文件定点小改 + 一条 difflib 对比脚本验证链）。

## 写域（只允许修改以下 2 个文件）

1. `docs/design/DESIGN-city-data-pack.md`
2. `specs/006-city-data-pack/validation-evidence.md`

改前先把这两个原文件原样复制备份到 `C:\Users\mengzhe\AppData\Local\Temp\opencode\b-text-sync\`（文件名不变，不覆盖已存在的不同备份则加时间后缀并记住路径）。

禁止修改/新建仓库内任何其他文件；禁止 `git add`/`git commit`/`git push`；零网络/LLM；不改任何测试数字。

## 允许修改的内容（仅限以下 7 处）

### `docs/design/DESIGN-city-data-pack.md`

1. **`:61` 与 `:167`（`source`/`retrieved_at` 缺失错误码）**：
   - 统一写为：数据集项为「存在形态」时，`file`/`source`/`retrieved_at` **缺失或为空** → `invalid_metadata`（与 `app/services/city_pack.py` 实现及契约 C1、测试 `test_city_pack_validation.py` 一致）。
   - `missing_metadata` 只保留 manifest 缺 `schema_version`/`city`/`datasets`/`datasets.<key>` 顶层必需键（若 `:167` 写了「存在形态缺 `source` 等必需元数据键」归入 `missing_metadata`，删掉这部分归入 `missing_metadata` 的表述）。
2. **`:255`（规则 1 补 `missing_reference` 例外）**：改为「存在非 `missing_reference` 的校验错误时，`import_pack` 直接返回失败（`ok=False`）且不打开库；若仅剩 `missing_reference`，进入事务按包内 + 目标库 `attractions` 补查后再决定」（与同文档 `:142`/`:260` 一致）。
3. **`:316`（`--check-only` 输出如实描述）**：改为 `--check-only` 打印数据集摘要（status/rows/source/retrieved_at 或 reason）与逐条 `errors`；`warnings` 仅包含在 `validate_pack` 返回值中，CLI 当前不打印 warnings。
4. **`:301`（去掉过时预告）**：删除「完整接入指南在后续 D09 中补充」类预告语，改为「接入与示范城市核验步骤详见本文第 9 节」。
5. **三处小措辞（不改规则）**：
   - `:34`：「下表『必需列』全部在 header 中」改为「各表列出的全部表头列均须在 CSV header 中」。
   - `:115`：经纬颠倒示例括注主语写串的地方，改为「经纬颠倒后 `lat`（原经度数值）超出 `[18,54]`」这类正确主语。
   - `:381`：末句「manifest `notes` 与本节均作说明」改为「本节作说明」（因 `manifest.json` 的 `notes` 实际只写了坐标/票价/交通人流缺口、`city` 规范化与日期来源，未写行政区笔误）。

### `specs/006-city-data-pack/validation-evidence.md`

6. **`:41`**：把「D06 `test_city_pack_import.py` **97 passed**」口径改为「D06 校验+导入两测试文件合并 **97 passed**（其中导入文件 13 项）」（97 = 84 + 13；数字 97 不变）。
7. **`:94` 与 `:158`**：把「测试专门断言零网络 / 断言零网络」类外推表述改为「`city_pack.py` 为纯 stdlib 文件读写、代码无网络调用；测试通过 monkeypatch 封禁 DB 连接（`sqlite3.connect`/`db.connect`）并断言库与输入文件哈希不变」（不改其他数字）。

> 行号以当前文件内容为准，先读取定位上述原句再改；若某句行号偏移，以原文短语定位，不得改超出上述 7 处的内容。

## 可机检验收判据

- 仓库内除上述 2 个文档外无任何文件新增/修改；代码/测试/数据零改动；不 commit。
- 用备份与现文件做 Python `difflib` 对比：输出 unified diff，核对所有改动行都属于上述 7 处范围；旧错误表述（如「后续 D09」「`source` 缺失...`missing_metadata`」「专门断言零网络」）不再出现，新表述与 `7` 个证据 `## ` 标题、`1340`/`108`/`14`/`16`/`1232`/`84`/`97` 等实测数字全部保留且数值未变。
- `data/wtt.db` 不存在。

## 验证命令（在仓库根执行）

用 `.venv/Scripts/python.exe` 执行一段脚本：
- 读取 `C:\Users\mengzhe\AppData\Local\Temp\opencode\b-text-sync\` 中的备份与当前 2 个文件，生成 `difflib.unified_diff` 并打印出来；
- 断言 `validation-evidence.md` 中 `l.startswith("## ")` 的行数仍为 7，且 `'1340'`、`'108'`、`'1232'` 均在文中，且 `'后续 D09'` 与 `'专门断言零网络'` 不在两文中（替换后的新词在文中）。

## 回报格式（一次性）

结论 → 证据路径（2 个文件路径 + 备份目录 + difflib diff 的改动行块清单与断言输出 + `data/wtt.db` 检查） → 下一步建议。禁止只读一句就结束，必须改完并跑验证再回报。
