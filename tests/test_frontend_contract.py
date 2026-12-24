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
import re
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


# ── 005 已获知信息清单前端契约（additive） ──

def test_chat_template_wires_known_info_assets_with_asset_v():
    """对话页用 ASSET_V 挂清单资源，mock 脚本仅在 ?mock=1 时加载"""
    src = (ROOT / "app" / "templates" / "chat.html").read_text(encoding="utf-8")
    assert 'id="known-info"' in src
    assert 'id="known-info-error"' in src
    assert "/static/known-info.js?v={{ ASSET_V }}" in src
    assert "/static/known-info.css?v={{ ASSET_V }}" in src
    assert "/static/known-info-mock.js?v={{ ASSET_V }}" in src
    assert "{% if request.query_params.get('mock') == '1' %}<script src=\"/static/known-info-mock.js?v={{ ASSET_V }}\"></script>{% endif %}" in src


def test_known_info_static_assets_follow_frozen_contract():
    """静态模块只读 frozen K2/K3/K4 形状，不内嵌 mock 数据、不渲染模型 HTML"""
    js = (ROOT / "app" / "static" / "known-info.js").read_text(encoding="utf-8")
    css = (ROOT / "app" / "static" / "known-info.css").read_text(encoding="utf-8")
    assert "/api/session/{session_id}/corrections" in js
    assert "/api/session/{session_id}/known-info" in js
    for op in ("replace", "add", "remove_value", "clear"):
        assert op in js
    for key in ("groups", "missing", "empty", "ready", "turn", "list_field", "blocking_ready"):
        assert key in js
    for code in (400, 422, 403, 404, 429):
        assert str(code) in js
    assert ".ki-cell" in css and ".ki-draft" in css
    # mock 数据与生产默认展示隔离
    assert "大熊猫基地" not in js
    assert "ses_mock" not in js
    assert "KnownInfoFetch" in (ROOT / "app" / "static" / "known-info-mock.js").read_text(encoding="utf-8")


def test_seven_entry_html_names_and_assets_unchanged():
    """7 个入口 HTML 文件名与 assets/ 目录契约保持不变"""
    entries = {
        "index.html", "chat.html", "me.html", "login.html",
        "console.html", "console-denied.html", "admin.html",
    }
    assert {p.name for p in (ROOT / "web").glob("*.html")} == entries
    assert (ROOT / "app" / "templates" / "chat.html").is_file()
    if (ROOT / "web" / "dist").is_dir():
        assert (ROOT / "web" / "dist" / "assets").is_dir()


# ── FE-2：Vite 对话页清单接入（additive） ──

def test_vite_chat_entry_wires_known_info_panel():
    """Vite 路径的 chat.html 含清单容器与模块引用，且生产默认不加载 mock"""
    src = (ROOT / "web" / "chat.html").read_text(encoding="utf-8")
    assert 'id="known-info"' in src
    assert 'id="known-info-error"' in src
    assert 'class="side-block known-info-block"' in src
    assert "/src/known-info.css" in src
    assert '/src/known-info.js' in src
    assert "known-info-mock" not in src


def test_vite_known_info_module_uses_frozen_endpoints():
    """Vite 模块按 K2/K4 真实端点与字段形状实现，mock 仅动态按需加载"""
    js = (ROOT / "web" / "src" / "known-info.js").read_text(encoding="utf-8")
    assert "/api/session/{session_id}/corrections" in js
    assert "/api/session/{session_id}/known-info" in js
    assert "import('./known-info-mock.js')" in js
    assert "get('mock') === '1'" in js
    assert "大熊猫基地" not in js
    app_js = (ROOT / "web" / "src" / "app.js").read_text(encoding="utf-8")
    assert "from './known-info.js'" in app_js
    assert "refreshFromChat(d)" in app_js
    assert "panel.reset()" in app_js


def test_built_dist_chat_contains_known_info_and_contract_endpoints():
    """pnpm build 产物 /chat 含清单容器、模块引用及 K2/K4 端点"""
    dist = ROOT / "web" / "dist"
    if not (dist / "chat.html").is_file():
        pytest.skip("未构建前端")
    html = (dist / "chat.html").read_text(encoding="utf-8")
    assert 'id="known-info"' in html
    assert 'id="known-info-error"' in html
    assert "known-info" in html
    scripts = " ".join(re.findall(r'<script[^>]+src="([^"]+)"', html))
    assert "assets/" in scripts
    bundles = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (dist / "assets").glob("*.js"))
    assert "/api/session/" in bundles and "/corrections" in bundles and "/known-info" in bundles


