# Dispatch D02：T004 `app/core/config.py` 追加 9 个在线搜索配置常量

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T004（与 W1 其他包写域互斥）
- **目标**：在 `app/core/config.py` additive 追加 9 个配置常量（`os.environ.get` 风格、带默认值、缺失不抛错）。

## 必读输入（只读）

- `app/core/config.py`（现有常量与 `_load_env` 风格）
- `specs/008-source-search/data-model.md` §1（配置表）、contracts K1/K7

## 写域（只允许修改 1 个文件）

- `app/core/config.py`：仅在文件合适位置（建议在 `AMAP_KEY` 段之后或文件末尾）追加配置段；不改既有任何常量、`_load_env`、`SECRET_KEY` 校验逻辑。

禁止读/写 `.env`；不改其他文件；不 `git add/commit/push`；零网络/LLM。

## 需追加的 9 个常量（名称与默认值严格一致）

```python
# ---- 在线搜索（Tavily，008 feature）----
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
TAVILY_BASE_URL = os.environ.get("TAVILY_BASE_URL", "https://api.tavily.com")
WEB_SEARCH_CACHE_TTL_SECONDS = int(os.environ.get("WEB_SEARCH_CACHE_TTL_SECONDS", "21600"))
WEB_SEARCH_MAX_RESULTS = int(os.environ.get("WEB_SEARCH_MAX_RESULTS", "5"))
WEB_SEARCH_TIMEOUT_SECONDS = float(os.environ.get("WEB_SEARCH_TIMEOUT_SECONDS", "10"))
WEB_SEARCH_RATE_ANON_PER_MIN = int(os.environ.get("WEB_SEARCH_RATE_ANON_PER_MIN", "10"))
WEB_SEARCH_RATE_USER_PER_MIN = int(os.environ.get("WEB_SEARCH_RATE_USER_PER_MIN", "30"))
WEB_SEARCH_CHAT_PER_SESSION = int(os.environ.get("WEB_SEARCH_CHAT_PER_SESSION", "3"))
WEB_SEARCH_CHAT_PER_USER_DAY = int(os.environ.get("WEB_SEARCH_CHAT_PER_USER_DAY", "20"))
```

（可加简短中文注释说明用途；**不得**在代码里放任何真实 Key；`TAVILY_API_KEY` 缺失必须不报错、不阻塞启动。）

## 可机检验收判据

- 用 `.venv/Scripts/python.exe -c` 在清空 `TAVILY_*`/`WEB_SEARCH_*` 环境变量（并临时指向不存在 `.env` 或直接断言 `os.environ.get` 默认值——注意 `config.py` 会加载仓库 `.env`，**禁止读取/打印 `.env` 内容**；为测默认值可在子进程 `env -u TAVILY_API_KEY ...` 但仓库 `.env` 可能含 `TAVILY_API_KEY`！**安全做法**：测试脚本只 import config 并断言 9 个属性存在且类型正确（`str/str/int/int/float/int/int/int/int`），不打印它们的值、不断言真实 Key 内容；默认值验证用源码静态断言或 `monkeypatch`/`importlib` 在 `_load_env` 前设置空环境并检查源码常量文本，**不得把 `TAVILY_API_KEY` 值输出到终端或日志**）。
- `git diff -- app/core/config.py` 仅追加该配置段；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "import app.core.config as c; names=['TAVILY_API_KEY','TAVILY_BASE_URL','WEB_SEARCH_CACHE_TTL_SECONDS','WEB_SEARCH_MAX_RESULTS','WEB_SEARCH_TIMEOUT_SECONDS','WEB_SEARCH_RATE_ANON_PER_MIN','WEB_SEARCH_RATE_USER_PER_MIN','WEB_SEARCH_CHAT_PER_SESSION','WEB_SEARCH_CHAT_PER_USER_DAY']; types={'TAVILY_API_KEY':str,'TAVILY_BASE_URL':str,'WEB_SEARCH_CACHE_TTL_SECONDS':int,'WEB_SEARCH_MAX_RESULTS':int,'WEB_SEARCH_TIMEOUT_SECONDS':float,'WEB_SEARCH_RATE_ANON_PER_MIN':int,'WEB_SEARCH_RATE_USER_PER_MIN':int,'WEB_SEARCH_CHAT_PER_SESSION':int,'WEB_SEARCH_CHAT_PER_USER_DAY':int'}; [print(n, type(getattr(c,n)).__name__) for n in names]; assert all(isinstance(getattr(c,n), types[n]) for n in names); print('CONFIG_OK')"
git diff -- app/core/config.py
```

（注意：**不要打印 `TAVILY_API_KEY` 的值**，上面只打印类型名。）

## 体量估计

约 4 分钟：一段配置常量 + 一条类型检查命令。

## 回报格式

结论（9 常量类型检查通过、diff 行数） → 证据路径（`app/core/config.py` diff 摘要 + 输出，不含 Key 值） → 下一步建议。禁止只读一句就结束。
