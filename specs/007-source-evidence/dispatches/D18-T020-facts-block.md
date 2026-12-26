# Dispatch D18：T020 `BuiltinAgent._facts_block` 拼接证据来源文本

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T020
- **前置**：D17 `build_prompt_evidence_text` 已实现且 `test_prompt_text_*` 已绿。
- **目标**：最小 additive 修改 `BuiltinAgent._facts_block`，使 `test_evidence_prompt.py` 全绿且既有 `test_agent_facts.py`/`test_agent_runtime.py` 原样全绿。

## 必读输入（只读）

- `app/services/agent_runtime.py`（`BuiltinAgent._facts_block` 当前实现，约 :177-189）
- `tests/test_agent_facts.py`（第 151–198 行断言：有 facts 时含「只能用上面清单」，无 facts 时不含）

## 写域（只允许修改 1 个文件的 1 个方法）

- `app/services/agent_runtime.py`：**只允许修改 `BuiltinAgent._facts_block(self, question: str) -> str` 方法体**（docstring 可补一句有证据时附来源说明），不改 `answer` 或其他类/函数/导入区顶部（在函数内延迟 import 最安全）。

## 修改要求

保持原有「查库失败不拖垮回答」语义，改为：
```python
try:
    from app.services.agent_facts import fetch_facts, format_facts
    facts = fetch_facts(self.region, question)
    base = format_facts(facts)
except Exception:
    return ""
try:
    from app.services.evidence import build_prompt_evidence_text
    ev = build_prompt_evidence_text(self.region)
except Exception:
    ev = ""
if base and ev:
    return base + "\n\n" + ev
return ev or base
```
（若原来 `except Exception` 只包 facts 部分，保持上面结构即可：facts 异常仍返回 `""`；证据块异常兜底 `ev=""` → 返回原 `base` 字节不变。）

注意 monkeypatch 兼容性：如果 D16 测试是 monkeypatch `app.services.evidence.build_prompt_evidence_text`，上面函数内 `from app.services.evidence import build_prompt_evidence_text` 每次调用时重新从模块取属性，monkeypatch 会生效。

## 可机检验收判据

- `tests/test_evidence_prompt.py`、`tests/test_agent_facts.py`、`tests/test_agent_runtime.py` 三个文件全部通过（0 failed）。
- `git diff -- app/services/agent_runtime.py` 仅含 `BuiltinAgent._facts_block` 函数体内改动（无其他方法/导入区变动）。
- 仓库 `data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_prompt.py tests/test_agent_facts.py tests/test_agent_runtime.py -o addopts="" -q
git diff -- app/services/agent_runtime.py
```

## 体量估计

约 8 分钟：一个函数体小改 + 一条含 3 个测试文件的 pytest 命令。

## 回报格式

结论（3 个文件合计 passed 数） → 证据路径（diff 摘要 + pytest 输出） → 下一步建议（R2/R3 合并验收）。
