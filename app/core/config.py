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
