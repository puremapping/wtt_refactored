#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Where to Travel — 配置"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# ---- 从 .env 读凭证 ----
def _load_env():
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip())


_load_env()

# ---- 数据库 ----
DB_PATH = BASE_DIR / "data" / "wtt.db"

# ---- 对话引导策略（004 feature）----
# 服务端策略开关：baseline = 改造前行为；guided = 启用引导策略库。
# 只由服务端环境变量控制，公开 API 不暴露该参数。
GUIDANCE_STRATEGY = os.environ.get("GUIDANCE_STRATEGY", "guided").strip().lower()

# ---- 前端构建产物（可插拔）----
# 默认 web/dist。换前端只需把构建产物放到任意目录，然后设 WTT_FRONTEND_DIST。
# 相对路径按 BASE_DIR 解析，绝对路径原样使用。
_frontend_dist_raw = os.environ.get("WTT_FRONTEND_DIST", "web/dist")
FRONTEND_DIST = (
    Path(_frontend_dist_raw)
    if Path(_frontend_dist_raw).is_absolute()
    else BASE_DIR / _frontend_dist_raw
)

# 页面文件名契约：后端按这些名字返回页面。换前端必须提供全部，否则会静默回落到
# Jinja2 模板，造成新旧两套前端混用。tests/test_frontend_contract.py 守着它。
FRONTEND_PAGES = (
    "index.html",
    "chat.html",
    "me.html",
    "login.html",
    "console.html",
    "console-denied.html",
    "admin.html",
)

# ---- 数据源 ----
RESEARCH_DIR = BASE_DIR / ".research"

# ---- 大模型（GLM，OpenAI 兼容） ----
# 实测 2026-09-18：glm-4-flash 可用且最省（12 tokens），glm-4.7 可用但贵 16 倍
GLM_API_KEY = os.environ.get("GLM_API_KEY", "")
GLM_BASE_URL = os.environ.get("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")
GLM_MODEL = os.environ.get("GLM_MODEL", "glm-4-flash")
GLM_MODEL_FALLBACK = os.environ.get("GLM_MODEL_FALLBACK", "glm-4.7")

# ---- Embedding（阿里云百炼） ----
# ⚠️ 必须用 Workspace 专属端点（PUBLIC_HOST 已废弃，公共端点是敏感值，从 .env 注入）
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
DASHSCOPE_BASE_URL = os.environ.get("DASHSCOPE_BASE_URL", "")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "text-embedding-v3")
EMBEDDING_DIM = 1024

# ---- 高德（按需查询，不做批量预热） ----
AMAP_KEY = os.environ.get("AMAP_KEY", "")

# ---- 在线搜索（Tavily，008 feature）----
# 均带默认值、缺失不抛错；TAVILY_API_KEY 为空时由上层按"未配置"处理，不阻塞启动。
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
TAVILY_BASE_URL = os.environ.get("TAVILY_BASE_URL", "https://api.tavily.com")
WEB_SEARCH_CACHE_TTL_SECONDS = int(os.environ.get("WEB_SEARCH_CACHE_TTL_SECONDS", "21600"))
WEB_SEARCH_MAX_RESULTS = int(os.environ.get("WEB_SEARCH_MAX_RESULTS", "5"))
WEB_SEARCH_TIMEOUT_SECONDS = float(os.environ.get("WEB_SEARCH_TIMEOUT_SECONDS", "10"))
WEB_SEARCH_RATE_ANON_PER_MIN = int(os.environ.get("WEB_SEARCH_RATE_ANON_PER_MIN", "10"))
WEB_SEARCH_RATE_USER_PER_MIN = int(os.environ.get("WEB_SEARCH_RATE_USER_PER_MIN", "30"))
WEB_SEARCH_CHAT_PER_SESSION = int(os.environ.get("WEB_SEARCH_CHAT_PER_SESSION", "3"))
WEB_SEARCH_CHAT_PER_USER_DAY = int(os.environ.get("WEB_SEARCH_CHAT_PER_USER_DAY", "20"))

# ---- 信源反馈权重（009 feature）----
SOURCE_FEEDBACK_MIN_WEIGHT = float(os.environ.get("SOURCE_FEEDBACK_MIN_WEIGHT", "0.6"))
SOURCE_FEEDBACK_MAX_WEIGHT = float(os.environ.get("SOURCE_FEEDBACK_MAX_WEIGHT", "1.8"))
SOURCE_FEEDBACK_STEP = float(os.environ.get("SOURCE_FEEDBACK_STEP", "0.1"))
SOURCE_FEEDBACK_HALF_LIFE_DAYS = float(os.environ.get("SOURCE_FEEDBACK_HALF_LIFE_DAYS", "30"))
SOURCE_FEEDBACK_ANON_TTL_SECONDS = int(os.environ.get("SOURCE_FEEDBACK_ANON_TTL_SECONDS", "86400"))
SOURCE_FEEDBACK_ANON_MAX_ENTRIES = int(os.environ.get("SOURCE_FEEDBACK_ANON_MAX_ENTRIES", "5000"))
SOURCE_FEEDBACK_RATE_ANON_PER_MIN = int(os.environ.get("SOURCE_FEEDBACK_RATE_ANON_PER_MIN", "20"))
SOURCE_FEEDBACK_RATE_USER_PER_MIN = int(os.environ.get("SOURCE_FEEDBACK_RATE_USER_PER_MIN", "60"))

# ---- 长期记忆候选确认（010 feature）----
MEMORY_RATE_USER_PER_MIN = int(os.environ.get("MEMORY_RATE_USER_PER_MIN", "60"))

# ---- 对话后自动提取候选（010 AUTO-1）----
# 默认策略：方案甲默认开启，配面板明确提示与确认门禁（配合显式规则降噪减少误伤）。
# 总开关：关闭后所有用户都不自动提取；用户级开关另存于 memory_auto_extract 表。
# 自动提取只生成 pending 候选，绝不自动确认；独立限流，不消耗其他业务配额。
MEMORY_AUTO_EXTRACT_ENABLED = os.environ.get(
    "MEMORY_AUTO_EXTRACT_ENABLED", "true"
).strip().lower() not in ("0", "false", "no", "off")
MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN = int(
    os.environ.get("MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN", "10")
)

# ---- 认证 ----
# 用于签名登录 cookie。
# ⚠️ BUG-5 修复：缺失不再随机生成（每次重启所有用户被静默登出），启动即报错。
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    raise RuntimeError(
        "[config] 缺少 SECRET_KEY —— 登录 cookie 的签名密钥。\n"
        "  不设置的话每次重启服务所有人都会被登出，因此拒绝启动。\n"
        "  生成并追加到 .env：\n"
        "    python -c \"import secrets; print('SECRET_KEY=' + secrets.token_hex(32))\" >> .env")

# ---- 013 两仓整合：会话级坐标 / 天气 / 精准路线 / 模式判断 ----
# 全部只经环境变量注入并带安全默认值；默认零外联、零密钥、会话级坐标不长期保存。
# 本段不读取、不记录、不打印 .env 中任何真实值；凭证仍仅由上方 _load_env 注入 os.environ。
def _env_bool(name, default):
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _env_int(name, default, minimum=None, maximum=None):
    raw = os.environ.get(name)
    try:
        value = int(raw.strip()) if raw is not None and raw.strip() else default
    except ValueError:
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _env_float(name, default, minimum=None, maximum=None):
    raw = os.environ.get(name)
    try:
        value = float(raw.strip()) if raw is not None and raw.strip() else default
    except ValueError:
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _env_choice(name, default, choices):
    raw = os.environ.get(name)
    value = raw.strip().lower() if raw is not None and raw.strip() else default
    return value if value in choices else default


# 会话级坐标：手动输入为主、可选授权定位默认关闭，会话结束即失效、不静默长期保存
SESSION_COORDINATES_ENABLED = _env_bool("SESSION_COORDINATES_ENABLED", True)
SESSION_COORDINATES_PERSIST = _env_bool("SESSION_COORDINATES_PERSIST", False)
SESSION_COORDINATES_ALLOW_LOCATION_GRANT = _env_bool(
    "SESSION_COORDINATES_ALLOW_LOCATION_GRANT", False
)
SESSION_COORDINATES_TTL_SECONDS = _env_int(
    "SESSION_COORDINATES_TTL_SECONDS", 21600, minimum=60, maximum=86400
)

# 模式判断：模型每轮判断，用户显式指令优先，置信不足兜底非任务式（仍隐式抽取偏好）
MODE_JUDGMENT_ENABLED = _env_bool("MODE_JUDGMENT_ENABLED", True)
MODE_JUDGMENT_CONFIDENCE_THRESHOLD = _env_float(
    "MODE_JUDGMENT_CONFIDENCE_THRESHOLD", 0.6, minimum=0.0, maximum=1.0
)
MODE_JUDGMENT_FALLBACK_MODE = _env_choice(
    "MODE_JUDGMENT_FALLBACK_MODE", "non_task", ("non_task", "task")
)
MODE_JUDGMENT_EXPLICIT_OVERRIDE = _env_bool("MODE_JUDGMENT_EXPLICIT_OVERRIDE", True)
MODE_JUDGMENT_IMPLICIT_EXTRACT = _env_bool("MODE_JUDGMENT_IMPLICIT_EXTRACT", True)

# 天气：免密钥公开预报为默认端点；WEATHER_ALLOW_EXTERNAL 默认关闭，保证离线回归零外联
WEATHER_ENABLED = _env_bool("WEATHER_ENABLED", True)
WEATHER_ALLOW_EXTERNAL = _env_bool("WEATHER_ALLOW_EXTERNAL", False)
WEATHER_BASE_URL = os.environ.get(
    "WEATHER_BASE_URL", "https://api.open-meteo.com/v1/forecast"
)
WEATHER_API_KEY = os.environ.get("WEATHER_API_KEY", "")
WEATHER_FORECAST_DAYS = _env_int("WEATHER_FORECAST_DAYS", 7, minimum=1, maximum=7)
WEATHER_TIMEOUT_SECONDS = _env_float(
    "WEATHER_TIMEOUT_SECONDS", 5.5, minimum=0.1, maximum=30.0
)
WEATHER_MAX_RESPONSE_BYTES = _env_int(
    "WEATHER_MAX_RESPONSE_BYTES", 70000, minimum=1024, maximum=1048576
)
WEATHER_RATE_PER_MIN = _env_int("WEATHER_RATE_PER_MIN", 12, minimum=1, maximum=120)
WEATHER_CACHE_TTL_SECONDS = _env_int(
    "WEATHER_CACHE_TTL_SECONDS", 1800, minimum=0, maximum=86400
)
WEATHER_MANUAL_FALLBACK_ENABLED = _env_bool("WEATHER_MANUAL_FALLBACK_ENABLED", True)
WEATHER_BACKUP_REQUIRES_ADOPT = _env_bool("WEATHER_BACKUP_REQUIRES_ADOPT", True)

# 精准路线：可插拔增强而非默认硬依赖；未配置时退回用时参考档，不阻断主流程
PRECISE_ROUTE_ENABLED = _env_bool("PRECISE_ROUTE_ENABLED", False)
PRECISE_ROUTE_PROVIDER = _env_choice("PRECISE_ROUTE_PROVIDER", "", ("", "amap"))
PRECISE_ROUTE_API_KEY = os.environ.get("PRECISE_ROUTE_API_KEY", "")
PRECISE_ROUTE_BASE_URL = os.environ.get("PRECISE_ROUTE_BASE_URL", "")
PRECISE_ROUTE_TIMEOUT_SECONDS = _env_float(
    "PRECISE_ROUTE_TIMEOUT_SECONDS", 5.0, minimum=0.1, maximum=30.0
)
PRECISE_ROUTE_MAX_RESPONSE_BYTES = _env_int(
    "PRECISE_ROUTE_MAX_RESPONSE_BYTES", 70000, minimum=1024, maximum=1048576
)
PRECISE_ROUTE_MAX_STOPS = _env_int("PRECISE_ROUTE_MAX_STOPS", 8, minimum=2, maximum=20)
PRECISE_ROUTE_RATE_PER_MIN = _env_int("PRECISE_ROUTE_RATE_PER_MIN", 10, minimum=1, maximum=120)
PRECISE_ROUTE_CACHE_TTL_SECONDS = _env_int(
    "PRECISE_ROUTE_CACHE_TTL_SECONDS", 1800, minimum=0, maximum=86400
)

# 仅列名（不含值），供运维清单与离线校验使用
CONFIG_013_ENV_KEYS = (
    "SESSION_COORDINATES_ENABLED",
    "SESSION_COORDINATES_PERSIST",
    "SESSION_COORDINATES_ALLOW_LOCATION_GRANT",
    "SESSION_COORDINATES_TTL_SECONDS",
    "MODE_JUDGMENT_ENABLED",
    "MODE_JUDGMENT_CONFIDENCE_THRESHOLD",
    "MODE_JUDGMENT_FALLBACK_MODE",
    "MODE_JUDGMENT_EXPLICIT_OVERRIDE",
    "MODE_JUDGMENT_IMPLICIT_EXTRACT",
    "WEATHER_ENABLED",
    "WEATHER_ALLOW_EXTERNAL",
    "WEATHER_BASE_URL",
    "WEATHER_API_KEY",
    "WEATHER_FORECAST_DAYS",
    "WEATHER_TIMEOUT_SECONDS",
    "WEATHER_MAX_RESPONSE_BYTES",
    "WEATHER_RATE_PER_MIN",
    "WEATHER_CACHE_TTL_SECONDS",
    "WEATHER_MANUAL_FALLBACK_ENABLED",
    "WEATHER_BACKUP_REQUIRES_ADOPT",
    "PRECISE_ROUTE_ENABLED",
    "PRECISE_ROUTE_PROVIDER",
    "PRECISE_ROUTE_API_KEY",
    "PRECISE_ROUTE_BASE_URL",
    "PRECISE_ROUTE_TIMEOUT_SECONDS",
    "PRECISE_ROUTE_MAX_RESPONSE_BYTES",
    "PRECISE_ROUTE_MAX_STOPS",
    "PRECISE_ROUTE_RATE_PER_MIN",
    "PRECISE_ROUTE_CACHE_TTL_SECONDS",
)

