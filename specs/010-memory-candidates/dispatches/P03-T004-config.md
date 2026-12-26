# Dispatch P03：T004 `app/core/config.py` 追加 `MEMORY_RATE_USER_PER_MIN`

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T004
- **前置**：P01 基线已完成（不污染基线全量数字）。
- **目标**：additive 追加 1 个配置常量，默认 60、int 类型，不读/写 `.env`。

## 写域（只允许 1 个文件）

- `app/core/config.py`：在 `SOURCE_FEEDBACK_*` 段之后追加一行注释 + 一行常量；不改任何既有常量、`_load_env`、`SECRET_KEY` 校验。

代码（严格一致）：
```python
# ---- 长期记忆候选确认（010 feature）----
MEMORY_RATE_USER_PER_MIN = int(os.environ.get("MEMORY_RATE_USER_PER_MIN", "60"))
```

## 验收判据

- `isinstance(config.MEMORY_RATE_USER_PER_MIN, int)` 且源码含 `"60"` 默认值字符串（只打印类型名）；`git diff --numstat -- app/core/config.py` 0 删除行；`data/wtt.db` 不存在；不 `git add/commit/push`；零网络/LLM。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "import app.core.config as c; assert isinstance(c.MEMORY_RATE_USER_PER_MIN, int); print(type(c.MEMORY_RATE_USER_PER_MIN).__name__, 'MEM_CFG_OK')"
git diff --numstat -- app/core/config.py
```

## 体量估计

约 3 分钟：一行常量。

## 回报格式

结论 → 证据路径（diff numstat + 输出） → 下一步建议。禁止只读一句就结束。
