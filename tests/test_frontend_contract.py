"""前端可插拔契约

后端只认 WTT_FRONTEND_DIST 指向的构建产物目录（默认 web/dist），
且只认 FRONTEND_PAGES 里的文件名。换前端必须提供全部页面，否则会静默
回落到 Jinja2 模板 —— 新旧两套前端混用，且没人发现。

本测试守三件事：
  1. 路径解析规则（相对按 BASE_DIR，绝对原样）—— 子进程验，避免 reload 污染
  2. dist 存在时 7 个入口文件齐全
  3. pages.py / main.py 不再硬编码 web/dist
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.core.config as cfg


def _resolve_in_subprocess(value):
    """配置在 import 时读环境变量，必须用干净子进程验，不能靠 reload 模拟"""
    env = dict(os.environ)
    if value is None:
        env.pop("WTT_FRONTEND_DIST", None)
    else:
        env["WTT_FRONTEND_DIST"] = value
    env.setdefault("SECRET_KEY", "test-only")
    code = "from app.core.config import FRONTEND_DIST; print(FRONTEND_DIST)"
    r = subprocess.run(
        [sys.executable, "-c", code], cwd=str(ROOT), env=env,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert r.returncode == 0, r.stderr
    return Path(r.stdout.strip())


def test_default_frontend_dist_is_web_dist():
    assert _resolve_in_subprocess(None) == cfg.BASE_DIR / "web" / "dist"


def test_relative_frontend_dist_resolves_against_base():
    got = _resolve_in_subprocess("products/my-frontend/out")
    assert got == cfg.BASE_DIR / "products" / "my-frontend" / "out"
    assert got.is_absolute()


def test_absolute_frontend_dist_used_as_is(tmp_path):
    assert _resolve_in_subprocess(str(tmp_path)) == tmp_path


def test_frontend_pages_contract_lists_all_routes():
    import app.core.config as cfg
    required = {
        "index.html", "chat.html", "me.html", "login.html",
        "console.html", "console-denied.html", "admin.html",
    }
    assert set(cfg.FRONTEND_PAGES) == required


def test_dist_when_present_has_all_entries():
    """dist 存在时必须提供全部页面；不存在时跳过（回落模板模式）"""
    if not cfg.FRONTEND_DIST.is_dir():
        pytest.skip("未构建前端，回落模板模式")
    missing = [p for p in cfg.FRONTEND_PAGES if not (cfg.FRONTEND_DIST / p).is_file()]
    assert not missing, (
        f"前端构建产物缺页：{missing}\n"
        f"缺的页面会静默回落到 Jinja2 模板，造成新旧两套前端混用。"
    )


def test_no_hardcoded_dist_path():
    """防止有人把 web/dist 重新写死进 pages.py 或 main.py"""
    for rel in ("app/routers/pages.py", "app/main.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert '"web" / "dist"' not in src, f"{rel} 不应硬编码 web/dist，请用 FRONTEND_DIST"
        assert "FRONTEND_DIST" in src, f"{rel} 应引用 FRONTEND_DIST"
