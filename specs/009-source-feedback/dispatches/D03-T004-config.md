# Dispatch D03：T004 `app/core/config.py` 追加 7 个信源反馈配置常量

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T004
- **前置**：W1（T001 基线）已完成（避免污染基线数字）。
- **目标**：在 `app/core/config.py` additive 追加 7 个 `SOURCE_FEEDBACK_*` 常量（`os.environ.get` 风格、默认值类型正确、缺失不报错）。

## 写域（只允许 1 个文件）

- `app/core/config.py`：在 008 在线搜索配置段之后（或合适配置区末尾）追加一段 `# ---- 信源反馈权重（009 feature）----`；不改既有任何常量、`_load_env`、`SECRET_KEY` 校验。

禁止读/写 `.env`；不改其他文件；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 需追加的 7 个常量

```python
SOURCE_FEEDBACK_MIN_WEIGHT = float(os.environ.get("SOURCE_FEEDBACK_MIN_WEIGHT", "0.6"))
SOURCE_FEEDBACK_MAX_WEIGHT = float(os.environ.get("SOURCE_FEEDBACK_MAX_WEIGHT", "1.8"))
SOURCE_FEEDBACK_STEP = float(os.environ.get("SOURCE_FEEDBACK_STEP", "0.1"))
SOURCE_FEEDBACK_HALF_LIFE_DAYS = float(os.environ.get("SOURCE_FEEDBACK_HALF_LIFE_DAYS", "30"))
SOURCE_FEEDBACK_ANON_TTL_SECONDS = int(os.environ.get("SOURCE_FEEDBACK_ANON_TTL_SECONDS", "86400"))
SOURCE_FEEDBACK_RATE_ANON_PER_MIN = int(os.environ.get("SOURCE_FEEDBACK_RATE_ANON_PER_MIN", "20"))
SOURCE_FEEDBACK_RATE_USER_PER_MIN = int(os.environ.get("SOURCE_FEEDBACK_RATE_USER_PER_MIN", "60"))
```

## 可机检验收判据

- 7 个属性存在且类型前 4 个为 `float`、后 3 个为 `int`（只打印类型名）；源码文本含默认值字符串 `'0.6'/'1.8'/'0.1'/'30'/'86400'/'20'/'60'`；`git diff --numstat -- app/core/config.py` 仅新增行（0 删除）；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "import app.core.config as c; ns=['SOURCE_FEEDBACK_MIN_WEIGHT','SOURCE_FEEDBACK_MAX_WEIGHT','SOURCE_FEEDBACK_STEP','SOURCE_FEEDBACK_HALF_LIFE_DAYS','SOURCE_FEEDBACK_ANON_TTL_SECONDS','SOURCE_FEEDBACK_RATE_ANON_PER_MIN','SOURCE_FEEDBACK_RATE_USER_PER_MIN']; print([type(getattr(c,n)).__name__ for n in ns]); assert all(isinstance(getattr(c,ns[i]), float if i<4 else int) for i in range(7)); print('FB_CONFIG_OK')"
git diff --numstat -- app/core/config.py
```

## 体量估计

约 4 分钟：一段常量 + 一条类型检查。

## 回报格式

结论 → 证据路径（diff numstat + 输出） → 下一步建议。禁止只读一句就结束。
