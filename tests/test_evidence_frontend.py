"""来源与交叉验证前端 HTML 接线与静态资源契约测试（T013）

只认 `web/` 一套前端（N2 选甲，回落目录 `app/templates/`、`app/static/` 不再被断言）：
A 组 `test_html_wiring_*`：只读 HTML 与既有 app.js 文本，不检查静态资源文件是否存在、
不 import app.main，供后续 T016 用 `-k html_wiring` 独立运行。
B 组 `test_static_assets_*`：核对 web/src 下静态文件存在及 JS 端点与导出函数契约。
C 组 `test_seven_entry_pages_*`：7 个入口 HTML 集合与 assets/ 目录契约不变。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WEB_CHAT_HTML = ROOT / "web" / "chat.html"
WEB_APP_JS = "web/src/app.js"
WEB_EVIDENCE_JS = "web/src/evidence.js"
WEB_EVIDENCE_CSS = "web/src/evidence.css"

# 7 个入口页面（与 tests/test_frontend_contract.py 的契约清单一致）
EXPECTED_ENTRIES = {
    "index.html",
    "chat.html",
    "me.html",
    "login.html",
    "console.html",
    "console-denied.html",
    "admin.html",
}


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _tags(html: str, tag_name: str) -> list[str]:
    """提取所有指定标签的开始标签文本（含属性，允许跨行）。"""
    return re.findall(rf"<{tag_name}\b[^>]*>", html, flags=re.IGNORECASE)


def test_html_wiring_vite_chat():
    # 前提更新（I3-E）：聊天页「来源与交叉验证」侧栏已按用户 2026-12-30
    # 第 56 条决策移除（I3-B 实施），来源改为 AI 回复内行内引用 ——
    # evidence.js 在回复气泡内渲染行内引用标记 + <details> 展开来源。
    # 因此不再断言 #source-evidence-panel 面板容器与面板标题存在；
    # 改断言面板确已移除（反向断言保留牙齿：侧栏若被悄悄加回即失败）。
    # 其余接线断言（evidence.css / evidence.js / app.js / known-info.js）
    # 是行内引用方案的依赖，原样保留、不放宽。
    html = _read_text(WEB_CHAT_HTML)

    assert "source-evidence-panel" not in html, (
        "web/chat.html 不应再含 source-evidence-panel —— 来源侧栏已按 "
        "2026-12-30 用户决策移除，来源改为回复内行内引用（I3-B/I3-E）"
    )

    link_tags = _tags(html, "link")
    assert any("/src/evidence.css" in tag for tag in link_tags), (
        "web/chat.html 的 <link> 未引入 /src/evidence.css"
    )

    script_tags = _tags(html, "script")
    assert any(
        'type="module"' in tag or "type='module'" in tag
        for tag in script_tags
        if 'src="/src/evidence.js"' in tag or "src='/src/evidence.js'" in tag
    ), "web/chat.html 缺少含 type=\"module\" 且指向 /src/evidence.js 的 <script>"

    assert "/src/app.js" in html, "web/chat.html 原 /src/app.js 引用被删"
    assert "/src/known-info.js" in html, "web/chat.html 原 /src/known-info.js 引用被删"


def test_html_wiring_app_js_untouched_and_no_extra_panel_in_app():
    text = _read_text(ROOT / WEB_APP_JS)
    assert "source-evidence-panel" not in text, (
        f"{WEB_APP_JS} 不应包含 source-evidence-panel（本契约约定不改 app.js）"
    )


def test_static_assets_files_exist():
    for rel in (WEB_EVIDENCE_JS, WEB_EVIDENCE_CSS):
        path = ROOT / rel
        assert path.is_file(), f"静态文件不存在：{rel}"
        assert path.stat().st_size > 0 and _read_text(path).strip(), f"静态文件为空：{rel}"


def test_static_assets_js_endpoint_and_exports():
    web_js = _read_text(ROOT / WEB_EVIDENCE_JS)
    assert "/api/evidence" in web_js, f"{WEB_EVIDENCE_JS} 未包含请求端点 /api/evidence"
    assert "export" in web_js, f"{WEB_EVIDENCE_JS} 缺少 export"
    for name in ("escapeHtml", "safeUrl", "renderDimensionGroup"):
        assert name in web_js, f"{WEB_EVIDENCE_JS} 缺少函数名 {name}"


def test_seven_entry_pages_and_assets_contract_unchanged():
    actual = {p.name for p in (ROOT / "web").glob("*.html")}
    assert actual == EXPECTED_ENTRIES, (
        f"web/*.html 入口集合变化：多出 {sorted(actual - EXPECTED_ENTRIES)}，"
        f"缺少 {sorted(EXPECTED_ENTRIES - actual)}"
    )
    for name in sorted(EXPECTED_ENTRIES):
        path = ROOT / "web" / name
        assert path.is_file(), f"入口页面缺失：web/{name}"
        assert path.stat().st_size > 0, f"入口页面为空：web/{name}"
    if (ROOT / "web" / "dist").is_dir():
        assert (ROOT / "web" / "dist" / "assets").is_dir(), "web/dist/assets 目录契约缺失"
